"""Admin pages: user management and LDAP settings."""
from fastapi import Depends, Form, Request
from fastapi.responses import JSONResponse, RedirectResponse

from . import audit, auth, helper_client
from .ldap_auth import load_config, read_secret, test_lookup
from .users import Role, User, UserError

SELF_MSG = "You cannot disable, demote or delete yourself."
MAX_CA = 64 * 1024


def _lines(text: str) -> list[str]:
    return [x.strip() for x in (text or "").splitlines() if x.strip()]


def register(app, page) -> None:
    from .auth import verify_csrf
    from .auth import require

    admin_only = require(Role.ADMIN)

    def admin_csrf(user: User = Depends(admin_only),
                   s: auth.Session = Depends(verify_csrf)) -> auth.Session:
        return s

    def users_page(request: Request, s: auth.Session, status: int = 200, **ctx):
        return page(request, "users.html", status, user=s.user, csrf=s.csrf,
                    users=app.state.users.list(), roles=list(Role), **ctx)

    @app.get("/users", include_in_schema=False)
    def users_list(request: Request, user: User = Depends(admin_only),
                   s: auth.Session = Depends(auth.current_session)):
        return users_page(request, s, message=request.query_params.get("ok"))

    @app.post("/users", include_in_schema=False)
    def users_create(request: Request, username: str = Form(""),
                     password: str = Form(""), role: str = Form("viewer"),
                     s: auth.Session = Depends(admin_csrf)):
        try:
            u = app.state.users.create(username, password, Role.parse(role))
        except UserError as e:
            return users_page(request, s, 400, error=str(e))
        audit.event("user_created", s.user.username, target=u.username,
                    role=u.role.name.lower())
        return RedirectResponse("/users?ok=User+created.", status_code=303)

    def act(request: Request, s: auth.Session, name: str, action: str, fn,
            ok: str, self_blocked: bool = False, **audit_fields):
        name = auth.clean_name(name)
        if self_blocked and name == s.user.username:
            return users_page(request, s, 400, error=SELF_MSG)
        try:
            fn(name)
        except UserError as e:
            return users_page(request, s, 400, error=str(e))
        app.state.sessions.drop_user(name)
        audit.event(action, s.user.username, target=name, **audit_fields)
        return RedirectResponse(f"/users?ok={ok}", status_code=303)

    @app.post("/users/{name}/role", include_in_schema=False)
    def user_role(request: Request, name: str, role: str = Form(""),
                  s: auth.Session = Depends(admin_csrf)):
        name = auth.clean_name(name)
        try:
            new = Role.parse(role)
        except UserError as e:
            return users_page(request, s, 400, error=str(e))
        target = app.state.users.get(name)
        if target is None:
            return users_page(request, s, 400, error="no such user")
        if target.source != "local":
            return users_page(request, s, 400,
                              error="The role of a directory user comes from its groups.")
        return act(request, s, name, "user_role_changed",
                   lambda n: app.state.users.set_role(n, new),
                   "Role+changed.", self_blocked=new != Role.ADMIN,
                   old_role=target.role.name.lower(), new_role=new.name.lower())

    @app.post("/users/{name}/disable", include_in_schema=False)
    def user_disable(request: Request, name: str,
                     s: auth.Session = Depends(admin_csrf)):
        return act(request, s, name, "user_disabled",
                   lambda n: app.state.users.set_enabled(n, False),
                   "User+disabled.", self_blocked=True)

    @app.post("/users/{name}/enable", include_in_schema=False)
    def user_enable(request: Request, name: str,
                    s: auth.Session = Depends(admin_csrf)):
        return act(request, s, name, "user_enabled",
                   lambda n: app.state.users.set_enabled(n, True),
                   "User+enabled.")

    @app.post("/users/{name}/delete", include_in_schema=False)
    def user_delete(request: Request, name: str,
                    s: auth.Session = Depends(admin_csrf)):
        return act(request, s, name, "user_deleted",
                   lambda n: app.state.users.delete(n),
                   "User+deleted.", self_blocked=True)

    @app.post("/users/{name}/password", include_in_schema=False)
    def user_password(request: Request, name: str, password: str = Form(""),
                      s: auth.Session = Depends(admin_csrf)):
        return act(request, s, name, "user_password_reset",
                   lambda n: app.state.users.set_password(n, password),
                   "Password+changed.")

    # ---- LDAP settings ----

    def ldap_page(request: Request, s: auth.Session, status: int = 200,
                  cfg=None, **ctx):
        return page(request, "ldap.html", status, user=s.user, csrf=s.csrf,
                    cfg=cfg if cfg is not None else load_config(app.state.settings),
                    secret_set=bool(read_secret(app.state.settings)), **ctx)

    @app.get("/settings/ldap", include_in_schema=False)
    def ldap_form(request: Request, user: User = Depends(admin_only),
                  s: auth.Session = Depends(auth.current_session)):
        return ldap_page(request, s, message=request.query_params.get("ok"))

    @app.post("/settings/ldap", include_in_schema=False)
    def ldap_save(request: Request,
                  enabled: str = Form(""), uris: str = Form(""),
                  security: str = Form("ldaps"), verify_cert: str = Form(""),
                  bind_dn: str = Form(""), base_dn: str = Form(""),
                  profile: str = Form("ad"), user_attr: str = Form(""),
                  group_mode: str = Form("memberof"),
                  group_viewer: str = Form(""), group_operator: str = Form(""),
                  group_admin: str = Form(""), secret: str = Form(""),
                  ca_pem: str = Form(""), ca_remove: str = Form(""),
                  s: auth.Session = Depends(admin_csrf)):
        config = {"enabled": bool(enabled), "uris": _lines(uris),
                  "security": security, "verify_cert": bool(verify_cert),
                  "bind_dn": bind_dn.strip(), "base_dn": base_dn.strip(),
                  "profile": profile, "user_attr": user_attr.strip(),
                  "group_mode": group_mode,
                  "group_viewer": group_viewer.strip(),
                  "group_operator": group_operator.strip(),
                  "group_admin": group_admin.strip()}
        # ca_file is only sent when the admin changes it (absent = keep).
        if ca_remove:
            config["ca_file"] = None
        elif ca_pem.strip():
            config["ca_file"] = ca_pem.strip() + "\n"
        payload = {"config": config}
        if secret:
            payload["secret"] = secret
        try:
            helper_client.run("ldap-config", payload, app.state.settings)
        except (helper_client.HelperError, ValueError) as e:
            shown = load_config(app.state.settings)
            for k, v in config.items():
                if k != "ca_file":
                    setattr(shown, k, v)
            return ldap_page(request, s, 400, cfg=shown, error=str(e))
        audit.event("ldap_config_changed", s.user.username,
                    enabled=config["enabled"], uris=",".join(config["uris"]),
                    secret_changed=bool(secret),
                    ca_changed=("ca_file" in config))
        return RedirectResponse("/settings/ldap?ok=LDAP+settings+saved.",
                                status_code=303)

    @app.post("/settings/ldap/test", include_in_schema=False)
    def ldap_test(username: str = Form(""),
                  s: auth.Session = Depends(admin_csrf)):
        res = test_lookup(load_config(app.state.settings),
                          read_secret(app.state.settings), username)
        audit.event("ldap_test", s.user.username, target=auth.clean_name(username),
                    ok=res.ok, error=res.error or "")
        return JSONResponse({"ok": res.ok,
                             "role": res.role.name if res.role else None,
                             "groups": res.groups, "error": res.error})
