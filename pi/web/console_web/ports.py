"""The 48 console ports: names, saved settings (ports.json) and live state (console -u)."""
import json
import subprocess

from . import identity, portnames, validate

ALL = portnames.ALL
_NAMES = frozenset(ALL)
DEFAULT_BAUD = 9600


class PortSettingsError(Exception):
    pass


def load_port_settings(settings, strict: bool = False) -> dict:
    """Label and baud for all 48 ports, defaults filled in.

    ports.json is written only by the root helper. An unreadable or corrupt file gives
    defaults, or PortSettingsError with strict=True (used before saving, so a bad read
    can never wipe the other ports' labels)."""
    out = {p: {"label": "", "baud": DEFAULT_BAUD} for p in ALL}
    try:
        raw = json.loads(settings.ports_json.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return out
    except (OSError, ValueError):
        if strict:
            raise PortSettingsError("cannot read the saved port settings") from None
        return out
    if not isinstance(raw, dict):
        if strict:
            raise PortSettingsError("saved port settings are not valid")
        return out
    # Older files are keyed b1p05; a serialN key wins over the old key for the same port.
    keyed = {}
    for name, v in raw.items():
        new = portnames.from_legacy(name)
        if new is not None and new not in raw:
            keyed[new] = v
    keyed.update({n: v for n, v in raw.items() if n in _NAMES})
    for name, v in keyed.items():
        if not isinstance(v, dict):
            continue
        try:
            out[name]["label"] = validate.label(v.get("label", ""))
        except ValueError:
            pass
        try:
            out[name]["baud"] = validate.baud(v.get("baud", DEFAULT_BAUD))
        except ValueError:
            pass
    return out


def parse_console_u(text: str) -> dict:
    """`console -u` lines (" serial3   up   admin@localhost") -> {port: {state, users}}."""
    out = {}
    for line in text.splitlines():
        f = line.split(None, 2)
        if len(f) < 2 or f[0] not in _NAMES or f[1] not in ("up", "down"):
            continue
        rest = f[2].strip() if len(f) > 2 else ""
        users = [] if rest in ("", "<none>") else \
            [u.strip() for u in rest.split(",") if u.strip()]
        out[f[0]] = {"state": f[1], "users": users}
    return out


def port_table(settings, run=None) -> list:
    """One row per port for /api/ports, for the boards connected (ports under /dev/rs232, the
    same rule as the model number). Board 1 is always listed, so a missing first board shows as
    not connected rather than an empty page. state is "unknown" when console -u fails.
    On a Console Server 48 or 32 each row also has the title of its card ("group")."""
    single = identity.single_board(settings.rs232_dir)
    shown = identity.boards_present(settings.rs232_dir) | {1}
    run = run or subprocess.run
    try:
        r = run(["console", "-u"], capture_output=True, text=True, timeout=3)
        live = parse_console_u(r.stdout or "")
    except (OSError, subprocess.SubprocessError):
        live = None
    cfg = load_port_settings(settings)
    rows = []
    for p in ALL:
        if portnames.board(p) not in shown:
            continue
        if live is None:
            st = {"state": "unknown", "users": []}
        else:
            st = live.get(p, {"state": "down", "users": []})
        rows.append({"port": p, "board": portnames.board(p), "label": cfg[p]["label"],
                     "baud": cfg[p]["baud"], "state": st["state"], "users": st["users"]})
        if single:
            last = 16 * portnames.board(p)
            rows[-1]["group"] = f"Ports P{last - 15:02d}-P{last}"
    return rows
