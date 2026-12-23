"""ACME (Let's Encrypt) settings, the lego command line and certificate info.

Pure helpers shared by the root helper and the web routes. lego 4.9.1 has no environment
variable for the EAB MAC key, so `--hmac` goes on the command line (the process is root-only
and short-lived); every other secret travels in the environment."""
import datetime
import hashlib
import ipaddress
import json
import re
from pathlib import Path

CA_URLS = {
    "letsencrypt": "https://acme-v02.api.letsencrypt.org/directory",
    "staging": "https://acme-staging-v02.api.letsencrypt.org/directory",
}
METHODS = ("http", "pdns", "cloudflare", "acmedns")
SECRET_KEYS = ("pdns_api_key", "cloudflare_token", "eab_hmac")
DEFAULTS = {
    "names": [], "email": "", "ca": "letsencrypt", "ca_url": "", "eab_kid": "", "method": "http",
    "pdns_url": "", "pdns_server": "localhost", "acmedns_url": "", "dns_resolvers": [],
    "secrets_set": {k: False for k in SECRET_KEYS}, "issued_fingerprint": "",
}

_LABEL = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
_EMAIL = re.compile(r"[^@\s]{1,64}@[^@\s]{1,253}\.[^@\s]+")
_PRINTABLE = re.compile(r"[\x21-\x7e]+")
_SERVER_NAME = re.compile(r"[A-Za-z0-9._-]{1,64}")
_KID = re.compile(r"[\x21-\x7e]{1,256}")
MAX_NAMES = 10
MAX_RESOLVERS = 3


def validate_names(lines: list[str], method: str) -> list[str]:
    names = []
    for line in lines:
        n = str(line).strip().lower().rstrip(".")
        if not n:
            continue
        host = n
        if n.startswith("*."):
            if method not in ("pdns", "cloudflare", "acmedns"):
                raise ValueError(f"A wildcard name ({n}) needs a DNS method; the HTTP method cannot issue it.")
            host = n[2:]
        labels = host.split(".")
        if (len(n) > 253 or len(labels) < 2 or not all(_LABEL.fullmatch(x) for x in labels)
                or labels[-1].isdigit()):
            raise ValueError(f"'{line.strip()}' is not a valid fully qualified host name.")
        if n not in names:
            names.append(n)
    if not names:
        raise ValueError("Enter at least one host name.")
    if len(names) > MAX_NAMES:
        raise ValueError(f"At most {MAX_NAMES} names are allowed.")
    return names


def validate_resolvers(items: list[str]) -> list[str]:
    """DNS resolvers lego uses to find each name's zone (--dns.resolvers), as host:port.
    Needed where the local DNS has its own view of a zone (split horizon)."""
    out = []
    for item in items:
        v = str(item).strip().lower().rstrip(".")
        if not v:
            continue
        host, sep, port = v.rpartition(":") if v.count(":") == 1 else (v, "", "")
        if not sep:
            host, port = v, "53"
        ok = port.isdigit() and 1 <= int(port) <= 65535 and len(host) <= 253
        if ok:
            try:
                ok = ipaddress.ip_address(host).version == 4
            except ValueError:
                labels = host.split(".")
                ok = all(_LABEL.fullmatch(x) for x in labels) and not labels[-1].isdigit()
        if not ok:
            raise ValueError(f"'{str(item).strip()[:64]}' is not a valid DNS resolver "
                             "(an IPv4 address or host name, optionally with :port).")
        entry = f"{host}:{int(port)}"
        if entry not in out:
            out.append(entry)
    if len(out) > MAX_RESOLVERS:
        raise ValueError(f"At most {MAX_RESOLVERS} DNS resolvers are allowed.")
    return out


