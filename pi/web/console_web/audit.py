"""Audit log. Never pass passwords, tokens or SNMP communities here."""
import logging

log = logging.getLogger("console_web.audit")
_SENSITIVE = ("password", "passwd", "token", "community", "secret", "csrf")


def event(action: str, user: str | None, **fields) -> None:
    parts = [f"action={action}", f"user={user or '-'}"]
    for key in sorted(fields):
        value = "[redacted]" if any(s in key.lower() for s in _SENSITIVE) \
            else str(fields[key]).replace("\n", " ").replace("\r", " ")
        parts.append(f"{key}={value}")
    log.info(" ".join(parts))
