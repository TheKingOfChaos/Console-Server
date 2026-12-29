"""python -m unittest discover -s tools -p test_junos_compare.py     (no Juniper needed: this file also plays one)"""
import contextlib
import gzip
import io
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import junos_compare as jc

CURLY = """## Last commit: 2026-12-28 10:00:00 CET by admin
version 20.4R3;
system {
    host-name mx104;
    root-authentication {
        encrypted-password "$6$x"; ## SECRET-DATA
    }
}
interfaces {
    ge-0/0/0 {
        unit 0 {
            description "to user@host> core, København";
        }
    }
}
"""
SET = "set version 20.4R3\nset system host-name mx104\nset interfaces ge-0/0/0 unit 0 description core\n"


def play(mode, log):
    """conserver and a Junos console on stdin/stdout. Every line received goes to the file log."""
    def out(s):
        sys.stdout.buffer.write(s.replace("\n", "\r\n").encode())
        sys.stdout.buffer.flush()

    def line():
        s = b""
        while True:
            c = os.read(0, 1)
            if not c:
                sys.exit()
            if c == b"\x03":
                continue
            s += c
            if s.endswith(b"\x05c."):
                note("DISCONNECT")
                sys.exit()
            if c == b"\r":
                note(s[:-1].decode())
                return s[:-1].decode()

    def note(s):
        with open(log, "a") as f:
            f.write(s + "\n")

    if mode == "unknown":
        return out("localhost: console `serial3' not found\n")
    if mode == "down":
        out("[`serial3' -- console is down]\n")
    out("[Enter `^Ec?' for help]\n")
    if mode == "busy":
        out("[no, bob@localhost is attached]\n")
    root = mode in ("root", "tab")
    # tab: what some routers send after the login
    rsh = "\r\x1b[3g\x1b[24;9H\x1b[H\r\rroot@mx104%\t\n\x1b[Kroot@mx104%\t" if mode == "tab" else "root@mx104:~ # "
    state = "cli" if mode == "open" else "login"
    while True:
        s = line()
        if state == "login":
            out("\n\nmx104 (ttyu0)\n\nlogin: ") if not s else out(s + "\nPassword:")
            state = "password" if s else "login"
        elif state == "password":
            if s != "Pw-7731":
                out("\nLogin incorrect\nlogin: ")
                state = "login"
            else:
                out("\n\n--- JUNOS 20.4R3 built 2022\n" + (rsh if root else "{master}\nadmin@mx104> "))
                state = "shell" if root else "cli"
        elif state == "shell":
            if s == "cli":
                state = "cli"
                out("cli\n{master}\nroot@mx104> ")
            elif s == "exit":
                state = "login"
                out("exit\nlogout\n\nmx104 (ttyu0)\n\nlogin: ")
            else:
                out("\n" + rsh)
        else:
            prompt = "\n{master}\n%s@mx104> " % ("root" if root else "admin")
            text = SET if "display set" in s else CURLY
            if s == "exit":
                state = "shell" if root else "login"
                out("exit\n\n" + (rsh if root else "\nmx104 (ttyu0)\n\nlogin: "))
            elif s.endswith("| count"):
                out(s + "\nCount: %d lines" % (len(text.splitlines()) + (50 if mode == "loss" else 0)) + prompt)
            elif s.endswith("| no-more"):
                out(s + "\n")
                if "user@host> " in text:
                    raw = text.replace("\n", "\r\n").encode()
                    for part in raw.split(b"\xb8")[0], b"\xb8":     # the two bytes of ø arrive apart
                        time.sleep(0.2)
                        sys.stdout.buffer.write(part)
                        sys.stdout.buffer.flush()
                    half = text.index("ø") + 1
                else:
                    half = 20
                    out(text[:half])
                time.sleep(0.7)             # a pause right after something that looks like a prompt
                if mode == "drop":
                    sys.exit()
                out(text[half:] + prompt)
            else:
                out(s + prompt)


