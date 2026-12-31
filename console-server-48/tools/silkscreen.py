"""Lay out the silkscreen on both faces. Only silkscreen changes: no copper, no part moves.

    python3 tools/silkscreen.py BOARD.kicad_pcb OUT.kicad_pcb

Can be run again: it removes the board texts, marks and logo it made before and starts over.
Each text goes to the free spot nearest its part: off mask openings, holes, part bodies, other print and the board edge.
A reference with no free spot nearby is hidden on the silkscreen and stays on the assembly drawing (F.Fab).
"""
import collections
import math
import os
import re
import shutil
import sys
import tempfile

import numpy as np
import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from product import PORTS, CLUSTERS, BLOCKS as SETS, W, H, ROOT as PROJ
REV, DATE, SERIAL = 'REV A', '2026-12-31', f'TKOC-{PORTS}-'
mm, iu = pcbnew.ToMM, pcbnew.FromMM
V = lambda x, y: pcbnew.VECTOR2I(iu(float(x)), iu(float(y)))
F, B = pcbnew.F_SilkS, pcbnew.B_SilkS
OX, OY, RES = 30.0, 30.0, 0.1
NX, NY = int(W / RES), int(H / RES)
GAP = 0.13                                                   # clear distance round every text
PI = (113.5, 30.0, 170.5, 116.0)                             # the Pi covers this once fitted

src, out = sys.argv[1:3]


def own_print(k):
    """a top-level block of the board file that this script (or build_pcb.py) printed"""
    return (k.startswith('\n\t(gr_') and '.SilkS"' in k) or k.startswith('\n\t(group "SILK48"') or (k.startswith('\n\t(footprint ') and '"Reference" "LOGO1"' in k)


def trim_rj45(k):
    """the RJ45 outline ran along and over the board edge: same trim as in lib/console_server.pretty"""
    if not (k.startswith('\n\t(footprint ') and 'RJ45_HC-RJ45-059D-2x8"' in k):
        return k
    res = []
    for q in re.split(r'(?=\n\t\t\()', k):
        if q.startswith('\n\t\t(fp_line') and '"F.SilkS"' in q:
            if q.count('57.49 16.49)') == 2:
                continue
            q = q.replace('57.49 16.49)', '57.49 16)')
        res.append(q)
    return ''.join(res)


# clean start: taken out of the file text, because deleting grouped items through pcbnew crashes KiCad 10.0.7
blocks = re.split(r'(?=\n\t\()', open(src).read())
tail = ')\n' if own_print(blocks[-1]) else ''
with tempfile.TemporaryDirectory() as d:
    clean = os.path.join(d, os.path.basename(src))
    open(clean, 'w').write(''.join(trim_rj45(k) for k in blocks if not own_print(k)) + tail)
    for e in ('.kicad_pro', '.kicad_dru'):
        if os.path.exists(os.path.splitext(src)[0] + e):
            shutil.copy(os.path.splitext(src)[0] + e, os.path.splitext(clean)[0] + e)
    b = pcbnew.LoadBoard(clean)
fps = {f.GetReference(): f for f in b.GetFootprints()}


# ---------------------------------------------------------------- what is in the way
def cells(x0, y0, x1, y1, grow=0.0):
    return (max(0, int(math.floor((x0 - grow - OX) / RES))), max(0, int(math.floor((y0 - grow - OY) / RES))),
            min(NX, int(math.ceil((x1 + grow - OX) / RES))), min(NY, int(math.ceil((y1 + grow - OY) / RES))))


def fill(a, x0, y0, x1, y1, grow=0.0):
    i0, j0, i1, j1 = cells(x0, y0, x1, y1, grow)
    if i1 > i0 and j1 > j0:
        a[j0:j1, i0:i1] = 1


