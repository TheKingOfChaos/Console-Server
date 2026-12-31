"""docs/parts.md, docs/schematic.pdf and the maps in docs/img/, all made from the board and schematic: tools/docs.py"""
import collections
import html
import os
import re
import subprocess
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from product import NAME, ROOT, W, H
DOCS = os.path.join(ROOT, 'docs')
W, H = int(W), int(H)
os.makedirs(os.path.join(DOCS, 'img'), exist_ok=True)
b = pcbnew.LoadBoard(os.path.join(ROOT, NAME + '.kicad_pcb'))
key = lambda r: [int(s) if s.isdigit() else s for s in re.split(r'(\d+)', r)]
fps = {f.GetReference(): f for f in b.GetFootprints()}
pos = lambda f: (f.GetPosition().x / 1e6 - 30, f.GetPosition().y / 1e6 - 30)


def box(f):
    c = f.GetCourtyard(pcbnew.F_CrtYd)
    r = c.BBox() if c.OutlineCount() else f.GetBoundingBox(False)
    return r.GetLeft() / 1e6 - 30, r.GetTop() / 1e6 - 30, r.GetRight() / 1e6 - 30, r.GetBottom() / 1e6 - 30


# ---------------------------------------------------------------- maps
STYLE = ('<style>text{font-family:Arial,Helvetica,sans-serif;fill:#111}.b{fill:#f4f7f4;stroke:#2c5f3f;stroke-width:.6}.p{fill:#dde4e8;stroke:#9aa7ae;stroke-width:.15}'
         '.c{fill:#f7c873;stroke:#8a5a00;stroke-width:.25}.j{fill:#8fc1e8;stroke:#1d5c8f;stroke-width:.25}.u{fill:#c9c3e6;stroke:#51459a;stroke-width:.25}'
         '.l{fill:#7fd18b;stroke:#1d7a2c;stroke-width:.25}.t{fill:#ffe04a;stroke:#7a6500;stroke-width:.25}.pi{fill:none;stroke:#b03060;stroke-width:.5;stroke-dasharray:2 1.2}'
         '.w{fill:none;stroke:#555;stroke-width:.2}</style>')


def svg(name, marks, legend, title):
    """marks: ref -> (class, text). Parts not in marks are drawn grey."""
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-6 -10 {W + 12} {H + 24}" role="img"><title>{html.escape(title)}</title>{STYLE}',
         f'<rect x="-6" y="-10" width="{W + 12}" height="{H + 24}" fill="#fff"/><rect class="b" width="{W}" height="{H}" rx="3"/>']
    solid, taken, texts = [], [], []
    for r, f in fps.items():
        if r[0] in 'JUHDQLFXCRT' and not r.startswith('H') and r not in marks:
            x0, y0, x1, y1 = box(f); o.append(f'<rect class="p" x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}"/>')
    o.append('<rect class="pi" x="84" y="-9.5" width="56" height="75"/><text x="86" y="-5" font-size="4" style="fill:#b03060">Raspberry Pi, face down</text>')
    taken.append((85, -9, 134, -4))
    for r, (cls, text) in marks.items():
        x0, y0, x1, y1 = box(fps[r])
        if cls in 'lt':                                      # small parts: a dot large enough to see
            x, y = pos(fps[r]); x0, y0, x1, y1 = x - 1.1, y - 1.1, x + 1.1, y + 1.1
        solid.append((x0, y0, x1, y1)); o.append(f'<rect class="{cls}" x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}" rx=".5"/>')
    hit = lambda q, s: q[0] < s[2] and q[2] > s[0] and q[1] < s[3] and q[3] > s[1]
    for (r, (cls, text)), (x0, y0, x1, y1) in sorted(zip(marks.items(), list(solid)), key=lambda z: -(z[1][2] - z[1][0])):
        size = 3.4; w, h = len(text) * size * 0.56 + 0.4, size * 0.95
        if w < x1 - x0 and h < y1 - y0:
            spots = [((x0 + x1 - w) / 2, (y0 + y1 - h) / 2, True)]
        else:
            spots = []
            for d in (0.4, 2, 4, 6.5, 9, 12, 15):
                ym, xm = (y0 + y1 - h) / 2, (x0 + x1 - w) / 2
                spots += [(x1 + d, ym, False), (x0 - w - d, ym, False), (xm, y0 - h - d, False), (xm, y1 + d, False), (x1 + d, y0 - h - d, False),
                          (x1 + d, y1 + d, False), (x0 - w - d, y0 - h - d, False), (x0 - w - d, y1 + d, False)]
        for x, y, inside in spots:
            q = (x, y, x + w, y + h)
            if inside or (x > 0.5 and x + w < W - 0.5 and y > 0.5 and y + h < H - 0.5 and not any(hit(q, s) for s in solid + taken)):
                break
        else:
            print('no room for', r)
        taken.append(q)
        if not inside:                                       # a thin line when the text is not right beside its part
            ax, ay, cx, cy = min(max((x0 + x1) / 2, q[0]), q[2]), min(max((y0 + y1) / 2, q[1]), q[3]), (x0 + x1) / 2, (y0 + y1) / 2
            texts.append(f'<path class="w" d="M{cx:.1f} {cy:.1f}L{ax:.1f} {ay:.1f}"/>')
        texts.append(f'<text x="{x + w / 2:.1f}" y="{y + h * 0.84:.1f}" font-size="{size}" text-anchor="middle">{html.escape(text)}</text>')
    x = 0
    for cls, text in legend:
        o.append(f'<rect class="{cls}" x="{x}" y="{H + 5}" width="5" height="4"/><text x="{x + 6.5}" y="{H + 8.5}" font-size="4">{text}</text>'); x += 12 + len(text) * 2.2
    open(os.path.join(DOCS, 'img', name), 'w').write('\n'.join(o + [t for t in texts if t.startswith('<path')] + [t for t in texts if t.startswith('<text')]) + '\n</svg>\n')


