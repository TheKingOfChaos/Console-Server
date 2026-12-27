"""Local/LDAP user store backed by sqlite3, passwords hashed with argon2."""
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHash, VerificationError

from .sshkeys import PublicKey

USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,31}$")
MIN_PASSWORD = 10
MAX_PASSWORD = 1024
MAX_KEYS = 10             # SSH keys for one user


class UserError(ValueError):
    pass


class LastAdminError(UserError):
    pass


class Role(IntEnum):
    VIEWER = 1
    OPERATOR = 2
    ADMIN = 3

    @classmethod
    def parse(cls, text: str) -> "Role":
        try:
            return cls[str(text).strip().upper()]
        except KeyError:
            raise UserError(f"unknown role: {text!r}") from None


@dataclass
class User:
    username: str
    role: Role
    source: str  # "local" | "ldap"
    enabled: bool
    last_login: float | None = None
    signed_out: float | None = None     # web sessions from before this time have ended


@dataclass
class SshKey:
    fingerprint: str
    kind: str
    comment: str
    added: float
    last_used: float | None


_SCHEMA = """CREATE TABLE IF NOT EXISTS users (
    username TEXT PRIMARY KEY,
    hash TEXT,
    role INTEGER NOT NULL,
    source TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    last_login REAL,
    signed_out REAL
)"""
_KEYS_SCHEMA = """CREATE TABLE IF NOT EXISTS ssh_keys (
    username TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    data TEXT NOT NULL,
    kind TEXT NOT NULL,
    comment TEXT NOT NULL,
    added REAL NOT NULL,
    last_used REAL,
    PRIMARY KEY (username, fingerprint)
)"""
_COLS = "username, role, source, enabled, last_login, signed_out"


def _norm(username: str) -> str:
    name = (username or "").strip().lower()
    if not USERNAME_RE.match(name):
        raise UserError("invalid username")
    return name


def _check_password(password: str) -> None:
    if len(password or "") < MIN_PASSWORD:
        raise UserError(f"password must be at least {MIN_PASSWORD} characters")
    if len(password) > MAX_PASSWORD:
        raise UserError(f"password must be at most {MAX_PASSWORD} characters")


def _role(value) -> Role:
    try:
        return Role(value)
    except ValueError:
        raise UserError(f"invalid role: {value!r}") from None


def _row(r) -> User:
    return User(r[0], Role(r[1]), r[2], bool(r[3]), r[4], r[5])


class UserStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._ph = PasswordHasher()
        self._dummy = self._ph.hash("dummy-password-for-timing")
        if not self.path.exists():
            fd = os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600)
            os.close(fd)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            if os.name != "nt":
                raise
        with self._tx() as db:
            db.execute(_SCHEMA)
            db.execute(_KEYS_SCHEMA)
            if "signed_out" not in [c[1] for c in db.execute("PRAGMA table_info(users)")]:
                db.execute("ALTER TABLE users ADD COLUMN signed_out REAL")      # users.db from before 2026-12-27

    @contextmanager
    def _tx(self):
        # New connection per operation: safe across threads.
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        try:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
            except BaseException:
                db.execute("ROLLBACK")
                raise
            db.execute("COMMIT")
        finally:
            db.close()

    @contextmanager
    def _ro(self):
        # Plain connection, no write lock; for reads only.
        db = sqlite3.connect(self.path, timeout=10)
        try:
            yield db
        finally:
            db.close()

    @staticmethod
    def _fetch(db, name):
        return db.execute(
            f"SELECT {_COLS} FROM users WHERE username=?", (name,)).fetchone()

    @staticmethod
    def _other_local_admins(db, name) -> int:
        return db.execute(
            "SELECT COUNT(*) FROM users WHERE source='local' AND enabled=1 "
            "AND role=? AND username<>?", (int(Role.ADMIN), name)).fetchone()[0]

    def _guard_last_admin(self, db, name):
        r = self._fetch(db, name)
        if r is None:
            raise UserError("no such user")
        if r[2] == "local" and r[3] and r[1] == Role.ADMIN \
                and self._other_local_admins(db, name) == 0:
            raise LastAdminError("cannot remove the last enabled local admin")

    def create(self, username, password, role) -> User:
        name = _norm(username)
        _check_password(password)
        h = self._ph.hash(password)
        with self._tx() as db:
            if self._fetch(db, name):
                raise UserError("user already exists")
            db.execute(
                "INSERT INTO users(username, hash, role, source, enabled) "
                "VALUES (?,?,?,'local',1)", (name, h, int(_role(role))))
            return _row(self._fetch(db, name))

    def verify(self, username, password) -> User | None:
        try:
            name = _norm(username)
        except UserError:
            return None
        password = password or ""
        if len(password) > MAX_PASSWORD:
            return None
        with self._ro() as db:
            r = db.execute(
                "SELECT hash, source, enabled FROM users WHERE username=?",
                (name,)).fetchone()
        # Argon2 runs outside any database transaction.
        if r is None or r[1] != "local" or not r[0]:
            try:
                self._ph.verify(self._dummy, password)
            except VerificationError:
                pass
            return None
        try:
            self._ph.verify(r[0], password)
        except (VerificationError, InvalidHash):
            return None
        if not r[2]:
            return None
        new_hash = None
        if self._ph.check_needs_rehash(r[0]):
            new_hash = self._ph.hash(password)
        with self._tx() as db:
            if new_hash:
                db.execute(
                    "UPDATE users SET hash=? WHERE username=? AND hash=?",
                    (new_hash, name, r[0]))
            db.execute("UPDATE users SET last_login=? WHERE username=?",
                       (time.time(), name))
            row = self._fetch(db, name)
        return _row(row) if row else None

    def get(self, username) -> User | None:
        try:
            name = _norm(username)
        except UserError:
            return None
        with self._ro() as db:
            r = self._fetch(db, name)
        return _row(r) if r else None

    def list(self) -> list[User]:
        with self._ro() as db:
            rows = db.execute(
                f"SELECT {_COLS} FROM users ORDER BY username").fetchall()
        return [_row(r) for r in rows]

    def set_role(self, username, role) -> None:
        name = _norm(username)
        role = _role(role)
        with self._tx() as db:
            if role != Role.ADMIN:
                self._guard_last_admin(db, name)
            elif self._fetch(db, name) is None:
                raise UserError("no such user")
            db.execute("UPDATE users SET role=? WHERE username=?",
                       (int(role), name))

    def set_enabled(self, username, enabled) -> None:
        name = _norm(username)
        with self._tx() as db:
            if not enabled:
                self._guard_last_admin(db, name)
            elif self._fetch(db, name) is None:
                raise UserError("no such user")
            db.execute("UPDATE users SET enabled=? WHERE username=?",
                       (1 if enabled else 0, name))

    def set_password(self, username, password) -> None:
        name = _norm(username)
        _check_password(password)
        h = self._ph.hash(password)
        with self._tx() as db:
            r = self._fetch(db, name)
            if r is None:
                raise UserError("no such user")
            if r[2] != "local":
                raise UserError("only local users have passwords")
            db.execute("UPDATE users SET hash=? WHERE username=?", (h, name))

    def password_is(self, username, password) -> bool:
        """Compare only: not a login."""
        with self._ro() as db:
            r = db.execute("SELECT hash FROM users WHERE username=? AND source='local'", (_norm(username),)).fetchone()
        try:
            return bool(r and r[0]) and self._ph.verify(r[0], password)
        except (VerificationError, InvalidHash):
            return False

    def sign_out(self, username) -> None:
        """End the user's web sessions from another process (console-web-admin)."""
        with self._tx() as db:
            db.execute("UPDATE users SET signed_out=? WHERE username=?", (time.time(), _norm(username)))

    def record_ldap_login(self, username, role) -> User:
        name = _norm(username)
        role = _role(role)
        now = time.time()
        with self._tx() as db:
            r = self._fetch(db, name)
            if r is not None and r[2] == "local":
                raise UserError("username belongs to a local account")
            if r is None:
                db.execute(
                    "INSERT INTO users(username, hash, role, source, enabled, "
                    "last_login) VALUES (?,NULL,?,'ldap',1,?)",
                    (name, int(role), now))
            else:
                db.execute(
                    "UPDATE users SET role=?, last_login=? WHERE username=?",
                    (int(role), now, name))
            return _row(self._fetch(db, name))

    def delete(self, username) -> None:
        name = _norm(username)
        with self._tx() as db:
            self._guard_last_admin(db, name)
            db.execute("DELETE FROM users WHERE username=?", (name,))
            db.execute("DELETE FROM ssh_keys WHERE username=?", (name,))

    # ---- SSH keys, for local users only

    def keys(self, username) -> "list[SshKey]":
        with self._ro() as db:
            rows = db.execute("SELECT fingerprint, kind, comment, added, last_used FROM ssh_keys "
                              "WHERE username=? ORDER BY added, fingerprint", (_norm(username),)).fetchall()
        return [SshKey(*r) for r in rows]

    def key_lines(self, username) -> "list[str]":
        """The keys as in a .pub file."""
        with self._ro() as db:
            rows = db.execute("SELECT data, comment FROM ssh_keys WHERE username=? ORDER BY added, fingerprint",
                              (_norm(username),)).fetchall()
        return [f"{data} {comment}".strip() for data, comment in rows]

    def add_key(self, username, key: PublicKey) -> PublicKey:
        name = _norm(username)
        with self._tx() as db:
            r = self._fetch(db, name)
            if r is None or r[2] != "local":
                raise UserError("only local users have SSH keys")
            have = [f for (f,) in db.execute("SELECT fingerprint FROM ssh_keys WHERE username=?", (name,))]
            if key.fingerprint in have:
                raise UserError("this key is already added")
            if len(have) >= MAX_KEYS:
                raise UserError(f"at most {MAX_KEYS} keys")
            db.execute("INSERT INTO ssh_keys(username, fingerprint, data, kind, comment, added) VALUES (?,?,?,?,?,?)",
                       (name, key.fingerprint, key.data, key.kind, key.comment, time.time()))
        return key

    def delete_key(self, username, fingerprint) -> None:
        with self._tx() as db:
            if db.execute("DELETE FROM ssh_keys WHERE username=? AND fingerprint=?",
                          (_norm(username), fingerprint)).rowcount == 0:
                raise UserError("no such key")

    def key_user(self, username, key: PublicKey) -> User | None:
        """The enabled local user this key belongs to. The caller must still see proof that the client has
        the private key."""
        try:
            name = _norm(username)
        except UserError:
            return None
        with self._ro() as db:
            r = db.execute("SELECT 1 FROM ssh_keys WHERE username=? AND fingerprint=? AND data=?",
                           (name, key.fingerprint, key.data)).fetchone()
            u = self._fetch(db, name)
        if r is None or u is None or u[2] != "local" or not u[3]:
            return None
        return _row(u)

    def key_used(self, username, fingerprint) -> None:
        now = time.time()
        with self._tx() as db:
            db.execute("UPDATE ssh_keys SET last_used=? WHERE username=? AND fingerprint=?", (now, username, fingerprint))
            db.execute("UPDATE users SET last_login=? WHERE username=?", (now, username))
