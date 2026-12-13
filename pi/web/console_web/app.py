from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .config import Settings, get_settings

PKG = Path(__file__).resolve().parent
XTERM_DIR = Path("/usr/share/javascript/xterm")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Console server", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.templates = Jinja2Templates(directory=str(PKG / "templates"))
    app.mount("/static", StaticFiles(directory=str(PKG / "static")), name="static")
    if XTERM_DIR.is_dir():
        app.mount("/xterm", StaticFiles(directory=str(XTERM_DIR)), name="xterm")

    @app.get("/", include_in_schema=False)
    def index(request: Request):
        # Later tasks: redirect to /status when a session exists.
        return RedirectResponse("/login", status_code=303)

    return app
