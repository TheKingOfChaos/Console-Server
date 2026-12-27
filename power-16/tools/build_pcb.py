"""Place the board from the schematic netlist. Run: python3 tools/build_pcb.py   (needs pcbnew; rewrites power-16.kicad_pcb)

Output edge at the top, input edge at the bottom. Bank A (outputs 1-8) on the left, bank B on the right.
Each output is one column: relay coil (control side), contacts, fuse, terminal. The fuses stand in two staggered rows.
Copper is drawn for the 230 V side only: L, N and PE. The rest is routed later.
"""
import os
import re
import subprocess
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
from sexp import parse, find, first

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.environ.get('KICAD_CACHE', os.path.expanduser('~/.cache/power-16'))
W, H, OX, OY, PITCH, X0 = 155.0, 150.0, 20.0, 20.0, 7.62, 22.7
mm = pcbnew.FromMM
V = lambda x, y: pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))
col = lambda k: X0 + PITCH * (k - 1)                           # contact pin line of relay k = middle of its fuse
Y_OUT = 14.4                                                   # upper level (L) pins; the lower level is 10.16 nearer to the edge
Y_FUSE = (25.1, 52.1)                                          # upper pad: odd outputs in the outer row, even in the inner row
Y_COIL = 96.5                                                  # relay contacts at -18.5 (to the fuse) and -11.5 (L)
Y_IN, Y_CT = 137.7, 116.0
CH_PE, CH = (0.5, 2.8), (5.8, 9.0)                             # vertical channels at both edges: PE; L (back) over N (front)
L_BAND, N_BAND, PE_BAND = (82.0, 87.4), (7.9, 10.8), (18.2, 21.4)


def places():
    p = {}
    for k in range(1, 17):
        c = col(k)
        p[f'F{k}'] = (c, Y_FUSE[1 - k % 2], 270)
        p[f'K{k}'] = (c, Y_COIL, 90)
        p[f'D{k}'], p[f'R{20 + k}'] = (c - 4.2, 100.4, 0), (c - 0.9, 100.4, 180)
        if k % 2:
            p[f'J{11 + k // 2}'] = (c, Y_OUT, 0)
    p['J7'], p['J8'] = (14.1, Y_IN, 0), (W - 33.1, Y_IN, 0)
    p['T1'], p['T2'] = (35.45, Y_CT, 90), (W - 35.45, Y_CT, 270)
    p.update(U6=(57.5, 110, 90), U7=(97.5, 110, 90), U4=(57.5, 122.5, 270), U5=(97.5, 122.5, 270), C11=(50, 122.5, 90), C12=(105, 122.5, 90),
             U3=(77.5, 113, 270), C7=(87, 113, 90), R7=(89.3, 113, 90), R5=(66.5, 107.5, 90), R6=(66.5, 111, 90), C6=(66.5, 114.5, 90),
             R11=(40, 114, 90), R12=(43, 110.5, 0), C9=(43, 112.5, 0), R9=(43, 116, 0), R10=(43, 118, 0), C8=(43, 120.5, 0),
             R13=(W - 40, 114, 90), R14=(W - 43, 110.5, 0), C10=(W - 43, 112.5, 0),
             JP1=(75.5, 122, 90), JP2=(78.5, 122, 90), R8=(69.5, 124.6, 90), D33=(72, 124.6, 90), TP1=(72.6, 120.6, 0), J5=(88.5, 129.5, 90), J6=(60, 128.6, 90),
             J1=(44, 146.5, 90), J2=(58, 146.5, 90), U1=(55, 136, 90), C1=(49.5, 138.5, 90), C2=(49.5, 133, 90), R1=(60.5, 133, 90), R2=(62.8, 133, 90),
             J3=(74.5, 144.2, 0), J4=(87.0, 144.2, 0), F33=(69.5, 134.8, 90), D34=(75.5, 135.5, 0), D35=(83, 134.2, 90), U2=(100, 132, 0),
             C3=(104.5, 143.5, 90), C4=(107, 132, 90), R3=(92.5, 135, 0), R4=(92.5, 137, 0), C5=(97, 138, 0))
    for i, q in enumerate(((5, 5), (W - 5, 5), (5, H - 5), (W - 5, H - 5), (77.5, 128.5))):
        p[f'H{i + 1}'] = (*q, 0)
    return p


