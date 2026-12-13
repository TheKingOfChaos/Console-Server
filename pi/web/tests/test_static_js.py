from pathlib import Path

import pytest

esprima = pytest.importorskip("esprima")  # dev venv only; not packaged in Debian

JS = sorted((Path(__file__).resolve().parents[1] / "console_web/static").glob("*.js"))


def test_js_present():
    assert JS


@pytest.mark.parametrize("path", JS, ids=lambda p: p.name)
def test_js_parses(path):
    esprima.parseScript(path.read_text(encoding="utf-8"))
