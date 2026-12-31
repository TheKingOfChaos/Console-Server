"""Read-only system status for the status page. No secrets are collected."""
import os
import platform
import re
import shutil
import socket
import subprocess
from pathlib import Path

from . import identity

SERVICES = ["conserver-server", "snmpd", "console-web", "console-hk.timer"]
RS232 = "/dev/rs232"
RS232_SINGLE = {n: f"/dev/rs232-{n}" for n in identity.SINGLE}  # only on a Console Server 48 or 32
BOARDS = (1, 2, 3)
_NOW = {0: "under-voltage", 1: "arm freq capped", 2: "throttled", 3: "soft temp limit"}


def decode_throttled(value: int) -> dict:
    return {
        "now": [n for b, n in _NOW.items() if value >> b & 1],
        "since_boot": [n for b, n in _NOW.items() if value >> (b + 16) & 1],
    }


def usb_boards(names) -> dict:
    """FT4232H clusters per board (4 on a fully working board), from the b<board>p<jack> names: four jacks
    each. Boards with none are left out, except board 1, so a missing first board still shows as 0 of 4."""
    found = {b: set() for b in BOARDS}
    for name in names:
        m = re.fullmatch(r"b(\d+)p(\d+)", name)
        if m and int(m.group(1)) in found:
            found[int(m.group(1))].add((int(m.group(2)) - 1) // 4)
    return {b: len(s) for b, s in found.items() if s or b == 1}


def usb_chips(names, ports=48) -> dict | None:
    """CH348L chips with a port, of the six on a Console Server 48 or the four on a 32; None without a name."""
    jacks = identity.jacks_in(names)
    return {"found": len({(j - 1) // 8 for j in jacks}), "of": ports // 8} if jacks else None


def _safe(fn):
    try:
        return fn()
    except Exception:
        return None


def collect(run=subprocess.run, read=Path.read_text, listdir=os.listdir) -> dict:
    def rd(path: str) -> str:
        return read(Path(path))

    def cmd(*args: str) -> str:
        r = run(list(args), capture_output=True, text=True, timeout=3)
        return r.stdout or ""

    single, chips = next(((n, c) for n, d in RS232_SINGLE.items() if (c := _safe(lambda: usb_chips(listdir(d), n)))), (0, None))

    def usb():
        return {"boards": {}, "chips": chips} if chips else {"boards": usb_boards(listdir(RS232))}

    def model():
        """The product model from the boards present (as SNMP and LLDP report it), not the Pi's."""
        return identity.model(single // 16 if single else len(identity.boards_in(listdir(RS232)))) or None

    def os_name():
        m = re.search(r'^PRETTY_NAME="?([^"\n]*)"?', rd("/etc/os-release"), re.M)
        return m.group(1) if m else None

    def load():
        return [float(x) for x in rd("/proc/loadavg").split()[:3]]

    def mem():
        kb = {}
        for line in rd("/proc/meminfo").splitlines():
            k, _, v = line.partition(":")
            kb[k] = int(v.split()[0])
        return {"total_kb": kb["MemTotal"], "available_kb": kb["MemAvailable"]}

    def disk():
        u = shutil.disk_usage("/")
        return {"total": u.total, "used": u.used, "free": u.free}

    def throttled():
        raw = cmd("vcgencmd", "get_throttled").strip().split("=", 1)[1]
        return {"raw": raw, **decode_throttled(int(raw, 16))}

    def net():
        out = cmd("nmcli", "-t", "-f", "GENERAL.HWADDR,IP4.ADDRESS,IP4.GATEWAY,IP4.DNS",
                  "dev", "show", "eth0")
        n = {"address": None, "gateway": None, "dns": [], "mac": None, "speed": None}
        for line in out.splitlines():
            key, _, val = line.partition(":")
            val = val.replace("\\:", ":")
            if key == "GENERAL.HWADDR":
                n["mac"] = val
            elif key.startswith("IP4.ADDRESS") and n["address"] is None:
                n["address"] = val
            elif key == "IP4.GATEWAY":
                n["gateway"] = val or None
            elif key.startswith("IP4.DNS"):
                n["dns"].append(val)
        n["speed"] = _safe(lambda: int(rd("/sys/class/net/eth0/speed").strip()))
        return n

    def services():
        lines = cmd("systemctl", "is-active", *SERVICES).split()
        return {u: (lines[i] if i < len(lines) else None) for i, u in enumerate(SERVICES)}

    return {
        "manufacturer": identity.MANUFACTURER,
        "model": _safe(model),
        "hostname": _safe(socket.gethostname),
        "os": _safe(os_name),
        "kernel": _safe(platform.release),
        "uptime_s": _safe(lambda: int(float(rd("/proc/uptime").split()[0]))),
        "load": _safe(load),
        "cpu_temp_c": _safe(lambda: round(int(rd("/sys/class/thermal/thermal_zone0/temp")) / 1000, 1)),
        "cpu_mhz": _safe(lambda: round(int(cmd("vcgencmd", "measure_clock", "arm")
                                           .strip().split("=")[1]) / 1e6)),
        "mem": _safe(mem),
        "disk": _safe(disk),
        "throttled": _safe(throttled),
        "net": _safe(net),
        "ntp_synced": _safe(lambda: cmd("timedatectl", "show", "-p", "NTPSynchronized")
                            .strip().split("=")[1] == "yes"),
        "services": _safe(services),
        "usb": _safe(usb),
    }
