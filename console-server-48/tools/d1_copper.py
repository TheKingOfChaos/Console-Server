"""More copper to cool D1, the 5 V converter's diode (about 2.2 W at 5 A): tools/d1_copper.py BOARD [OUT]

1. D1's ground pad joined solid to the ground pour (it had four thin spokes)
2. rows of vias from there to the ground layers In1 and B.Cu, which spread the heat

D1 at 5 A, heat model, still air: +72 C before, +68 C after. A larger switching-node pour gained nothing more and would add noise,
so that side is as it was. A second B560C in parallel would give about +52 C.
"""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_pcb import NAME, P, PROJ  # noqa: E402

PCB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PROJ, NAME + '.kicad_pcb')
OUT = sys.argv[2] if len(sys.argv) > 2 else PCB
mm, to = pcbnew.FromMM, pcbnew.ToMM
b = pcbnew.LoadBoard(PCB)
for z in b.Zones():
    z.UnFill()
fps = {f.GetReference(): f for f in b.GetFootprints()}
gnd = b.FindNet('GND')
next(p for p in fps['D1'].Pads() if p.GetNumber() == '2').SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
items = [(p, p.GetNetname()) for f in fps.values() for p in f.Pads()] + [(t, t.GetNetname()) for t in b.GetTracks()]
pour = [z.Outline() for z in b.Zones() if z.GetNetname() != 'GND' and z.GetFirstLayer() in (pcbnew.F_Cu, pcbnew.B_Cu)]
n = 0; y = 14.2
while y < 24.5:
    x = 19.9
    while x < 28.5:
        v = pcbnew.PCB_VIA(b); v.SetPosition(P(x, y)); v.SetWidth(mm(0.6)); v.SetDrill(mm(0.3)); v.SetNet(gnd); v.SetLocked(True)
        ok = not any(o.Collide(v.GetPosition(), mm(0.65)) for o in pour)
        for i, k in items if ok else ():
            if (i.GetPosition() - v.GetPosition()).EuclideanNorm() > mm(30):
                continue
            hole = i.GetClass() == 'PCB_VIA' or i.GetClass() == 'PAD'
            for l in b.GetEnabledLayers().CuStack():
                if i.IsOnLayer(l) and (k != 'GND' or hole) and i.GetEffectiveShape(l).Collide(v.GetEffectiveShape(l), mm(0.25)):
                    ok = False
        if ok:
            b.Add(v); items.append((v, 'GND')); n += 1
        x += 1.0
    y += 1.0
print('vias', n)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(OUT, b)
