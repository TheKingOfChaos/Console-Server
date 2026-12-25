"""Rev C: Q1 (ideal-diode FET) from the 3x3 mm DFN to an AO4430 in SOIC-8, edited in place.

    python3 tools/revc_q1.py prep     cut the old Q1 and the copper that only served its pads
    python3 tools/revc_q1.py place    place the SOIC-8, move R17 (DNP) and C35, lay the power copper,
                                      the gate track and the two zones (PI_5V drain side, +5V source side)
    python3 tools/revc_q1.py route    maze-route what was cut through (LED_A, PI_SDA to TP9, C35 GND)
    python3 tools/revc_q1.py fill     refill every zone
    python3 tools/revc_q1.py tps      add TP37-TP40 (GATE, VCAP, +5V, GND) below the Pi, with silkscreen labels
    python3 tools/revc_q1.py route_tp route them (then fill again)

Why: on Rev B board 1 the DFN conducted through its body diode (gate 1.3 V above source,
0.46 V lost), and its source and gate pads cannot be seen or probed. Same pinout:
1-3 source (+5V), 4 gate, 5-8 drain (PI_5V).
"""
import math
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import maze  # noqa: E402
from revc_board import PCB, V, cut, load_fp, mm, padpos, tomm  # noqa: E402

F, I2, B = pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu
Q1_AT, Q1_ROT = (160.3, 88.4), 90
R17_AT, C35_AT = (159.5, 83.15), (158.2, 93.65)
# new zone outlines (F.Cu): drain side above the gate track, source side below it plus U19
ZONE_PI5V = [(157.75, 84.7), (162.85, 84.7), (162.85, 88.1), (157.75, 88.1)]
ZONE_P5 = [(152.8, 85.9), (157.5, 85.9), (157.5, 88.75), (161.7, 88.75), (161.7, 92.0), (152.8, 92.0)]

N5, NPI, NG, NLED = '+5V', 'PI_5V', '/Pi/Q1_GATE', '/Housekeeping MCU/LED_A'
NSDA, N33 = 'PI_SDA', 'PI3.3'


def pt(v):
    return (round(pcbnew.ToMM(v.x), 2), round(pcbnew.ToMM(v.y), 2))


def near(a, b, tol=0.02):
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


# copper to cut: (net, layer or 'via', (x1, y1), (x2, y2) or None)
CUT = [
    # PI_5V: drain-pad copper of the DFN, its In2 via, U19 cathode stub
    *[(NPI, F, a, c) for a, c in [
        ((161.98, 86.6), (161.98, 87.35)), ((159.27, 88.1), (159.27, 88.75)), ((160.02, 87.35), (159.27, 88.1)),
        ((161.0, 87.65), (161.02, 87.65)), ((161.32, 86.6), (161.32, 87.35)), ((159.07, 88.95), (159.27, 88.75)),
        ((161.32, 87.35), (161.98, 87.35)), ((161.98, 85.85), (161.98, 85.72)), ((161.98, 86.6), (161.98, 85.85)),
        ((161.02, 87.65), (161.32, 87.35)), ((161.32, 86.6), (160.67, 86.6)), ((160.67, 86.6), (160.02, 86.6)),
        ((160.02, 86.6), (160.02, 87.35)), ((156.14, 88.95), (159.07, 88.95))]],
    (NPI, 'via', (161.98, 85.72), None),
    *[(NPI, I2, a, c) for a, c in [((161.89, 85.63), (161.98, 85.72)), ((161.98, 85.72), (161.98, 85.77)),
                                    ((161.98, 85.77), (164.14, 87.93)), ((159.6, 94.24), (155.04, 89.69))]],
    # +5V: the source via under the DFN and the thin links around it (the zones carry +5V here)
    (N5, 'via', (159.91, 89.29), None),
    # LED_A: via and vertical run through the new drain pads
    (NLED, 'via', (158.79, 86.33), None),
    (NLED, F, (158.79, 86.33), (158.79, 78.32)),
    (NLED, I2, (161.56, 89.1), (158.79, 86.33)),
    # PI_SDA: the chain via -> R17 -> TP9 (R17 moves)
    *[(NSDA, F, a, c) for a, c in [
        ((163.13, 85.93), (163.13, 90.1)), ((163.13, 90.1), (162.47, 90.77)), ((162.47, 90.77), (161.63, 90.77)),
        ((160.9, 91.5), (161.63, 90.77)), ((160.9, 92.8), (160.9, 91.5)), ((165.19, 97.09), (160.9, 92.8))]],
    (NSDA, I2, (138.24, 84.09), (163.13, 84.09)),             # split at the new R17 via
    # PI3.3: R17's old feed, and C35's (C35 moves)
    (N33, F, (161.63, 92.42), (165.23, 88.81)), (N33, F, (165.23, 88.81), (165.23, 86.63)),
    (N33, F, (158.73, 95.2), (158.73, 93.41)),
    # GND: C35's old link to C29
    ('GND', F, (161.27, 94.68), (158.73, 92.14)), ('GND', F, (158.73, 92.14), (158.73, 91.86)),
]


