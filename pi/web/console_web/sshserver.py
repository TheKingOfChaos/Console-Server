"""SSH logins straight onto a serial port: TCP 3000+N lands on serialN.

The same users, passwords, lockout and roles as the web login (auth.authenticate and the
shared LoginThrottle); the same `console` client and bridge limit as the browser terminal.
Local users can also log in with an SSH key they added in the web interface. One console session
per connection, nothing else: no shell or exec of its own, no SFTP or other subsystems, no forwarding.

The console client runs with the browser's private escape (-e M-~M-}); of the typed
Ctrl-E c commands only disconnect, write access and break are translated to it (Viewers:
disconnect only), so no other conserver command (such as Ctrl-E c |, which runs a local
shell) can be reached."""
import asyncio
import contextlib
import functools
import logging
import os
import time
import warnings
from dataclasses import dataclass, field
from typing import Callable

try:
    from cryptography.utils import CryptographyDeprecationWarning
except ImportError:  # pragma: no cover - asyncssh needs cryptography anyway
    CryptographyDeprecationWarning = DeprecationWarning

with warnings.catch_warnings():
    # Newer `cryptography` warns about DSA support when asyncssh is imported.
    warnings.simplefilter("ignore", CryptographyDeprecationWarning)
    import asyncssh

from . import audit, auth, identity, portnames, ports, sshkeys, terminal
from .users import Role

BASE_PORT = 3000          # serialN listens on BASE_PORT + N
KEEPALIVE = 30            # seconds between SSH keepalive requests ...
KEEPALIVE_MAX = 3         # ... and how many may go unanswered before the client is dropped
READ_SIZE = terminal.MAX_FRAME
LOGIN_TIMEOUT = 30        # seconds to finish authentication
# Same words as the browser terminal's status line when a toolbar command could not be sent.
BUSY_NOTICE = b"\r\n[port busy: command not sent, try again]\r\n"

log = logging.getLogger(__name__)
# asyncssh logs every connection and username at INFO; keep that out of the journal.
logging.getLogger("asyncssh").setLevel(logging.WARNING)


def read_host_key(path):
    """The server's private host key (asyncssh raises on a missing or unreadable file)."""
    return asyncssh.read_private_key(str(path))


def ssh_input(data: bytes, role: Role, translator: "EscapeTranslator") -> list:
    """Typed bytes -> [(bytes, atomic)] for the console client.

    The private escape bytes (0xFE/0xFD) are stripped first, so only EscapeTranslator can
    produce a conserver command. Operators and Admins get everything it returns; below
    Operator only the disconnect sequence is kept: no plain bytes, no write access, no break."""
    segments = translator.feed(data.replace(b"\xfe", b"").replace(b"\xfd", b""))
    if role >= Role.OPERATOR:
        return segments
    return [seg for seg in segments if seg == (_DISCONNECT, True)]


_CTRL_E = 0x05
_DISCONNECT = terminal.TOOLBAR["disconnect"]
_COMMANDS = {b"\x05c.": terminal.TOOLBAR["disconnect"],
             b"\x05cf": terminal.TOOLBAR["write"],
             b"\x05cl1": terminal.TOOLBAR["break"]}
_PREFIXES = (b"\x05", b"\x05c", b"\x05cl")


