import asyncio
import logging
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from console_web import serve


@pytest.mark.parametrize("header, host", [
    ("10.132.0.132", "10.132.0.132"),
    ("10.132.0.132:80", "10.132.0.132"),
    ("console.local", "console.local"),
    ("Console-1.example.com:8080", "Console-1.example.com"),
    ("[fe80::1]:80", "[fe80::1]"),
    ("[::1]", "[::1]"),
])
def test_redirect_host_accepts(header, host):
    assert serve.redirect_host(header) == host


@pytest.mark.parametrize("header", [
    None, "", "evil.com/x", "a b", "a\r\nSet-Cookie: x=1", "host:abc", "-bad.com",
    "[not-ip]:80", "a" * 300, "x@y", "host:80:90", "a..b",
])
def test_redirect_host_rejects(header):
    assert serve.redirect_host(header) is None


def call(app, headers, path="/x?y=1"):
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(msg):
        sent.append(msg)

    scope = {"type": "http", "method": "GET", "path": path, "raw_path": path.encode(),
             "query_string": b"", "headers": [(k.encode(), v.encode()) for k, v in headers]}
    asyncio.run(app(scope, receive, send))
    start = sent[0]
    return start["status"], {k.decode(): v.decode() for k, v in start["headers"]}


def test_redirect_app_sends_to_https_root():
    status, headers = call(serve.redirect_app, [("host", "10.132.0.132:80")])
    assert status == 301
    assert headers["location"] == "https://10.132.0.132/"


def test_redirect_app_bad_host_is_400():
    status, headers = call(serve.redirect_app, [("host", "evil\r\nx: y")])
    assert status == 400
    assert "location" not in headers


def test_redirect_app_missing_host_is_400():
    status, _ = call(serve.redirect_app, [])
    assert status == 400


def call_full(app, path, method="GET", headers=(), raw_path=None):
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(msg):
        sent.append(msg)

    scope = {"type": "http", "method": method, "path": path, "query_string": b"",
             "headers": [(k.encode(), v.encode()) for k, v in headers]}
    scope["raw_path"] = path.encode() if raw_path is None else raw_path
    asyncio.run(app(scope, receive, send))
    start = sent[0]
    body = b"".join(m.get("body", b"") for m in sent[1:])
    return start["status"], {k.decode(): v.decode() for k, v in start["headers"]}, body


@pytest.fixture
def webroot(tmp_path):
    d = tmp_path / "webroot" / ".well-known" / "acme-challenge"
    d.mkdir(parents=True)
    return tmp_path / "webroot"


CH = "/.well-known/acme-challenge/"


def test_challenge_served_without_host(webroot):
    (webroot / ".well-known/acme-challenge/tok_en-1").write_bytes(b"tok.thumb")
    app = serve.make_redirect_app(webroot)
    status, headers, body = call_full(app, CH + "tok_en-1")
    assert status == 200 and body == b"tok.thumb"
    assert headers["content-type"] == "text/plain"
    assert headers["content-length"] == "9"


def test_challenge_head_has_no_body(webroot):
    (webroot / ".well-known/acme-challenge/tok").write_bytes(b"abc")
    status, headers, body = call_full(serve.make_redirect_app(webroot), CH + "tok", method="HEAD")
    assert status == 200 and body == b"" and headers["content-length"] == "3"


def test_challenge_other_method_404(webroot):
    (webroot / ".well-known/acme-challenge/tok").write_bytes(b"abc")
    status, _, _ = call_full(serve.make_redirect_app(webroot), CH + "tok", method="POST")
    assert status == 404


def test_challenge_missing_404(webroot):
    status, headers, body = call_full(serve.make_redirect_app(webroot), CH + "nope")
    assert status == 404 and body == b"Not found\n"
    assert headers["content-type"] == "text/plain"


@pytest.mark.parametrize("path", [
    CH + "../../etc/passwd", CH + "%2e%2e%2fx", CH + "a/b", CH + "a" * 129, CH, CH + "a.b",
])
def test_challenge_bad_tokens_404(webroot, path):
    (webroot / ".well-known/acme-challenge/a").write_bytes(b"x")
    status, _, _ = call_full(serve.make_redirect_app(webroot), path)
    assert status == 404


def test_challenge_uses_raw_path(webroot):
    (webroot / ".well-known/acme-challenge/tok").write_bytes(b"x")
    app = serve.make_redirect_app(webroot)
    status, _, _ = call_full(app, CH + "tok", raw_path=(CH + "%74ok").encode())
    assert status == 404


def test_challenge_symlink_404(webroot, tmp_path):
    target = tmp_path / "secret"
    target.write_bytes(b"secret")
    try:
        (webroot / ".well-known/acme-challenge/link").symlink_to(target)
    except OSError:
        pytest.skip("symlinks not permitted here")
    status, _, body = call_full(serve.make_redirect_app(webroot), CH + "link")
    assert status == 404 and body == b"Not found\n"


