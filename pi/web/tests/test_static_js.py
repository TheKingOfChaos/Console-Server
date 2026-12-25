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
    # ...as a share of the whole rollback window, not of the seconds left at page load
    assert "el.dataset.total" in src and "left / total" in src


def test_app_js_board_identity_and_sensor_fault():
    src = (Path(__file__).resolve().parents[1] / "console_web/static/app.js").read_text(encoding="utf-8")
    # fw 0x03 boards show their USERROW revision and U35 state; STATUS2 alone is a sensor fault
    assert 'row("Hardware"' in src and 'b.u35 === "missing"' in src
    assert '"sensor fault"' in src


def test_app_js_feeds_and_lost_supply():
    src = (Path(__file__).resolve().parents[1] / "console_web/static/app.js").read_text(encoding="utf-8")
    # a lost 24 V supply is not a sensor fault; both off is a board fed over the chain
    assert '"24 V supply lost"' in src and src.index('"24 V supply lost"') < src.index('"sensor fault"')
    assert 'row("24 V supplies"' in src and '"none on this board"' in src


def test_app_js_certificate_row_and_acme_polling():
    src = (Path(__file__).resolve().parents[1] / "console_web/static/app.js").read_text(encoding="utf-8")
    assert 'row("Certificate"' in src and "days_left < 14" in src and "days_left < 0" in src
    assert "/api/acme/status" in src and "3000" in src
