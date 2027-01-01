#!/usr/bin/env python3
"""Checks the links between the documents: files, pictures and headings. Web addresses are not checked."""
import os, re, subprocess, sys

os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
files = subprocess.run(['git', 'ls-files', '-co', '--exclude-standard', '*.md'], capture_output=True, text=True, check=True).stdout.splitlines()
files = [f for f in files if os.path.exists(f)]


def text(path):
    """The document without its code blocks."""
    return re.sub(r'^ *```.*?^ *```', '', open(path, encoding='utf-8').read(), flags=re.M | re.S)


def anchors(path):
    found, seen = set(), {}
    for h in re.findall(r'^#+ (.+)$', text(path), re.M):
        h = re.sub(r'\[([^]]*)\]\([^)]*\)', r'\1', h).strip().lower()
        h = re.sub(r'[^\w\- ]', '', h).replace(' ', '-')
        n = seen[h] = seen.get(h, -1) + 1
        found.add(f'{h}-{n}' if n else h)
    return found


links = bad = 0
for f in files:
    for target in re.findall(r'\]\(([^)\s]+)\)', re.sub(r'`[^`\n]*`', '', text(f))):
        if '://' in target or target.startswith('mailto:'):
            continue
        links += 1
        path, _, anchor = target.partition('#')
        to = os.path.normpath(os.path.join(os.path.dirname(f), path)) if path else f
        if not os.path.exists(to):
            print(f'{f}: no file {target}')
        elif anchor and to.endswith('.md') and anchor not in anchors(to):
            print(f'{f}: no heading {target}')
        else:
            continue
        bad += 1
print(f'{links} links, {bad} broken')
sys.exit(bool(bad))
