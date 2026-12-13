"""A value refreshed at most once per `ttl` seconds, without holding a lock while it loads."""
import threading
import time


class TtlCache:
    """`load()` returns a dict and must not raise (turn failures into a value, so a broken source
    is not hammered on every poll). It runs outside the lock: one at a time; while it runs,
    readers get the last value at once (only the first load waits for it), and invalidate()
    never waits. A load that was already running when invalidate() was called is used, but not
    kept as fresh."""

    def __init__(self, load, ttl=30.0, clock=time.monotonic):
        self._loader, self._ttl, self._clock = load, ttl, clock
        self._cond = threading.Condition()
        self._at = None          # when the cached value was loaded; None = stale
        self._value = None
        self._loading = False    # a load is running
        self._gen = 0            # bumped by invalidate()

    def invalidate(self) -> None:
        with self._cond:
            self._gen += 1
            self._at = None

    def get(self) -> dict:
        with self._cond:
            now = self._clock()
            if self._at is not None and now - self._at < self._ttl:
                return dict(self._value)
            if self._loading:
                while self._value is None and self._loading:
                    self._cond.wait()
                if self._value is not None:
                    return dict(self._value)
            self._loading, gen = True, self._gen
        value = None
        try:
            value = self._load()
        finally:
            with self._cond:
                self._loading = False
                if value is not None:
                    self._value = value
                    self._at = now if gen == self._gen else None
                self._cond.notify_all()
        return dict(value)

    def _load(self) -> dict:
        return self._loader()
