"""Move the 24 V input to the rear edge, next to the fan headers: tools/rear_input.py BOARD [OUT]

J10 and everything between it and the current shunt R68 (feed fuses, supply diodes, board fuse, reverse protection, surge
diode, noise filter) move from the left edge to the area behind the rear edge, so the unfused and unfiltered 24 V stays short.
R68 is turned round: the filtered 24 V now reaches it from the right. J24 and J25 move along the edge to make room.
Works on the board with the input at the left edge (Rev D's place), finished or, in route_all.sh, before routing.
"""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_pcb import NAME, P, PROJ  # noqa: E402

PCB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PROJ, NAME + '.kicad_pcb')
OUT = sys.argv[2] if len(sys.argv) > 2 else PCB
mm, to = pcbnew.FromMM, pcbnew.ToMM
F, I1, I2, B = pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu
A, BB, AF, BF, RAW, FUSED, REV, FILT, GATE, SP, SN = ['/Power/' + s if s[0] != '+' else s for s in (
    'FEED_A', 'FEED_B', 'FEED_A_F', 'FEED_B_F', '+24V_RAW', '24V_FUSED', '24V_REV', '24V_FILT', 'Q2_GATE', 'ISNS24_P', 'ISNS24_N')]
LA, LB, SENSE, V24 = '/Power/LEDA_FEED_A', '/Power/LEDA_FEED_B', 'FEED_SENSE', '+24V'
PLACE = {'J10': (54.25, 5.45, 180), 'J24': (62.0, 4.0, 0), 'J25': (75.0, 4.0, 0),
         'F3': (60.1, 13.98, 270), 'F4': (53.2, 13.98, 270), 'D17': (60.1, 21.35, 90), 'D18': (53.2, 21.35, 90),
         'TP1': (51.3, 27.8, 0), 'F2': (56.65, 28.9, 270), 'Q2': (56.65, 37.6, 270), 'D4': (56.4, 43.1, 180), 'R34': (51.9, 41.0, 180),
         'D3': (62.7, 36.9, 90), 'C301': (66.3, 34.5, 90), 'C302': (69.6, 34.5, 90), 'L3': (53.8, 48.0, 180), 'R68': (49.5, 59.0, 180),
         'R70': (67.0, 12.5, 0), 'R72': (67.0, 14.5, 0), 'R73': (67.0, 16.5, 0), 'R71': (67.0, 18.5, 0), 'R74': (71.5, 16.5, 0),
         'D19': (71.5, 12.5, 180), 'D20': (71.5, 18.5, 180),
         'TP22': (48.18, 50.33, 0)}
# net, name, layer, outline
POURS = [(RAW, 'P24V_RAW_F', F, [(50.0, 22.9), (63.2, 22.9), (63.2, 26.2), (59.4, 28.3), (50.0, 28.7)]),
         (FUSED, 'P24V_FUSED_F', F, [(54.0, 29.6), (59.3, 29.6), (59.3, 33.0), (54.0, 33.0)]),
         (REV, 'P24V_REV_F', F, [(57.3, 39.8), (60.8, 39.8), (60.8, 37.5), (64.7, 37.5), (64.7, 35.2), (71.0, 35.2), (71.0, 37.6), (58.5, 50.1), (55.0, 50.1),
                                 (55.0, 45.8), (57.0, 45.8), (57.0, 42.0), (57.3, 41.8)]),
         (FILT, 'P24V_FILT_F', F, [(49.5, 46.0), (52.9, 46.0), (52.9, 60.1), (50.8, 60.1), (50.8, 57.8), (49.8, 57.0), (49.5, 50.0)]),
         (V24, 'P24V_R68_F', F, [(42.4, 57.0), (47.2, 57.0), (47.7, 57.9), (48.5, 57.9), (48.5, 60.0), (42.4, 60.2)]),
         (V24, 'P24V_MAIN_B', B, [(3.2, 52.4), (6.0, 52.4), (8.0, 53.6), (49.0, 53.6), (49.0, 52.2), (53.2, 52.2), (53.2, 55.0), (49.5, 55.0), (48.9, 60.4),
                                  (41.5, 60.4), (41.5, 58.6), (3.2, 58.6)])]
