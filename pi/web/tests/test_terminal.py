import asyncio
import os
import re
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from console_web import terminal
from console_web.app import create_app
from console_web.users import Role, User

PW = "correct-horse-battery"
FAKE = str(Path(__file__).resolve().parent / "fake_console.py")
ORIGIN = {"origin": "https://testserver"}
linux_only = pytest.mark.skipif(sys.platform == "win32", reason="pty bridge runs on Linux")


def user(role):
    return User("alice", role, "local", True)


# ---- pure logic -------------------------------------------------------------

def test_client_argv_viewer_spies():
    assert terminal.client_argv("serial21", user(Role.VIEWER)) == \
        ["console", "-e", "M-~M-}", "-l", "alice", "-s", "serial21"]
    assert terminal.client_argv("serial1", user(Role.OPERATOR)) == \
        ["console", "-e", "M-~M-}", "-l", "alice", "serial1"]
    assert terminal.client_argv("serial1", user(Role.ADMIN)) == \
        ["console", "-e", "M-~M-}", "-l", "alice", "serial1"]


def test_escape_and_toolbar():
    assert terminal.ESCAPE == b"\xfe\xfd"
    assert terminal.TOOLBAR == {"break": b"\xfe\xfdl1", "write": b"\xfe\xfdf",
                                "disconnect": b"\xfe\xfd."}


def test_filter_input_viewer_drops_all():
    assert terminal.filter_input(b"hello\r", Role.VIEWER) == b""
    assert terminal.filter_input(terminal.TOOLBAR["disconnect"], Role.VIEWER) == b""


def test_filter_strips_escape_bytes():
    assert terminal.filter_input(b"a\xfe\xfdb", Role.OPERATOR) == b"ab"
    assert terminal.filter_input(b"\xfe.\xfd\xfe\xfd.", Role.ADMIN) == b".."


def test_ctrl_e_passes_through():
    assert terminal.filter_input(b"\x05c|", Role.OPERATOR) == b"\x05c|"
    assert terminal.filter_input(b"\x05c.", Role.ADMIN) == b"\x05c."


@pytest.mark.parametrize("text,want", [
    ('{"type":"resize","cols":120,"rows":40}', {"type": "resize", "cols": 120, "rows": 40}),
    ('{"type":"tool","name":"break"}', {"type": "tool", "name": "break"}),
    ('{"type":"pong"}', {"type": "pong"}),
    ('{"type":"resize","cols":0,"rows":40}', None),
    ('{"type":"resize","cols":true,"rows":40}', None),
    ('{"type":"resize","cols":"80","rows":40}', None),
    ('{"type":"resize","cols":99999,"rows":40}', None),
    ('{"type":"tool","name":"rm"}', None),
    ('{"type":"other"}', None), ("[1]", None), ("not json", None), ("", None),
])
def test_parse_control(text, want):
    assert terminal.parse_control(text) == want


# ---- WebSocket route with a fake bridge (runs everywhere) --------------------

HINT = b"[Enter `M-~M-}?' for help]\r\n"


def test_client_hint_is_the_console_clients_first_line():
    assert terminal.CLIENT_HINT == HINT


@pytest.mark.parametrize("chunks, want", [
    ([HINT + b"[spying]\r\n"], b"[spying]\r\n"),               # watch-only: keep [spying]
    ([HINT], b""),
    ([HINT[:5], HINT[5:12], HINT[12:] + b"login: "], b"login: "),  # split across reads
    ([b"login: "], b"login: "),                                   # no hint at all
    ([b"[Ent", b"ry 5]\r\n"], b"[Entry 5]\r\n"),                 # looked like it, was not
    ([b"x", HINT], b"x" + HINT),                                  # only at the very start
    ([HINT, HINT], HINT),                                         # only once
])
def test_hint_filter(chunks, want):
    f = terminal.HintFilter()
    assert b"".join(f.feed(c) for c in chunks) + f.flush() == want