def fill_poly(a, ps, grow):
    """polygon set, by scan lines"""
    for k in range(ps.OutlineCount()):
        o = ps.Outline(k); P = np.array([(mm(o.CPoint(i).x), mm(o.CPoint(i).y)) for i in range(o.PointCount())])
        Q = np.roll(P, -1, 0)
        for j in range(cells(0, P[:, 1].min(), 1, P[:, 1].max(), grow)[1], cells(0, P[:, 1].min(), 1, P[:, 1].max(), grow)[3]):
            y0, y1 = OY + j * RES - grow, OY + (j + 1) * RES + grow
            xs = []
            for y in (y0, (y0 + y1) / 2, y1):
                m = (P[:, 1] <= y) != (Q[:, 1] <= y)
                if m.any():
                    xs += list(P[m, 0] + (y - P[m, 1]) * (Q[m, 0] - P[m, 0]) / (Q[m, 1] - P[m, 1]))
            m = (P[:, 1] >= y0) & (P[:, 1] <= y1); xs += list(P[m, 0])
            if xs:
                fill(a, min(xs), y0 + grow, max(xs), y1 - grow, 0); fill(a, min(xs) - grow, OY + j * RES, max(xs) + grow, OY + (j + 1) * RES)


def bbox(o):
    q = o.GetBoundingBox()
    return mm(q.GetLeft()), mm(q.GetTop()), mm(q.GetRight()), mm(q.GetBottom())


def poly(g, layer):
    ps = pcbnew.SHAPE_POLY_SET()
    if hasattr(g, 'TransformTextToPolySet'):
        g.TransformTextToPolySet(ps, 0, iu(0.01), pcbnew.ERROR_OUTSIDE)
    else:
        g.TransformShapeToPolygon(ps, layer, 0, iu(0.01), pcbnew.ERROR_OUTSIDE)
    return ps


hard = {F: np.zeros((NY, NX), np.uint8), B: np.zeros((NY, NX), np.uint8)}
via = np.zeros((NY, NX), np.uint8)
for a in hard.values():
    a[:4] = a[-4:] = 1; a[:, :4] = a[:, -4:] = 1             # 0.4 mm from the edge
body = {}
for r, f in fps.items():
    pads = None
    for p in f.Pads():
        for face, mask, cu in ((F, pcbnew.F_Mask, pcbnew.F_Cu), (B, pcbnew.B_Mask, pcbnew.B_Cu)):
            if p.IsOnLayer(mask) or p.HasHole():
                ps = pcbnew.SHAPE_POLY_SET()
                p.TransformShapeToPolygon(ps, cu, iu(0.05), iu(0.01), pcbnew.ERROR_OUTSIDE)
                if p.HasHole():
                    p.TransformHoleToPolygon(ps, iu(0.1), iu(0.01), pcbnew.ERROR_OUTSIDE)
                fill_poly(hard[face], ps, GAP)
        q = bbox(p); pads = q if pads is None else (min(pads[0], q[0]), min(pads[1], q[1]), max(pads[2], q[2]), max(pads[3], q[3]))
    fab = [bbox(g) for g in f.GraphicalItems() if g.GetLayer() == pcbnew.F_Fab and g.GetClass() == 'PCB_SHAPE']
    if fab:
        q = [f_(z[i] for z in fab) for i, f_ in enumerate((min, min, max, max))]
        fill(hard[F], *q, 0.05)
        body[r] = (min(q[0], pads[0]), min(q[1], pads[1]), max(q[2], pads[2]), max(q[3], pads[3])) if pads and r[0] != 'H' else tuple(q)
    else:
        body[r] = pads
    for g in f.GraphicalItems():
        if g.GetLayer() == F:
            fill_poly(hard[F], poly(g, F), GAP) if g.GetClass() == 'PCB_SHAPE' and g.GetShape() != pcbnew.SHAPE_T_RECT else fill(hard[F], *bbox(g), GAP)
for r in ('J51', 'J52', 'J53')[:SETS]:
    fill(hard[F], *[f_(bbox(g)[i] for g in fps[r].GraphicalItems() if g.GetLayer() == F) for i, f_ in enumerate((min, min, max, max))])
for t in b.GetTracks():
    if t.Type() == pcbnew.PCB_VIA_T:
        x, y, r = mm(t.GetPosition().x), mm(t.GetPosition().y), mm(t.GetDrill()) / 2
        fill(via, x - r, y - r, x + r, y + r)
BR = list(body); BB = np.array([body[r] for r in BR])


# ---------------------------------------------------------------- placing
def make(s, size, layer, stroke=None):
    t = pcbnew.PCB_TEXT(b)
    t.SetText(s); t.SetLayer(layer); t.SetTextSize(V(size, size)); t.SetTextThickness(iu(stroke or max(0.12, round(size * 0.15, 3))))
    t.SetMirrored(layer == B)
    return t


