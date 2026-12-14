"""Console names: serial1..serial48. The /dev/rs232 device links keep their b<board>p<jack> names."""
import re
from pathlib import Path

ALL = [f"serial{n}" for n in range(1, 49)]
_NAMES = frozenset(ALL)
_LEGACY = re.compile(r"b([1-3])p(0[1-9]|1[0-6])")
_LEGACY_LOG = re.compile(r"(b[1-3]p(?:0[1-9]|1[0-6]))(\.log(?:\..*)?)")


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


def rename_legacy_logs(log_dir) -> int:
    """Rename conserver logs of b1p05-named consoles to serialN (b1p05.log.1 -> serial5.log.1).

    Regular files only; an existing destination is never overwritten (the old file stays).
    Safe to run again. Returns how many files were renamed."""
    log_dir = Path(log_dir)
    if not log_dir.is_dir():
        return 0
    renamed = 0
    for f in sorted(log_dir.iterdir()):
        m = _LEGACY_LOG.fullmatch(f.name)
        if not m or f.is_symlink() or not f.is_file():
            continue
        dest = log_dir / (from_legacy(m.group(1)) + m.group(2))
        if dest.exists() or dest.is_symlink():
            continue
        f.rename(dest)
        renamed += 1
    return renamed
