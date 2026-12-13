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
                                   LDAPSocketOpenError,
                                   LDAPSSLConfigurationError,
                                   LDAPSSLNotSupportedError,
                                   LDAPStartTLSError)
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
        # No referral chasing: ldap3 would re-bind with these credentials on
        # whatever host the referral names, possibly in cleartext.
        server = ldap3.Server(uri, connect_timeout=TIMEOUT, get_info=ldap3.NONE,
                              use_ssl=(cfg.security == "ldaps"), tls=_tls(cfg),
                              allowed_referral_hosts=[])
        conn = ldap3.Connection(server, user=user, password=password,
                                receive_timeout=TIMEOUT, raise_exceptions=False,
                                auto_referrals=False)
        try:
            conn.open()
            if cfg.security == "starttls":
                if not conn.start_tls():
                    raise LDAPStartTLSError("STARTTLS failed")
            conn.bind()
        except BaseException:
            try:
                conn.unbind()
            except Exception:
                pass
            raise
        return conn
    return connect


class _ConnError(Exception):
    pass


def _is_tls_error(e: BaseException) -> bool:
    if isinstance(e, (LDAPStartTLSError, LDAPSSLConfigurationError,
                      LDAPSSLNotSupportedError, ssl.SSLError)):
        return True
    if isinstance(e.__cause__, ssl.SSLError):
        return True
    text = str(e).lower()
    return any(w in text for w in ("certificate", "ssl", "tls", "handshake"))


def _bound(connect, uris, user, password):
    """(connection, uri) of the first server that answers, preferred URI first.

    The connection may be unbound (bad credentials). Raises _ConnError."""
    tls = False
    for uri in uris:
        try:
            return connect(uri, user, password), uri
        except (LDAPSocketOpenError, LDAPCommunicationError, LDAPSSLConfigurationError,
                LDAPSSLNotSupportedError, LDAPStartTLSError, OSError) as e:
            tls = tls or _is_tls_error(e)
    raise _ConnError("TLS/certificate error" if tls else "LDAP server not reachable")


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


def _member_of_group(conn, group_dn: str, flt: str) -> bool:
    """BASE-scope check on the group entry itself (groups may live anywhere)."""
    return bool(conn.search(group_dn, flt, search_scope=ldap3.BASE,
                            attributes=[], size_limit=1, time_limit=TIMEOUT)
                and conn.entries)


def _groups(cfg, conn, user_dn, entry, uid):
    wanted = [(Role.ADMIN, cfg.group_admin), (Role.OPERATOR, cfg.group_operator),
              (Role.VIEWER, cfg.group_viewer)]
    wanted = [(r, g) for r, g in wanted if g.strip()]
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
                   f"(memberUid={escape_filter_chars(uid)}))")
        hits = [(r, g) for r, g in wanted if _member_of_group(conn, g, flt)]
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
        svc, uri = _bound(connect, cfg.uris, cfg.bind_dn or None, secret or None)
        try:
            if not svc.bound:
                return LdapResult(False, error="LDAP service bind failed")
            obj = "user" if cfg.profile == "ad" else "person"
            flt = (f"(&(objectClass={obj})"
                   f"({cfg.user_attr}={escape_filter_chars(username)}))")
            attrs = [cfg.user_attr] + (["memberOf"] if cfg.group_mode == "memberof" else [])
            if not svc.search(cfg.base_dn, flt, attributes=attrs, size_limit=2,
                              time_limit=TIMEOUT) or len(svc.entries) != 1:
                return LdapResult(False, error=GENERIC_FAIL)
            entry = svc.entries[0]
            user_dn = entry.entry_dn
            if password is not None:
                if not password:
                    return LdapResult(False, error=GENERIC_FAIL)
                u, _ = _bound(connect, [uri] + [x for x in cfg.uris if x != uri],
                              user_dn, password)
                ok = u.bound
                try:
                    u.unbind()
                except LDAPException:
                    pass
                if not ok:
                    return LdapResult(False, error=GENERIC_FAIL)
            vals = _attr_values(entry, cfg.user_attr)
            role, groups = _groups(cfg, svc, user_dn, entry,
                                   vals[0] if vals else username)
        finally:
            try:
                svc.unbind()
            except LDAPException:
                pass
    except _ConnError as e:
        return LdapResult(False, error=str(e))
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
