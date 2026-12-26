"""Rev C: I2C expansion headers, a Qwiic socket and a 24 V fan header, added to the board in place.

    python3 tools/revc_io.py place     add J20-J23 from the schematic, with silkscreen pin labels
    python3 tools/revc_io.py route     maze-route their signals (each route in its own process)
    python3 tools/revc_io.py fill      refill every zone
    python3 tools/revc_io.py silk      label every pin of the edge connectors on the bottom silkscreen

J20 (I2C, GND-3V3-SCL-SDA) sits beside the RJ45 block at the front left, for a 4-pin OLED.
J21 (same pinout) and J22 (Qwiic: GND-3V3-SDA-SCL) sit in the right-edge strip below J19,
outside the Pi, next to the SDA/SCL runs from J2 to the link connector J8. J23 (JST XH, GND - +24V)
sits on the top edge at the left. Positions keep every pin between the 4 mm GND stitching vias.
Through-hole GND and +3.3V pins join the In1 GND and In2 +3.3V planes through the fill; the
routes below carry SDA/SCL, the fan's +24V and the Qwiic socket's surface-mount pins.
"""
import math
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import maze  # noqa: E402
from revc_board import PCB, V, load_fp, mm  # noqa: E402

F, I2, B = pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu
PLACE = {   # ref: (x, y, rotation), KiCad mm
    'J20': (38.0, 160.5, 0),
    'J21': (174.0, 110.2, 0),
    'J22': (172.5, 104.35, 270),      # opening faces into the board (-X): the next board sits past +X
    'J23': (46.0, 34.0, 0),
}
LABELS = {  # ref: [(text, dx, dy, size, rotation)] relative to pin 1, F.Silkscreen
    'J20': [('I2C', 0, 10.1, 0.9, 0), ('GND', 2.9, 0, 0.7, 0), ('3V3', 2.9, 2.54, 0.7, 0), ('SCL', 2.9, 5.08, 0.7, 0),
            ('SDA', 2.9, 7.62, 0.7, 0)],
    'J21': [('I2C', 3.3, 1.3, 0.9, 0), ('GND', -2.9, 0, 0.7, 0), ('3V3', -2.9, 2.54, 0.7, 0), ('SCL', -2.9, 5.08, 0.7, 0),
            ('SDA', -2.9, 7.62, 0.7, 0)],
    'J22': [('QWIIC', -6.2, 1.5, 0.8, 90)],
    'J23': [('FAN 24V', 1.25, 6.3, 0.9, 0), ('-', 0, 4.6, 1.0, 0), ('+', 2.5, 4.6, 1.0, 0)],
}
REF_AT = {'J20': (0, -2.4), 'J21': (3.3, 3.8), 'J22': (-6.2, -2.2), 'J23': (6.6, 0)}   # reference text, from pin 1

SIG = dict(width=0.2, via=(0.5, 0.25), clearance=0.15)
OUTER = dict(SIG, clearance=0.3, layers=[F, B])  # long runs stay off In2 (the +3.3V plane), 0.3 mm from J4/J9's 24 V
PWR = dict(width=0.3, via=(0.6, 0.3), clearance=0.15)
GNDF = dict(PWR, layers=[F])                     # to the nearest GND stitching via, on top only
P24 = dict(width=0.5, via=(0.8, 0.4), clearance=0.3, layers=[F, B])   # HV_24V netclass clearance
NEAR = dict(SIG, clearance=0.2, layers=[F, B])
ROUTES = [  # name, net, start (ref, pad), goal (ref, pad) or ('net', near xy, radius), opts
    ('j20_sda', 'PI_SDA', ('J20', '4'), ('J9', '2'), OUTER),
    ('j20_scl', 'PI_SCL', ('J20', '3'), ('J9', '3'), OUTER),
    # to the SDA/SCL runs at x 164.5-165.2 (J2 -> J8), not to J8 itself: a track past J8 pin 1 starves its GND spokes
    ('j21_sda', 'PI_SDA', ('J21', '4'), ('net', (164.8, 106.0), 9.0), NEAR),
    ('j21_scl', 'PI_SCL', ('J21', '3'), ('net', (164.8, 106.0), 9.0), NEAR),
    ('j22_sda', 'PI_SDA', ('J22', '3'), ('J21', '4'), SIG),
    ('j22_scl', 'PI_SCL', ('J22', '4'), ('J21', '3'), SIG),
    ('j22_3v3', '+3.3V', ('J22', '2'), ('J21', '2'), PWR),
    ('j22_gnd', 'GND', ('J22', '1'), ('net', (176.0, 104.0), 3.0), GNDF),
    ('j23_24v', '+24V', ('J23', '2'), ('net', (34.5, 62.0), 6.0), P24),
]


