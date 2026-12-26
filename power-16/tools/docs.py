"""docs/parts.md, docs/schematic.pdf and the maps in docs/img/, all made from the board and schematic: python3 tools/docs.py"""
import collections
import html
import os
import re
import subprocess

import pcbnew

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS, NAME = os.path.join(ROOT, 'docs'), 'power-16'
os.makedirs(os.path.join(DOCS, 'img'), exist_ok=True)
b = pcbnew.LoadBoard(os.path.join(ROOT, NAME + '.kicad_pcb'))
W, H = 155, 150
key = lambda r: [int(s) if s.isdigit() else s for s in re.split(r'(\d+)', r)]
fps = {f.GetReference(): f for f in b.GetFootprints()}
pos = lambda f: (f.GetPosition().x / 1e6 - 20, f.GetPosition().y / 1e6 - 20)


def box(f):
    c = f.GetCourtyard(pcbnew.F_CrtYd)
    r = c.BBox() if c.OutlineCount() else f.GetBoundingBox(False)
    return r.GetLeft() / 1e6 - 20, r.GetTop() / 1e6 - 20, r.GetRight() / 1e6 - 20, r.GetBottom() / 1e6 - 20


# ---------------------------------------------------------------- maps
STYLE = ('<style>text{font-family:Arial,Helvetica,sans-serif;fill:#111}.b{fill:#f4f7f4;stroke:#2c5f3f;stroke-width:.6}.p{fill:#dde4e8;stroke:#9aa7ae;stroke-width:.15}'
         '.c{fill:#f7c873;stroke:#8a5a00;stroke-width:.25}.j{fill:#8fc1e8;stroke:#1d5c8f;stroke-width:.25}.u{fill:#c9c3e6;stroke:#51459a;stroke-width:.25}'
         '.l{fill:#7fd18b;stroke:#1d7a2c;stroke-width:.25}.t{fill:#ffe04a;stroke:#7a6500;stroke-width:.25}.m{fill:#f3b0a6;stroke:#a3281a;stroke-width:.25}'
         '.w{fill:none;stroke:#555;stroke-width:.2}</style>')


def svg(name, marks, legend, title):
    """marks: ref -> (class, text). Parts not in marks are drawn grey."""
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-6 -10 {W + 12} {H + 24}" role="img"><title>{html.escape(title)}</title>{STYLE}',
         f'<rect x="-6" y="-10" width="{W + 12}" height="{H + 24}" fill="#fff"/><rect class="b" width="{W}" height="{H}" rx="3"/>']
    solid, taken, texts = [], [], []
    for r, f in fps.items():
        if r[0] in 'JUDFCRTK' and not r.startswith('H') and r not in marks:
            x0, y0, x1, y1 = box(f); o.append(f'<rect class="p" x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}"/>')
    for r, (cls, text) in marks.items():
        x0, y0, x1, y1 = box(fps[r])
        if cls in 'lt':                                      # small parts: a dot large enough to see
            x, y = pos(fps[r]); x0, y0, x1, y1 = x - 1.1, y - 1.1, x + 1.1, y + 1.1
        solid.append((x0, y0, x1, y1)); o.append(f'<rect class="{cls}" x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}" rx=".5"/>')
    hit = lambda q, s: q[0] < s[2] and q[2] > s[0] and q[1] < s[3] and q[3] > s[1]
    for (r, (cls, text)), (x0, y0, x1, y1) in sorted(zip(marks.items(), list(solid)), key=lambda z: -(z[1][2] - z[1][0])):
        size = 3.0; w, h = len(text) * size * 0.56 + 0.4, size * 0.95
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
        o.append(f'<rect class="{cls}" x="{x}" y="{H + 5}" width="5" height="4"/><text x="{x + 6.5}" y="{H + 8.5}" font-size="3.4">{text}</text>'); x += 12 + len(text) * 1.75
    open(os.path.join(DOCS, 'img', name), 'w').write('\n'.join(o + [t for t in texts if t.startswith('<path')] + [t for t in texts if t.startswith('<text')]) + '\n</svg>\n')


marks = {f'J{k}': ('m', f'{2 * k - 21} + {2 * k - 20}') for k in range(11, 19)}
marks.update({'J7': ('m', 'J7 IN A'), 'J8': ('m', 'J8 IN B'), 'T1': ('m', 'T1'), 'T2': ('m', 'T2')})
marks.update({f'{p}{k}': ('m', f'{p}{k}') for p in 'FK' for k in range(1, 17)})
marks.update({r: ('c', r) for r in ('J1', 'J2', 'J3', 'J4', 'J5', 'J6')})
marks.update({r: ('u', r) for r in ('U1', 'U2', 'U3', 'U4', 'U5', 'U6', 'U7', 'F33', 'D34', 'D35')})
marks.update({r: ('t', r) for r in ('JP1', 'JP2', 'TP1')})
marks.update({f'D{k}': ('l', f'D{k}' if k > 16 else f'{k}') for k in [*range(1, 17), 33]})
svg('board-map.svg', marks, [('m', '230 V'), ('c', '24 V, I2C'), ('u', 'chip, protection'), ('t', 'solder point'), ('l', 'LED')], 'Terminals, fuses, relays, chips and LEDs')

