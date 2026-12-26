"""Refuse large requests before anything parses them.

Debian 13's python-multipart has no limit on the headers inside a form (CVE-2026-42561), and a form is
parsed before the login is checked: one 60 MB request took over 1 GB of memory. The largest form we have is
the certificate upload, two PEM files of at most 64 KiB each."""

MAX_BODY = 256 * 1024
_TEXT = b"Request too large\n"


class BodyLimit:
    """ASGI middleware: reads the body, at most `limit` bytes, and only then calls the app."""

    def __init__(self, app, limit: int = MAX_BODY):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        for name, value in scope["headers"]:
            if name == b"content-length" and value.isdigit() and int(value[:20]) > self.limit:
                await self._refuse(send)
                return
        body = bytearray()  # Content-Length can be missing (chunked), so count as well
        while True:
            message = await receive()
            if message["type"] != "http.request":  # the client has gone
                return
            body += message.get("body", b"")
            if len(body) > self.limit:
                await self._refuse(send)
                return
            if not message.get("more_body", False):
                break
        replay = [{"type": "http.request", "body": bytes(body), "more_body": False}]

        async def receive_again():
            return replay.pop() if replay else await receive()

        await self.app(scope, receive_again, send)

    @staticmethod
    async def _refuse(send):
        await send({"type": "http.response.start", "status": 413,
                    "headers": [(b"content-type", b"text/plain"), (b"connection", b"close"),
                                (b"content-length", str(len(_TEXT)).encode())]})
        await send({"type": "http.response.body", "body": _TEXT})
