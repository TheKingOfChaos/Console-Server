"""SSH listener: logins through the web users/throttle, then a console client bridge.

Runs everywhere: a fake bridge stands in for the pty + `console` client."""
import asyncio
import contextlib
import json
import logging
import time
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
BANNER = b"serial5 core-sw - Ctrl-E c . to disconnect"


class FakeBridge:
    instances = []

    def __init__(self, argv):
        self.argv = argv
        self.writes = []
        self.atomic = []
        self.stuck = False
        self.busy = False  # atomic writes return False: the pty is not draining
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
        if atomic and self.stuck:
            raise terminal.BridgeStuck("partial")
        if atomic and self.busy:
            return False
        self.writes.append(data)
        self.atomic.append(atomic)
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
async def listening(app, check_every=10.0, **kw):
    ctx = sshserver.SshContext(app=app, bridge_factory=FakeBridge, check_every=check_every,
                               **kw)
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

T = terminal.TOOLBAR


def translate(*chunks):
    tr = sshserver.EscapeTranslator()
    return [seg for c in chunks for seg in tr.feed(c)]


def ssh_in(role, *chunks):
    tr = sshserver.EscapeTranslator()
    return [seg for c in chunks for seg in sshserver.ssh_input(c, role, tr)]


@pytest.mark.parametrize("label, expected", [
    ("core-sw", b"serial5 core-sw - Ctrl-E c . to disconnect\r\n"),
    ("", b"serial5 - Ctrl-E c . to disconnect\r\n"),
    ("  r1 \x1b[2J", b"serial5 r1 [2J - Ctrl-E c . to disconnect\r\n"),
])
def test_banner_is_plain_ascii(label, expected):
    """Plain ASCII, so a terminal in any character set (Latin-1, a serial terminal, ...) shows it
    right; control characters from a label never reach the user's terminal."""
    out = sshserver.banner("serial5", label)
    assert out == expected
    assert out.isascii()


def test_banner_drops_non_ascii_from_label():
    assert sshserver.banner("serial5", "café—rack").isascii()


def test_ssh_input_viewer_keeps_only_disconnect():
    assert ssh_in(Role.VIEWER, b"x\x05c.y") == [(T["disconnect"], True)]
    assert ssh_in(Role.VIEWER, b"\x05", b"c", b".") == [(T["disconnect"], True)]
    assert ssh_in(Role.VIEWER, b"\x05c", b".") == [(T["disconnect"], True)]


@pytest.mark.parametrize("typed", [b"\x05cf", b"\x05cl1", b"hello\r", b"\x05c|", b"\x05x",
                                   T["disconnect"], T["write"], T["break"]])
def test_ssh_input_viewer_drops_everything_else(typed):
    assert ssh_in(Role.VIEWER, typed) == []


def test_ssh_input_strips_private_escape_bytes():
    assert ssh_in(Role.OPERATOR, b"a\xfe\xfdb") == [(b"ab", False)]
    assert ssh_in(Role.ADMIN, b"\xfe.\xfd") == [(b".", False)]
    assert ssh_in(Role.OPERATOR, b"\x05\xfec\xfd.") == [(T["disconnect"], True)]


def test_ssh_input_operator_gets_all_commands():
    assert ssh_in(Role.OPERATOR, b"a\x05cf\x05cl1\x05c.") == [
        (b"a", False), (T["write"], True), (T["break"], True), (T["disconnect"], True)]


def test_translator_plain_text():
    assert translate(b"hello\r") == [(b"hello\r", False)]
    assert translate(b"") == []


@pytest.mark.parametrize("typed,tool", [(b"\x05c.", "disconnect"), (b"\x05cf", "write"),
                                        (b"\x05cl1", "break")])
def test_translator_commands(typed, tool):
    assert translate(b"a" + typed + b"b") == [(b"a", False), (T[tool], True), (b"b", False)]


@pytest.mark.parametrize("typed", [b"\x05c|", b"\x05cd", b"\x05c;", b"\x05c?",
                                   b"\x05cl0", b"\x05cla", b"\x05x", b"\x05\r"])
def test_translator_other_sequences_are_plain(typed):
    assert translate(typed) == [(typed, False)]


def test_translator_split_across_reads():
    assert translate(b"\x05c", b"l1") == [(T["break"], True)]
    assert translate(b"\x05", b"c", b"l", b"1") == [(T["break"], True)]
    assert translate(b"x\x05", b"c|") == [(b"x", False), (b"\x05c|", False)]


