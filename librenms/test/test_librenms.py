"""The LibreNMS files against the MIB, and the simulated console server with a real snmpd (when it is installed).

    python3 -m pytest librenms/test
"""
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).resolve().parent
LIB = HERE.parent
sys.path[:0] = [str(HERE), str(LIB)]
import alert_rules  # noqa: E402
import simulate  # noqa: E402
from console_web.snmp_objects import OIDS  # noqa: E402

DISCOVERY = yaml.safe_load((LIB / "os_discovery/consoleserver.yaml").read_text())
SENSORS = [(cls, s) for cls, v in DISCOVERY["modules"]["sensors"].items() for s in v["data"]]
SNMPD = os.environ.get("SNMPD") or shutil.which("snmpd", path=os.environ["PATH"] + ":/usr/sbin")


def name(s):
    return s.get("value", s["oid"]).split("::")[1]


def test_detection_comes_before_rf_power_monitor():
    d = yaml.safe_load((LIB / "os_detection/consoleserver.yaml").read_text())
    assert d["os"] == "consoleserver" < "rfpowermonitor"
    assert d["discovery"] == [{"sysObjectID": ["." + ".".join(map(str, OIDS["csModel"][0][:8]))]}]


@pytest.mark.parametrize("cls,s", SENSORS, ids=[name(s) for _, s in SENSORS])
def test_sensor_matches_the_mib(cls, s):
    oid, obj = OIDS[name(s)]
    assert s["num_oid"] == "." + ".".join(map(str, oid)) + ".{{ $index }}"
    assert s["index"] == name(s) + ".{{ $index }}"
    if cls == "state":
        assert s["state_name"] == name(s)
        assert {x["descr"]: x["value"] for x in s["states"]} == obj.syntax
    else:
        assert obj.units[:1] != "m" or s["divisor"] == 1000
        assert "low_limit" in s and "high_limit" in s       # else LibreNMS makes its own from the first reading


def test_alert_rules_use_sensors_that_exist():
    text = repr(alert_rules.BOARD_RULES)
    used = set(re.findall(r"\b(cs[A-Z]\w+)", text))
    assert used and used <= {name(s) for _, s in SENSORS}
    assert len({r["name"] for r in alert_rules.BOARD_RULES}) == len(alert_rules.BOARD_RULES)


@pytest.mark.skipif(not SNMPD, reason="snmpd is not installed")
def test_real_snmpd_gives_every_value(tmp_path):
    pi = simulate.FakePi(tmp_path)
    pi.write(set())
    port = 20000 + os.getpid() % 20000
    p = simulate.start_snmpd(tmp_path, port)
    try:
        walk = ["snmpwalk", "-v2c", "-c", "demo-comm1", "-On", "-m", "", f"127.0.0.1:{port}"]
        for _ in range(50):
            r = subprocess.run([*walk, ".1.3.6.1.2.1.1.2.0"], capture_output=True, text=True)
            if "63050.100" in r.stdout:
                break
            time.sleep(0.2)
        out = subprocess.run([*walk, ".1.3.6.1.4.1.63050.100"], capture_output=True, text=True, timeout=30).stdout
        got = {line.split(" = ")[0] for line in out.splitlines()}
        rows = pi.collect(set()).rows
        want = {"." + ".".join(map(str, o)) for o in rows if o[:7] == (1, 3, 6, 1, 4, 1, 63050)} | {".1.3.6.1.4.1.63050.100.1.2.0"}
        assert got == want
        entity = subprocess.run([*walk, ".1.3.6.1.2.1.47"], capture_output=True, text=True, timeout=30).stdout
        assert "TKOC-D-0002" in entity
    finally:
        p.terminate()
        p.wait()


def test_power_outputs_sensor_and_rule():
    s = next(s for c, s in SENSORS if c == "state" and name(s) == "csOutputState")
    assert s["oid"] == "TKOC-CONSOLE-SERVER-MIB::csOutputTable"
    assert {x["descr"]: x["generic"] for x in s["states"]} == {"on": 0, "off": 0, "offAlert": 2}
    assert "csOutputBoard" in s["group"] and "csOutputName" in s["descr"]
    rule = next(r for r in alert_rules.BOARD_RULES if r["name"] == "Console Server: power output off")
    assert rule["severity"] == "critical" and rule["builder"] == alert_rules._state("csOutputState", "3")
