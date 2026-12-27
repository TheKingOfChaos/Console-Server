"""`console-web-admin apply` and `export`: settings and local users as one JSON document (used by the Ansible role).

Only what is in the document is looked at, and only what differs is changed. Everything is checked before
the first change. The lines about changes, and the errors, never contain a password or other secret."""
import json
import os
from dataclasses import asdict, dataclass
from typing import Callable

from . import acme, audit, helper_client, ldap_auth, lldp, ntp, ports, sshkeys, validate
from .users import MAX_KEYS, Role, UserError, UserStore, _check_password, _norm

SECTIONS = ("hostname", "ports", "users", "snmp", "lldp", "ldap", "ntp")
USER_FIELDS = {"name", "state", "role", "enabled", "password", "update_password", "ssh_keys"}
SNMP_PUBLIC = ("enabled", "v2c_enabled", "v3_enabled", "sys_name", "location", "contact", "sys_descr", "sources",
               "v3_user")
SNMP_SECRET = ("community", "v3_auth_pass", "v3_priv_pass")
LDAP_PUBLIC = ("enabled", "uris", "security", "verify_cert", "bind_dn", "base_dn", "profile", "user_attr",
               "group_mode", "group_viewer", "group_operator", "group_admin")


class ApplyError(Exception):
    pass


@dataclass
class Step:
    text: str                   # what the caller sees
    action: str                 # audit log
    fields: dict
    run: Callable[[], object]


def _object(v, what: str, allowed=None) -> dict:
    if not isinstance(v, dict):
        raise ApplyError(f"{what} must be a set of name: value")
    extra = sorted(str(k) for k in set(v) - set(allowed)) if allowed is not None else []
    if extra:
        raise ApplyError(f"{what}: unknown setting {extra[0][:64]!r}")
    return v


def _bool(v, what: str) -> bool:
    if not isinstance(v, bool):
        raise ApplyError(f"{what} must be true or false")
    return v


def _text(v, what: str) -> str:
    if not isinstance(v, str):
        raise ApplyError(f"{what} must be text (put it in quotes)")
    return v


def _list(v, what: str) -> list:
    if not isinstance(v, list):
        raise ApplyError(f"{what} must be a list")
    return v


def _call(settings, verb: str, payload: dict) -> dict:
    try:
        return helper_client.run(verb, payload, settings)
    except helper_client.HelperError as e:
        raise ApplyError(str(e)) from None


