"""After routing: ground pours on F.Cu and B.Cu, ground stitching vias, all pours refilled.
tools/finish_copper.py routed.kicad_pcb out.kicad_pcb"""
import os, sys
import numpy as np
import pcbnew
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_pcb import W, H, OX, OY  # noqa: E402
SRC, OUT = sys.argv[1:3]
b = pcbnew.LoadBoard(SRC); MM = pcbnew.FromMM; R, STEP = 0.1, 7.0
gnd = b.FindNet('GND')
for z in list(b.Zones()):
    z.UnFill()                         # else new vias take the net of the old fill they land in
    if z.GetZoneName() == 'ROUTE_KEEPOUT':
        b.Delete(z)
power = [z.Outline() for z in b.Zones() if z.GetNetname() != 'GND' and z.GetFirstLayer() in (pcbnew.F_Cu, pcbnew.B_Cu)]
NX, NY = int(W / R) + 1, int(H / R) + 1
free = np.ones((NY, NX), bool)
def cap(ax, ay, bx, by, r):
    x0, x1 = max(0, int((min(ax, bx) - r) / R)), min(NX - 1, int((max(ax, bx) + r) / R) + 1)
    y0, y1 = max(0, int((min(ay, by) - r) / R)), min(NY - 1, int((max(ay, by) + r) / R) + 1)
    if x1 < x0 or y1 < y0:
        return
    Y, X = np.mgrid[y0:y1 + 1, x0:x1 + 1] * R
    dx, dy = bx - ax, by - ay; d = dx * dx + dy * dy
    k = np.clip(((X - ax) * dx + (Y - ay) * dy) / d, 0, 1) if d else 0
    free[y0:y1 + 1, x0:x1 + 1] &= (X - ax - k * dx) ** 2 + (Y - ay - k * dy) ** 2 >= r * r
def box(z, g):
    x0, y0, x1, y1 = z.GetLeft() / 1e6 - OX - g, z.GetTop() / 1e6 - OY - g, z.GetRight() / 1e6 - OX + g, z.GetBottom() / 1e6 - OY + g
    free[max(0, int(y0 / R)):max(0, int(y1 / R) + 2), max(0, int(x0 / R)):max(0, int(x1 / R) + 2)] = False
free[:15] = free[-15:] = False; free[:, :15] = free[:, -15:] = False
VR, C = 0.25, 0.32      # via radius, copper gap
for f in b.GetFootprints():
    for p in f.Pads():
        box(p.GetBoundingBox(), VR + C)
for t in b.GetTracks():
    s, e = t.GetStart(), t.GetEnd(); v = t.GetClass() == 'PCB_VIA'
    usb = 'USB' in t.GetNetname() and not v
    cap(s.x / 1e6 - OX, s.y / 1e6 - OY, e.x / 1e6 - OX, e.y / 1e6 - OY, (t.GetWidth(pcbnew.F_Cu) if v else t.GetWidth()) / 2e6 + VR + (0.6 if usb else C))
# 24 V from jumper J11 to the 5 V converter: a pour on B.Cu beside the thin In2 trace, and two more vias up to U8's input pour
NET = b.FindNet('/Power/24V_BUCK5')
z = pcbnew.ZONE(b); z.SetLayer(pcbnew.B_Cu); z.SetNet(NET); z.SetZoneName('P24V_BUCK5_B'); z.SetAssignedPriority(9)
z.SetLocalClearance(MM(0.3)); z.SetMinThickness(MM(0.25)); z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
for x, y in ((3.5, 35.6), (6.2, 35.6), (7.0, 37.0), (12.6, 37.0), (12.6, 38.6), (3.5, 38.6)):
    z.AppendCorner(pcbnew.VECTOR2I(MM(x + OX), MM(y + OY)), -1)
b.Add(z); power.append(z.Outline())
for x, y in ((10.0, 37.4), (10.9, 37.4)):
    v = pcbnew.PCB_VIA(b); v.SetPosition(pcbnew.VECTOR2I(MM(x + OX), MM(y + OY))); v.SetWidth(MM(0.6)); v.SetDrill(MM(0.3)); v.SetNet(NET); b.Add(v)
    cap(x, y, x, y, 1.0)
n = 0
for gy in np.arange(3, H - 2, STEP):
    for gx in np.arange(3, W - 2, STEP):      # the free spot nearest the grid point, within 1.5 mm
        iy, ix = round(gy / R), round(gx / R); k = 15
        w = free[max(0, iy - k):iy + k + 1, max(0, ix - k):ix + k + 1]
        ys, xs = np.nonzero(w)
        if not len(ys):
            continue
        oy, ox = max(0, iy - k), max(0, ix - k)
        i = np.argmin((ys + oy - iy) ** 2 + (xs + ox - ix) ** 2); x, y = (xs[i] + ox) * R, (ys[i] + oy) * R
        at = pcbnew.VECTOR2I(MM(float(x) + OX), MM(float(y) + OY))
        if any(o.Collide(at, MM(0.6)) for o in power):
            continue
        v = pcbnew.PCB_VIA(b); v.SetPosition(at); v.SetWidth(MM(0.5)); v.SetDrill(MM(0.25)); v.SetNet(gnd); b.Add(v)
        cap(x, y, x, y, 0.75); n += 1
for l, name in ((pcbnew.F_Cu, 'GND_F'), (pcbnew.B_Cu, 'GND_B')):
    z = pcbnew.ZONE(b); z.SetLayer(l); z.SetNet(gnd); z.SetZoneName(name); z.SetAssignedPriority(0)
    z.SetLocalClearance(MM(0.3)); z.SetMinThickness(MM(0.2)); z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL); z.SetThermalReliefGap(MM(0.3)); z.SetThermalReliefSpokeWidth(MM(0.4))
    o = z.Outline(); o.NewOutline()
    for x, y in ((0.6, 0.6), (W - 0.6, 0.6), (W - 0.6, H - 0.6), (0.6, H - 0.6)):
        o.Append(MM(x + OX), MM(y + OY))
    b.Add(z)
for r in ('U8', 'U9'):      # the converters' thermal pads join the ground copper solidly, for heat
    for p in b.FindFootprintByReference(r).Pads():
        if p.GetNumber() == '9':
            p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
for z in b.Zones():
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
pcbnew.SaveBoard(OUT, b); b = pcbnew.LoadBoard(OUT)
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.BuildConnectivity()
gone = []
for _ in range(40):        # loose ends left over from routing; the pours are filled, so vias into them count as used
    con = b.GetConnectivity()
    loose = [t for t in b.GetTracks() if t.GetNetname() != 'GND' and not t.IsLocked() and con.TestTrackEndpointDangling(t, False)]
    if not loose:
        break
    gone += [t.GetNetname() for t in loose]
    for t in loose:
        b.Delete(t)
    b.BuildConnectivity()
print('loose ends taken out:', len(gone), sorted(set(gone)))
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(OUT, b)
print(n, 'ground stitching vias')
