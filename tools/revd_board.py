"""Rev D: dual 24 V feed, added to the finished Rev C board in place.

    python3 tools/revd_board.py cut      remove J10, its labels and the copper that has to move
    python3 tools/revd_board.py place    new parts, moved C46/TP1, 24 V copper, silkscreen; cut clashing GND vias
    python3 tools/revd_board.py route    maze-route the LED, sense and FEED_SENSE nets (one process each)
    python3 tools/revd_board.py fill     refill every zone

J10 grows to 3 pins (A+, GND, B+) downwards. C46 moves next to J23, and the feed diodes D17/D18 take its
place, cathodes on a +24V_RAW pour that runs into F2. The chain trace from J4 changes to B.Cu under J10
(PI_SDA has B.Cu further down, under J9), which leaves F.Cu there to the two feeds.
On Windows-only library installs set KICAD_SYMBOLS / KICAD_FOOTPRINTS (see README).
"""
import math
import os
import subprocess
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import maze  # noqa: E402
from revc_board import PCB, V, cut, load_fp, mm, node  # noqa: E402

F, I2, B = pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu
PLACE = {  # ref: (x, y, rotation)
    'J10': (35.445, 106.0, 270), 'F3': (43.4, 108.5, 90), 'F4': (43.4, 114.2, 90),
    'D17': (34.3, 97.0, 270), 'D18': (41.4, 97.0, 270),
    'R73': (47.9, 101.0, 0), 'R71': (47.9, 102.6, 0), 'R70': (47.9, 104.2, 0),
    'R74': (52.9, 100.5, 0), 'D20': (52.9, 102.1, 180), 'D19': (52.9, 103.7, 180), 'R72': (52.9, 105.3, 0),
    'C176': (112.0, 66.2, 0),
}
MOVE = {'C46': (62.0, 38.0, 0), 'TP1': (46.5, 98.6, 0)}
RAW, A, AF, BB, BF = '+24V_RAW', '/Power/FEED_A', '/Power/FEED_A_F', '/Power/FEED_B', '/Power/FEED_B_F'
TRACKS = [  # net, layer, width, points
    (A, F, 1.5, [(35.445, 106.0), (38.2, 106.0)]),
    (A, F, 1.2, [(38.2, 106.0), (42.1, 109.9), (43.4, 109.9)]),
    (AF, F, 1.0, [(43.4, 107.1), (43.4, 104.6), (42.2, 103.4), (36.2, 103.4), (34.3, 101.5), (34.3, 100.4)]),
    (BB, F, 1.5, [(35.445, 116.16), (42.84, 116.16), (43.4, 115.6)]),
    (BF, F, 1.0, [(43.4, 112.8), (45.2, 111.0), (45.2, 102.2), (43.4, 100.4), (41.4, 100.4)]),
    (RAW, B, 1.5, [(37.85, 92.8), (37.85, 121.4)]),
    (RAW, F, 1.0, [(37.85, 119.4), (37.85, 121.4), (39.14, 122.69), (39.14, 143.36)]),
    (RAW, F, 1.0, [(46.5, 95.4), (46.5, 98.6)]),
    # sense and LED feeds: vias beside the 0603 pads, never in them
    (BF, F, 0.25, [(45.2, 103.0), (47.125, 101.0)]), (BF, F, 0.25, [(45.2, 104.0), (46.6, 102.6), (47.125, 102.6)]),
    (AF, F, 0.25, [(43.4, 104.7), (44.1, 104.7)]), (AF, F, 0.25, [(46.3, 104.95), (47.125, 104.2)]),
    (AF, B, 0.25, [(44.1, 104.7), (46.3, 104.95), (47.1, 104.15), (50.15, 104.15), (51.2, 105.2)]),
    (AF, F, 0.25, [(51.2, 105.2), (52.125, 105.3)]),
    ('FEED_SENSE', F, 0.25, [(48.675, 101.0), (50.4, 101.0), (51.4, 100.5), (52.125, 100.5)]),
    ('FEED_SENSE', B, 0.25, [(50.4, 101.0), (54.6, 105.2)]), ('FEED_SENSE', F, 0.25, [(54.6, 105.2), (53.675, 105.3)]),
    ('+24V', F, 1.0, [(48.5, 34.0), (52.5, 38.0), (57.8, 38.0)]),
]
VIAS = [(37.85, 92.8), (37.85, 94.0), (37.85, 95.2), (37.85, 119.4), (37.85, 120.4), (37.85, 121.4)]
SMALL_VIAS = [(AF, 44.1, 104.7), (AF, 46.3, 104.95), (AF, 51.2, 105.2), ('FEED_SENSE', 50.4, 101.0),
              ('FEED_SENSE', 54.6, 105.2)]
