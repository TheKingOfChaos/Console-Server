import ssl as ssl_mod
import time

import ldap3
import pytest
from ldap3.core.exceptions import LDAPSocketOpenError

from console_web import ldap_auth
from console_web.ldap_auth import (LdapConfig, ldap_login, load_config,
                                   read_secret, save_config, test_lookup)
from console_web.users import Role

BASE = "dc=ex,dc=com"
SVC = f"cn=svc,{BASE}"
G = lambda n: f"cn={n},ou=groups,{BASE}"


def user(dn, uid, pw, cls, attr, **extra):
    a = {"objectClass": cls, attr: uid, "userPassword": pw}
    a.update(extra)
    return dn, a


SVC_ENTRY = (SVC, {"objectClass": "person", "userPassword": "svcpw"})


def make(entries):
    # MOCK_SYNC keeps its DIT on the shared Server object.
    server = ldap3.Server("mock")
    seed = ldap3.Connection(server, user=SVC, password="svcpw",
                            client_strategy=ldap3.MOCK_SYNC)
    for dn, attrs in entries:
        seed.strategy.add_entry(dn, attrs)

    def connect(uri, u, p):
        c = ldap3.Connection(server, user=u, password=p,
                             client_strategy=ldap3.MOCK_SYNC)
        c.bind()
        return c
    return connect


def ad_cfg(**kw):
    d = dict(enabled=True, uris=["ldaps://x"], bind_dn=SVC, base_dn=BASE,
             profile="ad", group_admin=G("admins"), group_operator=G("ops"),
             group_viewer=G("views"))
    d.update(kw)
    return LdapConfig(**d)


def ol_cfg(**kw):
    d = dict(enabled=True, uris=["ldaps://x"], bind_dn=SVC, base_dn=BASE,
             profile="openldap", group_admin=G("admins"),
             group_operator=G("ops"), group_viewer=G("views"))
    d.update(kw)
    return LdapConfig(**d)


def ad_tree():
    return [SVC_ENTRY,
            user(f"cn=Ann,{BASE}", "ann", "pw", "user", "sAMAccountName")]


def test_defaults_follow_profile():
    assert LdapConfig(profile="ad").user_attr == "sAMAccountName"
    assert LdapConfig(profile="openldap").user_attr == "uid"


def test_ad_nested_group_gives_operator(monkeypatch):
    calls = []

    def fake(conn, user_dn, group_dn):
        calls.append(group_dn)
        return group_dn == G("ops")
    monkeypatch.setattr(ldap_auth, "_ad_member", fake)
    r = ldap_login(ad_cfg(), "svcpw", "ann", "pw", connect=make(ad_tree()))
    assert r.ok and r.role == Role.OPERATOR and r.groups == [G("ops")]
    assert set(calls) == {G("admins"), G("ops"), G("views")}


def test_openldap_groupofnames_admin():
    ents = [SVC_ENTRY,
            user(f"uid=bob,{BASE}", "bob", "pw", ["inetOrgPerson", "person"], "uid"),
            (G("admins"), {"objectClass": "groupOfNames",
                           "member": [f"uid=bob,{BASE}"]})]
    r = ldap_login(ol_cfg(group_mode="groupofnames"), "svcpw", "bob", "pw",
                   connect=make(ents))
    assert r.ok and r.role == Role.ADMIN


def test_openldap_posixgroup_viewer():
    ents = [SVC_ENTRY,
            user(f"uid=bob,{BASE}", "bob", "pw", "person", "uid"),
            (G("views"), {"objectClass": "posixGroup", "memberUid": ["bob"]})]
    r = ldap_login(ol_cfg(group_mode="posixgroup"), "svcpw", "bob", "pw",
                   connect=make(ents))
    assert r.ok and r.role == Role.VIEWER


def test_openldap_memberof_attribute():
    ents = [SVC_ENTRY,
            user(f"uid=bob,{BASE}", "bob", "pw", "person", "uid",
                 memberOf=[G("OPS").upper().replace("CN=", "cn=")])]
    r = ldap_login(ol_cfg(), "svcpw", "bob", "pw", connect=make(ents))
    assert r.ok and r.role == Role.OPERATOR


def test_highest_role_wins():
    ents = [SVC_ENTRY,
            user(f"uid=bob,{BASE}", "bob", "pw", "person", "uid",
                 memberOf=[G("views"), G("admins")])]
    r = ldap_login(ol_cfg(), "svcpw", "bob", "pw", connect=make(ents))
    assert r.role == Role.ADMIN


