import json
from pathlib import Path

from console_web import lldp

DATA = Path(__file__).resolve().parent / "data"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def iface(name, port, mgmt=None):
    chassis = {"id": {"type": "mac", "value": "00:11:22:33:44:55"}}
    if mgmt:
        chassis["mgmt-ip"] = mgmt
    return {name: {"via": "LLDP", "age": "0 day, 00:01:00",
                   "chassis": {f"sw-{port}": chassis},
                   "port": {"id": {"type": "ifname", "value": port}, "descr": f"desc {port}"}}}


def test_parse_real_fixture():
    raw = load("lldpcli-neighbors.json")
    out = lldp.parse_neighbors(raw)
    assert len(out) == 1
    n = out[0]
    assert set(n) == {"system_name", "port_id", "port_descr", "mgmt_ip", "vlan", "age"}
    assert n["system_name"] == next(iter(raw["lldp"]["interface"]["eth0"]["chassis"]))
    assert n["system_name"] == "r169"
    assert n["port_id"] == raw["lldp"]["interface"]["eth0"]["port"]["id"]["value"] == "524"
    assert n["port_descr"] == "AP: Unassigned"
    assert n["vlan"] == "11"
    assert n["age"].startswith("0 day")


def test_parse_empty():
    assert lldp.parse_neighbors(load("lldpcli-empty.json")) == []
    assert lldp.parse_neighbors({}) == []
    assert lldp.parse_neighbors({"lldp": [{}]}) == []


def test_parse_two_neighbors():
    raw = {"lldp": {"interface": [iface("eth0", "ge-0/0/1", "10.0.0.1"),
                                  iface("eth0", "ge-0/0/2", ["10.0.0.2", "fe80::1"])]}}
    out = lldp.parse_neighbors(raw)
    assert [n["port_id"] for n in out] == ["ge-0/0/1", "ge-0/0/2"]
    assert [n["system_name"] for n in out] == ["sw-ge-0/0/1", "sw-ge-0/0/2"]
    assert [n["mgmt_ip"] for n in out] == ["10.0.0.1", "10.0.0.2"]


def test_parse_missing_fields():
    raw = {"lldp": {"interface": {"eth0": {"chassis": {"id": {"type": "mac", "value": "aa"}}}}}}
    assert lldp.parse_neighbors(raw) == [{"system_name": "", "port_id": "", "port_descr": "",
                                         "mgmt_ip": "", "vlan": "", "age": ""}]
    junk = {"lldp": {"interface": {"eth0": {"chassis": "x", "port": [], "vlan": 5, "age": None}}}}
    assert lldp.parse_neighbors(junk)[0]["system_name"] == ""
    assert lldp.parse_neighbors({"lldp": "nonsense"}) == []
    assert lldp.parse_neighbors(None) == []


def test_parse_vlan_shapes():
    base = iface("eth0", "p1")["eth0"]
    base["vlan"] = {"vlan-id": "20", "pvid": True, "value": "v20"}
    assert lldp.parse_neighbors({"lldp": {"interface": {"eth0": base}}})[0]["vlan"] == "20"
    base["vlan"] = [{"vlan-id": "5", "pvid": False}, {"vlan-id": "7", "pvid": True}]
    assert lldp.parse_neighbors({"lldp": {"interface": {"eth0": base}}})[0]["vlan"] == "7"


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_cache_ttl():
    calls = []
    clock = Clock()

    def fetch():
        calls.append(1)
        return {"enabled": True, "running": True, "raw": load("lldpcli-neighbors.json")}
    cache = lldp.NeighborCache(fetch, clock=clock)
    first = cache.get()
    clock.t += 29
    assert cache.get() == first
    assert len(calls) == 1
    assert first["enabled"] is True and first["running"] is True and first["error"] is None
    assert first["neighbors"][0]["system_name"] == "r169"
    clock.t += 2  # 31 s after the first fetch
    cache.get()
    assert len(calls) == 2
    cache.invalidate()
    cache.get()
    assert len(calls) == 3


def test_cache_disabled_and_not_running():
    cache = lldp.NeighborCache(lambda: {"enabled": False, "running": False, "raw": {}})
    assert cache.get() == {"enabled": False, "running": False, "neighbors": [], "error": None}


def test_cache_helper_error():
    calls = []
    clock = Clock()

    def fetch():
        calls.append(1)
        raise RuntimeError("helper failed")
    cache = lldp.NeighborCache(fetch, clock=clock)
    out = cache.get()
    assert out["error"] == "helper failed" and out["neighbors"] == []
    assert out["running"] is False
    cache.get()
    assert len(calls) == 1  # errors are cached too, so a broken helper is not hammered
