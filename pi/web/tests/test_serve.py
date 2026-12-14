import asyncio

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


def test_configs(settings):
    https, http = serve.make_configs(settings, app=object())
    assert https.port == 443 and http.port == 80
    assert https.ssl_certfile == str(settings.cert_file)
    assert https.ssl_keyfile == str(settings.key_file)
    assert https.access_log is False and http.access_log is False
    assert https.proxy_headers is False and http.proxy_headers is False
    assert http.app is serve.redirect_app
    assert https.server_header is False


def test_start_ssh_without_key_returns_none(settings, caplog):
    with caplog.at_level("INFO"):
        assert serve.start_ssh(object(), settings) is None
    lines = [r.getMessage() for r in caplog.records if "ssh disabled" in r.getMessage()]
    assert len(lines) == 1 and lines[0].startswith("ssh disabled: ")


def test_start_ssh_with_key(settings):
    import asyncssh
    from console_web import sshserver
    key = asyncssh.generate_private_key("ssh-ed25519")
    settings.ssh_host_key.write_bytes(key.export_private_key())
    listeners = serve.start_ssh(object(), settings)
    assert isinstance(listeners, sshserver.ListenerSet)
    assert listeners.ctx.app is not None


def test_run_survives_ssh_failure_and_closes_listeners(settings, monkeypatch):
    closed = []

    class Fake:
        async def run(self):
            await asyncio.sleep(3600)

        async def close(self):
            closed.append(True)

    class S:
        started = True
        should_exit = False

        def __init__(self, c):
            pass

        async def serve(self):
            while not self.should_exit:
                await asyncio.sleep(0.01)

    monkeypatch.setattr(serve, "_Server", S)
    monkeypatch.setattr(serve, "start_ssh", lambda app, st: Fake())

    async def go():
        loop = asyncio.get_running_loop()
        loop.call_later(0.1, lambda: __import__("os").kill(__import__("os").getpid(), __import__("signal").SIGTERM))
        return await serve._run([object()], object(), settings)

    if not hasattr(__import__("signal"), "SIGTERM") or __import__("os").name == "nt":
        pytest.skip("needs POSIX signals")
    assert asyncio.run(go()) == 0
    assert closed == [True]
