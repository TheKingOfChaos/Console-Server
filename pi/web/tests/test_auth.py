import logging
import time

import pytest
from fastapi import Depends, WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from console_web import auth
from console_web.app import create_app
from console_web.users import Role

PW = "correct-horse-battery"


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    return TestClient(app, base_url="https://testserver")


def add(app, name, role=Role.VIEWER):
    app.state.users.create(name, PW, role)


def login(client, name="alice", password=PW):
    return client.post("/login", data={"username": name, "password": password},
                       follow_redirects=False)


def csrf_of(app, client):
    token = client.cookies.get("cw_session")
    return app.state.sessions.get(token).csrf


def test_login_sets_secure_cookie(app, client):
    add(app, "alice")
    r = login(client)
    assert r.status_code == 303
    c = r.headers["set-cookie"].lower()
    assert "cw_session=" in c
    assert "httponly" in c and "secure" in c and "samesite=strict" in c


def test_bad_password_401_and_audited(app, client, caplog):
    add(app, "alice")
    with caplog.at_level(logging.INFO, logger="console_web.audit"):
        r = login(client, password="wrong-password-xyz")
    assert r.status_code == 401
    text = caplog.text
    assert "login_failed" in text
    assert "wrong-password-xyz" not in text


def test_throttle_blocks_sixth_try(app, client):
    add(app, "alice")
    for _ in range(5):
        assert login(client, password="nope-nope-nope").status_code == 401
    assert login(client).status_code == 429  # even the right password


class Boom(Exception):
    pass


def boom(*a, **k):
    raise Boom("users.db is locked")


def test_try_login_outcomes(app):
    add(app, "alice")
    s = app.state
    assert auth.try_login(s.users, s.ldap_login, s.throttle, "alice", PW, "192.0.2.9")[1] == "ok"
    assert auth.try_login(s.users, s.ldap_login, s.throttle, "alice", "nope-nope", "192.0.2.9") \
        == (None, "failed")


def test_try_login_error_counts_as_failed_try(app, monkeypatch):
    """A login check that raises (users.db unreadable, a bug in a directory library, ...)
    is a failed try: it counts towards the lockout instead of bypassing it."""
    add(app, "alice")
    s = app.state
    monkeypatch.setattr(auth, "authenticate", boom)
    for _ in range(5):
        assert auth.try_login(s.users, s.ldap_login, s.throttle, "alice", PW, "192.0.2.9") \
            == (None, "error:Boom")
    monkeypatch.undo()
    assert auth.try_login(s.users, s.ldap_login, s.throttle, "alice", PW, "192.0.2.9") \
        == (None, "blocked")


def test_web_login_error_is_a_failed_try(app, client, monkeypatch, caplog):
    add(app, "alice")
    monkeypatch.setattr(app.state.users, "verify", boom)
    with caplog.at_level(logging.INFO, logger="console_web.audit"):
        for _ in range(5):
            r = login(client)
            assert r.status_code == 401
            assert "Invalid username or password." in r.text
    assert "action=login_failed" in caplog.text and "error=Boom" in caplog.text
    assert PW not in caplog.text
    monkeypatch.undo()
    assert login(client).status_code == 429


def test_local_login_skips_ldap(app, client):
    def boom(u, p):
        raise AssertionError("ldap consulted")
    app.state.ldap_login = boom
    add(app, "alice")
    assert login(client).status_code == 303


def test_ldap_used_for_unknown_user(app, client):
    from console_web.users import User
    app.state.ldap_login = lambda u, p: (
        User(u, Role.OPERATOR, "ldap", True) if p == "ldap-pass" else None)
    assert login(client, "bob", "ldap-pass").status_code == 303
    assert login(client, "bob", "other").status_code == 401


def test_viewer_gets_403_on_admin_route(app, client):
    @app.get("/admin-only")
    def admin_only(user=Depends(auth.require(Role.ADMIN))):
        return {"ok": user.username}

    @app.get("/viewer-ok")
    def viewer_ok(user=Depends(auth.require(Role.VIEWER))):
        return {"ok": user.username}

    add(app, "alice", Role.VIEWER)
    add(app, "root", Role.ADMIN)
    login(client, "alice")
    assert client.get("/viewer-ok").status_code == 200
    assert client.get("/admin-only").status_code == 403
    client.cookies.clear()
    assert client.get("/admin-only").status_code == 401
    login(client, "root")
    assert client.get("/admin-only").status_code == 200


