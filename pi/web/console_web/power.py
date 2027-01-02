"""Power Switch 16 and Power Switch 32 boards: read power-switch --json, switch outputs, names of the outputs (power.json)."""
import json
import os
import subprocess
import threading
import time

from . import validate

BOARDS = (1, 2, 3, 4)
SIZES = {1: (16, 32), 2: (16,), 3: (16, 32), 4: (16,)}     # a Power Switch 32 uses two addresses: board 1 or 3, never 2 or 4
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
    """{board: [a name for each output, 16 or 32]}. A bad file gives {}, or PowerError with strict=True (before saving)."""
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
        size = 32 if len(names) > 16 and 32 in SIZES[b] else 16
        out[b] = [""] * size
        for i, n in enumerate(names[:size]):
            try:
                out[b][i] = validate.label(n)
            except ValueError:
                pass
    return out


def load_alerts(settings, strict: bool = False) -> dict:
    """{board: [True to alert when the output is off, one flag per name]}. Missing or odd flags are False."""
    names = load(settings, strict)
    try:
        raw = json.loads(settings.power_json.read_text(encoding="utf-8")).get("alerts")
    except (OSError, ValueError, AttributeError):
        raw = None
    if not isinstance(raw, dict):
        raw = {}
    out = {}
    for b, n in names.items():
        flags = raw.get(str(b))
        flags = [f is True for f in flags] if isinstance(flags, list) else []
        out[b] = _fit_list(flags, len(n), False)
    return out


def _save(settings, data: dict, alerts: dict) -> None:
    tmp = settings.power_json.with_suffix(".new")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({**{str(b): n for b, n in sorted(data.items())},
                       "alerts": {str(b): _fit_list(alerts.get(b, []), len(n), False) for b, n in sorted(data.items())}}, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, settings.power_json)
    except OSError:
        raise PowerError("cannot save the names") from None


def save_names(settings, board: int, names: list, alerts=None) -> None:
    """alerts None keeps the flags that are stored for this board."""
    with _file_lock:
        data, flags = load(settings, strict=True), load_alerts(settings, strict=True)
        if alerts is not None:
            flags[board] = [a is True for a in alerts]
        _save(settings, {**data, board: names}, flags)


def forget(settings, board: int) -> None:
    with _file_lock:
        data, flags = load(settings, strict=True), load_alerts(settings, strict=True)
        data.pop(board, None)
        flags.pop(board, None)
        _save(settings, data, flags)


def _fit_list(items: list, size: int, fill) -> list:
    return (list(items) + [fill] * size)[:size]


def _size(d: dict) -> int:
    return 32 if d.get("model") == 32 and 32 in SIZES[d["board"]] else 16


def _fit(data: dict, found: dict, fill="") -> dict:
    """The names (or, with fill=False, the alert flags) with room for every board that was found: {board: 16 or 32}.
    Nothing is lost when a board that was seen as two boards of 16 turns out to be one of 32, or the other way round."""
    data = dict(data)
    for b, size in sorted(found.items()):
        names = data.get(b, [fill] * size)
        if size == 32:
            second = data.pop(b + 1, None) or [fill] * 16
            data[b] = names if len(names) == 32 else names + second
        else:
            data[b] = names[:16]
            if len(names) == 32:
                data[b + 1] = names[16:]
    return data


def _remember(settings, found: dict) -> None:
    """A board that was here once and is silent now must show as an error, not disappear."""
    now, flags = load(settings), load_alerts(settings)
    if _fit(now, found) == now and _fit(flags, found, False) == flags:
        return
    try:
        with _file_lock:
            _save(settings, _fit(load(settings, strict=True), found), _fit(load_alerts(settings, strict=True), found, False))
    except PowerError:
        pass


# ---- the boards
def read_boards(settings, run=subprocess.run) -> dict:
    """{"boards": [...], "error": text or None}. Never raises. Silent known boards: {"board", "model", "names", "alerts", "error"}."""
    error, boards = None, {}
    try:
        r = _run(["--json"], run, settings.power_switch, 8)
        data = json.loads(r.stdout or "")
        boards = {d["board"]: d for d in data if d.get("board") in BOARDS}
    except PowerError as e:
        error = str(e)
    except (ValueError, TypeError, AttributeError, KeyError):
        error = "power-switch gave no valid reply"
    found = {b: _size(d) for b, d in boards.items()}
    if found:
        _remember(settings, found)
    names, flags = _fit(load(settings), found), _fit(load_alerts(settings), found, False)
    out = []
    for b in BOARDS:
        if b in boards:
            out.append({**boards[b], "model": found[b], "names": names[b], "alerts": flags.get(b, [False] * found[b])})
        elif b in names:    # flags.get: forget() may have run between the two reads
            out.append({"board": b, "model": len(names[b]), "names": names[b], "alerts": flags.get(b, [False] * len(names[b])),
                        "error": error or "not answering"})
    return {"boards": out, "error": None if out else error}


def size(settings, board: int, run=subprocess.run) -> int:
    """How many outputs a board has: 16 or 32. A board that was never seen is looked for; 0 if there is none."""
    names = load(settings).get(board)
    if names:
        return len(names)
    return next((b["model"] for b in read_boards(settings, run)["boards"] if b["board"] == board), 0)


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
    if now.get("missing"):      # else the two halves would get different settings
        raise PowerError(f"outputs {now['missing'][0]} to {now['missing'][-1]} do not answer, so the settings were not changed")
    changed = []
    for key, word in (("delay_s", "delay"), ("restore", "restore"), ("boot_s", "boot"), ("limit_a", "limit")):
        if new[key] != now.get(key) or key in now.get("differs", ()):
            try:
                _command(settings, board, ["set", word, str(new[key])], run)
            except PowerError as e:
                done = f" Already changed: {', '.join(changed)}." if changed else ""
                raise PowerError(f"{e}.{done}") from None
            changed.append(f"{word}={new[key]}")
    return changed
