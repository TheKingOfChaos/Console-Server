"""Shortest distances on the finished board, measured from the copper itself, on each layer and seen through the board.
Run: python3 tools/measure.py"""
import collections
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
from build_pcb import ROOT
MAINS = re.compile(r'(^|/)(L[AB](_IN)?|N[AB]|L[FO]\d+)$')
b = pcbnew.LoadBoard(os.path.join(ROOT, 'power-16.kicad_pcb'))
S = collections.defaultdict(pcbnew.SHAPE_POLY_SET)
T = [q for f in b.GetFootprints() if f.GetReference() in ('T1', 'T2') for q in f.Pads()]


def group(n):
    s = n.split('/')[-1]
    if MAINS.search(n):
        k = s[1] if s[1] in 'AB' else 'A' if int(s[2:]) < 9 else 'B'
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
    if f.GetReference() in ('T1', 'T2'):
        box.BooleanAdd(f.GetCourtyard(pcbnew.F_CrtYd))
ctl = pcbnew.SHAPE_POLY_SET(S['control']); ctl.Append(S['bus']); ctl.Simplify()
far, near = pcbnew.SHAPE_POLY_SET(ctl), pcbnew.SHAPE_POLY_SET(ctl)
far.BooleanSubtract(box); near.BooleanIntersection(box)
allm = pcbnew.SHAPE_POLY_SET(S['mains A']); allm.Append(S['mains B']); allm.Simplify()
for x in S.values():
    x.Simplify()
print('both layers seen as one:')
print(f'  230 V to control side      {gap(allm, far):5.2f} mm   (target 8)')
print(f'  the same, under T1 and T2  {gap(allm, near):5.2f} mm   (target 5)')
print(f'  PE to control side         {gap(S["PE"], ctl):5.2f} mm')
print('  bus side to control side is only separation of the grounds, not 230 V: see the net class clearance')
