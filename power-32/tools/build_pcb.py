"""Make the board from the finished Power Switch 16 board. Run after tools/design.py:  python3 tools/build_pcb.py   (rewrites power-32.kicad_pcb)

The routed layout of ../power-16/power-16.kicad_pcb is placed twice, circuit 1 on the left and circuit 2 directly beside it, so its measured 230 V
distances stay. Everything below the line between fuses and relays moves 5 mm down: only straight copper crosses it. 150 becomes 155 mm.
I2C, 24 V and GND of the two circuits are joined by JOIN along the edge below the inputs B and C, 8 mm from their 230 V pins.
"""
import os
import re
import subprocess
import sys
import tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
P16 = os.path.join(os.path.dirname(ROOT), 'power-16')
sys.path.insert(0, os.path.join(P16, 'tools'))
import pcbnew
from sexp import parse, find, first
import importlib.util
_s = importlib.util.spec_from_file_location('design32', os.path.join(HERE, 'design.py')); design = importlib.util.module_from_spec(_s); _s.loader.exec_module(design)

mm = pcbnew.FromMM
OX, OY, W16, W, H = 20.0, 20.0, 155.0, 310.0, 155.0
CUT, GROW = 76.8, 5.0
# Millimetres from the board's corner. I2C on the bottom, 24 V and GND on the top.
JOIN = [('B', 'BUS_SDA', .25, [(65.62, 151.5), (66.82, 152.7), (205.42, 152.7), (206.62, 151.5)]),
        ('B', 'BUS_SCL', .25, [(63.08, 151.5), (64.78, 153.2), (207.45, 153.2), (207.95, 152.7), (207.95, 150.7), (207.45, 150.2), (205.38, 150.2), (204.08, 151.5)]),
        ('B', 'BUS_3V3', .25, [(60.54, 151.5), (62.74, 153.7), (207.95, 153.7), (208.45, 153.2), (208.45, 150.2), (207.95, 149.7), (203.34, 149.7), (201.54, 151.5)]),
        ('B', 'BUS_GND', .25, [(58.0, 151.5), (60.7, 154.2), (218.0, 154.2), (218.0, 153.0)]),
        ('B', 'BUS_3V3', .25, [(207.95, 153.7), (213.34, 153.7), (215.54, 151.5)]),              # J31 to J32, was on the top
        ('B', 'BUS_SDA', .25, [(211.05, 148.49), (217.61, 148.49), (220.62, 151.5)]),            # the same
        ('F', 'BUS_SDA', .25, [(206.62, 151.5), (209.63, 148.49), (211.05, 148.49)]),
        ('B', '24V_IN', .6, [(87.0, 149.2), (89.3, 151.5), (108.5, 151.5)]),
        ('F', '24V_IN', .6, [(107.4, 151.5), (108.5, 151.5), (109.9, 152.9), (225.8, 152.9), (229.5, 149.2)]),
        ('F', 'GND', .6, [(107.5, 153.9), (225.9, 153.9)])]
JOIN_VIAS = [('24V_IN', 107.4, 151.5), ('24V_IN', 108.5, 151.5), ('GND', 71.0, 151.2), ('GND', 100.0, 150.0), ('GND', 112.0, 150.5)]


def in_the_way(m, t):
    """Tracks and vias of Power Switch 16 where JOIN runs."""
    p, q = [(pcbnew.ToMM(v.x) - OX, pcbnew.ToMM(v.y) - OY + GROW) for v in (t.GetStart(), t.GetEnd())]
    n = t.GetNetname().split('/')[-1]
    if t.Type() == pcbnew.PCB_VIA_T:
        return p[1] > 152 and (66 < p[0] < 136 if m == 1 else p[0] < 66)
    if m == 1 or t.GetLayer() != pcbnew.F_Cu:
        return False
    return n in ('BUS_3V3', 'BUS_SDA') and max(p[1], q[1]) > 153 or n == 'BUS_SDA' and max(p[0], q[0]) > 54.7 and min(p[1], q[1]) > 148


BOARD = os.path.join(ROOT, 'power-32.kicad_pcb')
CACHE = os.environ.get('KICAD_CACHE', os.path.expanduser('~/.cache/power-32'))


def netlist():
    with tempfile.TemporaryDirectory() as tmp:
        net = os.path.join(tmp, 'n.net')
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '-o', net, os.path.join(ROOT, 'power-32.kicad_sch')], check=True, capture_output=True)
        t = parse(open(net).read())
    comps = {first(c, 'ref')[1]: c for c in find(first(t, 'components'), 'comp')}
    pads = {(first(nd, 'ref')[1], first(nd, 'pin')[1]): first(n, 'name')[1] for n in find(first(t, 'nets'), 'net') for nd in find(n, 'node')}
    return comps, pads


