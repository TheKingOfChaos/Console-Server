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
        if self._p is not None and time.monotonic() >= self._p["expires"]:
            self._p = None
        return self._p

    def start(self, checkpoint: str, rollback_s: int, target_url: str = "",
              started: float | None = None) -> str:
        """`started` is a time.monotonic() reading taken before the helper was called,
        so the web window never outlasts NetworkManager's."""
        token = secrets.token_urlsafe(32)
        with self._lock:
            if self._live() is not None:
                raise PendingError("A network change is already waiting for confirmation.")
            self._p = {"hash": _digest(token), "checkpoint": checkpoint,
                       "expires": (time.monotonic() if started is None else started) + rollback_s, "target_url": target_url}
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
            self._used = p
            return p["checkpoint"]

    def restore(self, checkpoint: str) -> bool:
        """Re-arm the entry just consumed (the helper failed); same expiry moment."""
        with self._lock:
            p = getattr(self, "_used", None)
            if p is None or p["checkpoint"] != checkpoint or self._live() is not None \
                    or time.monotonic() >= p["expires"]:
                return False
            self._p = p
            self._used = None
            return True

    def pending(self) -> dict | None:
        with self._lock:
            p = self._live()
            if p is None:
                return None
            left = max(0.0, p["expires"] - time.monotonic())
            return {"remaining": int(left), "expires": time.time() + left,  # wall time: display only
                    "target_url": p["target_url"]}
