"""A folder and a run() that look like a Raspberry Pi with console server and power boards. Used by test_snmp_data.py and
librenms/test/simulate.py."""
import json
import time
from pathlib import Path
from types import SimpleNamespace

from console_web import snmp_data
from console_web.config import Settings


def board(n, **kw):
    return {"addr": f"0x3{n - 1}", "board": n, "fw": 7, "uptime_s": 86400, "v24": 24.1, "v5": 5.08, "i5_ma": 1430, "v33": 3.31,
            "i33_ma": 640, "in24": {"v": 24.1, "ma": 480, "w": 11.57}, "status": [], "status2": [], "hw_rev": "D",
            "feeds": {"a": True, "b": True, "sense_mv": 2400}, "serial_no": f"TKOC-D-{n:04d}", **kw}


def power_board(n, **kw):
    return {"board": n, "addr": f"0x3{n + 3}", "fw": 1, "status": [], "on": [1, 2, 9], "input_a_ma": 3200, "input_b_ma": 850,
            "v24_mv": 24000, "limit_a": 14.0, "uptime_s": 1000, "wanted": [1, 2, 9], "cycling": [],
            "delay_s": 1.0, "boot_s": 5, **kw}


class FakePi:
    """A folder that looks like the Pi, and run() that answers for the programs on it."""

    def __init__(self, root, boards=2, power=1):
        self.root = Path(root)
        self.settings = Settings(root=self.root)
        self.boards = {f"0x3{n - 1}": board(n) for n in range(1, boards + 1)}
        self.power = [power_board(n) for n in range(1, power + 1)]
        self.conserver, self.down, self.users = True, set(), {"serial3": "kim@localhost"}
        self.throttled, self.temp = "0x0", "48312"
        for d in ("dev/rs232", "etc/console-web", "var/lib/console-web"):
            (self.root / d).mkdir(parents=True, exist_ok=True)
        for b in range(1, boards + 1):
            for p in range(1, 17):
                (self.root / f"dev/rs232/b{b}p{p:02d}").touch()
        self.settings.ports_json.write_text(json.dumps({"serial1": {"label": "Core switch", "baud": 115200}}))

    def run(self, argv, **kw):
        def out(text, code=0):
            return SimpleNamespace(stdout=text, stderr="", returncode=code)
        name = Path(argv[0]).name
        if name == "console":
            if not self.conserver:
                return out("", 1)
            return out("".join(f" serial{i:<10} {'down' if i in self.down else 'up':6} {self.users.get(f'serial{i}', '<none>')}\n"
                               for i in range(1, 49)))
        if name == "vcgencmd":
            return out(f"throttled={self.throttled}\n")
        if name == "hk-status":
            d = self.boards.get(argv[2])
            return out(json.dumps(d)) if d else out(json.dumps({"error": "no answer"}), 1)
        if name == "power-switch":
            return out(json.dumps(self.power))
        raise FileNotFoundError(argv[0])

    def collect(self, seen, memory=None):
        return snmp_data.collect(self.settings, seen, self.run, lambda path: self.temp, memory)

    def write(self, seen, age=0, memory=None):
        snmp_data.write(self.root / "oids.json", self.collect(seen, memory).dump(time.clock_gettime(time.CLOCK_BOOTTIME) - age))
