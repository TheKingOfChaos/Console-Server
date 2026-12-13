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