def extent(t):
    """ink box relative to the text's position"""
    q = poly(t, t.GetLayer()).BBox(); p = t.GetPosition()
    return mm(q.GetLeft() - p.x), mm(q.GetTop() - p.y), mm(q.GetRight() - p.x), mm(q.GetBottom() - p.y)


def summed(a, i0, j0, i1, j1, w, h):
    """sum of a over every w x h window starting in the range"""
    s = np.zeros((j1 - j0 + h + 1, i1 - i0 + w + 1), np.int32)
    s[1:, 1:] = a[j0:j1 + h, i0:i1 + w].cumsum(0, dtype=np.int32).cumsum(1)
    return s[h:, w:] - s[:-h, w:] - s[h:, :-w] + s[:-h, :-w]


def search(face, w, h, own, reach, at=None, others=None, via_cost=0.4, avoid=()):
    """best top-left corner (mm) and cost of a w x h box near `own`; `at` = preferred centre"""
    nw, nh = int(math.ceil(w / RES)), int(math.ceil(h / RES))
    i0, j0, i1, j1 = cells(own[0] - reach - w, own[1] - reach - h, own[2] + reach, own[3] + reach)
    i1, j1 = min(i1, NX - nw), min(j1, NY - nh)
    if i1 <= i0 or j1 <= j0:
        return None
    ok = summed(hard[face], i0, j0, i1, j1, nw, nh) == 0
    if not ok.any():
        return None
    J, I = np.nonzero(ok); x, y = OX + (I + i0) * RES, OY + (J + j0) * RES
    dx = np.maximum(0, np.maximum(own[0] - x - w, x - own[2])); dy = np.maximum(0, np.maximum(own[1] - y - h, y - own[3]))
    gap = np.hypot(dx, dy); cx, cy = at or ((own[0] + own[2]) / 2, (own[1] + own[3]) / 2)
    cost = np.hypot(x + w / 2 - cx, y + h / 2 - cy) if at else gap + 0.25 * np.minimum(abs(x + w / 2 - cx), abs(y + h / 2 - cy))
    keep = gap <= reach
    if via_cost:
        cost = cost + via_cost * summed(via, i0, j0, i1, j1, nw, nh)[J, I] * RES * RES * 10
    for q in avoid:
        keep &= ~((x < q[2]) & (x + w > q[0]) & (y < q[3]) & (y + h > q[1]))
    if others is not None and len(others):                   # nearer to another part than to its own: reads as that part's
        near = np.full(len(x), 99.0)
        for q in others:
            near = np.minimum(near, np.hypot(np.maximum(0, np.maximum(q[0] - x - w, x - q[2])), np.maximum(0, np.maximum(q[1] - y - h, y - q[3]))))
        cost = cost + 3 * np.maximum(0, gap - near + 0.1); keep &= gap <= near + 0.6
    if not keep.any():
        return None
    k = np.where(keep, cost, 1e9).argmin()
    return x[k], y[k], cost[k], int(keep.sum())


new, missed = [], []


def neighbours(own, reach, but=()):
    m = (BB[:, 0] < own[2] + 2 * reach + 6) & (BB[:, 2] > own[0] - 2 * reach - 6) & (BB[:, 1] < own[3] + 2 * reach + 4) & (BB[:, 3] > own[1] - 2 * reach - 4)
    return [BB[i] for i in np.nonzero(m)[0] if BR[i] not in but]


def settle(t, x, y, e):
    t.SetPosition(V(x - e[0], y - e[1])); fill(hard[t.GetLayer()], x, y, x + e[2] - e[0], y + e[3] - e[1], GAP)


def label(s, own, size=0.9, face=F, reach=3.0, at=None, turn=(0, 90), but=None, avoid=(), smallest=0.8, stroke=None, must=True):
    """print a text near a box"""
    while size >= smallest - 1e-6:
        best = None
        for a in turn:
            t = make(s, size, face, stroke); t.SetTextAngleDegrees(a); e = extent(t)
            r = search(face, e[2] - e[0], e[3] - e[1], own, reach, at, None if but is None else neighbours(own, reach, but), avoid=avoid)
            if r and (best is None or r[2] + (0.4 if a else 0) < best[0]):
                best = r[2] + (0.4 if a else 0), t, r, e
        if best:
            settle(best[1], best[2][0], best[2][1], best[3]); b.Add(best[1]); new.append(best[1])
            return best[1]
        size -= 0.1
    if must:
        missed.append(s)


