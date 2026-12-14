import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from console_web import helper_client, ports
from console_web.app import create_app
from console_web.users import Role

PW = "correct-horse-battery"
SAMPLE = (Path(__file__).resolve().parent / "data/console_u.txt").read_text()


def test_all_ports():
    assert len(ports.ALL) == 48
    assert ports.ALL[0] == "serial1" and ports.ALL[15] == "serial16" and ports.ALL[-1] == "serial48"


def test_parse_console_u():
    got = ports.parse_console_u(SAMPLE)
    assert len(got) == 48
    assert sum(v["state"] == "up" for v in got.values()) == 16
    assert sum(v["state"] == "down" for v in got.values()) == 32
    assert got["serial3"] == {"state": "up", "users": ["admin@localhost"]}
    assert got["serial4"] == {"state": "up", "users": []}
    assert got["serial21"] == {"state": "down", "users": []}


def test_parse_console_u_ignores_junk():
    text = "console: cannot connect\n b9p01 up <none>\n serial1 sideways x\n serial2 up a@h, b@h\n"
    assert ports.parse_console_u(text) == {"serial2": {"state": "up", "users": ["a@h", "b@h"]}}


def test_load_port_settings_defaults_and_values(settings):
    assert ports.load_port_settings(settings)["serial23"] == {"label": "", "baud": 9600}
    settings.ports_json.write_text(json.dumps({
        "serial3": {"label": "Router 1", "baud": 115200},
        "serial4": {"label": "bad\nlabel", "baud": 7},
        "b9p01": {"label": "x", "baud": 9600}}))
    got = ports.load_port_settings(settings)
    assert len(got) == 48 and "b9p01" not in got
    assert got["serial3"] == {"label": "Router 1", "baud": 115200}
    assert got["serial4"] == {"label": "", "baud": 9600}


def test_load_maps_old_keys(settings):
    settings.ports_json.write_text(json.dumps({"b1p05": {"label": "core-sw", "baud": 115200}}))
    assert ports.load_port_settings(settings)["serial5"] == {"label": "core-sw", "baud": 115200}


def test_new_key_wins_over_old(settings):
    settings.ports_json.write_text(json.dumps({
        "b1p05": {"label": "old", "baud": 9600},
        "serial5": {"label": "new", "baud": 38400}}))
    assert ports.load_port_settings(settings)["serial5"] == {"label": "new", "baud": 38400}


def test_load_port_settings_strict_on_corrupt(settings):
    settings.ports_json.write_text("{not json")
    assert ports.load_port_settings(settings)["serial1"]["baud"] == 9600
    with pytest.raises(ports.PortSettingsError):
        ports.load_port_settings(settings, strict=True)


def test_port_table(settings):
    settings.ports_json.write_text(json.dumps({"serial3": {"label": "Router 1", "baud": 115200}}))
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        assert kw.get("timeout") == 3
        return SimpleNamespace(returncode=0, stdout=SAMPLE, stderr="")
    make_boards(settings, [1, 2])
    rows = ports.port_table(settings, run=run)
    assert calls == [["console", "-u"]]
    assert [r["port"] for r in rows] == ports.ALL[:32]
    r = rows[2]
    assert r == {"port": "serial3", "board": 1, "label": "Router 1", "baud": 115200,
                 "state": "up", "users": ["admin@localhost"]}
    assert rows[20]["state"] == "down" and rows[20]["board"] == 2


def make_boards(settings, boards):
    settings.rs232_dir.mkdir(parents=True, exist_ok=True)
    for b in boards:
        (settings.rs232_dir / f"b{b}p01").write_text("")


@pytest.mark.parametrize("present, shown", [([1], [1]), ([1, 3], [1, 3]), ([1, 2, 3], [1, 2, 3]),
                                            ([], [1]), ([2], [1, 2])])
def test_port_table_lists_only_connected_boards(settings, present, shown):
    """Boards 2 and 3 appear only when their ports exist under /dev/rs232; board 1 always does,
    so a missing first board shows as "not connected" instead of an empty page."""
    make_boards(settings, present)
    run = lambda cmd, **kw: SimpleNamespace(returncode=0, stdout=SAMPLE, stderr="")
    rows = ports.port_table(settings, run=run)
    assert sorted({r["board"] for r in rows}) == shown
    assert len(rows) == 16 * len(shown)