class EscapeTranslator:
    """Ctrl-E c . / Ctrl-E c f / Ctrl-E c l 1 typed over SSH -> the toolbar sequences of the
    private escape (disconnect, write access, break). Anything else, including every other
    conserver command (Ctrl-E c | runs a shell, c d, c ;), goes to the device as plain bytes.

    One per session; keeps a partial sequence across reads (dropped at session end)."""

    def __init__(self):
        self.pending = b""

    def feed(self, data: bytes) -> list:
        """[(bytes, atomic)]: atomic=True for a toolbar sequence, False for plain bytes."""
        out = []
        plain = bytearray()

        def emit_plain(b: bytes):
            plain.extend(b)

        def flush():
            if plain:
                out.append((bytes(plain), False))
                plain.clear()

        for byte in data:
            b = bytes([byte])
            if not self.pending:
                if byte == _CTRL_E:
                    self.pending = b
                else:
                    emit_plain(b)
                continue
            seq = self.pending + b
            if seq in _COMMANDS:
                flush()
                out.append((_COMMANDS[seq], True))
                self.pending = b""
            elif seq in _PREFIXES:
                self.pending = seq
            elif self.pending == b"\x05":
                # Ctrl-E not followed by c: it is plain; this byte starts afresh.
                emit_plain(self.pending)
                self.pending = b"\x05" if byte == _CTRL_E else b""
                if byte != _CTRL_E:
                    emit_plain(b)
            else:
                emit_plain(seq)  # not a command: the whole typed sequence, in order
                self.pending = b""
        flush()
        return out


def banner(port: str, label: str) -> bytes:
    # Plain printable ASCII only: right on a terminal in any character set, and no control
    # characters from a label reach the user's terminal.
    label = "".join(c for c in label if c.isascii() and c.isprintable()).strip()
    head = f"{port} {label}" if label else port
    return f"{head} - Ctrl-E c . to disconnect\r\n".encode("ascii")


class PreAuthLimiter:
    """Connections that have not logged in yet, across all serial ports (like OpenSSH's
    MaxStartups): at most `total`, and at most `per_ip` from one address. A connection holds
    its place from connect until it logs in or goes away; LOGIN_TIMEOUT bounds how long."""

    def __init__(self, total: int = 10, per_ip: int = 4):
        self.total, self.per_ip = total, per_ip
        self._by_ip: dict = {}
        self._full_logged = False

    def waiting(self) -> int:
        return sum(self._by_ip.values())

    def admit(self, ip: str) -> bool:
        if self.waiting() >= self.total or self._by_ip.get(ip, 0) >= self.per_ip:
            if not self._full_logged:  # once per busy spell, not once per refused connection
                self._full_logged = True
                log.warning("ssh: too many connections waiting to log in; refusing new ones "
                            "(%d in total, %d per address)", self.total, self.per_ip)
            return False
        self._by_ip[ip] = self._by_ip.get(ip, 0) + 1
        return True

    def release(self, ip: str) -> None:
        n = self._by_ip.get(ip, 0) - 1
        if n > 0:
            self._by_ip[ip] = n
        else:
            self._by_ip.pop(ip, None)
        self._full_logged = False


@dataclass
class SshContext:
    app: object  # FastAPI app: .state.users/.ldap_login/.throttle/.bridges/.settings
    bridge_factory: Callable = terminal.PtyBridge
    check_every: float = terminal.CHECK_EVERY
    preauth: PreAuthLimiter = field(default_factory=PreAuthLimiter)  # shared by all ports


class _Ended(Exception):
    def __init__(self, reason: str, status: int):
        super().__init__(reason)
        self.reason, self.status = reason, status


