"""Browser terminal: conserver client argv, input filtering, the pty bridge and the
WebSocket session that joins them.

Pure logic (client_argv, filter_input, parse_control, TOOLBAR) runs anywhere; PtyBridge
needs Linux (pty, fcntl, termios), imported lazily so the module loads on Windows."""
import asyncio
import json
import os
import signal
import struct
import time

try:  # Linux only; imported up front (not in the forked child) for preexec_fn
    import fcntl
    import termios
except ImportError:  # Windows: only the pure logic is used
    fcntl = termios = None

from . import audit, auth, ports
from .users import Role, User

# Escape sequence given to `console -e 'M-~M-}'`: Meta-~ Meta-} = 0xFE 0xFD. Only the
# toolbar sends it; these bytes are stripped from keyboard input, so ^E and everything
# else typed goes to the device.
ESCAPE = b"\xfe\xfd"
TOOLBAR = {"break": ESCAPE + b"l1", "write": ESCAPE + b"f", "disconnect": ESCAPE + b"."}
# The client's first line names that private escape, which nobody types: HintFilter hides it.
CLIENT_HINT = b"[Enter `M-~M-}?' for help]\r\n"

MAX_FRAME = 4096          # bytes per inbound frame; larger -> close 1009
MAX_BRIDGES = 64          # live terminals on the whole server; more -> close 4429
READ_CHUNK = 16384        # coalesce pty output up to 16 KiB ...
COALESCE_S = 0.02         # ... or 20 ms
QUEUE_HIGH, QUEUE_LOW = 64, 16  # pause/resume reading the pty (slow browser)
CHECK_EVERY = 10.0        # re-check the session (without touching it)
PING_EVERY = 20.0         # server -> browser {"type":"ping"}
PONG_TIMEOUT = 10.0       # no frame from the browser this long after a ping -> close
TOUCH_EVERY = 60.0        # typing refreshes the session at most once a minute
KILL_GRACE = 2.0          # SIGTERM, then SIGKILL after this many seconds
MAX_COLS = MAX_ROWS = 1000
WRITE_TIMEOUT = 5.0       # give up on a pty that does not drain

_os_write = os.write      # tests replace this to simulate a full pty


class BridgeStuck(Exception):
    """Part of a toolbar escape sequence is in the pty and the rest cannot follow:
    the session must end so no keystroke completes a conserver command."""


def client_argv(port: str, user: User) -> list:
    return (["console", "-e", "M-~M-}", "-l", user.username]
            + (["-s"] if user.role == Role.VIEWER else []) + [port])


def connect_line(port: str, role: Role) -> bytes:
    """The browser terminal's first line. A port shows nothing until the device sends
    something (most only answer Enter), so without it an idle port looks like a dead page."""
    if role < Role.OPERATOR:
        return f"[watching {port} - read only]\r\n".encode("ascii")
    return f"[connected to {port} - press Enter if nothing shows]\r\n".encode("ascii")


class HintFilter:
    """Console output -> what the user sees: CLIENT_HINT is dropped when it is the very first
    thing the client prints (also when split across reads); everything else passes unchanged."""

    def __init__(self):
        self._held = b""
        self._done = False

    def feed(self, data: bytes) -> bytes:
        if self._done:
            return data
        held = self._held + data
        if held.startswith(CLIENT_HINT):
            self._done, self._held = True, b""
            return held[len(CLIENT_HINT):]
        if CLIENT_HINT.startswith(held):
            self._held = held  # could still be the hint: wait for more
            return b""
        self._done, self._held = True, b""
        return held

    def flush(self) -> bytes:
        """What is held back (output ended or the session closes mid-hint)."""
        out, self._held, self._done = self._held, b"", True
        return out


def filter_input(data: bytes, role: Role) -> bytes:
    if role < Role.OPERATOR:
        return b""
    return data.replace(b"\xfe", b"").replace(b"\xfd", b"")


def _dim(v, top):
    return isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= top


def parse_control(text: str):
    """A browser control message, or None if it is not one we accept."""
    try:
        m = json.loads(text)
    except ValueError:
        return None
    if not isinstance(m, dict):
        return None
    kind = m.get("type")
    if kind == "resize" and _dim(m.get("cols"), MAX_COLS) and _dim(m.get("rows"), MAX_ROWS):
        return {"type": "resize", "cols": m["cols"], "rows": m["rows"]}
    if kind == "tool" and m.get("name") in TOOLBAR:
        return {"type": "tool", "name": m["name"]}
    if kind == "pong":
        return {"type": "pong"}
    return None