def test_hint_filter_flush_releases_held_prefix():
    f = terminal.HintFilter()
    assert f.feed(b"[Ente") == b""
    assert f.flush() == b"[Ente"
    assert f.feed(b"r") == b"r"


OPERATOR_HELLO = b"[connected to serial3 - press Enter if nothing shows]\r\n"


@pytest.mark.parametrize("role, want", [
    (Role.OPERATOR, b"[connected to serial3 - press Enter if nothing shows]\r\n"),
    (Role.ADMIN, b"[connected to serial3 - press Enter if nothing shows]\r\n"),
    (Role.VIEWER, b"[watching serial3 - read only]\r\n"),
])
def test_connect_line(role, want):
    """The browser terminal's first line, so an idle port does not look like a dead page."""
    assert terminal.connect_line("serial3", role) == want


class FakeBridge:
    instances = []

    def __init__(self, argv):
        self.argv = argv
        self.writes = []
        self.resizes = []
        self.closed = False
        self.q = None
        self.tool_result = "ok"
        FakeBridge.instances.append(self)

    first_output = b"hello"

    async def start(self):
        self.q = asyncio.Queue()
        self.q.put_nowait(self.first_output)

    async def read(self):
        return await self.q.get()

    async def write(self, data, atomic=False):
        if atomic and self.tool_result == "stuck":
            raise terminal.BridgeStuck("partial")
        if atomic and self.tool_result == "busy":
            return False
        self.writes.append(data)
        return True

    def resize(self, cols, rows):
        self.resizes.append((cols, rows))

    async def close(self):
        self.closed = True


@pytest.fixture
def fake(monkeypatch):
    FakeBridge.instances = []
    monkeypatch.setattr(terminal, "PtyBridge", FakeBridge)
    return FakeBridge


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