def pad(r, n):
    return next(bbox(p) for p in fps[r].Pads() if p.GetNumber() == str(n))


def around(x, y, d=0.1):
    return x - d, y - d, x + d, y + d


# --- identity: logo, name, revision, serial number (where the Pi does not cover them)
def reserve(w, h, near, reach, clear=0.0):
    return search(F, w + 2 * clear, h + 2 * clear, around(*near), reach, at=near, avoid=[PI], via_cost=0.05)


logo = pcbnew.FootprintLoad(os.path.join(PROJ, 'lib/console_server.pretty'), 'TKOC_Full_25mm')
logo.SetFPID(pcbnew.LIB_ID('console_server', 'TKOC_Full_25mm')); logo.SetReference('LOGO1'); logo.Reference().SetVisible(False)
ps = [bbox(g) for g in logo.GraphicalItems() if g.GetLayer() == F]
le = min(q[0] for q in ps), min(q[1] for q in ps), max(q[2] for q in ps), max(q[3] for q in ps)
lw, lh = le[2] - le[0], le[3] - le[1]
NAME_AT = {48: (330, 60), 32: (271, 50)}[PORTS]              # middle of the logo
r = reserve(lw, lh, NAME_AT, 60, 2.3)
if r:
    x, y = r[0] + 2.3, r[1] + 2.3; b.Add(logo); logo.SetPosition(V(x - le[0], y - le[1])); fill(hard[F], x, y, x + lw, y + lh, 2.3)
    cx = x + lw / 2
    print(f'logo {lw:.1f} x {lh:.1f} mm at {x - OX:.1f}, {y - OY:.1f}')
    label(f'{PORTS}-PORT CONSOLE SERVER', around(cx, y + lh + 6), 2.0, at=(cx, y + lh + 6), reach=12, turn=(0,), avoid=[PI], stroke=0.3)
    label(f'{REV}   {DATE}   {PORTS} x RS-232', around(cx, y + lh + 9.5), 1.4, at=(cx, y + lh + 9.5), reach=12, turn=(0,), avoid=[PI], stroke=0.2)
    t = make(SERIAL, 1.4, F, 0.22); e = extent(t); tw = e[2] - e[0]; near = (cx, y + lh + 15)
    r = reserve(tw + 0.7 + 13.5, 5.0, near, 15)
    if r:
        settle(t, r[0], r[1] + 2.5 - (e[3] - e[1]) / 2, e); b.Add(t); new.append(t)
        q = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_RECT); q.SetLayer(F); q.SetFilled(True); q.SetWidth(iu(0.15))
        q.SetStart(V(r[0] + tw + 0.7, r[1])); q.SetEnd(V(r[0] + tw + 14.2, r[1] + 5)); b.Add(q); new.append(q)
        fill(hard[F], r[0], r[1], r[0] + tw + 14.2, r[1] + 5, GAP)
    else:
        missed.append('serial field')
else:
    missed.append('logo')

# --- power input, port numbers, connectors
for n, s in ((1, 'A+'), (2, 'GND'), (3, 'B+')):              # terminal at the rear edge: each name straight below its screw
    q = pad('J10', n); c = (q[0] + q[2]) / 2
    label(s, (q[0], q[1], q[2], body['J10'][3]), 1.2, reach=2.5, at=(c, body['J10'][3] + 1.0), turn=(0,), stroke=0.18)
label('24V DC IN (20-26V)', body['J10'], 1.2, reach=6, at=(79.2, 44.4), turn=(0,), stroke=0.18)
for i, rx in enumerate((106.0, 225.0, 344.0)[:SETS]):
    for j in range(8):
        n = 16 * i + 2 * j; at = (rx - 48.9 + 13.97 * j, 155.6)
        label(f'P{n + 2:02d} / P{n + 1:02d}', around(*at), 0.9, at=at, reach=3.5, turn=(0,))
