"""Carry Rev D's copper for power, Pi and MCU over to this board (those parts sit at the same coordinates).

  python3 tools/revd_copper.py        board without copper -> board with Rev D's tracks, vias and power pours
A piece is taken only if the pads it touches belong to the same net here. Loose ends are cut back afterwards.
"""
import collections
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from build_pcb import NAME, PROJ, P, W, H, HUB, CL_X, OX, OY  # noqa: E402

mm, to = pcbnew.FromMM, pcbnew.ToMM
PCB = os.path.join(PROJ, NAME + '.kicad_pcb')
SHEETS = ('Power', 'Pi', 'Housekeeping MCU')
CU = (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)
XY = lambda v: (to(v.x) - OX, to(v.y) - OY)


def pad_index(b):
    return [(f.GetReference(), p) for f in b.GetFootprints() for p in f.Pads()]


def main():
    old = pcbnew.LoadBoard(os.path.join(PROJ, '../console-server-16/rev-D/usb-console-server.kicad_pcb'))
    new = pcbnew.LoadBoard(PCB)
    assert not list(new.GetTracks()), 'the board already has tracks'
    # nets: a pad at the same spot on both boards ties the two net names together
    at = {}
    for r, p in pad_index(new):
        at[(round(to(p.GetPosition().x), 2), round(to(p.GetPosition().y), 2))] = p
    votes = collections.defaultdict(collections.Counter)
    for r, p in pad_index(old):
        q = at.get((round(to(p.GetPosition().x), 2), round(to(p.GetPosition().y), 2)))
        if q is not None and p.GetNetname() and q.GetNetname() and q.GetNumber() == p.GetNumber():
            votes[p.GetNetname()][q.GetNetname()] += 1
    netmap = {}
    for o, c in votes.items():
        n, k = c.most_common(1)[0]
        if k >= 0.9 * sum(c.values()) and not o.startswith('/Ports') and not o.startswith('/P0') and not o.startswith('/P1'):
            netmap[o] = n
    netmap = {o: n for o, n in netmap.items() if n.split('/')[-1] == o.split('/')[-1] or o.split('/')[-1] in ('FTDI_RST_N', 'SPARE1', 'SPARE2')}
    pads = [(p, p.GetBoundingBox()) for _, p in pad_index(new)]
    clear = mm(0.15)

    def hits_other(item, net):
        bb = item.GetBoundingBox(); bb.Inflate(clear)
        for p, pb in pads:
            if p.GetNetname() == net or not bb.Intersects(pb):
                continue
            for l in CU:
                if item.IsOnLayer(l) and p.IsOnLayer(l) and item.GetEffectiveShape(l).Collide(p.GetEffectiveShape(l), clear):
                    return True
            if item.GetClass() == 'PCB_VIA' and p.HasHole() and item.GetEffectiveShape(pcbnew.F_Cu).Collide(p.GetEffectiveHoleShape(), mm(0.2)):
                return True
        return False
    n = collections.Counter()
    for t in old.GetTracks():
        net = netmap.get(t.GetNetname())
        x1, y1 = XY(t.GetStart()); x2, y2 = XY(t.GetEnd())
        if net is None or max(x1, x2) > 149 or max(y1, y2) > (90 if max(x1, x2) < 19.5 else 73.5):
            n['left out'] += 1
            continue
        if hits_other(t, net):
            n['in the way'] += 1
            continue
        d = pcbnew.PCB_VIA(new) if t.GetClass() == 'PCB_VIA' else pcbnew.PCB_TRACK(new)
        if t.GetClass() == 'PCB_VIA':
            d.SetPosition(t.GetPosition()); d.SetDrill(t.GetDrillValue()); d.SetWidth(t.GetWidth(pcbnew.F_Cu))
            d.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        else:
            d.SetStart(t.GetStart()); d.SetEnd(t.GetEnd()); d.SetWidth(t.GetWidth()); d.SetLayer(t.GetLayer())
        d.SetNet(new.FindNet(net)); new.Add(d); n[t.GetClass()] += 1
    # power pours of the bucks and the Pi's 5 V path
    for z in old.Zones():
        net = netmap.get(z.GetNetname())
        if z.GetZoneName().startswith(('GND_', 'SEC_', '3V3_')) or net is None:
            continue
        for l in z.GetLayerSet().Seq():
            c = pcbnew.ZONE(new); c.SetLayer(l); c.SetNet(new.FindNet(net)); c.SetZoneName(z.GetZoneName() or 'PI_5V_F')
            o = z.Outline()
            for i in range(o.OutlineCount()):
                ln = o.Outline(i)
                for k in range(ln.PointCount()):
                    pt = ln.CPoint(k); c.AppendCorner(pcbnew.VECTOR2I(pt.x, pt.y), -1)
            c.SetAssignedPriority(z.GetAssignedPriority()); c.SetMinThickness(z.GetMinThickness())
            c.SetLocalClearance(z.GetLocalClearance() or mm(0.2)); c.SetPadConnection(z.GetPadConnection())
            c.SetThermalReliefGap(z.GetThermalReliefGap()); c.SetThermalReliefSpokeWidth(z.GetThermalReliefSpokeWidth())
            new.Add(c); n['zone'] += 1
    # full planes: ground on In1, +3.3V on In2, ground fill outside
    full = (0.6, 0.6, W - 0.6, H - 0.6)
    areas = [(pcbnew.In1_Cu, 'GND', 'GND_In1', full, 0), (pcbnew.In2_Cu, '+3.3V', '3V3_In2', full, 0),
             (pcbnew.In2_Cu, '/USB hub/+3V3_HUB', 'SEC_HUB', None, 1)]
    areas += [(pcbnew.In2_Cu, f'/C{k + 1}/VCC3', f'SEC_C{k + 1}', x, 1) for k, x in enumerate(CL_X)]
    for l, net, name, a, prio in areas:
        if a is None:      # hub: a tab up to the jumper's output pin, R35 and C52
            pts = [(178, 10.5), (214.27, 10.5), (214.27, 3.5), (218, 3.5), (218, 6.2), (217, 7), (217, 9), (218, 10), (218, 42), (178, 42)]
        elif isinstance(a, float) or isinstance(a, int):   # cluster: a tab up to the jumper's output pin and the LED resistors
            pts = [(a - 28.4, 82.5), (a + 11.72, 82.5), (a + 11.72, 77.3), (a + 22.8, 77.3), (a + 22.8, 82.5), (a + 28.4, 82.5), (a + 28.4, 126.5), (a - 28.4, 126.5)]
        else:
            pts = [(a[0], a[1]), (a[2], a[1]), (a[2], a[3]), (a[0], a[3])]
        c = pcbnew.ZONE(new); c.SetLayer(l); c.SetNet(new.FindNet(net)); c.SetZoneName(name)
        c.SetAssignedPriority(prio)
        for x, y in pts:
            c.AppendCorner(P(x, y), -1)
        c.SetMinThickness(mm(0.2)); c.SetLocalClearance(mm(0.25)); c.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
        c.SetThermalReliefGap(mm(0.3)); c.SetThermalReliefSpokeWidth(mm(0.4)); new.Add(c)
    pcbnew.SaveBoard(PCB, new)
    b = pcbnew.LoadBoard(PCB)
    # cut back loose ends until nothing changes
    cut = 0
    while True:
        b.BuildConnectivity(); con = b.GetConnectivity()
        dead = [t for t in b.GetTracks() if t.GetClass() != 'PCB_VIA' and con.TestTrackEndpointDangling(t, False)]
        if not dead:
            break
        for t in dead:
            b.Delete(t)
        cut += len(dead)
    # Rev D's ground stitching grid is in the way of the USB pairs: only vias with a track or pad stay
    keep = [(t.GetStart(), t.GetEnd()) for t in b.GetTracks() if t.GetClass() != 'PCB_VIA' and t.GetNetname() == 'GND']
    ends = {(p.x, p.y) for s in keep for p in s}
    gp = [q for f in b.GetFootprints() for q in f.Pads() if q.GetNetname() == 'GND']
    for t in list(b.GetTracks()):
        if t.GetClass() == 'PCB_VIA' and t.GetNetname() == 'GND':
            v = t.GetPosition()
            if (v.x, v.y) not in ends and not any(q.HitTest(v) for q in gp):
                b.Delete(t); n['stitch via dropped'] += 1
    pcbnew.SaveBoard(PCB, b)
    b = pcbnew.LoadBoard(PCB)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(PCB, b)
    b.BuildConnectivity()
    print(dict(n), 'loose ends cut:', cut, '| open connections:', b.GetConnectivity().GetUnconnectedCount(True))


if __name__ == '__main__':
    main()
