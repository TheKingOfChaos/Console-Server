#!/usr/bin/env python3
"""Read the config of a Juniper on a console server port and compare it with a backup file.

    python tools/junos_compare.py --host admin@<pi> --port 3 --user <junos user> --backup mx104.conf

Changes nothing on the Juniper: it logs in, runs "show configuration" and logs out.
--host can also come from the environment variable CONSOLE_SERVER. It is a login on the Pi with an SSH key.
The backup can be curly-brace or "set" format, plain or .gz; the config is read in the same format.
Lines only in the backup start with "-", lines only on the Juniper with "+".

The Pi logs all console output, so the config is also written to /var/log/conserver/serialN.log there.

Exit code: 0 = same, 1 = different, 2 = error.
"""
import argparse
import codecs
import difflib
import getpass
import gzip
import os
import queue
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

PROMPT = r"(?:^|[\r\n])(?P<prompt>[\w.-]+@[\w.-]+(?::\S*)? ?[>#%$][ \t]*)$"    # user@host>, root@host:~ # or root@host%<TAB>
SHELL = r"(?:^|[\r\n])(?P<shell>[%#$][ \t]*)$"                      # bare shell prompt
LOGIN = r"login: ?$"
PASSWORD = r"[Pp]assword: ?$"
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[=>]|[\x00\x07]")
SET_LINE = re.compile(r"(set|deactivate|activate|protect|delete|annotate) ")


class Error(Exception):
    pass


# ---- text ----

def read_backup(path):
    data = Path(path).read_bytes()
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):      # PowerShell's > writes UTF-16
        return data.decode("utf-16")
    return data.decode("utf-8-sig", "replace")


def read_login(path):
    """User name and password from a file with the lines username=... and password=..."""
    found = dict(re.findall(r"^(username|password)=(.*?)\s*$", read_backup(path), re.M))
    if not found.get("username") or not found.get("password"):
        raise Error(f"{path} needs the lines username=... and password=...")
    return found["username"], found["password"]


def normalize(text):
    """The config lines, without what differs between two readings of the same config."""
    lines = []
    for line in text.replace("\r\n", "\n").split("\n"):
        line = re.sub(r"\s*## SECRET-DATA$", "", line.rstrip())
        # "#": "## Last commit: ..." and the headers backup tools add. {master}, [edit]: CLI banners.
        if not line or line.startswith("#") or re.fullmatch(r"\{\w+(:\w+)*\}|\[edit.*\]", line):
            continue
        lines.append(line)
    return lines


def is_set_format(lines):
    return sum(bool(SET_LINE.match(x)) for x in lines) > len(lines) / 2


def paths(lines):
    """For each line of a curly-brace config: the sections it is in."""
    stack, out = [], []
    for line in lines:
        s = line.strip()
        if s == "}" and stack:
            stack.pop()
        out.append(" ".join(stack))
        if s.endswith("{"):
            stack.append(s[:-1].strip())
    return out


def compare(old, new, old_name, new_name):
    """Unified diff; each part starts with the section of its first change."""
    groups = list(difflib.SequenceMatcher(None, old, new, autojunk=False).get_grouped_opcodes(3))
    if not groups:
        return []
    old_paths, new_paths = paths(old), paths(new)
    out = [f"--- {old_name}", f"+++ {new_name}"]
    for group in groups:
        tag, i1, i2, j1, j2 = next(op for op in group if op[0] != "equal")
        where = old_paths[i1] if i2 > i1 else new_paths[j1]
        first, last = group[0], group[-1]
        out.append(f"@@ -{first[1] + 1},{last[2] - first[1]} +{first[3] + 1},{last[4] - first[3]} @@ {where}".rstrip())
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                out += [" " + x for x in old[i1:i2]]
            else:
                out += ["-" + x for x in old[i1:i2]] + ["+" + x for x in new[j1:j2]]
    return out


# ---- console ----