class PtyBridge:
    """One `console` client on a pty. Output goes through an asyncio.Queue fed by
    loop.add_reader (no thread per session)."""

    def __init__(self, argv):
        self.argv = list(argv)
        self.proc = None
        self.master = None
        self._loop = None
        self._q = None
        self._reading = False
        self._eof = False
        self._closed = False

    async def start(self):
        import pty
        self._loop = asyncio.get_running_loop()
        master, slave = pty.openpty()
        try:
            # Raw input from the start: bytes that arrive before `console` sets its own
            # mode are neither echoed back nor turned into signals by the line discipline.
            # Output stays cooked (OPOST/ONLCR), as on a real terminal.
            attrs = termios.tcgetattr(slave)
            attrs[0] &= ~(termios.IXON | termios.ICRNL)
            attrs[3] &= ~(termios.ECHO | termios.ICANON | termios.ISIG | termios.IEXTEN)
            termios.tcsetattr(slave, termios.TCSANOW, attrs)
            os.set_blocking(master, False)
            env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                   "LANG": os.environ.get("LANG", "C.UTF-8"),
                   "TERM": "xterm-256color"}
            if "HOME" in os.environ:
                env["HOME"] = os.environ["HOME"]
            self.proc = await asyncio.create_subprocess_exec(
                *self.argv, stdin=slave, stdout=slave, stderr=slave,
                start_new_session=True, preexec_fn=_set_ctty, env=env)
        except BaseException:
            os.close(master)
            raise
        finally:
            os.close(slave)
        self.master = master
        self._q = asyncio.Queue()
        self._loop.add_reader(master, self._on_readable)
        self._reading = True

    def _stop_reading(self):
        if self._reading:
            self._loop.remove_reader(self.master)
            self._reading = False

    def _on_readable(self):
        try:
            data = os.read(self.master, READ_CHUNK)
        except BlockingIOError:
            return
        except OSError:  # EIO: the client side of the pty is gone
            data = b""
        if not data:
            self._stop_reading()
            self._q.put_nowait(b"")
            return
        self._q.put_nowait(data)
        if self._q.qsize() >= QUEUE_HIGH:
            self._stop_reading()  # back-pressure; read() resumes

    def _maybe_resume(self):
        if (not self._reading and not self._eof and not self._closed
                and self.master is not None and self._q.qsize() <= QUEUE_LOW):
            self._loop.add_reader(self.master, self._on_readable)
            self._reading = True

    async def read(self) -> bytes:
        """Next output (coalesced up to READ_CHUNK / COALESCE_S); b"" at end of output."""
        if self._eof:
            return b""
        self._maybe_resume()
        chunk = await self._q.get()
        if not chunk:
            self._eof = True
            return b""
        buf = bytearray(chunk)
        deadline = self._loop.time() + COALESCE_S
        while len(buf) < READ_CHUNK:
            if self._q.empty():
                self._maybe_resume()
                remaining = deadline - self._loop.time()
                if remaining <= 0:
                    break
                try:
                    chunk = await asyncio.wait_for(self._q.get(), remaining)
                except asyncio.TimeoutError:
                    break
            else:
                chunk = self._q.get_nowait()
            if not chunk:
                self._eof = True  # hand out what we have; the next read() returns b""
                break
            buf += chunk
        self._maybe_resume()
        return bytes(buf)

    async def write(self, data: bytes, atomic: bool = False) -> bool:
        """Write to the pty; True when every byte went in.

        Keyboard input (escape bytes already stripped) may be cut short if the pty does
        not drain. atomic=True (toolbar escape sequences) is all-or-nothing: if nothing
        could be written in WRITE_TIMEOUT it returns False and wrote none of it; once a
        prefix is in, the rest must follow, otherwise BridgeStuck ends the session."""
        view = memoryview(data)
        deadline = self._loop.time() + WRITE_TIMEOUT
        while view and self.master is not None:
            try:
                n = _os_write(self.master, view)
                view = view[n:]
            except BlockingIOError:
                if self._loop.time() > deadline:
                    if atomic and len(view) < len(data):
                        raise BridgeStuck("partial escape sequence in the pty")
                    return False  # device not draining: drop (the rest of) this frame
                await asyncio.sleep(0.01)
            except OSError:
                return False  # client already gone; read() reports the end
        return not view

    def resize(self, cols: int, rows: int) -> None:
        if self.master is None:
            return
        try:
            fcntl.ioctl(self.master, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        except OSError:
            pass

    def _killpg(self, sig):
        try:
            os.killpg(self.proc.pid, sig)
        except (ProcessLookupError, PermissionError):
            pass

    async def close(self) -> None:
        """SIGTERM the client's process group, SIGKILL after KILL_GRACE, always reap."""
        if self._closed:
            return
        self._closed = True
        try:
            proc = self.proc
            if proc is not None:
                if proc.returncode is None:
                    self._killpg(signal.SIGTERM)
                    try:
                        await asyncio.wait_for(proc.wait(), KILL_GRACE)
                    except asyncio.TimeoutError:
                        self._killpg(signal.SIGKILL)
                await proc.wait()
        finally:
            if self.master is not None:
                self._stop_reading()
                os.close(self.master)
                self.master = None


def _set_ctty():
    """In the child, after setsid: the pty slave (stdin) becomes the controlling
    terminal, so resizes deliver SIGWINCH and /dev/tty opens."""
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)


class _Ended(Exception):
    def __init__(self, code, reason):
        super().__init__(reason)
        self.code, self.reason = code, reason