def main():
    comps, pads = netlist()
    src = pcbnew.LoadBoard(os.path.join(P16, 'power-16.kicad_pcb'))
    if os.path.exists(BOARD):
        os.remove(BOARD)
    b = pcbnew.NewBoard(BOARD)
    b.SetCopperLayerCount(2)
    b.GetDesignSettings().SetBoardThickness(src.GetDesignSettings().GetBoardThickness())
    nets = {}
    for n in sorted(set(pads.values())):
        nets[n] = pcbnew.NETINFO_ITEM(b, n); b.Add(nets[n])

    def at(p, dx):
        return pcbnew.VECTOR2I(p.x + mm(dx), p.y + (mm(GROW) if p.y > mm(OY + CUT) else 0))
    seen, pe = set(), []
    for m, dx in ((1, 0.0), (2, W - W16)):
        ref = design.ref2 if m == 2 else (lambda r: r)
        names = {}                                            # net of Power Switch 16 -> net here, taken from the pads and checked on every pad
        for f in src.GetFootprints():
            r = ref(f.GetReference())
            if r == 'H8':
                continue
            seen.add(r)
            if r not in comps:
                sys.exit(f'{r} is not in the schematic')
            lib, name = first(comps[r], 'footprint')[1].split(':')
            g = pcbnew.Cast_to_FOOTPRINT(f.Duplicate(False)) if hasattr(pcbnew, 'Cast_to_FOOTPRINT') else f.Duplicate(False)
            if name != f.GetFPID().GetUniStringLibItemName():  # JP3: the same pads, already joined
                q = pcbnew.FootprintLoad(os.path.join(CACHE, 'footprints', lib + '.pretty'), name)
                q.SetFPID(pcbnew.LIB_ID(lib, name)); q.SetPosition(f.GetPosition()); q.SetOrientation(f.GetOrientation()); q.Value().SetVisible(False)
                q.Reference().SetPosition(f.Reference().GetPosition()); q.Reference().SetTextAngle(f.Reference().GetTextAngle())
                q.Reference().SetTextSize(f.Reference().GetTextSize()); q.Reference().SetTextThickness(f.Reference().GetTextThickness()); q.Reference().SetVisible(f.Reference().IsVisible())
                g = q
            g.SetReference(r); g.SetValue(first(comps[r], 'value')[1])
            sp, ts = first(comps[r], 'sheetpath'), first(comps[r], 'tstamps')
            g.SetPath(pcbnew.KIID_PATH(first(sp, 'tstamps')[1] + ts[1]))
            for fl in find(first(comps[r], 'fields') or [], 'field'):
                k = first(fl, 'name')[1]
                if k != 'Footprint' and isinstance(fl[-1], str):
                    g.SetField(k, fl[-1]); [x.SetVisible(False) for x in g.GetFields() if x.GetName() == k]
            for p in f.Pads():
                new = pads.get((r, p.GetNumber()))
                if (new is None) != (not p.GetNetname()):
                    sys.exit(f'{r} pin {p.GetNumber()}: {p.GetNetname()!r} became {new!r}')
                if new and names.setdefault(p.GetNetname(), new) != new:
                    sys.exit(f'{p.GetNetname()} is two nets: {names[p.GetNetname()]} and {new}')
            for p in g.Pads():
                new = pads.get((r, p.GetNumber()))
                if new:
                    p.SetNet(nets[new])
                else:
                    p.SetNetCode(0)
            g.SetPosition(at(f.GetPosition(), dx)); b.Add(g)
            if r == 'H4':                                     # one screw for both halves, clear of JOIN
                g.SetPosition(pcbnew.VECTOR2I(mm(OX + 155), mm(OY + 145.5)))
            if r == 'J10':                                    # three characters: clear of the terminal's outline
                g.Reference().Move(pcbnew.VECTOR2I(mm(1.2), 0))
        if len(set(names.values())) != len(names):
            sys.exit('two nets became one')
        for t in src.GetTracks():
            if in_the_way(m, t):
                continue
            if t.Type() == pcbnew.PCB_VIA_T:
                c = pcbnew.PCB_VIA(b); c.SetPosition(at(t.GetPosition(), dx)); c.SetDrill(t.GetDrillValue()); c.SetWidth(t.GetWidth(pcbnew.F_Cu))
            else:
                c = pcbnew.PCB_TRACK(b); c.SetStart(at(t.GetStart(), dx)); c.SetEnd(at(t.GetEnd(), dx)); c.SetWidth(t.GetWidth()); c.SetLayer(t.GetLayer())
            c.SetNet(nets[names[t.GetNetname()]]); b.Add(c)
        for z in src.Zones():
            if z.GetNetname() == 'PE':
                pe.append((z.GetLayer(), [at(z.Outline().Outline(0).CPoint(j), dx) for j in range(z.Outline().Outline(0).PointCount())])); continue
            c = pcbnew.ZONE(b); c.SetLayer(z.GetLayer()); c.SetNet(nets[names[z.GetNetname()]]); c.SetZoneName(z.GetZoneName())
            o = z.Outline()
            for i in range(o.OutlineCount()):
                c.Outline().NewOutline()
                for j in range(o.Outline(i).PointCount()):
                    p = at(o.Outline(i).CPoint(j), dx); c.Outline().Append(p.x, p.y)
            c.SetLocalClearance(z.GetLocalClearance()); c.SetPadConnection(z.GetPadConnection()); c.SetMinThickness(z.GetMinThickness()); c.SetAssignedPriority(z.GetAssignedPriority())
            c.SetIslandRemovalMode(z.GetIslandRemovalMode()); c.SetThermalReliefGap(z.GetThermalReliefGap()); c.SetThermalReliefSpokeWidth(z.GetThermalReliefSpokeWidth()); b.Add(c)
        for d in src.GetDrawings():
            if d.Type() != pcbnew.PCB_TEXT_T:
                continue
            s = d.GetText()
            if s.startswith('Power Switch 16'):
                s = s.replace('16', '32') + f'   circuit {m}'
            if m == 2:
                s = str(int(s) + 16) if s.isdigit() else s.replace('INPUT A', 'INPUT C').replace('INPUT B', 'INPUT D')
            s = s.replace('both inputs', 'all four inputs')
            c = pcbnew.PCB_TEXT(b); c.SetText(s); c.SetLayer(d.GetLayer()); c.SetTextSize(d.GetTextSize()); c.SetTextThickness(d.GetTextThickness()); c.SetTextAngle(d.GetTextAngle())
            c.SetMirrored(d.IsMirrored()); c.SetHorizJustify(d.GetHorizJustify()); c.SetVertJustify(d.GetVertJustify()); c.SetPosition(at(d.GetPosition(), dx)); b.Add(c)
    if seen != set(comps):
        sys.exit(f'not placed: {sorted(set(comps) - seen)}')
    byname = {n.split('/')[-1]: v for n, v in nets.items()}
    pt = lambda x, y: pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))
    for la, n, w, pts in JOIN:
        for p, q in zip(pts, pts[1:]):
            c = pcbnew.PCB_TRACK(b); c.SetStart(pt(*p)); c.SetEnd(pt(*q)); c.SetWidth(mm(w)); c.SetLayer(pcbnew.F_Cu if la == 'F' else pcbnew.B_Cu); c.SetNet(byname[n]); b.Add(c)
    for n, x, y in JOIN_VIAS:
        c = pcbnew.PCB_VIA(b); c.SetPosition(pt(x, y)); c.SetDrill(mm(.3)); c.SetWidth(mm(.82)); c.SetNet(byname[n]); b.Add(c)
    # PE of both circuits joined in the middle, both sides of the board: from the terminals to the inputs B and C, but not where JOIN runs
    for la in (pcbnew.F_Cu, pcbnew.B_Cu):
        for x0, y0, x1, y1 in ((152.2, 18.2, 157.8, 150.5), (143.3, 140.9, 164.0, 150.5), (143.3, 147.55, 185.7, 150.5)):
            pe.append((la, [pt(x0, y0), pt(x1, y0), pt(x1, y1), pt(x0, y1)]))
        u = pcbnew.SHAPE_POLY_SET()
        for q, pts in pe:
            if q == la:
                a = pcbnew.SHAPE_POLY_SET(); a.NewOutline(); [a.Append(p.x, p.y) for p in pts]; u.BooleanAdd(a)
        a = pcbnew.SHAPE_POLY_SET(); a.NewOutline(); [a.Append(q.x, q.y) for q in (pt(136, 150.5), pt(194, 150.5), pt(194, 156), pt(136, 156))]; u.BooleanSubtract(a)
        u.Simplify()
        for i in range(u.OutlineCount()):
            z = pcbnew.ZONE(b); z.SetLayer(la); z.SetNet(nets['PE']); z.Outline().AddOutline(u.Outline(i))
            for h in range(u.HoleCount(i)):
                z.Outline().AddHole(u.Hole(i, h))
            z.SetLocalClearance(mm(.3)); z.SetMinThickness(mm(.5)); z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL); z.SetAssignedPriority(1)
            z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_NEVER); b.Add(z)
    for s, y in (('I2C and 24 V', 106.6), ('of both halves', 109.2), ('are joined', 111.8)):
        c = pcbnew.PCB_TEXT(b); c.SetText(s); c.SetLayer(pcbnew.F_SilkS); c.SetTextSize(pcbnew.VECTOR2I(mm(1.5), mm(1.5))); c.SetTextThickness(mm(.22)); c.SetPosition(pcbnew.VECTOR2I(mm(OX + W / 2 + 3.5), mm(OY + y))); b.Add(c)
    e = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_RECT)
    e.SetStart(pcbnew.VECTOR2I(mm(OX), mm(OY))); e.SetEnd(pcbnew.VECTOR2I(mm(OX + W), mm(OY + H))); e.SetLayer(pcbnew.Edge_Cuts); e.SetWidth(mm(.1)); b.Add(e)
    pro = os.path.join(ROOT, 'power-32.kicad_pro'); keep = open(pro).read()      # saving a new board would write default settings over it
    pcbnew.SaveBoard(BOARD, b); open(pro, 'w').write(keep)
    b = pcbnew.LoadBoard(BOARD)                                # with the project's net classes
    pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(BOARD, b); open(pro, 'w').write(keep)
    print(len(comps), 'parts,', len(b.GetTracks()), 'tracks and vias')


if __name__ == '__main__':
    main()
