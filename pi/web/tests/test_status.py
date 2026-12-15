import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from console_web import status
from console_web.app import create_app
from console_web.users import Role
from fastapi.testclient import TestClient

PW = "correct-horse-battery"

FILES = {
    "/proc/device-tree/model": "Raspberry Pi 4 Model B Rev 1.5\0",
    "/etc/os-release": 'NAME="Debian GNU/Linux"\nPRETTY_NAME="Debian GNU/Linux 13 (trixie)"\n',
    "/sys/class/thermal/thermal_zone0/temp": "52582\n",
    "/sys/class/net/eth0/speed": "1000\n",
    "/proc/uptime": "12345.67 9999.0\n",
    "/proc/loadavg": "0.10 0.20 0.30 1/200 999\n",
    "/proc/meminfo": "MemTotal:        1000000 kB\nMemFree: 1 kB\nMemAvailable:     400000 kB\n",
}
NMCLI = ("GENERAL.HWADDR:2C\\:CF\\:67\\:47\\:2D\\:94\nIP4.ADDRESS[1]:10.132.0.132/22\n"
         "IP4.GATEWAY:10.132.0.1\nIP4.DNS[1]:10.4.0.7\nIP4.DNS[2]:10.4.1.7\n")
BYID = [f"usb-FTDI_Quad_RS232-HS_HUB1-P{p}-if0{i}-port0"
        for p in range(1, 5) for i in range(4)]


def fake_read(path):
    key = str(path).replace("\\", "/")
    if key not in FILES:
        raise FileNotFoundError(key)
    return FILES[key]


def fake_run(cmd, **kw):
    assert kw.get("timeout") == 3
    out = {
        "vcgencmd": {"get_throttled": "throttled=0x50005\n",
                     "measure_clock": "frequency(48)=600169920\n"},
    }
    if cmd[0] == "vcgencmd":
        return SimpleNamespace(returncode=0, stdout=out["vcgencmd"][cmd[1]])
    if cmd[0] == "nmcli":
        return SimpleNamespace(returncode=0, stdout=NMCLI)
    if cmd[0] == "timedatectl":
        return SimpleNamespace(returncode=0, stdout="NTPSynchronized=yes\n")
    if cmd[0] == "systemctl":
        return SimpleNamespace(returncode=0, stdout="active\nactive\nactive\ninactive\n")
    raise FileNotFoundError(cmd[0])


def test_decode_throttled_0x50005():
    d = status.decode_throttled(0x50005)
    assert d == {"now": ["under-voltage", "throttled"],
                 "since_boot": ["under-voltage", "throttled"]}
    assert status.decode_throttled(0) == {"now": [], "since_boot": []}
    assert status.decode_throttled(0x80008)["now"] == ["soft temp limit"]


RS232 = [f"b1p{j:02d}" for j in range(1, 17)]


def fake_listdir(p):
    return {status.BYID: BYID, status.RS232: RS232}[str(p)]


def test_collect_full():
    d = status.collect(run=fake_run, read=fake_read, listdir=fake_listdir)
    # the product, not the Raspberry Pi inside it
    assert d["manufacturer"] == "TKOC Computer And Design"
    assert d["model"] == "CON0116"
    assert "Raspberry" not in str(d)
    assert d["os"] == "Debian GNU/Linux 13 (trixie)"
    assert d["uptime_s"] == 12345
    assert d["load"] == [0.1, 0.2, 0.3]
    assert d["cpu_temp_c"] == 52.6
    assert d["cpu_mhz"] == 600
    assert d["mem"]["total_kb"] == 1000000 and d["mem"]["available_kb"] == 400000
    assert d["throttled"]["raw"] == "0x50005"
    assert d["throttled"]["now"] == ["under-voltage", "throttled"]
    assert d["net"] == {"address": "10.132.0.132/22", "gateway": "10.132.0.1",
                        "dns": ["10.4.0.7", "10.4.1.7"],
                        "mac": "2C:CF:67:47:2D:94", "speed": 1000}
    assert d["ntp_synced"] is True
    assert d["services"] == {"conserver-server": "active", "snmpd": "active",
                             "console-web": "active", "console-hk.timer": "inactive"}
    assert d["usb"] == {"boards": {1: 4}}


def test_collect_survives_missing_vcgencmd():
    def run(cmd, **kw):
        if cmd[0] == "vcgencmd":
            raise FileNotFoundError("vcgencmd")
        return fake_run(cmd, **kw)
    d = status.collect(run=run, read=fake_read, listdir=fake_listdir)
    assert d["throttled"] is None and d["cpu_mhz"] is None
    assert d["model"] and d["net"] and d["services"]


def test_collect_survives_everything_missing():
    def boom(*a, **k):
        raise OSError("nope")
    d = status.collect(run=boom, read=boom, listdir=boom)
    assert d["model"] is None and d["net"] is None and d["usb"] is None
    assert d["manufacturer"] == "TKOC Computer And Design"
    assert "hostname" in d


def test_usb_board_counts():
    """Boards with no USB port at all are not listed, except board 1 (shown as 0 of 4)."""
    assert status.usb_boards(BYID) == {1: 4}
    assert status.usb_boards(BYID + [n.replace("HUB1", "HUB2") for n in BYID[:8]]) == {1: 4, 2: 2}
    assert status.usb_boards([n.replace("HUB1", "HUB3") for n in BYID]) == {1: 0, 3: 4}
    assert status.usb_boards([]) == {1: 0}


