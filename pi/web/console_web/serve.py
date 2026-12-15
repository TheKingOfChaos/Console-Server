"""Entry point of console-web.service: HTTPS app on 443 plus an HTTP→HTTPS redirect on 80.

No access log (the IP-change confirm URL carries a token) and no proxy headers
(nothing sits in front of us; client addresses come from the socket).
"""
import asyncio
import contextlib
import ipaddress
import logging
import os
import re
import signal
import stat

import uvicorn

from .config import get_settings

log = logging.getLogger(__name__)
HTTPS_PORT = 443
HTTP_PORT = 80
_LABEL = re.compile(r"^(?!-)[A-Za-z0-9-]{1,63}(?<!-)$")


def redirect_host(header):
    """Host header without port, if it is a plain hostname or IP address; else None."""
    if not header or len(header) > 260:
        return None
    if header.startswith("["):
        addr, sep, rest = header[1:].partition("]")
        if not sep or (rest and not re.fullmatch(r":\d{1,5}", rest)):
            return None
        try:
            ipaddress.IPv6Address(addr)
        except ValueError:
            return None
        return f"[{addr}]"
    host, sep, port = header.partition(":")
    if sep and not re.fullmatch(r"\d{1,5}", port):
        return None
    if len(host) > 253 or not all(_LABEL.match(x) for x in host.split(".")):
        return None
    return host


async def redirect_app(scope, receive, send):
    """Minimal ASGI app: every request → 301 https://<host>/."""
    if scope["type"] == "websocket":
        await send({"type": "websocket.close", "code": 1008})
        return
    if scope["type"] != "http":
        return
    raw = dict(scope.get("headers") or []).get(b"host", b"")
    host = redirect_host(raw.decode("latin-1"))
    if host is None:
        await send({"type": "http.response.start", "status": 400,
                    "headers": [(b"content-type", b"text/plain"), (b"content-length", b"12")]})
        await send({"type": "http.response.body", "body": b"Bad request\n"})
        return
    await send({"type": "http.response.start", "status": 301,
                "headers": [(b"location", f"https://{host}/".encode()),
                            (b"content-length", b"0")]})
    await send({"type": "http.response.body", "body": b""})


_CHALLENGE_PREFIX = b"/.well-known/acme-challenge/"
_TOKEN = re.compile(rb"[A-Za-z0-9_-]{1,128}")
_MAX_CHALLENGE = 4096


def _read_challenge(directory, token):
    """Contents of a regular, non-symlink file of at most 4 KiB, else None."""
    path = os.path.join(directory, token)
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    try:
        if not nofollow and stat.S_ISLNK(os.lstat(path).st_mode):
            return None
        fd = os.open(path, os.O_RDONLY | nofollow)
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        data = os.read(fd, _MAX_CHALLENGE + 1)
    except OSError:
        return None
    finally:
        os.close(fd)
    return data if len(data) <= _MAX_CHALLENGE else None


def make_redirect_app(webroot):
    """Port-80 app: ACME HTTP-01 challenge files from webroot, everything else redirect_app."""
    directory = os.path.join(str(webroot), ".well-known", "acme-challenge")

    async def app(scope, receive, send):
        if scope["type"] != "http":
            await redirect_app(scope, receive, send)
            return
        raw = scope.get("raw_path")
        if raw is None:
            raw = scope["path"].encode("utf-8", "surrogateescape")
        if not raw.startswith(_CHALLENGE_PREFIX):
            await redirect_app(scope, receive, send)
            return
        method = scope["method"]
        token = raw[len(_CHALLENGE_PREFIX):]
        data = None
        if method in ("GET", "HEAD") and _TOKEN.fullmatch(token):
            data = _read_challenge(directory, token.decode("ascii"))
        status, body = (200, data) if data is not None else (404, b"Not found\n")
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"text/plain"),
                                (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": b"" if method == "HEAD" else body})

    return app


def make_configs(settings, app):
    common = dict(host="0.0.0.0", access_log=False, proxy_headers=False, server_header=False,
                  use_colors=False, timeout_graceful_shutdown=5)
    https = uvicorn.Config(app, port=HTTPS_PORT, ssl_certfile=str(settings.cert_file),
                           ssl_keyfile=str(settings.key_file), **common)
    http = uvicorn.Config(make_redirect_app(settings.acme_webroot), port=HTTP_PORT, lifespan="off", **common)
    return https, http


class _Server(uvicorn.Server):
    """Two servers share one loop: signals are handled once in main(), not per server."""

    def install_signal_handlers(self):  # uvicorn < 0.29
        pass

    @contextlib.contextmanager
    def capture_signals(self):  # uvicorn >= 0.29
        yield


def start_ssh(app, settings):
    """The per-port SSH ListenerSet, or None (one log line) if it cannot be set up.
    SSH problems must never stop the web servers."""
    try:
        # asyncssh only through sshserver: its import silences cryptography's warnings.
        from .sshserver import ListenerSet, SshContext, read_host_key
        return ListenerSet(SshContext(app), read_host_key(settings.ssh_host_key))
    except Exception as e:
        log.warning("ssh disabled: %s", e)
        return None


async def _run(configs, app=None, settings=None):
    servers = [_Server(c) for c in configs]
    loop = asyncio.get_running_loop()

    def stop():
        for s in servers:
            s.should_exit = True

    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop)
    tasks = [asyncio.create_task(s.serve()) for s in servers]
    listeners = ssh_task = None
    if app is not None:
        listeners = start_ssh(app, settings)
        if listeners is not None:
            ssh_task = asyncio.create_task(listeners.run())
    # If one server stops (e.g. cannot bind), stop the other too and exit non-zero.
    done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    stop()
    await asyncio.gather(*tasks, return_exceptions=True)
    if ssh_task is not None:
        ssh_task.cancel()
        await asyncio.gather(ssh_task, return_exceptions=True)
        try:
            await listeners.close()
        except Exception:
            log.debug("ssh: close failed", exc_info=True)
    return 0 if all(s.should_exit and s.started for s in servers) else 1


def main():
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    from .app import create_app
    settings = get_settings()
    app = create_app(settings)
    raise SystemExit(asyncio.run(_run(make_configs(settings, app), app, settings)))


if __name__ == "__main__":
    main()
