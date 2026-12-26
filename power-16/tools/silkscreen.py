"""Printed text: part names into free spots, names on the connectors, title. Last step.   python3 tools/silkscreen.py"""
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
from build_pcb import ROOT, OX, OY, W, H, V, mm, col
BOARD = os.path.join(ROOT, 'power-16.kicad_pcb')
b = pcbnew.LoadBoard(BOARD)
for d in list(b.GetDrawings()):
    if d.Type() == pcbnew.PCB_TEXT_T:
        b.Delete(d)
boxes = []


def box(i, g=0.0):
    r = i.GetBoundingBox(); return (r.GetX() / 1e6 - g, r.GetY() / 1e6 - g, r.GetRight() / 1e6 + g, r.GetBottom() / 1e6 + g)


def free(q):
    return q[0] > OX + .4 and q[1] > OY + .4 and q[2] < OX + W - .4 and q[3] < OY + H - .4 and not any(q[0] < c[2] and q[2] > c[0] and q[1] < c[3] and q[3] > c[1] for c in boxes)


for f in b.GetFootprints():
    for p in f.Pads():
        boxes.append(box(p, .18))
    for g in f.GraphicalItems():
        if g.GetLayer() == pcbnew.F_SilkS:
            r = box(g, .12)
            if min(r[2] - r[0], r[3] - r[1]) > 1.2:         # a closed shape: only its edges are ink
                x0, y0, x1, y1 = r
                boxes.extend([(x0, y0, x1, y0 + .4), (x0, y1 - .4, x1, y1), (x0, y0, x0 + .4, y1), (x1 - .4, y0, x1, y1)])
            else:
                boxes.append(r)


def text(s, x, y, h, a=0, layer=pcbnew.F_SilkS, must=True):
    q = pcbnew.PCB_TEXT(b); q.SetText(s); q.SetLayer(layer); q.SetTextSize(pcbnew.VECTOR2I(mm(h), mm(h))); q.SetTextThickness(mm(max(.12, h * .15))); q.SetTextAngleDegrees(a); q.SetPosition(V(x, y))
    if layer == pcbnew.B_SilkS:
        q.SetMirrored(True)
    elif must and not free(box(q)):
        print('text on something:', s, x, y)
    b.Add(q)
    if layer == pcbnew.F_SilkS:
        boxes.append(box(q, .1))


for k in range(1, 17):
    text(str(k), col(k) - (0 if k % 2 else 2.54), 20.5, 1.6)
for j, bank in ((14.1, 'A'), (W - 33.1, 'B')):
    for i, s in enumerate(('L', 'N', 'PE')):
        text(s, j + 9.5 * i, 141.6, 2)
    text(f'INPUT {bank}  230V 16A', j + 9.5, 145.5, 1.4)
text('DANGER 230 V', 16, 65, 1.8, 90); text('DANGER 230 V', W - 12.5, 100, 1.5, 90)
for x0, s in ((44, 'I2C IN'), (58, 'I2C LINK')):
    for i, n in enumerate(('GND', '3V3', 'SCL', 'SDA')):
        text(n, x0 + 2.54 * i, 144.3, .8, 0)
    text(s, x0 + 3.8, 142.7, 1)
for x0, s in ((74.5, '24V IN'), (87, '24V LINK')):
    text('+', x0 + 1.9, 140.8, 1.1, must=False); text('-', x0 + 6.9, 140.8, 1.1, must=False); text(s, x0 + 2.54, 147.7, 1)
for ref, names in (('J5', ('UPDI', 'GND', '3V3')), ('J6', ('TX', 'GND', 'RX'))):
    f = b.FindFootprintByReference(ref)
    for p, n in zip(sorted(f.Pads(), key=lambda p: p.GetNumber()), names):
        text(n, p.GetPosition().x / 1e6 - OX, p.GetPosition().y / 1e6 - OY + 2.1, .7, must=False)

text('Power Switch 16   Rev A', W / 2, 60, 4, 0, pcbnew.B_SilkS); text('DANGER 230 V', W / 2, 33, 5, 0, pcbnew.B_SilkS)
text('Disconnect both inputs before opening. OFF is not safe to touch.', W / 2, 41, 1.8, 0, pcbnew.B_SilkS)
text('Outputs: L upper level, N lower level, PE beside them. Fuse T3.15A H 250V', W / 2, 67, 1.8, 0, pcbnew.B_SilkS)

lost = []
order = lambda f: (f.GetReference()[0] not in 'UJD', f.GetReference())
for f in sorted(b.GetFootprints(), key=order):
    ref, t = f.GetReference(), f.Reference()
    f.Value().SetVisible(False)
    if ref[0] == 'H':
        t.SetVisible(False); continue
    t.SetLayer(pcbnew.F_SilkS); t.SetVisible(True); big = ref[0] in 'KFTJ' and ref != 'F33'
    c = f.GetBoundingBox(False).GetCenter() if big else f.GetPosition()
    done = False
    m = re.fullmatch(r'([DR])(\d+)', ref); k = int(m[2]) - 20 * (m[1] == 'R') if m else 0
    if 1 <= k <= 16:                                        # LED and resistor of an output: name right below
        t.SetTextSize(pcbnew.VECTOR2I(mm(.8), mm(.8))); t.SetTextThickness(mm(.12)); t.SetTextAngleDegrees(0); t.SetPosition(V(f.GetPosition().x / 1e6 - OX, 101.95)); boxes.append(box(t, .08)); continue
    for h in ((1.2, 1, .8) if big else (.8, .7)):
        t.SetTextSize(pcbnew.VECTOR2I(mm(h), mm(h))); t.SetTextThickness(mm(.12 if h < 1 else .15))
        cand = [(0, 0, 90 if ref[0] in 'KF' else 0)] if big or ref[0] == 'U' else []
        cr = f.GetCourtyard(pcbnew.F_CrtYd).BBox(); w2, h2 = cr.GetWidth() / 2e6, cr.GetHeight() / 2e6; cc = cr.GetCenter()
        L = h * len(ref) * .5
        for e in (.0, .5, 1, 1.6, 2.2):
            for s in (0, .6, -.6, 1.2, -1.2, 2, -2):
                cand += [(s, -(h2 + h * .65 + e), 0), (s, h2 + h * .65 + e, 0), (w2 + L + .1 + e, s, 0), (-(w2 + L + .1 + e), s, 0), (w2 + h * .65 + e, s, 90), (-(w2 + h * .65 + e), s, 90)]
        for dx, dy, a in cand:
            o = c if (dx, dy) == (0, 0) else cc
            t.SetTextAngleDegrees(a); t.SetPosition(pcbnew.VECTOR2I(o.x + mm(dx), o.y + mm(dy)))
            if free(box(t)):
                boxes.append(box(t, .08)); done = True; break
        if done:
            break
    if not done:
        t.SetVisible(False); t.SetLayer(pcbnew.F_Fab); lost.append(ref)
pcbnew.SaveBoard(BOARD, b)
print('names with no room:', lost or 'none')