CX = [90.2, 147.8, 209.2, 266.8, 328.2, 385.8][:CLUSTERS]
for k, cx in enumerate(CX):
    label(f'C{k + 1} 3V3', around(cx, 106.8), 0.9, at=(cx, 106.8), reach=2.5, turn=(0,))
    label('PWR', around(cx + 13, 108.5), 0.8, at=(cx + 13, 108.5), reach=1.5, turn=(0,)); label('USB', around(cx + 13, 110.7), 0.8, at=(cx + 13, 110.7), reach=1.5, turn=(0,))
for r in ('J2', 'J11', 'J12', 'J13', 'J19', 'J6', 'J7', 'J20', 'J21', 'J22', 'J23', 'J24', 'J25') + tuple(f'J{k}' for k in range(31, 31 + CLUSTERS)):
    q = pad(r, 1); up = body[r][3] - body[r][1] > body[r][2] - body[r][0] and r not in ('J2', 'J22')   # upright header: above pin 1
    label('1', q, 0.8, reach=2.2, turn=(0,), at=((q[0] + q[2]) / 2 + 0.6, q[1] - 1.2) if up else None)
PINS = {'J6': 'TX GND RX', 'J7': 'UPDI GND 3V3', 'J19': 'TX GND RX', 'J20': 'GND 3V3 SCL SDA', 'J21': 'GND 3V3 SCL SDA', 'J23': '- +', 'J24': '- +', 'J25': '- +',
        'J11': 'IN OUT GND', 'J12': 'IN OUT GND'}
for r, names in PINS.items():
    for n, s in enumerate(names.split(), 1):
        q = pad(r, n); tall = body[r][3] - body[r][1] > body[r][2] - body[r][0]
        own = (body[r][0], q[1], body[r][2], q[3]) if tall else (q[0], body[r][1], q[2], body[r][3])
        c = (q[0] + q[2]) / 2, (q[1] + q[3]) / 2
        label(s, own, 0.8, reach=1.2, turn=(0,), at=(body[r][2] + 1.5, c[1]) if tall else (c[0], body[r][3] + 0.8), must=False) or missed.append(f'{r} pin {s}')
# the USB sockets first: two lines close to the right side of each, clear of the metal shell
for r, s, x in (('J26', ('USB 1', '5V 0.5A'), 198.9), *([('J27', ('USB 2', '5V 0.5A'), 244.8), ('J1', ('USB-C', 'TO PI'), 218.8)] if PORTS == 32 else [('J1', ('USB-C TO PI',), 222.3)])):
    for k, line in enumerate(s):
        label(line, around(x, 31.6 + 1.7 * k), 1.0, reach=1.5, at=(x, 31.6 + 1.7 * k), turn=(0,), avoid=[body[r]])
for r, s in (('J6', 'PI CONSOLE'), ('J7', 'UPDI'), ('J11', '5V CONV'), ('J12', '3V3 CONV'), ('J13', 'HUB 3V3'),
             ('J19', 'MCU UART'), ('J20', 'I2C'), ('J21', 'I2C'), ('J22', 'QWIIC'), ('J23', 'FAN 24V'), ('J24', 'FAN 24V'), ('J25', 'FAN 24V')):
    label(s, body[r], 1.0, reach=6, but=(r,), at=(183.0, 67.5) if r == 'J19' else None)
label('RASPBERRY PI', body['J2'], 1.2, reach=4, at=(161.8, 74), turn=(90,), stroke=0.18)
# --- lamps, solder jumpers, test points
for r, s in (('D5', '24V'), ('D6', '5V'), ('D7', '3V3'), ('D8', 'MCU')):          # right of each lamp's resistor
    y = (body[r][1] + body[r][3]) / 2; label(s, (body[r][0], y - 0.5, 38.0, y + 0.5), 0.8, reach=2.5, at=(39.6, y), turn=(0,))
for r, s in (('D10', 'PI 5V'), ('D11', 'HUB'), ('D12', 'MCU'), ('D19', 'A OK'), ('D20', 'B OK')):
    label(s, body[r], 0.8, reach=3.5, but=(r,))
