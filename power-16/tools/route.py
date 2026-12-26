"""Route the control side. Run after tools/build_pcb.py:   python3 tools/route.py

prep    needs a fresh board from build_pcb.py; adds the ground areas and, for the router only, a no-go zone around all 230 V copper
route   adom-aiflow-routing, 4 to 8 minutes. The result depends on the speed of the computer: check it with tools/drc.sh
stitch  joins the ground areas of both layers
heavy   2 oz copper: JLCPCB wants tracks and gaps of 0.16 mm and a ring of 0.254 mm around plated holes. Widens what the router made thinner
finish  takes the no-go zone out again, copies the tracks into power-16.kicad_pcb and refills the copper
"""
import json
import os
import re
import subprocess
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
from build_pcb import ROOT, OX, OY, W, H, V, mm

MAINS = re.compile(r'(^|/)(L[AB](_IN)?|N[AB]|L[FO]\d+)$')
BOARD = os.path.join(ROOT, 'power-16.kicad_pcb')
WORK = os.environ.get('ROUTE_DIR', os.path.expanduser('~/.cache/power-16/route'))
r = lambda x0, y0, x1, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def poly(pts):
    s = pcbnew.SHAPE_POLY_SET(); s.NewOutline()
    for x, y in pts:
        s.Append(mm(OX + x), mm(OY + y))
    return s


def nogo(b):
    """All 230 V copper of both layers, 8 mm wider. Over T1 and T2 5 mm: their pins are no further apart."""
    m = pcbnew.SHAPE_POLY_SET()
    for la in (pcbnew.F_Cu, pcbnew.B_Cu):
        for i in list(b.GetPads()) + list(b.GetTracks()):
            if MAINS.search(i.GetNetname()) and i.IsOnLayer(la):
                i.TransformShapeToPolygon(m, la, 0, 5000, pcbnew.ERROR_OUTSIDE)
        for z in b.Zones():
            if z.GetLayer() == la and MAINS.search(z.GetNetname()):
                m.BooleanAdd(z.GetFilledPolysList(la))
    m.Simplify()
    far, near = pcbnew.SHAPE_POLY_SET(m), pcbnew.SHAPE_POLY_SET(m)
    far.Inflate(mm(8.05), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, 5000)
    near.Inflate(mm(5.05), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, 5000)
    for box in (r(33.5, 107.6, 37.8, 124.5), r(W - 37.8, 107.6, W - 33.5, 124.5)):
        far.BooleanSubtract(poly(box))
    far.BooleanAdd(near); far.Simplify()
    return far


def add_zone(b, net, layer, shape, prio, name):
    for i in range(shape.OutlineCount()):
        z = pcbnew.ZONE(b); z.SetLayer(layer); z.SetNet(b.FindNet(net)); z.SetZoneName(name)
        o = shape.Outline(i); z.Outline().NewOutline()
        for j in range(o.PointCount()):
            z.Outline().Append(o.CPoint(j).x, o.CPoint(j).y)
        z.SetLocalClearance(mm(.25)); z.SetMinThickness(mm(.25)); z.SetThermalReliefGap(mm(.3)); z.SetThermalReliefSpokeWidth(mm(.4)); z.SetAssignedPriority(prio)
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL); b.Add(z)


