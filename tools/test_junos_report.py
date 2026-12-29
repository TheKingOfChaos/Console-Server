"""python -m unittest discover -s tools -p test_junos_report.py"""
import tempfile
import unittest
from pathlib import Path

import junos_report as jr
from test_junos_compare import CURLY, SET


class Report(unittest.TestCase):
    def make(self, a, b, **kw):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "a").write_text(a, encoding="utf-8")
            Path(d, "b").write_text(b, encoding="utf-8")
            return jr.build(Path(d, "a"), Path(d, "b"), 3, **kw)

    def test_match(self):
        text, kind = self.make("# header\n" + CURLY, CURLY)
        self.assertEqual(kind, "pass")
        self.assertIn("matches the backup", text)

    def test_one_changed_line_is_not_a_pass(self):
        for a, b in ((CURLY, CURLY.replace("core", "edge")), (SET, SET + "set system no-redirects\n")):
            text, kind = self.make(a, b)
            self.assertEqual(kind, "fail")
            self.assertIn("Differences found", text)
            self.assertNotIn("matches the backup", text)

    def test_order_and_version(self):
        routes = "routing-options {\n    static {\n        route 10.0.0.0/8 discard;\n        route 11.0.0.0/8 discard;\n    }\n}\n"
        swapped = routes.replace("10.0", "X").replace("11.0", "10.0").replace("X", "11.0")
        text, kind = self.make(CURLY + routes, CURLY.replace("R3", "R4") + swapped)
        self.assertEqual(kind, "note")
        self.assertIn("order has no effect", text)
        self.assertIn("another software version", text)
        # a changed next hop or destination must never pass as "moved"
        self.assertEqual(self.make(CURLY + routes, CURLY + swapped.replace("11.0", "12.0"))[1], "fail")

    def test_moved_filter_terms_are_not_a_pass(self):
        def f(*terms):
            return CURLY + "firewall {\n    filter x {\n" + "".join(
                f"        term {t} {{\n            then {t};\n        }}\n" for t in terms) + "    }\n}\n"
        text, kind = self.make(f("accept", "discard"), f("discard", "accept"))
        self.assertEqual(kind, "fail")
        self.assertIn("Order can matter here", text)

    def test_line_in_another_section_is_missing_and_extra(self):
        a = CURLY + "a {\n    x;\n}\nb {\n    y;\n}\n"
        self.assertEqual(self.make(a, a.replace("x;", "T").replace("y;", "x;").replace("T", "y;"))[1], "fail")

    def test_warning_or_other_router_is_not_a_pass(self):
        self.assertEqual(self.make(CURLY, CURLY, warnings=["lines lost"])[1], "fail")
        self.assertIn("host names differ", self.make(CURLY, CURLY.replace("mx104", "other"))[0])

    def test_changed_secret_is_reported_but_hidden(self):
        text, kind = self.make(CURLY, CURLY.replace("$6$x", "$6$newhash"))
        self.assertEqual(kind, "fail")
        self.assertNotIn("newhash", text)
        self.assertIn("[hidden]", text)

    def test_commit_time_after_the_read_is_pointed_out(self):
        self.assertNotIn("do not agree", self.make(CURLY.replace("2026-12-28", "2020-01-01"), CURLY.replace("2026-12-28", "2020-01-01"))[0])
        self.assertIn("do not agree", self.make(CURLY, CURLY.replace("2026-12-28", "2099-01-01"))[0])

    def test_redact(self):
        for line in ('secret "$9$S3CR3T";', "community S3CR3T {", "set snmp community S3CR3T authorization read-only",
                     'pre-shared-key ascii-text "S3CR3T";', 'authentication-key "$9$S3CR3T"; ## x', "simple-password S3CR3T;",
                     'archive-sites "ftp://bob:S3CR3T@host/";', 'md5 1 key "$9$S3CR3T";', 'encrypted-password "S3 S3CR3T";'):
            self.assertNotIn("S3CR3T", jr.redact(line), line)
        self.assertEqual(jr.redact("description core;"), "description core;")

    def test_secrets_junos_marked_are_hidden_whatever_the_keyword(self):
        for a, b in (('odd-word "S3CR3T one"; ## SECRET-DATA', 'odd-word "S3CR3T \\" two";'),
                     ("odd-word S3CR3T1; ## SECRET-DATA", "odd-word S3CR3T2;")):
            text, kind = self.make(CURLY + a + "\n", CURLY + b + "\n")      # the marker is on one side only
            self.assertEqual(kind, "fail")
            self.assertNotIn("S3CR3T", text)
            self.assertIn("odd-word [hidden]", text)

    def test_other_secret_shapes(self):
        for line in ('x "ftp://bob:S3@CR3T@host/";', 'x "ftp://bob:S3/CR3T@host/";', "x ftp://bob:S3/@CR3T@host/a;", 'secret "a\\"S3CR3T";', 'k "-----BEGIN RSA PRIVATE KEY-----\\nS3CR3T";'):
            for part in ("S3CR3T", "CR3T"):
                self.assertNotIn(part, jr.redact(line), line)

    def test_html_is_escaped(self):
        self.assertNotIn("<script>", self.make(CURLY, CURLY.replace("core", "<script>"))[0])

    def test_sections_add_up(self):
        old = jr.jc.normalize(CURLY)
        rows = jr.sections(old, old)
        self.assertEqual([r[0] for r in rows], ["version", "system", "interfaces"])
        self.assertEqual(sum(r[1] for r in rows), len(old))


if __name__ == "__main__":
    unittest.main()