def test_no_group_refused():
    ents = [SVC_ENTRY, user(f"uid=bob,{BASE}", "bob", "pw", "person", "uid")]
    r = ldap_login(ol_cfg(), "svcpw", "bob", "pw", connect=make(ents))
    assert not r.ok and r.error == "not in any console-server group"


def test_wrong_password_refused():
    ents = [SVC_ENTRY, user(f"uid=bob,{BASE}", "bob", "pw", "person", "uid",
                            memberOf=[G("admins")])]
    r = ldap_login(ol_cfg(), "svcpw", "bob", "nope", connect=make(ents))
    assert not r.ok and r.role is None


def test_empty_password_refused():
    ents = [SVC_ENTRY, user(f"uid=bob,{BASE}", "bob", "", "person", "uid",
                            memberOf=[G("admins")])]
    r = ldap_login(ol_cfg(), "svcpw", "bob", "", connect=make(ents))
    assert not r.ok


def test_unknown_user_same_error_as_wrong_password():
    ents = [SVC_ENTRY, user(f"uid=bob,{BASE}", "bob", "pw", "person", "uid")]
    c = make(ents)
    a = ldap_login(ol_cfg(), "svcpw", "ghost", "pw", connect=c)
    b = ldap_login(ol_cfg(), "svcpw", "bob", "bad", connect=c)
    assert not a.ok and a.error == b.error


@pytest.mark.parametrize("name", ["*)(uid=*", "a b", "bob)", "", "x" * 40])
def test_filter_injection_escaped(name):
    ents = [SVC_ENTRY, user(f"uid=bob,{BASE}", "bob", "pw", "person", "uid",
                            memberOf=[G("admins")])]
    opened = []

    def connect(uri, u, p):
        opened.append(u)
        raise AssertionError("must not contact LDAP")
    assert not ldap_login(ol_cfg(), "svcpw", name, "pw", connect=connect).ok
    assert opened == []


def test_escape_applies_even_if_validation_bypassed(monkeypatch):
    monkeypatch.setattr(ldap_auth, "USERNAME_RE",
                        __import__("re").compile(r".*"))
    ents = [SVC_ENTRY, user(f"uid=bob,{BASE}", "bob", "pw", "person", "uid",
                            memberOf=[G("admins")])]
    r = ldap_login(ol_cfg(), "svcpw", "*)(uid=*", "pw", connect=make(ents))
    assert not r.ok


def test_unreachable_server_times_out_fast():
    def connect(uri, u, p):
        raise LDAPSocketOpenError("down")
    t = time.time()
    r = ldap_login(ol_cfg(uris=["ldaps://a", "ldaps://b"]), "svcpw", "bob",
                   "pw", connect=connect)
    assert not r.ok and "not reachable" in r.error and time.time() - t < 1


def test_falls_over_to_second_server():
    ents = [SVC_ENTRY, user(f"uid=bob,{BASE}", "bob", "pw", "person", "uid",
                            memberOf=[G("views")])]
    good = make(ents)

    def connect(uri, u, p):
        if uri == "ldaps://a":
            raise LDAPSocketOpenError("down")
        return good(uri, u, p)
    r = ldap_login(ol_cfg(uris=["ldaps://a", "ldaps://b"]), "svcpw", "bob",
                   "pw", connect=connect)
    assert r.ok


def test_empty_service_secret_refused():
    r = ldap_login(ol_cfg(), "", "bob", "pw", connect=make([SVC_ENTRY]))
    assert not r.ok and r.error == "LDAP bind password not set"


def test_bad_service_password():
    r = ldap_login(ol_cfg(), "wrong", "bob", "pw", connect=make([SVC_ENTRY]))
    assert not r.ok and "service bind" in r.error


def test_test_lookup_needs_no_password():
    ents = [SVC_ENTRY, user(f"uid=bob,{BASE}", "bob", "pw", "person", "uid",
                            memberOf=[G("ops")])]
    r = test_lookup(ol_cfg(), "svcpw", "bob", connect=make(ents))
    assert r.ok and r.role == Role.OPERATOR and r.groups == [G("ops")]


