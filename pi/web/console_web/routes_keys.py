"""SSH keys of local users: your own (/account/keys) and, for Admins, those of others (/users/<name>/keys)."""
from fastapi import Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse

from . import audit, auth, sshkeys
from .users import Role, User, UserError


def register(app, page) -> None:
    admin_only = auth.require(Role.ADMIN)
    users = app.state.users

    def admin_csrf(user: User = Depends(admin_only), s: auth.Session = Depends(auth.verify_csrf)) -> auth.Session:
        return s

    def keys_page(request, s, name, status=200, **ctx):
        own = name == s.user.username
        return page(request, "keys.html", status, user=s.user, csrf=s.csrf, target=name, own=own,
                    base="/account/keys" if own else f"/users/{name}/keys", keys=users.keys(name), **ctx)

    def local(name: str) -> str:
        u = users.get(auth.clean_name(name))
        if u is None or u.source != "local":
            raise HTTPException(status_code=404, detail="no such local user")
        return u.username

    def add(request, s, name, text, file):
        try:
            if file is not None and file.filename:
                text = file.file.read(sshkeys.MAX_TEXT + 1).decode("utf-8", "replace")
            key = users.add_key(name, sshkeys.parse(text))
        except (UserError, ValueError) as e:
            return keys_page(request, s, name, 400, error=str(e))
        audit.event("ssh_key_added", s.user.username, target=name, key=key.fingerprint, ip=auth.client_ip(request))
        return done(s, name, "added")

    def remove(request, s, name, fingerprint):
        try:
            users.delete_key(name, fingerprint)
        except UserError as e:
            return keys_page(request, s, name, 400, error=str(e))
        audit.event("ssh_key_removed", s.user.username, target=name, key=fingerprint, ip=auth.client_ip(request))
        return done(s, name, "removed")

    def done(s, name, what):
        base = "/account/keys" if name == s.user.username else f"/users/{name}/keys"
        return RedirectResponse(f"{base}?done={what}", status_code=303)

    def show(request, s, name):
        text = {"added": "Key added.", "removed": "Key removed."}.get(request.query_params.get("done"))
        return keys_page(request, s, name, message=text)

    # ---- your own
    @app.get("/account/keys", include_in_schema=False)
    def own_keys(request: Request, s: auth.Session = Depends(auth.current_session)):
        return show(request, s, local(s.user.username))

    @app.post("/account/keys", include_in_schema=False)
    def own_add(request: Request, key: str = Form(""), current: str = Form(""), file: UploadFile | None = File(None),
                s: auth.Session = Depends(auth.verify_csrf)):
        # A key is a lasting way in, so an open browser alone is not enough to add one.
        name, ip = local(s.user.username), auth.client_ip(request)
        if app.state.throttle.blocked(name, ip):
            audit.event("ssh_key_add_blocked", name, ip=ip)
            return keys_page(request, s, name, 429, error="Too many failed attempts. Try again later.")
        if users.verify(name, current) is None:
            app.state.throttle.failed(name, ip)
            audit.event("ssh_key_add_failed", name, ip=ip)
            return keys_page(request, s, name, 400, error="Current password is wrong.")
        return add(request, s, name, key, file)

    @app.post("/account/keys/remove", include_in_schema=False)
    def own_remove(request: Request, fingerprint: str = Form(""), s: auth.Session = Depends(auth.verify_csrf)):
        return remove(request, s, local(s.user.username), fingerprint)

    # ---- those of others (Admin)
    @app.get("/users/{name}/keys", include_in_schema=False)
    def user_keys(request: Request, name: str, user: User = Depends(admin_only),
                  s: auth.Session = Depends(auth.current_session)):
        name = local(name)
        return RedirectResponse("/account/keys", status_code=303) if name == s.user.username else show(request, s, name)

    @app.post("/users/{name}/keys", include_in_schema=False)
    def user_add(request: Request, name: str, key: str = Form(""), file: UploadFile | None = File(None),
                 s: auth.Session = Depends(admin_csrf)):
        name = local(name)
        if name == s.user.username:     # your own needs your password
            return RedirectResponse("/account/keys", status_code=303)
        return add(request, s, name, key, file)

    @app.post("/users/{name}/keys/remove", include_in_schema=False)
    def user_remove(request: Request, name: str, fingerprint: str = Form(""), s: auth.Session = Depends(admin_csrf)):
        return remove(request, s, local(name), fingerprint)
