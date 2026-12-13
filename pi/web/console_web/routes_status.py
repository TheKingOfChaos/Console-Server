"""Status page (Viewer+), polled by static/app.js."""
from fastapi import Depends, Request

from . import auth, status
from .users import Role, User


def register(app, page) -> None:
    viewer = auth.require(Role.VIEWER)

    @app.get("/status", include_in_schema=False)
    def status_page(request: Request, user: User = Depends(viewer),
                    s: auth.Session = Depends(auth.current_session)):
        return page(request, "status.html", user=s.user, csrf=s.csrf)

    @app.get("/api/status", include_in_schema=False)
    def status_api(user: User = Depends(auth.require_poll(Role.VIEWER))):
        return status.collect()
