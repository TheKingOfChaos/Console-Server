"""SSH keys of local users: what is accepted, the pages, and the login on the console ports."""
import asyncio
import re

import pytest
from fastapi.testclient import TestClient
from test_sshserver import FakeBridge, app, audit_log, connect, fake, listening, open_console, run, until  # noqa: F401

import asyncssh
from console_web import sshkeys, sshserver
from console_web.users import MAX_KEYS, Role, UserError

PW = "correct-horse-battery"


def new(kind="ssh-ed25519", comment="alice@laptop", **kw):
    return asyncssh.generate_private_key(kind, comment=comment, **kw)


def pub(key, form="openssh"):
    return key.export_public_key(form).decode()


def give(app, name, key):
    return app.state.users.add_key(name, sshkeys.parse(pub(key)))


# ---- what is accepted
@pytest.mark.parametrize("kind,kw,shown", [("ssh-ed25519", {}, "Ed25519"), ("ssh-rsa", {"key_size": 2048}, "RSA 2048"),
                                           ("ecdsa-sha2-nistp256", {}, "ECDSA"), ("ecdsa-sha2-nistp521", {}, "ECDSA")])
def test_accepted(kind, kw, shown):
    k = new(kind, **kw)
    p = sshkeys.parse("\ufeff " + pub(k) + "\r\n\r\n")
    assert (p.kind, p.comment, p.fingerprint) == (shown, "alice@laptop", k.get_fingerprint())
    assert p.data == " ".join(pub(k).split()[:2]) and sshkeys.parse(pub(k, "rfc4716")).data == p.data


def test_refused():
    k = new()
    private = k.export_private_key("openssh").decode()
    line = pub(k)
    for text, why in ((private, "private key"), ("PuTTY-User-Key-File-3: ssh-ed25519\nx", "private key"), ("", "Choose a file"),
                      (line + "\n" + pub(new()), "One key"), ('command="sh" ' + line, "not a supported"),
                      ("cert-authority " + line, "not a supported"), ("hello", "not a supported"), ("ssh-ed25519", "cannot be read"),
                      ("ssh-ed25519 AAAA", "cannot be read"), (line[:40], "cannot be read"), ("ssh-dss AAAA", "not a supported"),
                      ("ssh-ed25519 " + "A" * 20000, "too long"), (pub(new("ssh-rsa", key_size=1024)), "2048 to 8192")):
        with pytest.raises(ValueError, match=why):
            sshkeys.parse(text)


def test_store(app):
    u = app.state.users
    u.create("alice", PW, Role.OPERATOR)
    u.create("bob", PW, Role.VIEWER)
    u.record_ldap_login("dora", Role.VIEWER)
    k = new()
    p = give(app, "alice", k)
    assert u.key_user("alice", p).username == "alice" and u.key_user("bob", p) is None and u.key_user("../x", p) is None
    for name in ("alice", "dora", "nobody"):        # already there, directory user, unknown
        with pytest.raises(UserError):
            give(app, name, k)
    give(app, "bob", k)                             # one person may have two accounts
    u.set_enabled("alice", False)
    assert u.key_user("alice", p) is None
    for _ in range(MAX_KEYS - 1):
        give(app, "bob", new())
    with pytest.raises(UserError, match="at most"):
        give(app, "bob", new())
    u.delete("alice")
    u.create("alice", PW, Role.ADMIN)               # a new alice does not get the old key
    assert u.keys("alice") == [] and u.key_user("alice", p) is None
    with pytest.raises(UserError):
        u.delete_key("alice", p.fingerprint)


# ---- the pages
@pytest.fixture
def web(app):
    def login(name, role):
        if app.state.users.get(name) is None:
            app.state.users.create(name, PW, role)
        c = TestClient(app, base_url="https://testserver")
        c.post("/login", data={"username": name, "password": PW})
        return c, app.state.sessions.get(c.cookies.get("cw_session")).csrf
    return login