def prep():
    b = pcbnew.LoadBoard(BOARD)
    for z in list(b.Zones()):
        if z.GetZoneName() in ('GND', 'BUS'):
            b.Delete(z)
    ng = nogo(b)
    bus = poly(r(39.5, 136.7, 66.5, H - .6)); bus.BooleanSubtract(ng)
    gnd = poly(r(17, 95.5, W - 17, H - .6)); gnd.BooleanSubtract(ng); gnd.BooleanSubtract(poly(r(38, 135.3, 67.7, H)))
    # PE and the earthed screw in the middle: 3 mm and 4 mm around the hole
    for x0, x1 in ((0, 39.4), (W - 14.5, W)):
        gnd.BooleanSubtract(poly(r(x0, 132, x1, H)))
    gnd.BooleanSubtract(poly(r(73.4, 124.8, 81.6, 132.2)))
    g = [n for n in b.GetNetsByName().asdict() if str(n).endswith('BUS_GND')][0]
    for la in (pcbnew.F_Cu, pcbnew.B_Cu):
        add_zone(b, 'GND' if b.FindNet('GND') else '/GND', la, gnd, 0, 'GND'); add_zone(b, str(g), la, bus, 0, 'BUS')
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(BOARD, b)
    ng.BooleanAdd(poly(r(73.6, 125, 81.4, 132)))
    for z in list(b.Zones()):                               # the router lays ground as tracks; the pour comes on top afterwards
        if z.GetZoneName() in ('GND', 'BUS'):
            b.Delete(z)
    k = 0
    for i in range(ng.OutlineCount()):
        z = pcbnew.ZONE(b); z.SetIsRuleArea(True); z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowZoneFills(False); z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
        ls = pcbnew.LSET(); ls.AddLayer(pcbnew.F_Cu); ls.AddLayer(pcbnew.B_Cu); z.SetLayerSet(ls); z.SetZoneName('NOGO')
        o = ng.Outline(i); z.Outline().NewOutline(); k += 1
        for j in range(o.PointCount()):
            z.Outline().Append(o.CPoint(j).x, o.CPoint(j).y)
        b.Add(z)
    os.makedirs(WORK, exist_ok=True)
    pcbnew.SaveBoard(os.path.join(WORK, 'placed.kicad_pcb'), b)
    subprocess.run(['cp', os.path.join(ROOT, 'power-16.kicad_pro'), os.path.join(WORK, 'placed.kicad_pro')], check=True)
    n = {str(x).split('/')[-1]: str(x) for x in b.GetNetsByName().asdict()}
    spec = {'rails': {'GND': {'sources': ['J3'], 'volts': 24, 'amps': .3}, n['+24V']: {'sources': ['D34'], 'volts': 24, 'amps': .3}, n['24V_F']: {'sources': ['F33'], 'volts': 24, 'amps': .3},
                      n['24V_IN']: {'sources': ['J3'], 'volts': 24, 'amps': 1.0}, n['+3.3V']: {'sources': ['U2'], 'volts': 3.3, 'amps': .1}, n['BUS_3V3']: {'sources': ['J1'], 'volts': 3.3, 'amps': .1}}}
    json.dump(spec, open(os.path.join(WORK, 'spec.json'), 'w'), indent=1)
    print(k, 'no-go areas;', len(b.GetFootprints()), 'parts')


def route():
    # 2 oz copper at JLCPCB: tracks and gaps 0.16 mm or more, ring around plated holes 0.254 mm or more
    size = os.environ.get('SIZE', '--clearance 0.2 --track 0.25 --neck 0.2 --via 0.82 --drill 0.3').split()
    wall = os.environ.get('WALL', '240')
    for a, c in (('placed', 'routed'), ('routed', 'pass2')):    # the second pass takes what the first left open
        r = subprocess.run(['adom-aiflow-routing', 'route', a + '.kicad_pcb', *size, '-o', c + '.kicad_pcb', '--spec', 'spec.json', '--ai-thread', 'Power Switch 16', '--wall-limit', wall],
                           cwd=WORK, check=True, capture_output=True, text=True)
        n = re.search(r'(\d+) connection\(s\) are open', r.stdout + r.stderr); print(c, n[0] if n else 'nothing open')
        if not n:
            break
    os.replace(os.path.join(WORK, c + '.kicad_pcb'), os.path.join(WORK, 'routed.kicad_pcb'))


def finish():
    b, q = pcbnew.LoadBoard(BOARD), pcbnew.LoadBoard(os.path.join(WORK, 'routed.kicad_pcb'))
    n = 0
    for t in list(b.GetTracks()):
        if not (MAINS.search(t.GetNetname()) or t.GetNetname() in ('PE', '/PE')):
            b.Delete(t)
    for t in q.GetTracks():
        name = t.GetNetname()
        if MAINS.search(name) or name in ('PE', '/PE'):
            continue
        if t.Type() == pcbnew.PCB_VIA_T:
            c = pcbnew.PCB_VIA(b); c.SetPosition(t.GetPosition()); c.SetDrill(t.GetDrillValue()); c.SetWidth(t.GetWidth(pcbnew.F_Cu))
        else:
            c = pcbnew.PCB_TRACK(b); c.SetStart(t.GetStart()); c.SetEnd(t.GetEnd()); c.SetWidth(t.GetWidth()); c.SetLayer(t.GetLayer())
        c.SetNet(b.FindNet(name)); b.Add(c); n += 1
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(BOARD, b); print(n, 'tracks and vias')