class _Server(asyncssh.SSHServer):
    """One per connection: the login gate. The authenticated User is kept here."""

    def __init__(self, ctx: SshContext, port: str):
        self.ctx, self.port = ctx, port
        self.ip = "unknown"
        self.user = None
        self._conn = None
        self._key = None       # (name as sent, user, fingerprint): allowed, not proved yet
        self.session_taken = False
        self._waiting = False  # holds a place in ctx.preauth

    def connection_made(self, conn):
        self._conn = conn
        peer = conn.get_extra_info("peername")
        if peer:
            self.ip = str(peer[0])
        if self.ctx.preauth.admit(self.ip):
            self._waiting = True
        else:
            conn.abort()

    def _leave_waiting(self):
        if self._waiting:
            self._waiting = False
            self.ctx.preauth.release(self.ip)

    def auth_completed(self):
        self._leave_waiting()
        if self.user is None and self._key is not None:
            # Only now has the client signed with the key.
            name, user, fingerprint = self._key
            if name == self._conn.get_extra_info("username"):
                self.user = user
                audit.event("ssh_login", user.username, source=user.source, key=fingerprint, ip=self.ip, port=self.port)
                asyncio.get_running_loop().run_in_executor(None, self._note_use, user.username, fingerprint)

    def _note_use(self, username, fingerprint):
        try:
            self.ctx.app.state.users.key_used(username, fingerprint)
        except Exception:
            log.warning("ssh: could not save when a key was used")

    def connection_lost(self, exc):
        self._leave_waiting()

    def begin_auth(self, username):
        return True  # authentication is always required

    def password_auth_supported(self):
        return True

    def kbdint_auth_supported(self):
        return True

    def public_key_auth_supported(self):
        return True

    async def validate_public_key(self, username, key):
        """May this key log in as this user? Clients also ask this WITHOUT having the private key, so nobody
        is logged in here: asyncssh checks the signature, then calls auth_completed. A refused key does not
        count as a failed login, because clients offer all their keys one by one."""
        self._key = None
        try:
            offered = sshkeys.describe(key)
        except Exception:       # a type that is not allowed, or a key made to break the parser
            return False
        user = await asyncio.to_thread(self.ctx.app.state.users.key_user, auth.clean_name(username), offered)
        if user is None:
            return False
        self._key = (username, user, offered.fingerprint)
        return True

    def host_based_auth_supported(self):
        return False

    def validate_gss_principal(self, username, user_principal, host_principal):
        return False

    async def validate_password(self, username, password):
        return await self._check(username, password)

    def get_kbdint_challenge(self, username, lang, submethods):
        return ("", "", "en-US", [("Password:", False)])

    async def validate_kbdint_response(self, username, responses):
        if len(responses) != 1:
            return False
        return await self._check(username, responses[0])

    async def _check(self, username: str, password: str) -> bool:
        """The web login's rule: throttle first, then local account / LDAP."""
        state = self.ctx.app.state
        name = auth.clean_name(username)
        where = dict(ip=self.ip, port=self.port)
        user, outcome = await asyncio.to_thread(auth.try_login, state.users, state.ldap_login,
                                                state.throttle, name, password, self.ip)
        if outcome == "blocked":
            audit.event("ssh_login_failed", name, reason="blocked", **where)
            return False
        if user is None:
            err = outcome.partition(":")[2]
            audit.event("ssh_login_failed", name, **({"error": err} if err else {}), **where)
            return False
        self.user = user
        audit.event("ssh_login", user.username, source=user.source, **where)
        return True

    # No forwarding of any kind.
    def connection_requested(self, dest_host, dest_port, orig_host, orig_port):
        return False

    def server_requested(self, listen_host, listen_port):
        return False

    def unix_connection_requested(self, dest_path):
        return False

    def unix_server_requested(self, listen_path):
        return False


def _refuse(process, text: str) -> int:
    process.stderr.write(f"{text}\r\n".encode())
    return 1


def _packet_size(process) -> int:
    """The largest packet the client says it takes. asyncssh has no public name for it."""
    return getattr(process.channel, "_send_pktsize", 1)


def _resize(bridge, cols, rows) -> None:
    if 1 <= cols <= terminal.MAX_COLS and 1 <= rows <= terminal.MAX_ROWS:
        bridge.resize(cols, rows)


async def _handle(ctx: SshContext, port: str, process) -> None:
    """asyncssh process_factory: every session channel (shell, exec, subsystem) comes here."""
    status = 1
    try:
        status = await _serve(ctx, port, process)
    except Exception:
        log.exception("ssh session on %s failed", port)
    finally:
        with contextlib.suppress(OSError):  # the channel may already be gone
            process.exit(status)


