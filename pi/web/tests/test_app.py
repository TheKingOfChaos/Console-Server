def test_root_redirects_to_login(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"


def test_static_css_served(client):
    r = client.get("/static/app.css")
    assert r.status_code == 200
    assert "text/css" in r.headers["content-type"]


import re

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


PAGES = ["/status", "/ports", "/ports?edit=b1p03", "/ports/b1p03", "/housekeeping",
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


@pytest.mark.parametrize("path", ["/status", "/ports/b1p03", "/settings"])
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
    assert c.get("/bootstrap/../bootstrap-html/css/bootstrap.min.css").status_code == 404
