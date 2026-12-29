#!/usr/bin/env python3
"""HTML report of a backup compared with the config read by junos_compare.py --save. Secrets are hidden.

    python tools/junos_report.py --backup FILE --running FILE --output report.html [--port 3] [--host NAME] [--warning TEXT]
"""
import argparse
import hashlib
import html
import os
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import junos_compare as jc

HIDDEN = "[hidden]"
_WORDS = (r"encrypted-password|plain-text-password-value|authentication-key|authentication-password|privacy-password|"
          r"authentication-key-chain-secret|md5-key|simple-password|pre-shared-key|ascii-text|hexadecimal|secret|"
          r"password|community|privacy-key|key-string|shared-secret")
_SECRETS = [(re.compile(r'"?\$[0-9a-z]{1,6}\$[^\s;"]*"?'), HIDDEN),
            (re.compile(rf'\b({_WORDS})(\s+)(?!\[hidden\]|<\*>|ascii-text\b|hexadecimal\b)("(?:\\.|[^"\\])*"?|[^\s;{{]+)'), rf"\1\2{HIDDEN}"),
            (re.compile(r"(://[^:/@\s]+:)[^\s/\"]*@"), rf"\1{HIDDEN}@"),
            (re.compile(r"-----BEGIN.*|^\s*[A-Za-z0-9+/=]{40,}$"), HIDDEN)]
_QUOTED = re.compile(r'"(?:\\.|[^"\\])*"?')


def _before_secret(line):
    """A line up to its value: the first quoted text, or else the last word."""
    line = line.strip()
    return line[:line.index('"')] if '"' in line else line.rstrip(";").rpartition(" ")[0] + " "


def marked(*texts):
    """What comes before the value on every line that Junos itself marked as secret."""
    return {_before_secret(m) for t in texts for m in re.findall(r"^(.*\S)\s*## SECRET-DATA", t, re.M)}


def redact(line, secret=frozenset()):
    """secret: from marked(). Those values are hidden whatever the keyword is, on both sides of a comparison."""
    if _before_secret(line) in secret:
        line = _QUOTED.sub(HIDDEN, line) if '"' in line else re.sub(r"[^\s;]+(;?)$", rf"{HIDDEN}\1", line)
    for pattern, new in _SECRETS:
        line = pattern.sub(new, line)
    return line


def field(name, lines):
    for line in lines:
        m = re.match(rf"\s*(?:set (?:system )?)?{name} ([^;]+);?$", line)
        if m:
            return m.group(1).strip('"')
    return "not found"


def sections(old, new):
    """[(top-level section, lines in backup, lines on router, changed lines)]"""
    def top(lines):
        if jc.is_set_format(lines):
            return [(x.split() + ["", ""])[1] for x in lines]
        return [(p or x.strip().rstrip("{;")).split(" ")[0] if x.strip() != "}" or p else None
                for x, p in zip(lines, jc.paths(lines))]
    def fill(names):                    # a closing brace belongs to the section before it
        last, out = "", []
        for n in names:
            last = n or last
            out.append(last)
        return out
    a, b = fill(top(old)), fill(top(new))
    changed = Counter()
    for tag, i1, i2, j1, j2 in jc.difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag != "equal":
            changed.update(a[i1:i2])
            changed.update(b[j1:j2])
    ca, cb = Counter(a), Counter(b)
    return [(n, ca[n], cb[n], changed[n]) for n in dict.fromkeys(a + b)]


def content(old, new):
    """Compare what the lines say, apart from their order: (missing, extra, moved).

    missing, extra: [(section, line)]. moved: [(section, order has no effect there)].
    """
    def entries(lines):
        return [(p, x.strip()) for x, p in zip(lines, jc.paths(lines)) if x.strip() != "}"]
    a, b = entries(old), entries(new)
    ca, cb = Counter(a), Counter(b)
    missing, extra = list((ca - cb).elements()), list((cb - ca).elements())
    moved = []
    for section in dict.fromkeys(p for p, _ in a):
        x = [line for p, line in a if p == section and cb[p, line]]
        y = [line for p, line in b if p == section and ca[p, line]]
        if x != y:
            ops = jc.difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes()
            lines = [s for tag, i1, i2, j1, j2 in ops if tag != "equal" for s in x[i1:i2] + y[j1:j2]]
            moved.append((section, all(_order_free(section, s) for s in lines)))
    return missing, extra, moved


def _order_free(section, line):
    """Junos looks prefix lists up by name and static routes by destination; their order means nothing.
    Anywhere else (policy terms, firewall filters, ...) order can matter."""
    line = re.sub(r"^(inactive|protect): ", "", line)
    return (section.endswith("policy-options") and line.startswith("prefix-list ")
            or section.endswith("routing-options static") and line.startswith("route ")
            or bool(re.match(r"set (\S+ )*?(policy-options prefix-list|routing-options static route) ", line)))


