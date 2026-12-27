import re
from pathlib import Path

import pytest

from console_web import render

# pi/conserver.cf in the repo; /opt/console-web/conserver.cf on the Pi.
REPO_CF = next((p for p in (Path(__file__).resolve().parents[n] / "conserver.cf" for n in (2, 1))
                if p.is_file()), Path(__file__).resolve().parents[2] / "conserver.cf")


def console_lines(text):
    return [l for l in text.splitlines() if l.startswith("console ")]


def test_conserver_cf_defaults_match_repo():
    out = render.conserver_cf({})
    repo = REPO_CF.read_text(encoding="utf-8")
    assert console_lines(out) == console_lines(repo)
    assert len(console_lines(out)) == 48
    for needle in ["master localhost;", "trusted 127.0.0.1;", "default rs232 {", "reinitcheck 1;"]:
        assert needle in out
    assert out == repo


def test_conserver_cf_label_and_baud():
    out = render.conserver_cf({"serial3": {"label": "Core sw", "baud": 115200},
                               "serial17": {"label": "", "baud": 9600}})
    assert ("# Board 1, jack P03\n# Core sw\n"
            "console serial3 { include rs232; baud 115200; device /dev/rs232/b1p03; }") in out
    assert "console serial17 { include rs232; device /dev/rs232/b2p01; }" in out
    assert "console b1p" not in out
    with pytest.raises(ValueError):
        render.conserver_cf({"b9p01": {"label": "", "baud": 9600}})
    with pytest.raises(ValueError):
        render.conserver_cf({"serial1": {"label": "x\n}", "baud": 9600}})


def cfg(**kw):
    base = dict(enabled=True, v2c_enabled=False, v3_enabled=False, sys_name="console", location="Rack 1", contact="ops",
                community="", sources=[], v3_user="", v3_auth_pass="", v3_priv_pass="")
    base.update(kw)
    return render.SnmpConfig(**base)


def test_snmpd_conf_v2c_and_v3():
    out = render.snmpd_conf(cfg(v2c_enabled=True, v3_enabled=True, community="readonly-1", sources=["10.0.0.0/24", "192.168.1.5"],
                                v3_user="monitor", v3_auth_pass="authpass123", v3_priv_pass="privpass123"))
    assert "rocommunity readonly-1 10.0.0.0/24" in out
    assert "rocommunity readonly-1 192.168.1.5/32" in out
    assert 'createUser monitor SHA "authpass123" AES "privpass123"' in out
    assert "rouser monitor authPriv" in out
    assert "sysLocation Rack 1" in out
    assert "\r" not in out


def test_snmpd_conf_v2c_only():
    out = render.snmpd_conf(cfg(v2c_enabled=True, community="readonly-1", sources=["10.0.0.0/24"]))
    assert "rouser" not in out and "createUser" not in out


def test_hosts_replaces_only_127_0_1_1():
    old = "127.0.0.1\tlocalhost\n127.0.1.1\toldname\n::1\tlocalhost\n"
    new = render.hosts_file(old, "newname")
    assert new == "127.0.0.1\tlocalhost\n127.0.1.1\tnewname\n::1\tlocalhost\n"
    added = render.hosts_file("127.0.0.1\tlocalhost\n", "n1")
    assert added.endswith("127.0.1.1\tn1\n") and "127.0.0.1\tlocalhost" in added
    with pytest.raises(ValueError):
        render.hosts_file(old, "bad name")


def test_snmpd_conf_is_complete_and_has_no_defaults():
    out = render.snmpd_conf(cfg(v2c_enabled=True, community="readonly-1", sources=["10.0.0.0/24"]))
    assert "public" not in out and "includeDir" not in out and "-V" not in out
    assert "agentaddress udp:161,udp6:161" in out


