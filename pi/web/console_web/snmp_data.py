"""console-snmp.service: reads the boards, ports and power boards once a minute and writes the answers for snmpd to
/run/console-snmp/oids.json. snmpd gets them from there with console-snmp-pass, so an SNMP question never waits for
a board and snmpd needs no rights on the hardware."""
import json
import logging
import math
import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import housekeeping, identity, ports, power, status
from .config import get_settings
from .snmp_objects import OIDS

log = logging.getLogger("console_web.snmp")
INTERVAL = 60
OUT = Path("/run/console-snmp/oids.json")
TYPES = {"DisplayString": "string", "Integer32": "integer", "Gauge32": "gauge", "TimeTicks": "timeticks"}
ENTITY = (1, 3, 6, 1, 2, 1, 47, 1, 1, 1, 1)     # entPhysicalEntry
METER_FAULTS = {"INA5_FAIL", "INA33_FAIL", "INA24_FAIL", "PWR_IMPLAUSIBLE"}
POWER_DEFAULTS = {"boot_s": 5, "delay_s": 1.0}    # the Power Switch firmware's defaults (power-16/firmware/src/power.h)


@dataclass
class Memory:
    """What the service remembers from one reading to the next."""
    power: set[int] = field(default_factory=set)                        # power boards that answered since the start
    faults: dict[tuple[int, int], int] = field(default_factory=dict)    # (board, output) -> readings in a row off by fault


def _text(v) -> str:
    return "".join(c if " " <= c <= "~" else "?" for c in str(v))[:255]


class Answers:
    """The rows, by OID. A value of None is left out."""

    def __init__(self):
        self.rows = {}

    def put(self, name: str, value, index: int = 0) -> None:
        if value is None:
            return
        oid, obj = OIDS[name]
        if isinstance(obj.syntax, dict):
            kind, value = "integer", obj.syntax[value]
        else:
            kind = TYPES[obj.syntax.split(" (")[0]]
            value = _text(value) if kind == "string" else round(value)
            if kind in ("gauge", "timeticks"):
                value = max(0, value) % 2 ** 32
        self.rows[oid + (index,)] = (kind, value)

    def entity(self, index: int, parent: int, kind: int, pos: int, descr: str, name: str, model: str,
               hw=None, fw=None, serial=None) -> None:
        for col, typ, value in ((2, "string", descr), (3, "objectid", "." + ".".join(map(str, OIDS["csModel"][0][:8]))),
                                (4, "integer", parent), (5, "integer", kind), (6, "integer", pos), (7, "string", name),
                                (8, "string", hw or ""), (9, "string", fw or ""), (11, "string", serial or ""),
                                (12, "string", identity.MANUFACTURER), (13, "string", model), (16, "integer", 1)):
            self.rows[ENTITY + (col, index)] = (typ, _text(value) if typ == "string" else value)

    def dump(self, now: float) -> str:
        return json.dumps({"time": now, "rows": [[".".join(map(str, o)), k, v] for o, (k, v) in sorted(self.rows.items())]})


def _hex(v):
    return f"0x{v:02x}" if isinstance(v, int) else None


