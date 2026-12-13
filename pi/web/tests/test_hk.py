import json
import subprocess
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from console_web import auth, housekeeping
from console_web.app import create_app
from console_web.users import Role

PW = "correct-horse-battery"


def ok(addr, board):
    return json.dumps({"addr": addr, "board": board, "fw": 2})


def runner(results, timeout=3):
    """results: addr -> stdout str | Exception | (rc, stdout)."""
    calls = []

    def run(cmd, **kw):
        assert kw.get("timeout") == timeout
        calls.append(cmd)
        r = results[cmd[-1]]
        if isinstance(r, Exception):
            raise r
        rc, out = r if isinstance(r, tuple) else (0, r)
        return SimpleNamespace(returncode=rc, stdout=out, stderr="")
    run.calls = calls
    return run


T = subprocess.TimeoutExpired("hk-status", 3)


def test_board_error_isolated():
    run = runner({"0x30": ok("0x30", 1), "0x31": T, "0x32": T})
    got = housekeeping.read_boards(run=run)
    assert [b["board"] for b in got] == [1]
    assert [c[-2:] for c in run.calls] == [["--json", "0x30"], ["--json", "0x31"],
                                            ["--json", "0x32"]]
    run = runner({"0x30": T, "0x31": ok("0x31", 2), "0x32": T})
    got = housekeeping.read_boards(run=run)
    assert [b["board"] for b in got] == [1, 2]
    assert got[0]["error"] and got[0]["board"] == 1 and got[0]["addr"] == "0x30"
    assert "Traceback" not in got[0]["error"]


@pytest.mark.parametrize("bad", [
    (1, json.dumps({"addr": "0x30", "error": "no answer from 0x30: Error: x"})),
    (1, ""), (0, ""), (0, "Traceback (most recent call last)"),
    FileNotFoundError("i2ctransfer"), (0, "[1]")])
def test_board1_failures_become_error_card(bad):
    run = runner({"0x30": bad, "0x31": ok("0x31", 2), "0x32": ok("0x32", 3)})
    got = housekeeping.read_boards(run=run)
    assert len(got) == 3 and got[0]["error"] and got[0]["board"] == 1
    assert "\n" not in got[0]["error"]


def test_board_one_error_text_kept():
    msg = "no answer from 0x30: Error: Sending messages failed"
    run = runner({"0x30": (1, json.dumps({"addr": "0x30", "error": msg})),
                  "0x31": T, "0x32": T})
    assert housekeeping.read_boards(run=run)[0]["error"] == msg


def test_send_command():
    run = runner({"reset": ""}, timeout=5)
    housekeeping.send_command("0x31", "reset", run=run, hk="/x/hk")
    assert run.calls == [["/x/hk", "0x31", "reset"]]
    with pytest.raises(housekeeping.HkCommandError):
        housekeeping.send_command("0x31", "reset", run=runner({"reset": (1, "")}, timeout=5))
    with pytest.raises(housekeeping.HkCommandError):
        housekeeping.send_command("0x31", "reset", run=runner({"reset": T}, timeout=5))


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


def test_viewer_reads(app, client, monkeypatch):
    monkeypatch.setattr(housekeeping, "read_boards", lambda **k: [{"board": 1}])
    login(app, client, Role.VIEWER)
    assert client.get("/api/housekeeping").json() == [{"board": 1}]
    assert client.get("/housekeeping").status_code == 200


def test_requires_login(client):
    assert client.get("/api/housekeeping").status_code == 401


def test_reset_requires_admin(app, client, monkeypatch):
    sent = []
    monkeypatch.setattr(housekeeping, "send_command", lambda *a, **k: sent.append(a))
    csrf = login(app, client, Role.OPERATOR)
    r = client.post("/api/housekeeping/0x30/reset", headers={"x-csrf": csrf})
    assert r.status_code == 403 and not sent


