"""3 A for the board fuse F2, so the fans can take 0.5 A: tools/fan_feed.py BOARD [OUT]. Can be run again on its own result.

1. F2's value and part number from the schematic, and its rating and the fan limit on the silkscreen
2. wider 24 V tracks, which the bigger fuse no longer protects at 0.5 mm: F2 to Q2, and J12 past J11 to the fan headers
"""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_pcb import NAME, P, PROJ, netlist  # noqa: E402

PCB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PROJ, NAME + '.kicad_pcb')
OUT = sys.argv[2] if len(sys.argv) > 2 else PCB
mm = pcbnew.FromMM
F, B = pcbnew.F_Cu, pcbnew.B_Cu
FUSED, V24 = '/Power/24V_FUSED', '+24V'
# net, layer, width, the points the track already goes through (old), the new ones
WIDE = [(FUSED, F, 1.5, [(16.5, 62.6), (17.97, 62.6), (21.37, 66.0)], None),
        (V24, B, 1.1, [(4.5, 54.0), (4.5, 52.6), (3.09, 51.19), (3.09, 35.41), (4.5, 34.0)],
         [(4.5, 54.0), (4.5, 52.6), (2.75, 50.85), (2.75, 35.75), (4.5, 34.0)]),
        (V24, F, 1.0, [(4.5, 34.0), (5.94, 35.44)], None),
        (V24, B, 0.8, [(18.49, 4.0), (18.89, 5.9), (18.89, 22.05)], None)]
TEXT = {'0.3A for all three': '0.5A for all three', 'F2  board fuse': 'F2  board fuse 3A'}

b = pcbnew.LoadBoard(PCB)
for z in b.Zones():
    z.UnFill()
at = lambda v: (v.x / 1e6 - 30, v.y / 1e6 - 30)
near = lambda p, q: abs(p[0] - q[0]) < 0.02 and abs(p[1] - q[1]) < 0.02
comps = netlist()[0]
for r in ('F2', 'F3', 'F4'):                        # F3 and F4: only their note, which names F2's rating
    fp = b.FindFootprintByReference(r); fp.SetValue(comps[r]['value'])
    for k, v in comps[r]['fields'].items():
        if fp.HasField(k) and k not in ('Footprint', 'Datasheet', 'Description'):
            fp.SetField(k, v)
for t in b.GetDrawings():
    if isinstance(t, pcbnew.PCB_TEXT):
        for old, new in TEXT.items():
            if old in t.GetText() and new not in t.GetText():
                edge = t.GetBoundingBox().GetRight()     # bottom print: the readable left edge
                t.SetText(t.GetText().replace(old, new)); print('text:', t.GetText())
                t.Move(pcbnew.VECTOR2I(edge - t.GetBoundingBox().GetRight(), 0))
tracks = list(b.GetTracks())
gone, new = [], []
for net, layer, w, old, pts in WIDE:
    pts = pts or old
    for way in (old, pts):
        for t in tracks:
            if t.GetClass() != 'PCB_VIA' and t.GetNetname() == net and t.GetLayer() == layer:
                p, q = at(t.GetStart()), at(t.GetEnd())
                if any((near(p, c) and near(q, d)) or (near(p, d) and near(q, c)) for c, d in zip(way, way[1:])) and not any(t is g for g in gone):
                    gone.append(t)
    for c, d in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b); t.SetStart(P(*c)); t.SetEnd(P(*d)); t.SetWidth(mm(w)); t.SetLayer(layer); t.SetNet(b.FindNet(net)); t.SetLocked(True); new.append(t)
for v in tracks:
    if v.GetClass() == 'PCB_VIA' and v.GetNetname() == 'GND' and any(v.GetEffectiveShape(t.GetLayer()).Collide(t.GetEffectiveShape(t.GetLayer()), mm(0.3)) for t in new):
        print('ground via taken out at %.2f, %.2f' % at(v.GetPosition())); gone.append(v)
print(len(gone), 'out,', len(new), 'in')
for t in gone:
    b.Remove(t)
for t in new:
    b.Add(t)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(OUT, b)