def test_page_redirects_to_login_when_anonymous(client):
    r = client.get("/account", headers={"accept": "text/html"},
                   follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_post_without_csrf_rejected(app, client):
    add(app, "alice")
    login(client)
    r = client.post("/logout", follow_redirects=False)
    assert r.status_code == 403
    r = client.post("/account/password", data={
        "current": PW, "new": "another-long-pass", "confirm": "another-long-pass"})
    assert r.status_code == 403
    r = client.post("/logout", data={"csrf": "wrong"}, follow_redirects=False)
    assert r.status_code == 403
    assert client.get("/account").status_code == 200  # still logged in
    r = client.post("/logout", headers={"X-CSRF": csrf_of(app, client)},
                    follow_redirects=False)
    assert r.status_code == 303


def test_change_password(app, client):
    add(app, "alice")
    login(client)
    tok = csrf_of(app, client)
    r = client.post("/account/password", data={
        "csrf": tok, "current": "bad-current-pw", "new": "another-long-pass",
        "confirm": "another-long-pass"})
    assert r.status_code == 400
    r = client.post("/account/password", data={
        "csrf": tok, "current": PW, "new": "another-long-pass",
        "confirm": "another-long-pass"})
    assert r.status_code == 200
    assert app.state.users.verify("alice", "another-long-pass")


def test_idle_timeout(app, client, monkeypatch):
    add(app, "alice")
    login(client)
    assert client.get("/account").status_code == 200
    real = time.time()
    monkeypatch.setattr(auth.time, "time", lambda: real + 8 * 3600 + 60)
    r = client.get("/account", headers={"accept": "text/html"},
                   follow_redirects=False)
    assert r.status_code == 303


def test_activity_refreshes_idle_timer(app, client, monkeypatch):
    add(app, "alice")
    login(client)
    real = time.time()
    monkeypatch.setattr(auth.time, "time", lambda: real + 5 * 3600)
    assert client.get("/account").status_code == 200
    monkeypatch.setattr(auth.time, "time", lambda: real + 10 * 3600)
    assert client.get("/account").status_code == 200


def test_ws_rejects_foreign_origin(app, client):
    @app.websocket("/ws-test")
    async def ws_test(websocket: WebSocket):
        user = auth.ws_user(websocket)
        if user is None:
            await websocket.close(code=4401)
            return
        await websocket.accept()
        await websocket.send_text(user.username)
        await websocket.close()

    add(app, "alice")
    login(client)
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("wss://testserver/ws-test",
                                      headers={"origin": "https://evil.example"}):
            pass
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("wss://testserver/ws-test"):  # no Origin
            pass
    with client.websocket_connect("wss://testserver/ws-test",
                                  headers={"origin": "https://testserver"}) as ws:
        assert ws.receive_text() == "alice"
    client.cookies.clear()
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("wss://testserver/ws-test",
                                      headers={"origin": "https://testserver"}):
            pass


def test_unknown_user_still_runs_store_verify(app, client, monkeypatch):
    calls = []
    real = app.state.users.verify
    monkeypatch.setattr(app.state.users, "verify",
                        lambda u, p: calls.append(u) or real(u, p))
    assert login(client, "nobody", "whatever-pass").status_code == 401
    assert calls == ["nobody"]


def test_audit_username_cannot_forge_lines(client, caplog):
    evil = "x\naction=login_ok user=admin ip=10.0.0.1"
    with caplog.at_level(logging.INFO, logger="console_web.audit"):
        login(client, evil)
    assert len(caplog.records) == 1
    msg = caplog.records[0].getMessage()
    assert "\n" not in msg
    # the hostile text stays inside one JSON-quoted value
    assert msg.startswith('action=login_failed user="x\\naction=login_ok')
    assert msg.endswith('" ip=testclient')


def test_audit_event_caps_user_length(caplog):
    from console_web import audit
    with caplog.at_level(logging.INFO, logger="console_web.audit"):
        audit.event("a", "u" * 500)
    assert "u" * 65 not in caplog.text


def test_disabled_user_live_session_rejected(app, client):
    add(app, "alice")
    login(client)
    assert client.get("/account").status_code == 200
    app.state.users.set_enabled("alice", False)
    assert client.get("/account").status_code == 401


def test_deleted_user_live_session_rejected(app, client):
    add(app, "alice")
    login(client)
    app.state.users.delete("alice")
    assert client.get("/account").status_code == 401


def test_demoted_admin_gets_403_next_request(app, client):
    @app.get("/admin-only")
    def admin_only(user=Depends(auth.require(Role.ADMIN))):
        return {"ok": user.username}

    add(app, "root", Role.ADMIN)
    add(app, "root2", Role.ADMIN)
    login(client, "root")
    assert client.get("/admin-only").status_code == 200
    app.state.users.set_role("root", Role.VIEWER)
    assert client.get("/admin-only").status_code == 403


def test_absolute_lifetime(app, client, monkeypatch):
    add(app, "alice")
    login(client)
    real = time.time()
    for h in range(1, 25):  # stay active every hour; idle never expires
        monkeypatch.setattr(auth.time, "time", lambda h=h: real + h * 3600 - 1)
        assert client.get("/account").status_code == 200
    monkeypatch.setattr(auth.time, "time", lambda: real + 24 * 3600 + 5)
    assert client.get("/account").status_code == 401


def test_disabled_user_login_refused(app, client):
    add(app, "alice")
    app.state.users.set_enabled("alice", False)
    assert login(client).status_code == 401


def test_per_ip_limit(app, client):
    for i in range(20):
        assert login(client, f"user{i}", "nope-nope-nope").status_code == 401
    assert login(client, "fresh", "nope-nope-nope").status_code == 429


def test_username_case_shares_bucket(app, client):
    add(app, "alice")
    for name in ["alice", "ALICE", "Alice", "aLiCe", "alicE"]:
        assert login(client, name, "nope-nope-nope").status_code == 401
    assert login(client, "ALICE").status_code == 429


def test_wrong_current_password_is_throttled(app, client):
    add(app, "alice")
    login(client)
    tok = csrf_of(app, client)
    data = {"csrf": tok, "current": "bad-current-pw", "new": "another-long-pass",
            "confirm": "another-long-pass"}
    for _ in range(5):
        assert client.post("/account/password", data=data).status_code == 400
    assert client.post("/account/password", data=data).status_code == 429


def test_ws_requires_https_origin(app, client):
    @app.websocket("/ws-test2")
    async def ws_test(websocket: WebSocket):
        if auth.ws_user(websocket) is None:
            await websocket.close(code=4401)
            return
        await websocket.accept()
        await websocket.close()

    add(app, "alice")
    login(client)
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("wss://testserver/ws-test2",
                                      headers={"origin": "http://testserver"}):
            pass
