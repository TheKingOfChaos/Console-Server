import sys
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB))
# hk_status.py: tools/ in the repo; /opt/console-web/tools on the Pi.
sys.path.insert(0, str(WEB / "tools"))
sys.path.insert(0, str(WEB.parents[1] / "tools"))


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("CONSOLE_WEB_ROOT", str(tmp_path))
    (tmp_path / "var/lib/console-web").mkdir(parents=True)
    (tmp_path / "etc/console-web").mkdir(parents=True)
    from console_web.config import get_settings
    return get_settings()


@pytest.fixture
def client(settings):
    from fastapi.testclient import TestClient
    from console_web.app import create_app
    return TestClient(create_app(settings), base_url="https://testserver")
