"""Readings for SNMP: the collector, and the script that answers snmpd."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fake_pi import FakePi, board, power_board

from console_web import power, render, snmp_data, snmp_objects

PI = Path(__file__).resolve().parents[2]
PASS = PI / "snmp" / "console-snmp-pass"
if not PASS.is_file():
    PASS = Path("/usr/local/bin/console-snmp-pass")
MIB = PI / "snmp" / "TKOC-CONSOLE-SERVER-MIB.txt"


@pytest.fixture
def pi(tmp_path):
    return FakePi(tmp_path)


def get(a, name, index=0):
    oid, obj = snmp_objects.OIDS[name]
    row = a.rows.get(oid + (index,))
    if row is None:
        return None
    return {v: k for k, v in obj.syntax.items()}[row[1]] if isinstance(obj.syntax, dict) else row[1]


def test_numbers_never_change():
    """LibreNMS keeps history by these numbers: only add new ones."""
    num = {n: ".".join(map(str, oid[8:])) for n, (oid, _) in snmp_objects.OIDS.items()}
    assert snmp_objects.BASE == (1, 3, 6, 1, 4, 1, 63050, 100)
    assert list(num.items())[:8] == [("csModel", "1.1"), ("csReadingAge", "1.2"), ("csCpuTemperature", "1.3"), ("csPiSupply", "1.4"),
                                     ("csPortsStatus", "2.1"), ("csPortsTotal", "2.2"), ("csPortsUp", "2.3"), ("csPortsInUse", "2.4")]
    assert (num["csPortIndex"], num["csPortUsers"]) == ("2.5.1.1", "2.5.1.6")
    assert (num["csBoardIndex"], num["csBoardFeedStatus"], num["csBoardInputPower"]) == ("3.1.1.1", "3.1.1.10", "3.1.1.18")
    assert (num["csPowerIndex"], num["csPower24V"]) == ("4.1.1.1", "4.1.1.9")
    assert (num["csPowerInputC"], num["csPowerInputD"]) == ("4.1.1.10", "4.1.1.11")
    assert (num["csOutputIndex"], num["csOutputBoard"], num["csOutputNumber"], num["csOutputName"], num["csOutputState"]) == \
        ("5.1.1.1", "5.1.1.2", "5.1.1.3", "5.1.1.4", "5.1.1.5")
    assert snmp_objects.OIDS["csOutputState"][1].syntax == {"on": 1, "off": 2, "offAlert": 3}


@pytest.mark.skipif(not MIB.is_file(), reason="only in the repository")
def test_mib_file_is_up_to_date():
    out = subprocess.run([sys.executable, "-B", "-c", "import sys; sys.path.insert(0, sys.argv[1]); import gen_mib; sys.stdout.write(gen_mib.mib())",
                          str(MIB.parent)], capture_output=True, text=True, check=True).stdout
    assert out == MIB.read_text(encoding="utf-8"), "run pi/snmp/gen_mib.py"


def test_all_well(pi):
    a = pi.collect(set())
    assert get(a, "csModel") == "CON0132" and get(a, "csPiSupply") == "ok" and get(a, "csCpuTemperature") == 483
    assert (get(a, "csPortsStatus"), get(a, "csPortsTotal"), get(a, "csPortsUp"), get(a, "csPortsInUse")) == ("ok", 32, 32, 1)
    assert get(a, "csPortLabel", 1) == "Core switch" and get(a, "csPortBaud", 1) == 115200 and get(a, "csPortUsers", 3) == 1
    assert get(a, "csPortName", 33) is None
    for n in (1, 2):
        for s in ("Status", "24VStatus", "5VStatus", "33VStatus", "FeedStatus", "MeterStatus"):
            assert get(a, "csBoard" + s, n) == "ok"
    assert (get(a, "csBoard24V", 1), get(a, "csBoard5V", 1), get(a, "csBoard33V", 1)) == (24100, 5080, 3310)
    assert (get(a, "csBoardInputCurrent", 1), get(a, "csBoardInputPower", 1), get(a, "csBoardUptime", 1)) == (480, 11570, 8640000)
    assert (get(a, "csPowerStatus", 1), get(a, "csPowerInputA", 1), get(a, "csPowerLimit", 1), get(a, "csPowerOutputsOn", 1)) == ("ok", 3200, 14000, 3)
    assert a.rows[snmp_data.ENTITY + (11, 11)] == ("string", "TKOC-D-0001")


@pytest.mark.parametrize("change,name,value", [
    ({"status": ["V24_LOW"]}, "24VStatus", "low"), ({"status": ["V24_HIGH"]}, "24VStatus", "high"),
    ({"status": ["V5_BAD"]}, "5VStatus", "bad"), ({"status": ["V33_BAD"]}, "33VStatus", "bad"),
    ({"status2": ["FEED_LOST"]}, "FeedStatus", "lost"), ({"status2": ["PWR_IMPLAUSIBLE"]}, "MeterStatus", "bad"),
    ({"status2": ["INA24_FAIL"]}, "MeterStatus", "bad"),
])
def test_problems_of_a_board(pi, change, name, value):
    pi.boards["0x31"].update(change)
    a = pi.collect(set())
    assert get(a, "csBoard" + name, 2) == value and get(a, "csBoardStatus", 2) == "problem" and get(a, "csBoardStatus", 1) == "ok"


def test_normal_flags_are_not_a_problem(pi):
    pi.boards["0x30"].update(status=["RESET_REQ", "ALERT"], feeds={"a": False, "b": True, "sense_mv": 0})
    assert get(pi.collect(set()), "csBoardStatus", 1) == "ok"


def test_no_measurement_is_left_out_not_zero(pi):
    pi.boards["0x30"].update(status=["INA5_FAIL", "INA33_FAIL"], v5=0, v33=0)
    a = pi.collect(set())
    assert get(a, "csBoard5V", 1) is None and get(a, "csBoard33VCurrent", 1) is None and get(a, "csBoard24V", 1) == 24100


def test_old_board_without_the_newer_values(pi):
    """Rev B with firmware 0x03."""
    d = board(1, fw=3, hw_rev=None, in24=None)
    for k in ("feeds", "serial_no"):
        del d[k]
    pi.boards["0x30"] = d
    a = pi.collect(set())
    assert get(a, "csBoardStatus", 1) == "ok" and get(a, "csBoardFirmware", 1) == "0x03"
    for name in ("csBoardFeedStatus", "csBoardInputPower", "csBoardSerial", "csBoardRevision"):
        assert get(a, name, 1) is None


def test_silent_boards(pi):
    seen = set()
    pi.collect(seen)
    del pi.boards["0x31"]
    assert get(pi.collect(seen), "csBoardStatus", 2) == "notAnswering"
    assert get(pi.collect(set()), "csBoardStatus", 2) is None            # never seen since the start
    del pi.boards["0x30"]
    assert get(pi.collect(set()), "csBoardStatus", 1) == "notAnswering"  # board 1 must be there


def test_ports(pi):
    pi.down = {20}
    a = pi.collect(set())
    assert get(a, "csPortsStatus") == "someDown" and get(a, "csPortsUp") == 31 and get(a, "csPortStatus", 20) == "down"
    pi.down = set(range(1, 49))
    assert get(pi.collect(set()), "csPortsStatus") == "someDown"
    pi.conserver = False
    a = pi.collect(set())
    assert get(a, "csPortsStatus") == "serviceDown" and get(a, "csPortStatus", 1) == "unknown" and get(a, "csPortsUp") == 0


def test_pi_and_power(pi):
    pi.throttled, pi.temp = "0x50000", "x"
    m = snmp_data.Memory()
    a = pi.collect(set(), m)
    assert get(a, "csPiSupply") == "ok" and get(a, "csCpuTemperature") is None    # it was low earlier, not now
    pi.throttled = "0x50001"
    pi.power[0]["status"] = ["LIMIT_B"]
    a = pi.collect(set(), m)
    assert get(a, "csPiSupply") == "underVoltage" and get(a, "csPowerLimitStatus", 1) == "reached" and get(a, "csPowerStatus", 1) == "ok"
    pi.power[0]["status"] = ["DRIVER_FAULT"]
    assert get(pi.collect(set(), m), "csPowerStatus", 1) == "problem"
    pi.power = []                                                       # seen before, silent now
    assert get(pi.collect(set(), m), "csPowerStatus", 1) == "notAnswering"


def test_text_is_plain_ascii(pi):
    pi.boards["0x30"]["serial_no"] = "TKOC\nX\u00e6"
    assert get(pi.collect(set()), "csBoardSerial", 1) == "TKOC?X?"


# ---- the script for snmpd

def ask(path, text):
    r = subprocess.run([sys.executable, "-IS", str(PASS), str(path)], input=text, capture_output=True, text=True, timeout=20)
    assert r.returncode == 0 and r.stderr == "", r.stderr
    return r.stdout.splitlines()


def test_pass_get_and_errors(pi):
    pi.write(set())
    f, base = pi.root / "oids.json", ".1.3.6.1.4.1.63050.100"
    assert ask(f, "PING\n") == ["PONG"]
    assert ask(f, f"get\n{base}.1.1.0\n") == [f"{base}.1.1.0", "string", "CON0132"]
    assert ask(f, f"getnext\n{base}\n")[0] == f"{base}.1.1.0"
    assert ask(f, f"get\n{base}\nget\nx\nget\n\ngetnext\n{base}.9\n") == ["NONE"] * 4
    assert ask(f, f"set\n{base}.1.1.0\nstring x\nPING\n") == ["not-writable", "PONG"]
    assert ask(pi.root / "missing", f"get\n{base}.1.1.0\nPING\n") == ["NONE", "PONG"]


def test_pass_walks_everything_once_in_order(pi):
    pi.write(set())
    rows = json.loads((pi.root / "oids.json").read_text())["rows"]
    oids = [tuple(map(int, r[0].split("."))) for r in rows] + [(1, 3, 6, 1, 4, 1, 63050, 100, 1, 2, 0)]
    text = "".join("getnext\n." + ".".join(map(str, o)) + "\n" for o in [(1, 3)] + sorted(oids))
    out = ask(pi.root / "oids.json", text)
    assert out[-1] == "NONE" and [tuple(map(int, x.strip(".").split("."))) for x in out[:-1:3]] == sorted(oids)


def test_pass_age_and_new_readings(pi):
    f = pi.root / "oids.json"
    pi.write(set(), age=400)
    q = "get\n.1.3.6.1.4.1.63050.100.1.2.0\n"
    assert 400 <= int(ask(f, q)[2]) < 420
    p = subprocess.Popen([sys.executable, "-IS", str(PASS), str(f)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        def read():
            p.stdin.write(q)
            p.stdin.flush()
            return int([p.stdout.readline() for _ in range(3)][2])
        assert read() >= 400
        pi.write(set())
        assert read() < 20                                              # the same process sees the new file
        f.write_text("{broken")
        assert read() < 20                                              # and keeps the last good one
    finally:
        p.kill()
        p.wait()


def test_file_is_readable_for_snmpd_and_never_half(pi):
    old = os.umask(0o077)
    try:
        pi.write(set())
    finally:
        os.umask(old)
    assert (pi.root / "oids.json").stat().st_mode & 0o777 == 0o644 and not (pi.root / "oids.new").exists()


def test_loop_goes_on_after_an_error(pi, monkeypatch, caplog):
    n, real = [], snmp_data.collect

    class Stop(BaseException):
        pass

    def collect(settings, seen, memory):
        n.append(1)
        if len(n) < 3:
            raise RuntimeError("bus")
        return real(pi.settings, seen, pi.run, lambda path: pi.temp, memory)

    def sleep(s):
        assert 5 <= s <= 60
        if len(n) == 3:
            raise Stop
    monkeypatch.setattr(snmp_data, "collect", collect)
    monkeypatch.setattr(snmp_data, "OUT", pi.root / "oids.json")
    monkeypatch.setattr(time, "sleep", sleep)
    with pytest.raises(Stop):
        snmp_data.main()
    assert (pi.root / "oids.json").exists() and caplog.text.count("reading failed") == 1


def test_snmpd_conf_points_to_the_script():
    conf = render.snmpd_conf(render.SnmpConfig())
    assert "pass_persist .1.3.6.1.4.1.63050.100 /usr/local/bin/console-snmp-pass" in conf and "sysObjectID .1.3.6.1.4.1.63050.100" in conf


def test_power_switch_32_is_one_row(pi):
    both = {**power_board(1), "model": 32, "on": [1, 17, 32], "input_c_ma": 1500, "input_d_ma": 0, "missing": []}
    pi.power = [both]
    m = snmp_data.Memory()
    a = pi.collect(set(), m)
    assert (get(a, "csPowerStatus", 1), get(a, "csPowerOutputsOn", 1), get(a, "csPowerInputC", 1), get(a, "csPowerInputD", 1)) == ("ok", 3, 1500, 0)
    assert get(a, "csPowerStatus", 2) is None and any("Power Switch 32, board 1" in str(v) for v in a.rows.values())
    pi.power = [{**both, "status": ["LIMIT_D"]}]
    assert get(pi.collect(set(), m), "csPowerLimitStatus", 1) == "reached"
    pi.power = [{**both, "missing": list(range(17, 33)), "input_c_ma": None, "input_d_ma": None}]        # half of it is silent
    a = pi.collect(set(), m)
    assert get(a, "csPowerStatus", 1) == "problem" and get(a, "csPowerInputC", 1) is None
    pi.power = []
    assert get(pi.collect(set(), m), "csPowerStatus", 1) == "notAnswering" and get(pi.collect(set(), m), "csPowerStatus", 2) is None


def test_power_switch_16_has_no_inputs_c_and_d(pi):
    a = pi.collect(set())
    assert get(a, "csPowerInputB", 1) == 850 and get(a, "csPowerInputC", 1) is None and get(a, "csPowerInputD", 1) is None


def test_outputs_and_names(pi):
    pi.settings.power_json.write_text(json.dumps({"1": ["core-sw"] + [""] * 15}))
    a = pi.collect(set())
    assert (get(a, "csOutputBoard", 101), get(a, "csOutputNumber", 101), get(a, "csOutputName", 101)) == (1, 1, "core-sw")
    assert get(a, "csOutputState", 101) == "on" and get(a, "csOutputState", 103) == "off"
    assert get(a, "csOutputState", 116) == "off" and get(a, "csOutputState", 117) is None


def test_fault_alerts_only_when_ticked_after_three_readings(pi):
    power.save_names(pi.settings, 1, [""] * 16, [False, True, False] + [False] * 13)
    pi.power[0].update(on=[1], wanted=[1, 2, 3])          # 2 ticked, 3 not: both off by fault
    m = snmp_data.Memory()
    assert get(pi.collect(set(), m), "csOutputState", 102) == "off"
    assert get(pi.collect(set(), m), "csOutputState", 102) == "off"     # default settings: 3 readings
    a = pi.collect(set(), m)
    assert get(a, "csOutputState", 102) == "offAlert" and get(a, "csOutputState", 103) == "off"


def test_fault_count_restarts(pi):                          # Review Focus 4
    power.save_names(pi.settings, 1, [""] * 16, [False, True] + [False] * 14)
    m = snmp_data.Memory()
    pi.power[0].update(on=[1], wanted=[1, 2]); pi.collect(set(), m); pi.collect(set(), m)
    pi.power[0].update(on=[1, 2], wanted=[1, 2]); pi.collect(set(), m)
    pi.power[0].update(on=[1], wanted=[1, 2]); pi.collect(set(), m)
    assert get(pi.collect(set(), m), "csOutputState", 102) == "off"


def test_cycle_and_deliberate_off_never_alert(pi):         # Review Focus 3
    power.save_names(pi.settings, 1, [""] * 16, [True] * 16)
    pi.power[0].update(on=[1], wanted=[1, 2], cycling=[2])
    m = snmp_data.Memory()
    pi.collect(set(), m); pi.collect(set(), m)
    a = pi.collect(set(), m)
    assert get(a, "csOutputState", 102) == "off" and get(a, "csOutputState", 105) == "off"   # 5: not wanted


def test_power_boards_only_when_seen_since_start(pi):      # Review Focus 5
    m = snmp_data.Memory()
    pi.collect(set(), m)
    pi.power = []
    a = pi.collect(set(), m)
    assert get(a, "csPowerStatus", 1) == "notAnswering" and get(a, "csOutputState", 101) is None
    assert get(pi.collect(set(), snmp_data.Memory()), "csPowerStatus", 1) is None       # after a restart
    power.forget(pi.settings, 1)
    assert get(pi.collect(set(), m), "csPowerStatus", 1) is None                        # Forget: at once


def test_silent_half_of_a_32_has_no_output_rows(pi):
    pi.power = [{**power_board(1), "model": 32, "on": [1], "wanted": [1], "missing": list(range(17, 33))}]
    a = pi.collect(set())
    assert get(a, "csOutputState", 116) == "off" and get(a, "csOutputState", 117) is None


def test_slow_turn_on_queue_waits_longer(pi):
    """A board that waits 60 s after power-up and 10 s between outputs may need (60 + 1 + 64 * 10) s before its
    last output is on: 13 readings."""
    power.save_names(pi.settings, 1, [""] * 16, [False, True] + [False] * 14)
    pi.power[0].update(on=[1], wanted=[1, 2], boot_s=60, delay_s=10.0)
    m = snmp_data.Memory()
    for _ in range(12):
        assert get(pi.collect(set(), m), "csOutputState", 102) == "off"
    assert get(pi.collect(set(), m), "csOutputState", 102) == "offAlert"


@pytest.mark.parametrize("bad", [{"boot_s": None, "delay_s": "x"}, {"boot_s": True, "delay_s": float("nan")}])
def test_fault_readings_without_the_settings(pi, bad):
    for key in ("boot_s", "delay_s"):
        pi.power[0].pop(key)
    assert snmp_data._readings(pi.power[0]) == 3              # firmware defaults: 5 s and 1.0 s
    assert snmp_data._readings({**pi.power[0], **bad}) == 3
    assert snmp_data._readings({**pi.power[0], "boot_s": 255, "delay_s": 10.0}) == 16


def test_fault_count_starts_again_after_a_silent_half(pi):
    power.save_names(pi.settings, 1, [""] * 32, [False] * 16 + [True] * 16)
    both = {**power_board(1), "model": 32, "on": [1], "wanted": [1, 17], "missing": []}
    m = snmp_data.Memory()
    pi.power = [both]
    pi.collect(set(), m); pi.collect(set(), m)
    pi.power = [{**both, "missing": list(range(17, 33))}]
    pi.collect(set(), m)
    assert (1, 17) not in m.faults
    pi.power = [both]
    assert get(pi.collect(set(), m), "csOutputState", 117) == "off"
    assert get(pi.collect(set(), m), "csOutputState", 117) == "off"
    assert get(pi.collect(set(), m), "csOutputState", 117) == "offAlert"
    pi.power = [{**power_board(1), "wanted": [1, 2, 9]}]                # now a board of 16
    pi.collect(set(), m)
    assert all(o <= 16 for b, o in m.faults)
