import json
import threading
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
    assert set(n) == {"system_name", "port_id", "port_descr", "port", "mgmt_ip", "vlan", "age"}
    assert n["system_name"] == next(iter(raw["lldp"]["interface"]["eth0"]["chassis"]))
    assert n["system_name"] == "r169"
    assert n["port_id"] == raw["lldp"]["interface"]["eth0"]["port"]["id"]["value"] == "524"
    assert n["port_descr"] == "AP: Unassigned"
    assert n["port"] == "AP: Unassigned"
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


def test_port_label_like_the_pico():
    # Junos with a description: port ID is the ifIndex, so the description names the port.
    assert lldp.port_label("local", "524", "AP: Unassigned") == "AP: Unassigned"
    assert lldp.port_label("local", "524", "") == "524"
    # Junos without a description sends the interface name in both fields.
    assert lldp.port_label("local", "ge-0/0/3", "ge-0/0/3") == "ge-0/0/3"
    assert lldp.port_label("ifname", "ge-0/0/1", "desc ge-0/0/1") == "ge-0/0/1 (desc ge-0/0/1)"
    assert lldp.port_label("ifname", "Gi1/0/5", "Gi1/0/5") == "Gi1/0/5"
    assert lldp.port_label("mac", "aa:bb", "") == "aa:bb"
    # Junos with port-id-subtype interface-name and no description.
    assert lldp.port_label("ifname", "ge-0/0/10", "ge-0/0/10.0") == "ge-0/0/10.0"
    assert lldp.port_label("ifname", "ge-0/0/10", "AP: Unassigned") == "ge-0/0/10 (AP: Unassigned)"
    assert lldp.port_label("ifname", "ge-0/0/1", "ge-0/0/10.0") == "ge-0/0/1 (ge-0/0/10.0)"


def test_parse_missing_fields():
    raw = {"lldp": {"interface": {"eth0": {"chassis": {"id": {"type": "mac", "value": "aa"}}}}}}
    assert lldp.parse_neighbors(raw) == [{"system_name": "", "port_id": "", "port_descr": "",
                                         "port": "", "mgmt_ip": "", "vlan": "", "age": ""}]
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


class SlowFetch:
    """A fetch that blocks until released, so a test can act while it is in flight."""

    def __init__(self, name="r169"):
        self.started, self.release = threading.Event(), threading.Event()
        self.calls, self.name = 0, name

    def __call__(self):
        self.calls += 1
        self.started.set()
        assert self.release.wait(5), "test never released the fetch"
        raw = {"lldp": {"interface": iface("eth0", "524") if self.name == "r169" else iface("eth0", "7")}}
        return {"enabled": True, "running": True, "raw": raw}


def in_thread(fn):
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("v", fn()), daemon=True)
    t.start()
    return t, out


def test_invalidate_does_not_wait_for_a_fetch():
    fetch = SlowFetch()
    cache = lldp.NeighborCache(fetch)
    t, _ = in_thread(cache.get)
    assert fetch.started.wait(5)
    done = threading.Event()
    threading.Thread(target=lambda: (cache.invalidate(), done.set()), daemon=True).start()
    assert done.wait(1), "invalidate() blocked behind the running fetch"
    fetch.release.set()
    t.join(5)


def test_get_during_a_refresh_returns_the_last_value_without_a_second_fetch():
    clock = Clock()
    fetch = SlowFetch()
    fetch.release.set()
    cache = lldp.NeighborCache(fetch, clock=clock)
    first = cache.get()
    fetch.release.clear()
    fetch.started.clear()
    clock.t += 31
    t, _ = in_thread(cache.get)  # starts the refresh and blocks in it
    assert fetch.started.wait(5)
    t2, out = in_thread(cache.get)
    t2.join(1)
    assert not t2.is_alive(), "a reader blocked behind the refresh"
    assert out["v"] == first and fetch.calls == 2
    fetch.release.set()
    t.join(5)


def test_first_load_readers_share_one_fetch():
    fetch = SlowFetch()
    cache = lldp.NeighborCache(fetch)
    t1, o1 = in_thread(cache.get)
    assert fetch.started.wait(5)
    t2, o2 = in_thread(cache.get)
    fetch.release.set()
    t1.join(5)
    t2.join(5)
    assert fetch.calls == 1
    assert o1["v"] == o2["v"] and o1["v"]["neighbors"][0]["system_name"] == "sw-524"


def test_fetch_started_before_invalidate_is_not_kept_as_fresh():
    fetch = SlowFetch()
    cache = lldp.NeighborCache(fetch)
    t, _ = in_thread(cache.get)
    assert fetch.started.wait(5)
    cache.invalidate()  # settings changed while the old fetch was running
    fetch.release.set()
    t.join(5)
    cache.get()
    assert fetch.calls == 2


def test_error_ends_the_refresh():
    calls = []

    def fetch():
        calls.append(1)
        raise RuntimeError("boom")
    cache = lldp.NeighborCache(fetch)
    assert cache.get()["error"] == "boom"
    cache.invalidate()
    assert cache.get()["error"] == "boom" and len(calls) == 2