def _board(a: Answers, d: dict, single: int) -> None:
    n = d["board"]
    if "error" in d:
        a.put("csBoardStatus", "notAnswering", n)
        a.entity(10 + n, 1, 9, n, f"Board {n}, not answering", f"Board {n}", "")
        return
    st = set(d["status"]) | set(d["status2"])
    v24 = "low" if "V24_LOW" in st else "high" if "V24_HIGH" in st else "ok"
    v5, v33 = ("bad" if x in st else "ok" for x in ("V5_BAD", "V33_BAD"))
    feed = "lost" if "FEED_LOST" in st else "ok"
    meter = "bad" if st & METER_FAULTS else "ok"
    a.put("csBoardStatus", "ok" if (v24, v5, v33, feed, meter) == ("ok",) * 5 else "problem", n)
    a.put("csBoardRevision", d.get("hw_rev"), n)
    a.put("csBoardFirmware", _hex(d["fw"]), n)
    a.put("csBoardSerial", d.get("serial_no"), n)
    a.put("csBoardUptime", d["uptime_s"] * 100, n)
    a.put("csBoard24VStatus", v24, n)
    a.put("csBoard5VStatus", v5, n)
    a.put("csBoard33VStatus", v33, n)
    a.put("csBoardFeedStatus", feed if d.get("feeds") else None, n)
    a.put("csBoardMeterStatus", meter, n)
    a.put("csBoard24V", d["v24"] * 1000, n)
    if "INA5_FAIL" not in st:                           # else the registers hold no measurement
        a.put("csBoard5V", d["v5"] * 1000, n)
        a.put("csBoard5VCurrent", d["i5_ma"], n)
    if "INA33_FAIL" not in st:
        a.put("csBoard33V", d["v33"] * 1000, n)
        a.put("csBoard33VCurrent", d["i33_ma"], n)
    if d.get("in24") and "INA24_FAIL" not in st:
        a.put("csBoardInputCurrent", d["in24"]["ma"], n)
        a.put("csBoardInputPower", d["in24"]["w"] * 1000, n)
    kind = f"Console Server {single or 16}"
    a.entity(10 + n, 1, 9, n, f"{kind}, board {n}", f"Board {n}", kind, d.get("hw_rev"), _hex(d["fw"]), d.get("serial_no"))


def _readings(d: dict) -> int:
    """How many readings in a row an output must be off by fault before it is offAlert. The firmware turns the
    wanted outputs on one by one: after power-up it waits boot_s (+ 1 s), each linked board waits for the boards
    before it (at most 64 outputs, one every delay_s), then its own outputs come on one every delay_s."""
    def setting(key):
        v = d.get(key)
        ok = isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0
        return v if ok else POWER_DEFAULTS[key]
    return max(3, math.ceil((setting("boot_s") + 1 + 64 * setting("delay_s")) / INTERVAL) + 1)


def _power(a: Answers, d: dict, memory: Memory) -> None:
    n = d["board"]
    kind = f"Power Switch {d.get('model', 16)}"
    if d.get("error"):
        if n in memory.power:                           # a board that was never seen since the start is not shown
            a.put("csPowerStatus", "notAnswering", n)
            a.entity(20 + n, 1, 9, 10 + n, f"{kind}, board {n}, not answering", f"Power board {n}", kind)
        return
    memory.power.add(n)
    st = set(d["status"])
    a.put("csPowerStatus", "problem" if st & {"V24_LOW", "DRIVER_FAULT"} or d.get("missing") else "ok", n)
    a.put("csPowerLimitStatus", "reached" if st & {"LIMIT_A", "LIMIT_B", "LIMIT_C", "LIMIT_D"} else "ok", n)
    a.put("csPowerFirmware", _hex(d["fw"]), n)
    a.put("csPowerInputA", d["input_a_ma"], n)
    a.put("csPowerInputB", d["input_b_ma"], n)
    a.put("csPowerLimit", d["limit_a"] * 1000, n)
    a.put("csPowerOutputsOn", len(d["on"]), n)
    a.put("csPower24V", d["v24_mv"], n)
    a.put("csPowerInputC", d.get("input_c_ma"), n)
    a.put("csPowerInputD", d.get("input_d_ma"), n)
    a.entity(20 + n, 1, 9, 10 + n, f"{kind}, board {n}", f"Power board {n}", kind, None, _hex(d["fw"]))
    on, wanted, cycling = set(d["on"]), set(d.get("wanted", ())), set(d.get("cycling", ()))
    model, needed = d.get("model", 16), _readings(d)
    memory.faults = {k: c for k, c in memory.faults.items() if k[0] != n or k[1] <= model}
    for o in range(1, model + 1):
        key = (n, o)
        if o in d.get("missing", []):                   # the count starts again when the half answers
            memory.faults.pop(key, None)
            continue
        if o in wanted and o not in on and o not in cycling:
            memory.faults[key] = memory.faults.get(key, 0) + 1
        else:
            memory.faults.pop(key, None)
        index = n * 100 + o
        a.put("csOutputBoard", n, index)
        a.put("csOutputNumber", o, index)
        a.put("csOutputName", d["names"][o - 1], index)
        a.put("csOutputState", "on" if o in on else "offAlert" if d["alerts"][o - 1] and memory.faults.get(key, 0) >= needed else "off", index)