def pt(v):
    return (round(pcbnew.ToMM(v.x), 3), round(pcbnew.ToMM(v.y), 3))


def place():
    import build_pcb
    comps, pinnet = build_pcb.load_netlist()
    b = pcbnew.LoadBoard(PCB)
    have = {f.GetReference() for f in b.GetFootprints()}
    for ref, (x, y, rot) in PLACE.items():
        if ref in have:
            sys.exit(f'{ref} is already on the board')
        c = comps[ref]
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
        fp.SetPath(pcbnew.KIID_PATH(c['path']))
        fp.SetSheetname(c['sheet'].strip('/').split('/')[-1] or 'Root')
        fp.SetSheetfile(c['props'].get('Sheetfile', ''))
        for p in fp.Pads():
            n = pinnet.get((ref, p.GetNumber()))
            if n is None:
                sys.exit(f'{ref}.{p.GetNumber()} has no net in the schematic')
            p.SetNet(b.FindNet(n))
        p1 = pt(next(p for p in fp.Pads() if p.GetNumber() == '1').GetPosition())
        fp.Reference().SetPosition(V(p1[0] + REF_AT[ref][0], p1[1] + REF_AT[ref][1]))
        fp.Reference().SetTextAngleDegrees(0)
        for text, dx, dy, size, rot in LABELS[ref]:
            t = pcbnew.PCB_TEXT(b)
            t.SetText(text)
            t.SetTextAngleDegrees(rot)
            t.SetLayer(pcbnew.F_SilkS)
            t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
            t.SetTextThickness(mm(0.12 if size < 0.9 else 0.15))
            t.SetPosition(V(p1[0] + dx, p1[1] + dy))
            b.Add(t)
        print(ref, c['value'], {p.GetNumber(): (pt(p.GetPosition()), p.GetNetname()) for p in fp.Pads()})
    pcbnew.SaveBoard(PCB, b)
    print('placed')


def endpoint(b, spec):
    f = b.FindFootprintByReference(spec[0])
    p = next(p for p in f.Pads() if p.GetNumber() == spec[1])
    return pt(p.GetPosition()), [l for l in maze.LAYERS if p.IsOnLayer(l)]


def route(name):
    _, net, s, g, opt = next(r for r in ROUTES if r[0] == name)
    if 'layers' in opt:
        maze.LAYERS = opt['layers']               # this process routes one connection only
    b = pcbnew.LoadBoard(PCB)
    start, sl = endpoint(b, s)
    edge = b.GetBoardEdgesBoundingBox()
    box = (pcbnew.ToMM(edge.GetLeft()), pcbnew.ToMM(edge.GetTop()), pcbnew.ToMM(edge.GetRight()),
           pcbnew.ToMM(edge.GetBottom()))
    kw = dict(width=opt['width'], clearance=opt['clearance'], via=opt['via'], board_box=box, via_cost=40)
    res, goal, gl, extra = None, None, None, ()
    if g[0] == 'net':
        from revc_route import net_points
        extra = [q for q in net_points(b, net, g[1], g[2], None)
                 if math.dist(q[0], start) > 1.5 and set(q[1]) & set(maze.LAYERS)]   # not its own pad
        if not extra:
            print(f'FAIL {name}: no {net} copper near {g[1]}')
            return 1
        near = min(extra, key=lambda q: math.dist(q[0], start))
        tgt, tl = near
    else:
        goal, gl = endpoint(b, g)
        tgt, tl = goal, gl
    for margin in (3.0, 6.0, 12.0, 20.0):
        res = maze.route(b, net, start, tgt, sl, tl, margin=margin, extra_goals=extra, **kw)
        if res:
            break
    if not res:
        print(f'FAIL {name}')
        return 1
    from revc_route import smooth
    res = smooth(b, net, res, opt)
    maze.commit(b, net, res, width=opt['width'], via=opt['via'], start=start, goal=goal,
                start_layers=sl, goal_layers=gl)
    pcbnew.SaveBoard(PCB, b)
    runs, vias = res
    length = sum(math.dist(a, c) for _, p in runs for a, c in zip(p, p[1:]))
    print(f'OK {name}: {[(pcbnew.LayerName(l), len(p)) for l, p in runs]}, {len(vias)} vias, {length:.1f} mm')
    return 0


