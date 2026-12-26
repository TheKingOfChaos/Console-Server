"""Wide copper for the heavy supplies, laid after revd_copper.py and before the router.

Rev D carries the Pi's 5 V (up to 5 A) through one 0.15 mm trace, because its 5 V area on In2 is cut by signals, and
the converters' 24 V through 0.5 mm on In2, which is only 0.015 mm thick. Here both get pours on B.Cu (0.035 mm) with
rows of vias, and Q1's output to the Pi header gets pours on F.Cu and B.Cu. Check with tools/rail_path.py.
"""
import collections, math, os, sys
import pcbnew
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_pcb import NAME, PROJ, P  # noqa: E402
PCB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PROJ, NAME + '.kicad_pcb')
mm = pcbnew.FromMM; F, B, I2 = pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In2_Cu
CU = (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)
from power_paths_shapes import P5, PI, SCREWS  # noqa: E402
V24 = [(3.2, 52.4), (6, 52.4), (8, 53.6), (13.8, 53.6), (53.2, 53.6), (53.2, 60.6), (50, 60.6), (47, 58.6), (3.2, 58.6)]
POURS = [('+5V', 'P5V_MAIN_B', B, P5, 9), ('PI_5V', 'PI_5V_B', B, PI, 9), ('PI_5V', 'PI_5V_LINK_F', F, PI, 8), ('+24V', 'P24V_MAIN_B', B, V24, 9),
         ('+24V', 'P24V_R68_F', F, [(50.5, 52.6), (53.6, 52.6), (53.6, 60.6), (50.5, 60.6)], 8),
         ('+3.3V', 'P3V3_OUT_F', F, [(38.2, 43.4), (47.6, 43.4), (47.6, 45.6), (42.2, 45.9), (42.2, 49.0), (38.2, 49.0)], 9)]
# net, box to fill with vias, step, most vias
ROWS = [('+5V', (43.8, 22.6, 48.7, 27.5), 1.0, 14), ('+5V', (123.5, 59.0, 131.9, 63.4), 1.0, 14), ('PI_5V', (128.1, 54.2, 132.6, 58.0), 0.9, 12),
        ('PI_5V', (133.0, 58.0, 139.0, 59.4), 1.0, 6), ('+24V', (50.9, 53.0, 53.2, 60.2), 1.0, 8), ('+3.3V', (38.6, 43.8, 47.3, 47.0), 1.0, 6)]

b = pcbnew.LoadBoard(PCB); n = collections.Counter()
for z in list(b.Zones()):
    z.UnFill()      # else new vias take the net of the old fill they land in
    if z.GetZoneName() == 'P5V_BAND_In2':
        b.Delete(z)

def poly(pts):
    s = pcbnew.SHAPE_POLY_SET(); s.NewOutline()
    for x, y in pts:
        s.Append(P(x, y))
    return s

for t in list(b.GetTracks()):      # signals under the Pi's screws; the router lays them again, outside
    if t.GetNetname() != 'GND' and any(t.IsOnLayer(l) and t.GetEffectiveShape(l).Collide(P(x, y), mm(2.7)) for l in (F, B) for x, y in SCREWS):
        n['screw ' + t.GetNetname()] += 1; b.Delete(t)
for x, y in SCREWS:
    k = pcbnew.ZONE(b); k.SetIsRuleArea(True); s = pcbnew.LSET(); s.AddLayer(F); s.AddLayer(B); k.SetLayerSet(s); k.SetZoneName('ROUTE_KEEPOUT')
    k.SetDoNotAllowTracks(True); k.SetDoNotAllowVias(True); k.SetDoNotAllowPads(False); k.SetDoNotAllowFootprints(False); k.SetDoNotAllowZoneFills(False)
    for i in range(16):
        k.AppendCorner(P(x + 2.75 * math.cos(i * math.pi / 8), y + 2.75 * math.sin(i * math.pi / 8)), -1)
    b.Add(k)
bottom = [(net, poly(p)) for net, _, l, p, _ in POURS if l == B]
for t in list(b.GetTracks()):      # signals in the way on B.Cu, and the thin supply traces these pours replace
    if t.GetClass() == 'PCB_VIA':
        continue
    net, l = t.GetNetname(), t.GetLayer()
    if (net in ('+5V', '+24V') and l == I2) or (net == '+5V' and l == B) or \
       (l == B and any(net != k and s.Collide(t.GetEffectiveShape(l), mm(0.3)) for k, s in bottom)):
        n['taken out ' + net] += 1; b.Delete(t)
for net, name, l, pts, prio in POURS:
    z = pcbnew.ZONE(b); z.SetLayer(l); z.SetNet(b.FindNet(net)); z.SetZoneName(name); z.SetAssignedPriority(prio)
    for x, y in pts:
        z.AppendCorner(P(x, y), -1)
    z.SetLocalClearance(mm(0.3)); z.SetMinThickness(mm(0.25)); z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL); b.Add(z)
    if l == B:                     # no traces here while routing; finish_copper.py takes these areas away again
        k = pcbnew.ZONE(b); k.SetIsRuleArea(True); k.SetLayer(B); k.SetZoneName('ROUTE_KEEPOUT')
        k.SetDoNotAllowTracks(True); k.SetDoNotAllowVias(False); k.SetDoNotAllowPads(False); k.SetDoNotAllowFootprints(False); k.SetDoNotAllowZoneFills(False)
        for x, y in pts:
            k.AppendCorner(P(x, y), -1)
        b.Add(k)
items = [(p, p.GetNetname()) for f in b.GetFootprints() for p in f.Pads()] + [(t, t.GetNetname()) for t in b.GetTracks()]

def clear_spot(net, x, y):
    v = pcbnew.PCB_VIA(b); v.SetPosition(P(x, y)); v.SetWidth(mm(0.6)); v.SetDrill(mm(0.3)); v.SetNet(b.FindNet(net)); v.SetLocked(True)
    s = v.GetEffectiveShape(F); gap = mm(0.3 if net == '+24V' else 0.2)
    for i, k in items:
        if (i.GetPosition() - v.GetPosition()).EuclideanNorm() > mm(60):
            continue
        hole = i.GetClass() == 'PCB_VIA' or (i.GetClass() == 'PAD' and i.HasHole())
        for l in CU:
            if i.IsOnLayer(l) and (k != net or hole or i.GetClass() == 'PAD') and i.GetEffectiveShape(l).Collide(s, gap if k != net else mm(0.2) if hole else 0):
                return None
    return v
for net, (x0, y0, x1, y1), step, most in ROWS:
    k = 0; y = y0
    while y <= y1 + 1e-6 and k < most:
        x = x0
        while x <= x1 + 1e-6 and k < most:
            v = clear_spot(net, x, y)
            if v:
                b.Add(v); items.append((v, net)); k += 1; x += step
            else:
                x += 0.2
        y += step if k else 0.2
    n[f'vias {net}'] += k
pcbnew.SaveBoard(PCB, b); b = pcbnew.LoadBoard(PCB)
while True:                         # cut back what the removed traces left hanging
    pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.BuildConnectivity(); con = b.GetConnectivity()
    dead = [t for t in b.GetTracks() if not t.IsLocked() and t.GetNetname() != 'GND' and con.TestTrackEndpointDangling(t, False)]
    if not dead:
        break
    for t in dead:
        n['loose'] += 1; b.Delete(t)
pcbnew.SaveBoard(PCB, b); print(dict(n))
