import json
import logging

import pytest
from fastapi.testclient import TestClient

from console_web import helper_client
from console_web.app import create_app
from console_web.ldap_auth import LdapResult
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


def login(client, name):
    r = client.post("/login", data={"username": name, "password": PW},
                    follow_redirects=False)
    assert r.status_code == 303


def csrf_of(app, client):
    return app.state.sessions.get(client.cookies.get("cw_session")).csrf


@pytest.fixture
def admin(app, client):
    add(app, "boss", Role.ADMIN)
    login(client, "boss")
    return csrf_of(app, client)


def post(client, url, csrf, **data):
    return client.post(url, data={"csrf": csrf, **data}, follow_redirects=False)


def test_admin_creates_operator(app, client, admin):
    r = post(client, "/users", admin, username="olive", password=PW, role="operator")
    assert r.status_code == 303
    u = app.state.users.get("olive")
    assert u.role == Role.OPERATOR and u.source == "local"
    page = client.get("/users")
    assert "olive" in page.text and "boss" in page.text


def test_create_error_shown(app, client, admin):
    r = post(client, "/users", admin, username="olive", password="short", role="viewer")
    assert r.status_code == 400
    assert "at least 10" in r.text
    assert app.state.users.get("olive") is None


@pytest.mark.parametrize("role", [Role.VIEWER, Role.OPERATOR])
def test_non_admin_forbidden(app, client, role):
    add(app, "bob", role)
    login(client, "bob")
    assert client.get("/users").status_code == 403
    assert client.get("/settings/ldap").status_code == 403
    csrf = csrf_of(app, client)
    assert post(client, "/users", csrf, username="x1", password=PW,
                role="admin").status_code == 403
    assert post(client, "/settings/ldap/test", csrf,
                username="x").status_code == 403


def test_operator_cannot_list_users(app, client):
    add(app, "op", Role.OPERATOR)
    login(client, "op")
    assert client.get("/users").status_code == 403


def test_csrf_required(app, client, admin):
    add(app, "bob")
    r = client.post("/users/bob/disable", data={}, follow_redirects=False)
    assert r.status_code == 403
    assert app.state.users.get("bob").enabled


def test_last_admin_error_shown(app, client):
    # The acting admin is an LDAP admin, so the only local admin is "boss".
    add(app, "boss", Role.ADMIN)
    ldap_admin = app.state.users.record_ldap_login("lena", Role.ADMIN)
    token = app.state.sessions.create(ldap_admin)
    client.cookies.set("cw_session", token)
    csrf = app.state.sessions.get(token).csrf
    for action, data in (("role", {"role": "viewer"}), ("disable", {}),
                         ("delete", {})):
        r = post(client, f"/users/boss/{action}", csrf, **data)
        assert r.status_code == 400
        assert "last enabled local admin" in r.text
    u = app.state.users.get("boss")
    assert u.role == Role.ADMIN and u.enabled


def test_admin_deletes_other_admin(app, client, admin):
    add(app, "second", Role.ADMIN)
    assert post(client, "/users/second/delete", admin).status_code == 303
    assert app.state.users.get("second") is None


def test_self_protection(app, client, admin):
    for action, data in (("disable", {}), ("delete", {}), ("role", {"role": "viewer"})):
        r = post(client, f"/users/boss/{action}", admin, **data)
        assert r.status_code == 400
        assert "yourself" in r.text
    u = app.state.users.get("boss")
    assert u.enabled and u.role == Role.ADMIN


def test_disable_drops_sessions(app, client, admin):
    add(app, "bob", Role.OPERATOR)
    b = TestClient(app, base_url="https://testserver")
    login(b, "bob")
    assert b.get("/account").status_code == 200
    assert post(client, "/users/bob/disable", admin).status_code == 303
    assert b.get("/account", headers={"accept": "text/plain"}).status_code == 401
    assert not any(s.user.username == "bob" for s in app.state.sessions._s.values())


def test_enable_and_role_change_audited(app, client, admin, caplog):
    add(app, "bob", Role.OPERATOR)
    with caplog.at_level(logging.INFO, logger="console_web.audit"):
        post(client, "/users/bob/role", admin, role="viewer")
        post(client, "/users/bob/disable", admin)
        post(client, "/users/bob/enable", admin)
    assert app.state.users.get("bob").role == Role.VIEWER
    assert app.state.users.get("bob").enabled
    assert "user_role_changed" in caplog.text and "target=bob" in caplog.text
    assert "user_disabled" in caplog.text and "user_enabled" in caplog.text


def test_role_change_drops_sessions(app, client, admin):
    add(app, "bob", Role.OPERATOR)
    b = TestClient(app, base_url="https://testserver")
    login(b, "bob")
    post(client, "/users/bob/role", admin, role="viewer")
    assert not any(s.user.username == "bob" for s in app.state.sessions._s.values())


def test_password_reset_and_error(app, client, admin):
    add(app, "bob")
    r = post(client, "/users/bob/password", admin, password="short")
    assert r.status_code == 400 and "at least 10" in r.text
    r = post(client, "/users/bob/password", admin, password="a-new-long-password")
    assert r.status_code == 303
    assert app.state.users.verify("bob", "a-new-long-password")


def test_ldap_user_role_readonly_but_deletable(app, client, admin):
    app.state.users.record_ldap_login("lenny", Role.VIEWER)
    page = client.get("/users").text
    assert "lenny" in page and "ldap" in page
    assert 'action="/users/lenny/role"' not in page
    assert 'action="/users/lenny/password"' not in page
    assert 'action="/users/lenny/delete"' in page
    assert post(client, "/users/lenny/role", admin, role="admin").status_code == 400
    assert post(client, "/users/lenny/password", admin,
                password="a-new-long-password").status_code == 400
    assert post(client, "/users/lenny/delete", admin).status_code == 303
    assert app.state.users.get("lenny") is None


