"""Command line for the root admin (run as consoleweb via console-web-admin).

    console-web-admin reset-password <user>          new random password on stdout
    console-web-admin create-admin <user> [--if-no-admin]

A new random password is printed alone on stdout; messages go to stderr.
create-admin takes CONSOLE_WEB_ADMIN_PASSWORD from the environment when set
and then prints nothing on stdout.
"""
import argparse
import os
import secrets
import string
import sys

from .config import get_settings
from .users import Role, UserError, UserStore

ALPHABET = string.ascii_letters + string.digits
ENV_PASSWORD = "CONSOLE_WEB_ADMIN_PASSWORD"


def random_password(n: int = 16) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(n))


def _has_local_admin(store: UserStore) -> bool:
    return any(u.role == Role.ADMIN and u.source == "local" and u.enabled
               for u in store.list())


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="console-web-admin")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("reset-password", help="set a new random password for a local user")
    r.add_argument("user")
    c = sub.add_parser("create-admin", help="create a local Admin user")
    c.add_argument("user")
    c.add_argument("--if-no-admin", action="store_true",
                   help="do nothing when an enabled local Admin exists")
    args = p.parse_args(argv)

    store = UserStore(get_settings().users_db)
    try:
        if args.cmd == "reset-password":
            pw = random_password()
            store.set_password(args.user, pw)
            print(f"New password for {args.user}:", file=sys.stderr)
            print(pw)
            return 0
        if args.if_no_admin and _has_local_admin(store):
            print("An enabled local Admin already exists; nothing created.", file=sys.stderr)
            return 0
        given = os.environ.get(ENV_PASSWORD)
        pw = given or random_password()
        store.create(args.user, pw, Role.ADMIN)
        print(f"Created Admin user {args.user}.", file=sys.stderr)
        if not given:
            print(pw)
        return 0
    except UserError as e:
        print(f"console-web-admin: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