for r, s in (('JP1', 'WP'), ('JP2', '24V FILT')):
    label(s, body[r], 0.8, reach=2.5, but=(r,))
TP = {'+24V_RAW': '24V IN', '+24V': '24V', '+5V': '5V', '+3.3V': '3V3', '+3V3_MCU': '3V3 MCU', 'PI_5V': 'PI 5V', 'PI3.3': 'PI 3V3', 'PI_SDA': 'SDA', 'PI_SCL': 'SCL',
      'VBUS_UP': 'VBUS', 'HUB_MR_N': 'HUB RST', 'PA7': 'FEED', 'RESET_REQ': 'RESET', 'UART_RST_N': 'UART RST', 'VCC3': '3V3', 'LM_VCAP': 'VCAP', 'Q1_GATE': 'GATE'}
tp = sorted((r for r in fps if r[:2] == 'TP'), key=lambda r: int(r[2:]))
for r in tp:
    s = TP.get(fps[r].GetValue(), fps[r].GetValue().replace('_', ' '))
    label(s, body[r], 0.8, reach=2.6, but=(r,), smallest=0.8) if len(s) else None
# --- a dot at pin 1 of the crystals
for r in sorted(r for r in fps if r[0] == 'X'):
    q = pad(r, 1); s = search(F, 0.5, 0.5, q, 1.5)
    if s:
        c = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_CIRCLE); c.SetLayer(F); c.SetFilled(True); c.SetWidth(0); c.SetCenter(V(s[0] + .25, s[1] + .25)); c.SetEnd(V(s[0] + .5, s[1] + .25))
        b.Add(c); new.append(c); fill(hard[F], s[0], s[1], s[0] + .5, s[1] + .5, GAP)
    else:
        missed.append('dot ' + r)

# ---------------------------------------------------------------- references
hidden = []
todo = {r: f for r, f in fps.items() if r != 'LOGO1'}


def spots(r, reach):
    t = todo[r].Reference(); res = []
    for a in (0, 90):
        t.SetTextAngleDegrees(a); e = extent(t)
        s = search(F, e[2] - e[0], e[3] - e[1], body[r], reach, None, neighbours(body[r], reach, (r,)))
        if s:
            res.append((s[2] + (0.3 if a else 0), a, s, e))
    return min(res, key=lambda z: z[0]) if res else None, sum(z[2][3] for z in res)


for r, f in todo.items():
    t = f.Reference(); t.SetLayer(F); t.SetVisible(True); t.SetKeepUpright(False)
    t.SetTextSize(V(0.8, 0.8)); t.SetTextThickness(iu(0.12)); t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER); t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
rank = lambda r: 0 if r[0] in 'UJQLXFTDH' else 1
order = sorted(todo, key=lambda r: (rank(r), spots(r, 2.5)[1], r))
for r in order:
    for reach in (1.2, 2.5, 4.0):
        s, _ = spots(r, reach)
        if s:
            t = todo[r].Reference(); t.SetTextAngleDegrees(s[1]); settle(t, s[2][0], s[2][1], s[3]); break
    else:
        todo[r].Reference().SetVisible(False); hidden.append(r)

# ---------------------------------------------------------------- bottom: pin names at the pins, tables in the open areas
NAMES = {'J10': 'A+ 24V|GND|B+ 24V', 'J11': '24V IN|TO 5V CONV|GND', 'J12': '24V IN|TO 3V3 CONV|GND', 'J13': '3V3 IN|HUB|GND', 'J6': 'PI TX|GND|PI RX', 'J7': 'UPDI|GND|3V3 MCU',
         'J19': 'MCU TX|GND|MCU RX', 'J20': 'GND|3V3|SCL|SDA', 'J21': 'GND|3V3|SCL|SDA', 'J23': 'GND|+24V', 'J24': 'GND|+24V', 'J25': 'GND|+24V'}
NAMES.update({f'J{k}': f'3V3 IN|C{k - 30}|GND' for k in range(31, 31 + CLUSTERS)})
for r, names in NAMES.items():
    q0, q1 = pad(r, 1), pad(r, 2); row = abs(q0[1] - q1[1]) < 0.5         # pins side by side: turn the names
    for n, s in enumerate(names.split('|'), 1):
        q = pad(r, n); label(s, q, 0.9, B, 2.5, turn=(90,) if row else (0,))
    q = [pad(r, n) for n in range(1, len(names.split('|')) + 1)]
    label(r, (min(z[0] for z in q), min(z[1] for z in q), max(z[2] for z in q), max(z[3] for z in q)), 1.2, B, 9)
