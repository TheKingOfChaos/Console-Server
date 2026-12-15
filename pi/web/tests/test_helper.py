import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

# In the repo next to the package; on the Pi the installed copy.
HELPER = Path(__file__).resolve().parents[1] / "helper" / "console-web-helper"
if not HELPER.is_file():
    HELPER = Path("/usr/local/sbin/console-web-helper")
POSIX = os.name == "posix"


@pytest.fixture
def helper(settings):
    loader = importlib.machinery.SourceFileLoader("console_web_helper", str(HELPER))
    spec = importlib.util.spec_from_loader("console_web_helper", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def ok(stdout=""):
    return subprocess.CompletedProcess([], 0, stdout=stdout, stderr="")


def run_main(helper, verb, payload, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    return helper.main(["console-web-helper", verb])


def test_unknown_verb_exit_2(helper, monkeypatch, capsys):
    with mock.patch("subprocess.run") as run:
        assert run_main(helper, "rm-rf", {}, monkeypatch) == 2
    run.assert_not_called()
    assert capsys.readouterr().err.strip()


def test_bad_payload_changes_nothing(helper, settings, monkeypatch, capsys):
    with mock.patch("subprocess.run") as run:
        assert run_main(helper, "set-hostname", {"hostname": "bad name;"}, monkeypatch) == 2
        assert run_main(helper, "conserver-apply", {"ports": {"serial1": {"label": "x", "baud": 1}}}, monkeypatch) == 2
        assert run_main(helper, "net-confirm", {"checkpoint": "/etc/passwd"}, monkeypatch) == 2
        assert run_main(helper, "ldap-config", {"config": {}, "secret": "a\nb"}, monkeypatch) == 2
    run.assert_not_called()
    assert not settings.ports_json.exists()


def test_non_object_payload(helper, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("[1]"))
    assert helper.main(["h", "set-hostname"]) == 2
    monkeypatch.setattr("sys.stdin", io.StringIO("nonsense"))
    assert helper.main(["h", "set-hostname"]) == 2


def test_set_hostname_calls_hostnamectl(helper, settings):
    hosts = settings.root / "etc/hosts"
    hosts.parent.mkdir(parents=True, exist_ok=True)
    hosts.write_text("127.0.0.1\tlocalhost\n127.0.1.1\told\n", encoding="utf-8")
    with mock.patch("subprocess.run", return_value=ok()) as run:
        out = helper.verb_set_hostname({"hostname": "NewName"})
    assert run.call_args_list[0].args[0] == ["hostnamectl", "set-hostname", "newname"]
    assert hosts.read_text(encoding="utf-8") == "127.0.0.1\tlocalhost\n127.0.1.1\tnewname\n"
    assert out == {"hostname": "newname"}


def test_conserver_apply_writes_and_reloads(helper, settings):
    with mock.patch("subprocess.run", return_value=ok()) as run:
        helper.verb_conserver_apply({"ports": {"serial3": {"label": "Core", "baud": 115200}}})
    data = json.loads(settings.ports_json.read_text(encoding="utf-8"))
    assert data["serial3"] == {"label": "Core", "baud": 115200}
    cf = (settings.root / "etc/conserver/conserver.cf").read_text(encoding="utf-8")
    assert "baud 115200; device /dev/rs232/b1p03" in cf
    assert run.call_args.args[0] == ["systemctl", "reload", "conserver-server"]


LEGACY_CF = "console b1p05 { include rs232; device /dev/rs232/b1p05; }\n"


def _conserver_cf(settings, text):
    cf = settings.root / "etc/conserver/conserver.cf"
    cf.parent.mkdir(parents=True, exist_ok=True)
    cf.write_text(text, encoding="utf-8")
    return cf


def _legacy_ports(settings, data):
    settings.ports_json.parent.mkdir(parents=True, exist_ok=True)
    settings.ports_json.write_text(json.dumps(data), encoding="utf-8")
    _conserver_cf(settings, LEGACY_CF)


def test_conserver_migrate_rewrites_keys_and_cf(helper, settings):
    _legacy_ports(settings, {"b1p05": {"label": "sw", "baud": 9600}})
    with mock.patch("subprocess.run", return_value=ok()) as run:
        out = helper.verb_conserver_migrate({})
    data = json.loads(settings.ports_json.read_text(encoding="utf-8"))
    assert data == {"serial5": {"label": "sw", "baud": 9600}}
    assert out == {"ports": 1, "logs": 0}
    cf = (settings.root / "etc/conserver/conserver.cf").read_text(encoding="utf-8")
    assert "console serial5" in cf and "b1p05 {" not in cf
    assert run.call_args.args[0] == ["systemctl", "restart", "conserver-server"]


def test_conserver_migrate_renames_logs(helper, settings):
    _legacy_ports(settings, {})
    d = settings.conserver_log_dir
    d.mkdir(parents=True, exist_ok=True)
    (d / "b2p01.log").write_text("a", encoding="utf-8")
    (d / "b2p01.log.1").write_text("b", encoding="utf-8")
    (d / "b1p02.log").write_text("old", encoding="utf-8")
    (d / "serial2.log").write_text("new", encoding="utf-8")
    with mock.patch("subprocess.run", return_value=ok()):
        out = helper.verb_conserver_migrate({})
    assert out["logs"] == 2
    assert (d / "serial17.log").read_text(encoding="utf-8") == "a"
    assert (d / "serial17.log.1").read_text(encoding="utf-8") == "b"
    assert not (d / "b2p01.log").exists()
    assert (d / "serial2.log").read_text(encoding="utf-8") == "new"
    assert (d / "b1p02.log").read_text(encoding="utf-8") == "old"


def test_conserver_migrate_second_run_refused(helper, settings):
    _legacy_ports(settings, {"b3p16": {"label": "x", "baud": 115200}})
    d = settings.conserver_log_dir
    d.mkdir(parents=True, exist_ok=True)
    (d / "b3p16.log").write_text("a", encoding="utf-8")
    with mock.patch("subprocess.run", return_value=ok()):
        first = helper.verb_conserver_migrate({})
        snap = (settings.ports_json.read_text(encoding="utf-8"),
                (settings.root / "etc/conserver/conserver.cf").read_text(encoding="utf-8"))
    with mock.patch("subprocess.run") as run, \
            pytest.raises(helper.HelperError):  # already migrated: refused, no restart
        helper.verb_conserver_migrate({})
    run.assert_not_called()
    assert first["logs"] == 1
    assert snap == (settings.ports_json.read_text(encoding="utf-8"),
                    (settings.root / "etc/conserver/conserver.cf").read_text(encoding="utf-8"))
    assert (d / "serial48.log").exists()


@pytest.mark.parametrize("cf", [None, "", "# console b1p05 {\n",
                                "console serial5 { include rs232; device /dev/rs232/b1p05; }\n"])
def test_conserver_migrate_refused_without_legacy_consoles(helper, settings, monkeypatch,
                                                           capsys, cf):
    """Only setup.sh's upgrade case: the web process cannot use it to restart conserver."""
    settings.ports_json.parent.mkdir(parents=True, exist_ok=True)
    settings.ports_json.write_text('{"serial5": {"label": "x", "baud": 9600}}', encoding="utf-8")
    if cf is not None:
        _conserver_cf(settings, cf)
    with mock.patch("subprocess.run") as run:
        assert run_main(helper, "conserver-migrate", {}, monkeypatch) == 1
    run.assert_not_called()
    err = capsys.readouterr().err
    assert len(err.strip().splitlines()) == 1 and "Traceback" not in err
    assert "nothing to migrate" in err
    assert settings.ports_json.read_text(encoding="utf-8") == \
        '{"serial5": {"label": "x", "baud": 9600}}'
    if cf is not None:
        assert (settings.root / "etc/conserver/conserver.cf").read_text(encoding="utf-8") == cf


@pytest.mark.parametrize("content", [b"{not json", b"[1, 2]", b"\xff\xfe"])
def test_conserver_migrate_bad_ports_json_one_line_error(helper, settings, monkeypatch,
                                                        capsys, content):
    _legacy_ports(settings, {})
    settings.ports_json.write_bytes(content)
    with mock.patch("subprocess.run") as run:
        assert run_main(helper, "conserver-migrate", {}, monkeypatch) == 1
    run.assert_not_called()
    err = capsys.readouterr().err
    assert len(err.strip().splitlines()) == 1 and "Traceback" not in err
    assert "port settings" in err
    assert settings.ports_json.read_bytes() == content
    assert (settings.root / "etc/conserver/conserver.cf").read_text(encoding="utf-8") == LEGACY_CF


def _setup_sh():
    return (Path(__file__).resolve().parents[2] / "setup.sh").read_text(encoding="utf-8")


def _migrate_block(setup):
    start = setup.index("# Older installs name consoles b1p05")
    end = setup.index("\nfi\n", start) + len("\nfi\n")
    return setup[start:end]


def test_setup_migrates_before_restarting_console_web():
    setup = _setup_sh()
    block = _migrate_block(setup)
    assert "conserver-migrate" in block and "exit 1" in block
    assert "re-run setup" in block
    assert setup.index(block) + len(block) < setup.index("systemctl restart console-web")
    assert setup.count("systemctl restart console-web") == 1


@pytest.mark.skipif(not shutil.which("sh"), reason="needs a POSIX sh")
@pytest.mark.parametrize("helper_exit, legacy, expect_exit, reason", [
    (1, True, 1, "cannot read the saved port settings (/etc/console-web/ports.json)"),
    (1, True, 1, "command failed: systemctl restart"),
    (1, True, 1, ""),
    (0, True, 0, ""),
    (1, False, 0, "")])
def test_setup_migrate_block_stops_on_failure(tmp_path, helper_exit, legacy, expect_exit, reason):
    """The block from setup.sh, run under set -eu with a fake helper and conserver.cf. On failure
    it shows the helper's own reason, not a guess about which file is wrong."""
    fake = tmp_path / "helper"
    say = f"echo '{reason}' >&2\n" if reason else ""
    fake.write_text(f"#!/bin/sh\ncat >/dev/null\n{say}"
                    f"echo '{{}}'\nexit {helper_exit}\n", encoding="utf-8", newline="\n")
    cf = tmp_path / "conserver.cf"
    cf.write_text(LEGACY_CF if legacy else "console serial5 { }\n", encoding="utf-8")
    (tmp_path / "ports.json").write_text("{}", encoding="utf-8")
    block = _migrate_block(_setup_sh())
    block = block.replace("/usr/local/sbin/console-web-helper", f"sh {fake.as_posix()}")
    block = block.replace("/etc/conserver/conserver.cf", cf.as_posix())
    script = f"set -eu\nETC={tmp_path.as_posix()}\n{block}echo REACHED-RESTART\n"
    r = subprocess.run(["sh", "-c", script], capture_output=True, text=True, timeout=30)
    assert r.returncode == expect_exit, r.stdout + r.stderr
    if expect_exit:
        assert "REACHED-RESTART" not in r.stdout
        out = r.stdout + r.stderr
        assert f"conserver-migrate failed: {reason or 'no reason given'}" in out
        assert "re-run setup" in out
        if "ports.json" not in reason:
            assert "ports.json" not in out  # never blame the port settings for another failure
    else:
        assert "REACHED-RESTART" in r.stdout


def _conserver_block(setup):
    start = setup.index('echo "== conserver"')
    end = setup.index("systemctl enable conserver-server", start)
    return setup[start:end]


@pytest.mark.skipif(not shutil.which("sh") or not shutil.which("install"),
                    reason="needs a POSIX sh and install")
@pytest.mark.parametrize("web_managed, legacy, renamed", [
    (False, True, True),    # installed before the web interface: logs renamed by setup here
    (False, False, False),  # already serialN
    (True, True, False),    # web-managed: conserver-migrate (the helper) renames them later
])
def test_setup_pre_web_install_renames_logs(tmp_path, web_managed, legacy, renamed):
    """The conserver section of setup.sh, under set -eu, against a temp conserver dir: an
    install from before the web interface gets its b1pNN logs renamed before conserver
    restarts with the serialN consoles."""
    etc = tmp_path / "etc"
    etc.mkdir()
    if web_managed:
        (etc / "ports.json").write_text("{}", encoding="utf-8")
    cfdir = tmp_path / "conserver"
    cfdir.mkdir()
    cf = cfdir / "conserver.cf"
    cf.write_text(LEGACY_CF if legacy else "console serial5 { }\n", encoding="utf-8")
    logs = tmp_path / "log"
    logs.mkdir()
    (logs / "b1p05.log").write_text("old", encoding="utf-8")
    pi = Path(__file__).resolve().parents[2]
    block = _conserver_block(_setup_sh())
    block = (block.replace("/etc/conserver", cfdir.as_posix())
                  .replace("/var/log/conserver", logs.as_posix())
                  .replace("python3 ", f'"{Path(sys.executable).as_posix()}" '))
    script = (f"set -eu\nETC={etc.as_posix()}\nHERE={pi.as_posix()}\n"
              f"WEB={(pi / 'web').as_posix()}\n{block}echo REACHED-RESTART\n")
    r = subprocess.run(["sh", "-c", script], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "REACHED-RESTART" in r.stdout
    assert (logs / "serial5.log").exists() == renamed
    assert (logs / "b1p05.log").exists() == (not renamed)
    if not web_managed:
        assert "console serial5" in cf.read_text(encoding="utf-8")  # the shipped serialN file


def test_setup_regenerates_missing_host_public_key():
    setup = _setup_sh()
    regen = setup.index("ssh-keygen -y -f $ETC/ssh_host_ed25519_key > $ETC/ssh_host_ed25519_key.pub")
    assert setup.index("ssh-keygen -q -t ed25519") < regen
    assert regen < setup.index("chown root:root $ETC/ssh_host_ed25519_key.pub")
    assert regen < setup.index("ssh-keygen -lf $ETC/ssh_host_ed25519_key.pub")
    line = setup[setup.rindex("\n", 0, regen) + 1:setup.index("\n", regen)]
    assert line.startswith("[ -e $ETC/ssh_host_ed25519_key.pub ] ||")


def ldap_payload(**kw):
    cfg = {"enabled": True, "uris": ["ldaps://dc1.example.com"], "security": "ldaps", "verify_cert": True,
           "ca_file": None, "bind_dn": "cn=svc,dc=example,dc=com", "base_dn": "dc=example,dc=com",
           "profile": "ad", "user_attr": "sAMAccountName", "group_mode": "memberof",
           "group_viewer": "cn=v", "group_operator": "cn=o", "group_admin": "cn=a"}
    cfg.update(kw)
    return cfg


def test_ldap_config_writes_json_and_secret(helper, settings):
    helper.verb_ldap_config({"config": ldap_payload(), "secret": "s3cret"})
    assert settings.ldap_secret.read_text(encoding="utf-8") == "s3cret"
    data = json.loads(settings.ldap_json.read_text(encoding="utf-8"))
    assert data["uris"] == ["ldaps://dc1.example.com"] and data["ca_file"] is None
    helper.verb_ldap_config({"config": ldap_payload(enabled=False)})  # no secret: kept
    assert settings.ldap_secret.read_text(encoding="utf-8") == "s3cret"
    if POSIX:
        assert oct(settings.ldap_secret.stat().st_mode & 0o777) == "0o640"


def test_ldap_config_ca_file(helper, settings):
    pem = "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"
    helper.verb_ldap_config({"config": ldap_payload(ca_file=pem)})
    assert settings.ldap_ca.read_text(encoding="utf-8") == pem
    assert json.loads(settings.ldap_json.read_text(encoding="utf-8"))["ca_file"] == str(settings.ldap_ca)
    helper.verb_ldap_config({"config": ldap_payload(ca_file=None)})
    assert not settings.ldap_ca.exists()


def _no_ca(**kw):
    cfg = ldap_payload(**kw)
    cfg.pop("ca_file", None)
    return cfg


def test_ldap_config_ca_absent_keeps_existing(helper, settings):
    pem = "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"
    helper.verb_ldap_config({"config": ldap_payload(ca_file=pem)})
    helper.verb_ldap_config({"config": _no_ca(enabled=False)})
    assert settings.ldap_ca.read_text(encoding="utf-8") == pem
    assert json.loads(settings.ldap_json.read_text(encoding="utf-8"))["ca_file"] == str(settings.ldap_ca)


def test_ldap_config_ca_absent_without_existing(helper, settings):
    helper.verb_ldap_config({"config": _no_ca()})
    assert not settings.ldap_ca.exists()
    assert json.loads(settings.ldap_json.read_text(encoding="utf-8"))["ca_file"] is None


def test_ldap_config_ca_null_removes_and_pem_replaces(helper, settings):
    old = "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"
    new = "-----BEGIN CERTIFICATE-----\nBBBB\n-----END CERTIFICATE-----\n"
    helper.verb_ldap_config({"config": ldap_payload(ca_file=old)})
    helper.verb_ldap_config({"config": ldap_payload(ca_file=new)})
    assert settings.ldap_ca.read_text(encoding="utf-8") == new
    helper.verb_ldap_config({"config": ldap_payload(ca_file=None)})
    assert not settings.ldap_ca.exists()
    assert json.loads(settings.ldap_json.read_text(encoding="utf-8"))["ca_file"] is None


@pytest.mark.parametrize("bad", [
    {"uris": ["http://x"]}, {"uris": ["ldaps://a"] * 5}, {"uris": []}, {"uris": ["ldaps://a b"]},
    {"security": "plain"}, {"verify_cert": "yes"}, {"profile": "x"}, {"group_mode": "x"},
    {"user_attr": "1abc"}, {"user_attr": "a b"}, {"user_attr": "a" * 65}, {"bind_dn": "a\nb"},
    {"base_dn": "x" * 513}, {"group_admin": "a\0b"}, {"enabled": 1}, {"ca_file": "junk"}, {"extra": 1},
])
def test_ldap_config_rejects(helper, settings, bad):
    with pytest.raises(ValueError):
        helper.verb_ldap_config({"config": ldap_payload(**bad), "secret": "x"})
    assert not settings.ldap_json.exists() and not settings.ldap_secret.exists()


def test_ldap_config_secret_rules(helper):
    for bad in ["x" * 257, "a\0b", "a\rb"]:
        with pytest.raises(ValueError):
            helper.verb_ldap_config({"config": ldap_payload(), "secret": bad})


def snmp_base(**kw):
    base = dict(enabled=True, v2c_enabled=True, v3_enabled=True, sys_name="c", location="L", contact="ops",
                sources=["10.0.0.0/24"], v3_user="mon", community="first-comm1",
                v3_auth_pass="authpass123", v3_priv_pass="privpass123")
    base.update(kw)
    return base


def test_snmp_apply_keeps_stored_secrets(helper, settings):
    with mock.patch("subprocess.run", return_value=ok()) as run:
        helper.verb_snmp_apply(snmp_base())
        helper.verb_snmp_apply(snmp_base(community="", v3_auth_pass="", v3_priv_pass=""))
    stored = json.loads((settings.etc_dir / "snmp.secret").read_text(encoding="utf-8"))
    assert stored["community"] == "first-comm1" and stored["v3_auth_pass"] == "authpass123"
    conf = settings.snmp_conf.read_text(encoding="utf-8")
    assert "rocommunity first-comm1 10.0.0.0/24" in conf and "authpass123" in conf
    assert "public" not in conf
    pub = json.loads(settings.snmp_json.read_text(encoding="utf-8"))
    assert pub["sources"] == ["10.0.0.0/24"] and "community" not in pub and "authpass123" not in json.dumps(pub)
    assert ["systemctl", "restart", "snmpd"] in [c.args[0] for c in run.call_args_list]


def test_snmp_apply_backs_up_original_once_and_removes_dropin(helper, settings):
    settings.snmp_conf.parent.mkdir(parents=True)
    settings.snmp_conf.write_text("rocommunity public default -V systemonly\n", encoding="utf-8")
    settings.snmp_dropin.parent.mkdir()
    settings.snmp_dropin.write_text("old", encoding="utf-8")
    with mock.patch("subprocess.run", return_value=ok()):
        helper.verb_snmp_apply(snmp_base())
        helper.verb_snmp_apply(snmp_base())
    dist = settings.snmp_conf.with_name("snmpd.conf.dist")
    assert "public" in dist.read_text(encoding="utf-8")
    assert "public" not in settings.snmp_conf.read_text(encoding="utf-8")
    assert not settings.snmp_dropin.exists()


def test_snmp_v2c_can_be_disabled(helper, settings):
    with mock.patch("subprocess.run", return_value=ok()):
        helper.verb_snmp_apply(snmp_base())
        helper.verb_snmp_apply(snmp_base(v2c_enabled=False, community="", sources=[]))
    stored = json.loads((settings.etc_dir / "snmp.secret").read_text(encoding="utf-8"))
    assert stored["community"] == ""
    conf = settings.snmp_conf.read_text(encoding="utf-8")
    assert "rocommunity" not in conf and "rouser mon authPriv" in conf
    with mock.patch("subprocess.run", return_value=ok()):
        with pytest.raises(ValueError):
            helper.verb_snmp_apply(snmp_base(sources=[]))
        with pytest.raises(ValueError):
            helper.verb_snmp_apply(snmp_base(v2c_enabled=False, v3_enabled=False))


def test_snmp_v3_change_cleans_usm_user(helper, settings):
    state = settings.snmp_usm_state
    state.parent.mkdir(parents=True)
    hexname = "0x" + b"mon".hex()
    state.write_text(
        f"engineBoots 3\nusmUser 1 3 0x80001f88 {hexname} {hexname} NULL .1.3.6 0xaa .1.3.6 0xbb 0x\n"
        "usmUser 1 3 0x80001f88 other other NULL .1.3.6 0xaa .1.3.6 0xbb 0x\n"
        'usmUser 1 3 0x80001f88 "newu" "newu" NULL .1.3.6 0xaa .1.3.6 0xbb 0x\n', encoding="utf-8")
    secret = settings.etc_dir / "snmp.secret"
    secret.write_text(json.dumps({"community": "", "v3_user": "mon", "v3_auth_pass": "authpass123",
                                  "v3_priv_pass": "privpass123"}), encoding="utf-8")
    with mock.patch("subprocess.run", return_value=ok()) as run:
        helper.verb_snmp_apply(snmp_base(v2c_enabled=False, v3_user="newu", v3_auth_pass="otherpass99",
                                         v3_priv_pass="", community=""))
    text = state.read_text(encoding="utf-8")
    assert "engineBoots 3" in text and " other other " in text
    assert hexname not in text and '"newu"' not in text
    cmds = [c.args[0] for c in run.call_args_list]
    assert cmds[0] == ["systemctl", "stop", "snmpd"]
    assert cmds[-1] == ["systemctl", "restart", "snmpd"]


def test_strip_usm_users_matches_forms(helper):
    text = "usmUser 1 3 0x01 0x6D6F6E 0x6D6F6E x\nusmUser 1 3 0x01 mon mon x\nkeep me\n"
    assert helper.strip_usm_users(text, {"mon"}) == "keep me\n"


def test_write_atomic_uses_nofollow_and_fd_ops(helper, settings, monkeypatch):
    calls = {"flags": [], "fchmod": [], "fchown": []}
    real_open = os.open
    monkeypatch.setattr(os, "O_NOFOLLOW", 0x20000, raising=False)

    def fake_open(path, flags, *a, **kw):
        calls["flags"].append(flags)
        return real_open(path, flags & ~0x20000, *a, **kw)
    monkeypatch.setattr(os, "open", fake_open)
    monkeypatch.setattr(os, "fchmod", lambda fd, m: calls["fchmod"].append(m), raising=False)
    monkeypatch.setattr(os, "fchown", lambda fd, u, g: calls["fchown"].append((u, g)), raising=False)
    monkeypatch.setattr(os, "geteuid", lambda: 0, raising=False)
    monkeypatch.setattr(helper, "_group_gid", lambda g: 1234)
    helper.write_atomic(settings.etc_dir / "x.txt", "hi", 0o640, "consoleweb")
    assert calls["flags"][0] & 0x20000 and calls["flags"][0] & os.O_EXCL
    assert calls["fchmod"] == [0o640] and calls["fchown"] == [(0, 1234)]
    assert (settings.etc_dir / "x.txt").read_text(encoding="utf-8") == "hi"
    assert not [f for f in settings.etc_dir.iterdir() if f.name.endswith(".tmp")]


def test_write_atomic_refuses_symlink_target(helper, settings, monkeypatch):
    target = settings.etc_dir / "link"
    target.write_text("x", encoding="utf-8")
    monkeypatch.setattr(os.path, "islink", lambda p: Path(p).name == "link")
    with pytest.raises(helper.HelperError):
        helper.write_atomic(target, "evil", 0o600)
    assert target.read_text(encoding="utf-8") == "x"


def test_load_json_ignores_symlink(helper, settings, monkeypatch):
    f = settings.etc_dir / "j.json"
    f.write_text('{"a": 1}', encoding="utf-8")
    assert helper._load_json(f) == {"a": 1}
    monkeypatch.setattr(os.path, "islink", lambda p: True)
    assert helper._load_json(f) == {}


def test_root_ignores_env_root(helper, settings, monkeypatch):
    assert helper._settings().root == settings.root
    monkeypatch.setattr(os, "geteuid", lambda: 0, raising=False)
    assert helper._settings().root == Path("/")


def test_error_after_change_is_exit_1(helper, settings, monkeypatch, capsys):
    def boom(p):
        helper.write_atomic(settings.etc_dir / "a", "x", 0o600)
        raise TypeError("oops")
    monkeypatch.setitem(helper.VERBS, "net-status", boom)
    assert run_main(helper, "net-status", {}, monkeypatch) == 1
    monkeypatch.setitem(helper.VERBS, "net-status", lambda p: p["missing"])
    assert run_main(helper, "net-status", {}, monkeypatch) == 2


def test_deeply_nested_payload_exit_2(helper, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("[" * 100000))
    assert helper.main(["h", "set-hostname"]) == 2


def test_cert_install_rejects_encrypted_key(helper):
    cert = "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"
    for key in ["-----BEGIN ENCRYPTED PRIVATE KEY-----\nB\n-----END ENCRYPTED PRIVATE KEY-----\n",
                "-----BEGIN RSA PRIVATE KEY-----\nProc-Type: 4,ENCRYPTED\nB\n-----END RSA PRIVATE KEY-----\n"]:
        with mock.patch("subprocess.run") as run:
            with pytest.raises(ValueError, match="encrypted"):
                helper.verb_cert_install({"cert_pem": cert, "key_pem": key})
        run.assert_not_called()


def nm_run(fail_on=None):
    calls = []

    def fake(argv, **kw):
        calls.append(argv)
        if fail_on and fail_on in argv:
            raise subprocess.CalledProcessError(1, argv)
        if "GetDeviceByIpIface" in argv:
            return ok('o "/org/freedesktop/NetworkManager/Devices/2"\n')
        if "CheckpointCreate" in argv:
            return ok('o "/org/freedesktop/NetworkManager/Checkpoint/7"\n')
        return ok()
    return fake, calls


MANUAL = {"method": "manual", "address": "10.0.0.5/24", "gateway": "10.0.0.1", "dns": ["1.1.1.1"]}
CP7 = "/org/freedesktop/NetworkManager/Checkpoint/7"


def nm_mods(calls):
    return [c for c in calls if c[:3] == ["nmcli", "con", "mod"]]


def apply_manual(helper, rollback=90):
    fake, calls = nm_run()
    with mock.patch("subprocess.run", side_effect=fake), \
            mock.patch("subprocess.Popen") as popen, mock.patch.object(helper, "generate_cert") as gen:
        out = helper.verb_net_apply({**MANUAL, "rollback": rollback})
    return out, calls, popen, gen


def test_net_apply_manual(helper, settings):
    out, calls, popen, gen = apply_manual(helper)
    assert out["checkpoint"] == CP7
    assert isinstance(out["expires"], int)
    cp = next(c for c in calls if "CheckpointCreate" in c)
    assert cp[-5:] == ["aouu", "1", "/org/freedesktop/NetworkManager/Devices/2", "90", "0"] or \
        cp[-6:] == ["CheckpointCreate", "aouu", "1", "/org/freedesktop/NetworkManager/Devices/2", "90", "0"]
    mod = next(c for c in calls if c[:2] == ["nmcli", "con"] and "mod" in c)
    assert "10.0.0.5/24" in mod and "manual" in mod and "Wired connection 1" in mod
    assert popen.call_args.args[0][:4] == ["nmcli", "con", "up", "Wired connection 1"]
    assert popen.call_args.kwargs["start_new_session"] is True
    # the checkpoint is taken before the change
    assert calls.index(cp) < calls.index(mod)


def test_net_apply_changes_memory_only(helper, settings):
    """I1: the profile on disk stays as it was until confirm; a reboot comes back on it."""
    out, calls, popen, gen = apply_manual(helper)
    mods = nm_mods(calls)
    assert len(mods) == 1 and mods[0][:5] == ["nmcli", "con", "mod", "--temporary", "Wired connection 1"]
    gen.assert_not_called()  # the certificate changes only on confirm
    pending = json.loads(helper._net_pending(settings).read_text(encoding="utf-8"))
    assert pending["checkpoint"] == CP7 and pending["change"]["address"] == "10.0.0.5/24"
    if POSIX:
        assert oct(helper._net_pending(settings).stat().st_mode & 0o777) == "0o600"


def test_net_apply_rolls_back_on_failure(helper, settings):
    fake, calls = nm_run(fail_on="mod")
    with mock.patch("subprocess.run", side_effect=fake), \
            mock.patch("subprocess.Popen"), mock.patch.object(helper, "generate_cert") as gen:
        with pytest.raises(helper.HelperError):
            helper.verb_net_apply({"method": "dhcp", "rollback": 120})
    assert any("CheckpointRollback" in c for c in calls)
    assert not helper._net_pending(settings).exists()
    gen.assert_not_called()


def test_net_apply_rejects_bad_busctl_output(helper, settings):
    def fake(argv, **kw):
        return ok("o \"/evil\"\n")
    with mock.patch("subprocess.run", side_effect=fake), mock.patch("subprocess.Popen") as popen, \
            mock.patch.object(helper, "generate_cert"):
        with pytest.raises(helper.HelperError):
            helper.verb_net_apply({"method": "dhcp", "rollback": 120})
    popen.assert_not_called()


def test_net_confirm_persists_exactly_what_was_applied(helper, settings):
    _, apply_calls, _, _ = apply_manual(helper)
    applied = nm_mods(apply_calls)[0]
    fake, calls = nm_run()
    with mock.patch("subprocess.run", side_effect=fake), mock.patch.object(helper, "generate_cert") as gen:
        out = helper.verb_net_confirm({"checkpoint": CP7})
    destroy = next(c for c in calls if "CheckpointDestroy" in c)
    mods = nm_mods(calls)
    assert len(mods) == 1 and "--temporary" not in mods[0]
    assert mods[0] == [x for x in applied if x != "--temporary"]
    assert calls.index(destroy) < calls.index(mods[0])  # disk only after the checkpoint is gone
    assert not helper._net_pending(settings).exists()
    gen.assert_called_once()
    assert [str(i) for i in gen.call_args.args[1]] == ["10.0.0.5"]
    assert out == {"restart_needed": True}


def test_net_confirm_dhcp_persists_auto(helper, settings):
    fake, calls = nm_run()
    with mock.patch("subprocess.run", side_effect=fake), mock.patch("subprocess.Popen"), \
            mock.patch.object(helper, "generate_cert"):
        helper.verb_net_apply({"method": "dhcp", "rollback": 120})
        helper.verb_net_confirm({"checkpoint": CP7})
    mods = nm_mods(calls)
    assert mods[0][3] == "--temporary" and mods[1][3] == "Wired connection 1"
    assert mods[1][4:] == ["ipv4.method", "auto", "ipv4.addresses", "", "ipv4.gateway", "", "ipv4.dns", ""]


def test_net_confirm_keeps_uploaded_cert(helper, settings):
    apply_manual(helper)
    (settings.etc_dir / "cert.uploaded").write_text("", encoding="utf-8")
    fake, calls = nm_run()
    with mock.patch("subprocess.run", side_effect=fake), mock.patch.object(helper, "generate_cert") as gen:
        out = helper.verb_net_confirm({"checkpoint": CP7})
    gen.assert_not_called()
    assert out == {"restart_needed": False}


def test_net_confirm_cert_failure_still_confirms(helper, settings):
    apply_manual(helper)
    fake, calls = nm_run()
    with mock.patch("subprocess.run", side_effect=fake), \
            mock.patch.object(helper, "generate_cert", side_effect=helper.HelperError("openssl")):
        out = helper.verb_net_confirm({"checkpoint": CP7})
    assert out == {"restart_needed": False, "cert_error": "openssl"} and len(nm_mods(calls)) == 1


def test_net_confirm_cert_oserror_after_save_reports_saved(helper, settings):
    apply_manual(helper)
    fake, calls = nm_run()
    with mock.patch("subprocess.run", side_effect=fake), \
            mock.patch.object(helper, "generate_cert", side_effect=OSError("disk full")):
        out = helper.verb_net_confirm({"checkpoint": CP7})
    assert out == {"restart_needed": False, "cert_error": "disk full"}
    assert len(nm_mods(calls)) == 1 and not any("CheckpointRollback" in c for c in calls)
    assert not helper._net_pending(settings).exists()


def test_net_confirm_save_failure_reports_state_live(helper, settings):
    apply_manual(helper)
    fake, calls = nm_run(fail_on="mod")
    with mock.patch("subprocess.run", side_effect=fake), mock.patch.object(helper, "generate_cert"):
        with pytest.raises(helper.HelperError, match="^state=live:"):
            helper.verb_net_confirm({"checkpoint": CP7})
    assert any("CheckpointDestroy" in c for c in calls)


def test_net_confirm_expired_leaves_disk_untouched(helper, settings):
    """CheckpointDestroy fails once NM has rolled back: nothing is written to the profile."""
    apply_manual(helper)
    fake, calls = nm_run(fail_on="CheckpointDestroy")
    with mock.patch("subprocess.run", side_effect=fake), mock.patch.object(helper, "generate_cert") as gen:
        with pytest.raises(helper.HelperError, match="^state=gone:"):
            helper.verb_net_confirm({"checkpoint": CP7})
    assert not nm_mods(calls)
    gen.assert_not_called()
    assert not settings.cert_file.exists()


def test_net_confirm_unknown_checkpoint_changes_nothing(helper, settings):
    apply_manual(helper)
    with mock.patch("subprocess.run", return_value=ok()) as run:
        with pytest.raises(helper.HelperError):
            helper.verb_net_confirm({"checkpoint": "/org/freedesktop/NetworkManager/Checkpoint/8"})
    run.assert_not_called()
    helper._net_pending(settings).unlink()
    with mock.patch("subprocess.run", return_value=ok()) as run:
        with pytest.raises(helper.HelperError):
            helper.verb_net_confirm({"checkpoint": CP7})
    run.assert_not_called()


def test_net_confirm_retry_after_save_failure(helper, settings):
    """Checkpoint destroyed but the disk write failed: a retry saves without a second destroy."""
    apply_manual(helper)
    fake, calls = nm_run(fail_on="mod")
    with mock.patch("subprocess.run", side_effect=fake), mock.patch.object(helper, "generate_cert"):
        with pytest.raises(helper.HelperError):
            helper.verb_net_confirm({"checkpoint": CP7})
    assert any("CheckpointDestroy" in c for c in calls)
    fake, calls = nm_run()
    with mock.patch("subprocess.run", side_effect=fake), mock.patch.object(helper, "generate_cert"):
        assert helper.verb_net_confirm({"checkpoint": CP7}) == {"restart_needed": True}
    assert not any("CheckpointDestroy" in c for c in calls) and len(nm_mods(calls)) == 1


def test_net_confirm(helper, settings):
    with pytest.raises(ValueError):
        helper.verb_net_confirm({"checkpoint": "/org/freedesktop/NetworkManager/Checkpoint/7x"})


def test_web_restart_is_delayed_and_detached(helper, monkeypatch):
    with mock.patch("subprocess.run", return_value=ok()) as run:
        assert run_main(helper, "web-restart", {}, monkeypatch) == 0
    argv = run.call_args.args[0]
    assert argv[0] == "systemd-run" and any(a.startswith("--on-active=") for a in argv)
    assert argv[-3:] == ["/usr/bin/systemctl", "restart", "console-web.service"]
    with mock.patch("subprocess.run") as run:
        assert run_main(helper, "web-restart", {"unit": "ssh"}, monkeypatch) == 2
    run.assert_not_called()


def test_net_status(helper):
    out_dev = ("GENERAL.HWADDR:DC\\:A6\\:32\\:00\\:11\\:22\nIP4.ADDRESS[1]:10.0.0.5/24\n"
               "IP4.GATEWAY:10.0.0.1\nIP4.DNS[1]:1.1.1.1\n")

    def fake(argv, **kw):
        return ok("manual\n") if "ipv4.method" in argv else ok(out_dev)
    with mock.patch("subprocess.run", side_effect=fake):
        st = helper.verb_net_status({})
    assert st["method"] == "manual" and st["address"] == "10.0.0.5/24"
    assert st["gateway"] == "10.0.0.1" and st["dns"] == ["1.1.1.1"]
    assert st["mac"] == "dc:a6:32:00:11:22"


def test_cert_install_validates(helper, settings):
    for bad in [{"cert_pem": "x", "key_pem": "y"},
                {"cert_pem": "-----BEGIN CERTIFICATE-----\nA\n-----END CERTIFICATE-----\n" + "A" * 70000,
                 "key_pem": "-----BEGIN PRIVATE KEY-----\nA\n-----END PRIVATE KEY-----\n"}]:
        with mock.patch("subprocess.run") as run:
            with pytest.raises(ValueError):
                helper.verb_cert_install(bad)
        run.assert_not_called()


def test_cert_install_ok_and_mismatch(helper, settings):
    cert = "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"
    key = "-----BEGIN PRIVATE KEY-----\nBBBB\n-----END PRIVATE KEY-----\n"
    with mock.patch("subprocess.run", return_value=ok("PUB\n")) as run:
        out = helper.verb_cert_install({"cert_pem": cert, "key_pem": key})
    assert out == {"restart_needed": True}
    assert ["openssl", "pkey", "-pubout", "-passin", "pass:"] in [c.args[0] for c in run.call_args_list]
    assert settings.cert_file.read_text(encoding="utf-8") == cert
    assert (settings.etc_dir / "cert.uploaded").exists()
    other = [ok("PUB1\n"), ok("PUB2\n")]
    with mock.patch("subprocess.run", side_effect=other):
        with pytest.raises(ValueError):
            helper.verb_cert_install({"cert_pem": cert, "key_pem": key})


def test_cert_selfsigned(helper, settings):
    (settings.etc_dir / "cert.uploaded").write_text("", encoding="utf-8")
    seen = []

    def fake(argv, **kw):
        seen.append(argv)
        if argv[0] == "openssl":
            out = Path(argv[argv.index("-out") + 1])
            out.write_text("CERT", encoding="utf-8")
            Path(argv[argv.index("-keyout") + 1]).write_text("KEY", encoding="utf-8")
        if argv[0] == "nmcli":
            return ok("IP4.ADDRESS[1]:10.0.0.5/24\n")
        return ok()
    with mock.patch("subprocess.run", side_effect=fake), mock.patch("socket.gethostname", return_value="pi1"):
        out = helper.verb_cert_selfsigned({})
    ossl = next(a for a in seen if a[0] == "openssl")
    san = ossl[ossl.index("-addext") + 1]
    assert san == "subjectAltName=DNS:pi1,DNS:pi1.local,IP:10.0.0.5"
    assert out == {"restart_needed": True}
    assert settings.cert_file.read_text(encoding="utf-8") == "CERT"
    assert not (settings.etc_dir / "cert.uploaded").exists()


def test_snmp_json_carries_set_flags_not_values(helper, settings):
    with mock.patch("subprocess.run", return_value=ok()):
        helper.verb_snmp_apply(snmp_base())
        helper.verb_snmp_apply(snmp_base(v3_enabled=False, v3_user="", v3_auth_pass="", v3_priv_pass=""))
    pub = json.loads(settings.snmp_json.read_text(encoding="utf-8"))
    assert pub["community_set"] is True and pub["v3_auth_set"] is False and pub["v3_priv_set"] is False
    text = json.dumps(pub)
    assert "first-comm1" not in text and "authpass123" not in text


def test_snmp_failed_write_after_stop_restarts_snmpd(helper, settings):
    settings.etc_dir.joinpath("snmp.secret").write_text(json.dumps(
        {"community": "", "v3_user": "mon", "v3_auth_pass": "authpass123", "v3_priv_pass": "privpass123"}),
        encoding="utf-8")
    real = helper.write_atomic

    def failing(path, *a, **kw):
        if Path(path) == settings.snmp_conf:
            raise helper.HelperError("disk full")
        return real(path, *a, **kw)

    with mock.patch("subprocess.run", return_value=ok()) as run, \
            mock.patch.object(helper, "write_atomic", side_effect=failing):
        with pytest.raises(helper.HelperError):
            helper.verb_snmp_apply(snmp_base(v2c_enabled=False, v3_user="newu", v3_auth_pass="otherpass99",
                                             v3_priv_pass="", community=""))
    cmds = [c.args[0] for c in run.call_args_list]
    assert cmds[0] == ["systemctl", "stop", "snmpd"]
    assert cmds[-1] == ["systemctl", "restart", "snmpd"]
    # secrets file is written last, so it still holds the old values
    stored = json.loads((settings.etc_dir / "snmp.secret").read_text(encoding="utf-8"))
    assert stored["v3_user"] == "mon"


def test_snmp_failed_conf_write_leaves_snmp_json_untouched(helper, settings):
    real = helper.write_atomic

    def failing(path, *a, **kw):
        if Path(path) == settings.snmp_conf:
            raise helper.HelperError("disk full")
        return real(path, *a, **kw)

    with mock.patch("subprocess.run", return_value=ok()), \
            mock.patch.object(helper, "write_atomic", side_effect=failing):
        with pytest.raises(helper.HelperError):
            helper.verb_snmp_apply(snmp_base())
    assert not settings.snmp_json.exists() and not settings.snmp_secret.exists()


# ---- LLDP ----

LLDP_DESC = "TKOC Computer And Design CON0132 console server"


@pytest.fixture
def two_boards(settings):
    d = settings.root / "dev/rs232"
    d.mkdir(parents=True)
    for name in ("b1p01", "b1p16", "b2p01"):
        (d / name).write_text("", encoding="utf-8")


def test_lldp_apply_writes_files_and_enables(helper, settings, two_boards, monkeypatch):
    with mock.patch("subprocess.run", return_value=ok()) as run:
        assert run_main(helper, "lldp-apply", {"enabled": True}, monkeypatch) == 0
    assert json.loads(settings.lldp_json.read_text(encoding="utf-8")) == {"enabled": True}
    assert settings.lldp_conf == settings.root / "etc/lldpd.d/console-web.conf"
    conf = settings.lldp_conf.read_text(encoding="utf-8")
    assert "configure system interface pattern eth0\n" in conf
    assert f'configure system description "{LLDP_DESC}"\n' in conf  # no override: automatic
    assert 'configure inventory model "CON0132"\n' in conf
    assert [c.args[0] for c in run.call_args_list] == [["systemctl", "enable", "lldpd"],
                                                       ["systemctl", "restart", "lldpd"]]
    if POSIX:
        assert oct(settings.lldp_json.stat().st_mode & 0o777) == "0o640"
        assert oct(settings.lldp_conf.stat().st_mode & 0o777) == "0o644"


def test_lldp_apply_returns_ok(helper, settings):
    with mock.patch("subprocess.run", return_value=ok()):
        assert helper.verb_lldp_apply({"enabled": True}) == {"ok": True}


def test_lldp_apply_disable_stops(helper, settings):
    with mock.patch("subprocess.run", return_value=ok()) as run:
        helper.verb_lldp_apply({"enabled": False})
    assert [c.args[0] for c in run.call_args_list] == [["systemctl", "disable", "--now", "lldpd"]]
    assert json.loads(settings.lldp_json.read_text(encoding="utf-8")) == {"enabled": False}


@pytest.mark.parametrize("payload", [
    {"enabled": True, "description": 'evil"\nconfigure system hostname x'},
    {"enabled": "yes"},
    {"enabled": 1},
    {"enabled": True, "iface": "wlan0"},
    {},
])
def test_lldp_apply_rejects_bad_description(helper, settings, monkeypatch, payload):
    with mock.patch("subprocess.run") as run:
        assert run_main(helper, "lldp-apply", payload, monkeypatch) == 2
    run.assert_not_called()
    assert not settings.lldp_json.exists() and not settings.lldp_conf.exists()


def test_snmp_and_lldp_share_the_device_description(helper, settings):
    with mock.patch("subprocess.run", return_value=ok()):
        helper.verb_lldp_apply({"enabled": True})
    with mock.patch("subprocess.run", return_value=ok()) as run:
        helper.verb_snmp_apply(snmp_base(sys_descr="Rack 7 console"))
    assert "sysDescr Rack 7 console\n" in settings.snmp_conf.read_text(encoding="utf-8")
    assert json.loads(settings.snmp_json.read_text(encoding="utf-8"))["sys_descr"] == "Rack 7 console"
    assert 'configure system description "Rack 7 console"\n' in \
        settings.lldp_conf.read_text(encoding="utf-8")
    cmds = [c.args[0] for c in run.call_args_list]
    assert cmds[-1] == ["systemctl", "restart", "lldpd"]
    assert cmds.index(["systemctl", "restart", "snmpd"]) < cmds.index(["systemctl", "restart", "lldpd"])
    # lldp-apply later keeps the description saved under SNMP
    with mock.patch("subprocess.run", return_value=ok()):
        helper.verb_lldp_apply({"enabled": True})
    assert 'configure system description "Rack 7 console"\n' in \
        settings.lldp_conf.read_text(encoding="utf-8")


def test_snmp_apply_leaves_disabled_lldpd_stopped(helper, settings):
    with mock.patch("subprocess.run", return_value=ok()):
        helper.verb_lldp_apply({"enabled": False})
    with mock.patch("subprocess.run", return_value=ok()) as run:
        helper.verb_snmp_apply(snmp_base(enabled=False, sys_descr="Rack 7 console"))
    assert not any("lldpd" in c.args[0] for c in run.call_args_list)
    assert 'description "Rack 7 console"' in settings.lldp_conf.read_text(encoding="utf-8")


def test_snmp_apply_default_and_bad_sys_descr(helper, settings, two_boards, monkeypatch):
    with mock.patch("subprocess.run", return_value=ok()):
        helper.verb_snmp_apply(snmp_base())
    assert f"sysDescr {LLDP_DESC}\n" in settings.snmp_conf.read_text(encoding="utf-8")
    assert json.loads(settings.snmp_json.read_text(encoding="utf-8"))["sys_descr"] == ""
    before = settings.snmp_conf.read_text(encoding="utf-8")
    for bad in ('x"\nrocommunity public', "a;b", "x" * 65, 7):
        with mock.patch("subprocess.run") as run:
            assert run_main(helper, "snmp-apply", snmp_base(sys_descr=bad), monkeypatch) == 2
        run.assert_not_called()
    assert settings.snmp_conf.read_text(encoding="utf-8") == before


def _snmp_files(settings):
    return settings.snmp_conf.read_text(encoding="utf-8"), settings.lldp_conf.read_text(encoding="utf-8")


def test_identity_refresh_restarts_only_on_change(helper, settings, monkeypatch):
    with mock.patch("subprocess.run", return_value=ok()):
        helper.verb_lldp_apply({"enabled": True})
        helper.verb_snmp_apply(snmp_base())  # managed snmpd.conf, community stored
    snmp0, lldp0 = _snmp_files(settings)
    assert "sysDescr TKOC Computer And Design console server\n" in snmp0  # 0 boards
    with mock.patch("subprocess.run", return_value=ok()) as run:
        assert run_main(helper, "identity-refresh", {}, monkeypatch) == 0
    run.assert_not_called()
    assert _snmp_files(settings) == (snmp0, lldp0)
    d = settings.root / "dev/rs232"
    d.mkdir(parents=True)
    for b in (1, 2, 3):
        (d / f"b{b}p01").write_text("", encoding="utf-8")
    with mock.patch("subprocess.run", return_value=ok()) as run:
        assert helper.verb_identity_refresh({}) == {"snmpd": True, "lldpd": True}
    assert [c.args[0] for c in run.call_args_list] == [["systemctl", "try-restart", "snmpd"],
                                                       ["systemctl", "try-restart", "lldpd"]]
    snmp1, lldp1 = _snmp_files(settings)
    assert "sysDescr TKOC Computer And Design CON0148 console server\n" in snmp1
    assert 'description "TKOC Computer And Design CON0148 console server"' in lldp1
    assert 'inventory model "CON0148"' in lldp1
    # everything else in snmpd.conf is rebuilt from the stored settings, secrets included
    assert snmp1.replace("CON0148 ", "") == snmp0
    assert "rocommunity first-comm1 10.0.0.0/24" in snmp1 and 'createUser mon SHA "authpass123"' in snmp1


def test_identity_refresh_override_wins_and_payload_must_be_empty(helper, settings, monkeypatch):
    with mock.patch("subprocess.run", return_value=ok()):
        helper.verb_lldp_apply({"enabled": True})
        helper.verb_snmp_apply(snmp_base(sys_descr="Rack 7 console"))
    d = settings.root / "dev/rs232"
    d.mkdir(parents=True)
    (d / "b1p01").write_text("", encoding="utf-8")
    with mock.patch("subprocess.run", return_value=ok()) as run:
        assert helper.verb_identity_refresh({}) == {"snmpd": False, "lldpd": True}
    assert [c.args[0] for c in run.call_args_list] == [["systemctl", "try-restart", "lldpd"]]
    assert "sysDescr Rack 7 console\n" in settings.snmp_conf.read_text(encoding="utf-8")
    with mock.patch("subprocess.run") as run:
        assert run_main(helper, "identity-refresh", {"x": 1}, monkeypatch) == 2
    run.assert_not_called()


def test_identity_refresh_leaves_unmanaged_snmpd_conf(helper, settings):
    settings.snmp_conf.parent.mkdir(parents=True)
    settings.snmp_conf.write_text("rocommunity public default\n", encoding="utf-8")
    with mock.patch("subprocess.run", return_value=ok()) as run:
        assert helper.verb_identity_refresh({}) == {"snmpd": False, "lldpd": True}
    assert settings.snmp_conf.read_text(encoding="utf-8") == "rocommunity public default\n"
    assert settings.lldp_conf.exists()
    assert [c.args[0] for c in run.call_args_list] == [["systemctl", "try-restart", "lldpd"]]


def _default(settings):
    return settings.lldp_default.read_text(encoding="utf-8")


def test_lldp_apply_renders_daemon_args_from_snmp_state(helper, settings):
    assert settings.lldp_default == settings.root / "etc/default/lldpd"
    with mock.patch("subprocess.run", return_value=ok()):
        helper.verb_lldp_apply({"enabled": True})
    assert 'DAEMON_ARGS="-I eth0"\n' in _default(settings)  # no SNMP yet: no AgentX
    settings.snmp_json.write_text('{"enabled": true}', encoding="utf-8")
    with mock.patch("subprocess.run", return_value=ok()):
        helper.verb_lldp_apply({"enabled": True})
    assert 'DAEMON_ARGS="-x -I eth0"\n' in _default(settings)
    if POSIX:
        assert oct(settings.lldp_default.stat().st_mode & 0o777) == "0o644"


def test_snmp_apply_switches_agentx_and_restarts_lldpd(helper, settings):
    with mock.patch("subprocess.run", return_value=ok()):
        helper.verb_lldp_apply({"enabled": True})
    with mock.patch("subprocess.run", return_value=ok()) as run:
        helper.verb_snmp_apply(snmp_base())
    assert 'DAEMON_ARGS="-x -I eth0"\n' in _default(settings)
    assert [c.args[0] for c in run.call_args_list][-1] == ["systemctl", "restart", "lldpd"]
    with mock.patch("subprocess.run", return_value=ok()) as run:
        helper.verb_snmp_apply(snmp_base(enabled=False))
    assert 'DAEMON_ARGS="-I eth0"\n' in _default(settings)
    cmds = [c.args[0] for c in run.call_args_list]
    assert cmds.index(["systemctl", "disable", "--now", "snmpd"]) < \
        cmds.index(["systemctl", "restart", "lldpd"])


def test_snmp_apply_lldp_off_writes_args_without_starting_lldpd(helper, settings):
    with mock.patch("subprocess.run", return_value=ok()):
        helper.verb_lldp_apply({"enabled": False})
    with mock.patch("subprocess.run", return_value=ok()) as run:
        helper.verb_snmp_apply(snmp_base())
    assert 'DAEMON_ARGS="-x -I eth0"\n' in _default(settings)
    assert not any("lldpd" in c.args[0] for c in run.call_args_list)


def test_identity_refresh_keeps_daemon_args_in_step(helper, settings):
    with mock.patch("subprocess.run", return_value=ok()):
        helper.verb_lldp_apply({"enabled": True})
        helper.verb_snmp_apply(snmp_base(enabled=False))
    with mock.patch("subprocess.run", return_value=ok()) as run:
        assert helper.verb_identity_refresh({}) == {"snmpd": False, "lldpd": False}
    run.assert_not_called()
    # an old setup.sh left -x in place while SNMP is off
    settings.lldp_default.write_text('DAEMON_ARGS="-x -I eth0"\n', encoding="utf-8")
    with mock.patch("subprocess.run", return_value=ok()) as run:
        assert helper.verb_identity_refresh({}) == {"snmpd": False, "lldpd": True}
    assert [c.args[0] for c in run.call_args_list] == [["systemctl", "try-restart", "lldpd"]]
    assert 'DAEMON_ARGS="-I eth0"\n' in _default(settings)


def test_lldp_neighbors_runs_constant_commands(helper, monkeypatch, capsys):
    raw = json.loads((Path(__file__).resolve().parent / "data/lldpcli-neighbors.json")
                     .read_text(encoding="utf-8"))

    def fake(argv, **kw):
        return ok("active\n") if argv[:2] == ["systemctl", "is-active"] else ok(json.dumps(raw))
    with mock.patch("subprocess.run", side_effect=fake) as run:
        assert run_main(helper, "lldp-neighbors", {}, monkeypatch) == 0
    out = json.loads(capsys.readouterr().out)
    assert out == {"running": True, "raw": raw}
    argvs = [c.args[0] for c in run.call_args_list]
    assert argvs == [["systemctl", "is-active", "--quiet", "lldpd"],
                     ["lldpcli", "-f", "json", "show", "neighbors", "details"]]


@pytest.mark.parametrize("payload", [{"args": ["; rm -rf /"]}, {"iface": "wlan0"}, {"x": 1}])
def test_lldp_neighbors_rejects_any_payload_key(helper, monkeypatch, payload):
    with mock.patch("subprocess.run") as run:
        assert run_main(helper, "lldp-neighbors", payload, monkeypatch) == 2
    run.assert_not_called()


def test_lldp_neighbors_not_running(helper):
    def fake(argv, **kw):
        raise subprocess.CalledProcessError(3, argv)
    with mock.patch("subprocess.run", side_effect=fake) as run:
        assert helper.verb_lldp_neighbors({}) == {"running": False, "raw": {}}
    assert run.call_count == 1


def test_lldp_neighbors_bad_json_is_error(helper, monkeypatch):
    def fake(argv, **kw):
        return ok("") if argv[:2] == ["systemctl", "is-active"] else ok("not json")
    with mock.patch("subprocess.run", side_effect=fake):
        assert run_main(helper, "lldp-neighbors", {}, monkeypatch) == 1


def test_set_hostname_restarts_lldpd_if_running(helper, settings):
    with mock.patch("subprocess.run", return_value=ok()) as run:
        helper.verb_set_hostname({"hostname": "newname"})
    assert [c.args[0] for c in run.call_args_list] == [["hostnamectl", "set-hostname", "newname"],
                                                       ["systemctl", "try-restart", "lldpd"]]


# ---- snmp-apply: the lldpd step is best-effort and restarts only on change ----

def _fail_on(cmd):
    def fake(argv, **kw):
        if argv == cmd:
            raise subprocess.CalledProcessError(1, argv)
        return ok()
    return fake


def test_snmp_apply_lldpd_restart_failure_is_a_warning(helper, settings, monkeypatch, capsys):
    with mock.patch("subprocess.run", return_value=ok()):
        helper.verb_lldp_apply({"enabled": True})
    with mock.patch("subprocess.run", side_effect=_fail_on(["systemctl", "restart", "lldpd"])) as run:
        assert run_main(helper, "snmp-apply", snmp_base(), monkeypatch) == 0
    captured = capsys.readouterr()
    out = json.loads(captured.out)
    assert out["enabled"] is True and out["lldp_warning"]
    assert "first-comm1" not in captured.out + captured.err
    cmds = [c.args[0] for c in run.call_args_list]
    assert ["systemctl", "restart", "snmpd"] in cmds and cmds[-1] == ["systemctl", "restart", "lldpd"]
    # SNMP itself is committed: config, public settings and secrets
    assert "rocommunity first-comm1 10.0.0.0/24" in settings.snmp_conf.read_text(encoding="utf-8")
    assert json.loads(settings.snmp_json.read_text(encoding="utf-8"))["enabled"] is True
    assert json.loads(settings.snmp_secret.read_text(encoding="utf-8"))["community"] == "first-comm1"


def test_snmp_apply_lldpd_write_failure_is_a_warning(helper, settings):
    real = helper.write_atomic

    def failing(path, *a, **kw):
        if Path(path) in (settings.lldp_conf, settings.lldp_default):
            raise OSError("read-only")
        return real(path, *a, **kw)

    with mock.patch("subprocess.run", return_value=ok()), \
            mock.patch.object(helper, "write_atomic", side_effect=failing):
        out = helper.verb_snmp_apply(snmp_base())
    assert out["enabled"] is True and out["lldp_warning"]
    assert json.loads(settings.snmp_secret.read_text(encoding="utf-8"))["community"] == "first-comm1"


def test_snmp_apply_without_lldpd_problem_has_no_warning(helper, settings):
    with mock.patch("subprocess.run", return_value=ok()):
        assert helper.verb_snmp_apply(snmp_base()) == {"enabled": True}


def test_snmp_apply_restarts_lldpd_only_when_its_files_change(helper, settings):
    with mock.patch("subprocess.run", return_value=ok()):
        helper.verb_lldp_apply({"enabled": True})
        helper.verb_snmp_apply(snmp_base())
    files = (settings.lldp_conf.read_text(encoding="utf-8"), _default(settings))
    # a community or source change touches neither the lldpd conf nor /etc/default/lldpd
    with mock.patch("subprocess.run", return_value=ok()) as run:
        assert helper.verb_snmp_apply(snmp_base(community="other-comm2", sources=["10.1.0.0/24"])) == \
            {"enabled": True}
    assert not any("lldpd" in c.args[0] for c in run.call_args_list)
    assert (settings.lldp_conf.read_text(encoding="utf-8"), _default(settings)) == files
    # a new description changes the lldpd conf: restart
    with mock.patch("subprocess.run", return_value=ok()) as run:
        helper.verb_snmp_apply(snmp_base(sys_descr="Rack 7 console"))
    assert [c.args[0] for c in run.call_args_list][-1] == ["systemctl", "restart", "lldpd"]


def test_identity_path_unit_refreshes_on_board_changes():
    """The boot oneshot can count too few boards when USB enumerates late: a path unit on
    /dev/rs232 re-runs identity-refresh (debounced) whenever port names come or go."""
    web = Path(__file__).resolve().parents[1]
    path_unit = (web / "console-web-identity.path").read_text(encoding="utf-8")
    assert "PathChanged=/dev/rs232" in path_unit
    assert "Unit=console-web-identity-update.service" in path_unit
    assert "WantedBy=paths.target" in path_unit
    update = (web / "console-web-identity-update.service").read_text(encoding="utf-8")
    assert "Type=oneshot" in update and "ExecStartPre=/bin/sleep 5" in update
    assert "ExecStartPre=/usr/bin/udevadm settle" in update
    assert "ExecStart=/usr/local/sbin/console-web-helper identity-refresh" in update
    setup = (web.parent / "setup.sh").read_text(encoding="utf-8")
    assert "systemctl enable --now console-web-identity.path" in setup
    assert "console-web-identity-update.service" in setup


def test_lldp_neighbors_survives_non_utf8_from_a_switch(helper, monkeypatch, capsys):
    """LLDP strings are free-form octets: one switch sending Latin-1 must not hide every neighbour.
    The fake decodes like subprocess text mode: strict unless the caller asks otherwise."""
    lldp_out = b'{"lldp": {"interface": {"eth0": {"chassis": {"Kn\xf8rr-sw1": {}},' \
               b' "port": {"id": {"type": "ifname", "value": "Gi1/0/7"}, "descr": "R\xe6k 4"}}}}}'

    def fake(argv, **kw):
        assert kw.get("text") or kw.get("encoding")
        out = b"active\n" if argv[:2] == ["systemctl", "is-active"] else lldp_out
        return ok(out.decode(kw.get("encoding") or "utf-8", kw.get("errors") or "strict"))
    with mock.patch("subprocess.run", side_effect=fake):
        assert run_main(helper, "lldp-neighbors", {}, monkeypatch) == 0
    eth0 = json.loads(capsys.readouterr().out)["raw"]["lldp"]["interface"]["eth0"]
    assert list(eth0["chassis"]) == ["Kn\ufffdrr-sw1"]
    assert eth0["port"]["descr"] == "R\ufffdk 4"


def test_run_decodes_utf8_whatever_the_locale(helper):
    with mock.patch("subprocess.run", return_value=ok("")) as run:
        helper.run(["true"], read_only=True)
    assert run.call_args.kwargs["encoding"] == "utf-8"
    assert run.call_args.kwargs["errors"] == "strict"


def test_ntp_apply_writes_dropin_and_restarts(helper, settings):
    with mock.patch("subprocess.run", return_value=ok()) as run:
        out = helper.verb_ntp_apply({"servers": ["a.dk", "10.0.0.1"]})
    assert out == {"servers": ["a.dk", "10.0.0.1"]}
    assert settings.ntp_dropin.read_text(encoding="utf-8") == (
        "# Written by console-web. Edit on the Settings page.\n[Time]\nNTP=a.dk 10.0.0.1\n")
    assert run.call_args.args[0] == ["systemctl", "restart", "systemd-timesyncd"]


def test_ntp_apply_empty_removes_dropin(helper, settings):
    settings.ntp_dropin.parent.mkdir(parents=True)
    settings.ntp_dropin.write_text("x")
    with mock.patch("subprocess.run", return_value=ok()) as run:
        assert helper.verb_ntp_apply({"servers": []}) == {"servers": []}
    assert not settings.ntp_dropin.exists()
    assert run.call_args.args[0] == ["systemctl", "restart", "systemd-timesyncd"]


def test_ntp_apply_bad_server_changes_nothing(helper, settings, monkeypatch):
    with mock.patch("subprocess.run") as run:
        assert run_main(helper, "ntp-apply", {"servers": ["x;rm"]}, monkeypatch) == 2
        assert run_main(helper, "ntp-apply", {"servers": "a.dk"}, monkeypatch) == 2
        assert run_main(helper, "ntp-apply", {}, monkeypatch) == 2
    run.assert_not_called()
    assert not settings.ntp_dropin.exists()


def acme_cfg(**kw):
    cfg = {"names": ["pi.example.dk"], "email": "a@example.dk", "ca": "letsencrypt", "method": "pdns",
           "pdns_url": "http://127.0.0.1:8081"}
    cfg.update(kw)
    return cfg


def test_acme_config_writes_files_and_flags(helper, settings):
    out = helper.verb_acme_config({"config": acme_cfg(), "secrets": {"pdns_api_key": "K1"}})
    assert out == {"secrets_set": {"pdns_api_key": True, "cloudflare_token": False, "eab_hmac": False}}
    assert json.loads(settings.acme_secret.read_text(encoding="utf-8")) == {"pdns_api_key": "K1"}
    pub = json.loads(settings.acme_json.read_text(encoding="utf-8"))
    assert pub["names"] == ["pi.example.dk"] and pub["secrets_set"]["pdns_api_key"] is True
    assert "K1" not in json.dumps(pub)
    if POSIX:
        assert settings.acme_secret.stat().st_mode & 0o777 == 0o600
        assert settings.acme_json.stat().st_mode & 0o777 == 0o644


def test_acme_config_empty_keeps_and_clear_removes(helper, settings):
    helper.verb_acme_config({"config": acme_cfg(), "secrets": {"pdns_api_key": "K1"}})
    out = helper.verb_acme_config({"config": acme_cfg(), "secrets": {"pdns_api_key": ""}})
    assert out["secrets_set"]["pdns_api_key"] is True
    assert json.loads(settings.acme_secret.read_text(encoding="utf-8")) == {"pdns_api_key": "K1"}
    out = helper.verb_acme_config({"config": acme_cfg(), "clear": ["pdns_api_key"]})
    assert out["secrets_set"]["pdns_api_key"] is False
    assert json.loads(settings.acme_secret.read_text(encoding="utf-8")) == {}


def test_acme_config_keeps_issued_fingerprint(helper, settings):
    helper.verb_acme_config({"config": acme_cfg()})
    pub = json.loads(settings.acme_json.read_text(encoding="utf-8"))
    pub["issued_fingerprint"] = "abc"
    settings.acme_json.write_text(json.dumps(pub), encoding="utf-8")
    helper.verb_acme_config({"config": acme_cfg()})
    assert json.loads(settings.acme_json.read_text(encoding="utf-8"))["issued_fingerprint"] == "abc"


def test_acme_config_bad_secret_writes_nothing(helper, settings, monkeypatch, capsys):
    assert run_main(helper, "acme-config",
                    {"config": acme_cfg(), "secrets": {"pdns_api_key": "a\nb"}}, monkeypatch) == 2
    assert "a\nb" not in capsys.readouterr().err
    assert not settings.acme_secret.exists() and not settings.acme_json.exists()


def test_acme_config_bad_clear_or_config_writes_nothing(helper, settings, monkeypatch):
    assert run_main(helper, "acme-config", {"config": acme_cfg(), "clear": ["nope"]}, monkeypatch) == 2
    assert run_main(helper, "acme-config", {"config": acme_cfg(email="")}, monkeypatch) == 2
    assert run_main(helper, "acme-config", {"config": acme_cfg(), "secrets": {"x": "y"}}, monkeypatch) == 2
    assert not settings.acme_secret.exists() and not settings.acme_json.exists()


def test_acme_request_refuses_while_running(helper, settings, monkeypatch, capsys):
    helper.verb_acme_config({"config": acme_cfg()})
    with mock.patch("subprocess.run", return_value=ok()) as run:
        assert run_main(helper, "acme-request", {"force": False}, monkeypatch) == 1
    assert "already running" in capsys.readouterr().err
    assert all(c.args[0][1] != "start" for c in run.call_args_list)
    assert not settings.acme_request.exists()


def test_acme_request_without_names_exit_2(helper, settings, monkeypatch):
    with mock.patch("subprocess.run", side_effect=subprocess.CalledProcessError(3, "x")) as run:
        assert run_main(helper, "acme-request", {"force": False}, monkeypatch) == 2
    assert all(c.args[0][1] != "start" for c in run.call_args_list)


def test_acme_request_starts_unit(helper, settings):
    helper.verb_acme_config({"config": acme_cfg()})
    calls = []

    def fake(argv, **kw):
        calls.append(argv)
        if argv[1] == "is-active":
            raise subprocess.CalledProcessError(3, argv)
        return ok()
    with mock.patch("subprocess.run", side_effect=fake):
        assert helper.verb_acme_request({"force": False}) == {"started": True}
    assert ["systemctl", "start", "--no-block", "console-web-acme.service"] in calls
    st = json.loads(settings.acme_status.read_text(encoding="utf-8"))
    assert st["state"] == "running" and st["started"]
    assert json.loads(settings.acme_request.read_text(encoding="utf-8")) == {"force": False}


def test_acme_request_start_failure_clears_request_and_status(helper, settings):
    helper.verb_acme_config({"config": acme_cfg()})

    def fake(argv, **kw):
        if argv[1] == "is-active":
            raise subprocess.CalledProcessError(3, argv)
        raise subprocess.CalledProcessError(1, argv, stderr="Failed to start: unit masked")
    with mock.patch("subprocess.run", side_effect=fake):
        with pytest.raises(helper.HelperError):
            helper.verb_acme_request({"force": True})
    assert not settings.acme_request.exists()
    st = json.loads(settings.acme_status.read_text(encoding="utf-8"))
    assert st["state"] == "failed" and st["finished"]
    assert st["message"].startswith("Could not start the certificate job: ")


def test_acme_request_force_must_be_bool(helper, settings):
    helper.verb_acme_config({"config": acme_cfg()})
    with mock.patch("subprocess.run", side_effect=subprocess.CalledProcessError(3, "x")):
        with pytest.raises(ValueError):
            helper.verb_acme_request({"force": "yes"})


def test_cert_selfsigned_removes_acme_marker(helper, settings):
    settings.acme_marker.write_text("", encoding="utf-8")

    def fake(argv, **kw):
        if argv[0] == "openssl":
            Path(argv[argv.index("-out") + 1]).write_text("CERT", encoding="utf-8")
            Path(argv[argv.index("-keyout") + 1]).write_text("KEY", encoding="utf-8")
        return ok()
    with mock.patch("subprocess.run", side_effect=fake):
        helper.verb_cert_selfsigned({})
    assert not settings.acme_marker.exists()


def test_net_confirm_keeps_acme_cert(helper, settings):
    apply_manual(helper)
    settings.acme_marker.write_text("", encoding="utf-8")
    fake, calls = nm_run()
    with mock.patch("subprocess.run", side_effect=fake), mock.patch.object(helper, "generate_cert") as gen:
        out = helper.verb_net_confirm({"checkpoint": CP7})
    gen.assert_not_called()
    assert out == {"restart_needed": False}


# ---------------------------------------------------------------- acme-run

ACME_SECRET = "S3cretKey99"


def make_pair(names, days=90):
    """(cert PEM, key PEM) for a self-signed EC certificate with these SAN DNS names."""
    import datetime
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, names[0])])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=days))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(n) for n in names]), False)
            .sign(key, hashes.SHA256()))
    key_pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption()).decode()
    return cert.public_bytes(serialization.Encoding.PEM).decode(), key_pem


