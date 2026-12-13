"""Ports list (Viewer+), port settings (Admin), log download (Operator+), terminal."""
from fastapi import Depends, Form, HTTPException, Request, WebSocket
from fastapi.responses import FileResponse

from . import audit, auth, helper_client, ports, terminal, validate
from .users import Role, User


def _port_or_404(port: str) -> str:
    if port not in ports.ALL:
        raise HTTPException(status_code=404, detail="no such port")
    return port


def register(app, page) -> None:
    app.state.bridges = set()
    viewer = auth.require(Role.VIEWER)
    operator = auth.require(Role.OPERATOR)
    admin_only = auth.require(Role.ADMIN)
    settings = app.state.settings

    def admin_csrf(user: User = Depends(admin_only),
                   s: auth.Session = Depends(auth.verify_csrf)) -> auth.Session:
        return s

    def ports_page(request, s, status=200, edit=None, form=None, **ctx):
        if form is None and edit in ports.ALL and s.user.role >= Role.ADMIN:
            form = {"port": edit, **ports.load_port_settings(settings)[edit]}
        return page(request, "ports.html", status, user=s.user, csrf=s.csrf,
                    form=form, bauds=validate.BAUDS, **ctx)

    @app.get("/ports", include_in_schema=False)
    def ports_list(request: Request, edit: str | None = None,
                   s: auth.Session = Depends(auth.current_session)):
        return ports_page(request, s, edit=edit)

    @app.get("/api/ports", include_in_schema=False)
    def ports_api(user: User = Depends(auth.require_poll(Role.VIEWER))):
        return ports.port_table(settings)

    @app.get("/ports/{port}", include_in_schema=False)
    def terminal_page(request: Request, port: str,
                      s: auth.Session = Depends(auth.current_session)):
        _port_or_404(port)
        label = ports.load_port_settings(settings)[port]["label"]
        return page(request, "terminal.html", user=s.user, port=port, label=label)

    @app.get("/ports/{port}/log", include_in_schema=False)
    def port_log(port: str, user: User = Depends(operator)):
        _port_or_404(port)
        path = settings.conserver_log_dir / f"{port}.log"
        if not path.is_file():
            raise HTTPException(status_code=404, detail="no log for this port")
        return FileResponse(path, filename=f"{port}.log", media_type="text/plain",
                            content_disposition_type="attachment")

    @app.post("/ports/{port}/settings", include_in_schema=False)
    def port_settings(request: Request, port: str, label: str = Form(""),
                      baud: str = Form(""), s: auth.Session = Depends(admin_csrf)):
        _port_or_404(port)
        form = {"port": port, "label": label, "baud": baud}
        try:
            new_label = validate.label(label.strip())
            try:
                new_baud = int(baud)
            except ValueError:
                new_baud = None
            new_baud = validate.baud(new_baud)
        except ValueError as e:
            return ports_page(request, s, 400, form=form, error=str(e))
        try:
            current = ports.load_port_settings(settings, strict=True)
        except ports.PortSettingsError as e:
            return ports_page(request, s, 500, form=form, error=f"{e}; nothing changed.")
        old = dict(current[port])
        current[port] = {"label": new_label, "baud": new_baud}
        fields = dict(port=port, old_label=old["label"], new_label=new_label,
                      old_baud=old["baud"], new_baud=new_baud, ip=auth.client_ip(request))
        try:
            helper_client.run("conserver-apply", {"ports": current}, settings)
        except helper_client.HelperError as e:
            audit.event("port_settings", s.user.username, result="failed", **fields)
            return ports_page(request, s, 502, form=form,
                              error=f"Saving failed: {e}. Nothing was changed.")
        audit.event("port_settings", s.user.username, result="ok", **fields)
        return ports_page(request, s, form={"port": port, **current[port]},
                          message=f"Saved settings for {port}.")

    @app.websocket("/ws/port/{port}")
    async def port_ws(websocket: WebSocket, port: str):
        await terminal.serve(websocket, port)