def test_translator_ctrl_e_twice():
    # The first Ctrl-E is not followed by c: it goes through; the second starts a command.
    assert translate(b"\x05\x05c.") == [(b"\x05", False), (T["disconnect"], True)]


def test_translator_partial_held_back():
    tr = sshserver.EscapeTranslator()
    assert tr.feed(b"ab\x05c") == [(b"ab", False)]
    assert tr.feed(b"") == []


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
            assert bridge.argv == ["console", "-e", "M-~M-}", "-l", "alice", "serial5"]
            proc.stdin.write(b"x\xfey\xfd")
            assert await until(lambda: b"".join(bridge.writes) == b"xy")
            bridge.q.put_nowait(b"hello")
            assert b"hello" in await read_until(proc.stdout, b"hello")
            bridge.q.put_nowait(b"")  # console client exited
            await asyncio.wait_for(proc.wait_closed(), 5)
            assert proc.exit_status == 0
            assert await until(lambda: bridge.closed and not app.state.bridges)
    run(go())


def test_console_client_hint_hidden(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, out, bridge = await open_console(conn)
            bridge.q.put_nowait(terminal.CLIENT_HINT[:9])
            bridge.q.put_nowait(terminal.CLIENT_HINT[9:] + b"r169 login: ")
            out += await read_until(proc.stdout, b"login: ")
            assert b"r169 login: " in out and b"for help" not in out
    run(go())


def test_username_normalised(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port, connect(port, username=" Alice ") as conn:
            _, _, bridge = await open_console(conn)
            assert bridge.argv == ["console", "-e", "M-~M-}", "-l", "alice", "serial5"]
    run(go())


def test_conserver_commands_reach_device_as_plain_bytes(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn)
            proc.stdin.write(b"\x05c|")
            assert await until(lambda: bridge.writes == [b"\x05c|"])
            proc.stdin.write(b"\x05cd")
            assert await until(lambda: b"".join(bridge.writes) == b"\x05c|\x05cd")
            proc.stdin.write(b"\x05c;")
            assert await until(lambda: b"".join(bridge.writes) == b"\x05c|\x05cd\x05c;")
            assert all(atomic is False for atomic in bridge.atomic)
            joined = b"".join(bridge.writes)
            assert b"\xfe" not in joined and b"\xfd" not in joined
    run(go())


def test_escape_commands_become_toolbar_sequences(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn)
            proc.stdin.write(b"\x05c")
            await asyncio.sleep(0.1)
            assert bridge.writes == []  # held until the command is complete
            proc.stdin.write(b"l1")
            assert await until(lambda: bridge.writes == [T["break"]])
            proc.stdin.write(b"\x05cf")
            assert await until(lambda: bridge.writes == [T["break"], T["write"]])
            proc.stdin.write(b"\x05c.")
            assert await until(lambda: bridge.writes == [T["break"], T["write"],
                                                         T["disconnect"]])
            assert bridge.atomic == [True, True, True]
    run(go())


def test_stuck_toolbar_write_ends_session(app, audit_log):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn)
            bridge.stuck = True
            proc.stdin.write(b"\x05c.")
            await asyncio.wait_for(proc.wait_closed(), 5)
            assert await until(lambda: bridge.closed and not app.state.bridges)
    run(go())
    assert "reason=pty_stuck" in audit_log.text


def test_viewer_input_dropped(app):
    app.state.users.create("alice", PW, Role.VIEWER)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn)
            assert bridge.argv == ["console", "-e", "M-~M-}", "-l", "alice", "-s", "serial5"]
            for typed in (b"\x05cf", b"\x05cl1", b"hello\r", b"\x05c|", T["write"]):
                proc.stdin.write(typed)
            await asyncio.sleep(0.2)
            assert bridge.writes == []
    run(go())


def test_viewer_can_disconnect(app):
    app.state.users.create("alice", PW, Role.VIEWER)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn)
            proc.stdin.write(b"abc\x05c.")
            assert await until(lambda: bridge.writes == [T["disconnect"]])
            assert bridge.atomic == [True]
    run(go())


def test_viewer_can_disconnect_split_across_reads(app):
    app.state.users.create("alice", PW, Role.VIEWER)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn)
            for part in (b"\x05", b"c", b"."):
                proc.stdin.write(part)
                await asyncio.sleep(0.05)
            assert await until(lambda: bridge.writes == [T["disconnect"]])
    run(go())


