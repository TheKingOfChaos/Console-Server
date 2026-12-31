"""Shortest distances on the finished board, measured from the copper itself, on each layer and seen through the board.
Run: python3 tools/measure.py [board]"""
import collections
import os
import re
import sys
import pcbnew
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAINS = re.compile(r'(^|/)(L[A-D](_IN)?|N[A-D]|L[FO]\d+)$')
b = pcbnew.LoadBoard(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'power-32.kicad_pcb'))
S = collections.defaultdict(pcbnew.SHAPE_POLY_SET)
T = [q for f in b.GetFootprints() if f.GetReference() in ('T1', 'T2', 'T3', 'T4') for q in f.Pads()]


def group(n):
    s = n.split('/')[-1]
    if MAINS.search(n):
        k = s[1] if s[1] in 'ABCD' else 'ABCD'[(int(s[2:]) - 1) // 8]
        return 'mains ' + k
    return 'PE' if s == 'PE' else 'bus' if s.startswith('BUS') else 'control'


for i in list(b.GetPads()) + list(b.GetTracks()):
    if not i.GetNetname():
        continue
    for la in (pcbnew.F_Cu, pcbnew.B_Cu):
        if i.IsOnLayer(la):
            i.TransformShapeToPolygon(S[group(i.GetNetname())], la, 0, 5000, pcbnew.ERROR_OUTSIDE)
for z in b.Zones():
    S[group(z.GetNetname())].Append(z.GetFilledPolysList(z.GetLayer()))


def gap(p, q):
    """Largest distance at which the two groups do not touch, found by growing one of them."""
    lo, hi = 0, 12.0
    while hi - lo > .02:
        m = (lo + hi) / 2
        a = pcbnew.SHAPE_POLY_SET(p); a.Simplify(); a.Inflate(pcbnew.FromMM(m), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, 2000)
        a.BooleanIntersection(q)
        lo, hi = (lo, m) if a.OutlineCount() else (m, hi)
    return lo


box = pcbnew.SHAPE_POLY_SET()
for f in b.GetFootprints():
    if f.GetReference() in ('T1', 'T2', 'T3', 'T4'):
        box.BooleanAdd(f.GetCourtyard(pcbnew.F_CrtYd))
ctl = pcbnew.SHAPE_POLY_SET(S['control']); ctl.Append(S['bus']); ctl.Simplify()
far, near = pcbnew.SHAPE_POLY_SET(ctl), pcbnew.SHAPE_POLY_SET(ctl)
far.BooleanSubtract(box); near.BooleanIntersection(box)
allm = pcbnew.SHAPE_POLY_SET()
for x in 'ABCD':
    if 'mains ' + x in S:
        allm.Append(S['mains ' + x])
allm.Simplify()
for x in S.values():
    x.Simplify()
print('both layers seen as one:')
print(f'  230 V to control side      {gap(allm, far):5.2f} mm   (target 8)')
print(f'  the same, under T1 to T4   {gap(allm, near):5.2f} mm   (target 5)')
print(f'  PE to control side         {gap(S["PE"], ctl):5.2f} mm')
print('  bus side to control side is only separation of the grounds, not 230 V: see the net class clearance')
for p, q in ('AB', 'BC', 'CD'):
    if 'mains ' + q in S:
        print(f'  input {p} to input {q}         {gap(S["mains " + p], S["mains " + q]):5.2f} mm' + ('  or more' if gap(S['mains ' + p], S['mains ' + q]) > 11.9 else ''))
