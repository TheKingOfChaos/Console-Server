"""LDAP login for Active Directory and OpenLDAP (ldap3)."""
import json
import os
import re
import ssl
import tempfile
from dataclasses import asdict, dataclass, field, fields
from typing import Literal

import ldap3
from ldap3.core.exceptions import (LDAPCommunicationError, LDAPException,
                                   LDAPSocketOpenError)
from ldap3.utils.conv import escape_filter_chars

from .users import Role

TIMEOUT = 5
AD_CHAIN = "1.2.840.113556.1.4.1941"
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,31}$")
DEFAULT_ATTR = {"ad": "sAMAccountName", "openldap": "uid"}
GENERIC_FAIL = "invalid username or password"


@dataclass
class LdapConfig:
    enabled: bool = False
    uris: list[str] = field(default_factory=list)
    security: Literal["ldaps", "starttls"] = "ldaps"
    verify_cert: bool = True
    ca_file: str | None = None
    bind_dn: str = ""
    base_dn: str = ""
    profile: Literal["ad", "openldap"] = "ad"
    user_attr: str = ""
    group_mode: Literal["memberof", "groupofnames", "posixgroup"] = "memberof"
    group_viewer: str = ""
    group_operator: str = ""
    group_admin: str = ""

    def __post_init__(self):
        if self.profile not in DEFAULT_ATTR:
            self.profile = "ad"
        if self.security not in ("ldaps", "starttls"):
            self.security = "ldaps"
        if self.group_mode not in ("memberof", "groupofnames", "posixgroup"):
            self.group_mode = "memberof"
        if not self.user_attr:
            self.user_attr = DEFAULT_ATTR[self.profile]


@dataclass
class LdapResult:
    ok: bool
    role: Role | None = None
    groups: list[str] = field(default_factory=list)
    error: str | None = None


