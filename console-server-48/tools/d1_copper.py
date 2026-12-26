"""Cool the 5 V converter's diode (about 2.2 W at 5 A): tools/d1_copper.py BOARD [OUT]. Can be run again on its own result.

1. D29, the same diode in parallel with D1, just above it; the switching-node pour SW5_F gets a strip up to its cathode
2. both ground pads joined solid to the ground pour
3. rows of vias from there to the ground layers In1 and B.Cu, which spread the heat

Heat model figures are in README.md. D1 stays the diode closest to U8, so the fast current loop is as short as before.
"""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_pcb import DIODE2, Board, NAME, P, PROJ, netlist  # noqa: E402

PCB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PROJ, NAME + '.kicad_pcb')
OUT = sys.argv[2] if len(sys.argv) > 2 else PCB
SW5 = [(9.42, 27.02), (13.25, 17.75), (13.25, 11.2), (16.95, 11.2), (16.95, 17.75), (28.3, 26.65), (28.3, 33.35), (22.92, 33.35), (9.42, 29.17)]
X, Y = [19.9 + i for i in range(9)], [8.2 + i for i in range(17)]    # via grid
mm, to = pcbnew.FromMM, pcbnew.ToMM
b = pcbnew.LoadBoard(PCB)
for z in b.Zones():
    z.UnFill()
fps = {f.GetReference(): f for f in b.GetFootprints()}
bd = Board.__new__(Board)
bd.b, bd.fps, bd.box, bd.warn = b, fps, {}, []
bd.comps, bd.pins = netlist()
bd.nets = {str(k): v for k, v in b.GetNetsByName().items()}
for r, (x, y, a) in DIODE2.items():
    if r not in fps:
        bd.add(r, bd.comps[r])
    fps[r].SetOrientationDegrees(a); fps[r].SetPosition(P(x, y))
sw = next(z for z in b.Zones() if z.GetZoneName() == 'SW5_F')
sw.Outline().RemoveAllContours()
for p in SW5:
    sw.AppendCorner(P(*p), -1)
gnd = b.FindNet('GND')
for r in ('D1', *DIODE2):
    next(p for p in fps[r].Pads() if p.GetNumber() == '2').SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
old, gone = 0, []
tracks = list(b.GetTracks())
for v in tracks:                                # this script's own vias, and stitching vias in the way
    if v.GetClass() == 'PCB_VIA' and v.GetNetname() == 'GND':
        x, y = to(v.GetPosition().x) - 30, to(v.GetPosition().y) - 30
        own = v.IsLocked() and any(abs(x - i) < 0.01 for i in X) and any(abs(y - i) < 0.01 for i in Y)
        pad = any(p.GetEffectiveShape(pcbnew.F_Cu).Collide(v.GetEffectiveShape(pcbnew.F_Cu), mm(0.1)) for r in DIODE2 for p in fps[r].Pads())
        strip = 13 < x < 17.6 and 10 < y < 17.7 and sw.Outline().Collide(v.GetPosition(), mm(0.65))
        if own or pad or strip:
            old += own; gone.append(v)
            if not own:
                print(f'stitching via taken out at {x:.2f}, {y:.2f}')
items = [(p, p.GetNetname()) for f in fps.values() for p in f.Pads()] + [(t, t.GetNetname()) for t in tracks if not any(t is g for g in gone)]
pour = [z.Outline() for z in b.Zones() if z.GetNetname() != 'GND' and z.GetFirstLayer() in (pcbnew.F_Cu, pcbnew.B_Cu)]
new = []
for y in Y:
    for x in X:
        v = pcbnew.PCB_VIA(b); v.SetPosition(P(x, y)); v.SetWidth(mm(0.6)); v.SetDrill(mm(0.3)); v.SetNet(gnd); v.SetLocked(True)
        ok = not any(o.Collide(v.GetPosition(), mm(0.65)) for o in pour)
        for i, k in items if ok else ():
            if (i.GetPosition() - v.GetPosition()).EuclideanNorm() > mm(60):
                continue
            hole = i.GetClass() == 'PCB_VIA' or i.GetClass() == 'PAD'
            for l in b.GetEnabledLayers().CuStack():
                if i.IsOnLayer(l) and (k != 'GND' or hole) and i.GetEffectiveShape(l).Collide(v.GetEffectiveShape(l), mm(0.3 if '24V' in k else 0.25)):
                    ok = False
        if ok:
            new.append(v); items.append((v, 'GND'))
for v in gone:                                               # only now: removing earlier breaks the lists above
    b.Remove(v)
for v in new:
    b.Add(v)
print('vias', len(new), 'before', old)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(OUT, b)
