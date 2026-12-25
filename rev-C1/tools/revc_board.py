"""Rev C: bring the hand-finished Rev B board up to the Rev C schematic without regenerating it.

    python3 tools/revc_board.py prep     find copper to remove (INA219 sense stubs, the D4 -> +24V via stub,
                                          old R10/R11) and cut it out of the .kicad_pcb text
    python3 tools/revc_board.py place    add R68, U35, C175, R69, the Kelvin R10/R11; re-link every footprint
                                          to its symbol and every pad to its net; hand-route U35's local pins;
                                          then cut the GND stitching vias the new parts sit on
    python3 tools/revc_board.py relink   after regenerating the schematic: re-link footprints to symbols by
                                          reference (the FT4232H sheet's symbol UUIDs are not stable between
                                          runs of design.py) and report any pad whose net no longer matches

Each phase runs in its own process and edits the file as text where pcbnew's SWIG layer is unsafe
(Remove() on vias corrupts the wrappers, see the project notes). Routing of the longer new
connections is done afterwards by tools/revc_route.py.
"""
import json
import math
import os
import re
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
PCB = os.path.join(PROJ, 'usb-console-server.kicad_pcb')
STOCK_FP = os.environ.get('KICAD_FOOTPRINTS', '/usr/share/kicad/footprints')
sys.path.insert(0, HERE)


def mm(v):
    return pcbnew.FromMM(v)


def tomm(v):
    return round(pcbnew.ToMM(v), 4)


