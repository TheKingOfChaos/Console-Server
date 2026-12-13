"""LLDP settings and neighbour data from `lldpcli -f json show neighbors details`
(via the root helper)."""
import json
import threading
import time

def load_config(settings) -> dict:
    """lldp.json as written by the helper; LLDP is on until it is saved off. The description is
    not here: it is the SNMP device description (sysDescr)."""
    try:
        data = json.loads(settings.lldp_json.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return {"enabled": not (isinstance(data, dict) and data.get("enabled") is False)}


def _items(v):
    """lldpcli gives one object, or a list when there are several."""
    if isinstance(v, list):
        return [x for x in v if isinstance(x, dict)]
    return [v] if isinstance(v, dict) else []


def _text(v):
    return v if isinstance(v, str) else ""


def _chassis(ch):
    """(name, body): the chassis is keyed by the system name, or is the body itself if none was sent."""
    if not isinstance(ch, dict):
        return "", {}
    if len(ch) == 1:
        name, body = next(iter(ch.items()))
        if isinstance(body, dict) and name not in ("id", "descr", "mgmt-ip", "capability"):
            return name, body
    return "", ch


def _vlan(v):
    vlans = _items(v)
    pick = next((x for x in vlans if x.get("pvid") is True), vlans[0] if vlans else {})
    return _text(pick.get("vlan-id"))


def _one(body):
    name, ch = _chassis(body.get("chassis"))
    mgmt = ch.get("mgmt-ip")
    if isinstance(mgmt, list):
        mgmt = mgmt[0] if mgmt else ""
    port = body.get("port") if isinstance(body.get("port"), dict) else {}
    pid = port.get("id") if isinstance(port.get("id"), dict) else {}
    return {"system_name": name, "port_id": _text(pid.get("value")),
            "port_descr": _text(port.get("descr")), "mgmt_ip": _text(mgmt),
            "vlan": _vlan(body.get("vlan")), "age": _text(body.get("age"))}


def parse_neighbors(data) -> list[dict]:
    if not isinstance(data, dict):
        return []
    out = []
    for lldp in _items(data.get("lldp")):
        for ifaces in _items(lldp.get("interface")):
            for body in ifaces.values():
                if isinstance(body, dict):
                    out.append(_one(body))
    return out


class NeighborCache:
    """`fetch()` returns {"enabled", "running", "raw"} and is called at most once per `ttl`.
    A failure is cached too, so a broken helper is not run on every status poll.

    The fetch (sudo helper -> lldpcli) can take seconds, so it runs outside the lock: one at a
    time; while it runs, readers get the last value at once (only the first load waits for it),
    and invalidate() never waits. A fetch that was already running when invalidate() was called
    is used, but not kept as fresh."""

    def __init__(self, fetch, ttl=30.0, clock=time.monotonic):
        self._fetch, self._ttl, self._clock = fetch, ttl, clock
        self._cond = threading.Condition()
        self._at = None          # when the cached value was fetched; None = stale
        self._value = None
        self._loading = False    # a fetch is running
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
        try:
            res = self._fetch()
            return {"enabled": bool(res.get("enabled", True)), "running": bool(res.get("running")),
                    "neighbors": parse_neighbors(res.get("raw")), "error": None}
        except Exception as e:  # noqa: BLE001 - the status page must keep working
            return {"enabled": True, "running": False, "neighbors": [], "error": str(e) or "failed"}
