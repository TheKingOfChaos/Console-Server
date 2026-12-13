"""Audit log. Never pass passwords, tokens or SNMP communities here."""
import json
import logging

log = logging.getLogger("console_web.audit")
_SENSITIVE = ("password", "passwd", "token", "community", "secret", "csrf")


def _q(value, limit: int) -> str:
    text = str(value)[:limit]
    if not text:
        return "-"
    if text.isprintable() and not any(c in text for c in ' ="\\'):
        return text
    return json.dumps(text)


def event(action: str, user: str | None, **fields) -> None:
    parts = [f"action={_q(action, 64)}", f"user={_q(user or '-', 64)}"]
    for key in sorted(fields):
        value = "[redacted]" if any(x in key.lower() for x in _SENSITIVE) \
            else _q(fields[key], 200)
        parts.append(f"{_q(key, 32)}={value}")
    log.info(" ".join(parts))