# the screws of the output side, from the pads of the board
COL = {'L': '#8a4b1f', 'N': '#2f6fc0', 'PE': '#3d9a3d'}
o = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -9 155 45" role="img"><title>Output terminals seen from above</title><style>text{font-family:Arial,Helvetica,sans-serif;fill:#111}.k{fill:#fff;font-weight:bold}</style>',
     '<rect y="-9" width="155" height="45" fill="#fff"/><rect width="155" height="30" fill="#f4f7f4"/><path d="M0 30V0H155V30" fill="none" stroke="#2c5f3f" stroke-width=".6"/>',
     '<text x="77.5" y="-5" font-size="3" text-anchor="middle">wires come in from this side</text><path d="M60 -4V-1M95 -4V-1" stroke="#555" stroke-width=".5"/>']
for k in range(11, 19):
    x0 = pos(fps[f'J{k}'])[0]
    o.append(f'<path d="M{x0 - 4.7:.1f} .3h14.5v9.6h2.5v8.6h-14.5v-8.6h-2.5z" fill="#d6ead9" stroke="#1d7a2c" stroke-width=".25"/>')
    for p in fps[f'J{k}'].Pads():
        net, x, y = p.GetNetname().split('/')[-1], p.GetPosition().x / 1e6 - 20, p.GetPosition().y / 1e6 - 20
        n = net if net == 'PE' else 'N' if net in ('NA', 'NB') else 'L'
        out = int(net[2:]) if n == 'L' else 2 * k - 21 + int(p.GetNumber()) - 4 if n == 'N' else 0
        assert n != 'L' or out == 2 * k - 21 + int(p.GetNumber()) - 1, (k, net)
        assert n != 'N' or net == ('NA' if out < 9 else 'NB'), (k, net)
        o.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.2" fill="{COL[n]}"/><text class="k" x="{x:.2f}" y="{y + .8:.2f}" font-size="{1.75 if out > 9 else 2.2}" text-anchor="middle">{n}{out or ""}</text>')
o += ['<text x="1" y="5.2" font-size="2.6">lower level</text><text x="1" y="15.4" font-size="2.6">upper level</text>',
      '<text x="77.5" y="25" font-size="3" text-anchor="middle">board</text>'] + [f'<rect x="{x}" y="32" width="4" height="3" fill="{COL[n]}"/><text x="{x + 5}" y="34.7" font-size="3">{t}</text>' for x, n, t in ((25, 'L', 'L, switched, with fuse'), (70, 'N', 'N, not switched'), (107, 'PE', 'PE, earth'))]
open(os.path.join(DOCS, 'img', 'outputs.svg'), 'w').write('\n'.join(o) + '\n</svg>\n')

# ---------------------------------------------------------------- parts list
KIND = [('J', 'Connectors'), ('F', 'Fuses'), ('K', 'Relays'), ('T', 'Current sensors'), ('U', 'Chips'), ('JP', 'Solder jumpers'), ('D', 'Diodes and LEDs'), ('R', 'Resistors'), ('C', 'Capacitors'), ('TP', 'Test points'), ('H', 'Holes, M3')]
groups = collections.defaultdict(list)
for r in sorted(fps, key=key):
    groups[re.match(r'[A-Z]+', r)[0]].append(r)
USE = {'J1': 'I2C from the console server', 'J2': 'I2C to the next board', 'J3': '24 V in', 'J4': '24 V to the next board', 'J5': 'programming the ATtiny', 'J6': 'status as text', 'J7': '230 V input A, outputs 1-8',
       'J8': '230 V input B, outputs 9-16', 'F33': '24 V, resets itself', 'T1': 'input A', 'T2': 'input B', 'U1': 'separates I2C from the console server', 'U2': '3.3 V supply', 'U3': 'controller',
       'U4': 'outputs 1-8', 'U5': 'outputs 9-16', 'U6': 'relay driver 1-8', 'U7': 'relay driver 9-16', 'JP1': 'address +1', 'JP2': 'address +2', 'D33': 'status LED', 'D34': '24 V the wrong way round',
       'D35': '24 V too high for a moment', 'TP1': 'spare pin of U3'}
USE.update({f'J{k}': f'outputs {2 * k - 21} and {2 * k - 20}' for k in range(11, 19)})
USE.update({f'{p}{k}': f'output {k}' for p in 'FKD' for k in range(1, 17)}); USE.update({f'R{20 + k}': f'LED of output {k}' for k in range(1, 17)})
out = ['# Parts list', '', 'Made from the board by `tools/docs.py`. Left and top are the distances in mm from the top left corner of the board to the middle of the part, seen from above with the output terminals at the top.',
       'For terminals, relays, sensors and fuse holders it is their first pin. Order numbers and prices are in [`bom/`](../bom/).', '', ' · '.join(f'[{t}](#{t.lower().replace(" ", "-").replace(",", "")})' for k, t in KIND if k in groups), '']
for k, t in KIND:
    if k in groups:
        out += [f'## {t}', '', '| Part | Value | Used for | Left | Top |', '|---|---|---|---|---|']
        out += [f'| {r} | {fps[r].GetValue()} | {USE.get(r, "")} | {pos(fps[r])[0]:.0f} | {pos(fps[r])[1]:.0f} |' for r in groups[k]] + ['']
open(os.path.join(DOCS, 'parts.md'), 'w').write('\n'.join(out))
assert not set(groups) - {k for k, t in KIND}, groups
print({t: len(groups[k]) for k, t in KIND if k in groups})
subprocess.run(['kicad-cli', 'sch', 'export', 'pdf', '-o', os.path.join(DOCS, 'schematic.pdf'), os.path.join(ROOT, NAME + '.kicad_sch')], check=True, capture_output=True)