def rects(bank):
    """230 V copper: net, layer, polygon in board coordinates. Bank A as drawn; bank B is mirrored where the pins allow it."""
    F, B = pcbnew.F_Cu, pcbnew.B_Cu
    r = lambda x0, y0, x1, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    A = bank == 'A'
    m = (lambda p: p) if A else (lambda p: [(W - x, y) for x, y in p])
    k0, k1 = (1, 8) if A else (9, 16)
    x0, x1 = col(k0), col(k1)
    pin = (lambda i: 14.1 + 9.5 * i) if A else (lambda i: W - 33.1 + 9.5 * i)
    e = r if A else (lambda a, b, c, d: r(W - c, b, W - a, d))              # e: like r, but measured from this bank's own board edge
    L = [('PE', la, e(CH_PE[0], PE_BAND[0], CH_PE[1], H - .5)) for la in (F, B)] + [('PE', B, e(CH_PE[0], PE_BAND[0], W / 2 + .1, PE_BAND[1]))]
    xp = pin(2)
    for la in (F, B):
        L += [('PE', la, r(.5, H - 7.3, xp + 2.4, H - .5) if A else r(xp - 2.4, H - 7.3, W - .5, H - .5)), ('PE', la, r(xp - 2.4, Y_IN - 1.8, xp + 2.4, H - .5))]
    # L: from the sensor to the edge, up past the coils, and along the relay contacts
    L += [('L', B, e(CH[0], Y_CT - 3.6, 20.3, Y_CT + 3.6)), ('L', B, e(CH[0], L_BAND[0], CH[1], Y_CT + 3.6)), ('L', B, e(CH[0], L_BAND[0], 24, L_BAND[1])),
          ('L', B, r(x0 - 1.3, L_BAND[0], x1 + 1.3, L_BAND[1])), ('L', F, r(x0 - 1.3, L_BAND[0], x1 + 1.3, L_BAND[1]))]
    xl, xn = pin(0), pin(1)
    if A:
        L.append(('L_IN', B, [(xl - 2, Y_IN + 1.8), (xl - 2, 130), (xl + 4, 125.5), (25.4, 119), (25.4, 112.8), (29.4, 112.8), (29.4, 119), (25.5, 128), (20, 132.7), (xl + 2, 132.7), (xl + 2, Y_IN + 1.8)]))
    else:
        L.append(('L_IN', B, [(xl - 2, Y_IN + 1.8), (xl - 2, 129), (125.6, 124), (125.6, 112.8), (129.6, 112.8), (129.6, 126), (xl + 2.4, 131.5), (xl + 2.4, Y_IN + 1.8)]))
    # N: from the input to the edge on the front, up to the terminals, then along the lower level on the back
    L += [('N', F, r(xn - 2.5, 125.5, xn + 2.5, Y_IN + 1.8)), ('N', F, e(CH[0], 125.5, xn if A else W - xn, 132)), ('N', F, e(CH[0], 13, CH[1], 132)),
          ('N', F, e(CH[0], 24, 13, 80)),
          ('N', F, m([(CH[0], 20), (CH[0], 12.6), (10.9, N_BAND[0]), (11.3, N_BAND[0]), (11.3, 13.5), (CH[1], 16.5), (CH[1], 20)])),
          ('N', B, m([(6.8, 15), (6.8, 12.4), (10.9, N_BAND[0]), (12, N_BAND[0]), (12, 12), (9.8, 15)])),
          ('N', B, r(10.9, N_BAND[0], x1 - PITCH + 4.1, N_BAND[1]) if A else r(x0 - 4, N_BAND[0], W - 10.9, N_BAND[1]))]
    for k in range(k0, k1, 2):
        c = col(k)
        L += [('N', B, r(c + d - 1.4, 3.1, c + d + 1.4, N_BAND[1])) for d in (-2.54, 2.54)]
        L += [('PE', la, r(c + 9.1, Y_OUT, c + 11.3, PE_BAND[1])) for la in (F, B)]
    return L


