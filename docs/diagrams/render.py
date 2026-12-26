"""Export every docs/diagrams/*.excalidraw of all products to SVG with Excalidraw's own exportToSvg.

    pip install playwright && playwright install chromium
    python3 docs/diagrams/render.py [part of a name]

Loads Excalidraw 0.17.6 from unpkg.com in headless Chromium, so it needs internet. The hand-drawn font is put
into each SVG, so it looks the same on GitHub.
"""
import base64
import json
import pathlib
import re
import sys
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[2]
EX = 'https://unpkg.com/@excalidraw/excalidraw@0.17.6'
PAGE = f'''<!doctype html><html><head><meta charset="utf-8">
<script>window.EXCALIDRAW_ASSET_PATH = "{EX}";</script>
<script src="https://unpkg.com/react@18.2.0/umd/react.production.min.js"></script>
<script src="https://unpkg.com/react-dom@18.2.0/umd/react-dom.production.min.js"></script>
<script src="{EX}/dist/excalidraw.production.min.js"></script></head><body></body></html>'''
EXPORT = '''async s => (await ExcalidrawLib.exportToSvg({elements: s.elements, files: {},
  appState: {...s.appState, exportBackground: true, exportWithDarkMode: false, exportPadding: 20}})).outerHTML'''
fonts = {}


def font(m):
    face = m[0]
    if 'Virgil' not in face:
        return ''
    for url in re.findall(r'url\("?(http[^")]+)"?\)', face):
        if url not in fonts:
            with urllib.request.urlopen(url) as r:
                fonts[url] = 'data:font/woff2;base64,' + base64.b64encode(r.read()).decode()
        face = face.replace(url, fonts[url])
    return face


want = sys.argv[1] if len(sys.argv) > 1 else ''
files = sorted(f for f in ROOT.glob('**/docs/diagrams/*.excalidraw') if want in str(f.relative_to(ROOT)))
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.set_content(PAGE, wait_until='networkidle')
    for f in files:
        svg = page.evaluate(EXPORT, json.loads(f.read_text(encoding='utf-8')))
        svg = re.sub(r'@font-face\s*{[^}]*}', font, svg)
        assert 'base64' in svg, 'the font is missing'
        f.with_suffix('.svg').write_text(svg + '\n', encoding='utf-8', newline='\n')
        print('wrote', f.with_suffix('.svg').relative_to(ROOT))
    browser.close()