for i, rx in enumerate((106.0, 225.0, 344.0)[:SETS]):
    for j in range(8):
        n = 16 * i + 2 * j; at = (rx - 48.9 + 13.97 * j, 165.0)
        label(f'P{n + 2:02d} / P{n + 1:02d}', around(*at), 1.2, B, 12, at, (0,))
BLOCKS = [
    ({48: (330, 60), 32: (262, 50)}[PORTS], 1.8, [f'{PORTS}-PORT CONSOLE SERVER', f'{REV}  {DATE}', 'TKOC COMPUTER AND DESIGN', 'github.com/TheKingOfChaos/Console-Server', f'{PORTS} x RS-232, {CLUSTERS} x CH348L, {sum(r[0] != "H" and r[:2] != "TP" for r in todo)} parts']),
    ((225, 95), 1.2, ['POWER', 'J10  24V DC, 20 to 26V, two feeds: A+ and B+, shared GND', 'F3 F4  feed fuses 5A      F2  board fuse 3A', 'J23 J24 J25  fans, 24V, 0.5A for all three together',
                      'J26  USB-C socket, 5V 0.5A' if PORTS == 48 else 'J26 J27  USB-C sockets, 5V 0.5A each',
                      '5V feeds the Pi through J2. Do not power the Pi from its USB-C as well.']),
    ((225, 75), 1.2, ['SUPPLY JUMPERS   pin 1-2 joined = on', 'J11  5V converter      J12  3.3V converter', 'J13  USB hub 3.3V', f'J31 to J{30 + CLUSTERS}  UART groups C1 to C{CLUSTERS} 3.3V',
                      *(['C1 P01-P08   C2 P09-P16   C3 P17-P24', 'C4 P25-P32   C5 P33-P40   C6 P41-P48'] if PORTS == 48 else ['C1 P01-P08   C2 P09-P16', 'C3 P17-P24   C4 P25-P32'])]),
    ({48: (345, 95), 32: (268, 118)}[PORTS], 1.2, ['RJ45 PORTS   RS-232, Cisco console', '3  RXD  in      6  TXD  out', '4, 5  GND', '1, 2, 7, 8  not used', 'All ports share the board ground.']),
    ((100, 80), 1.2, ['HEADERS   3.3V logic', 'J6  Pi console      J7  MCU programming (UPDI)', 'J19  MCU serial', 'J20 J21  I2C      J22  Qwiic', 'JP1  open: Pi ID EEPROM write-protected',
                      'JP2  24V reading filter: 1-2 100nF, 2-3 22uF']),
]


def block(near, size, lines, reach=70):
    while size >= 0.95:
        ts = [make(s, size * (1.3 if i == 0 else 1), B) for i, s in enumerate(lines)]; ex = [extent(t) for t in ts]
        pitch = size * 1.75; w = max(e[2] - e[0] for e in ex); h = pitch * len(lines) + size * 0.6
        s = search(B, w, h, around(*near), reach, at=near, via_cost=0.02)
        if s:
            for i, (t, e) in enumerate(zip(ts, ex)):         # seen from below the readable left edge is the high-x side
                t.SetPosition(V(s[0] + w - e[2], s[1] + (0.6 * size if i else 0) + pitch * i - e[1])); b.Add(t); new.append(t)
            fill(hard[B], s[0], s[1], s[0] + w, s[1] + h, 1.5)
            return
        size -= 0.1
    missed.append('table ' + lines[0])


for q in BLOCKS:
    block(*q)

g = pcbnew.PCB_GROUP(b); g.SetName('SILK48'); b.Add(g)
for t in new:
    g.AddItem(t)
b.SetFileName(out); pcbnew.SaveBoard(out, b)
print(len(new), 'texts and marks;', len(todo) - len(hidden), 'references printed,', len(hidden), 'hidden:', ' '.join(sorted(hidden)) or 'none')
print('no room for:', missed or 'nothing')
