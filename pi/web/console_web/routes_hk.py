"""Housekeeping page (Viewer+), board data API, commands and board numbers (Admin)."""
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Path, Request

from . import audit, auth, housekeeping
from .users import Role, User


BoardId = Annotated[str, Path(pattern="^[0-9a-f]{4}$")]
SerialNo = Annotated[str, Path(pattern="^TKOC-([A-Z]1?|48|32)-[0-9]{4}$")]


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

    # Board numbers. These come before /{addr}/{cmd}, which would match them too.
    def configure(request: Request, s: auth.Session, *args: str):
        fields = dict(cmd=args[0], args=" ".join(args[1:]), ip=auth.client_ip(request))
        try:
            out = housekeeping.configure(*args, hk=app.state.settings.hk_status)
        except housekeeping.HkCommandError as e:
            audit.event("hk_board", s.user.username, result="failed", **fields)
            raise HTTPException(status_code=502, detail=str(e))
        audit.event("hk_board", s.user.username, result="ok", **fields)
        return out

    @app.post("/api/housekeeping/boards/scan", include_in_schema=False)
    def hk_scan(request: Request, s: auth.Session = Depends(admin_csrf)):
        return configure(request, s, "list")

    @app.post("/api/housekeeping/boards/{board}/blink", include_in_schema=False)
    def hk_blink(request: Request, board: BoardId, s: auth.Session = Depends(admin_csrf)):
        return configure(request, s, "blink", board)

    @app.post("/api/housekeeping/boards/{board}/number/{number}", include_in_schema=False)
    def hk_number(request: Request, number: Literal["1", "2", "3"], board: BoardId,
                  s: auth.Session = Depends(admin_csrf)):
        return configure(request, s, "set-board", board, number)

    @app.post("/api/housekeeping/boards/{board}/swap/{other}", include_in_schema=False)
    def hk_swap(request: Request, board: BoardId, other: BoardId,
                s: auth.Session = Depends(admin_csrf)):
        return configure(request, s, "swap-boards", board, other)

    @app.post("/api/housekeeping/boards/{board}/serial/{serial}", include_in_schema=False)
    def hk_serial(request: Request, board: BoardId, serial: SerialNo,
                  s: auth.Session = Depends(admin_csrf)):
        return configure(request, s, "set-serial", board, serial)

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
