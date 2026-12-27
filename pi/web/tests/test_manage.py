"""console-web-admin apply / export, with the real root helper (only the system commands are faked)."""
import importlib.machinery
import importlib.util
import io
import json
import subprocess
import time
from pathlib import Path
from unittest import mock

import asyncssh
import pytest

from console_web import cli, helper_client, manage, ports
from console_web.users import Role, UserStore

HELPER = Path(__file__).resolve().parents[1] / "helper" / "console-web-helper"
if not HELPER.is_file():
    HELPER = Path("/usr/local/sbin/console-web-helper")
PW = "correct-horse-1"
KEYS = [asyncssh.generate_private_key("ssh-ed25519", comment=f"k{i}").export_public_key().decode().strip()
        for i in range(3)]
SNMP = {"enabled": True, "v2c_enabled": True, "community": "first-comm1", "sources": ["10.0.0.0/24"]}


@pytest.fixture
def store(settings):
    s = UserStore(settings.users_db)
    s.create("boss", PW, Role.ADMIN)
    return s


@pytest.fixture
def calls(settings, monkeypatch):
    """The verbs that changed something, in order."""
    loader = importlib.machinery.SourceFileLoader("console_web_helper", str(HELPER))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("console_web_helper", loader))
    loader.exec_module(mod)
    (settings.root / "etc/hostname").write_text("old\n")
    done = []

    def system(argv, **kw):
        if argv[:2] == ["hostnamectl", "set-hostname"]:
            (settings.root / "etc/hostname").write_text(argv[2] + "\n")
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    def run(verb, payload, _settings):
        payload = json.loads(json.dumps(payload))
        if not payload.get("check"):
            done.append(verb)
        if verb == "cert-selfsigned":
            return {}
        try:
            with mock.patch("subprocess.run", system):
                return mod.VERBS[verb](payload)
        except ValueError as e:
            raise helper_client.HelperError(str(e), returncode=2) from None
    monkeypatch.setattr(helper_client, "run", run)
    return done


def ok(spec, store, settings, **kw):
    r = manage.apply(spec, store, settings, **kw)
    assert r["error"] is None, r
    return r["changes"]


def bad(spec, store, settings):
    r = manage.apply(spec, store, settings)
    assert r["error"] and not r["changed"] and r["changes"] == []
    return r["error"]


FULL = {
    "hostname": "con-1",
    "ports": {"serial1": {"label": "Core", "baud": 115200}, "serial2": {"label": "Edge"}},
    "users": [{"name": "boss", "role": "admin"}, {"name": "amy", "role": "operator", "password": PW, "ssh_keys": KEYS[:2]}],
    "snmp": SNMP,
    "lldp": {"enabled": False},
    "ldap": {"enabled": True, "uris": ["ldaps://dc1.example.com"], "base_dn": "dc=example", "secret": "ldap-secret-1"},
    "ntp": ["10.0.0.5", "ntp.example.com"],
}


def test_all_parts_then_nothing_to_change(store, settings, calls):
    assert ok(FULL, store, settings, check=True)
    assert calls == [] and store.get("amy") is None                 # check changed nothing
    planned = ok(FULL, store, settings, check=True)
    assert ok(FULL, store, settings) == planned
    assert calls == ["conserver-apply", "snmp-apply", "lldp-apply", "ldap-config", "ntp-apply", "set-hostname",
                     "cert-selfsigned", "web-restart"]
    calls.clear()
    assert ok(FULL, store, settings) == [] and calls == []          # the second run
    assert store.verify("amy", PW).role == Role.OPERATOR and len(store.keys("amy")) == 2
    assert ports.load_port_settings(settings)["serial2"] == {"label": "Edge", "baud": 9600}


def test_own_certificate_is_kept_at_a_new_hostname(store, settings, calls):
    (settings.etc_dir / "cert.uploaded").write_text("")
    ok({"hostname": "con-2"}, store, settings)
    assert calls == ["set-hostname"]


def test_only_what_is_given_changes(store, settings, calls):
    ok(FULL, store, settings)
    assert ok({"ports": {"serial1": {"label": "New"}}}, store, settings) == ["serial1 label: 'Core' -> 'New'"]
    assert ports.load_port_settings(settings)["serial1"] == {"label": "New", "baud": 115200}
    assert ok({"snmp": {"location": "Rack 1"}}, store, settings) == ["snmp: location"]
    assert json.loads(settings.snmp_secret.read_text())["community"] == "first-comm1"
    assert ok({"ldap": {"base_dn": "dc=other"}}, store, settings) == ["ldap: base_dn"]
    assert settings.ldap_secret.read_text() == "ldap-secret-1"
    assert ok({}, store, settings) == []


def test_changed_secrets_are_named_but_not_shown(store, settings, calls):
    ok(FULL, store, settings)
    out = ok({"snmp": {**SNMP, "community": "second-comm2"}, "ldap": {"secret": "other-secret"}}, store, settings)
    assert out == ["snmp: community", "ldap: secret"]