RAW_POUR = [(31.0, 91.4), (45.2, 91.4), (45.2, 94.2), (47.6, 94.2), (47.6, 96.6), (31.0, 96.6)]
TEXT = [  # text, x, y, size, rotation, bottom
    ('A+', 41.75, 106.0, 0.8, 90, False), ('GND', 41.75, 111.08, 0.8, 90, False), ('B+', 41.75, 116.16, 0.8, 90, False),
    ('A', 55.0, 103.7, 0.8, 0, False), ('B', 55.0, 102.1, 0.8, 0, False),
    ('J10 24V IN', 39.4, 102.4, 0.9, 0, True), ('1 A+ 24V', 40.1, 106.0, 0.75, 0, True),
    ('2 GND', 39.4, 111.08, 0.75, 0, True), ('3 B+ 24V', 40.1, 116.16, 0.75, 0, True),
]
REF_AT = {'J10': (32.3, 119.0), 'F3': (45.0, 106.0), 'F4': (44.6, 118.0), 'D17': (34.3, 91.2), 'D18': (41.4, 91.2)}
SIG = dict(width=0.25, via=(0.5, 0.25), clearance=0.3)
LONG = dict(width=0.2, via=(0.5, 0.25), clearance=0.15, layers=[F, B])
ROUTES = [  # name, net, start, goal ((ref, pad) or an existing via), options
    ('led_a', '/Power/LEDA_FEED_A', ('R70', '2'), ('D19', '2'), SIG),
    ('led_b', '/Power/LEDA_FEED_B', ('R71', '2'), ('D20', '2'), SIG),
    ('s_c176', 'FEED_SENSE', ('C176', '1'), ('TP18', '1'), dict(LONG, layers=[F])),
    ('s_long', 'FEED_SENSE', (50.4, 101.0, 'via'), ('C176', '1'), LONG),
]


def do_cut():
    b = pcbnew.LoadBoard(PCB)
    kill = []
    for t in b.GetTracks():
        n, a, e = t.GetNetname(), node(t.GetStart()), node(t.GetEnd())
        via = t.Type() == pcbnew.PCB_VIA_T
        if n == RAW and not via and t.GetLayer() == F and max(a[0], e[0]) < 47 and 95 < min(a[1], e[1]) and max(a[1], e[1]) < 144:
            kill.append(t)
        if n == '+24V' and not via and t.GetLayer() == F and any(math.dist(q, w) < 0.03 for q in (a, e) for w in ((33.09, 95.79), (33.09, 85.41))):
            kill.append(t)
        # C46's old GND tail
        if n == 'GND' and not via and t.GetLayer() == F and any(math.dist(q, w) < 0.03 for q in (a, e)
                                                               for w in ((40.32, 90.1), (42.7, 92.48))):
            kill.append(t)
    for t in kill:
        print('cut', t.GetNetname(), node(t.GetStart()), node(t.GetEnd()))
    ids = [t.m_Uuid.AsString() for t in kill]
    texts = {'24V IN  + / -', '1 +24V', '2 GND -', 'J10 24V IN'}
    tids = [d.m_Uuid.AsString() for d in b.GetDrawings() if d.GetClass() == 'PCB_TEXT' and d.GetText() in texts
            and d.GetPosition().x < mm(60)]
    print(cut(ids, refs=('J10',)), 'blocks', len(tids), 'texts')
    from revc_board import blocks
    s = open(PCB).read()
    for st, e, body in reversed(blocks(s, 'gr_text')):
        if any(f'"{i}"' in body for i in tids):
            s = s[:st] + s[e:]
    s = s.replace('USB CONSOLE SERVER  rev C', 'USB CONSOLE SERVER  rev D').replace('\t\t(rev "C")', '\t\t(rev "D")')
    open(PCB, 'w').write(s)


