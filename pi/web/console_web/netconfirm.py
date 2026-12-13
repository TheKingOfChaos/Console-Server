"""One pending network change at a time, confirmed by a single-use token.

Only the SHA-256 of the token is kept. The checkpoint is NetworkManager's own
rollback timer: if nobody confirms before it expires, the Pi reverts by itself.
"""
import hashlib
import hmac
import secrets
import threading
import time


class PendingError(Exception):
    """A change is already waiting for confirmation."""


def _digest(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8", "replace")).digest()


class PendingChange:
    def __init__(self):
        self._lock = threading.Lock()
        self._p = None

    def _live(self):
        if self._p is not None and time.time() >= self._p["expires"]:
            self._p = None
        return self._p

    def start(self, checkpoint: str, rollback_s: int, target_url: str = "") -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            if self._live() is not None:
                raise PendingError("A network change is already waiting for confirmation.")
            self._p = {"hash": _digest(token), "checkpoint": checkpoint,
                       "expires": time.time() + rollback_s, "target_url": target_url}
        return token

    def confirm(self, token: str) -> str | None:
        """Checkpoint path if the token is valid, unused and not expired; consumes it."""
        with self._lock:
            p = self._live()
            if p is None or not isinstance(token, str):
                return None
            if not hmac.compare_digest(_digest(token), p["hash"]):
                return None
            self._p = None
            return p["checkpoint"]

    def pending(self) -> dict | None:
        with self._lock:
            p = self._live()
            return None if p is None else {"expires": p["expires"], "target_url": p["target_url"]}