def test_reset_needs_csrf(app, client, monkeypatch):
    monkeypatch.setattr(housekeeping, "send_command", lambda *a, **k: None)
    login(app, client, Role.ADMIN)
    assert client.post("/api/housekeeping/0x30/reset").status_code == 403


def test_reset_audited(app, client, monkeypatch, caplog):
    sent = []
    monkeypatch.setattr(housekeeping, "send_command",
                        lambda *a, **k: sent.append(a))
    csrf = login(app, client, Role.ADMIN)
    with caplog.at_level("INFO", logger="console_web.audit"):
        r = client.post("/api/housekeeping/0x31/reset-hub", headers={"x-csrf": csrf})
    assert r.status_code == 200 and sent[0][:2] == ("0x31", "reset-hub")
    text = caplog.text
    assert "action=hk_command" in text and "user=u" in text
    assert "addr=0x31" in text and "cmd=reset-hub" in text and "result=ok" in text


def test_command_failure_502_audited(app, client, monkeypatch, caplog):
    def boom(*a, **k):
        raise housekeeping.HkCommandError("board did not answer")
    monkeypatch.setattr(housekeeping, "send_command", boom)
    csrf = login(app, client, Role.ADMIN)
    with caplog.at_level("INFO", logger="console_web.audit"):
        r = client.post("/api/housekeeping/0x30/clear-alert", headers={"x-csrf": csrf})
    assert r.status_code == 502 and "board did not answer" in r.text
    assert "result=failed" in caplog.text


@pytest.mark.parametrize("url", ["/api/housekeeping/0x33/reset",
                                 "/api/housekeeping/0x30/format",
                                 "/api/housekeeping/48/reset"])
def test_unknown_404(app, client, monkeypatch, url):
    sent = []
    monkeypatch.setattr(housekeeping, "send_command", lambda *a, **k: sent.append(a))
    csrf = login(app, client, Role.ADMIN)
    assert client.post(url, headers={"x-csrf": csrf}).status_code == 404
    assert not sent


def test_polling_does_not_extend_idle(app, client, monkeypatch):
    monkeypatch.setattr(housekeeping, "read_boards", lambda **k: [])
    monkeypatch.setattr("console_web.status.collect", lambda: {})
    login(app, client, Role.VIEWER)
    now = [1000.0]
    monkeypatch.setattr(auth.time, "time", lambda: now[0])
    sess = next(iter(app.state.sessions._s.values()))
    sess.last_seen = sess.created = now[0]
    for _ in range(3):
        now[0] += auth.IDLE_SECONDS / 4
        assert client.get("/api/housekeeping").status_code == 200
        assert client.get("/api/status").status_code == 200
    assert sess.last_seen == 1000.0
    now[0] += auth.IDLE_SECONDS / 4 + 1
    assert client.get("/api/housekeeping").status_code == 401
    # Pages still touch.
    login2 = TestClient(app, base_url="https://testserver")
    app.state.users.create("v", PW, Role.VIEWER)
    login2.post("/login", data={"username": "v", "password": PW})
    s2 = [s for s in app.state.sessions._s.values() if s.user.username == "v"][0]
    now[0] += 100
    login2.get("/status")
    assert s2.last_seen == now[0]


def test_firmware_summary():
    boards = [{"addr": "0x30", "board": 1, "fw": 3, "hw_rev": "B", "u35": "not fitted"},
              {"addr": "0x31", "board": 2, "fw": 2},
              {"addr": "0x32", "error": "not answering (timeout)", "board": 3}]
    assert housekeeping.firmware(boards) == [
        {"board": 1, "fw": "0x03", "hw_rev": "B", "error": None},
        {"board": 2, "fw": "0x02", "hw_rev": None, "error": None},
        {"board": 3, "fw": None, "hw_rev": None, "error": "not answering (timeout)"}]


def test_firmware_summary_survives_odd_data():
    assert housekeeping.firmware([{"addr": "0x30", "board": 1, "fw": "x"}]) == [
        {"board": 1, "fw": None, "hw_rev": None, "error": None}]