def test_snmpd_conf_flags_and_disabled():
    out = render.snmpd_conf(cfg(community="readonly-1", sources=["10.0.0.0/24"],
                                v3_user="mon", v3_auth_pass="authpass123", v3_priv_pass="privpass123"))
    assert "rocommunity" not in out and "createUser" not in out
    off = render.snmpd_conf(cfg(enabled=False, v2c_enabled=True, community="readonly-1", sources=["10.0.0.0/24"]))
    assert "rocommunity" not in off and "agentaddress 127.0.0.1" in off


AGENTX = ["master agentx", "agentXSocket unix:/var/agentx/master", "agentXPerms 0660 0550 root _lldpd"]


def test_snmpd_conf_has_agentx_when_enabled_and_disabled():
    for c in (cfg(), cfg(enabled=False), cfg(v2c_enabled=True, community="readonly-1", sources=["10.0.0.0/24"])):
        lines = render.snmpd_conf(c).splitlines()
        for line in AGENTX:
            assert lines.count(line) == 1


def test_snmpd_conf_exact_disabled():
    assert render.snmpd_conf(cfg(enabled=False, sys_name="", location="", contact="")) == (
        "# Managed by console-web. Changes are overwritten.\n"
        "agentaddress 127.0.0.1,[::1]\n"
        "sysObjectID .1.3.6.1.4.1.63050.100\n"
        "sysDescr TKOC Computer And Design console server\n"
        "pass_persist .1.3.6.1.4.1.63050.100 /usr/local/bin/console-snmp-pass\n"
        "pass_persist .1.3.6.1.2.1.47.1.1.1 /usr/local/bin/console-snmp-pass\n"
        "master agentx\n"
        "agentXSocket unix:/var/agentx/master\n"
        "agentXPerms 0660 0550 root _lldpd\n")


def test_lldpd_conf():
    assert render.lldpd_conf({"description": "TKOC Computer And Design CON0148 console server",
                              "model": "CON0148"}) == (
        "# Managed by console-web. Changes are overwritten.\n"
        "configure system interface pattern eth0\n"
        "configure system ip management pattern eth0\n"
        'configure system description "TKOC Computer And Design CON0148 console server"\n'
        'configure inventory manufacturer "TKOC Computer And Design"\n'
        'configure inventory model "CON0148"\n'
        'configure inventory software-revision "Linux"\n'
        "configure system capabilities enabled station\n")
    no_model = render.lldpd_conf({"description": "x", "model": ""})
    assert "inventory model" not in no_model and 'manufacturer "TKOC Computer And Design"' in no_model


@pytest.mark.parametrize("bad", ['say "hi"', "two\nlines", "back\\slash", "x" * 65, 5, None])
def test_lldpd_conf_rejects_quote_newline(bad):
    with pytest.raises(ValueError):
        render.lldpd_conf({"description": bad, "model": ""})
    with pytest.raises(ValueError):
        render.lldpd_conf({"description": "ok", "model": bad})


def test_snmpd_conf_sys_descr_always():
    for enabled in (True, False):
        out = render.snmpd_conf(cfg(enabled=enabled, sys_descr="Rack 7 console"))
        assert out.splitlines().count("sysDescr Rack 7 console") == 1
    assert "sysDescr TKOC Computer And Design console server\n" in render.snmpd_conf(render.SnmpConfig())


@pytest.mark.parametrize("bad", ['a "b"', "two\nlines", "x;y", "x" * 65, None])
def test_snmpd_conf_rejects_bad_sys_descr(bad):
    with pytest.raises(ValueError):
        render.snmpd_conf(cfg(sys_descr=bad))


def test_lldpd_default_agentx_only_with_snmp():
    assert render.lldpd_default(True) == ("# Managed by console-web. Changes are overwritten.\n"
                                          'DAEMON_ARGS="-x -I eth0"\n')
    assert render.lldpd_default(False) == ("# Managed by console-web. Changes are overwritten.\n"
                                           'DAEMON_ARGS="-I eth0"\n')
