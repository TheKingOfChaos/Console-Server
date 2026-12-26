"""Wide copper for the board's own 24 V on Rev C1 and Rev D: tools/fix_24v.py in.kicad_pcb out.kicad_pcb

Run after fix_5v.py, once per board. The way Q2 - R68 - J12 - J11 - U8 was 0.5 and 0.6 mm traces, mostly on In2
(0.015 mm thick), about 0.3 ohm in all. This lays B.Cu areas with vias along it. INA_SDA moves from B.Cu to In2 near R68, and
a +3.3V trace on B.Cu goes, because the In2 plane joins its ends already. No part moves.
Check with tools/rail_path.py and tools/rail_solve.py.
"""
import collections, sys
import numpy as np
import pcbnew
SRC, OUT = sys.argv[1:3]
F, I1, I2, B = pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu; CU = (F, I1, I2, B)
mm = pcbnew.FromMM; O = 30.0
P = lambda x, y: pcbnew.VECTOR2I(mm(float(x) + O), mm(float(y) + O))
U = lambda v: (v.x / 1e6 - O, v.y / 1e6 - O)
b = pcbnew.LoadBoard(SRC); done = collections.Counter()
names = {z.GetZoneName() for z in b.Zones()}
assert 'P5V_MAIN_B' in names, 'run fix_5v.py first'
assert 'P24V_MAIN_B' not in names, 'this board has the fix already'
V, REV, BUCK = '+24V', '/Power/24V_REV', '/Power/24V_BUCK5'
filled = collections.defaultdict(list)          # F.Cu areas as they are now: vias go only where they reach one
for z in b.Zones():
    if z.GetNetname() in (V, REV, BUCK) and z.GetFirstLayer() == F:
        filled[z.GetNetname()].append(pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(F)))
for z in b.Zones():
    z.UnFill()

# net, layer, both ends of every trace that goes
GO = [(V, I2, (4.5, 54), (5.9, 54)), (V, I2, (5.9, 54), (12.2, 60.29)), (V, I2, (12.2, 60.29), (26.51, 60.29)), (V, I2, (26.51, 60.29), (33.78, 53.03)),
      (V, I2, (33.78, 53.03), (91.47, 53.03)), (V, B, (4.5, 34), (3.09, 35.41)), (V, B, (3.09, 35.41), (3.09, 51.19)), (V, B, (3.09, 51.19), (4.5, 52.6)),
      (V, B, (4.5, 52.6), (4.5, 54)), ('+3.3V', B, (41.32, 61.3), (41.32, 47.11)), ('+3.3V', B, (41.32, 47.11), (45.55, 42.88)),
      ('INA_SDA', B, (50.69, 62.95), (46.94, 51.25)), ('INA_SDA', B, (46.94, 51.25), (46.94, 50.5)), ('INA_SDA', B, (46.94, 50.5), (47.89, 49.55))]
near = lambda p, q: abs(p[0] - q[0]) < .02 and abs(p[1] - q[1]) < .02
left = set(GO)
for t in list(b.GetTracks()):
    if t.GetClass() == 'PCB_VIA':
        if t.GetNetname() == '+3.3V' and near(U(t.GetPosition()), (41.32, 61.3)):
            done['removed spare via'] += 1; b.Delete(t)     # served only the +3.3V trace that goes
        continue
    s, e = U(t.GetStart()), U(t.GetEnd())
    for g in GO:
        if t.GetNetname() == g[0] and t.GetLayer() == g[1] and (near(s, g[2]) and near(e, g[3]) or near(s, g[3]) and near(e, g[2])):
            left.discard(g); done['removed ' + g[0]] += 1; b.Delete(t); break
assert not left, f'not the expected board, not found: {left}'
def line(net, w, l, pts):
    for p, q in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b); t.SetStart(P(*p)); t.SetEnd(P(*q)); t.SetWidth(mm(w)); t.SetLayer(l); t.SetNet(b.FindNet(net)); b.Add(t)
line(V, 0.5, I2, [(51.35, 53.03), (91.47, 53.03)])                      # still feeds U7, C1 and the fan's sense divider
line('INA_SDA', 0.2, I2, [(47.9, 49.53), (48.4, 50.03), (48.4, 52.3), (47.7, 53.0), (47.7, 54.2), (50.2, 60.4), (50.2, 62.46), (50.69, 62.95)])