OLD_POURS = ('RAW_FEED', 'P24V_REV_IN_F', 'P24V_REV_B', 'P24V_REV_FILTER_F', 'P24V_FILT_F', 'P24V_R68_F', 'P24V_MAIN_B')
TRACKS = [(A, F, 2.0, [(54.25, 5.45), (54.25, 7.8), (59.0, 12.55), (60.1, 12.6)]),
          (BB, F, 2.0, [(44.09, 5.45), (44.09, 8.0), (48.69, 12.6), (53.2, 12.6)]),
          (AF, F, 2.0, [(60.1, 15.4), (60.1, 17.6)]), (BF, F, 2.0, [(53.2, 15.4), (53.2, 17.6)]),
          (GATE, F, 0.2, [(52.72, 41.0), (54.1, 41.0), (54.36, 40.73), (54.75, 41.4), (54.75, 43.1)]),
          (AF, F, 0.25, [(60.1, 17.0), (62.3, 17.0), (64.8, 14.5), (66.18, 14.5), (66.18, 12.5)]),
          (BF, F, 0.25, [(53.2, 17.6), (56.3, 17.6)]), (BF, B, 0.25, [(56.3, 17.6), (64.6, 17.5)]),
          (BF, F, 0.25, [(64.6, 17.5), (65.18, 17.5), (66.18, 16.5)]), (BF, F, 0.25, [(65.18, 17.5), (66.18, 18.5)]),
          (LA, F, 0.2, [(67.83, 12.5), (70.71, 12.5)]), (LB, F, 0.2, [(67.83, 18.5), (70.71, 18.5)]),
          (SENSE, F, 0.2, [(67.83, 14.5), (67.83, 16.5), (70.68, 16.5), (70.68, 14.7), (73.5, 14.7), (75.0, 16.2), (75.0, 17.0)]),
          (SENSE, B, 0.2, [(75.0, 17.0), (75.0, 28.6), (79.79, 33.39), (80.2, 33.39)]),
          (SP, F, 0.15, [(50.02, 59.0), (50.02, 60.2), (50.2, 60.45)]), (SP, B, 0.15, [(50.2, 60.45), (49.95, 60.7), (48.55, 60.7)]), (SP, F, 0.15, [(48.55, 60.7), (49.2, 61.35), (49.2, 61.7)]),
          (SN, F, 0.15, [(48.98, 59.0), (48.98, 59.65), (49.7, 60.35), (49.7, 61.7), (50.2, 61.7)]),
          (V24, B, 1.0, [(20.7, 6.2), (39.5, 6.2), (41.8, 8.5), (56.5, 8.5), (58.8, 6.2), (77.5, 6.2), (77.5, 4.0)]), (V24, B, 1.0, [(64.5, 6.2), (64.5, 4.0)]),
          ('GND', F, 0.2, [(48.51, 44.8), (49.5, 44.8)])]
VIAS = [(BF, 56.3, 17.6, .5), (BF, 64.6, 17.5, .5), (SENSE, 75.0, 17.0, .5), (SP, 50.2, 60.45, .5), (SP, 48.55, 60.7, .5), ('GND', 49.5, 44.8, .6)] + \
       [(V24, x, y, .6) for x in (42.9, 43.9, 44.9, 45.9) for y in (57.7, 58.7, 59.7)]
# ground: at the surge diode, the filter's capacitors and the small parts, then a coarse grid where the input was and is
GROUND = [(61.6, 32.9), (62.7, 32.9), (63.8, 32.9), (65.3, 31.8), (66.3, 31.8), (67.3, 31.8), (68.6, 31.8), (69.6, 31.8), (70.6, 31.8), (51.08, 39.8), (72.32, 15.4), (73.4, 12.5), (73.4, 18.5)]
GRID = [(x, y) for x in (3, 10, 17, 24, 31, 38, 45) for y in (62.5, 69, 75.5, 80.5)] + [(x, y) for x in (47, 52, 57, 62, 66, 70, 73, 77, 80) for y in (3, 10, 17, 24, 31)]

b = pcbnew.LoadBoard(PCB)
if any(z.GetZoneName() == 'P24V_RAW_F' for z in b.Zones()):
    sys.exit('the input of this board is at the rear edge already')
fps = {f.GetReference(): f for f in b.GetFootprints()}
nets = {str(k): v for k, v in b.GetNetsByName().items()}
for z in b.Zones():
    z.UnFill()
for r, (x, y, a) in PLACE.items():
    fps[r].SetOrientationDegrees(a); fps[r].SetPosition(P(x, y))