def test_ldap_ca(store, settings, calls):
    pem = "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"
    assert ok({"ldap": {"ca_pem": pem}}, store, settings) == ["ldap: ca_pem"]
    assert ok({"ldap": {"ca_pem": pem}}, store, settings) == []
    assert ok({"ldap": {}}, store, settings) == [] and settings.ldap_ca.exists()
    assert ok({"ldap": {"ca_pem": ""}}, store, settings) == ["ldap: ca_pem"] and not settings.ldap_ca.exists()
    assert ok({"ldap": {"ca_pem": ""}}, store, settings) == []


def test_one_mistake_anywhere_changes_nothing(store, settings, calls):
    for part in ({"ntp": ["a b"]}, {"snmp": {**SNMP, "sources": []}}, {"ldap": {"enabled": True}}, {"hostname": "a_b"},
                 {"lldp": {}}, {"ports": {"serial49": {}}}, {"ports": {"serial1": {"baud": 1}}}, {"nope": 1}):
        bad({**FULL, **part}, store, settings)
    assert calls == [] and store.get("amy") is None


@pytest.mark.parametrize("user,text", [
    ({"name": "x"}, "needs a password"),
    ({"name": "x", "role": "admin", "ssh_keys": KEYS[:1]}, "needs a password"),
    ({"name": "x", "password": 1234567890}, "must be text"),
    ({"name": "x", "password": {"__ansible_vault": "x"}}, "must be text"),
    ({"name": "x", "password": "short"}, "at least 10"),
    ({"name": "x", "password": PW, "role": "root"}, "unknown role"),
    ({"name": "x", "password": PW, "enabled": "no"}, "true or false"),
    ({"name": "x", "password": PW, "groups": []}, "unknown setting"),
    ({"name": "x", "password": PW, "ssh_keys": ["ssh-ed25519 AAAA"]}, "SSH key 1"),
    ({"name": "x", "password": PW, "ssh_keys": KEYS[0]}, "must be a list"),
    ({"name": "x", "state": "gone"}, "present or absent"),
    ({"name": "x", "update_password": "never"}, "on_create or always"),
    ({"name": "a b"}, "invalid username"), ({}, "must be text"),
])
def test_bad_user(store, settings, calls, user, text):
    assert text in bad({"users": [user]}, store, settings)


def test_users_change(store, settings, calls):
    ok({"users": [{"name": "amy", "password": PW, "ssh_keys": KEYS[:2]}]}, store, settings)
    assert store.get("amy").role == Role.VIEWER
    # password is for a new user only, unless update_password says always
    new = {"name": "amy", "password": "other-password-2"}
    assert ok({"users": [new]}, store, settings) == []
    assert store.verify("amy", PW)
    assert ok({"users": [{**new, "update_password": "always"}]}, store, settings) == ["user amy: new password"]
    assert ok({"users": [{**new, "update_password": "always"}]}, store, settings) == []
    assert store.verify("amy", "other-password-2") and not store.verify("amy", PW)
    # keys: the list is all of them; no list = leave them
    assert ok({"users": [{"name": "amy"}]}, store, settings) == []
    assert len(ok({"users": [{"name": "amy", "ssh_keys": KEYS[1:]}]}, store, settings)) == 2
    assert store.key_lines("amy") == KEYS[1:]
    ok({"users": [{"name": "amy", "ssh_keys": [], "role": "operator", "enabled": False}]}, store, settings)
    u = store.get("amy")
    assert store.keys("amy") == [] and u.role == Role.OPERATOR and not u.enabled
    assert ok({"users": [{"name": "amy", "state": "absent"}]}, store, settings) == ["user amy: delete"]
    assert ok({"users": [{"name": "amy", "state": "absent"}]}, store, settings) == []


def test_all_keys_can_be_replaced_at_the_limit(store, settings, calls, monkeypatch):
    monkeypatch.setattr("console_web.users.MAX_KEYS", 1)
    ok({"users": [{"name": "amy", "password": PW, "ssh_keys": KEYS[:1]}]}, store, settings)
    ok({"users": [{"name": "amy", "ssh_keys": KEYS[1:2]}]}, store, settings)
    assert store.key_lines("amy") == KEYS[1:2]


def test_user_with_only_a_key_has_an_unknown_password(store, settings, calls):
    ok({"users": [{"name": "amy", "role": "operator", "ssh_keys": KEYS[:1]}]}, store, settings)
    for pw in ("", KEYS[0], "amy"):
        assert store.verify("amy", pw) is None
    assert store.key_lines("amy") == KEYS[:1]


