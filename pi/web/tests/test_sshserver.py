"""SSH listener: logins through the web users/throttle, then a console client bridge.

Runs everywhere: a fake bridge stands in for the pty + `console` client."""
import asyncio
import contextlib
import json
import logging
import warnings

import pytest

from console_web import terminal
from console_web.app import create_app
from console_web.users import Role

with warnings.catch_warnings():
    # Newer `cryptography` warns about DSA when asyncssh is imported.
    warnings.simplefilter("ignore", Warning)
    import asyncssh

    from console_web import sshserver

PW = "correct-horse-battery"
BANNER = "serial5 core-sw — Ctrl-E c . to disconnect".encode()


class FakeBridge:
    instances = []

    def __init__(self, argv):
        self.argv = argv
        self.writes = []
        self.resizes = []
        self.started = False
        self.closed = False
        self.q = asyncio.Queue()
        FakeBridge.instances.append(self)

    async def start(self):
        self.started = True

    async def read(self):
        return await self.q.get()

    async def write(self, data, atomic=False):
        self.writes.append(data)
        return True

    def resize(self, cols, rows):
        self.resizes.append((cols, rows))

    async def close(self):
        self.closed = True


@pytest.fixture(autouse=True)
def fake():
    FakeBridge.instances = []
    return FakeBridge


@pytest.fixture
def app(settings):
    a = create_app(settings)
    settings.ports_json.write_text(
        json.dumps({"serial5": {"label": "core-sw", "baud": 9600}}), encoding="utf-8")
    return a


@pytest.fixture
def audit_log(caplog):
    caplog.set_level(logging.INFO, logger="console_web.audit")
    return caplog


KEY = None


def host_key():
    global KEY
    if KEY is None:
        KEY = asyncssh.generate_private_key("ssh-ed25519")
    return KEY


def run(coro, timeout=20):
    asyncio.run(asyncio.wait_for(coro, timeout))


async def until(cond, timeout=5.0):
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while loop.time() < end:
        if cond():
            return True
        await asyncio.sleep(0.01)
    return False


@contextlib.asynccontextmanager
async def listening(app, check_every=10.0):
    ctx = sshserver.SshContext(app=app, bridge_factory=FakeBridge, check_every=check_every)
    acceptor = await sshserver.start_listener(ctx, 5, host_key(), listen_port=0,
                                              listen_host="127.0.0.1")
    try:
        yield acceptor.get_port()
    finally:
        acceptor.close()
        await acceptor.wait_closed()


def connect(port, username="alice", password=PW, **kw):
    kw.setdefault("preferred_auth", "password")
    return asyncssh.connect("127.0.0.1", port, username=username, password=password,
                            known_hosts=None, client_keys=None, agent_path=None, **kw)


async def read_until(stream, needle, timeout=5.0):
    buf = b""
    while needle not in buf:
        chunk = await asyncio.wait_for(stream.read(4096), timeout)
        if not chunk:
            break
        buf += chunk
    return buf


async def open_console(conn, **kw):
    proc = await conn.create_process(term_type="xterm", encoding=None, **kw)
    out = await read_until(proc.stdout, b"disconnect")
    assert await until(lambda: FakeBridge.instances and FakeBridge.instances[-1].started)
    return proc, out, FakeBridge.instances[-1]


# ---- pure logic -------------------------------------------------------------

def test_client_argv_without_escape():
    from console_web.users import User
    u = User("alice", Role.OPERATOR, "local", True)
    assert terminal.client_argv("serial5", u, escape=False) == \
        ["console", "-l", "alice", "serial5"]
    v = User("alice", Role.VIEWER, "local", True)
    assert terminal.client_argv("serial5", v, escape=False) == \
        ["console", "-l", "alice", "-s", "serial5"]


def test_ssh_input():
    assert sshserver.ssh_input(b"\x05cf", Role.VIEWER) == b""
    assert sshserver.ssh_input(b"a\xfe\xfd\x05c.", Role.OPERATOR) == b"a\xfe\xfd\x05c."
    assert sshserver.ssh_input(b"x", Role.ADMIN) == b"x"


