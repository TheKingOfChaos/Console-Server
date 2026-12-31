"""Device identity for SNMP sysDescr and LLDP: manufacturer, model from the board count, description."""
import os
import re
from pathlib import Path

MANUFACTURER = "TKOC Computer And Design"
_MODELS = {1: "CON0116", 2: "CON0132", 3: "CON0148"}
_PORT = re.compile(r"b(\d+)p\d+")
SINGLE = (48, 32)              # boards with all their ports on one: /dev/rs232-48, /dev/rs232-32
_JACK = re.compile(r"p(\d\d)")


def boards_in(names) -> set[int]:
    """Board numbers among b<N>p<J> names (the udev names of the jacks)."""
    return {int(m.group(1)) for m in map(_PORT.fullmatch, names) if m}


def jacks_in(names) -> set[int]:
    """Jack numbers among p<J> names (/dev/rs232-48 or -32, Console Server 48 and 32 only)."""
    return {int(m.group(1)) for m in map(_JACK.fullmatch, names) if m}


def single_board(rs232_dir) -> int:
    """48 or 32 on a Console Server 48 or 32, else 0. Their ports have the /dev/rs232 names of boards 1-3 or
    1-2; the udev rules also list them in /dev/rs232-48 or /dev/rs232-32."""
    for n in SINGLE:
        try:
            if jacks_in(os.listdir(Path(rs232_dir).with_name(f"rs232-{n}"))):
                return n
        except OSError:
            pass
    return 0


def boards_present(rs232_dir) -> set[int]:
    """Board numbers with at least one name under /dev/rs232. A Console Server 48 counts as all three
    and a 32 as two, also when some of its serial chips are missing."""
    single = single_board(rs232_dir)
    if single:
        return set(range(1, single // 16 + 1))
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