CONN = {'J1': 'J1 to Pi', 'J26': 'J26 USB 1', 'J27': 'J27 USB 2', 'J2': 'J2', 'J6': 'J6', 'J7': 'J7', 'J10': 'J10 24V', 'J19': 'J19', 'J20': 'J20', 'J21': 'J21', 'J22': 'J22', 'J23': 'J23', 'J24': 'J24', 'J25': 'J25 fans',
        'J51': 'J51  P01-P16', 'J52': 'J52  P17-P32', 'J53': 'J53  P33-P48'}
marks = {r: ('c', t) for r, t in CONN.items() if r in fps}
marks.update({r: ('j', r) for r in ['J11', 'J12', 'J13'] + [f'J{k}' for k in range(31, 37)] if r in fps})
marks.update({r: ('u', r) for r in ('U1', 'U2', 'U3', 'U4', 'U5', 'U6', 'U8', 'U9', 'U40', 'U41', 'F2', 'F3', 'F4') if r in fps})
svg('board-map.svg', marks, [('c', 'connector'), ('j', 'supply jumper'), ('u', 'chip or fuse')], 'Connectors, supply jumpers, main chips and fuses')
leds = {f'D{k}': ('l', f'D{k}') for k in [*range(5, 9), *range(10, 17), *range(19, 29)] if f'D{k}' in fps}
svg('leds-testpoints.svg', {**leds, **{r: ('t', r) for r in sorted(fps, key=key) if r.startswith('TP')}}, [('l', 'LED'), ('t', 'test point')], 'LEDs and test points')

# ---------------------------------------------------------------- parts list
KIND = [('U', 'Chips'), ('J', 'Connectors and jumpers'), ('JP', 'Solder jumpers'), ('F', 'Fuses'), ('Q', 'Transistors'), ('D', 'Diodes and LEDs'), ('L', 'Coils'), ('FB', 'Ferrite beads'),
        ('X', 'Crystals'), ('R', 'Resistors'), ('C', 'Capacitors'), ('TP', 'Test points'), ('H', 'Holes')]
groups = collections.defaultdict(list)
for r in sorted(fps, key=key):
    groups[re.match(r'[A-Z]+', r)[0]].append(r)
SHEET = {'Power': '24 V input and converters', 'Pi': 'Raspberry Pi', 'USB hub': 'USB hub', 'Housekeeping MCU': 'ATtiny'}


def part_of(f):
    s = f.GetSheetname().strip('/').split('/')[0]
    return SHEET.get(s, s)


out = ['# Parts list', '', 'Made from the board by `tools/docs.py`. Left and top are the distances in mm from the top left corner of the board to the middle of the part, seen from above with the RJ45 blocks at the bottom.',
       'Order numbers and prices are in [`bom/`](../bom/).', '', 'Not fitted: ' + ', '.join(r for r in sorted(fps, key=key) if fps[r].IsDNP()) + '.', '',
       ' · '.join(f'[{t}](#{t.lower().replace(" ", "-")})' for k, t in KIND if k in groups), '']
for k, t in KIND:
    if k in groups:
        out += [f'## {t}', '', '| Part | Value | Belongs to | Left | Top |', '|---|---|---|---|---|']
        out += [f'| {r} | {fps[r].GetValue()}{" (not fitted)" if fps[r].IsDNP() else ""} | {part_of(fps[r])} | {pos(fps[r])[0]:.0f} | {pos(fps[r])[1]:.0f} |' for r in groups[k]] + ['']
open(os.path.join(DOCS, 'parts.md'), 'w').write('\n'.join(out))
print({t: len(groups[k]) for k, t in KIND if k in groups}, 'left out:', [r for k in groups for r in groups[k] if k not in dict(KIND)], 'sheets:', {part_of(f) for f in fps.values()})
subprocess.run(['kicad-cli', 'sch', 'export', 'pdf', '-o', os.path.join(DOCS, 'schematic.pdf'), os.path.join(ROOT, NAME + '.kicad_sch')], check=True, capture_output=True)