def _url(value, what: str, https_only: bool = False) -> str:
    v = value.strip() if isinstance(value, str) else ""
    ok = re.fullmatch(r"https://[^\s/?#]+[^\s]*" if https_only else r"https?://[^\s/?#]+[^\s]*", v)
    if not ok or len(v) > 256 or re.search(r"[\x00-\x20\x7f]", v):
        raise ValueError(f"{what} must be a {'https' if https_only else 'http or https'} URL of at most 256 characters.")
    return v


def validate_config(raw: dict) -> dict:
    method = raw.get("method", "http")
    if method not in METHODS:
        raise ValueError("Unknown validation method.")
    ca = raw.get("ca", "letsencrypt")
    if ca not in (*CA_URLS, "custom"):
        raise ValueError("Unknown certificate authority.")
    names = validate_names(list(raw.get("names") or []), method)
    email = str(raw.get("email") or "").strip()
    if not _EMAIL.fullmatch(email):
        raise ValueError("A valid contact e-mail address is required.")
    custom = str(raw.get("ca_url") or "").strip()
    if ca == "custom":
        custom = _url(custom, "The CA directory URL", https_only=True)
    else:
        custom = ""
    kid = str(raw.get("eab_kid") or "").strip() if ca == "custom" else ""
    if kid and not _KID.fullmatch(kid):
        raise ValueError("The EAB key ID is not valid.")
    pdns_url = str(raw.get("pdns_url") or "").strip()
    pdns_server = str(raw.get("pdns_server") or "").strip() or "localhost"
    acmedns_url = str(raw.get("acmedns_url") or "").strip()
    if method == "pdns":
        pdns_url = _url(pdns_url, "The PowerDNS API URL")
        if not _SERVER_NAME.fullmatch(pdns_server):
            raise ValueError("The PowerDNS server name is not valid.")
    elif pdns_url:
        pdns_url = _url(pdns_url, "The PowerDNS API URL")
    if method == "acmedns":
        acmedns_url = _url(acmedns_url, "The acme-dns URL")
    elif acmedns_url:
        acmedns_url = _url(acmedns_url, "The acme-dns URL")
    resolvers = raw.get("dns_resolvers") or []
    if not isinstance(resolvers, list):
        raise ValueError("The DNS resolvers are not valid.")
    return {"names": names, "email": email, "ca": ca, "ca_url": custom, "eab_kid": kid, "method": method,
            "pdns_url": pdns_url, "pdns_server": pdns_server, "acmedns_url": acmedns_url,
            "dns_resolvers": validate_resolvers(resolvers)}


def validate_secret(value: str, what: str) -> str:
    v = value.strip() if isinstance(value, str) else ""
    if len(v) > 512:
        raise ValueError(f"The {what} is too long (at most 512 characters).")
    if not _PRINTABLE.fullmatch(v):
        raise ValueError(f"The {what} must be printable ASCII without spaces.")
    return v


