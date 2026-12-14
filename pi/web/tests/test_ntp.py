import subprocess

import pytest

from console_web import ntp


def test_validate_servers():
    assert ntp.validate_servers([" NTP1.Example.DK ", "", "10.0.0.1", "2001:db8::1"]) == [
        "ntp1.example.dk", "10.0.0.1", "2001:db8::1"]
    for bad in (["a b"], ["x;rm"], [f"n{i}.dk" for i in range(6)], ["-x.dk"], ["a..dk"], ["a" * 64 + ".dk"]):
        with pytest.raises(ValueError):
            ntp.validate_servers(bad)


def test_dropin_roundtrip(settings):
    assert ntp.current_servers(settings) == []
    settings.ntp_dropin.parent.mkdir(parents=True)
    settings.ntp_dropin.write_text(ntp.dropin_text(["a.dk", "10.0.0.1"]))
    assert ntp.current_servers(settings) == ["a.dk", "10.0.0.1"]


def test_dropin_text():
    assert ntp.dropin_text(["a.dk"]) == "# Written by console-web. Edit on the Settings page.\n[Time]\nNTP=a.dk\n"


def test_parse_timesync():
    text = "       Server: 155.4.55.243 (2.debian.pool.ntp.org)\n      Stratum: 2\n       Offset: +880us\n"
    assert ntp.parse_timesync(text) == {"server": "155.4.55.243 (2.debian.pool.ntp.org)", "stratum": "2", "offset": "+880us"}
    assert ntp.parse_timesync("garbage") == {}


def test_status():
    def run(argv, **kw):
        out = "yes\n" if "show" in argv else "       Server: 1.2.3.4 (x)\n"
        return subprocess.CompletedProcess(argv, 0, stdout=out, stderr="")
    assert ntp.status(run) == {"synced": True, "server": "1.2.3.4 (x)"}


def test_status_error():
    def run(argv, **kw):
        raise OSError("no timedatectl")
    assert ntp.status(run) == {"synced": None}