def test_challenge_size_limit(webroot):
    d = webroot / ".well-known/acme-challenge"
    (d / "ok").write_bytes(b"a" * 4096)
    (d / "big").write_bytes(b"a" * 4097)
    app = serve.make_redirect_app(webroot)
    assert call_full(app, CH + "ok")[0] == 200
    assert call_full(app, CH + "big")[0] == 404


def test_challenge_directory_404(webroot):
    (webroot / ".well-known/acme-challenge/adir").mkdir()
    assert call_full(serve.make_redirect_app(webroot), CH + "adir")[0] == 404


def test_new_app_still_redirects_other_paths(webroot):
    app = serve.make_redirect_app(webroot)
    status, headers, _ = call_full(app, "/", headers=[("host", "10.0.0.1")])
    assert status == 301 and headers["location"] == "https://10.0.0.1/"
    assert call_full(app, "/x")[0] == 400


def test_configs(settings):
    https, http = serve.make_configs(settings, app=object())
    assert https.port == 443 and http.port == 80
    assert https.ssl_certfile == str(settings.cert_file)
    assert https.ssl_keyfile == str(settings.key_file)
    assert https.access_log is False and http.access_log is False
    assert https.proxy_headers is False and http.proxy_headers is False
    assert http.app is not serve.redirect_app and callable(http.app)
    assert https.server_header is False


def test_start_ssh_without_key_returns_none(settings, caplog):
    with caplog.at_level("INFO"):
        assert serve.start_ssh(object(), settings) is None
    lines = [r for r in caplog.records if "ssh disabled" in r.getMessage()]
    assert len(lines) == 1 and lines[0].getMessage().startswith("ssh disabled: ")
    assert lines[0].levelno == logging.WARNING


def test_start_ssh_with_key(settings):
    import asyncssh
    from console_web import sshserver
    key = asyncssh.generate_private_key("ssh-ed25519")
    settings.ssh_host_key.write_bytes(key.export_private_key())
    listeners = serve.start_ssh(object(), settings)
    assert isinstance(listeners, sshserver.ListenerSet)
    assert listeners.ctx.app is not None


def test_start_ssh_reads_key_through_sshserver(settings, monkeypatch):
    from console_web import sshserver
    seen = []
    monkeypatch.setattr(sshserver, "read_host_key", lambda path: seen.append(path) or "KEY")
    listeners = serve.start_ssh(object(), settings)
    assert seen == [settings.ssh_host_key] and listeners.host_key == "KEY"


_FRESH = """
import sys, types
import asyncssh_key_path as k
from console_web import serve
st = types.SimpleNamespace(ssh_host_key=k.PATH)
print(type(serve.start_ssh(object(), st)).__name__)
"""


def test_start_ssh_import_emits_no_cryptography_warnings(tmp_path):
    """In a fresh interpreter (asyncssh not yet imported) every warning is shown."""
    import asyncssh
    key = tmp_path / "key"
    key.write_bytes(asyncssh.generate_private_key("ssh-ed25519").export_private_key())
    (tmp_path / "asyncssh_key_path.py").write_text(f"PATH = {str(key)!r}\n", encoding="utf-8")
    web = Path(serve.__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(web), str(tmp_path)]))
    r = subprocess.run([sys.executable, "-W", "always", "-c", _FRESH], env=env,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "ListenerSet"
    assert "Warning" not in r.stderr, r.stderr


class _FakeServer:
    started = True
    should_exit = False
    served = []

    def __init__(self, c):
        pass

    async def serve(self):
        _FakeServer.served.append(self)
        while not self.should_exit:
            await asyncio.sleep(0.01)


def _run_until_sigterm(settings):
    if not hasattr(signal, "SIGTERM") or os.name == "nt":
        pytest.skip("needs POSIX signals")

    async def go():
        loop = asyncio.get_running_loop()
        loop.call_later(0.1, lambda: os.kill(os.getpid(), signal.SIGTERM))
        return await serve._run([object(), object()], object(), settings)
    return asyncio.run(go())


def test_run_closes_ssh_listeners_on_exit(settings, monkeypatch):
    closed = []

    class Fake:
        async def run(self):
            await asyncio.sleep(3600)

        async def close(self):
            closed.append(True)

    _FakeServer.served = []
    monkeypatch.setattr(serve, "_Server", _FakeServer)
    monkeypatch.setattr(serve, "start_ssh", lambda app, st: Fake())
    assert _run_until_sigterm(settings) == 0
    assert closed == [True]
    assert len(_FakeServer.served) == 2


def test_run_serves_web_when_ssh_disabled(settings, monkeypatch):
    _FakeServer.served = []
    monkeypatch.setattr(serve, "_Server", _FakeServer)
    monkeypatch.setattr(serve, "start_ssh", lambda app, st: None)
    assert _run_until_sigterm(settings) == 0
    assert len(_FakeServer.served) == 2
