"""Clear pin 1 marks on the top silkscreen, in place. Run once per board, after everything else.

    python3 tools/pin1_marks.py [--check]     --check only reports marks that something covers

ICs, diodes, LEDs, electrolytics and the screw terminal already have one from their footprint (triangle,
cathode bar, plus sign). Pin headers, sockets and small connectors get a "1" beside pin 1; crystals and U22
get a dot. The spot is the nearest free one: outside every part body, off pads, holes and other silkscreen.
J1 (USB-C) and J5 (RJ45 block) only fit one way round.
"""
import math
import os
import sys

import pcbnew

PCB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'usb-console-server.kicad_pcb')
ONES = ['J2', 'J3', 'J4', 'J6', 'J7', 'J8', 'J9', 'J11', 'J12', 'J13', 'J14', 'J15', 'J16', 'J17', 'J19', 'J20', 'J21',
        'J22', 'J23']
DOTS = ['X1', 'X2', 'X3', 'X4', 'X5', 'U22']
SILK, FAB, mm, iu = pcbnew.F_SilkS, pcbnew.F_Fab, pcbnew.ToMM, pcbnew.FromMM
DOT_R, REACH = 0.25, 4.0


def silk_poly(g):
    ps = pcbnew.SHAPE_POLY_SET()
    if hasattr(g, 'TransformTextToPolySet'):
        g.TransformTextToPolySet(ps, 0, iu(0.01), pcbnew.ERROR_INSIDE)
    else:
        g.TransformShapeToPolygon(ps, SILK, 0, iu(0.01), pcbnew.ERROR_INSIDE)
    return ps


def silk_items(b):
    for f in b.GetFootprints():
        for g in list(f.GraphicalItems()) + [x for x in f.GetFields() if x.IsVisible()]:
            if g.GetLayer() == SILK:
                yield f.GetReference(), g
    for g in b.GetDrawings():
        if g.GetLayer() == SILK:
            yield '', g


def openings(b):
    """(name, polygon) of everything on top that silkscreen can't be printed on"""
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.IsOnLayer(pcbnew.F_Mask) or p.HasHole():
                ps = pcbnew.SHAPE_POLY_SET()
                p.TransformShapeToPolygon(ps, pcbnew.F_Cu, iu(0.05), iu(0.01), pcbnew.ERROR_INSIDE)
                yield f'{f.GetReference()}.{p.GetNumber()}', ps
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            ps = pcbnew.SHAPE_POLY_SET()
            ps.NewOutline()
            for k in range(12):
                ps.Append(int(t.GetPosition().x + t.GetDrill() / 2 * math.cos(k * math.pi / 6)),
                          int(t.GetPosition().y + t.GetDrill() / 2 * math.sin(k * math.pi / 6)))
            yield 'via', ps


def bodies(b):
    for f in b.GetFootprints():
        bb = None
        for g in f.GraphicalItems():
            if g.GetLayer() == FAB and g.GetClass() == 'PCB_SHAPE':
                if bb is None:
                    bb = g.GetBoundingBox()
                else:
                    bb.Merge(g.GetBoundingBox())
        if bb is not None:
            yield f.GetReference(), bb


def area(ps):
    return ps.Area() / 1e12


def overlap(a, c):
    if not a.BBox().Intersects(c.BBox()):
        return 0.0
    x = pcbnew.SHAPE_POLY_SET(a)
    x.BooleanIntersection(c)
    return area(x)


def marks(b):
    """footprint pin 1 triangles, dots and plus signs: (ref, polygon)"""
    for f in b.GetFootprints():
        for g in f.GraphicalItems():
            if g.GetLayer() == SILK and g.GetClass() == 'PCB_SHAPE' and f.GetReference() not in ('LOGO1',) + tuple(DOTS) + tuple(ONES):
                bb = g.GetBoundingBox()
                if g.GetShape() in (pcbnew.SHAPE_T_POLY, pcbnew.SHAPE_T_CIRCLE) and mm(bb.GetWidth()) < 1.3 and f.GetReference()[0] in 'UQJ':
                    yield f.GetReference(), g, silk_poly(g)


def check(b):
    texts = [(r, g, silk_poly(g)) for r, g in silk_items(b) if hasattr(g, 'GetText')]
    ops, bod = list(openings(b)), list(bodies(b))
    n = 0
    for ref, g, ps in marks(b):
        n += 1
        full = area(ps) or 1e-9
        why = [f'text "{t.GetText()}" {overlap(ps, q) / full:.0%}' for _, t, q in texts if overlap(ps, q) > 0.03 * full]
        why += [f'{k} {overlap(ps, q) / full:.0%}' for k, q in ops if overlap(ps, q) > 0.03 * full]
        why += [f'under {r}' for r, bb in bod if r != ref and bb.Intersects(g.GetBoundingBox())]
        if why:
            print('covered:', ref, why)
    print(n, 'triangle and dot marks checked')