def prep():
    b = pcbnew.LoadBoard(PCB)
    uu, found = set(), [False] * len(CUT)
    for t in b.GetTracks():
        n = t.GetNetname()
        if t.Type() == pcbnew.PCB_VIA_T:
            for i, (net, lay, a, _) in enumerate(CUT):
                if lay == 'via' and n == net and near(pt(t.GetPosition()), a):
                    uu.add(t.m_Uuid.AsString())
                    found[i] = True
            continue
        s, e = pt(t.GetStart()), pt(t.GetEnd())
        for i, (net, lay, a, c) in enumerate(CUT):
            if lay != 'via' and n == net and t.GetLayer() == lay and \
                    ((near(s, a) and near(e, c)) or (near(s, c) and near(e, a))):
                uu.add(t.m_Uuid.AsString())
                found[i] = True
        # every Q1_GATE item, and the thin +5V links (<= 0.16 mm) between x 155.5 and 161.5 around Q1
        if n == NG:
            uu.add(t.m_Uuid.AsString())
        if n == N5 and pcbnew.ToMM(t.GetWidth()) <= 0.16 and t.GetLayer() in (F, I2) and \
                all(155.5 <= x <= 161.5 and 86.5 <= y <= 89.5 for x, y in (s, e)):
            uu.add(t.m_Uuid.AsString())
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == NG:
            uu.add(t.m_Uuid.AsString())
    missing = [CUT[i] for i, f in enumerate(found) if not f]
    if missing:
        raise SystemExit(f'not found: {missing}')
    print('cut', cut(uu, refs=('Q1',)), 'blocks')


