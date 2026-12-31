"""Admin settings: hostname, network (safe apply), SNMP, LLDP, certificate."""
import json
import socket
import time

from fastapi import Depends, Form, Request
from fastapi.responses import RedirectResponse
from starlette.background import BackgroundTask

from . import acme, audit, auth, helper_client, identity, lldp, netconfirm, ntp, validate
from .users import Role, User

MAX_PEM = 64 * 1024


def _lines(text: str) -> list[str]:
    return [x.strip() for x in (text or "").splitlines() if x.strip()]


def register(app, page) -> None:
    admin_only = auth.require(Role.ADMIN)
    app.state.pending = netconfirm.PendingChange()

    def admin_csrf(user: User = Depends(admin_only),
                   s: auth.Session = Depends(auth.verify_csrf)) -> auth.Session:
        return s

    def hostname_now() -> str:
        try:
            name = (app.state.settings.root / "etc/hostname").read_text(encoding="utf-8").strip()
            if name:
                return name.split(".")[0]
        except OSError:
            pass
        return socket.gethostname().split(".")[0]

    def snmp_cfg() -> dict:
        try:
            data = json.loads(app.state.settings.snmp_json.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def restart_later(username: str | None) -> BackgroundTask:
        """Runs after the response is sent: the helper restarts console-web a few seconds
        later, so the new certificate is served."""
        def go():
            try:
                helper_client.run("web-restart", {}, app.state.settings)
            except helper_client.HelperError as e:
                audit.event("web_restart_failed", username, error=str(e))
                return
            audit.event("web_restart", username)
        return BackgroundTask(go)

    def net_status():
        try:
            return helper_client.run("net-status", {}, app.state.settings), None
        except helper_client.HelperError as e:
            return None, str(e)

    def settings_page(request: Request, s: auth.Session, status: int = 200, **ctx):
        net, net_error = net_status()
        ctx.setdefault("snmp", snmp_cfg())
        boards = identity.board_count(app.state.settings.rs232_dir)
        model = identity.model(boards)
        stored = snmp_cfg().get("sys_descr")
        ctx.setdefault("boards", boards)
        ctx.setdefault("single_board", identity.single_board(app.state.settings.rs232_dir))
        ctx.setdefault("model", model)
        ctx.setdefault("auto_description", identity.description("", model))
        ctx.setdefault("device_description",
                       identity.description(stored if isinstance(stored, str) else "", model))
        ctx.setdefault("form", {})
        ctx.setdefault("lldp", lldp.load_config(app.state.settings))
        ctx.setdefault("ntp_servers", ntp.current_servers(app.state.settings))
        ctx.setdefault("ntp_status", ntp.status())
        cfg = acme.load_config(app.state.settings)
        ctx.setdefault("acme_form", cfg)
        ctx["acme_secrets_set"] = cfg["secrets_set"]  # always the stored flags, never from the form
        ctx.setdefault("acme_status", acme.read_status(app.state.settings))
        ctx.setdefault("acme_cert", acme.cert_info(app.state.settings.cert_file))
        ctx.setdefault("acme_kind", acme.cert_kind(app.state.settings))
        return page(request, "settings.html", status, user=s.user, csrf=s.csrf,
                    hostname=hostname_now(), net=net, net_error=net_error,
                    pending=app.state.pending.pending(), **ctx)

    @app.get("/settings", include_in_schema=False)
    def settings_get(request: Request, user: User = Depends(admin_only),
                     s: auth.Session = Depends(auth.current_session)):
        return settings_page(request, s, message=request.query_params.get("ok"),
                             lldp_note=request.query_params.get("lldp") == "warn")

    # ---- hostname ----

    @app.post("/settings/hostname", include_in_schema=False)
    def set_hostname(request: Request, hostname: str = Form(""),
                     s: auth.Session = Depends(admin_csrf)):
        try:
            name = validate.hostname(hostname.strip())
            helper_client.run("set-hostname", {"hostname": name}, app.state.settings)
        except (ValueError, helper_client.HelperError) as e:
            audit.event("hostname_change_failed", s.user.username, error=str(e))
            return settings_page(request, s, 400, error=str(e), form={"hostname": hostname})
        audit.event("hostname_changed", s.user.username, hostname=name)
        return RedirectResponse("/settings?ok=Hostname+changed.+Regenerate+the+self-signed"
                                "+certificate+so+it+carries+the+new+name.", status_code=303)

    # ---- network ----

    @app.post("/settings/network", include_in_schema=False)
    def apply_network(request: Request, method: str = Form(""), address: str = Form(""),
                      gateway: str = Form(""), dns: list[str] = Form(default=[]),
                      rollback: str = Form("120"),
                      s: auth.Session = Depends(admin_csrf)):
        form = {"method": method, "address": address, "gateway": gateway, "dns": dns,
                "rollback": rollback}

        def fail(status: int, msg: str):
            audit.event("net_apply_failed", s.user.username, method=method, error=msg)
            return settings_page(request, s, status, error=msg, net_form=form)

        if app.state.pending.pending() is not None:
            return fail(409, "A network change is already waiting for confirmation.")
        try:
            if method not in ("dhcp", "manual"):
                raise ValueError("Choose DHCP or manual.")
            try:
                secs = int(rollback.strip())
            except ValueError:
                raise ValueError("Rollback time must be 60-600 seconds") from None
            payload = {"method": method, "rollback": validate.rollback_seconds(secs)}
            new_ip = ""
            if method == "manual":
                iface = validate.ipv4_cidr(address.strip())
                new_ip = str(iface.ip)
                gw = gateway.strip()
                if gw:
                    validate.ipv4(gw)
                servers = [d.strip() for d in dns if d.strip()]
                validate.dns_list(servers)
                payload.update(address=address.strip(), gateway=gw, dns=servers)
        except ValueError as e:
            return fail(400, str(e))
        t0 = time.monotonic()  # before the helper: our window must not outlast NM's
        try:
            res = helper_client.run("net-apply", payload, app.state.settings)
        except helper_client.HelperError as e:
            return fail(502, str(e))
        checkpoint = res.get("checkpoint")
        if not isinstance(checkpoint, str) or not checkpoint:
            return fail(502, "unexpected reply from the helper")
        host = hostname_now()
        base = f"https://{new_ip}/" if method == "manual" else f"https://{host}.local/"
        try:
            token = app.state.pending.start(checkpoint, payload["rollback"], base, started=t0)
        except netconfirm.PendingError:
            return fail(409, "A network change is already waiting for confirmation.")
        audit.event("net_apply", s.user.username, method=method, address=payload.get("address", ""),
                    rollback=payload["rollback"])
        info = app.state.pending.pending()
        resp = page(request, "net_pending.html", 200, user=s.user, csrf=s.csrf,
                    link=f"{base}net/confirm/{token}", method=method, hostname=host,
                    new_ip=new_ip, remaining=info["remaining"], total=payload["rollback"])
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.get("/net/confirm/{token}", include_in_schema=False)
    def net_confirm(request: Request, token: str):
        def reply(status: int, **ctx):
            resp = page(request, "net_confirm.html", status, **ctx)
            resp.headers["Cache-Control"] = "no-store"
            return resp

        cp = app.state.pending.confirm(token)
        if cp is None:
            audit.event("net_confirm", None, result="failed", ip=auth.client_ip(request))
            return reply(404, ok=False)
        try:
            res = helper_client.run("net-confirm", {"checkpoint": cp}, app.state.settings)
        except helper_client.HelperError as e:
            msg = str(e)
            state = "gone" if msg.startswith("state=gone:") else "live" if msg.startswith("state=live:") else "pending"
            can_retry = state != "gone" and app.state.pending.restore(cp)  # retry until the same expiry
            audit.event("net_confirm", None, result="failed", error=str(e), ip=auth.client_ip(request))
            return reply(502, ok=False, failed=True, can_retry=can_retry, state=state)
        extra = {"cert_error": True} if res.get("cert_error") else {}
        audit.event("net_confirm", None, result="ok", ip=auth.client_ip(request), **extra)
        resp = reply(200, ok=True, restarting=bool(res.get("restart_needed")),
                     cert_error=bool(res.get("cert_error")))
        if res.get("restart_needed"):
            resp.background = restart_later(None)
        return resp

    # ---- SNMP ----

    @app.post("/settings/snmp", include_in_schema=False)
    def apply_snmp(request: Request, enabled: str = Form(""), v2c_enabled: str = Form(""),
                   v3_enabled: str = Form(""), sys_name: str = Form(""), location: str = Form(""),
                   contact: str = Form(""), sys_descr: str = Form(""), community: str = Form(""),
                   sources: str = Form(""),
                   v3_user: str = Form(""), v3_auth_pass: str = Form(""),
                   v3_priv_pass: str = Form(""), s: auth.Session = Depends(admin_csrf)):
        payload = {"enabled": bool(enabled), "v2c_enabled": bool(v2c_enabled),
                   "v3_enabled": bool(v3_enabled), "sys_name": sys_name.strip(),
                   "location": location.strip(), "contact": contact.strip(),
                   "sys_descr": sys_descr.strip(), "community": community, "sources": _lines(sources),
                   "v3_user": v3_user.strip(), "v3_auth_pass": v3_auth_pass,
                   "v3_priv_pass": v3_priv_pass}
        try:
            res = helper_client.run("snmp-apply", payload, app.state.settings)
        except (helper_client.HelperError, ValueError) as e:
            audit.event("snmp_change_failed", s.user.username, error=str(e))
            shown = {k: payload[k] for k in ("enabled", "v2c_enabled", "v3_enabled", "sys_name",
                                             "location", "contact", "sys_descr", "sources", "v3_user")}
            shown.update(snmp_cfg_flags(), sources=payload["sources"])
            return settings_page(request, s, 400, error=str(e), snmp=shown)
        app.state.lldp.invalidate()  # snmp-apply may restart lldpd with the device description
        # SNMP is applied either way; an lldpd problem is a separate, non-fatal warning.
        lldp_warning = res.get("lldp_warning") if isinstance(res, dict) else None
        extra = {"lldp_warning": lldp_warning} if lldp_warning else {}
        audit.event("snmp_changed", s.user.username, enabled=payload["enabled"],
                    v2c=payload["v2c_enabled"], v3=payload["v3_enabled"],
                    community_changed=bool(community),
                    v3_secrets_changed=bool(v3_auth_pass or v3_priv_pass), **extra)
        note = "&lldp=warn" if lldp_warning else ""
        return RedirectResponse("/settings?ok=SNMP+settings+saved." + note, status_code=303)

    def snmp_cfg_flags() -> dict:
        cfg = snmp_cfg()
        return {k: bool(cfg.get(k)) for k in ("community_set", "v3_auth_set", "v3_priv_set")}

    # ---- LLDP ----

    @app.post("/settings/lldp", include_in_schema=False)
    def apply_lldp(request: Request, enabled: str = Form(""), s: auth.Session = Depends(admin_csrf)):
        payload = {"enabled": bool(enabled)}
        try:
            helper_client.run("lldp-apply", payload, app.state.settings)
        except helper_client.HelperError as e:
            audit.event("lldp_apply_failed", s.user.username, error=str(e))
            return settings_page(request, s, 502, error=str(e), lldp=payload)
        finally:
            app.state.lldp.invalidate()
        audit.event("lldp_apply", s.user.username, enabled=payload["enabled"])
        return RedirectResponse("/settings?ok=LLDP+settings+saved.", status_code=303)

    # ---- time servers ----

    @app.post("/settings/ntp", include_in_schema=False)
    def set_ntp(request: Request, servers: str = Form(""), s: auth.Session = Depends(admin_csrf)):
        try:
            clean = ntp.validate_servers(_lines(servers))
            helper_client.run("ntp-apply", {"servers": clean}, app.state.settings)
        except (ValueError, helper_client.HelperError) as e:
            audit.event("ntp_save_failed", s.user.username, error=str(e))
            return settings_page(request, s, 400, error=str(e), ntp_servers=_lines(servers))
        audit.event("ntp_saved", s.user.username, servers=len(clean))
        return RedirectResponse("/settings?ok=Time+servers+saved.", status_code=303)

    # ---- certificate ----

    def cert_done(request: Request, s: auth.Session, result: dict, what: str):
        audit.event(what, s.user.username)
        restarting = bool(result.get("restart_needed"))
        resp = settings_page(request, s, message="Certificate saved.", restarting=restarting)
        if restarting:
            resp.background = restart_later(s.user.username)
        return resp

    @app.post("/settings/cert/selfsigned", include_in_schema=False)
    def cert_selfsigned(request: Request, s: auth.Session = Depends(admin_csrf)):
        try:
            res = helper_client.run("cert-selfsigned", {}, app.state.settings)
        except helper_client.HelperError as e:
            audit.event("cert_selfsigned_failed", s.user.username, error=str(e))
            return settings_page(request, s, 502, error=str(e))
        return cert_done(request, s, res, "cert_selfsigned")

    @app.post("/settings/cert/upload", include_in_schema=False)
    def cert_upload(request: Request, cert_pem: str = Form(""), key_pem: str = Form(""),
                    s: auth.Session = Depends(admin_csrf)):
        if len(cert_pem.encode()) > MAX_PEM or len(key_pem.encode()) > MAX_PEM:
            return settings_page(request, s, 400, error="Certificate and key may be at most 64 KiB each.")
        try:
            res = helper_client.run("cert-install", {"cert_pem": cert_pem, "key_pem": key_pem},
                                    app.state.settings)
        except helper_client.HelperError as e:
            audit.event("cert_upload_failed", s.user.username, error=str(e))
            return settings_page(request, s, 400, error=str(e))
        return cert_done(request, s, res, "cert_uploaded")

    # ---- ACME ----

    @app.get("/api/acme/status", include_in_schema=False)
    def acme_status(user: User = Depends(auth.require_poll(Role.ADMIN))):
        return {**acme.read_status(app.state.settings),
                "cert": acme.cert_info(app.state.settings.cert_file),
                "kind": acme.cert_kind(app.state.settings)}

    @app.post("/settings/acme", include_in_schema=False)
    def set_acme(request: Request, action: str = Form("save"), names: str = Form(""),
                 email: str = Form(""), ca: str = Form("letsencrypt"), ca_url: str = Form(""),
                 eab_kid: str = Form(""), eab_hmac: str = Form(""), method: str = Form("http"),
                 pdns_url: str = Form(""), pdns_server: str = Form(""), pdns_api_key: str = Form(""),
                 cloudflare_token: str = Form(""), acmedns_url: str = Form(""), dns_resolvers: str = Form(""),
                 clear: list[str] = Form(default=[]), force: str = Form(""),
                 s: auth.Session = Depends(admin_csrf)):
        config = {"names": _lines(names), "email": email.strip(), "ca": ca, "ca_url": ca_url.strip(),
                  "eab_kid": eab_kid.strip(), "method": method, "pdns_url": pdns_url.strip(),
                  "pdns_server": pdns_server.strip(), "acmedns_url": acmedns_url.strip(),
                  "dns_resolvers": dns_resolvers.replace(",", " ").split()}
        secrets = {"pdns_api_key": pdns_api_key, "cloudflare_token": cloudflare_token,
                   "eab_hmac": eab_hmac}
        clear_keys = [k for k in acme.SECRET_KEYS if k in clear]
        changed = [k for k in acme.SECRET_KEYS if secrets[k]]

        def fail(e: helper_client.HelperError):
            msg = str(e)
            audit.event("acme_failed", s.user.username, mode=action, error=msg[:200])
            code = 400 if e.returncode == 2 else 502  # 2 = the helper refused the input
            # typed non-secret fields stay; the secrets are never sent back
            return settings_page(request, s, code, error=msg, acme_form={**config, "secrets_set": {}})

        try:
            helper_client.run("acme-config", {"config": config, "secrets": secrets, "clear": clear_keys},
                              app.state.settings)
        except helper_client.HelperError as e:
            return fail(e)
        audit.event("acme_settings_saved", s.user.username, names=config["names"], method=method, ca=ca,
                    secrets_changed=changed + [f"clear:{k}" for k in clear_keys])
        if action not in ("request", "force"):
            return RedirectResponse("/settings?ok=Certificate+settings+saved.#acme", status_code=303)
        force = bool(force) or action == "force"
        try:
            helper_client.run("acme-request", {"force": force}, app.state.settings)
        except helper_client.HelperError as e:
            return fail(e)
        audit.event("acme_requested", s.user.username, force=force)
        return RedirectResponse("/settings?ok=Certificate+request+started.#acme", status_code=303)
