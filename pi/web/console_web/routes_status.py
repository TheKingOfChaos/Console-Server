"""Status page (Viewer+), polled by static/app.js."""
from fastapi import Depends, Request

from . import auth, helper_client, lldp, status
from .users import Role, User


def register(app, page) -> None:
    viewer = auth.require(Role.VIEWER)

    def fetch_lldp() -> dict:
        if not lldp.load_config(app.state.settings)["enabled"]:
            return {"enabled": False, "running": False, "raw": {}}
        res = helper_client.run("lldp-neighbors", {}, app.state.settings)
        return {"enabled": True, "running": res.get("running"), "raw": res.get("raw")}

    # Polled every 5 s by every open status page; sudo runs at most once per 30 s.
    app.state.lldp = lldp.NeighborCache(fetch_lldp)

    @app.get("/status", include_in_schema=False)
    def status_page(request: Request, user: User = Depends(viewer),
                    s: auth.Session = Depends(auth.current_session)):
        return page(request, "status.html", user=s.user, csrf=s.csrf)

    @app.get("/api/status", include_in_schema=False)
    def status_api(user: User = Depends(auth.require_poll(Role.VIEWER))):
        return {**status.collect(), "lldp": app.state.lldp.get()}
