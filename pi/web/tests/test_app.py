def test_root_redirects_to_login(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"


def test_static_css_served(client):
    r = client.get("/static/app.css")
    assert r.status_code == 200
    assert "text/css" in r.headers["content-type"]


import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from console_web import app as app_mod
from console_web import helper_client, status
from console_web.users import Role

PW = "correct-horse-battery"


def test_bootstrap_mounted_when_present(settings, tmp_path, monkeypatch):
    bs = tmp_path / "bootstrap5"
    (bs / "css").mkdir(parents=True)
    (bs / "css/bootstrap.min.css").write_text("body{}", encoding="utf-8")
    monkeypatch.setattr(app_mod, "BOOTSTRAP_DIR", bs)
    c = TestClient(app_mod.create_app(settings), base_url="https://testserver")
    r = c.get("/bootstrap/css/bootstrap.min.css")
    assert r.status_code == 200 and "text/css" in r.headers["content-type"]


def test_icons_mounted_when_present(settings, tmp_path, monkeypatch):
    icons = tmp_path / "icons"
    icons.mkdir()
    (icons / "MaterialIcons-Regular.woff2").write_bytes(b"wOF2")
    monkeypatch.setattr(app_mod, "ICONS_DIR", icons)
    c = TestClient(app_mod.create_app(settings), base_url="https://testserver")
    assert c.get("/icons/MaterialIcons-Regular.woff2").status_code == 200


def test_mounts_absent_without_packages(settings, tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod, "BOOTSTRAP_DIR", tmp_path / "nope")
    monkeypatch.setattr(app_mod, "ICONS_DIR", tmp_path / "nope2")
    c = TestClient(app_mod.create_app(settings), base_url="https://testserver")
    assert c.get("/bootstrap/css/bootstrap.min.css").status_code == 404
    assert c.get("/icons/MaterialIcons-Regular.woff2").status_code == 404


@pytest.fixture
def admin_client(settings, monkeypatch):
    def no_helper(verb, payload, settings):
        raise helper_client.HelperError("no helper in tests")
    monkeypatch.setattr(helper_client, "run", no_helper)
    monkeypatch.setattr(status, "collect", lambda: {"hostname": "x"})
    app = app_mod.create_app(settings)
    app.state.users.create("boss", PW, Role.ADMIN)
    c = TestClient(app, base_url="https://testserver")
    assert c.post("/login", data={"username": "boss", "password": PW},
                  follow_redirects=False).status_code == 303
    return c


PAGES = ["/status", "/ports", "/ports?edit=serial3", "/ports/serial3", "/housekeeping",
         "/account", "/settings", "/settings/ldap", "/users"]
# Ruling C: only what the browser loads (src=, <link href=) must stay on the Pi;
# an <a href> may point at the Pi's own https address (network confirm link).
EXTERNAL = re.compile(r"""(?:\bsrc\s*=|<link\b[^>]*\bhref\s*=)\s*["']?\s*(?:https?:)?//""",
                      re.I)


@pytest.mark.parametrize("path", PAGES)
def test_base_has_no_external_urls(admin_client, path):
    r = admin_client.get(path)
    assert r.status_code == 200, path
    assert not EXTERNAL.search(r.text), EXTERNAL.search(r.text).group(0)


def test_login_has_no_external_urls(client):
    assert not EXTERNAL.search(client.get("/login").text)


@pytest.mark.parametrize("path", ["/status", "/ports/serial3", "/settings"])
def test_theme_script_in_head(admin_client, path):
    text = admin_client.get(path).text
    tag = '<script src="/static/theme.js"></script>'
    assert tag in text and text.index(tag) < text.index("</head>")


def test_theme_script_in_head_login(client):
    text = client.get("/login").text
    tag = '<script src="/static/theme.js"></script>'
    assert tag in text and text.index(tag) < text.index("</head>")


def test_base_loads_bootstrap_and_icons(admin_client):
    text = admin_client.get("/status").text
    assert '<link rel="stylesheet" href="/bootstrap/css/bootstrap.min.css">' in text
    assert '<script src="/bootstrap/js/bootstrap.bundle.min.js"></script>' in text
    assert "offcanvas-lg" in text and 'class="material-icons"' in text
    # user menu: Account and a CSRF log-out form
    assert 'href="/account"' in text and 'action="/logout"' in text
    assert 'name="csrf"' in text


def test_bootstrap_symlinked_files_served(settings, tmp_path, monkeypatch):
    # Debian ships /usr/share/javascript/bootstrap5/css/* as symlinks to ../../../bootstrap-html.
    real = tmp_path / "bootstrap-html/css"
    real.mkdir(parents=True)
    (real / "bootstrap.min.css").write_text("body{}", encoding="utf-8")
    bs = tmp_path / "javascript/bootstrap5/css"
    bs.mkdir(parents=True)
    try:
        (bs / "bootstrap.min.css").symlink_to(real / "bootstrap.min.css")
    except OSError:
        pytest.skip("symlinks not permitted here")
    monkeypatch.setattr(app_mod, "BOOTSTRAP_DIR", bs.parent)
    c = TestClient(app_mod.create_app(settings), base_url="https://testserver")
    assert c.get("/bootstrap/css/bootstrap.min.css").status_code == 200
    # Traversal is covered by test_static_mounts_refuse_traversal (httpx would normalise "..").


# --- Path traversal on the /bootstrap and /icons mounts -------------------------------
# httpx (TestClient) normalises "." and ".." segments before sending, so these requests go
# straight to the ASGI app with a hand-built scope: raw_path is what the client sent and
# path is what uvicorn passes on (percent-decoded, dot segments kept). A recording wrapper
# proves the unnormalised path reached the app.
import asyncio
from urllib.parse import unquote

SECRET = "TOP-SECRET-SIBLING-FILE"
TRAVERSALS = [
    "/bootstrap/../secret.txt",
    "/bootstrap/%2e%2e/secret.txt",
    "/bootstrap/..%2fsecret.txt",
    "/bootstrap/..%5csecret.txt",
    "/bootstrap/css/%2e%2e/%2e%2e/secret.txt",
    "/icons/%2e%2e/secret.txt",
    "/icons/..%2fsecret.txt",
    "/icons/..%5csecret.txt",
]


def _asgi_get(app, raw: str):
    seen, out = [], {"status": None, "body": b""}

    async def wrapped(scope, receive, send):
        if scope["type"] == "http":
            seen.append(scope["path"])
        await app(scope, receive, send)

    async def run():
        sent = False

        async def receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": b"", "more_body": False}
            await asyncio.sleep(3600)

        async def send(msg):
            if msg["type"] == "http.response.start":
                out["status"] = msg["status"]
            elif msg["type"] == "http.response.body":
                out["body"] += msg.get("body", b"")

        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
                 "method": "GET", "scheme": "https", "path": unquote(raw),
                 "raw_path": raw.encode("ascii"), "root_path": "", "query_string": b"",
                 "headers": [(b"host", b"testserver")], "client": ("127.0.0.1", 1),
                 "server": ("testserver", 443)}
        await wrapped(scope, receive, send)

    asyncio.run(run())
    return out["status"], out["body"], seen