def test_operator_ssh_break_sends_serial_break(app):
    """OpenSSH's ~B (an SSH break request) sends a serial break, like Ctrl-E c l 1."""
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn)
            proc.send_break(500)
            assert await until(lambda: bridge.writes == [T["break"]])
            assert bridge.atomic == [True]
            proc.stdin.write(b"x")  # the session goes on afterwards
            assert await until(lambda: bridge.writes == [T["break"], b"x"])
    run(go())


def test_viewer_ssh_break_ignored(app):
    app.state.users.create("alice", PW, Role.VIEWER)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn)
            proc.send_break(500)
            proc.stdin.write(b"\x05c.")  # something that does reach the bridge, after the break
            assert await until(lambda: bridge.writes == [T["disconnect"]])
    run(go())


def test_ssh_break_on_stuck_pty_ends_session(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn)
            bridge.stuck = True
            proc.send_break(500)
            await asyncio.wait_for(proc.wait_closed(), 5)
            assert proc.exit_status == 1
            assert bridge.writes == []
    run(go())


BUSY = b"\r\n[port busy: command not sent, try again]\r\n"


@pytest.mark.parametrize("send", ["typed", "ssh_break"])
def test_busy_pty_tells_the_user(app, send):
    """A command the pty cannot take is not dropped silently: the SSH user is told, as the
    browser is, and the session goes on."""
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn)
            bridge.busy = True
            if send == "typed":
                proc.stdin.write(b"\x05cf")
            else:
                proc.send_break(500)
            assert BUSY in await read_until(proc.stdout, BUSY)
            assert bridge.writes == []
            bridge.busy = False
            proc.stdin.write(b"\x05cf")  # a retry works
            assert await until(lambda: bridge.writes == [T["write"]])
    run(go())


def test_demoted_operator_filtered_on_next_keystroke(app):
    """The watcher (every 10 s here) has not run yet; every read re-reads the role, as the
    browser terminal does for every frame, so a demotion applies to the very next keystroke."""
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn)
            proc.stdin.write(b"a")
            assert await until(lambda: bridge.writes == [b"a"])
            app.state.users.set_role("alice", Role.VIEWER)
            proc.stdin.write(b"\x05cfb\x05cl1")
            proc.send_break(500)
            await asyncio.sleep(0.2)
            assert bridge.writes == [b"a"]
            proc.stdin.write(b"\x05c.")  # still allowed: the Viewer's way out
            assert await until(lambda: bridge.writes == [b"a", T["disconnect"]])
    run(go())


def test_role_never_above_login_role_on_recheck(app):
    app.state.users.create("alice", PW, Role.VIEWER)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn)
            app.state.users.set_role("alice", Role.ADMIN)
            proc.stdin.write(b"x\x05cf")
            await asyncio.sleep(0.2)
            assert bridge.writes == []
    run(go())


@pytest.mark.parametrize("change", ["disable", "delete"])
def test_input_recheck_ends_session_for_gone_user(app, audit_log, change):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        async with listening(app) as port, connect(port) as conn:
            proc, _, bridge = await open_console(conn)
            if change == "disable":
                app.state.users.set_enabled("alice", False)
            else:
                app.state.users.delete("alice")
            proc.stdin.write(b"x")
            assert b"[session ended]" in await read_until(proc.stdout, b"[session ended]")
            await asyncio.wait_for(proc.wait_closed(), 5)
            assert bridge.writes == []
            assert await until(lambda: bridge.closed and not app.state.bridges)
    run(go())
    assert "reason=session_ended" in audit_log.text


def test_preauth_limiter_totals_and_per_ip():
    lim = sshserver.PreAuthLimiter(total=3, per_ip=2)
    assert lim.admit("10.0.0.1") and lim.admit("10.0.0.1")
    assert not lim.admit("10.0.0.1")          # per address
    assert lim.admit("10.0.0.2")
    assert not lim.admit("10.0.0.3")          # in total
    lim.release("10.0.0.1")
    assert lim.admit("10.0.0.3")
    assert not lim.admit("10.0.0.1")          # total full again


def test_preauth_limiter_defaults_and_logs_once(caplog):
    lim = sshserver.PreAuthLimiter()
    assert (lim.total, lim.per_ip) == (10, 4)
    caplog.set_level(logging.WARNING, logger="console_web.sshserver")
    for i in range(4):
        assert lim.admit("10.0.0.9")
    for _ in range(3):
        assert not lim.admit("10.0.0.9")
    assert len([r for r in caplog.records if "waiting to log in" in r.getMessage()]) == 1
    lim.release("10.0.0.9")                   # back under: the next refusal is logged again
    assert lim.admit("10.0.0.9")
    assert not lim.admit("10.0.0.9")
    assert len([r for r in caplog.records if "waiting to log in" in r.getMessage()]) == 2