def place():
    import build_pcb
    comps, pinnet = build_pcb.load_netlist()
    b = pcbnew.LoadBoard(PCB)
    net = b.FindNet

    c = comps['Q1']
    fp = load_fp(c['footprint'])
    fp.SetReference('Q1')
    fp.SetValue(c['value'])
    for k, v in c['fields'].items():
        if k in ('Footprint', 'Reference', 'Value'):
            continue
        if k == 'Datasheet':
            fp.GetField(pcbnew.FIELD_T_DATASHEET).SetText(v)
        elif k == 'Description':
            fp.GetField(pcbnew.FIELD_T_DESCRIPTION).SetText(v)
        else:
            fld = pcbnew.PCB_FIELD(fp, pcbnew.FIELD_T_USER, k)
            fld.SetText(v)
            fld.SetVisible(False)
            fld.SetLayer(pcbnew.F_Fab)
            fp.Add(fld)
    fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
    fp.Reference().SetTextThickness(mm(0.12))
    b.Add(fp)
    fp.SetPosition(V(*Q1_AT))
    fp.SetOrientationDegrees(Q1_ROT)
    fp.SetPath(pcbnew.KIID_PATH(c['path']))
    fp.SetSheetname(c['sheet'].strip('/').split('/')[-1] or 'Root')
    fp.SetSheetfile(c['props'].get('Sheetfile', ''))
    for p in fp.Pads():
        p.SetNet(net(pinnet[('Q1', p.GetNumber())]))
    P = {n: padpos(fp, n) for n in '12345678'}
    print('Q1 pads', P)
    # drain row on top, gate bottom right
    assert all(P[n][1] < Q1_AT[1] for n in '5678') and P['4'][0] > Q1_AT[0] and P['4'][1] > Q1_AT[1], P
    # reference text: left of the body, out of the pads
    fp.Reference().SetPosition(V(Q1_AT[0], Q1_AT[1]))

    for ref, at in (('R17', R17_AT), ('C35', C35_AT)):
        f = b.FindFootprintByReference(ref)
        f.SetPosition(V(*at))
        print(ref, {p.GetNumber(): (padpos(f, p.GetNumber()), p.GetNetname()) for p in f.Pads()})

    def trk(pts, netname, w, layer=F):
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            s = pcbnew.PCB_TRACK(b)
            s.SetStart(V(x1, y1))
            s.SetEnd(V(x2, y2))
            s.SetWidth(mm(w))
            s.SetLayer(layer)
            s.SetNet(net(netname))
            b.Add(s)

    def via(x, y, netname, size, drill):
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(V(x, y))
        v.SetWidth(mm(size))
        v.SetDrill(mm(drill))
        v.SetNet(net(netname))
        b.Add(v)

    xs = [P[n][0] for n in '8765']                       # drain pads, left to right
    yd = P['5'][1] + 0.625                                # bus over the inner ends of the drain pads
    trk([(xs[0], yd), (xs[-1], yd)], NPI, 0.8)
    dv = [(round(xs[0] + 0.635, 3), 87.6), (Q1_AT[0], 87.6), (round(xs[-1] - 0.635, 3), 87.6)]
    for x, y in dv:
        trk([(x, yd), (x, y)], NPI, 0.8)
        via(x, y, NPI, 0.8, 0.4)
    # In2: the drain vias to J2 pins 2/4 (existing run from 164.14, 87.93) and to the In2 PI_5V trunk
    trk([dv[0], dv[-1]], NPI, 0.6, I2)
    trk([dv[-1], (dv[-1][0] + 0.33, 87.93), (164.14, 87.93)], NPI, 0.6, I2)
    trk([(161.89, 85.63), (dv[-1][0], 85.95), dv[-1]], NPI, 0.6, I2)

    xsrc = [P[n][0] for n in '123']                       # source pads, left to right
    ys = P['1'][1] - 0.625
    trk([(xsrc[0], ys), (xsrc[-1], ys)], N5, 0.8)
    for x in xsrc:
        trk([(x, ys), (x, 89.2)], N5, 0.6)
        via(x, 89.2, N5, 0.6, 0.3)

    # gate: U19 pin 5 straight under the body to pin 4
    u = b.FindFootprintByReference('U19')
    g5, k4 = padpos(u, '5'), padpos(u, '4')
    trk([g5, (157.3, g5[1]), (157.7, 88.4), (161.6, 88.4), (P['4'][0], 89.0), P['4']], NG, 0.25)
    # U19 cathode (pin 4) to the In2 PI_5V diagonal, which is split at the new via
    cv = (155.9, 90.55)
    trk([k4, cv], NPI, 0.3)
    via(*cv, NPI, 0.6, 0.3)
    trk([(159.6, 94.24), cv, (155.04, 89.69)], NPI, 0.6, I2)

    # R17 (DNP pull-up): PI3.3 to R18's PI3.3 pad, PI_SDA down to a via on the In2 PI_SDA run (split there)
    r17 = b.FindFootprintByReference('R17')
    r18 = b.FindFootprintByReference('R18')
    p33 = next(p for p in r17.Pads() if p.GetNetname() == N33)
    psda = next(p for p in r17.Pads() if p.GetNetname() == NSDA)
    q33 = next(p for p in r18.Pads() if p.GetNetname() == N33)
    a33, asda, b33 = pt(p33.GetPosition()), pt(psda.GetPosition()), pt(q33.GetPosition())
    trk([a33, (b33[0], a33[1]), b33], N33, 0.3)
    sv = (158.5, 84.09)
    trk([asda, (sv[0], asda[1]), sv], NSDA, 0.2)
    via(*sv, NSDA, 0.5, 0.25)
    trk([(138.24, 84.09), sv, (163.13, 84.09)], NSDA, 0.2, I2)
    # C35: PI3.3 pad back to the PI3.3 run at (158.73, 95.2)
    c35 = b.FindFootprintByReference('C35')
    c33 = pt(next(p for p in c35.Pads() if p.GetNetname() == N33).GetPosition())
    trk([(158.73, 95.2), (c33[0], 95.2 - (158.73 - c33[0])), c33], N33, 0.3)

    # zones: reshape the +5V F.Cu zone, add a PI_5V one with the same settings
    z5 = next(z for z in b.Zones() if z.GetNetname() == N5 and z.GetLayer() == F and not z.GetIsRuleArea())
    zp = pcbnew.ZONE(b)
    zp.SetLayer(F)
    zp.SetNet(net(NPI))
    zp.SetAssignedPriority(z5.GetAssignedPriority())
    zp.SetPadConnection(z5.GetPadConnection())
    zp.SetMinThickness(z5.GetMinThickness())
    zp.SetLocalClearance(z5.GetLocalClearance())
    zp.SetThermalReliefGap(z5.GetThermalReliefGap())
    zp.SetThermalReliefSpokeWidth(z5.GetThermalReliefSpokeWidth())
    zp.SetIslandRemovalMode(z5.GetIslandRemovalMode())
    for z, poly in ((z5, ZONE_P5), (zp, ZONE_PI5V)):
        o = z.Outline()
        o.RemoveAllContours()
        o.NewOutline()
        for x, y in poly:
            o.Append(mm(x), mm(y))
    b.Add(zp)
    pcbnew.SaveBoard(PCB, b)
    print('placed')