CSS = """
:root{color-scheme:light}*{box-sizing:border-box}
body{font:15px/1.55 "Segoe UI",system-ui,sans-serif;color:#1c2430;background:#fff;margin:0 auto;padding:40px 28px;max-width:940px}
h1{font-size:27px;line-height:1.25;margin:0 0 4px}h2{font-size:18px;margin:34px 0 10px}p{margin:8px 0;max-width:72ch}
.sub{color:#566070}.verdict{border:1px solid;border-left-width:8px;padding:16px 20px;margin:24px 0}
.verdict b{font-size:20px;display:block}.pass{border-color:#1d7a46;background:#eef8f2}.note{border-color:#2d5f9e;background:#eef4fb}.fail{border-color:#b3541e;background:#fdf3ec}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{text-align:left;vertical-align:top;padding:7px 10px;border-bottom:1px solid #dce1e8}
thead th{border-bottom:2px solid #8a94a3}.facts th{width:215px;font-weight:600}.n{text-align:right}
code{font:12.5px Consolas,monospace;overflow-wrap:anywhere}
pre{font:12.5px/1.5 Consolas,monospace;border:1px solid #dce1e8;padding:12px;white-space:pre-wrap;overflow-wrap:anywhere}
pre span{display:block}.add{background:#e5f5eb}.del{background:#fcebe6}.at{color:#566070;font-weight:600;margin-top:8px}
.sign td{height:44px}li{margin:4px 0;max-width:72ch}
@media print{body{padding:0;max-width:none;font-size:11pt}.verdict,.add,.del{print-color-adjust:exact;-webkit-print-color-adjust:exact}tr,.verdict{break-inside:avoid}h2{break-after:avoid}}
"""