def _pi(run, read) -> tuple:
    try:
        temp = int(read(Path("/sys/class/thermal/thermal_zone0/temp"))) / 100
    except (OSError, ValueError):
        temp = None
    try:
        raw = run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=3).stdout
        low = "under-voltage" in status.decode_throttled(int(raw.strip().split("=", 1)[1], 16))["now"]
        return temp, "underVoltage" if low else "ok"
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return temp, None


def collect(settings, seen: set, run=subprocess.run, read=Path.read_text, memory: Memory | None = None) -> Answers:
    """`seen`: numbers of the boards that have answered since the start; kept by the caller. `memory`: the same for
    the power boards and the fault counts."""
    memory = memory or Memory()
    a = Answers()
    single = identity.single_board(settings.rs232_dir)
    model = identity.model(identity.board_count(settings.rs232_dir))
    a.put("csModel", model)
    temp, supply = _pi(run, read)
    a.put("csCpuTemperature", temp)
    a.put("csPiSupply", supply)
    a.entity(1, 0, 3, -1, identity.description("", model), "Console server", model)

    rows = ports.port_table(settings, run)
    up = sum(r["state"] == "up" for r in rows)
    # no answer, or an answer without a single port: the service is down, not the ports
    known = up or any(r["state"] == "down" for r in rows) and _conserver_answers(run)
    a.put("csPortsStatus", "serviceDown" if not known else "ok" if up == len(rows) else "someDown")
    a.put("csPortsTotal", len(rows))
    a.put("csPortsUp", up)
    a.put("csPortsInUse", sum(bool(r["users"]) for r in rows))
    for r in rows:
        n = int(r["port"].removeprefix("serial"))
        a.put("csPortName", r["port"], n)
        a.put("csPortLabel", r["label"], n)
        a.put("csPortStatus", r["state"] if known else "unknown", n)
        a.put("csPortBaud", r["baud"], n)
        a.put("csPortUsers", len(r["users"]), n)

    boards = {d["board"]: d for d in housekeeping.read_boards(run, settings.hk_status)}
    seen.update(n for n, d in boards.items() if "error" not in d)
    for n in sorted(seen | set(boards)):
        _board(a, boards.get(n, {"board": n, "error": "not answering"}), single)
    power_boards = power.read_boards(settings, run)["boards"]
    for d in power_boards:
        _power(a, d, memory)
    answering = {d["board"] for d in power_boards if "error" not in d}
    memory.faults = {k: c for k, c in memory.faults.items() if k[0] in answering}
    return a


def _conserver_answers(run) -> bool:
    try:
        return bool(ports.parse_console_u(run(["console", "-u"], capture_output=True, text=True, timeout=3).stdout or ""))
    except (OSError, subprocess.SubprocessError):
        return False


def write(path: Path, text: str) -> None:
    tmp = path.with_suffix(".new")
    tmp.write_text(text, encoding="utf-8")
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    settings, seen, memory, failed = get_settings(), set(), Memory(), None
    while True:
        started = time.monotonic()
        try:
            # the boot clock: NTP may set the time of day
            write(OUT, collect(settings, seen, memory=memory).dump(time.clock_gettime(time.CLOCK_BOOTTIME)))
            failed = None
        except Exception as e:  # noqa: BLE001 - go on; csReadingAge shows it
            if repr(e) != failed:                       # once, not every minute
                log.exception("reading failed")
            failed = repr(e)
        time.sleep(max(5, INTERVAL - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