gone = [z for z in b.Zones() if z.GetZoneName() in OLD_POURS]
for t in b.GetTracks():
    n, v = t.GetNetname(), t.GetClass() == 'PCB_VIA'
    x0, x1 = sorted((to(t.GetStart().x) - 30, to(t.GetEnd().x) - 30)); y0, y1 = sorted((to(t.GetStart().y) - 30, to(t.GetEnd().y) - 30))
    if n in (A, BB, AF, BF, RAW, FUSED, REV, FILT, GATE, SP, SN, LA, LB) or n == SENSE and x0 < 79.5:
        gone.append(t)
    elif n == V24 and (50 < x0 and x1 < 53.6 and 52 < y0 < 60 or t.GetLayer() == B and y1 < 6.3 and x1 > 21):
        gone.append(t)
    elif n == 'GND' and not v and (50.6 < x0 and x1 < 52 and 60.3 < y0 and y1 < 61.8 or 48.4 < x0 and 49 < x1 < 49.5 and 47.2 < y0 and y1 < 47.4):
        gone.append(t)
print('taken out:', len(gone))
for t in gone:
    b.Remove(t)

new = []
for net, layer, w, pts in TRACKS:
    for p, q in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b); t.SetStart(P(*p)); t.SetEnd(P(*q)); t.SetWidth(mm(w)); t.SetLayer(layer); t.SetNet(nets[net]); t.SetLocked(True); new.append(t)


def via(net, x, y, d):
    v = pcbnew.PCB_VIA(b); v.SetPosition(P(x, y)); v.SetWidth(mm(d)); v.SetDrill(mm(0.3)); v.SetNet(nets[net]); v.SetLocked(True); return v


new += [via(*v) for v in VIAS]
areas = []
for i, (net, name, layer, pts) in enumerate(POURS):
    z = pcbnew.ZONE(b); z.SetLayer(layer); z.SetNet(nets[net]); z.SetZoneName(name); z.SetAssignedPriority(20 + i)
    for p in pts:
        z.AppendCorner(P(*p), -1)
    z.SetLocalClearance(mm(0.3)); z.SetMinThickness(mm(0.25)); z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL); areas.append(z)


def clash(v, others, gap):
    """does a via come too close to something of another net?"""
    for layer in (F, I2, B):
        s = v.GetEffectiveShape(layer)
        for o in others:
            if o.GetNetname() != v.GetNetname() and o.IsOnLayer(layer) and o.GetEffectiveShape(layer).Collide(s, mm(gap)):
                return True
    return any(z.GetNetname() != v.GetNetname() and z.Outline().Collide(v.GetPosition(), v.GetWidth(F) // 2 + mm(gap)) for z in areas)


pads = [p for r in PLACE for p in fps[r].Pads()]
loose = [t for t in b.GetTracks() if t.GetClass() == 'PCB_VIA' and t.GetNetname() == 'GND' and clash(t, pads + new, 0.2)]
for t in b.GetTracks():                                      # no plain ground vias under the pads that moved
    if t.GetClass() == 'PCB_VIA' and t.GetNetname() == 'GND' and t not in loose and any(p.IsOnLayer(F) and p.GetEffectiveShape(F).Collide(t.GetEffectiveShape(F), 0) for p in pads):
        loose.append(t)
print('ground vias taken out at', sorted((round(to(t.GetPosition().x) - 30, 1), round(to(t.GetPosition().y) - 30, 1)) for t in loose))
for t in loose:
    b.Remove(t)
for o in new + areas:
    b.Add(o)
allpads = [p for f in b.GetFootprints() for p in f.Pads()]
n = 0
for x, y in GROUND + GRID:
    v = via('GND', x, y, .6); every = list(b.GetTracks())
    holes = [t for t in every if t.GetClass() == 'PCB_VIA'] + [p for p in allpads if p.HasHole()]
    under = any((p.IsOnLayer(F) or p.IsOnLayer(B)) and p.GetEffectiveShape(F if p.IsOnLayer(F) else B).Collide(v.GetEffectiveShape(F), mm(0.1)) for p in allpads)
    if clash(v, allpads + every, 0.25) or under or any((h.GetPosition() - v.GetPosition()).EuclideanNorm() < mm(1.0) for h in holes):
        if (x, y) in GROUND:
            print('no room for the ground via at', x, y)
        continue
    b.Add(v); n += 1
print('ground vias added:', n)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(OUT, b)
print('24 V input at the rear edge')