@pytest.fixture
def acme_env(helper, settings, monkeypatch):
    """Inside the unit, an existing served pair, fast clock, no real restarts."""
    monkeypatch.setattr(helper, "_in_acme_unit", lambda: True)
    clock = [1000.0]
    monkeypatch.setattr(helper, "_clock", lambda: clock[0])
    monkeypatch.setattr(helper, "_sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(helper, "_cert_matches_key", lambda c, k: True)
    old_cert, old_key = make_pair(["console.local"])
    settings.cert_file.write_text(old_cert, encoding="utf-8")
    settings.key_file.write_text(old_key, encoding="utf-8")
    env = {"old_cert": old_cert, "old_key": old_key, "calls": [], "lego": [], "served": None}

    def fake_run(argv, **kw):
        env["calls"].append(argv)
        return ok()
    monkeypatch.setattr("subprocess.run", fake_run)
    monkeypatch.setattr(helper, "_served_cert_pem", lambda port=443, timeout=30: env["served"])
    return env


def acme_setup(helper, settings, marker=False, issued=False, **kw):
    helper.verb_acme_config({"config": acme_cfg(**kw), "secrets": {"pdns_api_key": ACME_SECRET}})
    if issued:
        from console_web import acme
        pub = json.loads(settings.acme_json.read_text(encoding="utf-8"))
        pub["issued_fingerprint"] = acme.fingerprint(acme.validate_config(pub))
        settings.acme_json.write_text(json.dumps(pub), encoding="utf-8")
    if marker:
        settings.acme_marker.write_text("", encoding="utf-8")


def lego_writes(helper, settings, env, monkeypatch, names=("pi.example.dk",), rc=0, output="ok\n",
                write=True, served_new=True):
    """Fake lego: writes a new pair into the lego certificates folder (unless write=False)."""
    d = settings.acme_dir / "certificates"

    def fake(argv, e, secrets=None):
        env["lego"].append((argv, e))
        if write:
            d.mkdir(parents=True, exist_ok=True)
            cert, key = make_pair(list(names))
            (d / "pi.example.dk.crt").write_text(cert, encoding="utf-8")
            (d / "pi.example.dk.key").write_text(key, encoding="utf-8")
            env["new_cert"] = cert
            if served_new:
                env["served"] = cert
        return subprocess.CompletedProcess(argv, rc, stdout=output, stderr="")
    monkeypatch.setattr(helper, "_run_lego", fake)


def acme_status(settings):
    return json.loads(settings.acme_status.read_text(encoding="utf-8"))


def restarts(env):
    return [c for c in env["calls"] if c[0] == "systemd-run"]


def request(helper, settings, force=False):
    helper.write_status(settings, state="running", started="2026-12-15T10:00:00+00:00")
    settings.acme_request.write_text(json.dumps({"force": force}), encoding="utf-8")


def test_acme_run_outside_unit_exit_2(helper, settings, monkeypatch, capsys):
    acme_setup(helper, settings)
    request(helper, settings)
    monkeypatch.setattr(helper, "_in_acme_unit", lambda: False)
    with mock.patch.object(helper, "_run_lego") as lego, mock.patch("subprocess.run") as run:
        assert run_main(helper, "acme-run", {}, monkeypatch) == 2
    lego.assert_not_called()
    run.assert_not_called()
    assert "console-web-acme.service" in capsys.readouterr().err
    assert settings.acme_request.exists()


def test_in_acme_unit(helper, tmp_path, monkeypatch):
    cg = tmp_path / "cgroup"
    cg.write_text("0::/system.slice/console-web-acme.service\n", encoding="utf-8")
    monkeypatch.setattr(helper, "_CGROUP", str(cg))
    monkeypatch.delenv("INVOCATION_ID", raising=False)
    assert helper._in_acme_unit() is False
    monkeypatch.setenv("INVOCATION_ID", "abc")
    assert helper._in_acme_unit() is True
    cg.write_text("0::/system.slice/console-web.service\n", encoding="utf-8")
    assert helper._in_acme_unit() is False
    monkeypatch.setattr(helper, "_CGROUP", str(tmp_path / "missing"))
    assert helper._in_acme_unit() is False


def test_acme_run_first_request_installs(helper, settings, acme_env, monkeypatch, capsys):
    from console_web import acme
    acme_setup(helper, settings)
    (settings.etc_dir / "cert.uploaded").write_text("", encoding="utf-8")
    request(helper, settings)
    lego_writes(helper, settings, acme_env, monkeypatch)
    assert run_main(helper, "acme-run", {}, monkeypatch) == 0
    argv, env = acme_env["lego"][0]
    assert argv[-1] == "run" and env["PDNS_API_KEY"] == ACME_SECRET
    assert ACME_SECRET not in argv
    assert settings.cert_file.read_text(encoding="utf-8") == acme_env["new_cert"]
    assert (settings.etc_dir / "cert.pem.prev").read_text(encoding="utf-8") == acme_env["old_cert"]
    assert (settings.etc_dir / "key.pem.prev").read_text(encoding="utf-8") == acme_env["old_key"]
    assert settings.acme_marker.exists() and not (settings.etc_dir / "cert.uploaded").exists()
    pub = json.loads(settings.acme_json.read_text(encoding="utf-8"))
    assert pub["issued_fingerprint"] == acme.fingerprint(acme.validate_config(pub))
    assert pub["secrets_set"]["pdns_api_key"] is True
    assert len(restarts(acme_env)) == 1
    st = acme_status(settings)
    assert st["state"] == "ok" and st["started"] == "2026-12-15T10:00:00+00:00" and st["finished"]
    assert st["message"].startswith("Certificate issued, valid until 20")
    assert not settings.acme_request.exists()
    out = capsys.readouterr().out
    assert "action=acme_issued" in out and ACME_SECRET not in out
    if POSIX:
        assert settings.cert_file.stat().st_mode & 0o777 == 0o644
        assert settings.key_file.stat().st_mode & 0o777 == 0o640


def test_acme_run_keeps_settings_saved_while_running(helper, settings, acme_env, monkeypatch):
    from console_web import acme
    acme_setup(helper, settings)
    request(helper, settings)
    lego_writes(helper, settings, acme_env, monkeypatch)
    inner = helper._run_lego
    started_cfg = acme.validate_config(acme.load_config(settings))

    def lego_and_save(argv, e, secrets=None):
        res = inner(argv, e, secrets)
        pub = json.loads(settings.acme_json.read_text(encoding="utf-8"))
        pub["names"] = ["other.example.dk"]
        pub["secrets_set"]["cloudflare_token"] = True
        settings.acme_json.write_text(json.dumps(pub), encoding="utf-8")
        return res
    monkeypatch.setattr(helper, "_run_lego", lego_and_save)
    assert run_main(helper, "acme-run", {}, monkeypatch) == 0
    pub = json.loads(settings.acme_json.read_text(encoding="utf-8"))
    assert pub["names"] == ["other.example.dk"] and pub["secrets_set"]["cloudflare_token"] is True
    assert pub["issued_fingerprint"] == acme.fingerprint(started_cfg)
    assert pub["issued_fingerprint"] != acme.fingerprint(acme.validate_config(pub))


def test_acme_run_timer_nothing_due(helper, settings, acme_env, monkeypatch):
    acme_setup(helper, settings, marker=True, issued=True)
    lego_writes(helper, settings, acme_env, monkeypatch)
    helper._run_lego(["x"], {})  # an earlier certificate already in lego's folder, and served
    acme_env["lego"].clear()
    settings.cert_file.write_text(acme_env["new_cert"], encoding="utf-8")
    lego_writes(helper, settings, acme_env, monkeypatch, write=False)
    before = settings.cert_file.read_bytes()
    assert run_main(helper, "acme-run", {}, monkeypatch) == 0
    argv, _ = acme_env["lego"][0]
    assert argv[-4:] == ["renew", "--days", "30", "--no-random-sleep"]
    assert settings.cert_file.read_bytes() == before
    assert restarts(acme_env) == []
    st = acme_status(settings)
    assert st["state"] == "ok" and "nothing to renew" in st["message"] and st["checked"]
    assert st["message"].startswith("Certificate is valid until 20")


def test_acme_run_timer_renews(helper, settings, acme_env, monkeypatch):
    acme_setup(helper, settings, marker=True, issued=True)
    lego_writes(helper, settings, acme_env, monkeypatch)
    assert run_main(helper, "acme-run", {}, monkeypatch) == 0
    assert acme_env["lego"][0][0][-4] == "renew"
    assert settings.cert_file.read_text(encoding="utf-8") == acme_env["new_cert"]
    assert acme_status(settings)["message"].startswith("Certificate renewed, valid until ")


def test_acme_run_timer_without_marker_skips(helper, settings, acme_env, monkeypatch, capsys):
    acme_setup(helper, settings)
    helper.write_status(settings, state="failed", message="old")
    before = settings.acme_status.read_bytes()
    lego_writes(helper, settings, acme_env, monkeypatch)
    assert helper.verb_acme_run({}) == {"skipped": True}
    assert acme_env["lego"] == []
    assert settings.acme_status.read_bytes() == before


def test_acme_run_request_force_runs_and_deletes_request(helper, settings, acme_env, monkeypatch):
    acme_setup(helper, settings, marker=True, issued=True)
    request(helper, settings, force=True)
    lego_writes(helper, settings, acme_env, monkeypatch)
    assert run_main(helper, "acme-run", {}, monkeypatch) == 0
    assert acme_env["lego"][0][0][-1] == "run"
    assert not settings.acme_request.exists()


def test_acme_run_request_without_force_renews(helper, settings, acme_env, monkeypatch):
    acme_setup(helper, settings, marker=True, issued=True)
    request(helper, settings, force=False)
    lego_writes(helper, settings, acme_env, monkeypatch, write=False)
    assert run_main(helper, "acme-run", {}, monkeypatch) == 1  # renew with no lego cert: no file
    assert acme_env["lego"][0][0][-4] == "renew"
    assert not settings.acme_request.exists()


def test_acme_run_changed_names_runs(helper, settings, acme_env, monkeypatch):
    acme_setup(helper, settings, marker=True, issued=True)
    helper.verb_acme_config({"config": acme_cfg(names=["pi.example.dk", "con.example.dk"])})
    lego_writes(helper, settings, acme_env, monkeypatch, names=("pi.example.dk", "con.example.dk"))
    assert run_main(helper, "acme-run", {}, monkeypatch) == 0
    assert acme_env["lego"][0][0][-1] == "run"
    assert acme_status(settings)["message"].startswith("Certificate issued")


def test_acme_run_lego_failure_scrubs_secret(helper, settings, acme_env, monkeypatch, capsys):
    acme_setup(helper, settings)
    request(helper, settings)
    lego_writes(helper, settings, acme_env, monkeypatch, rc=1, write=False,
                output=f"working\nerror: PDNS rejected key {ACME_SECRET}\n\n")
    before = settings.cert_file.read_bytes()
    assert run_main(helper, "acme-run", {}, monkeypatch) == 1
    st = acme_status(settings)
    assert st["state"] == "failed" and "***" in st["message"] and ACME_SECRET not in st["message"]
    assert st["message"].startswith("error: PDNS rejected key")
    assert st["started"] == "2026-12-15T10:00:00+00:00" and st["finished"]
    assert settings.cert_file.read_bytes() == before
    assert not settings.acme_marker.exists() and restarts(acme_env) == []
    cap = capsys.readouterr()
    assert "action=acme_failed" in cap.out and ACME_SECRET not in cap.out + cap.err


def test_acme_run_acmedns_first_run_action_required(helper, settings, acme_env, monkeypatch):
    acme_setup(helper, settings, method="acmedns", acmedns_url="https://auth.example.org")
    request(helper, settings)

    def fake(argv, e, secrets=None):
        settings.acme_dir.mkdir(parents=True, exist_ok=True)
        (settings.acme_dir / "acme-dns.json").write_text(
            json.dumps({"pi.example.dk": {"fulldomain": "abc.auth.example.org"}}), encoding="utf-8")
        return subprocess.CompletedProcess(argv, 1, stdout="error: CNAME missing\n", stderr="")
    monkeypatch.setattr(helper, "_run_lego", fake)
    assert run_main(helper, "acme-run", {}, monkeypatch) == 1
    st = acme_status(settings)
    assert st["state"] == "action_required"
    assert st["cnames"] == [{"name": "_acme-challenge.pi.example.dk", "target": "abc.auth.example.org"}]
    assert st["message"] == "Add these CNAME records, then press Request again."


def test_acme_run_names_mismatch_installs_nothing(helper, settings, acme_env, monkeypatch):
    acme_setup(helper, settings)
    request(helper, settings)
    lego_writes(helper, settings, acme_env, monkeypatch, names=("pi.example.dk", "evil.example.dk"))
    before = settings.cert_file.read_bytes()
    assert run_main(helper, "acme-run", {}, monkeypatch) == 1
    assert acme_status(settings)["state"] == "failed"
    assert settings.cert_file.read_bytes() == before and not settings.acme_marker.exists()
    assert restarts(acme_env) == [] and not (settings.etc_dir / "cert.pem.prev").exists()


def test_acme_run_key_mismatch_installs_nothing(helper, settings, acme_env, monkeypatch):
    acme_setup(helper, settings)
    request(helper, settings)
    lego_writes(helper, settings, acme_env, monkeypatch)
    monkeypatch.setattr(helper, "_cert_matches_key", lambda c, k: False)
    before = settings.cert_file.read_bytes()
    assert run_main(helper, "acme-run", {}, monkeypatch) == 1
    assert acme_status(settings)["state"] == "failed"
    assert settings.cert_file.read_bytes() == before and restarts(acme_env) == []


def test_acme_run_restart_check_fails_restores(helper, settings, acme_env, monkeypatch):
    acme_setup(helper, settings)
    request(helper, settings)
    lego_writes(helper, settings, acme_env, monkeypatch, served_new=False)
    acme_env["served"] = acme_env["old_cert"]
    assert run_main(helper, "acme-run", {}, monkeypatch) == 1
    assert settings.cert_file.read_text(encoding="utf-8") == acme_env["old_cert"]
    assert settings.key_file.read_text(encoding="utf-8") == acme_env["old_key"]
    assert len(restarts(acme_env)) == 2
    st = acme_status(settings)
    assert st["state"] == "failed"
    assert st["message"] == "console-web did not start with the new certificate; the previous one was restored."
    assert not settings.acme_marker.exists()
    assert json.loads(settings.acme_json.read_text(encoding="utf-8"))["issued_fingerprint"] == ""


def test_acme_run_waits_for_new_cert(helper, settings, acme_env, monkeypatch):
    """The old process may still answer for a few seconds after the restart was scheduled."""
    acme_setup(helper, settings)
    request(helper, settings)
    lego_writes(helper, settings, acme_env, monkeypatch, served_new=False)
    seq = [None, acme_env["old_cert"]]
    monkeypatch.setattr(helper, "_served_cert_pem",
                        lambda port=443, timeout=30: seq.pop(0) if seq else acme_env["new_cert"])
    assert run_main(helper, "acme-run", {}, monkeypatch) == 0
    assert acme_status(settings)["state"] == "ok" and len(restarts(acme_env)) == 1


def test_acme_run_bad_stored_config_fails_cleanly(helper, settings, acme_env, monkeypatch):
    acme_setup(helper, settings)
    pub = json.loads(settings.acme_json.read_text(encoding="utf-8"))
    pub["names"] = ["not a name"]
    settings.acme_json.write_text(json.dumps(pub), encoding="utf-8")
    request(helper, settings)
    lego_writes(helper, settings, acme_env, monkeypatch)
    assert run_main(helper, "acme-run", {}, monkeypatch) == 1
    assert acme_env["lego"] == [] and acme_status(settings)["state"] == "failed"


def test_acme_run_rejects_payload(helper, settings, acme_env, monkeypatch):
    assert run_main(helper, "acme-run", {"force": True}, monkeypatch) == 2


def test_run_lego_env_and_scrubbed_output(helper, monkeypatch, capsys):
    seen = {}

    def fake(argv, **kw):
        seen.update(kw)
        return subprocess.CompletedProcess(argv, 0, stdout=f"line {ACME_SECRET}\n", stderr="")
    monkeypatch.setattr("subprocess.run", fake)
    res = helper._run_lego(["/usr/bin/lego", "run"], {"PDNS_API_KEY": ACME_SECRET},
                           secrets={"pdns_api_key": ACME_SECRET})
    assert seen["env"] == {"PATH": "/usr/bin:/bin", "HOME": "/root", "PDNS_API_KEY": ACME_SECRET}
    assert seen["timeout"] == 600
    assert res.returncode == 0
    out = capsys.readouterr().out
    assert "line ***" in out and ACME_SECRET not in out


@pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")
def test_cert_matches_key_real_openssl(helper):
    cert, key = make_pair(["a.example.dk"])
    _, other = make_pair(["a.example.dk"])
    assert helper._cert_matches_key(cert, key) is True
    assert helper._cert_matches_key(cert, other) is False
    assert helper._cert_matches_key("garbage", key) is False


def test_served_cert_pem_polls_until_answer(helper, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(helper, "_clock", lambda: clock[0])
    monkeypatch.setattr(helper, "_sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    answers = [OSError("refused"), OSError("refused"), "PEM"]

    def fake(addr, **kw):
        assert addr == ("127.0.0.1", 443)
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a
    monkeypatch.setattr(helper.ssl, "get_server_certificate", fake)
    assert helper._served_cert_pem() == "PEM"
    monkeypatch.setattr(helper.ssl, "get_server_certificate",
                        lambda addr, **kw: (_ for _ in ()).throw(OSError("down")))
    clock[0] = 0.0
    assert helper._served_cert_pem(timeout=30) is None and clock[0] >= 30


def test_acme_run_restart_command_fails_restores(helper, settings, acme_env, monkeypatch):
    acme_setup(helper, settings)
    request(helper, settings)
    lego_writes(helper, settings, acme_env, monkeypatch)
    n = [0]

    def fake_run(argv, **kw):
        acme_env["calls"].append(argv)
        n[0] += 1
        if n[0] == 1:
            raise subprocess.CalledProcessError(1, argv)
        return ok()
    monkeypatch.setattr("subprocess.run", fake_run)
    assert run_main(helper, "acme-run", {}, monkeypatch) == 1
    assert settings.cert_file.read_text(encoding="utf-8") == acme_env["old_cert"]
    assert len(restarts(acme_env)) == 2
    st = acme_status(settings)
    assert st["state"] == "failed" and "previous one was restored" in st["message"]


def test_acme_run_after_rollback_next_timer_installs(helper, settings, acme_env, monkeypatch):
    """A renewal rolled back leaves lego's newer certificate in its folder: the next timer run,
    where lego renews nothing, must install it rather than report nothing to renew."""
    acme_setup(helper, settings, marker=True, issued=True)
    lego_writes(helper, settings, acme_env, monkeypatch, served_new=False)
    acme_env["served"] = acme_env["old_cert"]
    assert run_main(helper, "acme-run", {}, monkeypatch) == 1
    assert settings.cert_file.read_text(encoding="utf-8") == acme_env["old_cert"]
    assert len(restarts(acme_env)) == 2
    lego_writes(helper, settings, acme_env, monkeypatch, write=False)
    acme_env["served"] = acme_env["new_cert"]
    assert run_main(helper, "acme-run", {}, monkeypatch) == 0
    assert acme_env["lego"][-1][0][-4] == "renew"
    assert settings.cert_file.read_text(encoding="utf-8") == acme_env["new_cert"]
    assert len(restarts(acme_env)) == 3
    st = acme_status(settings)
    assert st["state"] == "ok" and st["message"].startswith("Certificate renewed")


def test_acme_run_nothing_due_date_from_served_cert(helper, settings, acme_env, monkeypatch):
    acme_setup(helper, settings, marker=True, issued=True)
    lego_writes(helper, settings, acme_env, monkeypatch, write=False)
    d = settings.acme_dir / "certificates"
    d.mkdir(parents=True)
    cert, key = make_pair(["pi.example.dk"], days=45)
    (d / "pi.example.dk.crt").write_text(cert, encoding="utf-8")
    (d / "pi.example.dk.key").write_text(key, encoding="utf-8")
    settings.cert_file.write_text(cert, encoding="utf-8")
    from console_web import acme
    until = acme.cert_info(settings.cert_file)["not_after"][:10]
    assert run_main(helper, "acme-run", {}, monkeypatch) == 0
    assert acme_status(settings)["message"] == f"Certificate is valid until {until}; nothing to renew."
    assert restarts(acme_env) == []


def test_acme_run_acmedns_renewal_failure_is_failed(helper, settings, acme_env, monkeypatch):
    acme_setup(helper, settings, marker=True, issued=True, method="acmedns",
               acmedns_url="https://auth.example.org")
    settings.acme_dir.mkdir(parents=True, exist_ok=True)
    (settings.acme_dir / "acme-dns.json").write_text(
        json.dumps({"pi.example.dk": {"fulldomain": "abc.auth.example.org"}}), encoding="utf-8")
    lego_writes(helper, settings, acme_env, monkeypatch, rc=1, write=False,
                output="error: acme-dns server unreachable\n")
    assert run_main(helper, "acme-run", {}, monkeypatch) == 1
    st = acme_status(settings)
    assert st["state"] == "failed" and st["message"] == "error: acme-dns server unreachable"
    assert "cnames" not in st


def test_helper_client_run_sets_returncode_on_failure():
    from types import SimpleNamespace
    from console_web import helper_client
    settings = SimpleNamespace(helper="/x")
    bad = SimpleNamespace(returncode=2, stderr="oops\nBad name", stdout="")
    with mock.patch("subprocess.run", return_value=bad):
        with pytest.raises(helper_client.HelperError) as ei:
            helper_client.run("v", {}, settings)
    assert ei.value.returncode == 2 and str(ei.value) == "Bad name"
    with mock.patch("subprocess.run", side_effect=OSError):
        with pytest.raises(helper_client.HelperError) as ei:
            helper_client.run("v", {}, settings)
    assert ei.value.returncode is None
    assert helper_client.HelperError("x").returncode is None


def test_setup_installs_lego_acme_folders_units_and_timer():
    setup = _setup_sh()
    pkg = setup[setup.index("apt-get install"):setup.index("echo \"== boot config")]
    assert " lego" in pkg
    assert "install -d -o root -g root -m 700 $ETC/acme\n" in setup
    assert "install -d -o root -g root -m 755 $ETC/acme-webroot\n" in setup
    assert setup.index("$ETC/acme-webroot") > setup.index("install -d -o root -g consoleweb -m 750 $ETC")
    assert "rm -rf $VAR/acme-webroot\n" in setup
    units = setup.index('"$WEB/console-web-acme.service"')
    assert '"$WEB/console-web-acme-renew.timer"' in setup
    reload_ = setup.index("systemctl daemon-reload", units)
    assert reload_ < setup.index("systemctl enable --now console-web-acme-renew.timer") < setup.index("systemctl restart console-web")


def test_acme_unit_files():
    web = Path(__file__).resolve().parents[1]
    svc = (web / "console-web-acme.service").read_text(encoding="utf-8").splitlines()
    for line in ("Type=oneshot", "User=root", "ExecStart=/usr/local/sbin/console-web-helper acme-run",
                 "StandardInputText={}", "TimeoutStartSec=15min", "PrivateTmp=yes"):
        assert line in svc
    assert "[Install]" not in svc
    timer = (web / "console-web-acme-renew.timer").read_text(encoding="utf-8").splitlines()
    for line in ("OnCalendar=daily", "RandomizedDelaySec=12h", "Persistent=true",
                 "Unit=console-web-acme.service", "WantedBy=timers.target"):
        assert line in timer
