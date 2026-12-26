"""Put the 24 V input filter (L3, C301, C302) on the board: tools/input_filter.py BOARD [OUT]

Between the surge diode D3 and the current shunt R68, where all of the board's 24 V current passes. Works on the finished
board and, in route_all.sh, on the placed one. The 24 V passes under D3 and Q2's gate trace on B.Cu, in a pour with rows of vias; the
old way was a 0.6 mm trace on In2 with one via at each end. INA_SDA leaves F.Cu between L3 and R68 to make room.
"""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_pcb import FILTER, Board, NAME, P, PROJ, netlist  # noqa: E402

PCB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PROJ, NAME + '.kicad_pcb')
OUT = sys.argv[2] if len(sys.argv) > 2 else PCB
mm, to = pcbnew.FromMM, pcbnew.ToMM
F, I2, B = pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu
REV, FILT, SDA = '/Power/24V_REV', '/Power/24V_FILT', 'INA_SDA'
# net, name, layer, outline
POURS = [(REV, 'P24V_REV_IN_F', F, [(26.4, 62.0), (32.9, 62.0), (32.9, 65.0), (31.0, 67.2), (28.6, 67.2), (28.6, 65.6), (26.4, 65.6)]),
         (REV, 'P24V_REV_B', B, [(28.5, 65.0), (30.8, 62.5), (43.6, 62.5), (43.6, 67.4), (28.5, 67.4)]),
         (REV, 'P24V_REV_FILTER_F', F, [(37.9, 60.0), (41.2, 60.0), (41.2, 64.1), (44.2, 64.1), (44.2, 67.7), (37.6, 67.7), (37.6, 64.1), (37.9, 64.1)]),
         (FILT, 'P24V_FILT_F', F, [(43.6, 58.2), (48.6, 57.7), (48.6, 60.2), (47.2, 60.6), (47.2, 64.0), (43.6, 64.0)])]
VIAS = [(REV, x, y) for x, y in ((29.2, 65.7), (30.2, 65.7), (31.2, 65.7), (29.2, 66.6), (30.2, 66.6), (38.4, 65.0), (39.3, 65.0), (40.2, 65.0), (41.1, 65.0), (42.0, 65.0), (42.9, 65.0))] + \
       [('GND', x, y) for x, y in ((38.6, 71.6), (39.5, 71.6), (42.1, 71.6), (43.0, 71.6))]
SDA_IN2 = [(48.09, 56.9), (47.4, 57.6), (47.4, 67.9), (48.3, 68.8), (49.3, 68.8), (50.2, 67.9)]
SDA_GONE = [((48.09, 57.13), (45.82, 59.39)), ((45.82, 59.39), (45.82, 61.02)), ((45.82, 61.02), (49.7, 64.9)), ((49.7, 64.9), (49.7, 65.9))]

comps, pins = netlist()
b = pcbnew.LoadBoard(PCB)
if any(z.GetZoneName() == 'P24V_FILT_F' for z in b.Zones()):
    sys.exit('this board already has the filter')
fps = {f.GetReference(): f for f in b.GetFootprints()}
bd = Board.__new__(Board)                                    # the builder's footprint loader, on this board
bd.b, bd.comps, bd.pins, bd.fps, bd.box, bd.warn = b, comps, pins, dict(fps), {}, []
bd.nets = {str(k): v for k, v in b.GetNetsByName().items()}
for z in b.Zones():
    z.UnFill()                                               # else new vias take the net of the old fill they land in
for r in FILTER:
    if r not in fps:
        bd.add(r, comps[r])
    x, y, a = FILTER[r]; bd.fps[r].SetOrientationDegrees(a); bd.fps[r].SetPosition(P(x, y))
for r, f in fps.items():                                     # values, order numbers and nets as in the schematic
    c = comps.get(r)
    if not c:
        continue
    f.SetPath(pcbnew.KIID_PATH(c['path']))
    if f.GetValue() != c['value']:
        print(r, f.GetValue(), '->', c['value']); f.SetValue(c['value'])
    for k in f.GetFields():
        if k.GetName() in ('LCSC', 'Spec', 'MPN', 'Note') and k.GetName() in c['fields'] and k.GetText() != c['fields'][k.GetName()]:
            k.SetText(c['fields'][k.GetName()])
    for p in f.Pads():
        n = pins.get(r, {}).get(p.GetNumber())
        if n and p.GetNetname() != n:
            print(f'{r}.{p.GetNumber()}', p.GetNetname(), '->', n); p.SetNet(bd.net(n))

gone = []


def near(p, q):
    return abs(to(p.x) - 30 - q[0]) < 0.08 and abs(to(p.y) - 30 - q[1]) < 0.08


new_vias = [(n, P(x, y)) for n, x, y in VIAS] + [(SDA, P(*SDA_IN2[0])), (SDA, P(*SDA_IN2[-1]))]
for t in b.GetTracks():
    n, s, e, v = t.GetNetname(), t.GetStart(), t.GetEnd(), t.GetClass() == 'PCB_VIA'
    x, y = to(s.x) - 30, to(s.y) - 30
    if n == REV and (v or t.GetLayer() == I2 or x > 47 or (x > 29 and to(e.x) - 30 > 29)):
        gone.append(t)
    elif n == SDA and not v and any((near(s, p) and near(e, q)) or (near(s, q) and near(e, p)) for p, q in SDA_GONE):
        gone.append(t)
    elif v and n == 'GND' and (any((s - q).EuclideanNorm() < mm(0.85) for m, q in new_vias if m != 'GND') or (37.4 < x < 44.4 and 59.8 < y < 67.9)):
        gone.append(t)
print('taken out:', len(gone), sorted({t.GetNetname() for t in gone}))
for t in gone:
    b.Remove(t)


def via(net, x, y):
    v = pcbnew.PCB_VIA(b); v.SetPosition(P(x, y)); v.SetWidth(mm(0.6)); v.SetDrill(mm(0.3)); v.SetNet(bd.net(net)); v.SetLocked(True); b.Add(v)


def track(net, layer, pts, w):
    for p, q in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b); t.SetStart(P(*p)); t.SetEnd(P(*q)); t.SetWidth(mm(w)); t.SetLayer(layer); t.SetNet(bd.net(net)); t.SetLocked(True); b.Add(t)


for net, x, y in VIAS:
    via(net, x, y)
via(SDA, *SDA_IN2[0]); via(SDA, *SDA_IN2[-1])
track(SDA, I2, SDA_IN2, 0.15); track(SDA, F, [(48.09, 57.13), SDA_IN2[0]], 0.2); track(SDA, F, [(50.2, 67.3), SDA_IN2[-1]], 0.15)
for i, (net, name, layer, pts) in enumerate(POURS):
    z = pcbnew.ZONE(b); z.SetLayer(layer); z.SetNet(bd.net(net)); z.SetZoneName(name); z.SetAssignedPriority(10 + i)
    for p in pts:
        z.AppendCorner(P(*p), -1)
    z.SetLocalClearance(mm(0.3)); z.SetMinThickness(mm(0.25)); z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL); b.Add(z)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(OUT, b)
print('filter placed')