def place():
    import build_pcb
    comps, pinnet = build_pcb.load_netlist()
    b = pcbnew.LoadBoard(PCB)

    def net(name):
        n = b.FindNet(name)
        if n is None:
            n = pcbnew.NETINFO_ITEM(b, name)
            b.Add(n)
        return n
    have = {f.GetReference() for f in b.GetFootprints()}
    new = sorted(set(comps) - have)
    if set(new) != set(PLACE):
        sys.exit(f'unexpected new parts: {set(new) ^ set(PLACE)}')
    for ref in new:
        c, (x, y, rot) = comps[ref], PLACE[ref]
        fp = load_fp(c['footprint'])
        fp.SetReference(ref)
        fp.SetValue(c['value'])
        for k, v in c['fields'].items():
            if k in ('Footprint', 'Reference', 'Value'):
                continue
            if k in ('Datasheet', 'Description'):
                fp.GetField(pcbnew.FIELD_T_DATASHEET if k == 'Datasheet' else pcbnew.FIELD_T_DESCRIPTION).SetText(v)
                continue
            fld = pcbnew.PCB_FIELD(fp, pcbnew.FIELD_T_USER, k)
            fld.SetText(v)
            fld.SetVisible(False)
            fld.SetLayer(pcbnew.F_Fab)
            fp.Add(fld)
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
        fp.Reference().SetTextThickness(mm(0.12))
        b.Add(fp)
        fp.SetPosition(V(x, y))
        fp.SetOrientationDegrees(rot)
        if ref in REF_AT:
            fp.Reference().SetPosition(V(*REF_AT[ref]))
            fp.Reference().SetTextAngleDegrees(0)
        elif ref != 'C176':
            fp.Reference().SetLayer(pcbnew.F_Fab)      # packed 0603s: no room for the reference on silk
    for ref, (x, y, rot) in MOVE.items():
        b.FindFootprintByReference(ref).SetPosition(V(x, y))
        b.FindFootprintByReference(ref).SetOrientationDegrees(rot)
    for f in b.GetFootprints():
        c = comps.get(f.GetReference())
        if not c:
            continue
        f.SetPath(pcbnew.KIID_PATH(c['path']))
        f.SetSheetname(c['sheet'].strip('/').split('/')[-1] or 'Root')
        f.SetSheetfile(c['props'].get('Sheetfile', ''))
        for p in f.Pads():
            n = pinnet.get((f.GetReference(), p.GetNumber()))
            if n is not None and n != p.GetNetname():
                p.SetNet(net(n))
    for t in b.GetTracks():
        if t.GetNetname() == '/Housekeeping MCU/MCU_PA7':
            t.SetNet(net('FEED_SENSE'))
    mine = set()
    for name, layer, w, pts in TRACKS:
        for p, q in zip(pts, pts[1:]):
            s = pcbnew.PCB_TRACK(b)
            s.SetStart(V(*p))
            s.SetEnd(V(*q))
            s.SetWidth(mm(w))
            s.SetLayer(layer)
            s.SetNet(net(name))
            b.Add(s)
    for name, x, y, dia in [(RAW, x, y, 0.8) for x, y in VIAS] + [(*v, 0.5) for v in SMALL_VIAS]:
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(V(x, y))
        v.SetWidth(mm(dia))
        v.SetDrill(mm(dia / 2))
        v.SetNet(net(name))
        b.Add(v)
        mine.add(v.m_Uuid.AsString())
    z = pcbnew.ZONE(b)
    z.SetLayer(F)
    z.SetNet(net(RAW))
    z.SetAssignedPriority(8)
    z.SetLocalClearance(mm(0.3))
    z.SetMinThickness(mm(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    z.SetZoneName('RAW_FEED')
    ol = z.Outline()
    ol.NewOutline()
    for p in RAW_POUR:
        ol.Append(V(*p))
    b.Add(z)
    for text, x, y, size, rot, back in TEXT:
        t = pcbnew.PCB_TEXT(b)
        t.SetText(text)
        t.SetLayer(pcbnew.B_SilkS if back else pcbnew.F_SilkS)
        t.SetMirrored(back)
        t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
        t.SetTextThickness(mm(0.12 if size < 0.9 else 0.15))
        t.SetTextAngleDegrees(rot)
        t.SetPosition(V(x, y))
        b.Add(t)
    # GND stitching vias under the new pads and tracks
    shapes = [(p.GetNetname(), l, p.GetEffectiveShape(l)) for r in list(PLACE) + list(MOVE)
              for p in b.FindFootprintByReference(r).Pads() for l in (F, B) if p.IsOnLayer(l)]
    for name, layer, w, pts in TRACKS:
        for p, q in zip(pts, pts[1:]):
            shapes.append((name, layer, pcbnew.SHAPE_SEGMENT(V(*p), V(*q), mm(w))))
    kill = []
    for t in b.GetTracks():
        if t.Type() != pcbnew.PCB_VIA_T or t.m_Uuid.AsString() in mine:
            continue
        x, y = node(t.GetPosition())
        if not ((30 < x < 56 and 90 < y < 124) or (45 < x < 72 and 30 < y < 46) or (109 < x < 115 and 64 < y < 68)):
            continue
        r = t.GetWidth(F) // 2 + mm(0.31)
        if t.GetNetname() == 'GND' or t.GetNetname() in (AF, BF, A, BB, RAW):
            if any((n != 'GND') and s.Collide(t.GetPosition(), r) for n, _, s in shapes):
                kill.append(t.m_Uuid.AsString())
                print('via cut', (x, y))
    pcbnew.SaveBoard(PCB, b)
    print('placed', new, 'cut', cut(kill))


def point(b, spec):
    if isinstance(spec[0], str):
        p = next(p for p in b.FindFootprintByReference(spec[0]).Pads() if p.GetNumber() == spec[1])
        return node(p.GetPosition()), [l for l in maze.LAYERS if p.IsOnLayer(l)]
    return spec[:2], list(maze.LAYERS)


def route(name):
    from revc_route import smooth
    _, net, s, g, opt = next(r for r in ROUTES if r[0] == name)
    maze.LAYERS = opt.get('layers', [F, I2, B])
    b = pcbnew.LoadBoard(PCB)
    (start, sl), (goal, gl) = point(b, s), point(b, g)
    for margin in (3.0, 8.0, 15.0):
        res = maze.route(b, net, start, goal, sl, gl, margin=margin, board_box=(30, 30, 180, 185), via_cost=40,
                         width=opt['width'], clearance=opt['clearance'], via=opt['via'])
        if res:
            break
    if not res:
        print('FAIL', name)
        return 1
    res = smooth(b, net, res, opt)
    maze.commit(b, net, res, width=opt['width'], via=opt['via'], start=start, goal=goal, start_layers=sl, goal_layers=gl)
    pcbnew.SaveBoard(PCB, b)
    print('OK', name, [(pcbnew.LayerName(l), len(p)) for l, p in res[0]], len(res[1]), 'vias')
    return 0


def fill():
    b = pcbnew.LoadBoard(PCB)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)
    print('filled')


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'route' and len(sys.argv) == 2:
        for r in ROUTES:                          # one after the other: each one edits the board file
            o = subprocess.run([sys.executable, __file__, 'route', r[0]], capture_output=True, text=True)
            print((o.stdout.strip().splitlines() or [r[0] + ': ' + o.stderr[-300:]])[-1], flush=True)
    elif cmd == 'route':
        sys.exit(route(sys.argv[2]))
    else:
        {'cut': do_cut, 'place': place, 'fill': fill}[cmd]()
