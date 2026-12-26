"""Nothing but ground may lie under the Pi's standoff screws: tools/screw_check.py [board]
M2.5 holes H5 to H8, 2.6 mm radius on F.Cu and B.Cu (screw head or standoff 2.5 mm). Reads the pours as saved."""
import os, sys
import pcbnew
R = 2.6
b = pcbnew.LoadBoard(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '../console-server-48.kicad_pcb'))
holes = [(f.GetReference(), p.GetPosition()) for f in b.GetFootprints() for p in f.Pads()
         if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH and p.GetDrillSize().x == pcbnew.FromMM(2.7)]
bad = set()
for ref, at in holes:
    for l in (pcbnew.F_Cu, pcbnew.B_Cu):
        n = pcbnew.FromMM(R); on = f'{ref} {b.GetLayerName(l)}'
        bad |= {f'{on}: area {z.GetZoneName()}' for z in b.Zones() if not z.GetIsRuleArea() and z.GetFirstLayer() == l and z.GetNetname() != 'GND' and z.GetFilledPolysList(l).Collide(at, n)}
        bad |= {f'{on}: trace or via {t.GetNetname()}' for t in b.GetTracks() if t.IsOnLayer(l) and t.GetNetname() != 'GND' and t.GetEffectiveShape(l).Collide(at, n)}
        bad |= {f'{on}: pad {f.GetReference()}.{p.GetNumber()}' for f in b.GetFootprints() for p in f.Pads() if p.IsOnLayer(l) and p.GetNetname() not in ('', 'GND') and p.GetEffectiveShape(l).Collide(at, n)}
print(f'{len(holes)} screw holes, {len(bad)} problems'); print(*sorted(bad), sep='\n')
sys.exit(bool(bad) or len(holes) != 4)