class Text(unittest.TestCase):
    def test_noise_is_ignored(self):
        other = CURLY.replace("2026-12-28", "2025-01-01").replace(" ## SECRET-DATA", "").replace("\n", "\r\n")
        self.assertEqual(jc.normalize(CURLY), jc.normalize("# header\n\n" + other + "\n{master}\n"))

    def test_backup_encodings(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "b")
            for data in (SET.encode(), SET.encode("utf-16"), SET.encode("utf-8-sig"), gzip.compress(SET.encode())):
                f.write_bytes(data)
                self.assertEqual(jc.read_backup(f), SET)

    def test_login_file(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "login")
            f.write_bytes(b"username=bob\r\npassword=a=b #c\r\n")
            self.assertEqual(jc.read_login(f), ("bob", "a=b #c"))
            f.write_text("username=bob\n")
            with self.assertRaises(jc.Error):
                jc.read_login(f)

    def test_diff_names_the_section(self):
        old = jc.normalize(CURLY)
        diff = jc.compare(old, [x.replace("core", "edge") for x in old], "a", "b")
        self.assertIn("interfaces ge-0/0/0 unit 0", diff[2])
        self.assertEqual(sum(x[0] in "+-" for x in diff[2:]), 2)

    def test_added_and_removed_at_the_ends(self):
        self.assertEqual(jc.compare(["a", "b"], ["a", "b", "c"], "o", "n")[-1], "+c")
        self.assertEqual(jc.compare(["a", "b"], ["a"], "o", "n")[-1], "-b")

    def test_port(self):
        self.assertEqual((jc.port_number("3"), jc.port_number("serial16")), (3, 16))
        for bad in ("0", "49", "3;reboot", "-1", "x"):
            with self.assertRaises(Exception):
                jc.port_number(bad)


class Run(unittest.TestCase):
    def go(self, mode, backup=CURLY, password="Pw-7731", extra=()):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        b, log = self.dir / "backup", self.dir / "log"
        b.write_text(backup, encoding="utf-8")
        real, seen = jc.Console, []

        def fake(command, progress):
            seen.append(command)
            return real([sys.executable, __file__, "--play", mode, str(log)], progress)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(jc, "Console", fake), mock.patch("getpass.getpass", return_value=password), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = jc.main(["--host", "admin@pi", "--port", "3", "--user", "admin", "--backup", str(b), *extra])
        self.command = seen[0] if seen else None
        self.sent = log.read_text().splitlines() if log.exists() else []
        return code, out.getvalue(), err.getvalue()

    def test_same(self):
        code, out, err = self.go("ok")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("WARNING", err)
        self.assertEqual(self.command[-2:], ["console", "serial3"])
        self.assertEqual(self.sent[-2:], ["exit", "DISCONNECT"])
        self.assertNotIn("Pw-7731", out + err)

    def test_logout_waits_after_ctrl_c(self):
        con = mock.Mock()
        con.pump.side_effect = [True, False]
        con.expect.side_effect = [jc.Error("silent"), (1, None, ""), (0, None, "")]
        j = jc.Junos(con)
        j.logged_in = True
        self.assertTrue(j.logout())
        self.assertEqual([c.args[0] for c in con.send.call_args_list], ["\x03", "\r", "\r", "exit\r"])

    def test_different(self):
        code, out, _ = self.go("ok", CURLY.replace("mx104;", "old-name;"))
        self.assertEqual(code, 1)
        self.assertIn("-    host-name old-name;", out)
        self.assertIn("+    host-name mx104;", out)

    def test_set_format(self):
        self.assertEqual(self.go("ok", SET)[0], 0)
        self.assertIn("show configuration | display set | no-more", self.sent)

    def test_root_logs_out_of_cli_and_shell(self):
        for mode in ("root", "tab"):
            self.assertEqual(self.go(mode)[0], 0)
            self.assertEqual(self.sent[-3:], ["exit", "exit", "DISCONNECT"])

    def test_save(self):
        with tempfile.TemporaryDirectory() as d:
            new = Path(d, "new.conf")
            self.assertEqual(self.go("ok", extra=["--save", str(new)])[0], 0)
            self.assertEqual(jc.normalize(new.read_text(encoding="utf-8")), jc.normalize(CURLY))
            if os.name == "posix":
                self.assertEqual(new.stat().st_mode & 0o777, 0o600)

    def test_save_never_overwrites(self):
        code, _, err = self.go("ok", extra=["--save", __file__])
        self.assertEqual((code, self.command), (2, None))

    def test_wrong_password_tried_once(self):
        code, _, err = self.go("ok", password="bad")
        self.assertEqual(code, 2)
        self.assertIn("refused", err)
        self.assertEqual(self.sent.count("bad"), 1)

    def test_nothing_is_sent_to_a_port_we_may_not_use(self):
        for mode, word in (("busy", "in use by bob@localhost"), ("down", "is down"), ("unknown", "no port")):
            code, _, err = self.go(mode)
            self.assertEqual(code, 2)
            self.assertIn(word, err)
            self.assertIn(self.sent, ([], ["DISCONNECT"]))

    def test_open_session_is_left_alone(self):
        code, _, err = self.go("open")
        self.assertEqual(code, 2)
        self.assertIn("already logged in", err)
        self.assertNotIn("exit", self.sent)

    def test_lost_lines_give_a_warning(self):
        self.assertIn("WARNING: read", self.go("loss")[2])

    def test_connection_lost_is_an_error_not_a_diff(self):
        code, out, err = self.go("drop")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("could not confirm the logout", err)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--play"]:
        play(*sys.argv[2:])
    else:
        unittest.main()