def V(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


# ---------------------------------------------------------------- text surgery

def blocks(text, head):
    """(start, end, body) of every top-level block that starts with '\\t(<head>'."""
    out = []
    for m in re.finditer(r'^\t\(' + head + r'\b', text, re.M):
        i, depth = m.start() + 1, 0
        for j in range(i, len(text)):
            c = text[j]
            if c == '(':
                depth += 1
            elif c == ')':
                depth -= 1
                if depth == 0:
                    end = j + 1
                    if end < len(text) and text[end] == '\n':
                        end += 1
                    out.append((m.start(), end, text[m.start():end]))
                    break
    return out


def cut(uuids, refs=()):
    text = open(PCB).read()
    uuids = set(uuids)
    spans = []
    for head in ('segment', 'via', 'arc'):
        for s, e, body in blocks(text, head):
            u = re.search(r'\(uuid "([^"]+)"\)', body)
            if u and u.group(1) in uuids:
                spans.append((s, e))
    for s, e, body in blocks(text, 'footprint'):
        r = re.search(r'\(property "Reference" "([^"]+)"', body)
        if r and r.group(1) in refs:
            spans.append((s, e))
    for s, e in sorted(spans, reverse=True):
        text = text[:s] + text[e:]
    open(PCB, 'w').write(text)
    return len(spans)


# ---------------------------------------------------------------- phase 1

def node(v):
    return (round(pcbnew.ToMM(v.x), 3), round(pcbnew.ToMM(v.y), 3))


def walk_stub(b, pad):
    """Tracks from `pad` out to the first junction (via, pad or branch): the INA219's private sense stub."""
    net = pad.GetNetname()
    segs = [t for t in b.GetTracks() if t.GetNetname() == net and t.Type() == pcbnew.PCB_TRACE_T]
    vias = {node(t.GetPosition()) for t in b.GetTracks() if t.GetNetname() == net and t.Type() == pcbnew.PCB_VIA_T}
    pads = [p for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() == net and p is not pad]

    def on_pad(pt, layer):
        return any(p.IsOnLayer(layer) and p.HitTest(V(*pt)) for p in pads)

    def touching(pt, layer, used):
        return [t for t in segs if t.m_Uuid.AsString() not in used and t.GetLayer() == layer and
                (node(t.GetStart()) == pt or node(t.GetEnd()) == pt)]

    used, out = set(), []
    starts = [t for t in segs if t.GetLayer() == pcbnew.F_Cu and
              (pad.HitTest(t.GetStart()) or pad.HitTest(t.GetEnd()))]
    for t in starts:
        cur = t
        came = node(t.GetStart()) if pad.HitTest(t.GetStart()) else node(t.GetEnd())
        while cur is not None:
            a, e = node(cur.GetStart()), node(cur.GetEnd())
            far = e if a == came else a
            used.add(cur.m_Uuid.AsString())
            out.append(cur)
            if pad.HitTest(V(*far)) or far in vias or on_pad(far, cur.GetLayer()):
                break                              # a via or another pad: the stub ends here
            nxt = touching(far, cur.GetLayer(), used)
            if len(nxt) != 1:
                break                              # dead end, or a branch shared with the rail
            cur, came = nxt[0], far
    return out


def prep():
    b = pcbnew.LoadBoard(PCB)
    kill = []
    report = []
    for ref, pin in (('U23', '1'), ('U23', '2'), ('U24', '1'), ('U24', '2')):
        pad = next(p for p in b.FindFootprintByReference(ref).Pads() if p.GetNumber() == pin)
        stub = walk_stub(b, pad)
        kill += [t.m_Uuid.AsString() for t in stub]
        report.append(f'{ref}.{pin} {pad.GetNetname()}: {len(stub)} segments ' +
                      ' '.join(f'{node(t.GetStart())}-{node(t.GetEnd())}' for t in stub))
    # D4 cathode to the +24V via: after Rev C the cluster (Q2 source, D3, D4) is 24V_REV
    for t in b.GetTracks():
        if t.GetNetname() == '+24V' and t.Type() == pcbnew.PCB_TRACE_T and \
                all(min(math.dist(q, w) for w in ((57.58, 90.29), (56.51, 90.29))) < 0.02
                    for q in (node(t.GetStart()), node(t.GetEnd()))):
            kill.append(t.m_Uuid.AsString())
            report.append('D4 -> +24V via stub removed')
    # the old +24V via there now joins only two In2 traces: drop it, they meet end to end
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == '+24V' and \
                math.dist(node(t.GetPosition()), (56.51, 90.29)) < 0.02:
            kill.append(t.m_Uuid.AsString())
            report.append('+24V via at the old D4 stub removed')
    old = {}
    for ref in ('R10', 'R11'):
        f = b.FindFootprintByReference(ref)
        old[ref] = dict(x=tomm(f.GetPosition().x), y=tomm(f.GetPosition().y), rot=f.GetOrientationDegrees())
    json.dump(dict(old=old), open(os.path.join(PROJ, 'route', 'revc_prep.json'), 'w'), indent=1)
    print('\n'.join(report))
    return kill


# ---------------------------------------------------------------- phase 2

# new part placement (page mm, degrees); the Kelvin R10/R11 take the old parts' places
PLACE = {
    'R68': (79.5, 89.0, 0),       # 24 V shunt: pad 1 (24V_REV) left, pad 4 (+24V) right
    'U35': (80.2, 93.8, 90),      # IN+/IN-/VBUS/GND/VS row faces the shunt
    'C175': (83.6, 93.6, 270),   # pin 1 (+3V3_MCU) up, towards VS
    'R69': (171.0, 47.3, 90),
}


def load_fp(fpid):
    lib, name = fpid.split(':')
    libdir = os.path.join(PROJ, 'lib', 'console_server.pretty') if lib == 'console_server' \
        else os.path.join(STOCK_FP, lib + '.pretty')
    fp = pcbnew.FootprintLoad(libdir, name)
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def padpos(f, num):
    p = next(p for p in f.Pads() if p.GetNumber() == num)
    return tomm(p.GetPosition().x), tomm(p.GetPosition().y)


def place():
    import build_pcb
    comps, pinnet = build_pcb.load_netlist()
    old = json.load(open(os.path.join(PROJ, 'route', 'revc_prep.json')))['old']
    b = pcbnew.LoadBoard(PCB)
    nets = {n.GetNetname(): n for n in b.GetNetInfo().NetsByName().values()} if False else {}

    def net(name):
        n = b.FindNet(name)
        if n is None:
            n = pcbnew.NETINFO_ITEM(b, name)
            b.Add(n)
        return n

    # where an old net's pads all moved to one new net, the copper follows (UPDI went global)
    moves = {}
    for f in b.GetFootprints():
        for p in f.Pads():
            new = pinnet.get((f.GetReference(), p.GetNumber()))
            if new is not None:
                moves.setdefault(p.GetNetname(), set()).add(new)
    renames = {o: next(iter(n)) for o, n in moves.items() if len(n) == 1 and next(iter(n)) != o}
    print('net renames:', renames)

    # new footprints
    have = {f.GetReference() for f in b.GetFootprints()}
    for ref in sorted(set(comps) - have):          # includes R10/R11, cut out by prep
        c = comps[ref]
        fp = load_fp(c['footprint'])
        fp.SetReference(ref)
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
        x, y, rot = (old[ref]['x'], old[ref]['y'], old[ref]['rot']) if ref in old else PLACE[ref]
        fp.SetPosition(V(x, y))
        fp.SetOrientationDegrees(rot)
    # every footprint: symbol link, sheet, pad nets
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
            elif n is None and p.GetNumber() and p.GetNetname():
                pass
    for t in b.GetTracks():
        if t.GetNetname() in renames:
            t.SetNet(net(renames[t.GetNetname()]))
        # Q2 source / D3 / D4 cathode copper is now 24V_REV
        if t.GetNetname() == '+24V':
            pts = [node(t.GetStart()), node(t.GetEnd())]
            if all(57.0 <= x <= 62.0 and 90.0 <= y <= 94.0 for x, y in pts):
                t.SetNet(net('/Power/24V_REV'))

    # ---- U35 local copper (positions from the pads, so a rotation slip shows up as DRC errors)
    u = b.FindFootprintByReference('U35')
    r = b.FindFootprintByReference('R68')
    c = b.FindFootprintByReference('C175')
    P = {n: padpos(u, n) for n in map(str, range(1, 11))}
    print('U35 pads', P)
    print('R68 pads', {n: padpos(r, n) for n in '1234'}, 'C175', {n: padpos(c, n) for n in '12'})
    W = 0.15

    def trk(pts, netname, w=W, layer=pcbnew.F_Cu):
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            s = pcbnew.PCB_TRACK(b)
            s.SetStart(V(x1, y1))
            s.SetEnd(V(x2, y2))
            s.SetWidth(mm(w))
            s.SetLayer(layer)
            s.SetNet(net(netname))
            b.Add(s)

    mine = set()

    def via(x, y, netname, size=0.6, drill=0.3):
        v = pcbnew.PCB_VIA(b)
        mine.add(v.m_Uuid.AsString())
        v.SetPosition(V(x, y))
        v.SetWidth(mm(size))
        v.SetDrill(mm(drill))
        v.SetNet(net(netname))
        b.Add(v)

    rx, ry = tomm(r.GetPosition().x), tomm(r.GetPosition().y)
    half = max(pcbnew.ToMM(p.GetBoundingBox().GetHeight()) for p in u.Pads()) / 2
    tip = P['10'][1] - half - 0.35               # clear of the top pad row's tips
    sp, sn = '/Power/ISNS24_P', '/Power/ISNS24_N'
    # Kelvin pair from the sense pads, 0.52 mm from the shunt centre: inside pads 2/3 and 0.3 mm
    # (the HV_24V clearance) from the power pads
    trk([(rx - 0.52, ry), (rx - 0.52, tip - 0.3), (P['10'][0], tip), (P['10'][0], P['10'][1])], sp)
    trk([(rx + 0.52, ry), (rx + 0.52, tip - 0.5), (P['9'][0], tip - 0.1), (P['9'][0], P['9'][1])], sn)
    trk([(P['8'][0], P['8'][1]), (P['8'][0], tip - 0.1), (P['9'][0], tip - 0.1)], sn)           # VBUS = load side
    # GND pin 7 up and right to a via
    trk([P['7'], (P['7'][0], tip - 0.2), (P['7'][0] + 1.2, tip - 0.2)], 'GND')
    via(P['7'][0] + 1.2, tip - 0.2, 'GND')
    # VS pin 6 to C175 pin 1
    c1, c2 = padpos(c, '1'), padpos(c, '2')
    trk([P['6'], (P['6'][0], P['6'][1] + 0.0), (c1[0] - 1.0, P['6'][1]), c1], '+3V3_MCU', 0.25)
    # C175 GND to the stitching via at (84, 96)
    trk([c2, (84.0, 96.0)], 'GND', 0.25)
    # bottom row: A1 to a GND via, A0 under ALERT to SDA
    btip = P['1'][1] + half + 0.35
    trk([P['1'], (P['1'][0], btip), (P['1'][0] - 0.6, btip + 0.6)], 'GND')
    via(P['1'][0] - 0.6, btip + 0.6, 'GND')
    trk([P['2'], (P['2'][0], btip + 0.3), (P['4'][0], btip + 0.3), P['4']], 'INA_SDA')
    pcbnew.SaveBoard(PCB, b)

    # GND stitching vias the new parts now sit on
    clash = []
    newrefs = ('R68', 'U35', 'C175', 'R69', 'R10', 'R11')
    for t in b.GetTracks():
        if t.Type() != pcbnew.PCB_VIA_T or t.GetNetname() != 'GND' or t.m_Uuid.AsString() in mine:
            continue
        x, y = node(t.GetPosition())
        rad = pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)) / 2
        for ref in newrefs:
            f = b.FindFootprintByReference(ref)
            for p in f.Pads():
                bb = p.GetBoundingBox()
                dx = max(pcbnew.ToMM(bb.GetLeft()) - x, 0, x - pcbnew.ToMM(bb.GetRight()))
                dy = max(pcbnew.ToMM(bb.GetTop()) - y, 0, y - pcbnew.ToMM(bb.GetBottom()))
                if p.GetNetname() != 'GND' and math.hypot(dx, dy) < rad + 0.2:
                    clash.append((t.m_Uuid.AsString(), ref, (x, y)))
                    break
            else:
                continue
            break
    # stitching vias inside U35's body
    ux, uy = node(u.GetPosition())
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:            # any net: a stitching via under a pad takes the pad's net
            x, y = node(t.GetPosition())
            if abs(x - ux) < 2.0 and abs(y - uy) < 3.4 and t.m_Uuid.AsString() not in [k[0] for k in clash] \
                    and t.m_Uuid.AsString() not in mine:
                clash.append((t.m_Uuid.AsString(), 'U35 body', (x, y)))
    print('stitching vias removed:', [(r_, p) for _, r_, p in clash])
    return [k[0] for k in clash]


def relink():
    import build_pcb
    comps, pinnet = build_pcb.load_netlist()
    b = pcbnew.LoadBoard(PCB)
    n = bad = 0
    for f in b.GetFootprints():
        c = comps.get(f.GetReference())
        if not c:
            continue
        if f.GetPath().AsString() != c['path']:
            f.SetPath(pcbnew.KIID_PATH(c['path']))
            n += 1
        for p in f.Pads():
            want = pinnet.get((f.GetReference(), p.GetNumber()))
            if want is not None and want != p.GetNetname():
                bad += 1
                print(f'net mismatch {f.GetReference()}.{p.GetNumber()}: board {p.GetNetname()}, schematic {want}')
    if n:
        pcbnew.SaveBoard(PCB, b)
    print(f'relinked {n} footprints, {bad} pad net mismatches')


if __name__ == '__main__':
    if sys.argv[1] == 'prep':
        k = prep()
        print('cut', cut(k, refs=('R10', 'R11')), 'blocks')
    elif sys.argv[1] == 'place':
        k = place()
        print('cut', cut(k), 'blocks')
    elif sys.argv[1] == 'relink':
        relink()
