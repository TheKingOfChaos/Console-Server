"""Housekeeping page (Viewer+), board data API and commands (Admin)."""
from fastapi import Depends, HTTPException, Request

from . import audit, auth, housekeeping
from .users import Role, User


def register(app, page) -> None:
    viewer = auth.require(Role.VIEWER)
    admin_only = auth.require(Role.ADMIN)

    def admin_csrf(user: User = Depends(admin_only),
                   s: auth.Session = Depends(auth.verify_csrf)) -> auth.Session:
        return s

    @app.get("/housekeeping", include_in_schema=False)
    def hk_page(request: Request, user: User = Depends(viewer),
                s: auth.Session = Depends(auth.current_session)):
        return page(request, "housekeeping.html", user=s.user, csrf=s.csrf)

    @app.get("/api/housekeeping", include_in_schema=False)
    def hk_api(user: User = Depends(auth.require_poll(Role.VIEWER))):
        return housekeeping.read_boards(hk=app.state.settings.hk_status)

    @app.post("/api/housekeeping/{addr}/{cmd}", include_in_schema=False)
    def hk_command(addr: str, cmd: str, request: Request,
                   s: auth.Session = Depends(admin_csrf)):
        if addr not in housekeeping.ADDRS or cmd not in housekeeping.COMMANDS:
            raise HTTPException(status_code=404, detail="not found")
        ip = auth.client_ip(request)
        try:
            housekeeping.send_command(addr, cmd, hk=app.state.settings.hk_status)
        except housekeeping.HkCommandError as e:
            audit.event("hk_command", s.user.username, addr=addr, cmd=cmd,
                        result="failed", ip=ip)
            raise HTTPException(status_code=502, detail=str(e))
        audit.event("hk_command", s.user.username, addr=addr, cmd=cmd,
                    result="ok", ip=ip)
        return {"ok": True}