def load_config(settings) -> LdapConfig:
    try:
        data = json.loads(settings.ldap_json.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError
    except (OSError, ValueError):
        return LdapConfig()
    known = {f.name for f in fields(LdapConfig)}
    try:
        return LdapConfig(**{k: v for k, v in data.items() if k in known})
    except TypeError:
        return LdapConfig()


def save_config(settings, cfg: LdapConfig) -> None:
    path = settings.ldap_json
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".ldap.json.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(asdict(cfg), f, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_secret(settings) -> str:
    try:
        return settings.ldap_secret.read_text(encoding="utf-8").rstrip("\r\n")
    except OSError:
        return ""


def _tls(cfg: LdapConfig):
    if cfg.verify_cert:
        return ldap3.Tls(validate=ssl.CERT_REQUIRED,
                         ca_certs_file=cfg.ca_file or None)
    return ldap3.Tls(validate=ssl.CERT_NONE)


def _default_connect(cfg: LdapConfig):
    def connect(uri, user, password):
        server = ldap3.Server(uri, connect_timeout=TIMEOUT, get_info=ldap3.NONE,
                              use_ssl=(cfg.security == "ldaps"), tls=_tls(cfg))
        conn = ldap3.Connection(server, user=user, password=password,
                                receive_timeout=TIMEOUT, raise_exceptions=False)
        conn.open()
        if cfg.security == "starttls" and not uri.lower().startswith("ldaps"):
            if not conn.start_tls():
                raise LDAPCommunicationError("STARTTLS failed")
        conn.bind()
        return conn
    return connect


def _bound(connect, uris, user, password):
    """First reachable server's connection (bound or not); None if none reachable."""
    for uri in uris:
        try:
            return connect(uri, user, password)
        except (LDAPSocketOpenError, LDAPCommunicationError, OSError):
            continue
    return None


def _norm_dn(dn: str) -> str:
    return re.sub(r"\s*([,=])\s*", r"\1", dn.strip()).lower()


def _ad_member(conn, user_dn: str, group_dn: str) -> bool:
    """AD: transitive membership via the matching-rule-in-chain extension."""
    flt = f"(memberOf:{AD_CHAIN}:={escape_filter_chars(group_dn)})"
    return bool(conn.search(user_dn, flt, search_scope=ldap3.BASE,
                            attributes=[], size_limit=1, time_limit=TIMEOUT)
                and conn.entries)


def _attr_values(entry, name) -> list[str]:
    try:
        v = entry[name].values
    except (KeyError, ldap3.core.exceptions.LDAPKeyError):
        return []
    return [str(x) for x in v]


def _groups(cfg, conn, user_dn, entry, username):
    wanted = [(Role.ADMIN, cfg.group_admin), (Role.OPERATOR, cfg.group_operator),
              (Role.VIEWER, cfg.group_viewer)]
    wanted = [(r, g) for r, g in wanted if g.strip()]
    hits: list[tuple[Role, str]] = []
    if cfg.profile == "ad":
        hits = [(r, g) for r, g in wanted if _ad_member(conn, user_dn, g)]
    elif cfg.group_mode == "memberof":
        have = {_norm_dn(g) for g in _attr_values(entry, "memberOf")}
        hits = [(r, g) for r, g in wanted if _norm_dn(g) in have]
    else:
        if cfg.group_mode == "groupofnames":
            flt = (f"(&(objectClass=groupOfNames)"
                   f"(member={escape_filter_chars(user_dn)}))")
        else:
            flt = (f"(&(objectClass=posixGroup)"
                   f"(memberUid={escape_filter_chars(username)}))")
        have = set()
        if conn.search(cfg.base_dn, flt, attributes=[], time_limit=TIMEOUT):
            have = {_norm_dn(e.entry_dn) for e in conn.entries}
        hits = [(r, g) for r, g in wanted if _norm_dn(g) in have]
    role = max((r for r, _ in hits), default=None)
    return role, [g for _, g in hits]


def _lookup(cfg, secret, username, password, connect) -> LdapResult:
    """Find the user; verify the password when one is given."""
    username = (username or "").strip().lower()
    if not USERNAME_RE.match(username):
        return LdapResult(False, error=GENERIC_FAIL)
    if cfg.bind_dn and not secret:
        return LdapResult(False, error="LDAP bind password not set")
    if not cfg.uris:
        return LdapResult(False, error="LDAP server not reachable (none configured)")
    connect = connect or _default_connect(cfg)
    try:
        svc = _bound(connect, cfg.uris, cfg.bind_dn or None, secret or None)
        if svc is None:
            return LdapResult(False, error="LDAP server not reachable")
        try:
            if not svc.bound:
                return LdapResult(False, error="LDAP service bind failed")
            obj = "user" if cfg.profile == "ad" else "person"
            flt = (f"(&(objectClass={obj})"
                   f"({cfg.user_attr}={escape_filter_chars(username)}))")
            attrs = ["memberOf"] if cfg.group_mode == "memberof" else []
            if not svc.search(cfg.base_dn, flt, attributes=attrs, size_limit=2,
                              time_limit=TIMEOUT) or len(svc.entries) != 1:
                return LdapResult(False, error=GENERIC_FAIL)
            entry = svc.entries[0]
            user_dn = entry.entry_dn
            if password is not None:
                if not password:
                    return LdapResult(False, error=GENERIC_FAIL)
                u = _bound(connect, cfg.uris, user_dn, password)
                if u is None:
                    return LdapResult(False, error="LDAP server not reachable")
                ok = u.bound
                try:
                    u.unbind()
                except LDAPException:
                    pass
                if not ok:
                    return LdapResult(False, error=GENERIC_FAIL)
            role, groups = _groups(cfg, svc, user_dn, entry, username)
        finally:
            try:
                svc.unbind()
            except LDAPException:
                pass
    except LDAPException as e:
        return LdapResult(False, error=f"LDAP error: {type(e).__name__}")
    if role is None:
        return LdapResult(False, groups=groups,
                          error="not in any console-server group")
    return LdapResult(True, role, groups)


def ldap_login(cfg, secret, username, password, *, connect=None) -> LdapResult:
    if not password:
        return LdapResult(False, error=GENERIC_FAIL)
    return _lookup(cfg, secret, username, password, connect)


def test_lookup(cfg, secret, username, *, connect=None) -> LdapResult:
    return _lookup(cfg, secret, username, None, connect)
test_lookup.__test__ = False  # not a pytest test
