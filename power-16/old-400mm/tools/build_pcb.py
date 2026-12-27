"""Place the board from the schematic netlist. Run: python3 tools/build_pcb.py   (needs pcbnew; rewrites power-16.kicad_pcb)

Output edge at the top, input edge at the bottom. Bank A (outputs 1-8) on the left, bank B is its mirror image.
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
W, H, OX, OY, PITCH, X0 = 400.0, 112.5, 20.0, 20.0, 22.86, 12.12
mm = pcbnew.FromMM
V = lambda x, y: pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))
col = lambda k: X0 + PITCH * (k - .5) + (10 if k > 8 else 0)                      # centre of output k
Y_TERM, Y_FUSE, Y_COIL = 5.7, 29.0, 61.6
N_BAND, PE_BAND, L_BAND = (10.1, 16.0), (19.0, 23.0), (26.0, 32.0)
CH_PE, CH = (0.8, 3.8), (6.8, 12.2)                        # vertical channels at the board edge


def places():
    p = {}
    for k in range(1, 17):
        c, s = col(k), 1 if k <= 8 else -1
        p[f'J{10 + k}'] = (c + 7.62, Y_TERM, 180)
        p[f'F{k}'] = (c - s * 6.65, Y_FUSE, 270)
        p[f'K{k}'] = (c + s * 4.45 - 3.78, Y_COIL, 90)
        p[f'D{k}'] = (c + s * 4.45 - 3.0, 67.5, 0)
        p[f'R{20 + k}'] = (c + s * 4.45 + 3.0, 67.5, 0)
    yp = H - 12.55
    p['J7'], p['J8'] = (9.0, yp, 0), (W - 28.0, yp, 0)
    p['T1'], p['T2'] = (42.0, H - 27, 90), (W - 42.0, H - 27, 270)
    # control side
    q = dict(U6=(128, 78, 90), U4=(128, 93, 90), C11=(140, 93, 90), U7=(262, 78, 90), U5=(262, 93, 90), C12=(274, 93, 90),
             U3=(195, 80, 90), C7=(206, 80, 90), JP1=(182, 76, 90), JP2=(178, 76, 90), R7=(174, 80, 90), J5=(216, 74, 0), J6=(224, 74, 0), TP1=(232, 76, 0),
             D33=(195, 90, 0), R8=(200, 90, 0), J1=(166, H - 10.5, 0), J2=(178, H - 10.5, 0), U1=(172, 86, 270), C1=(166, 86, 90), C2=(178, 86, 90), R1=(182, 86, 90), R2=(184.5, 86, 90),
             J3=(212, H - 5.8, 0), J4=(228, H - 5.8, 0), F33=(222, 89, 0), D34=(230, 89, 0), D35=(238, 89, 0), C3=(247, 98, 0), C4=(238, 84.5, 0), U2=(246, 76, 0),
             R3=(238, 72, 90), R4=(240.3, 72, 90), C5=(253, 76, 90), R5=(206, 88, 90), R6=(208.3, 88, 90), C6=(210.6, 88, 90),
             R9=(100, 76, 90), R10=(102.3, 76, 90), C8=(105, 76, 90), R11=(52, 78, 90), R12=(96, 84, 0), C9=(100, 84, 90), R13=(W - 62, 78, 90), R14=(286, 84, 0), C10=(282, 84, 90))
    p.update({k: (x + 5, y, a) for k, (x, y, a) in q.items()})      # 5: half of the gap between the banks
    for i, (x, y) in enumerate(((4, 3.8), (W / 2, 5), (W - 4, 3.8), (W / 2, 50), (68, H - 7), (W - 68, H - 7), (W / 2, H - 5))):
        p[f'H{i + 1}'] = (x, y, 0)
    return p


def rects():
    """230 V copper: net, layer, polygon in board coordinates (bank A; bank B is mirrored)."""
    F, B = pcbnew.F_Cu, pcbnew.B_Cu
    end = X0 + 8 * PITCH - 2.5                              # the banks may be on different phases
    yp, yc = H - 12.55, H - 27
    r = lambda x0, y0, x1, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    L = [('L', B, r(CH[0], L_BAND[0], end, L_BAND[1])), ('L', B, r(CH[0], L_BAND[0], CH[1], yc - 3.5)), ('L', B, r(CH[0], yc - 9, 36, yc - 3.5)), ('L', B, r(31.8, yc - 9, 36, yc + 2.8)),
         ('L_IN', B, r(CH[0], yc - 2.6, CH[1], yp + 1.8)), ('L_IN', B, r(CH[0], yc - 2.6, 27.5, yc + 3.2)),
         ('N', F, r(CH[0], N_BAND[0], CH[1], yp - 5)), ('N', F, r(CH[0], yp - 10.5, 21.2, yp - 5)), ('N', F, r(15.8, yp - 10.5, 21.2, yp + 1.8)),
         ('N', F, r(CH[0], N_BAND[0], CH[1] + 1.4, N_BAND[1])), ('N', B, r(CH[0], N_BAND[0], end, N_BAND[1]))]
    for la in (F, B):
        L += [('PE', la, r(CH_PE[0], PE_BAND[0], CH_PE[1], H - .8)), ('PE', la, r(CH_PE[0], H - 7, 31, H - .8)), ('PE', la, r(26.2, yp - 1.8, 31, H - .8))]
    L.append(('PE', B, r(CH_PE[0], PE_BAND[0], W / 2 + .1, PE_BAND[1])))
    for k in range(1, 9):
        c = col(k)
        L.append(('N', B, r(c - 1.6, Y_TERM, c + 1.6, N_BAND[1])))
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

    def via(name, x, y):
        v = pcbnew.PCB_VIA(b); v.SetPosition(V(x, y)); v.SetDrill(mm(.5)); v.SetWidth(mm(1.0)); v.SetNet(nets[full[name]]); b.Add(v)

    for bank in 'AB':
        for i, (n, la, pts) in enumerate(rects()):
            nn = {'L': 'L' + bank, 'L_IN': f'L{bank}_IN', 'N': 'N' + bank, 'PE': 'PE'}[n]
            q = pts if bank == 'A' else [(W - x, y) for x, y in pts]
            if bank == 'B' and n == 'L_IN':                 # J8 has L on the inside, right under T2
                q = [(W - 30.7, H - 29.8), (W - 22.3, H - 29.8), (W - 22.3, H - 10.75), (W - 30.7, H - 10.75)] if i % 2 == 0 else []
            if bank == 'B' and n == 'PE' and len(pts) == 4 and pts[1][0] == 31:
                q = [(W - 11.2, H - 14.35), (W - .8, H - 14.35), (W - .8, H - .8), (W - 11.2, H - .8)] if pts[0][0] > 20 else []
            if not q:
                continue
            zone(nn, la, q)
        for x in (7.8, 9.5, 11.2):
            for y in (11, 12.7, 14.4):
                via('N' + bank, x if bank == 'A' else W - x, y)
    for k in range(1, 17):
        c, s = col(k), 1 if k <= 8 else -1
        kx = c + s * 4.45
        track(f'LO{k}', pcbnew.F_Cu, [(kx - 3.78, Y_COIL - 25.2), (kx + 3.78, Y_COIL - 25.2), (kx + 3.78, 24), (c + 7.62, 24 - abs(c + 7.62 - kx - 3.78)), (c + 7.62, Y_TERM)], 2.0)
        track(f'LF{k}', pcbnew.F_Cu, [(kx - 3.78, Y_COIL - 20.16), (kx + 3.78, Y_COIL - 20.16)], 2.0)
        fx = c - s * 6.65
        track(f'LF{k}', pcbnew.F_Cu, [(kx - s * 3.78, Y_COIL - 20.16), (fx + s * 2, Y_COIL - 20.16), (fx, Y_COIL - 18.16), (fx, Y_FUSE + 22.6)], 2.0)
        track('PE', pcbnew.F_Cu, [(c - 7.62, Y_TERM), (c - 7.62, 22)], 2.4)
        for x in (-1, 0, 1):
            for y in (20.2, 21.8):
                via('PE', c - 7.62 + x * 1.1, y)
    for (n, la), s in shapes.items():
        s.Simplify()
        for i in range(s.OutlineCount()):
            o = s.Outline(i)
            put(n, la, [(o.CPoint(j).x, o.CPoint(j).y) for j in range(o.PointCount())])
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(out, b)
    print(len(comps), 'parts placed')


if __name__ == '__main__':
    main()
