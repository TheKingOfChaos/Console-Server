"""A simulated console server for LibreNMS: the real snmpd.conf, collector and pass script, with made-up readings.
Needs snmpd (sudo apt install snmpd) and the Python packages of pi/web. No root.

    python3 librenms/test/simulate.py --port 1161 [--community demo-comm1] [--fault supply|silent|old]
"""
import argparse
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "pi/web"), str(ROOT / "pi/web/tests")]
from console_web import identity, power, render, snmp_data  # noqa: E402
from fake_pi import FakePi  # noqa: E402


def snmpd_conf(root, community, port, boards):
    """The file as console-web writes it, with paths and port for a user without root."""
    conf = render.snmpd_conf(render.SnmpConfig(
        enabled=True, v2c_enabled=True, community=community, sources=["0.0.0.0/0"], sys_name="con-demo", location="Rack 1",
        contact="Network team", sys_descr=identity.description("", identity.model(boards))))
    wrapper = Path(root) / "pass"
    wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{ROOT}/pi/snmp/console-snmp-pass" "{root}/oids.json"\n')
    wrapper.chmod(0o755)
    for a, b in (("agentaddress udp:161,udp6:161", f"agentaddress udp:{port}"), (render.PASS, str(wrapper)),
                 ("unix:/var/agentx/master", f"unix:{root}/agentx"), ("agentXPerms 0660 0550 root _lldpd\n", "")):
        assert a in conf, a
        conf = conf.replace(a, b)
    return conf


def start_snmpd(root, port, community="demo-comm1", boards=2):
    conf = Path(root) / "snmpd.conf"
    conf.write_text(snmpd_conf(root, community, port, boards))
    exe = os.environ.get("SNMPD") or shutil.which("snmpd", path=os.environ["PATH"] + ":/usr/sbin")
    return subprocess.Popen([exe, "-f", "-Lf", str(Path(root) / "snmpd.log"), "-C", "-c", str(conf), "-I", "-smux,mteTrigger,mteTriggerConf",
                             "-p", str(Path(root) / "pid")], env={**os.environ, "SNMP_PERSISTENT_DIR": str(root)})


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--port", type=int, default=1161)
    p.add_argument("--community", default="demo-comm1")
    p.add_argument("--fault", choices=("supply", "silent", "old"),
                   help="supply: a 24 V supply is lost, 5 V low, a port gone, the Pi hot. silent: a board and conserver do not answer, "
                        "a power board has a fault. old: the readings have stopped")
    a = p.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))          # so snmpd is stopped too
    with tempfile.TemporaryDirectory() as root:
        pi, seen, memory = FakePi(root), set(), snmp_data.Memory()
        # output 2 is ticked and wanted but not on: it is a fault from the second write, as on a real Pi
        power.save_names(pi.settings, 1, ["demo-sw"] + [""] * 15, [False, True] + [False] * 14)
        pi.power[0]["wanted"] = [1, 2, 9]
        pi.power[0]["on"] = [1, 9]
        pi.write(seen, memory=memory)          # everything is there first
        if a.fault == "supply":
            pi.boards["0x31"].update(status2=["FEED_LOST"], status=["V5_BAD"], v5=4.61)
            pi.down, pi.temp = {20}, "84100"
        if a.fault == "silent":
            del pi.boards["0x31"]
            pi.conserver = False
            pi.power[0].update(status=["DRIVER_FAULT", "LIMIT_A"])
        age = 400 if a.fault == "old" else 0
        pi.write(seen, age, memory)
        snmpd = start_snmpd(root, a.port, a.community)
        print(f"Console server with made-up values on UDP port {a.port}, community {a.community}. Ctrl-C stops it.", flush=True)
        wrote = time.monotonic()
        try:
            while snmpd.poll() is None:
                time.sleep(1)
                if time.monotonic() - wrote > 30:
                    pi.write(seen, age, memory)
                    wrote = time.monotonic()
            sys.exit(f"snmpd stopped:\n{(Path(root) / 'snmpd.log').read_text()[-500:]}")
        except KeyboardInterrupt:
            pass
        finally:
            snmpd.terminate()
            snmpd.wait()


if __name__ == "__main__":
    main()