def stitch():
    """Vias between the ground areas of both layers: about every 6 mm, and at least one in every separate piece where one fits."""
    b = pcbnew.LoadBoard(BOARD); total = 0
    for name in ('GND', 'BUS'):
        fill = {}
        for z in b.Zones():
            if z.GetZoneName() == name:
                fill.setdefault(z.GetLayer(), pcbnew.SHAPE_POLY_SET()).BooleanAdd(pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(z.GetLayer()))); net = z.GetNet()
        both = pcbnew.SHAPE_POLY_SET(fill[pcbnew.F_Cu]); both.BooleanIntersection(fill[pcbnew.B_Cu])
        both.Inflate(-mm(.38), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, 5000)
        holes = [(p.GetPosition(), p.GetDrillSize().x / 2) for p in b.GetPads() if p.GetDrillSize().x] + [(v.GetPosition(), v.GetDrillValue() / 2) for v in b.GetTracks() if v.Type() == pcbnew.PCB_VIA_T]
        spots, s = [], .5
        for ix in range(int(W / s)):
            for iy in range(int(94 / s), int(H / s)):
                p = V(ix * s, iy * s)
                if both.Contains(p) and all((p - h).EuclideanNorm() > r0 + mm(.45) for h, r0 in holes) and not any(q.HitTest(p, mm(.35)) for q in b.GetPads() if q.IsOnLayer(pcbnew.F_Cu)):
                    spots.append(p)
        piece = lambda p: tuple(next((i for i in range(f.OutlineCount()) if f.Contains(p, i)), -1) for f in fill.values())
        P, done, put = {id(p): piece(p) for p in spots}, set(), []
        for gap in (0, 6):                                  # first one per pair of pieces, then the grid
            for p in spots:
                k = P[id(p)]
                if (gap == 0 and k in done) or any((p - q).EuclideanNorm() < mm(gap or .8) for q in put):
                    continue
                done.add(k); put.append(p)
        for p in put:
            v = pcbnew.PCB_VIA(b); v.SetPosition(p); v.SetDrill(mm(.3)); v.SetWidth(mm(.82)); v.SetNet(net); b.Add(v)
        total += len(put)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(BOARD, b); print(total, 'ground vias')


def heavy():
    b = pcbnew.LoadBoard(BOARD)
    GAP, RING, layers = mm(.2), .26, (pcbnew.F_Cu, pcbnew.B_Cu)
    tracks = list(b.GetTracks()); vias = [v for v in tracks if v.Type() == pcbnew.PCB_VIA_T]

    def room(i, grow):
        """Is there GAP to all copper of other nets if this item gets wider by grow on each side?"""
        box = i.GetBoundingBox(); box.Inflate(grow + GAP)
        for o in near:
            if o.GetNetCode() == i.GetNetCode() or not box.Intersects(o.GetBoundingBox()):
                continue
            for la in layers:
                if i.IsOnLayer(la) and o.IsOnLayer(la) and i.GetEffectiveShape(la).Collide(o.GetEffectiveShape(la), int(grow + GAP - 1000)):
                    return False
        return True
    near = list(b.GetPads()) + tracks
    left, dead = [], []
    for v in vias:                                          # vias first: tracks can live with less
        need = int(v.GetDrillValue() + 2 * mm(RING)); now = v.GetWidth(pcbnew.F_Cu)
        if now >= need:
            continue
        if room(v, (need - now) // 2):
            v.SetWidth(need)
        elif v.GetNetname().split('/')[-1] in ('GND', 'BUS_GND') and not any(o is not v and o.Type() != pcbnew.PCB_VIA_T and o.HitTest(v.GetPosition()) for o in tracks if o.GetNetCode() == v.GetNetCode()):
            near = [o for o in near if o is not v]; dead.append(v)      # one of many ground vias
        else:
            left.append(f'via {v.GetNetname()} {pcbnew.ToMM(v.GetPosition())}')
    n = 0
    for i in tracks:
        if i.Type() == pcbnew.PCB_VIA_T or i.GetWidth() >= mm(.2):
            continue
        for w in (.25, .2, .18):
            if room(i, (mm(w) - i.GetWidth()) // 2):
                i.SetWidth(mm(w)); n += 1; break
        else:
            left.append(f'track {i.GetNetname()} {b.GetLayerName(i.GetLayer())} {pcbnew.ToMM(i.GetStart())} {pcbnew.ToMM(i.GetEnd())}')
    for v in dead:
        b.Delete(v)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(BOARD, b)
    print(f'{n} tracks wider, {len(dead)} ground vias removed, no room: {len(left)}', *left, sep='\n')


if __name__ == '__main__':
    for step in sys.argv[1:] or ('prep', 'route', 'finish', 'stitch', 'heavy'):
        globals()[step]()