class Console:
    """A conserver session through ssh: send text, wait for text."""

    def __init__(self, command, progress=False):
        self.buf = ""
        # a letter such as ø is two bytes, which can arrive apart
        self.decode = codecs.getincrementaldecoder("utf-8")("replace").decode
        self.progress = progress
        self.queue = queue.Queue()
        self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, bufsize=0)
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        while True:
            try:
                data = os.read(self.proc.stdout.fileno(), 4096)
            except OSError:
                data = b""
            self.queue.put(data)
            if not data:
                return

    def send(self, text):
        try:
            self.proc.stdin.write(text.encode())
        except OSError:
            raise Error("the connection to the console server was lost")

    def pump(self, timeout):
        """Add what arrives within timeout to buf. False when nothing did."""
        try:
            data = self.queue.get(timeout=timeout)
        except queue.Empty:
            return False
        if not data:
            self.queue.put(b"")
            last = self.buf.strip().splitlines()[-1:] or ["no message"]
            raise Error(f"the console server closed the connection: {last[0]}")
        self.buf += self.decode(data)
        return True

    def _quiet(self, seconds):
        try:
            return not self.pump(seconds)
        except Error:                               # closed: nothing more comes; the next send or wait reports it
            return True

    def expect(self, *patterns, timeout=15, settle=0.4):
        """Wait until buf matches one of patterns and stays quiet for settle seconds.

        timeout is how long the line may be silent. Returns (index, match, text) and empties buf.
        """
        shown = 0
        deadline = time.monotonic() + timeout
        while True:
            # Every pattern is for the end of the text, so the tail is enough: a big config stays fast.
            tail = ANSI.sub("", self.buf[-600:])
            for i, pattern in enumerate(patterns):
                m = re.search(pattern, tail)
                if m and self._quiet(settle):
                    text, self.buf = self.buf, ""
                    return i, m, text
                if m:
                    deadline = time.monotonic() + timeout
                    break
            else:
                if self.pump(max(0.05, min(1, deadline - time.monotonic()))):
                    deadline = time.monotonic() + timeout
                elif time.monotonic() >= deadline:
                    raise Error(f"no expected answer from the port for {timeout} s")
            if self.progress and len(self.buf) - shown > 2048:
                shown = len(self.buf)
                print(f"\r  {shown // 1024} KB", end="", file=sys.stderr, flush=True)

    def close(self):
        try:
            self.proc.stdin.write(b"\x05c.")        # conserver: disconnect
            self.proc.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            self.proc.kill()


def check_attached(text, port):
    if "not found" in text:
        raise Error(f"the console server has no port serial{port}")
    if "console is down" in text:
        raise Error(f"serial{port} is down: is that board connected?")
    m = re.search(r"\[no, (\S+) is attached\]", text)
    if m or "read-only" in text:
        raise Error(f"serial{port} is in use by {m.group(1) if m else 'someone else'}. Disconnect there first (Ctrl-E c .)")


class Junos:
    def __init__(self, con):
        self.con = con
        self.logged_in = False

    def login(self, user, password):
        con = self.con
        for _ in range(4):
            con.send("\r")
            try:
                i, m, _text = con.expect(LOGIN, PASSWORD, PROMPT, SHELL, timeout=8)
            except Error:
                if con.proc.poll() is not None:
                    raise
                continue
            if i == 0:
                break
            if i >= 2:
                raise Error("someone is already logged in on this port. Log that session out first, "
                            "so that no unsaved work is lost")
        else:
            raise Error("no login prompt. Check the cable and the baud rate (Ports page)")
        con.send(user + "\r")
        con.expect(PASSWORD)
        self.logged_in = True                       # until we know better: logout() must try
        con.send(password + "\r")
        i, m, _text = con.expect(LOGIN, PROMPT, SHELL, timeout=60)
        if i == 0:
            self.logged_in = False
            raise Error("the Juniper refused the user name or password")
        prompt = (m.group("prompt") if i == 1 else m.group("shell")).strip()
        if prompt[-1] in "%#$":                     # root starts in the shell
            con.send("cli\r")
            _i, m, _text = con.expect(PROMPT, timeout=60)
            prompt = m.group("prompt").strip()
        if not prompt.endswith(">"):
            raise Error(f"unexpected prompt: {prompt}")
        self.prompt = r"[\r\n]" + re.escape(prompt) + r" ?$"

    def run(self, command, timeout=60):
        """The output of one command, without its echo and the prompt after it."""
        self.con.send(command + "\r")
        _i, _m, text = self.con.expect(self.prompt, timeout=timeout)
        text = ANSI.sub("", text).replace("\r", "")
        return text.partition("\n")[2].rpartition("\n")[0]

    def config(self, set_format):
        show = "show configuration" + (" | display set" if set_format else "")
        self.con.progress, progress = False, self.con.progress
        count = re.search(r"Count: (\d+) lines", self.run(show + " | count", 180))
        self.con.progress = progress
        text = self.run(show + " | no-more", 180)
        if progress:
            print(file=sys.stderr)
        if re.search(r"^\s*(error: |syntax error|unknown command|\^$)", text, re.M):
            raise Error("the Juniper did not accept the command:\n" + text[:300])
        if not normalize(text):
            raise Error("the Juniper sent an empty config. May this user see it?")
        return text, int(count.group(1)) if count else None

    def logout(self):
        """Back to the login prompt. False when that could not be confirmed."""
        if not self.logged_in:
            return True
        try:
            self.con.progress = False
            self.con.send("\x03")                    # stop a running command
            while self.con.pump(1.5):               # Ctrl-C drops what is typed right after it, so wait
                pass
            self.con.buf = ""
            self.con.send("\r")
            for _ in range(6):
                try:
                    i, _m, _text = self.con.expect(LOGIN, PROMPT, SHELL, timeout=10)
                except Error:
                    self.con.send("\r")
                    continue
                if i == 0:
                    self.logged_in = False
                    return True
                self.con.send("exit\r")
        except Error:
            pass
        return False