def _json_file(path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


# ---- one function for each part: the wanted value -> steps

def _hostname(settings, want):
    name = validate.hostname(want)
    old = hostname_now(settings)
    if name == old:
        return []

    def go():
        _call(settings, "set-hostname", {"hostname": name})
        if acme.cert_kind(settings) == "selfsigned":    # it has the name in it
            _call(settings, "cert-selfsigned", {})
            _call(settings, "web-restart", {})
    return [Step(f"hostname: {old} -> {name}", "hostname_changed", {"hostname": name}, go)]


def _ports(settings, want):
    want = _object(want, "ports")
    try:
        new = ports.load_port_settings(settings, strict=True)
    except ports.PortSettingsError as e:
        raise ApplyError(str(e)) from None
    texts = []
    for name, v in want.items():
        validate.port_name(name)
        _object(v, name, ("label", "baud"))
        for key, check in (("label", validate.label), ("baud", validate.baud)):
            if key not in v:
                continue
            try:
                value = check(v[key])
            except ValueError as e:
                raise ApplyError(f"{name}: {e}") from None
            if value != new[name][key]:
                texts.append(f"{name} {key}: {new[name][key]!r} -> {value!r}")
                new[name][key] = value
    if not texts:
        return []
    # conserver takes all ports at once, so this is one step
    return [Step("\n".join(texts), "port_settings", {"changes": "; ".join(texts)},
                 lambda: _call(settings, "conserver-apply", {"ports": new}))]


def _snmp(settings, want):
    want = _object(want, "snmp", SNMP_PUBLIC + SNMP_SECRET)
    old = _json_file(settings.snmp_json)
    payload = {**{k: old[k] for k in SNMP_PUBLIC if k in old}, **want}
    changes = _call(settings, "snmp-apply", {**payload, "check": True})["changes"]
    if not changes:
        return []
    return [Step(f"snmp: {', '.join(changes)}", "snmp_changed", {"changed": ",".join(changes)},
                 lambda: _call(settings, "snmp-apply", payload))]


def _ldap(settings, want):
    want = dict(_object(want, "ldap", LDAP_PUBLIC + ("secret", "ca_pem")))
    old = asdict(ldap_auth.load_config(settings))
    payload = {}
    if want.get("secret"):
        payload["secret"] = _text(want["secret"], "ldap secret")
    want.pop("secret", None)
    config = {k: old[k] for k in LDAP_PUBLIC}
    if "ca_pem" in want:                                # empty = no own CA
        config["ca_file"] = _text(want.pop("ca_pem"), "ldap ca_pem").strip() or None
    if want.get("profile", old["profile"]) != old["profile"]:
        config["user_attr"] = ""                        # the default of the new profile
    config.update(want)
    payload["config"] = config
    changes = _call(settings, "ldap-config", {**payload, "check": True})["changes"]
    if not changes:
        return []
    return [Step(f"ldap: {', '.join(changes)}", "ldap_config_changed", {"changed": ",".join(changes)},
                 lambda: _call(settings, "ldap-config", payload))]


def _lldp(settings, want):
    on = _bool(_object(want, "lldp", ("enabled",)).get("enabled"), "lldp enabled")
    if on == lldp.load_config(settings)["enabled"]:
        return []
    return [Step(f"lldp: {'on' if on else 'off'}", "lldp_apply", {"enabled": on},
                 lambda: _call(settings, "lldp-apply", {"enabled": on}))]


def _ntp(settings, want):
    servers = ntp.validate_servers([_text(s, "ntp server") for s in _list(want, "ntp")])
    old = ntp.current_servers(settings)
    if servers == old:
        return []
    return [Step(f"ntp: {' '.join(old) or 'default'} -> {' '.join(servers) or 'default'}", "ntp_saved",
                 {"servers": len(servers)}, lambda: _call(settings, "ntp-apply", {"servers": servers}))]


def _keys(name, texts) -> dict:
    out = {}
    for i, text in enumerate(_list(texts, f"{name}: ssh_keys"), 1):
        try:
            key = sshkeys.parse(_text(text, f"{name}: SSH key {i}"))
        except ValueError as e:
            raise ApplyError(f"{name}: SSH key {i}: {e}") from None
        out[key.fingerprint] = key
    if len(out) > MAX_KEYS:
        raise ApplyError(f"{name}: at most {MAX_KEYS} SSH keys")
    return out


def _users(store: UserStore, want):
    """(steps to do first, steps to do last): rights are given before others are taken away, so there is
    always an Admin on the way."""
    from .cli import random_password
    have = {u.username: u for u in store.list()}
    admins = {n for n, u in have.items() if u.source == "local" and u.enabled and u.role == Role.ADMIN}
    first, last, seen = [], [], set()
    for u in _list(want, "users"):
        _object(u, "user", USER_FIELDS)
        name = _norm(_text(u.get("name"), "user name"))
        if name in seen:
            raise ApplyError(f"{name}: in the list twice")
        seen.add(name)
        old = have.get(name)
        state, mode = u.get("state", "present"), u.get("update_password", "on_create")
        if state not in ("present", "absent"):
            raise ApplyError(f"{name}: state must be present or absent")
        if mode not in ("on_create", "always"):
            raise ApplyError(f"{name}: update_password must be on_create or always")
        if old and old.source != "local":
            raise ApplyError(f"{name}: this is a user from LDAP, not a local user")
        if state == "absent":
            admins.discard(name)
            if old:
                last.append(Step(f"user {name}: delete", "user_deleted", {"target": name},
                                 lambda n=name: store.delete(n)))
            continue

        role = Role.parse(_text(u["role"], f"{name}: role")) if "role" in u else old.role if old else Role.VIEWER
        enabled = _bool(u["enabled"], f"{name}: enabled") if "enabled" in u else old.enabled if old else True
        password = u.get("password")
        if password is not None:
            try:
                _check_password(_text(password, f"{name}: password"))
            except UserError as e:
                raise ApplyError(f"{name}: {e}") from None
        keys = _keys(name, u["ssh_keys"]) if "ssh_keys" in u else None
        admins.discard(name)
        if role == Role.ADMIN and enabled:
            admins.add(name)

        if not old:
            if password is None and (role == Role.ADMIN or not keys):
                raise ApplyError(f"{name}: a new user needs a password (or SSH keys only, if not an Admin)")
            first.append(Step(f"user {name}: create as {role.name.lower()}", "user_created",
                              {"target": name, "role": role.name.lower()},
                              lambda n=name, p=password, r=role: store.create(n, p or random_password(32), r)))
        else:
            if role != old.role:
                (first if role > old.role else last).append(
                    Step(f"user {name}: role {old.role.name.lower()} -> {role.name.lower()}", "user_role_changed",
                         {"target": name, "old_role": old.role.name.lower(), "new_role": role.name.lower()},
                         lambda n=name, r=role: store.set_role(n, r)))
            if password is not None and mode == "always" and not store.password_is(name, password):
                def new_password(n=name, p=password):
                    store.set_password(n, p)
                    store.sign_out(n)
                first.append(Step(f"user {name}: new password", "user_password_reset", {"target": name}, new_password))
        if keys is not None:
            stored = {k.fingerprint: k for k in store.keys(name)} if old else {}
            # removed first: the user may have the most keys allowed
            for fp in stored.keys() - keys.keys():
                first.append(Step(f"user {name}: remove SSH key {fp}", "ssh_key_removed", {"target": name, "key": fp},
                                  lambda n=name, f=fp: store.delete_key(n, f)))
            for fp, key in keys.items():
                if fp not in stored:
                    first.append(Step(f"user {name}: add SSH key {fp}", "ssh_key_added", {"target": name, "key": fp},
                                      lambda n=name, k=key: store.add_key(n, k)))
        if enabled != (old.enabled if old else True):
            (first if enabled else last).append(
                Step(f"user {name}: {'enable' if enabled else 'disable'}",
                     "user_enabled" if enabled else "user_disabled", {"target": name},
                     lambda n=name, e=enabled: store.set_enabled(n, e)))
    if not admins:
        raise ApplyError("users: this would leave no enabled local Admin")
    return first, last


def plan(spec, store: UserStore, settings) -> list[Step]:
    _object(spec, "the settings", SECTIONS)
    first, last = _users(store, spec["users"]) if "users" in spec else ([], [])
    steps = []
    for name, fn in (("ports", _ports), ("snmp", _snmp), ("lldp", _lldp), ("ldap", _ldap), ("ntp", _ntp),
                     ("hostname", _hostname)):      # hostname last: it can restart the web page
        if name in spec:
            try:
                steps += fn(settings, spec[name])
            except ApplyError as e:
                raise ApplyError(str(e) if str(e).startswith((name, "serial")) else f"{name}: {e}") from None
            except ValueError as e:
                raise ApplyError(f"{name}: {e}") from None
    return first + last + steps


def apply(spec, store: UserStore, settings, check: bool = False) -> dict:
    """{"changed", "changes", "error"}. With an error, "changes" is what was done before it."""
    try:
        steps = plan(spec, store, settings)
    except (ApplyError, UserError) as e:
        return {"changed": False, "changes": [], "error": str(e)}
    done = []
    who = os.environ.get("SUDO_USER") or "root"
    for s in steps:
        if not check:
            try:
                s.run()
            except (ApplyError, UserError) as e:
                audit.event(s.action, who, via="console-web-admin", result="failed", error=str(e), **s.fields)
                return {"changed": bool(done), "changes": done, "error": f"{s.text.splitlines()[0]}: {e}"}
            audit.event(s.action, who, via="console-web-admin", **s.fields)
        done += s.text.splitlines()
    return {"changed": bool(done), "changes": done, "error": None}


def hostname_now(settings) -> str:
    try:
        return (settings.root / "etc/hostname").read_text(encoding="utf-8").strip().split(".")[0]
    except OSError:
        return ""


def export(store: UserStore, settings) -> dict:
    """The present settings in the form apply() takes, without passwords and other secrets."""
    default = {"label": "", "baud": ports.DEFAULT_BAUD}
    snmp = _json_file(settings.snmp_json)
    ldap = asdict(ldap_auth.load_config(settings))
    return {
        "hostname": hostname_now(settings),
        "ports": {n: v for n, v in ports.load_port_settings(settings, strict=True).items() if v != default},
        "users": [{"name": u.username, "role": u.role.name.lower(), "enabled": u.enabled,
                   "ssh_keys": store.key_lines(u.username)} for u in store.list() if u.source == "local"],
        "snmp": {k: snmp[k] for k in SNMP_PUBLIC if k in snmp},
        "lldp": lldp.load_config(settings),
        "ldap": {k: ldap[k] for k in LDAP_PUBLIC},
        "ntp": ntp.current_servers(settings),
    }
