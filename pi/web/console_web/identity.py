"""Device identity for SNMP sysDescr and LLDP: manufacturer, model from the board count, description."""
import os
import re

MANUFACTURER = "TKOC Computer And Design"
_MODELS = {1: "CON0116", 2: "CON0132", 3: "CON0148"}
_PORT = re.compile(r"b(\d+)p\d+")


def boards_present(rs232_dir) -> set[int]:
    """Board numbers with at least one b<N>p<J> name under /dev/rs232 (the udev names of the jacks)."""
    try:
        names = os.listdir(rs232_dir)
    except OSError:
        return set()
    return {int(m.group(1)) for m in map(_PORT.fullmatch, names) if m}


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