def main():
    with tempfile.TemporaryDirectory() as tmp:
        net = os.path.join(tmp, 'power-16.net')
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '-o', net, os.path.join(ROOT, 'power-16.kicad_sch')], check=True, capture_output=True)
        with open(net) as f:
            t = parse(f.read())
    comps = {first(c, 'ref')[1]: c for c in find(first(t, 'components'), 'comp')}
    pads = {}
    for n in find(first(t, 'nets'), 'net'):
        for nd in find(n, 'node'):
            pads[first(nd, 'ref')[1], first(nd, 'pin')[1]] = first(n, 'name')[1]
    out = os.path.join(ROOT, 'power-16.kicad_pcb')
    b = pcbnew.NewBoard(out) if not os.path.exists(out) else pcbnew.LoadBoard(out)
    for i in list(b.GetFootprints()) + list(b.GetDrawings()) + list(b.GetTracks()) + list(b.Zones()):
        b.Delete(i)
    nets = {}
    for name in sorted(set(pads.values())):
        nets[name] = b.FindNet(name) or pcbnew.NETINFO_ITEM(b, name)
        if not b.FindNet(name):
            b.Add(nets[name])
    P = places()
    missing, extra = sorted(set(comps) - set(P)), sorted(set(P) - set(comps))
    if missing or extra:
        raise SystemExit(f'no place for {missing}; not in the schematic: {extra}')
    for ref, c in comps.items():
        lib, name = first(c, 'footprint')[1].split(':')
        d = os.path.join(ROOT, 'lib', 'power16.pretty') if lib == 'power16' else os.path.join(CACHE, 'footprints', lib + '.pretty')
        f = pcbnew.FootprintLoad(d, name)
        f.SetFPID(pcbnew.LIB_ID(lib, name)); f.SetReference(ref); f.SetValue(first(c, 'value')[1])
        sp, ts = first(c, 'sheetpath'), first(c, 'tstamps')
        f.SetPath(pcbnew.KIID_PATH(first(sp, 'tstamps')[1] + ts[1]))
        for fl in find(first(c, 'fields') or [], 'field'):
            name = first(fl, 'name')[1]
            if name != 'Footprint' and isinstance(fl[-1], str):
                f.SetField(name, fl[-1])
                [q.SetVisible(False) for q in f.GetFields() if q.GetName() == name]
        x, y, a = P[ref]
        f.SetPosition(V(x, y)); f.SetOrientationDegrees(a)
        for q in f.Pads():
            if (ref, q.GetNumber()) in pads:
                q.SetNet(nets[pads[ref, q.GetNumber()]])
        b.Add(f)
    e = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_RECT)
    e.SetStart(V(0, 0)); e.SetEnd(V(W, H)); e.SetLayer(pcbnew.Edge_Cuts); e.SetWidth(mm(.1)); b.Add(e)
    full = {n.split('/')[-1]: n for n in nets}

    shapes = {}

    def zone(name, layer, pts):
        s = pcbnew.SHAPE_POLY_SET(); s.NewOutline()
        for x, y in pts:
            s.Append(mm(OX + x), mm(OY + y))
        if (name, layer) in shapes:
            shapes[name, layer].BooleanAdd(s)
        else:
            shapes[name, layer] = s

    def put(name, layer, outline):
        z = pcbnew.ZONE(b); z.SetLayer(layer); z.SetNet(nets[full[name]])
        z.Outline().NewOutline()
        for x, y in outline:
            z.Outline().Append(x, y)
        z.SetLocalClearance(mm(.3)); z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL); z.SetMinThickness(mm(.5)); z.SetAssignedPriority(1)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_NEVER); b.Add(z)

    def track(name, layer, pts, w):
        for a, c in zip(pts, pts[1:]):
            s = pcbnew.PCB_TRACK(b); s.SetStart(V(*a)); s.SetEnd(V(*c)); s.SetWidth(mm(w)); s.SetLayer(layer); s.SetNet(nets[full[name]]); b.Add(s)

    def via(name, x, y, d=.5, w=1.0):
        v = pcbnew.PCB_VIA(b); v.SetPosition(V(x, y)); v.SetDrill(mm(d)); v.SetWidth(mm(w)); v.SetNet(nets[full[name]]); b.Add(v)

    for bank in 'AB':
        for n, la, pts in rects(bank):
            zone({'L': 'L' + bank, 'L_IN': f'L{bank}_IN', 'N': 'N' + bank, 'PE': 'PE'}[n], la, pts)
        for x, y in ((7.5, 13), (7.5, 14.4), (8.9, 11.6), (8.9, 13), (8.9, 14.4), (10.4, 9.6), (10.4, 11), (10.4, 12.4)):
            via('N' + bank, x if bank == 'A' else W - x, y)
    F = pcbnew.F_Cu
    for k in range(1, 17):
        c, yf = col(k), Y_FUSE[1 - k % 2]
        track(f'LF{k}', F, [(c, Y_COIL - 18.5), (c, yf + 22.6)], 2.0)
        x = c if k % 2 else c - 2.54                           # pin of the terminal
        track(f'LO{k}', F, [(c, yf), (c, 24.3), (x, 24.3 - abs(c - x)), (x, Y_OUT)], 2.0)
        if k % 2:
            track('PE', F, [(c + 7.62, Y_OUT - 10.16), (c + 7.62, 6.5), (c + 10.16, 10.5), (c + 10.16, Y_OUT)], 1.6)
    # control side, the regular part: 24 V rail, LEDs, relay coils to the drivers, drivers to the shift registers
    at = {(f.GetReference(), q.GetNumber()): ((q.GetPosition().x / 1e6 - OX), (q.GetPosition().y / 1e6 - OY)) for f in b.GetFootprints() for q in f.Pads()}
    B = pcbnew.B_Cu
    track('+24V', B, [(col(1), 98.4), (col(16), 98.4)], 0.8)
    x, y = at['C4', '1']                                       # from the supply up to the relays
    track('+24V', B, [(109.6, 98.4), (109.6, y)], 0.8); via('+24V', 109.6, y, .4, .94); track('+24V', F, [(109.6, y), (x, y)], 0.8)
    level = {1: 104.0, 2: 103.5, 3: 103.0, 4: 102.5, 5: 102.0, 6: 101.5, 7: 102.0, 8: 102.5, 9: 102.5, 10: 102.0, 11: 101.5, 12: 101.5, 13: 102.0, 14: 102.5, 15: 103.0, 16: 103.5}
    for k in range(1, 17):
        c, u, i = col(k), 'U6' if k < 9 else 'U7', (k - 1) % 8
        track('+24V', B, [(c, Y_COIL), (c, 98.4)], 0.6)
        track('+24V', F, [(c, Y_COIL), (c, 99.7), at[f'R{20 + k}', '1']], 0.3)
        track(f'LEDA{k}', F, [at[f'D{k}', '2'], at[f'R{20 + k}', '2']], 0.3)
        d, p = at[f'D{k}', '1'], at[u, str(18 - i)]
        track(f'COIL{k}', F, [at[f'K{k}', 'A2'], (d[0], 98), d, (d[0], level[k]), (p[0], level[k]), p], 0.3)
        if i < 7:
            q, p = at['U4' if k < 9 else 'U5', str(7 - i)], at[u, str(i + 1)]
            track(f'DRV{k}', F, [q, (q[0], 118.7), (p[0], 118.7 - abs(q[0] - p[0])), p], 0.25)

    def text(s, x, y, h, a=0):
        q = pcbnew.PCB_TEXT(b); q.SetText(s); q.SetPosition(V(x, y)); q.SetLayer(pcbnew.F_SilkS); q.SetTextSize(pcbnew.VECTOR2I(mm(h), mm(h))); q.SetTextThickness(mm(h * .16)); q.SetTextAngleDegrees(a); b.Add(q)
    for k in range(1, 17):
        text(str(k), col(k) - (0 if k % 2 else 2.54), 20.3, 1.6)
    for x in (14.1, W - 33.1):
        for i, s in enumerate(('L', 'N', 'PE')):
            text(s, x + 9.5 * i, 142.3, 2)
    text('INPUT A  230V 16A', 23.6, 147.5, 1.4); text('INPUT B  230V 16A', W - 23.6, 147.5, 1.4)
    text('DANGER 230 V', 17, 65, 1.8, 90); text('DANGER 230 V', W - 14, 90, 1.5, 90)
    for (n, la), s in shapes.items():
        s.Simplify()
        for i in range(s.OutlineCount()):
            o = s.Outline(i)
            put(n, la, [(o.CPoint(j).x, o.CPoint(j).y) for j in range(o.PointCount())])
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(out, b)
    print(len(comps), 'parts placed')
    sys.stdout.flush()


if __name__ == '__main__':
    main()