def test_port_table_console_missing(settings):
    def run(cmd, **kw):
        raise FileNotFoundError("console")
    make_boards(settings, [1, 2, 3])
    rows = ports.port_table(settings, run=run)
    assert len(rows) == 48 and {r["state"] for r in rows} == {"unknown"}

    def slow(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 3)
    assert ports.port_table(settings, run=slow)[0]["state"] == "unknown"


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    return TestClient(app, base_url="https://testserver")


def login(app, client, role):
    app.state.users.create("u", PW, role)
    assert client.post("/login", data={"username": "u", "password": PW},
                       follow_redirects=False).status_code == 303
    return next(iter(app.state.sessions._s.values())).csrf


@pytest.fixture
def helper(monkeypatch):
    calls = []

    def run(verb, payload, settings):
        calls.append((verb, payload))
        if getattr(run, "fail", None):
            raise helper_client.HelperError(run.fail)
        return {"ports": len(payload["ports"])}
    monkeypatch.setattr(helper_client, "run", run)
    run.calls = calls
    return run


def test_ports_api_viewer(app, client, monkeypatch):
    monkeypatch.setattr(ports, "port_table", lambda settings: [{"port": "serial1"}])
    assert client.get("/api/ports").status_code == 401
    login(app, client, Role.VIEWER)
    assert client.get("/api/ports").json() == [{"port": "serial1"}]
    page = client.get("/ports")
    assert page.status_code == 200 and "/api/ports" in page.text


def test_ports_api_does_not_touch_session(app, client, monkeypatch):
    monkeypatch.setattr(ports, "port_table", lambda settings: [])
    login(app, client, Role.VIEWER)
    sess = next(iter(app.state.sessions._s.values()))
    sess.last_seen -= 100
    before = sess.last_seen
    assert client.get("/api/ports").status_code == 200
    assert sess.last_seen == before


def test_terminal_page(app, client, settings):
    settings.ports_json.write_text(json.dumps({"serial3": {"label": "Router 1", "baud": 9600}}))
    login(app, client, Role.VIEWER)
    r = client.get("/ports/serial3")
    assert r.status_code == 200
    assert "<title>serial3 Router 1</title>" in r.text
    for src in ("/xterm/xterm.js", "/xterm/xterm.css", "/xterm/addons/fit/xterm-addon-fit.js",
                "/static/terminal.js"):
        assert src in r.text
    assert 'data-tool="break"' not in r.text and "/ports/serial3/log" not in r.text
    assert client.get("/ports/b9p01").status_code == 404
    assert client.get("/ports/..%2Fetc").status_code == 404


def test_terminal_page_operator_toolbar(app, client):
    login(app, client, Role.OPERATOR)
    r = client.get("/ports/serial21")
    for tool in ("break", "write", "disconnect"):
        assert f'data-tool="{tool}"' in r.text
    assert "/ports/serial21/log" in r.text
    assert "/ports/serial21/settings" not in r.text


def test_settings_admin_only(app, client, helper):
    csrf = login(app, client, Role.OPERATOR)
    r = client.post("/ports/serial3/settings",
                    data={"label": "x", "baud": "9600", "csrf": csrf})
    assert r.status_code == 403 and not helper.calls


def test_settings_needs_csrf(app, client, helper):
    login(app, client, Role.ADMIN)
    r = client.post("/ports/serial3/settings", data={"label": "x", "baud": "9600"})
    assert r.status_code == 403 and not helper.calls


@pytest.mark.parametrize("baud", ["1234", "abc", "", "9600.0", "True"])
def test_bad_baud_rejected(app, client, helper, baud):
    csrf = login(app, client, Role.ADMIN)
    r = client.post("/ports/serial3/settings",
                    data={"label": "x", "baud": baud, "csrf": csrf})
    assert r.status_code == 400 and "Baud rate" in r.text
    assert not helper.calls


