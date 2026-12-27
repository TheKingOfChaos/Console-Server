"""Sessions, login throttling, authentication and FastAPI guards."""
import secrets
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request, WebSocket

from .users import Role, User, UserStore

COOKIE = "cw_session"
IDLE_SECONDS = 8 * 3600
ABSOLUTE_SECONDS = 24 * 3600
MAX_NAME = 64
THROTTLE_WINDOW = 15 * 60
MAX_PER_USER = 5
MAX_PER_IP = 20


@dataclass
class Session:
    user: User
    csrf: str
    last_seen: float = field(default_factory=lambda: time.time())
    created: float = field(default_factory=lambda: time.time())


class SessionManager:
    def __init__(self, idle_seconds: int = IDLE_SECONDS):
        self.idle_seconds = idle_seconds
        self._s: dict[str, Session] = {}
        self._lock = threading.Lock()

    def create(self, user: User) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._s[token] = Session(user, secrets.token_urlsafe(32), time.time(), time.time())
        return token

    def get(self, token: str | None, touch: bool = True) -> Session | None:
        if not token:
            return None
        now = time.time()
        with self._lock:
            s = self._s.get(token)
            if s is None:
                return None
            if (now - s.last_seen > self.idle_seconds
                    or now - s.created > ABSOLUTE_SECONDS):
                del self._s[token]
                return None
            if touch:
                s.last_seen = now
            return s

    def drop(self, token: str | None) -> None:
        with self._lock:
            self._s.pop(token, None)

    def drop_user(self, username: str) -> None:
        with self._lock:
            for t in [t for t, s in self._s.items()
                      if s.user.username == username]:
                del self._s[t]


def clean_name(username: str | None) -> str:
    return (username or "").strip().lower()[:MAX_NAME]


class LoginThrottle:
    """5 failures per username or 20 per IP within 15 minutes block further tries."""

    def __init__(self):
        self._users: dict[str, list[float]] = {}
        self._ips: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _recent(d: dict, key: str, now: float) -> list[float]:
        lst = [t for t in d.get(key, []) if now - t < THROTTLE_WINDOW]
        if lst:
            d[key] = lst
        else:
            d.pop(key, None)
        return lst

    def blocked(self, username: str, ip: str) -> bool:
        now, name = time.time(), clean_name(username)
        with self._lock:
            return (len(self._recent(self._users, name, now)) >= MAX_PER_USER
                    or len(self._recent(self._ips, ip, now)) >= MAX_PER_IP)

    def failed(self, username: str, ip: str) -> None:
        now, name = time.time(), clean_name(username)
        with self._lock:
            self._recent(self._users, name, now)
            self._recent(self._ips, ip, now)
            self._users.setdefault(name, []).append(now)
            self._ips.setdefault(ip, []).append(now)

    def succeeded(self, username: str, ip: str) -> None:
        with self._lock:
            self._users.pop(clean_name(username), None)


def authenticate(store: UserStore, ldap_login, username: str,
                 password: str) -> User | None:
    """A local account decides alone; LDAP is only asked for unknown names."""
    existing = store.get(username)
    if existing is not None and existing.source == "local":
        return store.verify(username, password)
    if ldap_login is None:
        # Not a local account: still burn a dummy argon2 verify (constant timing).
        return store.verify(username, password)
    return ldap_login(username, password)


def try_login(store: UserStore, ldap_login, throttle: "LoginThrottle", username: str,
              password: str, ip: str) -> tuple:
    """The login rule shared by the web login and SSH: (User, "ok") or (None, reason), reason
    "blocked", "failed" or "error:<ExceptionType>". `username` is already clean_name()d.

    A blocked name/address is refused before the password is looked at, and a correct
    password does not unblock it. A login check that raises counts as a failed try, so an
    error can never be used to get around the lockout."""
    if throttle.blocked(username, ip):
        return None, "blocked"
    try:
        user = authenticate(store, ldap_login, username, password)
    except Exception as e:
        throttle.failed(username, ip)
        return None, f"error:{type(e).__name__}"
    if user is None or not user.enabled:
        throttle.failed(username, ip)
        return None, "failed"
    throttle.succeeded(username, ip)
    return user, "ok"


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def live_session(app, token: str | None, touch: bool = True) -> Session | None:
    """Session whose user is re-read from the store on every use.

    touch=False leaves the idle timer alone (background polling).
    """
    s = app.state.sessions.get(token, touch=touch)
    if s is None:
        return None
    user = app.state.users.get(s.user.username)
    if user is None or not user.enabled or (user.signed_out or 0) > s.created:
        app.state.sessions.drop(token)
        return None
    s.user = user
    return s


def current_session(request: Request) -> Session:
    s = live_session(request.app, request.cookies.get(COOKIE))
    if s is None:
        raise HTTPException(status_code=401, detail="login required")
    return s


def poll_session(request: Request) -> Session:
    """Like current_session, but does not refresh the idle timer."""
    s = live_session(request.app, request.cookies.get(COOKIE), touch=False)
    if s is None:
        raise HTTPException(status_code=401, detail="login required")
    return s


def current_user(s: Session = Depends(current_session)) -> User:
    return s.user


def require(role: Role):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role < role:
            raise HTTPException(status_code=403, detail="forbidden")
        return user
    return dep


def require_poll(role: Role):
    """require() for polled API endpoints: checks the role, never extends the session."""
    def dep(s: Session = Depends(poll_session)) -> User:
        if s.user.role < role:
            raise HTTPException(status_code=403, detail="forbidden")
        return s.user
    return dep


async def verify_csrf(request: Request,
                      s: Session = Depends(current_session)) -> Session:
    sent = request.headers.get("x-csrf")
    if sent is None:
        form = await request.form()
        sent = form.get("csrf")
    if not isinstance(sent, str) or not secrets.compare_digest(
            sent.encode(), s.csrf.encode()):
        raise HTTPException(status_code=403, detail="bad CSRF token")
    return s


def ws_user(websocket: WebSocket) -> User | None:
    """Session user for a WebSocket, or None (caller must close the socket)."""
    origin = websocket.headers.get("origin")
    host = websocket.headers.get("host")
    if not origin or not host:
        return None
    parts = urlsplit(origin)
    if parts.scheme != "https" or parts.netloc.lower() != host.lower():
        return None
    s = live_session(websocket.app, websocket.cookies.get(COOKIE))
    return s.user if s else None
