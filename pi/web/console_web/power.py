"""Power Switch 16 boards: read power-switch --json, switch outputs, names of the outputs (power.json)."""
import json
import os
import subprocess
import threading
import time

from . import validate

BOARDS = (1, 2, 3, 4)
OUTPUTS = range(1, 17)
RESTORE = ("last", "off", "all")
PWR = "/usr/local/bin/power-switch"
_file_lock = threading.Lock()


class PowerError(Exception):
    pass


def _short(text) -> str:
    return " ".join(str(text).split())[:200]


def _run(args, run, pwr, timeout):
    try:
        return run([str(pwr), *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise PowerError("the board did not answer in time") from None
    except OSError:
        raise PowerError("power-switch could not be run (run setup.sh again)") from None


# ---- names of the outputs, and which boards have been seen: written by this service only
def load(settings, strict: bool = False) -> dict:
    """{board: [16 names]}. A bad file gives {}, or PowerError with strict=True (before saving)."""
    try:
        raw = json.loads(settings.power_json.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        if strict:
            raise PowerError("cannot read the saved names") from None
        return {}
    out = {}
    for b in BOARDS:
        names = raw.get(str(b))
        if not isinstance(names, list):
            continue
        out[b] = [""] * 16
        for i, n in enumerate(names[:16]):
            try:
                out[b][i] = validate.label(n)
            except ValueError:
                pass
    return out


def _save(settings, data: dict) -> None:
    tmp = settings.power_json.with_suffix(".new")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({str(b): n for b, n in sorted(data.items())}, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, settings.power_json)
    except OSError:
        raise PowerError("cannot save the names") from None


def save_names(settings, board: int, names: list) -> None:
    with _file_lock:
        _save(settings, {**load(settings, strict=True), board: names})


def forget(settings, board: int) -> None:
    with _file_lock:
        data = load(settings, strict=True)
        data.pop(board, None)
        _save(settings, data)


def _remember(settings, found: set) -> None:
    """A board that was here once and is silent now must show as an error, not disappear."""
    if found <= set(load(settings)):
        return
    try:
        with _file_lock:
            data = load(settings, strict=True)
            _save(settings, {**{b: [""] * 16 for b in found}, **data})
    except PowerError:
        pass


# ---- the boards
def read_boards(settings, run=subprocess.run) -> dict:
    """{"boards": [...], "error": text or None}. Never raises. Silent known boards: {"board", "names", "error"}."""
    error, boards = None, {}
    try:
        r = _run(["--json"], run, settings.power_switch, 8)
        data = json.loads(r.stdout or "")
        boards = {d["board"]: d for d in data if d.get("board") in BOARDS}
    except PowerError as e:
        error = str(e)
    except (ValueError, TypeError, AttributeError, KeyError):
        error = "power-switch gave no valid reply"
    if boards:
        _remember(settings, set(boards))
    names = load(settings)
    out = []
    for b in BOARDS:
        if b in boards:
            out.append({**boards[b], "names": names.get(b, [""] * 16)})
        elif b in names:
            out.append({"board": b, "names": names[b], "error": error or "not answering"})
    return {"boards": out, "error": None if out else error}


class Finder:
    """Is there anything to show on the Power page? If not, the web interface hides the page.
    A board that was found once is in power.json and always counts, also when it is silent: its outputs may
    still be on. While none is known, the bus is searched in the background, so no page waits for it."""

    def __init__(self, settings, every=30.0, clock=time.monotonic):
        self._settings, self._every, self._clock = settings, every, clock
        self._lock = threading.Lock()
        self._next = 0.0
        self._found = False      # for a board whose name file cannot be saved
        self.start = lambda job: threading.Thread(target=job, daemon=True).start()

    def scan(self) -> bool:
        self._found = bool(read_boards(self._settings)["boards"])
        return self._found

    def visible(self) -> bool:
        if load(self._settings):
            return True
        with self._lock:
            now = self._clock()
            due = now >= self._next
            if due:
                self._next = now + self._every
        if due:
            self.start(self.scan)
        return self._found

    def forgotten(self) -> None:
        self._found = False


def _command(settings, board: int, args, run) -> None:
    r = _run(["-b", str(board), *args], run, settings.power_switch, 10)
    if r.returncode != 0:
        text = _short((r.stdout or "") + " " + (r.stderr or ""))
        raise PowerError("the board did not accept the command" + (f" ({text})" if text else ""))


def switch(settings, board: int, outputs: list, action: str, run=subprocess.run) -> None:
    if action == "cycle":
        if len(outputs) != 1:
            raise PowerError("one output at a time")
        _command(settings, board, ["cycle", str(outputs[0]), "10"], run)
    else:
        _command(settings, board, [action, *map(str, outputs)], run)


def blink(settings, board: int, run=subprocess.run) -> None:
    _command(settings, board, ["blink"], run)


def parse_settings(delay: str, restore: str, boot: str, limit: str) -> dict:
    """The text of the form as the values power-switch prints. ValueError has a message for the user."""
    def number(text, name, low, high, unit, kind):
        try:
            v = kind(text.strip().replace(",", "."))
        except ValueError:
            v = None
        if v is None or not low <= v <= high:   # also refuses nan
            raise ValueError(f"{name}: {low} to {high} {unit}")
        return round(v, 1)
    if restore not in RESTORE:
        raise ValueError("After a power cut: choose one of the three")
    return {"delay_s": number(delay, "Time between two outputs", 0.2, 10, "seconds", float), "restore": restore,
            "boot_s": number(boot, "Wait after a power cut", 0, 255, "seconds", int),
            "limit_a": number(limit, "Limit", 1, 14.5, "A", float)}


def apply_settings(settings, board: int, new: dict, run=subprocess.run) -> list:
    """Sends only what differs. Returns what was changed, as text for the audit log."""
    now = next((b for b in read_boards(settings, run)["boards"] if b["board"] == board and "error" not in b), None)
    if now is None:
        raise PowerError(f"power board {board} does not answer")
    changed = []
    for key, word in (("delay_s", "delay"), ("restore", "restore"), ("boot_s", "boot"), ("limit_a", "limit")):
        if new[key] != now.get(key):
            try:
                _command(settings, board, ["set", word, str(new[key])], run)
            except PowerError as e:
                done = f" Already changed: {', '.join(changed)}." if changed else ""
                raise PowerError(f"{e}.{done}") from None
            changed.append(f"{word}={new[key]}")
    return changed
