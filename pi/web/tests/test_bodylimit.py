"""Large requests are refused before the form parser sees them (CVE-2026-42561)."""
import asyncio

import pytest

from console_web.bodylimit import MAX_BODY, BodyLimit
from console_web.routes_settings import MAX_PEM

FORM = {"content-type": "application/x-www-form-urlencoded"}


@pytest.fixture
def no_parser(monkeypatch):
    from starlette.requests import Request

    async def boom(*a, **kw):
        raise AssertionError("the form was parsed")
    monkeypatch.setattr(Request, "_get_form", boom)


def many_headers(size):
    return b"--B\r\n" + b"X: y\r\n" * (size // 6) + b"\r\nx\r\n--B--\r\n"


def test_too_large_is_refused_without_login_and_not_parsed(client, no_parser):
    r = client.post("/login", content=many_headers(MAX_BODY + 100),
                    headers={"content-type": "multipart/form-data; boundary=B"})
    assert r.status_code == 413


def test_too_large_without_content_length(client, no_parser):
    def chunks():
        for _ in range(MAX_BODY // 1000 + 2):
            yield b"a" * 1000
    r = client.post("/login", content=chunks(), headers=FORM)
    assert "content-length" not in r.request.headers
    assert r.status_code == 413


def test_exactly_the_limit_reaches_the_form(client):
    body = b"username=x&password=y&z="
    r = client.post("/login", content=body + b"a" * (MAX_BODY - len(body)), headers=FORM)
    assert r.status_code == 401


def test_largest_certificate_form_fits():
    from urllib.parse import urlencode
    line = "+/" + "A" * 60 + "+/\r\n"  # more escapes than a real PEM line has
    pem = (line * (MAX_PEM // len(line) + 1))[:MAX_PEM]
    assert len(urlencode({"csrf": "x" * 64, "cert_pem": pem, "key_pem": pem})) < MAX_BODY


def run(messages, headers=(), limit=10):
    """Feed messages to BodyLimit; returns (what the app received, what was sent, messages left)."""
    got, sent, left = [], [], list(messages)

    async def app(scope, receive, send):
        got.append(await receive())
        if left:
            got.append(await receive())

    async def receive():
        return left.pop(0)

    async def send(m):
        sent.append(m)
    asyncio.run(BodyLimit(app, limit)({"type": "http", "headers": list(headers)}, receive, send))
    return got, sent, left


def test_declared_length_is_refused_before_reading():
    got, sent, left = run([{"type": "http.request", "body": b"x"}], [(b"content-length", b"11")])
    assert not got and len(left) == 1 and sent[0]["status"] == 413


def test_stops_reading_at_the_limit():
    part = {"type": "http.request", "body": b"123456", "more_body": True}
    got, sent, left = run([part] * 5)
    assert not got and len(left) == 3 and sent[0]["status"] == 413


def test_body_is_passed_on_whole_and_disconnect_still_arrives():
    got, sent, _ = run([{"type": "http.request", "body": b"1234", "more_body": True},
                        {"type": "http.request", "body": b"567"}, {"type": "http.disconnect"}])
    assert got == [{"type": "http.request", "body": b"1234567", "more_body": False}, {"type": "http.disconnect"}]
    assert not sent


def test_client_that_leaves_never_reaches_the_app():
    got, sent, _ = run([{"type": "http.request", "body": b"1", "more_body": True}, {"type": "http.disconnect"}])
    assert not got and not sent
