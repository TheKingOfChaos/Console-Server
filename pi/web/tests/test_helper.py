import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
from pathlib import Path
from unittest import mock

import pytest

HELPER = Path(__file__).resolve().parents[1] / "helper" / "console-web-helper"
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
        assert run_main(helper, "conserver-apply", {"ports": {"b1p01": {"label": "x", "baud": 1}}}, monkeypatch) == 2
        assert run_main(helper, "net-confirm", {"checkpoint": "/etc/passwd"}, monkeypatch) == 2
        assert run_main(helper, "ldap-secret", {"secret": "a\nb"}, monkeypatch) == 2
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
        helper.verb_conserver_apply({"ports": {"b1p03": {"label": "Core", "baud": 115200}}})
    data = json.loads(settings.ports_json.read_text(encoding="utf-8"))
    assert data["b1p03"] == {"label": "Core", "baud": 115200}
    cf = (settings.root / "etc/conserver/conserver.cf").read_text(encoding="utf-8")
    assert "baud 115200; device /dev/rs232/b1p03" in cf
    assert run.call_args.args[0] == ["systemctl", "reload", "conserver-server"]


def test_ldap_secret(helper, settings):
    helper.verb_ldap_secret({"secret": "s3cret"})
    assert settings.ldap_secret.read_text(encoding="utf-8") == "s3cret"
    if POSIX:
        assert oct(settings.ldap_secret.stat().st_mode & 0o777) == "0o640"
    for bad in ["", "x" * 257, "a\0b"]:
        with pytest.raises(ValueError):
            helper.verb_ldap_secret({"secret": bad})


def test_snmp_apply_keeps_stored_secrets(helper, settings):
    base = dict(enabled=True, sys_name="c", location="L", contact="ops", sources=["10.0.0.0/24"],
                v3_user="mon", v3_auth_pass="", v3_priv_pass="")
    with mock.patch("subprocess.run", return_value=ok()) as run:
        helper.verb_snmp_apply({**base, "community": "first-comm1",
                                "v3_auth_pass": "authpass123", "v3_priv_pass": "privpass123"})
        helper.verb_snmp_apply({**base, "community": ""})
    stored = json.loads((settings.etc_dir / "snmp.secret").read_text(encoding="utf-8"))
    assert stored["community"] == "first-comm1"
    conf = (settings.root / "etc/snmp/snmpd.conf.d/console-web.conf").read_text(encoding="utf-8")
    assert "rocommunity first-comm1 10.0.0.0/24" in conf and "authpass123" in conf
    assert ["systemctl", "restart", "snmpd"] in [c.args[0] for c in run.call_args_list]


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


def test_net_apply_manual(helper, settings):
    fake, calls = nm_run()
    with mock.patch("subprocess.run", side_effect=fake), \
            mock.patch("subprocess.Popen") as popen, mock.patch.object(helper, "generate_cert") as gen:
        out = helper.verb_net_apply({"method": "manual", "address": "10.0.0.5/24",
                                     "gateway": "10.0.0.1", "dns": ["1.1.1.1"], "rollback": 90})
    assert out["checkpoint"] == "/org/freedesktop/NetworkManager/Checkpoint/7"
    assert isinstance(out["expires"], int)
    gen.assert_called_once()
    cp = next(c for c in calls if "CheckpointCreate" in c)
    assert cp[-5:] == ["aouu", "1", "/org/freedesktop/NetworkManager/Devices/2", "90", "0"] or \
        cp[-6:] == ["CheckpointCreate", "aouu", "1", "/org/freedesktop/NetworkManager/Devices/2", "90", "0"]
    mod = next(c for c in calls if c[:2] == ["nmcli", "con"] and "mod" in c)
    assert "10.0.0.5/24" in mod and "manual" in mod and "Wired connection 1" in mod
    assert popen.call_args.args[0][:4] == ["nmcli", "con", "up", "Wired connection 1"]
    assert popen.call_args.kwargs["start_new_session"] is True


def test_net_apply_rolls_back_on_failure(helper, settings):
    fake, calls = nm_run(fail_on="mod")
    with mock.patch("subprocess.run", side_effect=fake), \
            mock.patch("subprocess.Popen"), mock.patch.object(helper, "generate_cert"):
        with pytest.raises(helper.HelperError):
            helper.verb_net_apply({"method": "dhcp", "rollback": 120})
    assert any("CheckpointRollback" in c for c in calls)


def test_net_apply_skips_cert_when_uploaded(helper, settings):
    (settings.etc_dir / "cert.uploaded").write_text("", encoding="utf-8")
    fake, calls = nm_run()
    with mock.patch("subprocess.run", side_effect=fake), \
            mock.patch("subprocess.Popen"), mock.patch.object(helper, "generate_cert") as gen:
        helper.verb_net_apply({"method": "dhcp", "rollback": 120})
    gen.assert_not_called()


def test_net_apply_rejects_bad_busctl_output(helper, settings):
    def fake(argv, **kw):
        return ok("o \"/evil\"\n")
    with mock.patch("subprocess.run", side_effect=fake), mock.patch("subprocess.Popen") as popen, \
            mock.patch.object(helper, "generate_cert"):
        with pytest.raises(helper.HelperError):
            helper.verb_net_apply({"method": "dhcp", "rollback": 120})
    popen.assert_not_called()


def test_net_confirm(helper):
    with mock.patch("subprocess.run", return_value=ok()) as run:
        helper.verb_net_confirm({"checkpoint": "/org/freedesktop/NetworkManager/Checkpoint/7"})
    assert "CheckpointDestroy" in run.call_args.args[0]
    with pytest.raises(ValueError):
        helper.verb_net_confirm({"checkpoint": "/org/freedesktop/NetworkManager/Checkpoint/7x"})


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
    with mock.patch("subprocess.run", return_value=ok("PUB\n")):
        out = helper.verb_cert_install({"cert_pem": cert, "key_pem": key})
    assert out == {"restart_needed": True}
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
