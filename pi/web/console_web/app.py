import time
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import (audit, auth, identity, power, routes_hk, routes_keys, routes_ports, routes_power, routes_settings, routes_status,
               routes_users)
from .bodylimit import BodyLimit
from .config import Settings, get_settings
from .ldap_auth import ldap_login, load_config, read_secret
from .users import Role, User, UserError, UserStore

PKG = Path(__file__).resolve().parent
XTERM_DIR = Path("/usr/share/javascript/xterm")
# libjs-bootstrap5. Its css/ and js/ files are symlinks into /usr/share/bootstrap-html, so
# the mount follows symlinks (request paths are still kept inside the directory).
BOOTSTRAP_DIR = Path("/usr/share/javascript/bootstrap5")
# fonts-material-design-icons-iconfont: its own CSS points at a ./fonts/ dir the package
# does not ship, so app.css carries the @font-face and the app serves the woff/woff2 dir.
ICONS_DIR = Path("/usr/share/fonts/woff/material-design-icons-iconfont")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Console server", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.templates = Jinja2Templates(directory=str(PKG / "templates"))
    app.state.templates.env.globals["Role"] = Role
    app.state.templates.env.filters["timestamp"] = lambda t: time.strftime(
        "%Y-%m-%d %H:%M", time.localtime(t))
    app.mount("/static", StaticFiles(directory=str(PKG / "static")), name="static")
    if XTERM_DIR.is_dir():
        app.mount("/xterm", StaticFiles(directory=str(XTERM_DIR)), name="xterm")
    if BOOTSTRAP_DIR.is_dir():
        app.mount("/bootstrap", StaticFiles(directory=str(BOOTSTRAP_DIR), follow_symlink=True),
                  name="bootstrap")
    if ICONS_DIR.is_dir():
        app.mount("/icons", StaticFiles(directory=str(ICONS_DIR)), name="icons")

    app.state.users = UserStore(settings.users_db)
    app.state.sessions = auth.SessionManager()
    app.state.throttle = auth.LoginThrottle()
    app.state.power = power.Finder(settings)

    def ldap_login_cb(username: str, password: str) -> User | None:
        cfg = load_config(settings)  # fresh each call: admin edits apply at once
        if not cfg.enabled:
            # LDAP off: same timing as the no-LDAP path (dummy argon2 verify).
            return app.state.users.verify(username, password)
        try:
            res = ldap_login(cfg, read_secret(settings), username, password)
        except Exception as e:
            audit.event("ldap_login_failed", username, error=type(e).__name__)
            return None
        if not res.ok:
            audit.event("ldap_login_failed", username, error=res.error)
            return None
        try:
            user = app.state.users.record_ldap_login(username, res.role)
        except UserError as e:
            audit.event("ldap_login_failed", username, error=str(e))
            return None
        return user if user.enabled else None

    app.state.ldap_login = ldap_login_cb

    def page(request: Request, name: str, status: int = 200, **ctx):
        # Side-menu name plate: the same board-count model as SNMP and LLDP.
        ctx.setdefault("device_model", identity.model(
            identity.board_count(settings.rs232_dir)))
        # No Power in the menu until a Power Switch 16 has been found.
        ctx.setdefault("has_power", bool(ctx.get("user")) and app.state.power.visible())
        return app.state.templates.TemplateResponse(
            request, name, ctx, status_code=status)

    def start_session(response: Response, user: User) -> None:
        token = app.state.sessions.create(user)
        response.set_cookie(auth.COOKIE, token, httponly=True, secure=True,
                            samesite="strict", path="/")

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        return resp

    app.add_middleware(BodyLimit)  # added last, so it is the outermost: nothing reads a large request

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        if exc.status_code == 401 and "text/html" in request.headers.get("accept", ""):
            return RedirectResponse("/login", status_code=303)
        return Response(str(exc.detail), status_code=exc.status_code,
                        headers=exc.headers, media_type="text/plain")

    @app.get("/", include_in_schema=False)
    def index(request: Request):
        if auth.live_session(app, request.cookies.get(auth.COOKIE)):
            return RedirectResponse("/status", status_code=303)
        return RedirectResponse("/login", status_code=303)

    @app.get("/login", include_in_schema=False)
    def login_form(request: Request):
        return page(request, "login.html")

    @app.post("/login", include_in_schema=False)
    def login(request: Request, username: str = Form(""), password: str = Form("")):
        username = auth.clean_name(username)
        ip = auth.client_ip(request)
        user, outcome = auth.try_login(app.state.users, app.state.ldap_login,
                                       app.state.throttle, username, password, ip)
        if outcome == "blocked":
            audit.event("login_blocked", username, ip=ip)
            return page(request, "login.html", 429,
                        error="Too many failed attempts. Try again later.")
        if user is None:
            # An error in the login check gets the same answer as a wrong password; the
            # audit line says which error it was.
            err = outcome.partition(":")[2]
            audit.event("login_failed", username, ip=ip, **({"error": err} if err else {}))
            return page(request, "login.html", 401,
                        error="Invalid username or password.")
        audit.event("login_ok", user.username, ip=ip, source=user.source)
        resp = RedirectResponse("/", status_code=303)
        start_session(resp, user)
        return resp

    @app.post("/logout", include_in_schema=False)
    def logout(request: Request, s: auth.Session = Depends(auth.verify_csrf)):
        app.state.sessions.drop(request.cookies.get(auth.COOKIE))
        audit.event("logout", s.user.username, ip=auth.client_ip(request))
        resp = RedirectResponse("/login", status_code=303)
        resp.delete_cookie(auth.COOKIE, path="/", secure=True,
                           httponly=True, samesite="strict")
        return resp

    @app.get("/account", include_in_schema=False)
    def account(request: Request, s: auth.Session = Depends(auth.current_session)):
        return page(request, "account.html", user=s.user, csrf=s.csrf)

    @app.post("/account/password", include_in_schema=False)
    def change_password(request: Request, current: str = Form(""),
                        new: str = Form(""), confirm: str = Form(""),
                        s: auth.Session = Depends(auth.verify_csrf)):
        user = s.user
        ctx = dict(user=user, csrf=s.csrf)
        if user.source != "local":
            return page(request, "account.html", 403,
                        error="Password is managed by the directory.", **ctx)
        if new != confirm:
            return page(request, "account.html", 400,
                        error="New passwords do not match.", **ctx)
        ip = auth.client_ip(request)
        if app.state.throttle.blocked(user.username, ip):
            audit.event("password_change_blocked", user.username, ip=ip)
            return page(request, "account.html", 429,
                        error="Too many failed attempts. Try again later.", **ctx)
        if app.state.users.verify(user.username, current) is None:
            app.state.throttle.failed(user.username, ip)
            audit.event("password_change_failed", user.username,
                        ip=auth.client_ip(request))
            return page(request, "account.html", 400,
                        error="Current password is wrong.", **ctx)
        try:
            app.state.users.set_password(user.username, new)
        except UserError as e:
            return page(request, "account.html", 400, error=str(e), **ctx)
        audit.event("password_changed", user.username, ip=auth.client_ip(request))
        # Invalidate every session of this user, then start a fresh one.
        app.state.sessions.drop_user(user.username)
        token = app.state.sessions.create(user)
        resp = page(request, "account.html", user=user, message="Password changed.",
                    csrf=app.state.sessions.get(token).csrf)
        resp.set_cookie(auth.COOKIE, token, httponly=True, secure=True,
                        samesite="strict", path="/")
        return resp

    routes_users.register(app, page)
    routes_keys.register(app, page)
    routes_status.register(app, page)
    routes_hk.register(app, page)
    routes_ports.register(app, page)
    routes_power.register(app, page)
    routes_settings.register(app, page)
    return app
