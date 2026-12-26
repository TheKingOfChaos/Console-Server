"""Put the fan headers J24 and J25 on the board and wire them: tools/fan_headers.py BOARD [OUT]

Along the top edge, right of J23. +24V comes from J23 pin 2 through a 1 mm track on B.Cu; pin 1 sits in the ground pours.
"""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_pcb import FANS, Board, NAME, P, PROJ, netlist  # noqa: E402

PCB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PROJ, NAME + '.kicad_pcb')
OUT = sys.argv[2] if len(sys.argv) > 2 else PCB
mm = pcbnew.FromMM
TRUNK = [(18.5, 4.0), (20.7, 6.2), (50.5, 6.2), (50.5, 4.0), (50.5, 6.2), (64.5, 6.2), (64.5, 4.0)]
b = pcbnew.LoadBoard(PCB)
fps = {f.GetReference(): f for f in b.GetFootprints()}
bd = Board.__new__(Board)
bd.b, bd.fps, bd.box, bd.warn = b, dict(fps), {}, []
bd.comps, bd.pins = netlist()
bd.nets = {str(k): v for k, v in b.GetNetsByName().items()}
for z in b.Zones():
    z.UnFill()
for r, (x, y, a) in FANS.items():
    if r not in fps:
        bd.add(r, bd.comps[r])
    bd.fps[r].SetOrientationDegrees(a); bd.fps[r].SetPosition(P(x, y))
pads = [p for r in FANS for p in bd.fps[r].Pads()]
track = []
for p, q in {tuple(sorted(k)) for k in zip(TRUNK, TRUNK[1:])}:
    t = pcbnew.PCB_TRACK(b); t.SetStart(P(*p)); t.SetEnd(P(*q)); t.SetWidth(mm(1.0)); t.SetLayer(pcbnew.B_Cu); t.SetNet(bd.net('+24V')); t.SetLocked(True); track.append(t)
for v in list(b.GetTracks()):                                # ground stitching vias in the way
    if v.GetClass() == 'PCB_VIA' and v.GetNetname() == 'GND':
        s = v.GetEffectiveShape(pcbnew.B_Cu)
        if any(p.GetEffectiveShape(pcbnew.B_Cu).Collide(s, mm(0.3)) for p in pads) or any(t.GetEffectiveShape(pcbnew.B_Cu).Collide(s, mm(0.25)) for t in track):
            print('ground via taken out at', v.GetPosition().x / 1e6 - 30, v.GetPosition().y / 1e6 - 30); b.Remove(v)
for t in track:
    b.Add(t)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(OUT, b)
print('fan headers placed')