def test_config_roundtrip_and_secret(settings):
    assert load_config(settings).enabled is False
    cfg = ol_cfg(ca_file="/x/ca.pem")
    save_config(settings, cfg)
    assert load_config(settings) == cfg
    assert b"\r" not in settings.ldap_json.read_bytes()
    assert read_secret(settings) == ""
    settings.ldap_secret.write_text("s3cret\n")
    assert read_secret(settings) == "s3cret"


def test_load_config_tolerates_garbage(settings):
    settings.ldap_json.write_text("{nope")
    assert load_config(settings).enabled is False
    settings.ldap_json.write_text('{"enabled": true, "bogus": 1}')
    assert load_config(settings).enabled is True


# ---- app wiring ----
def _wired(settings, monkeypatch, result):
    from console_web import app as appmod
    cfg = ol_cfg()
    save_config(settings, cfg)
    seen = []

    def fake(c, secret, u, p, **kw):
        seen.append((u, p))
        return result
    monkeypatch.setattr(appmod, "ldap_login", fake)
    return appmod.create_app(settings), seen


def test_wiring_disabled_never_calls_ldap(settings, monkeypatch):
    from console_web import app as appmod
    app, seen = _wired(settings, monkeypatch, ldap_auth.LdapResult(True, Role.ADMIN))
    save_config(settings, ol_cfg(enabled=False))
    assert app.state.ldap_login("bob", "pw") is None and seen == []


def test_wiring_success_records_user(settings, monkeypatch):
    app, seen = _wired(settings, monkeypatch,
                       ldap_auth.LdapResult(True, Role.OPERATOR))
    u = app.state.ldap_login("Bob", "pw")
    assert u.username == "bob" and u.role == Role.OPERATOR and u.source == "ldap"
    assert app.state.users.get("bob") is not None


def test_wiring_failure_audited_without_password(settings, monkeypatch, caplog):
    import logging
    caplog.set_level(logging.INFO, "console_web.audit")
    app, _ = _wired(settings, monkeypatch,
                    ldap_auth.LdapResult(False, error="LDAP server not reachable"))
    assert app.state.ldap_login("bob", "hunter2") is None
    assert "ldap_login_failed" in caplog.text and "not reachable" in caplog.text
    assert "hunter2" not in caplog.text


def test_wiring_disabled_ldap_user_refused(settings, monkeypatch):
    app, _ = _wired(settings, monkeypatch, ldap_auth.LdapResult(True, Role.VIEWER))
    app.state.ldap_login("bob", "pw")
    app.state.users.set_enabled("bob", False)
    assert app.state.ldap_login("bob", "pw") is None


def test_wiring_login_end_to_end(settings, monkeypatch):
    from fastapi.testclient import TestClient
    app, _ = _wired(settings, monkeypatch, ldap_auth.LdapResult(True, Role.VIEWER))
    c = TestClient(app, base_url="https://testserver")
    r = c.post("/login", data={"username": "bob", "password": "pw"},
               follow_redirects=False)
    assert r.status_code == 303
    assert c.get("/account").status_code == 200


# ---- fix round 1 ----
def test_ad_chain_query_is_exact():
    class Conn:
        entries = [1]

        def search(self, base, flt, **kw):
            self.q = (base, flt, kw)
            return True
    c = Conn()
    assert ldap_auth._ad_member(c, "cn=Ann,dc=ex", "cn=g(1)*,dc=ex")
    base, flt, kw = c.q
    assert base == "cn=Ann,dc=ex"
    assert flt == "(memberOf:1.2.840.113556.1.4.1941:=cn=g\\281\\29\\2a,dc=ex)"
    assert kw["search_scope"] == ldap3.BASE


class FakeConn:
    log = []

    def __init__(self, server, **kw):
        self.server, self.kw = server, kw
        FakeConn.log.append(("conn", kw))

    def open(self):
        FakeConn.log.append("open")

    def start_tls(self):
        FakeConn.log.append("start_tls")
        return True

    def bind(self):
        FakeConn.log.append("bind")
        return True

    def unbind(self):
        FakeConn.log.append("unbind")


class FakeServer:
    def __init__(self, uri, **kw):
        self.uri, self.kw = uri, kw
        FakeConn.log.append(("server", kw))


@pytest.fixture
def fakes(monkeypatch):
    FakeConn.log = []
    monkeypatch.setattr(ldap3, "Connection", FakeConn)
    monkeypatch.setattr(ldap3, "Server", FakeServer)
    return FakeConn.log


