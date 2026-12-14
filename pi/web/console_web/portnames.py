"""Console names: serial1..serial48. The /dev/rs232 device links keep their b<board>p<jack> names."""
import re

ALL = [f"serial{n}" for n in range(1, 49)]
_NAMES = frozenset(ALL)
_LEGACY = re.compile(r"b([1-3])p(0[1-9]|1[0-6])")


def number(name: str) -> int:
    if name not in _NAMES:
        raise ValueError(f"not a console name: {name!r}")
    return int(name[6:])


def board(name: str) -> int:
    return (number(name) - 1) // 16 + 1


def jack(name: str) -> int:
    return (number(name) - 1) % 16 + 1


def device(name: str) -> str:
    """The /dev/rs232 link name, e.g. serial5 -> b1p05."""
    return f"b{board(name)}p{jack(name):02d}"


def from_legacy(old: str):
    m = _LEGACY.fullmatch(old) if isinstance(old, str) else None
    if not m:
        return None
    return f"serial{(int(m.group(1)) - 1) * 16 + int(m.group(2))}"