def build(backup, running, port=None, host=None, warnings=()):
    backup, running, e = Path(backup), Path(running), html.escape
    raw = jc.read_backup(running)
    backup_raw = jc.read_backup(backup)
    old, new, secret = jc.normalize(backup_raw), jc.normalize(raw), marked(backup_raw, raw)
    if not old or not new:
        raise jc.Error("one of the files has no config in it")
    if jc.is_set_format(old) != jc.is_set_format(new):
        raise jc.Error("one file is in set format and the other is not")
    diff = jc.compare(old, new, "backup", "router")
    removed, added = (sum(x[0] == c for x in diff[2:]) for c in "-+")
    missing, extra, moved = content(old, new)
    version = [x for x in missing + extra if x[0] == "" and re.match(r"(set )?version ", x[1])]
    real = len(missing) + len(extra) - len(version)
    risky = [s for s, free in moved if not free]
    names = field("host-name", old), field("host-name", new)
    warnings = list(warnings)
    if names[0] != names[1]:
        warnings.append(f"The host names differ: {names[0]} in the backup, {names[1]} on the router.")
    if warnings:
        kind, title, text = "fail", "Not conclusive", "The check gave the warnings below. Do not use it as evidence before they are resolved."
    elif diff and not real and not risky:
        kind, title = "note", "Every setting in the backup is on the router"
        text = "Nothing is missing, changed or added. " + " ".join(
            (["The Junos version line differs, because the router runs another software version than when the backup was made."] if version else [])
            + ([f"Some lines are in another order in {len(moved)} sections, where order has no effect."] if moved else []))
    elif diff:
        kind, title = "fail", "Differences found"
        text = f"{removed} lines are only in the backup and {added} lines are only on the router. They are listed below."
    else:
        kind, title = "pass", "The router's configuration matches the backup"
        text = f"All {len(old):,} configuration lines are the same, in the same order."

    def when(p):
        return datetime.fromtimestamp(p.stat().st_mtime).astimezone().strftime("%Y-%m-%d %H:%M:%S %z")

    def sha(p):
        return f"<code>{hashlib.sha256(p.read_bytes()).hexdigest()}</code>"
    commit = re.search(r"^## (Last (?:commit|changed): .+)$", raw, re.M)
    note = e(commit.group(1)) if commit else "not shown by the router"
    m = commit and re.search(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (UTC|CET|CEST)\b", commit.group(1))
    if m:
        done = datetime.fromisoformat(m.group(1) + {"UTC": "+00:00", "CET": "+01:00", "CEST": "+02:00"}[m.group(2)])
        ahead = done.timestamp() - running.stat().st_mtime
        if ahead > 60:
            note += (f"<br>This is {ahead / 60:.0f} minutes after the configuration was read, so the router's clock "
                     "and the clock of the computer that read it do not agree. Do not rely on this time.")
    facts = [("Router", e(names[1])), ("Junos version", f"{e(field('version', new))} (backup: {e(field('version', old))})"),
             ("Configuration read", when(running)),
             ("Read through", e(" ".join(x for x in (f"serial console, port {port}" if port else "", f"on {host}" if host else "") if x) or "not recorded")),
             ("Router's own commit note", note),
             ("Report made", datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z"))]
    files = [("Backup", backup, len(old)), ("Read from router", running, len(new))]
    out = [f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
           f"<title>Restore check {e(names[1])}</title><style>{CSS}</style></head><body>",
           f'<h1>Restore check: {e(names[1])}</h1><p class="sub">Running configuration compared with the backup file</p>',
           f'<div class="verdict {kind}"><b>{e(title)}</b>{e(text)}</div>']
    if warnings:
        out.append("<h2>Warnings</h2><ul>" + "".join(f"<li>{e(w)}</li>" for w in warnings) + "</ul>")
    out.append('<h2>What was checked</h2><table class="facts">' + "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in facts) + "</table>")
    out.append('<h2>Files</h2><table><thead><tr><th>File</th><th class="n">Config lines</th><th>SHA-256</th></tr></thead>' + "".join(
        f'<tr><td>{k}<br><code>{e(p.name)}</code></td><td class="n">{n:,}</td><td>{sha(p)}</td></tr>' for k, p, n in files) + "</table>"
        "<p>The checksums identify the exact files compared. They are never equal to each other, "
        "because the header lines differ; any other differences are listed below.</p>")
    if diff:
        def rows(items, what):
            return "".join(f"<tr><td>{what}</td><td><code>{e(redact(s, secret)) or 'top level'}</code></td><td><code>{e(redact(x, secret))}</code></td></tr>"
                           for s, x in items)
        out.append('<h2>Missing, changed or added lines</h2>' + (
            "<table><thead><tr><th>Found</th><th>Section</th><th>Line</th></tr></thead>" + rows(missing, "only in backup")
            + rows(extra, "only on router") + "</table>" if missing or extra else "<p>None.</p>"))
        if version:
            out.append("<p>Junos writes the <code>version</code> line itself: it is the installed software version, not a setting.</p>")
        if moved:
            out.append("<h2>Same lines in another order</h2><table><thead><tr><th>Section</th><th>Effect</th></tr></thead>" + "".join(
                f"<tr><td><code>{e(redact(s, secret)) or 'top level'}</code></td><td>"
                + ("None: Junos finds prefix lists by name and static routes by destination" if free else "<b>Order can matter here: check it</b>")
                + "</td></tr>" for s, free in moved) + "</table>")
        out.append("<h2>Full line-by-line comparison</h2><p>Lines with &minus; are only in the backup, lines with + are only on the router. "
                   f"Secrets are shown as {HIDDEN}; a line that looks the same on both sides was moved, or its hidden value differs.</p><pre>")
        cls = {"-": "del", "+": "add", "@": "at"}
        for x in diff[2:]:
            out.append(f'<span class="{cls.get(x[0], "")}">{x[0]}{e(redact(x[1:], secret))}</span>')
        out.append("</pre>")
    out.append('<h2>Result by section</h2><table><thead><tr><th>Section</th><th class="n">Backup lines</th><th class="n">Router lines</th>'
               '<th class="n">Changed lines</th></tr></thead>' + "".join(
        f'<tr><td><code>{e(redact(n, secret))}</code></td><td class="n">{a:,}</td><td class="n">{b:,}</td><td class="n">{c:,}</td></tr>'
        for n, a, b, c in sections(old, new)) + "</table>")
    out.append("""<h2>Method</h2><ol>
<li>A script logged in to the router and ran <code>show configuration</code>. It did not change the configuration.</li>
<li>The output was compared line by line with the backup file, including the order of the lines. Lines that only moved within their section are listed separately.</li>
<li>These were ignored because they are not configuration: lines starting with <code>#</code> (headers and the commit time),
the <code>## SECRET-DATA</code> marker, empty lines, spaces at line ends and command-line banners.</li></ol>
<h2>What this does not show</h2><ul>
<li>It shows the configuration at the time it was read. It does not record when, how or by whom the backup was restored; that is filled in below.</li>
<li>It covers the configuration only, not traffic, routing sessions, licences or the installed software.</li></ul>
<h2>To be filled in</h2><table class="facts sign">
<tr><th>Restore done on (date, time)</th><td></td></tr><tr><th>Restore done by</th><td></td></tr>
<tr><th>Change or ticket number</th><td></td></tr><tr><th>Checked by, date, signature</th><td></td></tr></table></body></html>""")
    return "\n".join(out), kind


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--backup", required=True)
    p.add_argument("--running", required=True, help="file written by junos_compare.py --save")
    p.add_argument("--output", required=True, help="new HTML file")
    p.add_argument("--port", type=jc.port_number)
    p.add_argument("--host", help="name of the console server, as shown in the report")
    p.add_argument("--warning", action="append", default=[], help="a warning junos_compare.py gave; makes the result not conclusive")
    a = p.parse_args(argv)
    try:
        text, kind = build(a.backup, a.running, a.port, a.host, a.warning)
        with os.fdopen(os.open(a.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            f.write(text)
    except (jc.Error, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    print(f"{a.output}: {dict(**{'pass': 'match'}, note='all settings match, with notes', fail='NOT a match, see the report')[kind]}")
    return 1 if kind == "fail" else 0


if __name__ == "__main__":
    sys.exit(main())