async def _serve(ctx: SshContext, port: str, process) -> int:
    server = process.get_extra_info("connection").get_owner()
    user = getattr(server, "user", None)
    if user is None:  # cannot happen: asyncssh opens channels only after auth
        return 1
    if _packet_size(process) < 1:
        # asyncssh before 2.24 loops for ever on the first byte it sends, which stops SSH and the
        # web interface (CVE-2026-62949; not fixed in Debian 13). So send nothing, only close.
        audit.event("ssh_session_refused", user.username, port=port, ip=server.ip, reason="packet_size")
        return 1
    if server.session_taken:
        return _refuse(process, "one session per connection")
    server.session_taken = True
    if process.subsystem is not None:
        return _refuse(process, "subsystems are not available")
    if process.term_type is None:
        return _refuse(process, "a terminal is required (ssh -t)")
    bridges = ctx.app.state.bridges
    if len(bridges) >= terminal.MAX_BRIDGES:
        return _refuse(process, "too many sessions")
    # Reserve the slot before any await, so concurrent logins cannot pass the limit.
    bridge = ctx.bridge_factory(terminal.client_argv(port, user))
    bridges.add(bridge)
    try:
        return await _run(ctx, port, server, process, user, bridge)
    finally:
        bridges.discard(bridge)


async def _run(ctx, port, server, process, user, bridge) -> int:
    app = ctx.app
    start_role = user.role
    started = time.monotonic()
    translator = EscapeTranslator()
    # The role that filters input is re-read from the store for every read from the client, as
    # the browser terminal does for every frame, and is never above the role at login. The
    # watcher below also ends idle sessions of removed users on its own schedule.

    def current_user():
        """The stored user, or _Ended if it is gone or disabled."""
        now = app.state.users.get(user.username)
        if now is None or not now.enabled:
            raise _Ended("session_ended", 1)
        return now

    def input_role() -> Role:
        return min(current_user().role, start_role)

    async def pump_out():
        hint = terminal.HintFilter()
        while True:
            data = await bridge.read()
            if not data:
                process.stdout.write(hint.flush())
                raise _Ended("console_exited", 0)
            data = hint.feed(data)
            if data:
                process.stdout.write(data)
                await process.stdout.drain()

    async def write_command(seq: bytes) -> None:
        try:
            sent = await bridge.write(seq, atomic=True)
        except terminal.BridgeStuck:
            raise _Ended("pty_stuck", 1) from None
        if not sent:  # the pty is not draining: nothing went in, so say so (as the browser does)
            process.stdout.write(BUSY_NOTICE)

    async def pump_in():
        while True:
            try:
                data = await process.stdin.read(READ_SIZE)
            except asyncssh.TerminalSizeChanged as e:
                _resize(bridge, e.width, e.height)
                continue
            except asyncssh.BreakReceived:
                # An SSH break request (OpenSSH: ~B) is a serial break, like Ctrl-E c l 1:
                # Operators and Admins only.
                if input_role() >= Role.OPERATOR:
                    await write_command(terminal.TOOLBAR["break"])
                continue
            except asyncssh.SignalReceived:
                continue
            if not data:
                raise _Ended("client_closed", 0)
            for chunk, atomic in ssh_input(data, input_role(), translator):
                if atomic:
                    await write_command(chunk)
                else:
                    await bridge.write(chunk)

    async def watch():
        while True:
            await asyncio.sleep(ctx.check_every)
            if current_user().role < start_role:
                raise _Ended("session_ended", 1)

    reason, status = "error", 1
    tasks = []
    opened = False
    try:
        label = ports.load_port_settings(app.state.settings)[port]["label"]
        process.stdout.write(banner(port, label))
        audit.event("console_open", user.username, port=port, role=start_role.name.lower(),
                    ip=server.ip, via="ssh")
        opened = True
        try:
            await bridge.start()
        except OSError as e:
            process.stdout.write(b"\r\n[cannot start the console client]\r\n")
            raise _Ended(f"spawn_failed:{type(e).__name__}", 1) from None
        cols, rows = process.term_size[:2]
        _resize(bridge, cols, rows)
        tasks = [asyncio.create_task(f()) for f in (pump_out, pump_in, watch)]
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        exc = next(iter(done)).exception()
        if isinstance(exc, _Ended):
            reason, status = exc.reason, exc.status
        elif exc is not None:
            # Writing to / reading from a channel the client already dropped.
            reason = f"channel_error:{type(exc).__name__}"
    except _Ended as e:
        reason, status = e.reason, e.status
    finally:
        try:
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            if reason == "session_ended":
                with contextlib.suppress(OSError):
                    process.stdout.write(b"\r\n[session ended]\r\n")
        finally:
            try:
                await asyncio.shield(bridge.close())
            finally:
                if opened:
                    audit.event("console_close", user.username, port=port,
                                role=start_role.name.lower(), reason=reason,
                                duration=round(time.monotonic() - started), via="ssh")
    return status