@pytest.mark.parametrize("raw", TRAVERSALS)
def test_static_mounts_refuse_traversal(settings, tmp_path, monkeypatch, raw):
    # Mount dirs, each with a secret file next to it (one level up).
    bs = tmp_path / "javascript/bootstrap5"
    (bs / "css").mkdir(parents=True)
    (bs / "css/bootstrap.min.css").write_text("body{}", encoding="utf-8")
    (tmp_path / "javascript/secret.txt").write_text(SECRET, encoding="utf-8")
    icons = tmp_path / "fonts/icons"
    icons.mkdir(parents=True)
    (icons / "MaterialIcons-Regular.woff2").write_bytes(b"wOF2")
    (tmp_path / "fonts/secret.txt").write_text(SECRET, encoding="utf-8")
    monkeypatch.setattr(app_mod, "BOOTSTRAP_DIR", bs)
    monkeypatch.setattr(app_mod, "ICONS_DIR", icons)
    app = app_mod.create_app(settings)
    # sanity: the mounts serve their own files through the same raw-scope path
    assert _asgi_get(app, "/bootstrap/css/bootstrap.min.css")[0] == 200
    assert _asgi_get(app, "/icons/MaterialIcons-Regular.woff2")[0] == 200
    status, body, seen = _asgi_get(app, raw)
    assert seen == [unquote(raw)] and (".." in seen[0])  # not normalised on the way in
    assert status == 404
    assert SECRET.encode() not in body


def test_login_page_hides_device_model(client, settings):
    # Three boards present: the model would be CON0148. Not for anonymous visitors.
    rs = settings.rs232_dir
    rs.mkdir(parents=True)
    for b in (1, 2, 3):
        (rs / f"b{b}p01").write_text("")
    text = client.get("/login").text
    assert "TKOC" in text and "CON01" not in text


WEB = Path(__file__).resolve().parents[1] / "console_web"
# style="..." (or style='...') whose value sets a colour or a background, and the old
# bgcolor=/color= attributes: fixed colours break dark mode (Review Focus 4).
INLINE_COLOUR = re.compile(
    r"""\bstyle\s*=\s*\\?(["'])(?:(?!\1).)*?\b(?:background|color)\b"""
    r"""|(?<![\w-])(?:bgcolor|color)\s*=\s*\\?["']""", re.I | re.S)


def test_no_inline_styles_with_colours():
    files = sorted((WEB / "templates").glob("*.html")) + sorted((WEB / "static").glob("*.js"))
    assert len(files) > 10
    bad = []
    for f in files:
        for m in INLINE_COLOUR.finditer(f.read_text(encoding="utf-8")):
            bad.append(f"{f.name}: {m.group(0)[:60]}")
    assert not bad, bad


def test_logo_and_tab_icon(client):
    """Every page extends base.html; without a session the sign-in page shows them too."""
    import re
    text = client.get("/login").text
    files = re.findall(r'(?:src|href)="(/static/[^"]+\.(?:svg|ico|png))"', text)
    assert len(files) == 5 and sum("tkoc-logo" in f for f in files) == 2
    for f in files:
        r = client.get(f)
        assert r.status_code == 200 and r.headers["content-type"].startswith("image/"), f
