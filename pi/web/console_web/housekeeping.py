"""Housekeeping boards: read hk-status --json, send board commands, set board numbers."""
import json
import subprocess
import threading

ADDRS = ("0x30", "0x31", "0x32")
COMMANDS = ("reset", "reset-hub", "reset-ftdi", "clear-alert")
HK = "/usr/local/bin/hk-status"
_config_lock = threading.Lock()


class HkCommandError(Exception):
    pass


def _short(text: str) -> str:
    return " ".join(str(text).split())[:200] or "not answering"


def _read_one(run, hk, addr: str) -> dict:
    """One board's JSON, or {"addr", "error"} for any failure (never raises)."""
    try:
        r = run([str(hk), "--json", addr], capture_output=True, text=True, timeout=3)
    except subprocess.TimeoutExpired:
        return {"addr": addr, "error": "not answering (timeout)"}
    except OSError as e:
        return {"addr": addr, "error": _short(f"cannot run hk-status: {e}")}
    try:
        data = json.loads(r.stdout or "")
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return {"addr": addr, "error": "not answering (no valid reply)"}
    if data.get("error") is not None:
        return {"addr": addr, "error": _short(data["error"])}
    if r.returncode != 0:
        return {"addr": addr, "error": "not answering (hk-status failed)"}
    return data


def read_boards(run=subprocess.run, hk=HK) -> list[dict]:
    """Board 1 always yields a card (with "error" if silent); boards 2/3 only when they answer.

    Sequential on purpose: all boards share one I2C bus.
    """
    boards = []
    for i, addr in enumerate(ADDRS):
        d = _read_one(run, hk, addr)
        if "error" in d:
            if i:
                continue
            d["board"] = 1
        boards.append(d)
    return boards


def firmware(boards: list[dict]) -> list[dict]:
    """Per board for the Status page: firmware as "0x03", the USERROW revision, or the error."""
    out = []
    for b in boards:
        fw = b.get("fw")
        rev = b.get("hw_rev")
        out.append({"board": b.get("board"),
                    "fw": f"0x{fw:02x}" if isinstance(fw, int) and not isinstance(fw, bool) else None,
                    "hw_rev": rev if isinstance(rev, str) and rev else None,
                    "error": b.get("error")})
    return out


def send_command(addr: str, cmd: str, run=subprocess.run, hk=HK) -> None:
    try:
        r = run([str(hk), addr, cmd], capture_output=True, text=True, timeout=5)
    except subprocess.TimeoutExpired:
        raise HkCommandError("board did not answer in time") from None
    except OSError:
        raise HkCommandError("hk-status could not be run") from None
    if r.returncode != 0:
        raise HkCommandError("board did not accept the command")


def configure(*args: str, run=subprocess.run, hk=HK):
    """Board numbers: hk-status --json list | blink ID | set-board ID N | swap-boards ID ID |
    set-serial ID TKOC-D-0001 (once per board, never changed). One at a time;
    changing a number takes up to about ten seconds (the board also rewrites its USB hub's memory)."""
    if not _config_lock.acquire(blocking=False):
        raise HkCommandError("another board change is still running")
    try:
        r = run([str(hk), "--json", *args], capture_output=True, text=True, timeout=40)
    except subprocess.TimeoutExpired:
        raise HkCommandError("the boards did not answer in time") from None
    except OSError:
        raise HkCommandError("hk-status could not be run") from None
    finally:
        _config_lock.release()
    try:
        data = json.loads(r.stdout or "")
    except ValueError:
        raise HkCommandError("hk-status gave no valid reply (is it up to date?)") from None
    if isinstance(data, dict) and data.get("error"):
        raise HkCommandError(_short(data["error"]))
    if r.returncode != 0:
        raise HkCommandError("hk-status failed")
    return data
