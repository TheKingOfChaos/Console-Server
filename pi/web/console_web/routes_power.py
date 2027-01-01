"""Power page: readings (Viewer+), switching (Operator+), names and settings (Admin)."""
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Path, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse

from . import audit, auth, power, validate
from .users import Role, User

Board = Annotated[int, Path(ge=1, le=4)]


def register(app, page) -> None:
    viewer = auth.require(Role.VIEWER)
    settings = app.state.settings

    def with_csrf(role: Role):
        def dep(user: User = Depends(auth.require(role)), s: auth.Session = Depends(auth.verify_csrf)) -> auth.Session:
            return s
        return dep
    operator_csrf, admin_csrf = with_csrf(Role.OPERATOR), with_csrf(Role.ADMIN)

    def do(request: Request, s: auth.Session, action: str, fields: dict, call):
        fields = dict(fields, ip=auth.client_ip(request))
        try:
            out = call()
        except power.PowerError as e:
            audit.event(action, s.user.username, result="failed", **fields)
            raise HTTPException(status_code=502, detail=str(e))
        audit.event(action, s.user.username, result="ok", **fields)
        return out

    @app.get("/power", include_in_schema=False)
    def power_page(request: Request, user: User = Depends(viewer), s: auth.Session = Depends(auth.current_session)):
        # Without a known board, look now: opening /power finds a new board at once.
        if not power.load(settings) and not app.state.power.scan():
            return RedirectResponse("/status", status_code=303)
        return page(request, "power.html", user=s.user, csrf=s.csrf)

    @app.get("/api/power", include_in_schema=False)
    def power_api(user: User = Depends(auth.require_poll(Role.VIEWER))):
        return power.read_boards(settings)

    @app.post("/api/power/{board}/blink", include_in_schema=False)
    def power_blink(request: Request, board: Board, s: auth.Session = Depends(operator_csrf)):
        do(request, s, "power_blink", {"board": board}, lambda: power.blink(settings, board))
        return {"ok": True}

    @app.post("/api/power/{board}/forget", include_in_schema=False)
    def power_forget(request: Request, board: Board, s: auth.Session = Depends(admin_csrf)):
        do(request, s, "power_forget", {"board": board}, lambda: power.forget(settings, board))
        app.state.power.forgotten()
        return {"ok": True}

    @app.post("/api/power/{board}/{output}/{action}", include_in_schema=False)
    def power_switch(request: Request, board: Board, output: Annotated[int, Path(ge=1, le=32)],
                     action: Literal["on", "off", "cycle"], s: auth.Session = Depends(operator_csrf)):
        if output > power.size(settings, board):
            raise HTTPException(status_code=404, detail="no such output")
        name = power.load(settings).get(board, [""] * 32)[output - 1]
        do(request, s, "power", {"board": board, "output": output, "name": name, "cmd": action},
           lambda: power.switch(settings, board, [output], action))
        return {"ok": True}

    # ---- names and settings of one board (Admin)
    def setup_page(request, s, board, status=200, form=None, **ctx):
        if form is None:
            now = next((b for b in power.read_boards(settings)["boards"] if b["board"] == board), None)
            if now is None:
                return RedirectResponse("/power", status_code=303)
            form = {**now, "silent": "error" in now or bool(now.get("missing"))}
        return page(request, "power_setup.html", status, user=s.user, csrf=s.csrf, board=board, form=form, **ctx)

    @app.get("/power/{board}/setup", include_in_schema=False)
    def setup_form(request: Request, board: Board, saved: int = 0, user: User = Depends(auth.require(Role.ADMIN)),
                   s: auth.Session = Depends(auth.current_session)):
        return setup_page(request, s, board, message="Saved." if saved else None)

    @app.post("/power/{board}/setup", include_in_schema=False)
    async def setup_save(request: Request, board: Board, s: auth.Session = Depends(admin_csrf)):
        data = await request.form()

        def text(key):
            v = data.get(key)
            return v if isinstance(v, str) else ""
        # The fields are missing when the board did not answer: then only the names are saved.
        silent = "delay_s" not in data
        count = await run_in_threadpool(power.size, settings, board) or 16
        form = {"names": [text(f"name{i}") for i in range(1, count + 1)],
                "alerts": [text(f"alert{i}") == "1" for i in range(1, count + 1)], "silent": silent, "restore": text("restore"),
                "delay_s": text("delay_s"), "boot_s": text("boot_s"), "limit_a": text("limit_a")}
        return await run_in_threadpool(save, request, s, board, form)

    def save(request, s, board, form):
        fields = dict(board=board, ip=auth.client_ip(request))
        try:
            names = [validate.label(n.strip()) for n in form["names"]]
            new = None if form["silent"] else power.parse_settings(form["delay_s"], form["restore"], form["boot_s"],
                                                                   form["limit_a"])
        except ValueError as e:
            return setup_page(request, s, board, 400, form=form, error=str(e))
        try:
            power.save_names(settings, board, names, form["alerts"])
            changed = power.apply_settings(settings, board, new) if new else []
        except power.PowerError as e:
            audit.event("power_setup", s.user.username, result="failed", **fields)
            return setup_page(request, s, board, 502, form=form, error=f"Not everything was saved: {e}")
        fields["alerts"] = ",".join(str(i) for i, on in enumerate(form["alerts"], 1) if on)
        audit.event("power_setup", s.user.username, result="ok", changed=" ".join(changed), **fields)
        return RedirectResponse(f"/power/{board}/setup?saved=1", status_code=303)