def load_config(settings) -> dict:
    try:
        data = json.loads(settings.acme_json.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return json.loads(json.dumps(DEFAULTS))
    if not isinstance(data, dict):
        return json.loads(json.dumps(DEFAULTS))
    cfg = json.loads(json.dumps(DEFAULTS))
    for k, v in data.items():
        if k in cfg and k != "secrets_set":
            cfg[k] = v
    if isinstance(data.get("secrets_set"), dict):
        cfg["secrets_set"] = {k: data["secrets_set"].get(k) is True for k in SECRET_KEYS}
    return cfg


def ca_url(cfg: dict) -> str:
    if cfg.get("ca") == "custom":
        return cfg.get("ca_url", "")
    return CA_URLS.get(cfg.get("ca"), CA_URLS["letsencrypt"])


def fingerprint(cfg: dict) -> str:
    blob = json.dumps([list(cfg.get("names", [])), ca_url(cfg), cfg.get("method"), cfg.get("email", "")])
    return hashlib.sha256(blob.encode()).hexdigest()


def lego_command(cfg: dict, secrets: dict, mode: str, settings, lego: str = "/usr/bin/lego"):
    """(argv, extra env) for `lego run` or `lego renew`. Secrets go in the environment, except the
    EAB MAC key, which lego only takes as --hmac."""
    argv = [lego, "--path", str(settings.acme_dir)]
    argv += ["--email", cfg["email"], "--accept-tos", "--server", ca_url(cfg)]
    for n in cfg["names"]:
        argv += ["--domains", n]
    if cfg.get("eab_kid"):
        if not secrets.get("eab_hmac"):
            raise ValueError("The EAB HMAC is not set.")
        argv += ["--eab", "--kid", cfg["eab_kid"], "--hmac", secrets["eab_hmac"]]
    env = {}
    method = cfg.get("method", "http")
    if method == "http":
        argv += ["--http", "--http.webroot", str(settings.acme_webroot)]
    elif method == "pdns":
        argv += ["--dns", "pdns"]
        env = {"PDNS_API_URL": cfg["pdns_url"], "PDNS_API_KEY": secrets.get("pdns_api_key", ""),
               "PDNS_SERVER_NAME": cfg.get("pdns_server") or "localhost"}
    elif method == "cloudflare":
        argv += ["--dns", "cloudflare"]
        env = {"CLOUDFLARE_DNS_API_TOKEN": secrets.get("cloudflare_token", "")}
    elif method == "acmedns":
        argv += ["--dns", "acme-dns"]
        env = {"ACME_DNS_API_BASE": cfg["acmedns_url"],
               "ACME_DNS_STORAGE_PATH": str(settings.acme_dir / "acme-dns.json")}
    if method != "http":
        for r in cfg.get("dns_resolvers") or []:
            argv += ["--dns.resolvers", r]
    argv += ["run"] if mode == "run" else ["renew", "--days", "30", "--no-random-sleep"]
    return argv, env


def cert_paths(cfg: dict, settings):
    base = cfg["names"][0].replace("*", "_")
    d = settings.acme_dir / "certificates"
    return d / f"{base}.crt", d / f"{base}.key"


def scrub(text: str, secrets: dict) -> str:
    for v in secrets.values():
        if isinstance(v, str) and v:
            text = text.replace(v, "***")
    return text[:500]


def acmedns_cnames(settings, names: list[str]) -> list[tuple[str, str]]:
    try:
        data = json.loads((settings.acme_dir / "acme-dns.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, dict):
        return []
    out = []
    for n in names:
        entry = data.get(n)
        full = entry.get("fulldomain") if isinstance(entry, dict) else None
        if isinstance(full, str) and full:
            out.append((f"_acme-challenge.{n.removeprefix('*.')}", full))
    return out


def read_status(settings) -> dict:
    try:
        data = json.loads(settings.acme_status.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"state": "idle"}
    return data if isinstance(data, dict) and data.get("state") else {"state": "idle"}


def cert_info(path: Path):
    try:
        from cryptography import x509
        from cryptography.x509.oid import NameOID
        cert = x509.load_pem_x509_certificate(Path(path).read_bytes())
        try:
            names = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName)
        except x509.ExtensionNotFound:
            names = []
        if not names:
            names = [a.value for a in cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)]
        cn = cert.issuer.get_attributes_for_oid(NameOID.COMMON_NAME)
        issuer = cn[0].value if cn else cert.issuer.rfc4514_string()
        after = getattr(cert, "not_valid_after_utc", None)
        if after is None:
            after = cert.not_valid_after.replace(tzinfo=datetime.timezone.utc)
        days = (after - datetime.datetime.now(datetime.timezone.utc)).days
        return {"names": list(names), "issuer": str(issuer), "not_after": after.isoformat(), "days_left": days}
    except Exception:
        return None


def cert_kind(settings) -> str:
    if settings.acme_marker.exists():
        return "acme"
    if (settings.etc_dir / "cert.uploaded").exists():
        return "uploaded"
    return "selfsigned"