AREAS = [(V, 'P24V_MAIN_B', B, [(0.7, 33.1), (5.6, 33.1), (5.6, 35.2), (3.15, 35.2), (3.15, 41.4), (5.3, 41.4), (5.3, 51.2), (6.2, 52.4), (8, 53.6),
                                (53.6, 53.6), (53.6, 60.6), (50.6, 60.6), (49.4, 57.0), (45.4, 57.0), (44.4, 59.0), (10, 59.0), (8, 57.9), (0.7, 57.9)]),
         (V, 'P24V_R68_F', F, [(51.0, 53.4), (53.6, 53.4), (53.6, 60.2), (50.4, 60.2), (50.4, 57.9), (51.0, 57.4)]),
         (REV, 'P24V_REV_B', B, [(29.0, 59.4), (44.8, 59.4), (45.8, 57.4), (49.0, 57.4), (50.2, 61.0), (49.9, 62.0), (46, 62.6), (40, 65.0), (29.0, 65.2)]),
         (REV, 'P24V_REV_Q2_F', F, [(26.6, 62.6), (33.0, 62.6), (33.0, 64.9), (26.6, 64.9)]),
         (REV, 'P24V_REV_R68_F', F, [(45.9, 59.2), (47.2, 57.9), (48.5, 57.9), (48.5, 61.5), (45.9, 61.5)]),
         (BUCK, 'P24V_BUCK5_B', B, [(3.6, 35.6), (6.2, 35.6), (6.8, 37.2), (8.6, 37.2), (10.8, 33.2), (11.6, 30.4), (12.7, 30.4), (12.7, 38.4), (3.6, 38.4)])]
for net, name, l, pts in AREAS:
    z = pcbnew.ZONE(b); z.SetLayer(l); z.SetNet(b.FindNet(net)); z.SetZoneName(name); z.SetAssignedPriority(8)
    for x, y in pts:
        z.AppendCorner(P(x, y), -1)
    z.SetLocalClearance(mm(0.3)); z.SetMinThickness(mm(0.25)); z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL); b.Add(z)
    if l == F:
        s = pcbnew.SHAPE_POLY_SET(); s.NewOutline()
        for x, y in pts:
            s.Append(P(x, y))
        filled[net].append(s)

items = [(p, p.GetNetname(), True) for f in b.GetFootprints() for p in f.Pads()] + [(t, t.GetNetname(), False) for t in b.GetTracks()]
def clear(net, x, y):
    v = pcbnew.PCB_VIA(b); v.SetPosition(P(x, y)); v.SetWidth(mm(0.6)); v.SetDrill(mm(0.3)); v.SetNet(b.FindNet(net)); s = v.GetEffectiveShape(F)
    if not any(q.Collide(P(x, y), 0) for q in filled[net]):
        return None
    for i, n, pad in items:
        via = i.GetClass() == 'PCB_VIA'
        for l in CU:
            if i.IsOnLayer(l) and (n != net or pad or via) and i.GetEffectiveShape(l).Collide(s, mm(0.31 if n != net else 0.2 if via else 0.05)):
                return None
    return v
for net, (x0, y0, x1, y1), step, most in ((V, (51.2, 53.8, 53.2, 60.0), 0.95, 8), (REV, (28.5, 62.8, 32.8, 64.7), 0.95, 6), (REV, (46.2, 58.2, 48.3, 61.3), 0.95, 6),
                                          (BUCK, (8.4, 34.0, 12.5, 37.7), 0.95, 4), (BUCK, (10.9, 29.9, 12.5, 32.4), 0.9, 2)):
    k = 0; put = []
    for y in np.arange(y0, y1 + .01, 0.1):
        for x in np.arange(x0, x1 + .01, 0.1):
            if k < most and all((x - u) ** 2 + (y - w) ** 2 >= step ** 2 for u, w in put):
                v = clear(net, x, y)
                if v:
                    b.Add(v); items.append((v, net, False)); put.append((x, y)); k += 1
    done['new vias ' + net] += k
    print('  vias', net, [(round(float(x), 1), round(float(y), 1)) for x, y in put])
pcbnew.SaveBoard(OUT, b); b = pcbnew.LoadBoard(OUT); pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(OUT, b); print(' ', dict(done))