def test_an_admin_is_always_left(store, settings, calls):
    for u in ({"name": "boss", "state": "absent"}, {"name": "boss", "enabled": False}, {"name": "boss", "role": "viewer"}):
        assert "no enabled local Admin" in bad({"users": [u]}, store, settings)
        # with a new Admin in the same list it works, also when the old one comes first
        assert ok({"users": [u, {"name": "chief", "role": "admin", "password": PW}]}, store, settings)
        ok({"users": [{"name": "boss", "role": "admin", "password": PW, "enabled": True},
                      {"name": "chief", "state": "absent"}]}, store, settings)
    assert [u.username for u in store.list()] == ["boss"]


def test_first_users_on_a_new_pi_need_an_admin(settings, calls):
    store = UserStore(settings.users_db)
    assert "no enabled local Admin" in bad({"users": [{"name": "amy", "password": PW}]}, store, settings)
    ok({"users": [{"name": "root1", "password": PW, "role": "admin"}]}, store, settings)


def test_ldap_user_is_not_touched(store, settings, calls):
    store.record_ldap_login("lisa", Role.VIEWER)
    for u in ({"name": "lisa", "role": "admin"}, {"name": "lisa", "state": "absent"}):
        assert "from LDAP" in bad({"users": [u]}, store, settings)


def test_error_on_the_way_reports_what_was_done(store, settings, calls, monkeypatch):
    real = helper_client.run

    def run(verb, payload, s):
        if verb == "ntp-apply":
            raise helper_client.HelperError("command failed: systemctl restart")
        return real(verb, payload, s)
    monkeypatch.setattr(helper_client, "run", run)
    r = manage.apply({"lldp": {"enabled": False}, "ntp": ["10.0.0.5"], "hostname": "new"}, store, settings)
    assert r == {"changed": True, "changes": ["lldp: off"], "error": "ntp: default -> 10.0.0.5: command failed: systemctl restart"}


def test_export_can_be_applied_and_has_no_secrets(store, settings, calls):
    out = manage.export(store, settings)                            # nothing set up yet
    assert ok(out, store, settings) == []
    ok(FULL, store, settings)
    out = json.loads(json.dumps(manage.export(store, settings)))
    assert ok(out, store, settings) == []
    assert out["users"][0] == {"name": "amy", "role": "operator", "enabled": True, "ssh_keys": KEYS[:2]} \
        or sorted(out["users"][0]["ssh_keys"]) == sorted(KEYS[:2])
    text = json.dumps(out)
    for secret in (PW, "first-comm1", "ldap-secret-1", "argon2"):
        assert secret not in text


def run_cli(monkeypatch, capsys, text, *argv):
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(text.encode())))
    code = cli.main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


def test_cli(store, settings, calls, monkeypatch, capsys, caplog):
    caplog.set_level("INFO", "console_web.audit")
    monkeypatch.setenv("SUDO_USER", "kim")
    text = json.dumps(FULL)
    code, out, err = run_cli(monkeypatch, capsys, text, "apply", "--check")
    assert code == 0 and json.loads(out)["changed"] and calls == [] and caplog.text == ""
    code, out, err = run_cli(monkeypatch, capsys, text, "apply")
    assert code == 0 and json.loads(out)["changed"]
    assert "action=user_created user=kim" in caplog.text
    for secret in (PW, "first-comm1", "ldap-secret-1"):
        assert secret not in out + err + caplog.text
    code, out, _ = run_cli(monkeypatch, capsys, "", "export")
    assert code == 0 and json.loads(out)["hostname"] == "con-1"
    for broken in ("", "{", "[]", "x" * (cli.MAX_STDIN + 1)):
        code, out, _ = run_cli(monkeypatch, capsys, broken, "apply")
        assert code == 1 and json.loads(out)["error"]


def test_new_password_from_the_shell_ends_web_sessions(client, settings, calls):
    app = client.app
    app.state.users.create("boss", PW, Role.ADMIN)
    from console_web import auth
    token = app.state.sessions.create(app.state.users.get("boss"))
    assert auth.live_session(app, token)
    time.sleep(0.01)
    manage.apply({"users": [{"name": "boss", "password": "other-password-2", "update_password": "always"}]},
                 UserStore(settings.users_db), settings)
    assert auth.live_session(app, token) is None
    time.sleep(0.01)
    assert auth.live_session(app, app.state.sessions.create(app.state.users.get("boss")))    # a new login works


def test_users_db_from_before_gets_the_new_column(settings):
    import sqlite3
    db = sqlite3.connect(settings.users_db)
    db.execute("CREATE TABLE users (username TEXT PRIMARY KEY, hash TEXT, role INTEGER NOT NULL, source TEXT NOT NULL, "
               "enabled INTEGER NOT NULL DEFAULT 1, last_login REAL)")
    db.execute("INSERT INTO users VALUES ('boss', NULL, 3, 'local', 1, NULL)")
    db.commit()
    db.close()
    for _ in range(2):
        assert UserStore(settings.users_db).get("boss").signed_out is None
