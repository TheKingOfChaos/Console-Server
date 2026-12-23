import pytest

from console_web import validate as v

INJECTION = ['a"b', "a\nb", "a}b", "a;b", "æøå", "a\\b"]


@pytest.mark.parametrize("fn", [v.label, v.snmp_text, v.hostname, v.community])
@pytest.mark.parametrize("bad", INJECTION)
def test_rejects_injection(fn, bad):
    with pytest.raises(ValueError):
        fn(bad)


def test_hostname():
    assert v.hostname("Console-01") == "console-01"
    for bad in ["", "-a", "a-", "a.b", "a" * 64, "a b", "a\n"]:
        with pytest.raises(ValueError):
            v.hostname(bad)
    assert v.hostname("a" * 63)


def test_ipv4():
    assert str(v.ipv4("10.0.0.1")) == "10.0.0.1"
    assert str(v.ipv4_cidr("10.0.0.5/24")) == "10.0.0.5/24"
    for bad in ["10.0.0.1/24", "256.1.1.1", "1.2.3", "10.0.0.1\n", " 1.1.1.1", "01.1.1.1"]:
        with pytest.raises(ValueError):
            v.ipv4(bad)
    for bad in ["10.0.0.5", "10.0.0.5/7", "10.0.0.5/31", "10.0.0.5/x", "10.0.0.5/24\n"]:
        with pytest.raises(ValueError):
            v.ipv4_cidr(bad)


def test_dns_list():
    assert [str(x) for x in v.dns_list(["1.1.1.1", "8.8.8.8"])] == ["1.1.1.1", "8.8.8.8"]
    with pytest.raises(ValueError):
        v.dns_list(["1.1.1.1"] * 4)
    with pytest.raises(ValueError):
        v.dns_list("1.1.1.1")


def test_port_and_baud():
    assert v.port_name("serial1") == "serial1"
    assert v.port_name("serial48") == "serial48"
    for bad in ["b1p01", "serial0", "serial49", "serial05", "serial1\n", "Serial1"]:
        with pytest.raises(ValueError, match="Port must be serial1 to serial48"):
            v.port_name(bad)
    assert v.baud(115200) == 115200
    for bad in [300, "9600", True, None, 0]:
        with pytest.raises(ValueError):
            v.baud(bad)


def test_label_and_text():
    assert v.label("Core switch/1") == "Core switch/1"
    assert v.label("") == ""
    with pytest.raises(ValueError):
        v.label("x" * 33)
    assert v.snmp_text("Rack 4, Oslo") == "Rack 4, Oslo"
    with pytest.raises(ValueError):
        v.snmp_text("x" * 65)


def test_snmp_credentials():
    assert v.community("public-ro_1") == "public-ro_1"
    assert v.community("get2PIT") == "get2PIT"
    assert v.community("x" * 6) == "x" * 6
    for bad in ["short", "x" * 33, "bad space1"]:
        with pytest.raises(ValueError):
            v.community(bad)
    assert v.snmp_v3_user("monitor") == "monitor"
    with pytest.raises(ValueError):
        v.snmp_v3_user("a b")
    assert v.snmp_v3_pass("longenough1") == "longenough1"
    for bad in ["short", 'quote"pass1', "new\nline12"]:
        with pytest.raises(ValueError):
            v.snmp_v3_pass(bad)


def test_source_net_and_rollback():
    assert str(v.source_net("10.0.0.0/24")) == "10.0.0.0/24"
    assert str(v.source_net("10.0.0.7")) == "10.0.0.7/32"
    with pytest.raises(ValueError):
        v.source_net("10.0.0.7/24")
    assert v.rollback_seconds(120) == 120
    for bad in [59, 601, "120", True]:
        with pytest.raises(ValueError):
            v.rollback_seconds(bad)