def wait_for(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def started(ws):
    """Wait for the session to start: the connect line, then the console's first output."""
    assert ws.receive_bytes().startswith(b"[")
    return ws.receive_bytes()


def hang_up(app, ws):
    """Browser closes the tab; wait until the server has torn the session down.

    (Leaving the `with` block while the handler still runs makes TestClient cancel it.)"""
    ws.close(1001)
    assert wait_for(lambda: not app.state.bridges)


def close_code(ws):
    """Read until the server closes; return (close code, all output bytes)."""
    out = b""
    while True:
        msg = ws.receive()
        if msg["type"] == "websocket.close":
            return msg.get("code"), out
        if msg.get("bytes"):
            out += msg["bytes"]


def test_ws_requires_login(client, fake):
    with pytest.raises(WebSocketDisconnect) as e:
        with client.websocket_connect("wss://testserver/ws/port/serial1", headers=ORIGIN):
            pass
    assert e.value.code == 4401 and not fake.instances


def test_ws_foreign_origin(app, client, fake):
    login(app, client, Role.ADMIN)
    with pytest.raises(WebSocketDisconnect) as e:
        with client.websocket_connect("wss://testserver/ws/port/serial1",
                                      headers={"origin": "https://evil.example"}):
            pass
    assert e.value.code == 4401 and not fake.instances


def test_ws_unknown_port(app, client, fake):
    login(app, client, Role.ADMIN)
    # Accepted, then closed with the code, so the browser can show why.
    with client.websocket_connect("wss://testserver/ws/port/b4p01", headers=ORIGIN) as ws:
        msg = ws.receive()
        assert msg["type"] == "websocket.close" and msg["code"] == 4404
    assert not fake.instances and not app.state.bridges


def test_ws_bridge_cap(app, client, fake):
    login(app, client, Role.ADMIN)
    app.state.bridges.update(object() for _ in range(terminal.MAX_BRIDGES))
    with client.websocket_connect("wss://testserver/ws/port/serial1", headers=ORIGIN) as ws:
        msg = ws.receive()
        assert msg["type"] == "websocket.close" and msg["code"] == 4429
        assert msg.get("reason") == "too many sessions"
    assert not fake.instances and len(app.state.bridges) == terminal.MAX_BRIDGES


def test_ws_slot_reserved_before_accept(app, client, fake, monkeypatch):
    from starlette.websockets import WebSocket
    seen = []
    real_accept = WebSocket.accept

    async def accept(self, *a, **k):
        seen.append(len(app.state.bridges))
        return await real_accept(self, *a, **k)
    monkeypatch.setattr(WebSocket, "accept", accept)
    login(app, client, Role.OPERATOR)
    with client.websocket_connect("wss://testserver/ws/port/serial1", headers=ORIGIN) as ws:
        started(ws)
        hang_up(app, ws)
    assert seen == [1]


def test_ws_audit_failure_releases_slot(app, client, fake, monkeypatch):
    real = terminal.audit.event

    def event(action, *a, **k):
        if action == "console_open":
            raise OSError("log disk full")
        return real(action, *a, **k)
    monkeypatch.setattr(terminal.audit, "event", event)
    login(app, client, Role.OPERATOR)
    with pytest.raises(Exception):
        with client.websocket_connect("wss://testserver/ws/port/serial1", headers=ORIGIN) as ws:
            ws.receive()
    assert wait_for(lambda: not app.state.bridges)
    assert fake.instances[0].closed


def test_ws_toolbar_busy(app, client, fake):
    login(app, client, Role.OPERATOR)
    with client.websocket_connect("wss://testserver/ws/port/serial1", headers=ORIGIN) as ws:
        started(ws)
        b = fake.instances[0]
        b.tool_result = "busy"
        ws.send_text('{"type":"tool","name":"break"}')
        assert ws.receive_text() == '{"type":"busy"}'
        assert b.writes == [] and not b.closed
        hang_up(app, ws)


def test_ws_toolbar_stuck_ends_session(app, client, fake):
    login(app, client, Role.OPERATOR)
    with client.websocket_connect("wss://testserver/ws/port/serial1", headers=ORIGIN) as ws:
        started(ws)
        b = fake.instances[0]
        b.tool_result = "stuck"
        ws.send_text('{"type":"tool","name":"disconnect"}')
        code, _ = close_code(ws)
        assert code == 1011
        assert wait_for(lambda: not app.state.bridges)
    assert b.closed


# ---- PtyBridge.write against a simulated full pty (runs everywhere) -------------

def pty_writer(monkeypatch, accept):
    """accept: list of how many bytes each os.write call takes (0 = EAGAIN);
    the last entry repeats."""
    written = bytearray()
    calls = []

    def write(fd, view):
        n = accept[min(len(calls), len(accept) - 1)]
        calls.append(n)
        if n == 0:
            raise BlockingIOError
        n = min(n, len(view))
        written.extend(bytes(view[:n]))
        return n
    monkeypatch.setattr(terminal, "_os_write", write)
    monkeypatch.setattr(terminal, "WRITE_TIMEOUT", 0.1)
    return written


def run_write(data, atomic):
    async def go():
        b = terminal.PtyBridge(["x"])
        b.master, b._loop = 99, asyncio.get_running_loop()
        return await b.write(data, atomic=atomic)
    return asyncio.run(go())


def test_write_toolbar_nothing_fits_writes_nothing(monkeypatch):
    written = pty_writer(monkeypatch, [0])
    assert run_write(terminal.TOOLBAR["break"], atomic=True) is False
    assert written == b""


def test_write_toolbar_partial_then_stuck_raises(monkeypatch):
    written = pty_writer(monkeypatch, [2, 0])
    with pytest.raises(terminal.BridgeStuck):
        run_write(terminal.TOOLBAR["break"], atomic=True)
    assert written == terminal.ESCAPE


def test_write_toolbar_partial_then_completes(monkeypatch):
    written = pty_writer(monkeypatch, [1, 0, 0, 1, 5])
    assert run_write(terminal.TOOLBAR["break"], atomic=True) is True
    assert written == terminal.TOOLBAR["break"]


def test_write_keyboard_partial_is_dropped(monkeypatch):
    written = pty_writer(monkeypatch, [3, 0])
    assert run_write(b"abcdef", atomic=False) is False
    assert written == b"abc"


def test_ws_operator_input_and_tools(app, client, fake, caplog):
    login(app, client, Role.OPERATOR)
    with caplog.at_level("INFO", logger="console_web.audit"):
        with client.websocket_connect("wss://testserver/ws/port/serial3", headers=ORIGIN) as ws:
            assert ws.receive_bytes() == OPERATOR_HELLO
            assert ws.receive_bytes() == b"hello"
            b = fake.instances[0]
            assert b.argv == ["console", "-e", "M-~M-}", "-l", "u", "serial3"]
            ws.send_bytes(b"a\xfe\xfdb\x05c|")
            ws.send_text('{"type":"tool","name":"break"}')
            ws.send_text('{"type":"tool","name":"bogus"}')
            ws.send_text('{"type":"resize","cols":100,"rows":30}')
            assert wait_for(lambda: b.resizes)
            assert b.writes == [b"ab\x05c|", terminal.TOOLBAR["break"]]
            assert b.resizes == [(100, 30)]
            assert len(app.state.bridges) == 1
            hang_up(app, ws)
        assert b.closed
        assert wait_for(lambda: not app.state.bridges)
        assert wait_for(lambda: "console_close" in caplog.text)
    text = caplog.text
    assert "action=console_open user=u" in text and "port=serial3" in text
    assert "role=operator" in text and re.search(r"console_close .*duration=", text)


def test_ws_hides_console_client_hint(app, client, fake, monkeypatch):
    """The client's '[Enter `M-~M-}?' for help]' names the private escape nobody types."""
    monkeypatch.setattr(FakeBridge, "first_output", HINT + b"r169 login: ")
    login(app, client, Role.OPERATOR)
    with client.websocket_connect("wss://testserver/ws/port/serial3", headers=ORIGIN) as ws:
        assert ws.receive_bytes() == OPERATOR_HELLO
        assert ws.receive_bytes() == b"r169 login: "
        hang_up(app, ws)


def test_ws_viewer_input_dropped(app, client, fake):
    login(app, client, Role.VIEWER)
    with client.websocket_connect("wss://testserver/ws/port/serial21", headers=ORIGIN) as ws:
        assert ws.receive_bytes() == b"[watching serial21 - read only]\r\n"
        assert ws.receive_bytes() == b"hello"
        b = fake.instances[0]
        assert "-s" in b.argv
        ws.send_bytes(b"reboot\r")
        ws.send_text('{"type":"tool","name":"write"}')
        ws.send_text('{"type":"resize","cols":80,"rows":24}')
        assert wait_for(lambda: b.resizes)
        assert b.writes == []
        hang_up(app, ws)


def test_ws_demoted_mid_session_input_dropped(app, client, fake):
    login(app, client, Role.OPERATOR)
    with client.websocket_connect("wss://testserver/ws/port/serial1", headers=ORIGIN) as ws:
        started(ws)
        b = fake.instances[0]
        ws.send_bytes(b"x")
        ws.send_text('{"type":"resize","cols":80,"rows":24}')
        assert wait_for(lambda: b.resizes)
        app.state.users.set_role("u", Role.VIEWER)
        ws.send_bytes(b"y")
        ws.send_text('{"type":"tool","name":"disconnect"}')
        ws.send_text('{"type":"resize","cols":81,"rows":24}')
        assert wait_for(lambda: len(b.resizes) == 2)
        assert b.writes == [b"x"]
        hang_up(app, ws)


def test_ws_frame_too_large(app, client, fake):
    login(app, client, Role.OPERATOR)
    with client.websocket_connect("wss://testserver/ws/port/serial1", headers=ORIGIN) as ws:
        started(ws)
        ws.send_bytes(b"x" * (terminal.MAX_FRAME + 1))
        code, _ = close_code(ws)
        assert code == 1009
        assert fake.instances[0].writes == []
        assert wait_for(lambda: not app.state.bridges)
    assert wait_for(lambda: fake.instances[0].closed)


def test_ws_session_dropped_ends_terminal(app, client, fake, monkeypatch):
    monkeypatch.setattr(terminal, "CHECK_EVERY", 0.05)
    login(app, client, Role.OPERATOR)
    with client.websocket_connect("wss://testserver/ws/port/serial1", headers=ORIGIN) as ws:
        started(ws)
        app.state.sessions.drop_user("u")
        code, out = close_code(ws)
        assert b"[session ended]" in out and code == 4401
        assert wait_for(lambda: not app.state.bridges)
    assert wait_for(lambda: fake.instances[0].closed)


def test_ws_input_after_logout_ends_terminal(app, client, fake):
    login(app, client, Role.OPERATOR)
    with client.websocket_connect("wss://testserver/ws/port/serial1", headers=ORIGIN) as ws:
        started(ws)
        app.state.sessions.drop_user("u")
        ws.send_bytes(b"x")
        code, out = close_code(ws)
        assert b"[session ended]" in out and code == 4401
        assert fake.instances[0].writes == []
        assert wait_for(lambda: not app.state.bridges)


def test_ws_ping_timeout(app, client, fake, monkeypatch):
    monkeypatch.setattr(terminal, "CHECK_EVERY", 0.05)
    monkeypatch.setattr(terminal, "PING_EVERY", 0.05)
    monkeypatch.setattr(terminal, "PONG_TIMEOUT", 0.1)
    login(app, client, Role.OPERATOR)
    with client.websocket_connect("wss://testserver/ws/port/serial1", headers=ORIGIN) as ws:
        started(ws)
        assert ws.receive_text() == '{"type":"ping"}'
        # No pong: the server gives up.
        code = None
        while True:
            msg = ws.receive()
            if msg["type"] == "websocket.close":
                code = msg.get("code")
                break
        assert code == 4408
        assert wait_for(lambda: not app.state.bridges)
    assert wait_for(lambda: fake.instances[0].closed)


def test_ws_pong_keeps_alive(app, client, fake, monkeypatch):
    monkeypatch.setattr(terminal, "CHECK_EVERY", 0.05)
    monkeypatch.setattr(terminal, "PING_EVERY", 0.05)
    monkeypatch.setattr(terminal, "PONG_TIMEOUT", 0.15)
    login(app, client, Role.OPERATOR)
    with client.websocket_connect("wss://testserver/ws/port/serial1", headers=ORIGIN) as ws:
        started(ws)
        for _ in range(5):
            assert ws.receive_text() == '{"type":"ping"}'
            ws.send_text('{"type":"pong"}')
        assert not fake.instances[0].closed
        hang_up(app, ws)


def test_ws_console_exit_closes_socket(app, client, fake):
    login(app, client, Role.OPERATOR)
    with client.websocket_connect("wss://testserver/ws/port/serial1", headers=ORIGIN) as ws:
        started(ws)
        b = fake.instances[0]
        b.q.put_nowait(b"bye")
        b.q.put_nowait(b"")
        code, out = close_code(ws)
        assert out == b"bye" and code == 1000
        assert wait_for(lambda: not app.state.bridges)


# ---- real pty bridge (Linux / the Pi) ---------------------------------------

def fake_argv(mode):
    def argv(port, user):
        return [sys.executable, FAKE, mode, port]
    return argv


def read_until(ws, needle, timeout=5.0):
    out = b""
    end = time.time() + timeout
    while needle not in out:
        assert time.time() < end, out
        msg = ws.receive()
        assert msg["type"] != "websocket.close", out
        if msg.get("bytes"):
            out += msg["bytes"]
    return out


def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


@linux_only
def test_bridge_passes_down_message(app, client, monkeypatch):
    monkeypatch.setattr(terminal, "client_argv", fake_argv("down"))
    login(app, client, Role.VIEWER)
    with client.websocket_connect("wss://testserver/ws/port/serial21", headers=ORIGIN) as ws:
        out = read_until(ws, b"console is down]")
        assert b"[`serial21' -- console is down]" in out
        # Still usable: the socket stays open and resize works.
        ws.send_text('{"type":"resize","cols":100,"rows":30}')
        assert len(app.state.bridges) == 1
        hang_up(app, ws)


@linux_only
def test_bridge_echo_roundtrip(app, client, monkeypatch):
    monkeypatch.setattr(terminal, "client_argv", fake_argv("echo"))
    login(app, client, Role.OPERATOR)
    with client.websocket_connect("wss://testserver/ws/port/serial1", headers=ORIGIN) as ws:
        read_until(ws, b"pid=")
        ws.send_bytes(b"hi\xfe\xfd\n")
        assert b"got:hi" in read_until(ws, b"got:hi")
        hang_up(app, ws)


@linux_only
def test_bridge_kills_child_on_disconnect(app, client, monkeypatch):
    monkeypatch.setattr(terminal, "client_argv", fake_argv("down"))
    login(app, client, Role.OPERATOR)
    with client.websocket_connect("wss://testserver/ws/port/serial21", headers=ORIGIN) as ws:
        out = read_until(ws, b"console is down]")
        pid = int(re.search(rb"pid=(\d+)", out).group(1))
        assert pid_alive(pid)
        t0 = time.monotonic()
        ws.close(1001)  # tab closed
        assert wait_for(lambda: not pid_alive(pid), timeout=5.0)
        assert time.monotonic() - t0 < 5
        assert wait_for(lambda: not app.state.bridges)


@linux_only
def test_bridge_close_kills_stubborn_child():
    async def go():
        b = terminal.PtyBridge([sys.executable, FAKE, "stubborn", "serial1"])
        await b.start()
        out = b""
        while b"pid=" not in out or b"\n" not in out.split(b"pid=")[1]:
            out += await asyncio.wait_for(b.read(), 5)
        pid = int(re.search(rb"pid=(\d+)", out).group(1))
        b.resize(132, 43)
        t0 = time.monotonic()
        await b.close()
        return pid, time.monotonic() - t0, b
    pid, took, b = asyncio.run(go())
    assert not pid_alive(pid)
    assert 1.5 < took < 5
    assert b.proc.returncode is not None and b.master is None


@linux_only
def test_bridge_child_has_ctty_and_sees_resize(app, client, monkeypatch):
    monkeypatch.setattr(terminal, "client_argv", fake_argv("winch"))
    login(app, client, Role.OPERATOR)
    with client.websocket_connect("wss://testserver/ws/port/serial1", headers=ORIGIN) as ws:
        read_until(ws, b"ctty=ok")
        ws.send_text('{"type":"resize","cols":101,"rows":33}')
        read_until(ws, b"size=33x101")  # SIGWINCH delivered, TIOCGWINSZ on stdin
        hang_up(app, ws)


@linux_only
def test_bridge_pty_starts_raw():
    """Input that arrives before `console` sets its mode must not be echoed back
    (seen on the Pi: an early toolbar command showed up as "\\xfe\\xfd.") nor turned
    into signals by the line discipline."""
    tm = terminal.termios

    async def go():
        b = terminal.PtyBridge([sys.executable, FAKE, "down", "serial21"])
        await b.start()
        try:
            return tm.tcgetattr(b.master)
        finally:
            await b.close()
    iflag, oflag, _, lflag = asyncio.run(go())[:4]
    assert not lflag & (tm.ECHO | tm.ICANON | tm.ISIG | tm.IEXTEN)
    assert not iflag & (tm.IXON | tm.ICRNL)
    # Output stays cooked like a real terminal: console's own "\n" lines need CR added.
    assert oflag & tm.OPOST and oflag & tm.ONLCR