async def start_listener(ctx: SshContext, serial: int, host_key, *,
                         listen_port: int | None = None,
                         listen_host: str = "0.0.0.0") -> asyncssh.SSHAcceptor:
    """Listen for serialN on BASE_PORT + N (listen_port overrides it, e.g. 0 in tests)."""
    port = f"serial{serial}"
    portnames.number(port)  # ValueError for anything but serial1..serial48
    return await asyncssh.create_server(
        lambda: _Server(ctx, port), listen_host,
        BASE_PORT + serial if listen_port is None else listen_port,
        reuse_address=os.name == "posix",
        server_host_keys=[host_key],
        process_factory=functools.partial(_handle, ctx, port),
        sftp_factory=None, allow_scp=False,
        agent_forwarding=False, x11_forwarding=False,
        public_key_auth=True, host_based_auth=False,
        gss_host=None, gss_kex=False, gss_auth=False,
        password_auth=True, kbdint_auth=True,
        line_editor=False, encoding=None, login_timeout=LOGIN_TIMEOUT,
        keepalive_interval=KEEPALIVE, keepalive_count_max=KEEPALIVE_MAX)


class ListenerSet:
    """One SSH listener per serial port of every connected board, kept in step with
    identity.boards_present. Closing a listener only stops it accepting: sessions already
    connected through it carry on."""

    def __init__(self, ctx: SshContext, host_key, boards=None, start=start_listener,
                 every: float = 10.0):
        self.ctx, self.host_key, self.start, self.every = ctx, host_key, start, every
        self.boards = boards if boards is not None else (
            lambda: identity.boards_present(ctx.app.state.settings.rs232_dir))
        self._listeners: dict[int, object] = {}  # serial number -> acceptor
        self._failed: set[int] = set()           # serials whose last bind failed (logged once)

    @property
    def open_ports(self) -> set[int]:
        return {BASE_PORT + n for n in self._listeners}

    async def reconcile(self) -> None:
        boards = await asyncio.to_thread(self.boards)
        want = {(b - 1) * 16 + j for b in boards for j in range(1, 17)}
        for n in sorted(set(self._listeners) - want):
            self._stop(self._listeners.pop(n))
        self._failed &= want
        for n in sorted(want - set(self._listeners)):
            try:
                self._listeners[n] = await self.start(self.ctx, n, self.host_key)
            except Exception as e:
                if n not in self._failed:
                    self._failed.add(n)
                    log.error("ssh: cannot listen on %d (serial%d): %s", BASE_PORT + n, n, e)
            else:
                self._failed.discard(n)

    @staticmethod
    def _stop(listener) -> None:
        # close() stops listening and frees the port at once; live connections stay open.
        # wait_closed() is not awaited: on Python 3.12.1+ it waits for every connection to end.
        try:
            listener.close()
        except Exception:
            log.debug("ssh: closing a listener failed", exc_info=True)

    async def run(self) -> None:
        while True:
            try:
                await self.reconcile()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("ssh listener check failed")
            await asyncio.sleep(self.every)

    async def close(self) -> None:
        listeners, self._listeners = list(self._listeners.values()), {}
        for listener in listeners:
            self._stop(listener)
