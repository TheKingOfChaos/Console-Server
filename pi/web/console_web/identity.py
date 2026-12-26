"""Device identity for SNMP sysDescr and LLDP: manufacturer, model from the board count, description."""
import os
import re
from pathlib import Path

MANUFACTURER = "TKOC Computer And Design"
_MODELS = {1: "CON0116", 2: "CON0132", 3: "CON0148"}
_PORT = re.compile(r"b(\d+)p\d+")
_JACK48 = re.compile(r"p(\d\d)")


def boards_in(names) -> set[int]:
    """Board numbers among b<N>p<J> names (the udev names of the jacks)."""
    return {int(m.group(1)) for m in map(_PORT.fullmatch, names) if m}


def jacks48_in(names) -> set[int]:
    """Jack numbers among p<J> names (/dev/rs232-48, Console Server 48 only)."""
    return {int(m.group(1)) for m in map(_JACK48.fullmatch, names) if m}


def single48(rs232_dir) -> bool:
    """True on a Console Server 48. Its 48 ports have the /dev/rs232 names of boards 1-3; the udev rules
    also list them in /dev/rs232-48."""
    try:
        return bool(jacks48_in(os.listdir(Path(rs232_dir).with_name("rs232-48"))))
    except OSError:
        return False


def boards_present(rs232_dir) -> set[int]:
    """Board numbers with at least one name under /dev/rs232. A Console Server 48 counts as all three, also
    when some of its serial chips are missing."""
    if single48(rs232_dir):
        return {1, 2, 3}
    try:
        return boards_in(os.listdir(rs232_dir))
    except OSError:
        return set()


def board_count(rs232_dir) -> int:
    """Distinct b<N> names under /dev/rs232."""
    return len(boards_present(rs232_dir))


def model(boards: int) -> str:
    """CON0116 / CON0132 / CON0148 for 1 / 2 / 3 boards; more than 3 is CON0148; none is ""."""
    if boards <= 0:
        return ""
    return _MODELS.get(boards, _MODELS[3])


def description(override: str, model_name: str) -> str:
    """The field if set, else "TKOC Computer And Design <model> console server"."""
    if override:
        return override
    return " ".join(x for x in (MANUFACTURER, model_name, "console server") if x)
