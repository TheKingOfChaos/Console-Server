"""Status page (Viewer+), polled by static/app.js."""
from fastapi import Depends, Request

from . import acme, auth, helper_client, housekeeping, lldp, status
from .ttlcache import TtlCache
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

    # Board firmware changes only when a board is reflashed: read the boards (I2C, up to three
    # hk-status runs) at most once a minute, not on every 5 s poll of every status page.
    def load_firmware() -> dict:
        try:
            boards = housekeeping.read_boards(hk=app.state.settings.hk_status)
        except Exception:  # noqa: BLE001 - the status page must keep working
            boards = []
        return {"boards": housekeeping.firmware(boards)}
    app.state.firmware = TtlCache(load_firmware, ttl=60.0)

    @app.get("/status", include_in_schema=False)
    def status_page(request: Request, user: User = Depends(viewer),
                    s: auth.Session = Depends(auth.current_session)):
        return page(request, "status.html", user=s.user, csrf=s.csrf)

    @app.get("/api/status", include_in_schema=False)
    def status_api(user: User = Depends(auth.require_poll(Role.VIEWER))):
        info = acme.cert_info(app.state.settings.cert_file) or {}
        cert = {"kind": acme.cert_kind(app.state.settings), "not_after": info.get("not_after"),
                "days_left": info.get("days_left")}
        return {**status.collect(), "firmware": app.state.firmware.get(), "lldp": app.state.lldp.get(),
                "cert": cert}