async def _raw_preauth(port):
    """A TCP client that reads the server's SSH banner and then just sits there."""
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    line = await asyncio.wait_for(reader.readline(), 5)
    return reader, writer, line


def test_preauth_cap_refuses_extra_connections(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        lim = sshserver.PreAuthLimiter(total=2, per_ip=2)
        async with listening(app, preauth=lim) as port:
            held = [await _raw_preauth(port) for _ in range(2)]
            assert all(line.startswith(b"SSH-2.0-") for _, _, line in held)
            with pytest.raises((asyncssh.Error, OSError)):
                async with connect(port):
                    pass
            held[0][1].close()                # one waiting client goes away ...
            assert await until(lambda: lim.waiting() == 1)
            async with connect(port) as conn:  # ... and a real login fits again
                await open_console(conn)
            for _, writer, _ in held[1:]:
                writer.close()
            assert await until(lambda: lim.waiting() == 0)
    run(go())


def test_logged_in_sessions_do_not_count(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        lim = sshserver.PreAuthLimiter(total=1, per_ip=1)
        async with listening(app, preauth=lim) as port:
            async with connect(port) as a, connect(port) as b:
                await open_console(a)
                await open_console(b)
                assert lim.waiting() == 0
    run(go())


def test_failed_login_frees_its_place(app):
    app.state.users.create("alice", PW, Role.OPERATOR)

    async def go():
        lim = sshserver.PreAuthLimiter(total=1, per_ip=1)
        async with listening(app, preauth=lim) as port:
            with pytest.raises(asyncssh.PermissionDenied):
                async with connect(port, password="wrong"):
                    pass
            assert await until(lambda: lim.waiting() == 0)
            async with connect(port) as conn:
                await open_console(conn)
    run(go())


def test_context_has_a_shared_limiter():
    a, b = sshserver.SshContext(app=None), sshserver.SshContext(app=None)
    assert isinstance(a.preauth, sshserver.PreAuthLimiter)
    assert a.preauth is not b.preauth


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


def test_ssh_login_error_is_a_failed_try(app, audit_log, monkeypatch):
    """A login check that raises counts towards the lockout, as a wrong password does."""
    from console_web import auth

    app.state.users.create("alice", PW, Role.OPERATOR)

    def boom(*a, **k):
        raise RuntimeError("users.db is locked")

    async def go():
        async with listening(app) as port:
            monkeypatch.setattr(auth, "authenticate", boom)
            for _ in range(5):
                with pytest.raises(asyncssh.PermissionDenied):
                    async with connect(port):
                        pass
            monkeypatch.undo()
            assert app.state.throttle.blocked("alice", "192.0.2.1")
            with pytest.raises(asyncssh.PermissionDenied):
                async with connect(port):
                    pass
    run(go())
    assert "error=RuntimeError" in audit_log.text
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
            assert bridge.argv == ["console", "-e", "M-~M-}", "-l", "bob", "serial5"]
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


# --- ListenerSet -------------------------------------------------------------------

class FakeListener:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True

    async def wait_closed(self):
        pass


class FakeStarter:
    def __init__(self, fail_once=()):
        self.fail_once, self.started = set(fail_once), []

    async def __call__(self, ctx, serial, host_key):
        if serial in self.fail_once:
            self.fail_once.discard(serial)
            raise OSError("address in use")
        lst = FakeListener()
        self.started.append((serial, lst))
        return lst


def make_set(boards, starter=None):
    from console_web.sshserver import ListenerSet, SshContext
    state = {"boards": boards}
    starter = starter or FakeStarter()
    ls = ListenerSet(SshContext(app=None), None, boards=lambda: state["boards"],
                     start=starter, every=0.01)
    return ls, state, starter


def ports_of(*boards):
    return {3000 + (b - 1) * 16 + j for b in boards for j in range(1, 17)}


def test_reconcile_opens_board_ports():
    ls, _, _ = make_set({1})
    run(ls.reconcile())
    assert ls.open_ports == set(range(3001, 3017))


def test_reconcile_adds_new_board():
    ls, state, starter = make_set({1})
    run(ls.reconcile())
    state["boards"] = {1, 3}
    run(ls.reconcile())
    assert ls.open_ports == ports_of(1, 3)
    assert len(starter.started) == 32  # board 1 was not restarted


def test_reconcile_closes_removed_board():
    ls, state, starter = make_set({1, 3})
    run(ls.reconcile())
    state["boards"] = {1}
    run(ls.reconcile())
    assert ls.open_ports == ports_of(1)
    closed = {n for n, lst in starter.started if lst.closed}
    assert closed == set(range(33, 49))


def test_failed_bind_retried(caplog):
    ls, _, starter = make_set({1}, FakeStarter(fail_once={5}))
    with caplog.at_level(logging.ERROR, logger="console_web.sshserver"):
        run(ls.reconcile())
        assert ls.open_ports == set(range(3001, 3017)) - {3005}
        run(ls.reconcile())
    assert ls.open_ports == set(range(3001, 3017))
    assert len(caplog.records) == 1


def test_failed_bind_logged_once_per_streak(caplog):
    class Always(FakeStarter):
        async def __call__(self, ctx, serial, host_key):
            if serial == 5:
                raise OSError("busy")
            return await super().__call__(ctx, serial, host_key)
    ls, _, _ = make_set({1}, Always())
    with caplog.at_level(logging.ERROR, logger="console_web.sshserver"):
        for _ in range(3):
            run(ls.reconcile())
    assert len(caplog.records) == 1


def test_boards_error_does_not_stop_run():
    from console_web.sshserver import ListenerSet, SshContext
    calls = []

    def boards():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")
        return {1}
    ls = ListenerSet(SshContext(app=None), None, boards=boards, start=FakeStarter(), every=0.01)

    async def go():
        task = asyncio.create_task(ls.run())
        await until(lambda: ls.open_ports)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    run(go())
    assert ls.open_ports == ports_of(1)


def test_close_stops_all():
    ls, _, starter = make_set({1, 2})
    run(ls.reconcile())
    run(ls.close())
    assert ls.open_ports == set()
    assert all(lst.closed for _, lst in starter.started)


class HangingListener(FakeListener):
    async def wait_closed(self):
        await asyncio.Event().wait()  # a live session keeps it open forever


class HangingStarter(FakeStarter):
    async def __call__(self, ctx, serial, host_key):
        lst = HangingListener()
        self.started.append((serial, lst))
        return lst


def test_reconcile_not_blocked_by_live_sessions():
    ls, state, starter = make_set({1, 3}, HangingStarter())
    run(ls.reconcile())
    state["boards"] = {1}
    run(asyncio.wait_for(ls.reconcile(), 2))
    assert ls.open_ports == ports_of(1)
    assert all(lst.closed for n, lst in starter.started if n > 32)


def test_close_not_blocked_by_live_sessions():
    ls, _, starter = make_set({1}, HangingStarter())
    run(ls.reconcile())
    run(asyncio.wait_for(ls.close(), 2))
    assert all(lst.closed for _, lst in starter.started)


@pytest.mark.parametrize("options", [{"term_type": "xterm"}, {}, {"subsystem": "netconf"}, {"command": "id"}])
def test_packet_size_zero_does_not_freeze_the_server(options, tmp_path):
    """CVE-2026-62949. The server runs in its own process: if the fault is back, it hangs, not the tests."""
    import os
    import subprocess
    import sys
    from pathlib import Path
    code = """
import asyncio, sys
sys.path[:0] = sys.argv[1:]
import test_sshserver as t
from console_web.config import get_settings
a = t.create_app(get_settings())
a.state.users.create("alice", t.PW, t.Role.VIEWER)
async def main():
    async with t.listening(a) as port:
        print(port, flush=True)
        await asyncio.sleep(60)
asyncio.run(main())
"""
    (tmp_path / "var/lib/console-web").mkdir(parents=True)
    (tmp_path / "etc/console-web").mkdir(parents=True)
    here = Path(__file__).resolve().parent
    server = subprocess.Popen([sys.executable, "-c", code, str(here), str(here.parent)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                              env={**os.environ, "CONSOLE_WEB_ROOT": str(tmp_path)})

    async def go():
        port = int(await asyncio.to_thread(server.stdout.readline))
        async with connect(port) as conn:
            proc = await conn.create_process(encoding=None, max_pktsize=0, **options)
            assert await asyncio.wait_for(proc.stdout.read(), 5) == b""
            await asyncio.wait_for(proc.wait_closed(), 5)
        async with connect(port) as conn:  # everybody else still gets in
            proc = await conn.create_process(encoding=None, term_type="xterm")
            assert b"serial5" in await read_until(proc.stdout, b"disconnect")
    try:
        run(go())
    finally:
        server.kill()
        server.communicate()
