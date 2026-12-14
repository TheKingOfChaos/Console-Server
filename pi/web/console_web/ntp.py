"""NTP servers for systemd-timesyncd: validation, the drop-in text and the sync status."""
import ipaddress
import re
import subprocess

MAX_SERVERS = 5
_LABEL = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
HEADER = "# Written by console-web. Edit on the Settings page.\n"


def _server(s: str) -> str:
    s = s.strip().lower()
    try:
        return str(ipaddress.ip_address(s))
    except ValueError:
        pass
    if len(s) <= 253 and s and all(_LABEL.fullmatch(label) for label in s.split(".")):
        return s
    raise ValueError(f"Not a valid host name or IP address: {s[:64]}")


def validate_servers(lines: list[str]) -> list[str]:
    servers = [_server(x) for x in lines if x.strip()]
    if len(servers) > MAX_SERVERS:
        raise ValueError(f"At most {MAX_SERVERS} time servers.")
    return servers


def dropin_text(servers: list[str]) -> str:
    return HEADER + "[Time]\nNTP=" + " ".join(servers) + "\n"


def current_servers(settings) -> list[str]:
    try:
        text = settings.ntp_dropin.read_text(encoding="utf-8")
    except OSError:
        return []
    for line in text.splitlines():
        if line.startswith("NTP="):
            return line[4:].split()
    return []


def parse_timesync(text: str) -> dict:
    keys = {"Server": "server", "Offset": "offset", "Stratum": "stratum"}
    out = {}
    for line in text.splitlines():
        name, sep, val = line.partition(":")
        name = name.strip()
        if sep and name in keys and val.strip():
            out[keys[name]] = val.strip()
    return out


def status(run=subprocess.run) -> dict:
    try:
        synced = run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"], capture_output=True,
                     text=True, timeout=5, check=True).stdout.strip() == "yes"
        detail = run(["timedatectl", "timesync-status"], capture_output=True, text=True,
                     timeout=5, check=True).stdout
        return {"synced": synced, **parse_timesync(detail)}
    except Exception:
        return {"synced": None}
