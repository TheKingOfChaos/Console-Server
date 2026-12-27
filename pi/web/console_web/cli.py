"""Command line for the root admin (run as consoleweb via console-web-admin).

    console-web-admin reset-password <user>          new random password on stdout
    console-web-admin create-admin <user> [--if-no-admin]
    console-web-admin apply [--check]                settings and users, JSON on stdin (see manage.py)
    console-web-admin export                         the same JSON from this Pi, without passwords

A new random password is printed alone on stdout; messages go to stderr.
Passwords are never taken from the command line or environment: those end up in
sudo's journal line (readable by the adm group), shell history and ps.
"""
import argparse
import json
import logging
import logging.handlers
import secrets
import string
import sys

from . import audit, manage, ports
from .config import get_settings
from .users import Role, UserError, UserStore

MAX_STDIN = 1024 * 1024
ALPHABET = string.ascii_letters + string.digits


def random_password(n: int = 16) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(n))


def _has_local_admin(store: UserStore) -> bool:
    return any(u.role == Role.ADMIN and u.source == "local" and u.enabled
               for u in store.list())


def _log_to_journal() -> None:
    """Audit lines, as the web page writes them: journalctl -t console-web-admin."""
    try:
        handler = logging.handlers.SysLogHandler("/dev/log", logging.handlers.SysLogHandler.LOG_AUTH)
    except OSError:
        return
    handler.ident = "console-web-admin: "
    audit.log.addHandler(handler)
    audit.log.setLevel(logging.INFO)


def _apply(store, settings, check: bool) -> int:
    raw = sys.stdin.buffer.read(MAX_STDIN + 1)
    try:
        if len(raw) > MAX_STDIN:
            raise ValueError
        spec = json.loads(raw)
    except (ValueError, RecursionError):
        result = {"changed": False, "changes": [], "error": "the input is not valid JSON, or over 1 MB"}
    else:
        result = manage.apply(spec, store, settings, check)
    print(json.dumps(result))
    return 1 if result["error"] else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="console-web-admin")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("reset-password", help="set a new random password for a local user")
    r.add_argument("user")
    c = sub.add_parser("create-admin", help="create a local Admin user")
    c.add_argument("user")
    c.add_argument("--if-no-admin", action="store_true",
                   help="do nothing when an enabled local Admin exists")
    a = sub.add_parser("apply", help="set up settings and users from JSON on stdin")
    a.add_argument("--check", action="store_true", help="show what would change, change nothing")
    sub.add_parser("export", help="show the settings and users as JSON, without passwords")
    args = p.parse_args(argv)

    settings = get_settings()
    store = UserStore(settings.users_db)
    try:
        if args.cmd == "apply":
            _log_to_journal()
            return _apply(store, settings, args.check)
        if args.cmd == "export":
            print(json.dumps(manage.export(store, settings), indent=2))
            return 0
        if args.cmd == "reset-password":
            pw = random_password()
            store.set_password(args.user, pw)
            store.sign_out(args.user)
            print(f"New password for {args.user}:", file=sys.stderr)
            print(pw)
            return 0
        if args.if_no_admin and _has_local_admin(store):
            print("An enabled local Admin already exists; nothing created.", file=sys.stderr)
            return 0
        pw = random_password()
        store.create(args.user, pw, Role.ADMIN)
        print(f"Created Admin user {args.user}.", file=sys.stderr)
        print(pw)
        return 0
    except (UserError, ports.PortSettingsError) as e:
        print(f"console-web-admin: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