def fetch(command, port, user, password, set_format, progress=False):
    con = Console(command, progress)
    junos = Junos(con)
    try:
        _i, _m, text = con.expect(r"for help\][\s\S]*$", r"not found\s*$", timeout=20, settle=1.5)
        check_attached(text, port)
        junos.login(user, password)
        return junos.config(set_format)
    finally:
        if not junos.logout():
            print(f"WARNING: could not confirm the logout. Check that nobody is logged in on serial{port}.",
                  file=sys.stderr)
        con.close()


def port_number(value):
    m = re.fullmatch(r"(?:serial)?(\d{1,2})", value)
    if not m or not 1 <= int(m.group(1)) <= 48:
        raise argparse.ArgumentTypeError("use 1-48 or serial1-serial48")
    return int(m.group(1))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", required=True, type=port_number, help="serial port: 3 or serial3")
    p.add_argument("--backup", required=True, help="backup file to compare with")
    who = p.add_mutually_exclusive_group(required=True)
    who.add_argument("--user", help="user name on the Juniper (the password is asked for)")
    who.add_argument("--login-file", help="file with the lines username=... and password=...")
    p.add_argument("--host", default=os.environ.get("CONSOLE_SERVER"), help="console server, e.g. admin@192.0.2.1")
    p.add_argument("--save", help="also save the config that was read, in a new file")
    a = p.parse_args(argv)
    if not a.host or a.host.startswith("-"):
        p.error("--host is missing (or set CONSOLE_SERVER)")
    try:
        old = normalize(read_backup(a.backup))
        if not old:
            raise Error(f"{a.backup} has no config in it")
        if old[0].startswith("<"):
            raise Error(f"{a.backup} is XML; use a curly-brace or set format backup")
        if a.save and Path(a.save).exists():
            raise Error(f"{a.save} exists already")
        set_format = is_set_format(old)
        if a.login_file:
            user, password = read_login(a.login_file)
        else:
            user, password = a.user, getpass.getpass(f"Juniper password for {a.user}: ")
        print(f"Reading the config on serial{a.port} ({'set' if set_format else 'curly-brace'} format). "
              "At 9600 baud this takes about 2 minutes per 100 KB.\n"
              "NOTE: the console server logs the config, with its secrets, in "
              f"/var/log/conserver/serial{a.port}.log.", file=sys.stderr)
        command = ["ssh", "-tt", "-e", "none", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
                   a.host, "console", f"serial{a.port}"]
        text, count = fetch(command, a.port, user, password, set_format, sys.stderr.isatty())
        if a.save:
            # The config holds secrets: only the owner may read it (Linux/macOS; Windows uses the folder's rights).
            fd = os.open(a.save, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(text.strip("\n") + "\n")
        got = len(text.strip("\n").split("\n"))
        if count is None or abs(count - got) > 2:   # a blank line or banner more or less is normal
            print(f"WARNING: read {got} lines, the Juniper counted {count}. Text may be lost or mixed with "
                  "log messages; run it again before you trust the result.", file=sys.stderr)
        if "ACCESS-DENIED" in text:
            print("WARNING: this user may not see the whole config; hidden parts show as differences.", file=sys.stderr)
        diff = compare(old, normalize(text), a.backup, f"serial{a.port}")
    except (Error, OSError, EOFError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
        return 2
    if not diff:
        print("Same: the running config matches the backup.")
        return 0
    print("\n".join(diff))
    print(f"\nDifferent: {sum(x[0] == '-' for x in diff[2:])} lines only in the backup, "
          f"{sum(x[0] == '+' for x in diff[2:])} only on the Juniper.")
    return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace", **({} if sys.stdout.isatty() else {"encoding": "utf-8"}))
    sys.exit(main())