@pytest.mark.parametrize("boards, model", [(1, "CON0116"), (2, "CON0132"), (3, "CON0148")])
def test_collect_model_follows_boards(boards, model):
    names = [f"b{b}p01" for b in range(1, boards + 1)]
    d = status.collect(run=fake_run, read=fake_read,
                       listdir=lambda p: names if str(p) == status.RS232 else BYID)
    assert d["model"] == model


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    return TestClient(app, base_url="https://testserver")


def login(app, client, role):
    app.state.users.create("u", PW, role)
    r = client.post("/login", data={"username": "u", "password": PW},
                    follow_redirects=False)
    assert r.status_code == 303


def test_viewer_can_read_status(app, client, monkeypatch):
    real = status.collect
    monkeypatch.setattr(status, "collect",
                        lambda: real(run=fake_run, read=fake_read,
                                     listdir=lambda p: BYID))
    login(app, client, Role.VIEWER)
    r = client.get("/api/status")
    assert r.status_code == 200
    assert r.json()["throttled"]["raw"] == "0x50005"
    page = client.get("/status")
    assert page.status_code == 200 and "/api/status" in page.text
    assert client.get("/", follow_redirects=False).headers["location"] == "/status"


def test_status_requires_login(client):
    assert client.get("/api/status").status_code == 401


NEIGHBORS = (Path(__file__).resolve().parent / "data/lldpcli-neighbors.json")


def test_api_status_has_lldp(app, client, monkeypatch):
    import json
    from console_web import helper_client
    monkeypatch.setattr(status, "collect", lambda: {"hostname": "x"})
    calls = []

    def fake(verb, payload, settings):
        calls.append((verb, payload))
        return {"running": True, "raw": json.loads(NEIGHBORS.read_text(encoding="utf-8"))}
    monkeypatch.setattr(helper_client, "run", fake)
    login(app, client, Role.VIEWER)
    d = client.get("/api/status").json()
    assert d["lldp"]["enabled"] is True and d["lldp"]["running"] is True
    assert d["lldp"]["error"] is None
    assert d["lldp"]["neighbors"][0]["system_name"] == "r169"
    client.get("/api/status")
    assert calls == [("lldp-neighbors", {})]  # cached for 30 s


def test_api_status_lldp_disabled_skips_helper(app, client, monkeypatch, settings):
    from console_web import helper_client
    monkeypatch.setattr(status, "collect", lambda: {"hostname": "x"})
    settings.lldp_json.write_text('{"enabled": false}', encoding="utf-8")
    monkeypatch.setattr(helper_client, "run", lambda *a: pytest.fail("helper called"))
    login(app, client, Role.VIEWER)
    assert client.get("/api/status").json()["lldp"] == \
        {"enabled": False, "running": False, "neighbors": [], "error": None}


def test_api_status_lldp_helper_failure_still_200(app, client, monkeypatch):
    from console_web import helper_client
    monkeypatch.setattr(status, "collect", lambda: {"hostname": "x"})

    def boom(verb, payload, settings):
        raise helper_client.HelperError("sudo: a password is required")
    monkeypatch.setattr(helper_client, "run", boom)
    login(app, client, Role.VIEWER)
    r = client.get("/api/status")
    assert r.status_code == 200
    assert r.json()["lldp"]["error"] == "sudo: a password is required"
    assert r.json()["lldp"]["neighbors"] == []
    assert r.json()["hostname"] == "x"


def test_status_page_has_lldp_card(app, client):
    login(app, client, Role.VIEWER)
    page = client.get("/status").text
    assert 'id="lldp-card"' in page and "Network neighbour" in page


def test_api_status_has_board_firmware_cached(app, client, monkeypatch):
    """The Status page shows each board's firmware; hk-status runs at most once a minute."""
    from console_web import housekeeping
    calls = []

    def read_boards(**kw):
        calls.append(kw)
        return [{"addr": "0x30", "board": 1, "fw": 3, "hw_rev": "B"}]
    monkeypatch.setattr(housekeeping, "read_boards", read_boards)
    monkeypatch.setattr(status, "collect", lambda: {"model": "CON0116"})
    monkeypatch.setattr(helper_client_mod(), "run", lambda *a, **k: {"running": False, "raw": {}})
    login(app, client, Role.VIEWER)
    first = client.get("/api/status").json()
    assert first["firmware"] == {"boards": [{"board": 1, "fw": "0x03", "hw_rev": "B", "error": None}]}
    client.get("/api/status")
    assert len(calls) == 1 and calls[0]["hk"] == app.state.settings.hk_status


def helper_client_mod():
    from console_web import helper_client
    return helper_client


def _write_cert(path, days):
    import datetime
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "a.example.dk")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now - datetime.timedelta(days=30))
            .not_valid_after(now + datetime.timedelta(days=days)).sign(key, hashes.SHA256()))
    path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))


def test_api_status_has_certificate(app, client, monkeypatch, settings):
    monkeypatch.setattr(status, "collect", lambda: {"hostname": "x"})
    _write_cert(settings.cert_file, 10)
    settings.acme_marker.write_text("", encoding="utf-8")
    login(app, client, Role.VIEWER)
    c = client.get("/api/status").json()["cert"]
    assert c["kind"] == "acme" and c["days_left"] in (9, 10) and c["not_after"][:4].isdigit()


def test_api_status_certificate_missing(app, client, monkeypatch):
    monkeypatch.setattr(status, "collect", lambda: {"hostname": "x"})
    login(app, client, Role.VIEWER)
    c = client.get("/api/status").json()["cert"]
    assert c == {"kind": "selfsigned", "not_after": None, "days_left": None}