def main():
    b = pcbnew.LoadBoard(PCB)
    if '--check' in sys.argv:
        return check(b)
    if any(d.GetClass() == 'PCB_GROUP' and d.GetName() == 'PIN1' for d in b.Groups()):
        sys.exit('this board already has the marks')
    grp = pcbnew.PCB_GROUP(b)
    grp.SetName('PIN1')
    b.Add(grp)
    silk = [silk_poly(g) for _, g in silk_items(b)]
    ops, bod = [q for _, q in openings(b)], list(bodies(b))
    edge = b.GetBoardEdgesBoundingBox()
    edge.Inflate(-iu(0.6))
    # pin 1 must stay the nearest pad, so that nobody reads the mark as belonging to a neighbour
    pads = [(f.GetReference(), p.GetNumber(), p) for f in b.GetFootprints() for p in f.Pads() if p.IsOnLayer(pcbnew.F_Cu)]
    left = []
    for ref in ONES + DOTS:
        f = b.FindFootprintByReference(ref)
        p1 = next(p for p in f.Pads() if p.GetNumber() == '1')
        c, own = p1.GetPosition(), p1.GetBoundingBox()
        near = [p for r, n, p in pads if (r, n) != (ref, '1') and abs(p.GetPosition().x - c.x) < iu(12) and abs(p.GetPosition().y - c.y) < iu(12)]
        done = False
        for size, th in ((1.0, 0.15), (0.8, 0.12)) if ref in ONES else ((DOT_R, 0), (0.2, 0)):
            hw, hh = (size * 0.32, size * 0.55) if ref in ONES else (size, size)
            spots = []
            for i in range(-int(REACH / .1), int(REACH / .1) + 1):
                for j in range(-int(REACH / .1), int(REACH / .1) + 1):
                    x, y = c.x + iu(i * .1), c.y + iu(j * .1)
                    dx = max(own.GetLeft() - x, x - own.GetRight(), 0)
                    dy = max(own.GetTop() - y, y - own.GetBottom(), 0)
                    # straight beside pin 1 beats diagonal
                    spots.append((math.hypot(dx, dy) + 0.15 * min(abs(i), abs(j)) * .1, x, y))
            for d, x, y in sorted(spots):
                box = pcbnew.BOX2I(pcbnew.VECTOR2I(int(x - iu(hw)), int(y - iu(hh))), pcbnew.VECTOR2I(iu(2 * hw), iu(2 * hh)))
                if not edge.Contains(box) or any(bb.Intersects(box) for _, bb in bod):
                    continue
                big = pcbnew.BOX2I(box.GetPosition(), box.GetSize())
                big.Inflate(iu(0.12))
                sq = pcbnew.SHAPE_POLY_SET()
                sq.NewOutline()
                for qx, qy in ((big.GetLeft(), big.GetTop()), (big.GetRight(), big.GetTop()), (big.GetRight(), big.GetBottom()), (big.GetLeft(), big.GetBottom())):
                    sq.Append(qx, qy)
                if any(overlap(sq, q) > 0 for q in ops) or any(overlap(sq, q) > 0 for q in silk):
                    continue
                here = pcbnew.VECTOR2I(int(x), int(y))

                def dist(p):
                    bb = p.GetBoundingBox()
                    return math.hypot(max(bb.GetLeft() - here.x, here.x - bb.GetRight(), 0), max(bb.GetTop() - here.y, here.y - bb.GetBottom(), 0))
                if any(dist(p) < dist(p1) for p in near):
                    continue
                if ref in ONES:
                    m = pcbnew.PCB_TEXT(b)
                    m.SetText('1')
                    m.SetTextSize(pcbnew.VECTOR2I(iu(size), iu(size)))
                    m.SetTextThickness(iu(th))
                else:
                    m = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_CIRCLE)
                    m.SetFilled(True)
                    m.SetWidth(0)
                    m.SetCenter(here)
                    m.SetEnd(pcbnew.VECTOR2I(here.x + iu(size), here.y))
                m.SetLayer(SILK)
                if ref in ONES:
                    m.SetPosition(here)
                b.Add(m)
                grp.AddItem(m)
                silk.append(silk_poly(m))
                print(ref, 'at', (round(mm(x), 2), round(mm(y), 2)), 'size', size, f'{mm(dist(p1)):.2f} mm from pin 1')
                done = True
                break
            if done:
                break
        if not done:
            left.append(ref)
    print('NO ROOM:', left)
    pcbnew.SaveBoard(PCB, b)


main()