def test_constants():
    assert (sshserver.BASE_PORT, sshserver.KEEPALIVE, sshserver.KEEPALIVE_MAX) == (3000, 30, 3)


def test_ssh_host_key_path(settings):
    assert settings.ssh_host_key == settings.etc_dir / "ssh_host_ed25519_key"


# ---- sessions -----------------------------------------------------------------

def test_operator_gets_console(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, out, bridge = await open_console(conn)
            assert out.startswith(BANNER)
            assert bridge.argv == ["console", "-l", "alice", "serial5"]
            proc.stdin.write(b"x\x05c.")
            assert await until(lambda: b"".join(bridge.writes) == b"x\x05c.")
            bridge.q.put_nowait(b"hello")
            assert b"hello" in await read_until(proc.stdout, b"hello")
            bridge.q.put_nowait(b"")  # console client exited
            await asyncio.wait_for(proc.wait_closed(), 5)
            assert proc.exit_status == 0
            assert await until(lambda: bridge.closed and not app.state.bridges)
    run(go())


def test_username_normalised(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port, connect(port, username=" Alice ") as conn:
            _, _, bridge = await open_console(conn)
            assert bridge.argv == ["console", "-l", "alice", "serial5"]
    run(go())


def test_viewer_input_dropped(app):
    app.state.users.create("alice", PW, Role.VIEWER)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn)
            assert "-s" in bridge.argv
            proc.stdin.write(b"\x05cf")
            await asyncio.sleep(0.2)
            assert b"".join(bridge.writes) == b""
    run(go())


def test_wrong_password_refused(app, audit_log):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port:
            with pytest.raises(asyncssh.PermissionDenied):
                async with connect(port, password="wrong-password-xyz"):
                    pass
    run(go())
    assert "action=ssh_login_failed" in audit_log.text
    assert "port=serial5" in audit_log.text and "ip=127.0.0.1" in audit_log.text
    assert "wrong-password-xyz" not in audit_log.text
    assert not FakeBridge.instances


def test_ssh_failures_count_for_web_throttle(app, audit_log):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port:
            for _ in range(5):
                with pytest.raises(asyncssh.PermissionDenied):
                    async with connect(port, password="wrong-password-xyz"):
                        pass
            assert app.state.throttle.blocked("alice", "192.0.2.1")
            with pytest.raises(asyncssh.PermissionDenied):
                async with connect(port):
                    pass
            # The right password while blocked does not reset the throttle.
            assert app.state.throttle.blocked("alice", "192.0.2.1")
    run(go())
    assert not FakeBridge.instances
    assert PW not in audit_log.text


def test_ssh_login_resets_user_failures(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port:
            for _ in range(4):
                with pytest.raises(asyncssh.PermissionDenied):
                    async with connect(port, password="wrong-password-xyz"):
                        pass
            async with connect(port):
                pass
            with pytest.raises(asyncssh.PermissionDenied):
                async with connect(port, password="wrong-password-xyz"):
                    pass
            assert not app.state.throttle.blocked("alice", "192.0.2.1")
    run(go())


def test_kbdint_login(app):
    app.state.users.create("alice", PW, Role.OPERATOR)
    prompts = []

    class Client(asyncssh.SSHClient):
        def kbdint_auth_requested(self):
            return ""

        def kbdint_challenge_received(self, name, instructions, lang, p):
            prompts.append(list(p))
            return [PW] if p else []

    async def go():
        async with listening(app) as port, connect(
                port, password=None, password_auth=False, client_factory=Client,
                preferred_auth="keyboard-interactive") as conn:
            _, out, bridge = await open_console(conn)
            assert out.startswith(BANNER)
    run(go())
    assert prompts == [[("Password:", False)]]


def test_ldap_user_via_callback(app):
    calls = []

    def ldap(username, password):
        calls.append(username)
        if password != PW:
            return None
        return app.state.users.record_ldap_login(username, Role.OPERATOR)

    app.state.ldap_login = ldap

    async def go():
        async with listening(app) as port, connect(port, username="bob") as conn:
            _, _, bridge = await open_console(conn)
            assert bridge.argv == ["console", "-l", "bob", "serial5"]
    run(go())
    assert calls == ["bob"]


def test_no_pty_refused(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            result = await conn.run("ls")
            assert result.exit_status == 1
            assert "a terminal is required (ssh -t)" in result.stderr
    run(go())
    assert not FakeBridge.instances


def test_sftp_and_forwarding_refused(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            with pytest.raises(asyncssh.Error):
                await conn.start_sftp_client()
            # What local port forwarding does for each forwarded connection.
            with pytest.raises(asyncssh.ChannelOpenError):
                await conn.create_connection(asyncssh.SSHTCPSession, "127.0.0.1", 22)
            with pytest.raises(asyncssh.ChannelListenError):
                await conn.forward_remote_port("", 0, "127.0.0.1", 22)
            result = await conn.run(term_type="xterm", subsystem="netconf")
            assert result.exit_status == 1
    run(go())
    assert not FakeBridge.instances


def test_role_lowered_ends_session(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app, check_every=0.05) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn)
            app.state.users.set_role("alice", Role.VIEWER)
            assert b"[session ended]" in await read_until(proc.stdout, b"[session ended]")
            await asyncio.wait_for(proc.wait_closed(), 5)
            assert await until(lambda: bridge.closed and not app.state.bridges)
    run(go())


def test_disabled_user_ends_session(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app, check_every=0.05) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn)
            app.state.users.set_enabled("alice", False)
            assert b"[session ended]" in await read_until(proc.stdout, b"[session ended]")
            await asyncio.wait_for(proc.wait_closed(), 5)
            assert await until(lambda: bridge.closed and not app.state.bridges)
    run(go())


def test_bridge_limit(app):
    app.state.users.create("alice", PW, Role.OPERATOR)
    app.state.bridges.update(object() for _ in range(terminal.MAX_BRIDGES))

    async def go():
        async with listening(app) as port, connect(port) as conn:
            result = await conn.run(term_type="xterm")
            assert result.exit_status == 1
            assert "too many sessions" in result.stderr
    run(go())
    assert not FakeBridge.instances
    assert len(app.state.bridges) == terminal.MAX_BRIDGES


def test_one_session_per_connection(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            await open_console(conn)
            result = await conn.run(term_type="xterm")
            assert result.exit_status == 1
    run(go())
    assert len(FakeBridge.instances) == 1


def test_resize_passed(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn, term_size=(80, 24))
            assert await until(lambda: (80, 24) in bridge.resizes)
            proc.change_terminal_size(100, 40)
            assert await until(lambda: (100, 40) in bridge.resizes)
    run(go())


def test_client_hangup_closes_bridge(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port:
            async with connect(port) as conn:
                _, _, bridge = await open_console(conn)
            assert await until(lambda: bridge.closed and not app.state.bridges)
    run(go())


def test_audit_open_close_via_ssh(app, audit_log):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn)
            bridge.q.put_nowait(b"")
            await asyncio.wait_for(proc.wait_closed(), 5)
            assert await until(lambda: not app.state.bridges)
    run(go())
    lines = audit_log.text.splitlines()
    login = [x for x in lines if "action=ssh_login " in x]
    opened = [x for x in lines if "action=console_open" in x]
    closed = [x for x in lines if "action=console_close" in x]
    assert len(login) == 1 and "user=alice" in login[0] and "port=serial5" in login[0]
    assert len(opened) == 1 and len(closed) == 1
    for line in opened + closed:
        assert "via=ssh" in line and "port=serial5" in line and "user=alice" in line
    assert "role=operator" in opened[0] and "ip=127.0.0.1" in opened[0]
    assert "reason=console_exited" in closed[0]
    assert PW not in audit_log.text