def test_add_and_remove_your_own(app, web, audit_log):
    c, csrf = web("alice", Role.VIEWER)
    k, k2 = new(), new(comment="<b>x</b>")
    r = c.post("/account/keys", data={"csrf": csrf, "current": PW}, files={"file": ("id.pub", pub(k))})
    assert "Key added." in r.text and k.get_fingerprint() in r.text and "alice@laptop" in r.text
    r = c.post("/account/keys", data={"csrf": csrf, "current": PW, "key": pub(k2)})
    assert "<b>x" not in r.text and "&lt;b&gt;x" in r.text
    assert "action=ssh_key_added" in audit_log.text and k.get_fingerprint() in audit_log.text
    r = c.post("/account/keys/remove", data={"csrf": csrf, "fingerprint": k.get_fingerprint()})
    assert "Key removed." in r.text and [x.fingerprint for x in app.state.users.keys("alice")] == [k2.get_fingerprint()]
    assert "/account/keys" in c.get("/account").text


def test_your_own_key_needs_your_password_and_csrf(app, web):
    c, csrf = web("alice", Role.ADMIN)
    k = pub(new())
    assert c.post("/account/keys", data={"current": PW, "key": k}).status_code == 403
    assert c.post("/users/alice/keys", data={"csrf": csrf, "key": k}, follow_redirects=False).headers["location"] == "/account/keys"
    codes = [c.post("/account/keys", data={"csrf": csrf, "current": "wrong", "key": k}).status_code for _ in range(6)]
    assert codes == [400] * 5 + [429] and app.state.users.keys("alice") == []


def test_private_key_is_not_shown_again_or_logged(web, app, audit_log):
    c, csrf = web("alice", Role.VIEWER)
    secret = new().export_private_key("openssh").decode()
    r = c.post("/account/keys", data={"csrf": csrf, "current": PW, "key": secret})
    line = secret.splitlines()[2]
    assert r.status_code == 400 and "private key" in r.text and line not in r.text and line not in audit_log.text
    r = c.post("/account/keys", data={"csrf": csrf, "current": "wrong", "key": secret})
    assert line not in r.text


def test_admin_for_others(app, web):
    app.state.users.create("bob", PW, Role.VIEWER)
    app.state.users.record_ldap_login("dora", Role.VIEWER)
    c, csrf = web("boss", Role.ADMIN)
    k = new()
    assert 'href="/users/bob/keys"' in c.get("/users").text and 'href="/users/dora/keys"' not in c.get("/users").text
    assert "Key added." in c.post("/users/bob/keys", data={"csrf": csrf, "key": pub(k)}).text
    assert "Key removed." in c.post("/users/bob/keys/remove", data={"csrf": csrf, "fingerprint": k.get_fingerprint()}).text
    assert c.get("/users/dora/keys").status_code == 404 and c.get("/users/nobody/keys").status_code == 404


def test_only_admins_for_others(app, web):
    app.state.users.create("bob", PW, Role.VIEWER)
    c, csrf = web("olive", Role.OPERATOR)
    k = new()
    assert c.get("/users/bob/keys").status_code == 403
    assert c.post("/users/bob/keys", data={"csrf": csrf, "key": pub(k)}).status_code == 403
    assert c.post("/users/bob/keys/remove", data={"csrf": csrf, "fingerprint": "x"}).status_code == 403
    assert TestClient(app, base_url="https://testserver").get("/account/keys").status_code == 401


# ---- the login
def with_key(port, key, username="alice", **kw):
    return asyncssh.connect("127.0.0.1", port, username=username, client_keys=[key] if key else None, known_hosts=None,
                            agent_path=None, **{"password": None, "preferred_auth": "publickey", **kw})


