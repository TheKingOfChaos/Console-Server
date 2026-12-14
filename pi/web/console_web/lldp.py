"""LLDP settings and neighbour data from `lldpcli -f json show neighbors details`
(via the root helper)."""
import json
import time

from .ttlcache import TtlCache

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


def port_label(id_type: str, port_id: str, descr: str) -> str:
    """The port as a person names it. A locally assigned port ID (Junos sends its
    ifIndex, e.g. 524) means nothing to a reader, so the description stands in for it."""
    if id_type == "local" and descr:
        return descr
    if not descr or descr == port_id:
        return port_id
    if descr.startswith(port_id + "."):
        return descr  # Junos with no description sends the unit, e.g. ge-0/0/10 and ge-0/0/10.0
    return f"{port_id} ({descr})"


def _one(body):
    name, ch = _chassis(body.get("chassis"))
    mgmt = ch.get("mgmt-ip")
    if isinstance(mgmt, list):
        mgmt = mgmt[0] if mgmt else ""
    port = body.get("port") if isinstance(body.get("port"), dict) else {}
    pid = port.get("id") if isinstance(port.get("id"), dict) else {}
    port_id, descr = _text(pid.get("value")), _text(port.get("descr"))
    return {"system_name": name, "port_id": port_id, "port_descr": descr,
            "port": port_label(_text(pid.get("type")), port_id, descr), "mgmt_ip": _text(mgmt),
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


class NeighborCache(TtlCache):
    """`fetch()` returns {"enabled", "running", "raw"} and is called at most once per `ttl`.
    A failure is cached too, so a broken helper is not run on every status poll. The fetch
    (sudo helper -> lldpcli) can take seconds: see TtlCache for how it stays out of the lock."""

    def __init__(self, fetch, ttl=30.0, clock=time.monotonic):
        super().__init__(None, ttl, clock)
        self._fetch = fetch

    def _load(self) -> dict:
        try:
            res = self._fetch()
            return {"enabled": bool(res.get("enabled", True)), "running": bool(res.get("running")),
                    "neighbors": parse_neighbors(res.get("raw")), "error": None}
        except Exception as e:  # noqa: BLE001 - the status page must keep working
            return {"enabled": True, "running": False, "neighbors": [], "error": str(e) or "failed"}