async def serve(websocket, port: str) -> None:
    """The /ws/port/{port} endpoint: auth, then bridge the browser to a console client."""
    app = websocket.app
    bridges = app.state.bridges
    user = auth.ws_user(websocket)
    if user is None:
        await websocket.close(code=4401)
        return
    # 4401 stays before accept (no data may flow); 4404/4429 are sent after accept so
    # the browser sees the code and can say why.
    if port not in ports.ALL:
        await websocket.accept()
        await websocket.close(code=4404, reason="no such port")
        return
    if len(bridges) >= MAX_BRIDGES:
        await websocket.accept()
        await websocket.close(code=4429, reason="too many sessions")
        return
    # Reserve the slot before any await, so concurrent connects cannot pass 64.
    bridge = PtyBridge(client_argv(port, user))
    bridges.add(bridge)
    try:
        await _run(websocket, app, port, user, bridge)
    finally:
        bridges.discard(bridge)


async def _run(websocket, app, port, user, bridge) -> None:
    token = websocket.cookies.get(auth.COOKIE)
    start_role = user.role
    started = time.monotonic()
    loop = asyncio.get_running_loop()
    send_lock = asyncio.Lock()
    state = {"last_rx": loop.time(), "last_touch": loop.time()}

    async def send(**msg):
        async with send_lock:
            await websocket.send(dict(type="websocket.send", **msg))

    def role_now(touch: bool):
        """Current role (capped at the role the client was started with), or end."""
        s = auth.live_session(app, token, touch=touch)
        if s is None:
            raise _Ended(4401, "session_ended")
        return min(s.user.role, start_role)

    async def pump_out():
        hint = HintFilter()
        while True:
            data = await bridge.read()
            if not data:
                rest = hint.flush()
                if rest:
                    await send(bytes=rest)
                raise _Ended(1000, "console_exited")
            data = hint.feed(data)
            if data:
                await send(bytes=data)

    async def pump_in():
        while True:
            msg = await websocket.receive()
            if msg["type"] == "websocket.disconnect":
                raise _Ended(None, "browser_closed")
            state["last_rx"] = loop.time()
            data, text = msg.get("bytes"), msg.get("text")
            if data is not None:
                if len(data) > MAX_FRAME:
                    raise _Ended(1009, "frame_too_large")
                now = loop.time()
                touch = now - state["last_touch"] >= TOUCH_EVERY
                if touch:
                    state["last_touch"] = now
                data = filter_input(data, role_now(touch))
                if data:
                    await bridge.write(data)
            elif text is not None:
                if len(text.encode()) > MAX_FRAME:
                    raise _Ended(1009, "frame_too_large")
                ctl = parse_control(text)
                if ctl is None:
                    continue
                if ctl["type"] == "resize":
                    bridge.resize(ctl["cols"], ctl["rows"])
                elif ctl["type"] == "tool" and role_now(False) >= Role.OPERATOR:
                    try:
                        ok = await bridge.write(TOOLBAR[ctl["name"]], atomic=True)
                    except BridgeStuck:
                        raise _Ended(1011, "pty_stuck") from None
                    if not ok:
                        await send(text='{"type":"busy"}')

    async def watch():
        ping_at = None
        next_ping = loop.time() + PING_EVERY
        while True:
            await asyncio.sleep(CHECK_EVERY)
            role_now(False)
            now = loop.time()
            if ping_at is not None:
                if state["last_rx"] >= ping_at:
                    ping_at = None
                elif now - ping_at >= PONG_TIMEOUT:
                    raise _Ended(4408, "ping_timeout")
            if ping_at is None and now >= next_ping:
                ping_at, next_ping = now, now + PING_EVERY
                await send(text='{"type":"ping"}')

    code, reason = 1011, "error"
    tasks = []
    opened = False
    try:
        await websocket.accept()
        audit.event("console_open", user.username, port=port, role=start_role.name.lower(),
                    ip=auth.client_ip(websocket))
        opened = True
        try:
            await bridge.start()
        except OSError as e:
            await send(bytes=b"\r\n[cannot start the console client]\r\n")
            raise _Ended(1011, f"spawn_failed:{type(e).__name__}") from None
        await send(bytes=connect_line(port, start_role))
        tasks = [asyncio.create_task(f()) for f in (pump_out, pump_in, watch)]
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        exc = next(iter(done)).exception()
        if isinstance(exc, _Ended):
            code, reason = exc.code, exc.reason
        elif exc is not None:
            # A send/receive on a socket the browser already dropped.
            code, reason = None, f"socket_error:{type(exc).__name__}"
    except _Ended as e:
        code, reason = e.code, e.reason
    finally:
        try:
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            if code is not None:
                try:
                    if reason == "session_ended":
                        await send(bytes=b"\r\n[session ended]\r\n")
                    await websocket.close(code=code)
                except Exception:
                    pass  # the browser is already gone
        finally:
            try:
                await asyncio.shield(bridge.close())
            finally:
                if opened:
                    audit.event("console_close", user.username, port=port,
                                role=start_role.name.lower(), reason=reason,
                                duration=round(time.monotonic() - started))