def test_unknown_user_404ish(app, client, admin):
    r = post(client, "/users/nobody/disable", admin)
    assert r.status_code == 400 and "no such user" in r.text


# ---- LDAP page ----

CFG = {"enabled": "on", "uris": "ldaps://dc1.example.com\nldaps://dc2.example.com",
       "security": "ldaps", "verify_cert": "on", "bind_dn": "cn=svc,dc=x",
       "base_dn": "dc=x", "profile": "ad", "user_attr": "", "group_mode": "memberof",
       "group_viewer": "cn=v", "group_operator": "cn=o", "group_admin": "cn=a"}


@pytest.fixture
def helper_calls(monkeypatch):
    calls = []

    def fake(verb, payload, settings):
        calls.append((verb, payload))
        return {}
    monkeypatch.setattr(helper_client, "run", fake)
    return calls


def test_ldap_secret_never_rendered(app, client, admin, settings):
    settings.ldap_secret.write_text("TOPSECRETVALUE", encoding="utf-8")
    r = client.get("/settings/ldap")
    assert r.status_code == 200
    assert "TOPSECRETVALUE" not in r.text
    assert "Bind password: set" in r.text
    settings.ldap_secret.unlink()
    assert "Bind password: not set" in client.get("/settings/ldap").text


def test_ldap_save_calls_helper(app, client, admin, helper_calls, caplog):
    with caplog.at_level(logging.INFO, logger="console_web.audit"):
        r = post(client, "/settings/ldap", admin, **CFG, secret="newsecret1")
    assert r.status_code == 303
    verb, payload = helper_calls[0]
    assert verb == "ldap-config"
    assert payload["secret"] == "newsecret1"
    c = payload["config"]
    assert c["enabled"] is True and c["uris"] == ["ldaps://dc1.example.com",
                                                   "ldaps://dc2.example.com"]
    assert c["verify_cert"] is True and c["group_admin"] == "cn=a"
    assert "ca_file" not in c
    assert "ldap_config_changed" in caplog.text
    assert "newsecret1" not in caplog.text


def test_ldap_empty_secret_omitted_and_unchecked_flags(app, client, admin, helper_calls):
    data = {k: v for k, v in CFG.items() if k not in ("enabled", "verify_cert")}
    post(client, "/settings/ldap", admin, **data, secret="")
    payload = helper_calls[0][1]
    assert "secret" not in payload
    assert payload["config"]["enabled"] is False
    assert payload["config"]["verify_cert"] is False


PEM = "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"


def test_ldap_ca_paste_and_remove(app, client, admin, helper_calls):
    post(client, "/settings/ldap", admin, **CFG, ca_pem=PEM)
    assert helper_calls[0][1]["config"]["ca_file"] == PEM
    post(client, "/settings/ldap", admin, **CFG, ca_remove="on")
    assert helper_calls[1][1]["config"]["ca_file"] is None
    post(client, "/settings/ldap", admin, **CFG, ca_pem="  ")
    assert "ca_file" not in helper_calls[2][1]["config"]


def test_ldap_helper_error_shown(app, client, admin, monkeypatch):
    def boom(verb, payload, settings):
        raise helper_client.HelperError("uris must be ldap:// or ldaps:// URIs")
    monkeypatch.setattr(helper_client, "run", boom)
    r = post(client, "/settings/ldap", admin, **CFG)
    assert r.status_code == 400 and "uris must be" in r.text


def test_ldap_test_button_returns_role(app, client, admin, settings, monkeypatch, caplog):
    seen = {}

    def fake(cfg, secret, username):
        seen.update(cfg=cfg, secret=secret, username=username)
        return LdapResult(True, Role.OPERATOR, ["cn=o"])
    monkeypatch.setattr("console_web.routes_users.test_lookup", fake)
    settings.ldap_json.write_text(json.dumps({"enabled": True, "uris": ["ldaps://a"]}),
                                  encoding="utf-8")
    settings.ldap_secret.write_text("svcpw", encoding="utf-8")
    with caplog.at_level(logging.INFO, logger="console_web.audit"):
        r = client.post("/settings/ldap/test", data={"username": "Jo"},
                        headers={"x-csrf": admin})
    assert r.status_code == 200
    assert r.json() == {"ok": True, "role": "OPERATOR", "groups": ["cn=o"], "error": None}
    assert seen["secret"] == "svcpw" and seen["username"] == "Jo"
    assert seen["cfg"].uris == ["ldaps://a"]
    assert "ldap_test" in caplog.text and "svcpw" not in caplog.text


def test_ldap_test_failure_json(app, client, admin, monkeypatch):
    monkeypatch.setattr("console_web.routes_users.test_lookup",
                        lambda cfg, secret, username: LdapResult(False, error="nope"))
    r = client.post("/settings/ldap/test", data={"username": "jo"},
                    headers={"x-csrf": admin})
    assert r.json() == {"ok": False, "role": None, "groups": [], "error": "nope"}


def test_ldap_test_needs_csrf(app, client, admin):
    r = client.post("/settings/ldap/test", data={"username": "jo"})
    assert r.status_code == 403


def test_delete_confirm_modal_keeps_post_form(app, client, admin):
    import re
    add(app, "bob")
    page = client.get("/users").text
    form = re.search(r'<form method="post" action="/users/bob/delete"[^>]*>(.*?)</form>', page, re.S)
    assert form and 'data-confirm="Delete user bob?"' in form.group(0)
    assert f'name="csrf" value="{admin}"' in form.group(1) and 'type="submit"' in form.group(1)
    assert 'id="cw-confirm"' in page and 'id="cw-confirm-ok"' in page