def test_default_connect_ldaps_no_referrals_verifies(fakes, tmp_path):
    ca = tmp_path / "ca.pem"
    ca.write_text("x")
    cfg = ol_cfg(security="ldaps", ca_file=str(ca))
    ldap_auth._default_connect(cfg)("ldaps://h", "dn", "pw")
    skw = next(x[1] for x in fakes if isinstance(x, tuple) and x[0] == "server")
    ckw = next(x[1] for x in fakes if isinstance(x, tuple) and x[0] == "conn")
    assert skw["use_ssl"] is True and skw["allowed_referral_hosts"] == []
    assert skw["connect_timeout"] == 5
    assert skw["tls"].validate == ssl_mod.CERT_REQUIRED
    assert skw["tls"].ca_certs_file == str(ca)
    assert ckw["auto_referrals"] is False and ckw["receive_timeout"] == 5
    assert "start_tls" not in fakes


def test_default_connect_no_verify(fakes):
    ldap_auth._default_connect(ol_cfg(verify_cert=False))("ldaps://h", "d", "p")
    skw = next(x[1] for x in fakes if isinstance(x, tuple) and x[0] == "server")
    assert skw["tls"].validate == ssl_mod.CERT_NONE


def test_default_connect_starttls_before_bind(fakes):
    ldap_auth._default_connect(ol_cfg(security="starttls"))("ldap://h", "d", "p")
    skw = next(x[1] for x in fakes if isinstance(x, tuple) and x[0] == "server")
    assert skw["use_ssl"] is False
    names = [x for x in fakes if isinstance(x, str)]
    assert names == ["open", "start_tls", "bind"]


def test_default_connect_closes_socket_on_failure(fakes, monkeypatch):
    monkeypatch.setattr(FakeConn, "bind",
                        lambda self: (_ for _ in ()).throw(LDAPSocketOpenError("x")))
    with pytest.raises(LDAPSocketOpenError):
        ldap_auth._default_connect(ol_cfg())("ldaps://h", "d", "p")
    assert "unbind" in fakes


def test_tls_error_reported_distinctly():
    def connect(uri, u, p):
        raise LDAPSocketOpenError("certificate verify failed")
    r = ldap_login(ol_cfg(), "svcpw", "bob", "pw", connect=connect)
    assert r.error == "TLS/certificate error"


def test_user_bind_tries_answering_uri_first():
    ents = [SVC_ENTRY, user(f"uid=bob,{BASE}", "bob", "pw", "person", "uid",
                            memberOf=[G("views")])]
    good = make(ents)
    order = []

    def connect(uri, u, p):
        order.append((uri, u))
        if uri == "ldaps://a":
            raise LDAPSocketOpenError("down")
        return good(uri, u, p)
    r = ldap_login(ol_cfg(uris=["ldaps://a", "ldaps://b"]), "svcpw", "bob",
                   "pw", connect=connect)
    assert r.ok and order[-1] == ("ldaps://b", f"uid=bob,{BASE}")


def test_groups_outside_user_base_and_uid_from_entry():
    people = f"ou=people,{BASE}"
    ents = [SVC_ENTRY,
            user(f"uid=Bob,{people}", "Bob", "pw", "person", "uid"),
            (G("views"), {"objectClass": "posixGroup", "memberUid": ["Bob"]}),
            (G("admins"), {"objectClass": "groupOfNames",
                           "member": [f"uid=Bob,{people}"]})]
    c = make(ents)
    r = ldap_login(ol_cfg(base_dn=people, group_mode="posixgroup"), "svcpw",
                   "bob", "pw", connect=c)
    assert r.ok and r.role == Role.VIEWER
    r = ldap_login(ol_cfg(base_dn=people, group_mode="groupofnames"), "svcpw",
                   "bob", "pw", connect=c)
    assert r.ok and r.role == Role.ADMIN


def test_wiring_unexpected_exception_audited(settings, monkeypatch, caplog):
    import logging
    from console_web import app as appmod
    caplog.set_level(logging.INFO, "console_web.audit")
    save_config(settings, ol_cfg())
    monkeypatch.setattr(appmod, "ldap_login",
                        lambda *a, **k: (_ for _ in ()).throw(KeyError("boom")))
    app = appmod.create_app(settings)
    assert app.state.ldap_login("bob", "pw") is None
    assert "ldap_login_failed" in caplog.text and "KeyError" in caplog.text