def test_bad_label_rejected(app, client, helper):
    csrf = login(app, client, Role.ADMIN)
    r = client.post("/ports/serial3/settings",
                    data={"label": "<script>", "baud": "9600", "csrf": csrf})
    assert r.status_code == 400 and not helper.calls
    assert "<script>" not in r.text


def test_settings_unknown_port_404(app, client, helper):
    csrf = login(app, client, Role.ADMIN)
    r = client.post("/ports/b4p01/settings",
                    data={"label": "x", "baud": "9600", "csrf": csrf})
    assert r.status_code == 404 and not helper.calls


def test_label_saved_and_helper_called(app, client, helper, settings, caplog):
    settings.ports_json.write_text(json.dumps({
        "serial1": {"label": "Keep me", "baud": 19200},
        "serial3": {"label": "Old", "baud": 9600}}))
    csrf = login(app, client, Role.ADMIN)
    with caplog.at_level("INFO", logger="console_web.audit"):
        r = client.post("/ports/serial3/settings",
                        data={"label": "Router 1", "baud": "115200", "csrf": csrf})
    assert r.status_code == 200 and "Saved" in r.text
    assert len(helper.calls) == 1
    verb, payload = helper.calls[0]
    assert verb == "conserver-apply" and set(payload) == {"ports"}
    sent = payload["ports"]
    assert len(sent) == 48
    assert sent["serial3"] == {"label": "Router 1", "baud": 115200}
    assert sent["serial1"] == {"label": "Keep me", "baud": 19200}
    assert sent["serial48"] == {"label": "", "baud": 9600}
    text = caplog.text
    assert "action=port_settings" in text and "port=serial3" in text
    assert "old_label=Old" in text and 'new_label="Router 1"' in text
    assert "old_baud=9600" in text and "new_baud=115200" in text


def test_helper_error_shown(app, client, helper, settings, caplog):
    helper.fail = "conserver reload failed"
    csrf = login(app, client, Role.ADMIN)
    with caplog.at_level("INFO", logger="console_web.audit"):
        r = client.post("/ports/serial3/settings",
                        data={"label": "Router 1", "baud": "9600", "csrf": csrf})
    assert r.status_code == 502 and "conserver reload failed" in r.text
    assert "result=failed" in caplog.text


def test_settings_not_saved_when_ports_json_unreadable(app, client, helper, settings):
    settings.ports_json.write_text("{corrupt")
    csrf = login(app, client, Role.ADMIN)
    r = client.post("/ports/serial3/settings",
                    data={"label": "Router 1", "baud": "9600", "csrf": csrf})
    assert r.status_code == 500 and not helper.calls


def test_settings_form_on_ports_page(app, client, settings):
    settings.ports_json.write_text(json.dumps({"serial3": {"label": "Router 1", "baud": 38400}}))
    login(app, client, Role.ADMIN)
    r = client.get("/ports?edit=serial3")
    assert 'action="/ports/serial3/settings"' in r.text
    assert 'value="Router 1"' in r.text and '<option value="38400" selected>' in r.text


def test_settings_form_hidden_from_operator(app, client):
    login(app, client, Role.OPERATOR)
    assert "/settings" not in client.get("/ports?edit=serial3").text.replace(
        'href="/settings"', "")


def test_log_download_operator_only(app, client, settings):
    logdir = settings.conserver_log_dir
    logdir.mkdir(parents=True)
    (logdir / "serial3.log").write_bytes(b"hello\r\nworld\r\n")
    login(app, client, Role.VIEWER)
    assert client.get("/ports/serial3/log").status_code == 403
    app.state.users.set_role("u", Role.OPERATOR)
    r = client.get("/ports/serial3/log")
    assert r.status_code == 200 and r.content == b"hello\r\nworld\r\n"
    cd = r.headers["content-disposition"]
    assert cd.startswith("attachment") and 'filename="serial3.log"' in cd
    assert client.get("/ports/serial4/log").status_code == 404
    assert client.get("/ports/b1p3/log").status_code == 404
    assert client.get("/ports/..%2F..%2Fetc%2Fpasswd/log").status_code == 404