@pytest.mark.parametrize("kind,kw", [("ssh-ed25519", {}), ("ssh-rsa", {"key_size": 2048}), ("ecdsa-sha2-nistp256", {})])
def test_login_with_a_key(app, audit_log, kind, kw):
    app.state.users.create("alice", PW, Role.OPERATOR)
    k = new(kind, **kw)
    give(app, "alice", k)

    async def main():
        async with listening(app) as port, with_key(port, k, "Alice") as conn:
            _, out, bridge = await open_console(conn)
            assert out.startswith(b"serial5") and any("alice" in str(a) for a in bridge.argv)
            assert await until(lambda: app.state.users.keys("alice")[0].last_used)
    run(main())
    assert re.search(r"action=ssh_login user=alice .*key=SHA256:", audit_log.text) and app.state.users.get("alice").last_login


class Forged(asyncssh.public_key.SSHLocalKeyPair):
    """Offers the public key of somebody else, and signs with its own private key."""
    def __init__(self, own, victim):
        super().__init__(own)
        self.public_data = victim.public_data
        self.key_public_data = victim.public_data


def refused(app, *keys, username="alice"):
    async def main():
        async with listening(app) as port:
            for k in keys:
                with pytest.raises((asyncssh.PermissionDenied, asyncssh.ConnectionLost)):
                    async with with_key(port, k, username):
                        pass
    run(main())
    assert FakeBridge.instances == []


def test_refused_logins(app, audit_log):
    app.state.users.create("alice", PW, Role.ADMIN)
    app.state.users.create("bob", PW, Role.VIEWER)
    alice, bob, stranger = new(), new(), new()
    give(app, "alice", alice)
    give(app, "bob", bob)
    ca = new()
    cert = ca.generate_user_certificate(bob, "x", principals=["alice"])
    refused(app, stranger, bob, Forged(stranger, alice), Forged(bob, alice), (bob, cert))
    assert "action=ssh_login " not in audit_log.text
    app.state.users.set_enabled("bob", False)
    refused(app, bob, username="bob")
    app.state.users.delete_key("alice", alice.get_fingerprint())
    refused(app, alice)


class Conn:
    username = None

    def get_extra_info(self, what):
        return {"peername": ("192.0.2.1", 1), "username": self.username}[what]


def test_asking_about_a_key_logs_nobody_in(app):
    """Anyone can ask whether a public key is allowed. That must not decide who gets the session."""
    app.state.users.create("alice", PW, Role.ADMIN)
    app.state.users.create("bob", PW, Role.VIEWER)
    alice, bob = new(), new()
    give(app, "alice", alice)
    give(app, "bob", bob)

    async def server(*asked, password_for=None, final):
        s = sshserver._Server(sshserver.SshContext(app=app), "serial5")
        conn = Conn()
        s.connection_made(conn)
        for name, key in asked:
            await s.validate_public_key(name, key.convert_to_public())
            assert s.user is None
        if password_for:
            assert await s.validate_password(password_for, PW)
        conn.username = final
        s.auth_completed()
        return s.user.username if s.user else None

    async def main():
        assert await server(("alice", alice), final="bob") is None
        assert await server(("alice", alice), password_for="bob", final="bob") == "bob"
        assert await server(("alice", alice), ("bob", bob), final="bob") == "bob"
        assert await server(("alice", alice), ("alice", bob), final="alice") is None      # last answer was no
        assert await server(("alice", alice), final="alice") == "alice"
    run(main())


def test_wrong_keys_do_not_lock_the_password(app):
    app.state.users.create("alice", PW, Role.VIEWER)
    strangers = [new() for _ in range(7)]

    async def main():
        async with listening(app) as port:
            async with asyncssh.connect("127.0.0.1", port, username="alice", client_keys=strangers, password=PW, known_hosts=None,
                                        agent_path=None, preferred_auth="publickey,password") as conn:
                await open_console(conn)
    run(main())


def test_key_login_still_ends_when_disabled(app):
    app.state.users.create("alice", PW, Role.OPERATOR)
    k = new()
    give(app, "alice", k)

    async def main():
        async with listening(app, check_every=0.05) as port, with_key(port, k) as conn:
            proc, _, _ = await open_console(conn)
            app.state.users.set_enabled("alice", False)
            await asyncio.wait_for(proc.wait_closed(), 5)
    run(main())
