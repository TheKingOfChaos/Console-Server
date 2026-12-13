from pathlib import Path

import pytest

esprima = pytest.importorskip("esprima")  # dev venv only; not packaged in Debian

JS = sorted((Path(__file__).resolve().parents[1] / "console_web/static").glob("*.js"))


def test_js_present():
    assert JS


@pytest.mark.parametrize("path", JS, ids=lambda p: p.name)
def test_js_parses(path):
    esprima.parseScript(path.read_text(encoding="utf-8"))


def test_theme_js_parses():
    path = Path(__file__).resolve().parents[1] / "console_web/static/theme.js"
    src = path.read_text(encoding="utf-8")
    esprima.parseScript(src)
    assert "cw-theme" in src and "data-bs-theme" in src


def test_app_js_confirm_and_countdown_hooks():
    src = (Path(__file__).resolve().parents[1] / "console_web/static/app.js").read_text(encoding="utf-8")
    # modal when Bootstrap is there, the browser's confirm() otherwise; OK posts the same form
    assert "window.bootstrap.Modal" in src and "window.confirm(f.dataset.confirm)" in src
    assert "HTMLFormElement.prototype.submit.call(f)" in src
    # the bar counts down from the server's remaining seconds
    assert "el.dataset.remaining" in src and ".cw-countdown .progress-bar" in src