# bottom-silkscreen pin labels for the edge connectors: what each pin carries, seen from below
SHORT = {'+24V_RAW': '24V', 'PI_SDA': 'SDA', 'PI_SCL': 'SCL', 'RESET_REQ': 'RESET', 'GND': 'GND', 'ALERT': 'ALERT',
         '/Housekeeping MCU/SPARE1': 'SPARE1', '/Housekeeping MCU/SPARE2': 'SPARE2'}
EDGE = {  # ref: (heading, label offset in X from the pad: toward the board's inside)
    'J3': ('J3 24V CHAIN', -3.7), 'J4': ('J4 24V CHAIN', 3.7),
    'J8': ('J8 LINK', -3.7), 'J9': ('J9 LINK', 3.7),
    'J10': ('J10 24V IN', 4.6),
}


def silk():
    b = pcbnew.LoadBoard(PCB)
    for ref, (head, dx) in EDGE.items():
        f = b.FindFootprintByReference(ref)
        pads = sorted(f.Pads(), key=lambda p: p.GetPosition().y)
        for p in pads:
            x, y = pt(p.GetPosition())
            name = SHORT.get(p.GetNetname(), p.GetNetname().split('/')[-1])
            if ref == 'J10':
                name = {'24V': '+24V', 'GND': 'GND -'}[name]
            gap = p.GetSize().x / 2e6 + 0.5                  # clear of the pad ring
            label(b, f'{p.GetNumber()} {name}', x + (gap if dx > 0 else -gap), y, 0.75, edge=dx)
        x0, y0 = pt(pads[0].GetPosition())
        label(b, head, x0, y0 - (3.6 if ref == 'J10' else 2.4), 0.9, edge=dx)
    pcbnew.SaveBoard(PCB, b)
    print('bottom silkscreen labels added for', ', '.join(EDGE))


def label(b, text, x, y, size, edge=0):
    t = pcbnew.PCB_TEXT(b)
    t.SetText(text)
    t.SetLayer(pcbnew.B_SilkS)
    t.SetMirrored(True)                          # bottom side: reads correctly when the board is turned over
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(0.12 if size < 0.9 else 0.15))
    t.SetPosition(V(x, y))
    if edge:                                     # put the near edge of the text at x, growing toward the inside
        bb = t.GetBoundingBox()
        w = bb.GetWidth() / 1e6
        t.SetPosition(V(x + (w / 2 if edge > 0 else -w / 2), y))
    b.Add(t)


def fill():
    b = pcbnew.LoadBoard(PCB)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)
    print('filled')


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'place':
        place()
    elif cmd == 'route':
        if len(sys.argv) > 2:
            sys.exit(route(sys.argv[2]))
        import subprocess
        bad = 0
        for r in ROUTES:
            out = subprocess.run([sys.executable, __file__, 'route', r[0]], capture_output=True, text=True)
            print((out.stdout.strip().splitlines() or [f'{r[0]}: {out.stderr[-300:]}'])[-1])
            bad += out.returncode != 0
        sys.exit(bad)
    elif cmd == 'fill':
        fill()
    elif cmd == 'silk':
        silk()