# ---------------------------------------------------------------- routing
SIG = dict(width=0.2, via=(0.5, 0.25), clearance=0.15)
P33 = dict(width=0.3, via=(0.6, 0.3), clearance=0.15)
ROUTES = [
    # name, net, (start xy, layers), (goal xy, layers) | ('net', exclude centre, radius), opts
    ('led_a', NLED, ((161.56, 89.1), [I2]), ((158.79, 78.32), [F]), SIG),
    ('sda_tp9', NSDA, ('TP9', '1'), ((163.13, 85.93), [F, I2, B]), SIG),
    ('c35_gnd', 'GND', ('C35', 'GND'), ('net', C35_AT, 0.8), P33),
]


def keepouts(b):
    """Track keep-outs over the two new zones (the maze router ignores zones), in memory only."""
    for poly in (ZONE_PI5V, ZONE_P5):
        z = pcbnew.ZONE(b)
        z.SetIsRuleArea(True)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowVias(True)
        z.SetLayer(F)
        o = z.Outline()
        o.NewOutline()
        for x, y in poly:
            o.Append(mm(x), mm(y))
        b.Add(z)


def endpoint(b, spec):
    if isinstance(spec[0], str):
        ref, k = spec
        f = b.FindFootprintByReference(ref)
        p = next(p for p in f.Pads() if p.GetNumber() == k or p.GetNetname() == k)
        xy = pt(p.GetPosition())
        return xy, [l for l in (F, I2, B) if p.IsOnLayer(l)], xy
    return spec[0], spec[1], (spec[0] if len(spec[1]) == 3 else None)


def route(name):
    _, net, s, g, opt = next(r for r in ROUTES if r[0] == name)
    b = pcbnew.LoadBoard(PCB)
    keepouts(b)
    start, sl, sanchor = endpoint(b, s)
    edge = b.GetBoardEdgesBoundingBox()
    box = (pcbnew.ToMM(edge.GetLeft()), pcbnew.ToMM(edge.GetTop()), pcbnew.ToMM(edge.GetRight()), pcbnew.ToMM(edge.GetBottom()))
    kw = dict(width=opt['width'], clearance=opt['clearance'], via=opt['via'], board_box=box, via_cost=40)
    goal, gl = None, None
    if g[0] == 'net':
        from revc_route import net_points
        goals = [q for q in net_points(b, net, g[1], g[2], None) if math.dist(q[0], start) < 20]
        goals.sort(key=lambda q: math.dist(q[0], start))
        res = None
        for margin in (3.0, 6.0, 10.0):
            res = maze.route(b, net, start, goals[0][0], sl, goals[0][1], margin=margin, extra_goals=goals[:40], **kw)
            if res:
                break
    else:
        goal, gl, _ = endpoint(b, g)
        res = None
        for margin in (3.0, 6.0, 10.0):
            res = maze.route(b, net, start, goal, sl, gl, margin=margin, **kw)
            if res:
                break
    if not res:
        print(f'FAIL {name}')
        return 1
    from revc_route import smooth
    res = smooth(b, net, res, opt)
    b2 = pcbnew.LoadBoard(PCB)                            # commit on a board without the keep-outs
    maze.commit(b2, net, res, width=opt['width'], via=opt['via'], start=sanchor or start, goal=goal,
                start_layers=sl, goal_layers=gl)
    pcbnew.SaveBoard(PCB, b2)
    runs, vias = res
    print(f'OK {name}: {[(pcbnew.LayerName(l), len(p)) for l, p in runs]}, {len(vias)} vias')
    return 0


# a 2 x 2 block between the 4 mm GND stitching grid (vias at x 144/148/152, y 96/100/104)
TPS = {'TP37': ((150.0, 98.0), 'GATE'), 'TP38': ((146.0, 98.0), 'VCAP'), 'TP39': ((150.0, 102.0), '5V'),
       'TP40': ((146.0, 102.0), 'GND')}
TP_ROUTES = [
    ('tp_gate', NG, ('TP37', '1'), ('net', TPS['TP37'][0], 1.0), SIG),
    ('tp_vcap', '/Pi/LM_VCAP', ('TP38', '1'), ('net', TPS['TP38'][0], 1.0), SIG),
    ('tp_5v', N5, ('TP39', '1'), ('net', TPS['TP39'][0], 1.0), P33),
    ('tp_gnd', 'GND', ('TP40', '1'), ('net', TPS['TP40'][0], 1.0), P33),
]
ROUTES += TP_ROUTES


def tps():
    import build_pcb
    comps, pinnet = build_pcb.load_netlist()
    b = pcbnew.LoadBoard(PCB)
    for ref, ((x, y), label) in TPS.items():
        c = comps[ref]
        fp = load_fp(c['footprint'])
        fp.SetReference(ref)
        fp.SetValue(c['value'])
        fp.Reference().SetVisible(False)
        if c['fields'].get('Description'):
            fp.GetField(pcbnew.FIELD_T_DESCRIPTION).SetText(c['fields']['Description'])
        b.Add(fp)
        fp.SetPosition(V(x, y))
        fp.SetPath(pcbnew.KIID_PATH(c['path']))
        fp.SetSheetname(c['sheet'].strip('/').split('/')[-1] or 'Root')
        fp.SetSheetfile(c['props'].get('Sheetfile', ''))
        fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_BOM)
        for p in fp.Pads():
            p.SetNet(b.FindNet(pinnet[(ref, p.GetNumber())]))
        t = pcbnew.PCB_TEXT(b)
        t.SetText(label)
        t.SetLayer(pcbnew.F_SilkS)
        t.SetTextSize(pcbnew.VECTOR2I(mm(0.6), mm(0.6)))
        t.SetTextThickness(mm(0.1))
        t.SetPosition(V(x, y + 1.8))
        b.Add(t)
    pcbnew.SaveBoard(PCB, b)
    print('test points placed')


def fill():
    b = pcbnew.LoadBoard(PCB)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)
    print('filled')


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'prep':
        prep()
    elif cmd == 'place':
        place()
    elif cmd == 'route':
        if len(sys.argv) > 2:
            sys.exit(route(sys.argv[2]))
        import subprocess
        bad = 0
        for r in ROUTES[:3]:
            out = subprocess.run([sys.executable, __file__, 'route', r[0]], capture_output=True, text=True)
            print((out.stdout.strip().splitlines() or [f'{r[0]}: {out.stderr[-300:]}'])[-1])
            bad += out.returncode != 0
        sys.exit(bad)
    elif cmd == 'tps':
        tps()
    elif cmd == 'route_tp':
        import subprocess
        bad = 0
        for r in TP_ROUTES:
            out = subprocess.run([sys.executable, __file__, 'route', r[0]], capture_output=True, text=True)
            print((out.stdout.strip().splitlines() or [f'{r[0]}: {out.stderr[-300:]}'])[-1])
            bad += out.returncode != 0
        sys.exit(bad)
    elif cmd == 'fill':
        fill()
