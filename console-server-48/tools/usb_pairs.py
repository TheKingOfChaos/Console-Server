"""Lay the seven USB 480 Mbit/s pairs (upstream and hub to CH348L) as coupled 90 ohm pairs.

Run on the placed board after revd_copper.py: tools/usb_pairs.py [board]
Each pair is found as one centre line on F.Cu over the solid In1 ground plane, then split into D+ and D-.
Only cluster 1 changes layer: it passes under the upstream pair on B.Cu for 10 mm.
"""
import heapq, math, os, sys
import numpy as np
import pcbnew
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from build_pcb import W, H, OX, OY  # noqa: E402
P = os.path.dirname(HERE)
PCB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(P, 'console-server-48.kicad_pcb')
TW, GAP, CLR, R = 0.16, 0.15, 0.17, 0.1
HALF = (TW + GAP) / 2
NEED = HALF + TW / 2 + CLR
b = pcbnew.LoadBoard(PCB)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from power_paths_shapes import SCREWS  # noqa: E402
F = {f.GetReference(): f for f in b.GetFootprints()}
MM = pcbnew.FromMM
V = lambda p: pcbnew.VECTOR2I(MM(p[0] + OX), MM(p[1] + OY))
bm = lambda v: (v.x / 1e6 - OX, v.y / 1e6 - OY)
NX, NY = int(W / R) + 1, int(H / R) + 1
free = np.ones((NY, NX), bool)


def block(ax, ay, bx, by, hw, g=NEED):
    """a capsule from a to b, half width hw, kept g away from a centre line"""
    r = hw + g
    x0, x1 = max(0, int((min(ax, bx) - r) / R)), min(NX - 1, int((max(ax, bx) + r) / R) + 1)
    y0, y1 = max(0, int((min(ay, by) - r) / R)), min(NY - 1, int((max(ay, by) + r) / R) + 1)
    if x1 < x0 or y1 < y0:
        return
    Y, X = np.mgrid[y0:y1 + 1, x0:x1 + 1] * R
    dx, dy = bx - ax, by - ay; d = dx * dx + dy * dy
    k = np.clip(((X - ax) * dx + (Y - ay) * dy) / d, 0, 1) if d else 0
    free[y0:y1 + 1, x0:x1 + 1] &= (X - ax - k * dx) ** 2 + (Y - ay - k * dy) ** 2 >= r * r


def box(x0, y0, x1, y1, g=NEED):
    free[max(0, int((y0 - g) / R + 1)):max(0, int((y1 + g) / R) + 1), max(0, int((x0 - g) / R + 1)):max(0, int((x1 + g) / R) + 1)] = False


free[:12] = free[-12:] = False; free[:, :12] = free[:, -12:] = False
for f in b.GetFootprints():
    for p in f.Pads():
        if p.IsOnLayer(pcbnew.F_Cu) or p.GetDrillSize().x:
            z = p.GetBoundingBox()
            box(z.GetLeft() / 1e6 - OX, z.GetTop() / 1e6 - OY, z.GetRight() / 1e6 - OX, z.GetBottom() / 1e6 - OY,
                NEED + (0.15 if '24V' in p.GetNetname() else 0.05))
for x, y in SCREWS:
    block(x, y, x, y, 2.6, 0.25)       # half a pair is 0.235 mm
for t in b.GetTracks():
    if t.GetClass() == 'PCB_VIA' or t.GetLayer() == pcbnew.F_Cu:
        block(*bm(t.GetStart()), *bm(t.GetEnd()), t.GetWidth(pcbnew.F_Cu) / 2e6 if t.GetClass() == 'PCB_VIA' else t.GetWidth() / 2e6)
for z in b.Zones():
    if z.GetFirstLayer() == pcbnew.F_Cu:
        q = z.GetBoundingBox(); box(q.GetLeft() / 1e6 - OX, q.GetTop() / 1e6 - OY, q.GetRight() / 1e6 - OX, q.GetBottom() / 1e6 - OY, NEED + 0.2)
DIR = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]


def search(a, da, z, dz):
    """45 degree path from a (leaving in direction da) to z (arriving in direction dz), turns cost 1.5 mm"""
    s, e = (round(a[0] / R), round(a[1] / R)), (round(z[0] / R), round(z[1] / R))
    for q, n in ((s, 'start'), (e, 'end')):
        assert free[q[1], q[0]], (n, q[0] * R, q[1] * R, 'blocked')
    def h(x, y):
        dx, dy = abs(x - e[0]), abs(y - e[1])
        return max(dx, dy) + 0.4142 * min(dx, dy)
    ff = free.tolist(); best = {(s[0], s[1], da): 0}; came = {}
    todo = [(h(*s), 0, s[0], s[1], da)]
    while todo:
        _, g, x, y, d = heapq.heappop(todo)
        if g > best.get((x, y, d), 1e9):
            continue
        if (x, y) == e and d == dz:
            k, out = (x, y, d), []
            while k in came:
                out.append(k); k = came[k]
            out.append(k); pts = [(q[0] * R, q[1] * R) for q in out[::-1]]
            return [p for i, p in enumerate(pts) if i in (0, len(pts) - 1) or
                    abs((pts[i + 1][0] - p[0]) - (p[0] - pts[i - 1][0])) + abs((pts[i + 1][1] - p[1]) - (p[1] - pts[i - 1][1])) > 1e-6]
        for t in (0, 1, -1):
            nd = (d + t) % 8; dx, dy = DIR[nd]; nx, ny = x + dx, y + dy
            if 0 <= nx < NX and 0 <= ny < NY and ff[ny][nx]:
                ng = g + (1.4142 if dx and dy else 1) + (15 if t else 0)
                if ng < best.get((nx, ny, nd), 1e9):
                    best[nx, ny, nd] = ng; came[nx, ny, nd] = (x, y, d)
                    heapq.heappush(todo, (ng + h(nx, ny), ng, nx, ny, nd))
    raise SystemExit('no way through')


def offset(pts, o):
    """pts moved o to the right-hand side of travel (y points down)"""
    out = []
    for i, p in enumerate(pts):
        n = []
        for q, r in ((i - 1, i), (i, i + 1)):
            if q >= 0 and r < len(pts):
                dx, dy = pts[r][0] - pts[q][0], pts[r][1] - pts[q][1]; m = math.hypot(dx, dy); n.append((-dy / m, dx / m))
        a, c = n[0], n[-1]; k = 1 + a[0] * c[0] + a[1] * c[1]
        out.append((p[0] + o * (a[0] + c[0]) / k, p[1] + o * (a[1] + c[1]) / k))
    return out


def draw(net, pts, layer=pcbnew.F_Cu, w=TW, lock=True):
    for p, q in zip(pts, pts[1:]):
        if math.dist(p, q) < 1e-6:
            continue
        t = pcbnew.PCB_TRACK(b); t.SetStart(V(p)); t.SetEnd(V(q)); t.SetWidth(MM(w)); t.SetLayer(layer)
        t.SetNet(b.FindNet(net)); t.SetLocked(lock); b.Add(t)
        if layer == pcbnew.F_Cu:
            block(*p, *q, w / 2)


def via(net, p, lock=True):
    v = pcbnew.PCB_VIA(b); v.SetPosition(V(p)); v.SetWidth(MM(0.5)); v.SetDrill(MM(0.25)); v.SetNet(b.FindNet(net)); v.SetLocked(lock)
    b.Add(v); block(*p, *p, 0.25)


def pad(ref, n):
    return bm(next(p for p in F[ref].Pads() if p.GetNumber() == str(n)).GetPosition())


def lay(dp, dm, a, da, z, dz, sp, sm, ep, em, side=1, first=None):
    """centre line a to z, D+ on the right-hand side; sp/sm and ep/em are the points to join at each end"""
    c = search(a, da, z, dz)
    if first:      # a straight start before the first bend
        c = [first] + c
    draw(dp, [sp] + offset(c, HALF * side) + [ep]); draw(dm, [sm] + offset(c, -HALF * side) + [em])
    print(dp, 'centre line', round(sum(math.dist(p, q) for p, q in zip(c, c[1:])), 1), 'mm,', len(c) - 2, 'bends', flush=True)


# upstream, connector end: both plug directions joined at J1, then straight through the ESD part U46
UP, UM, VB = '/USB hub/USB_UP_DP', '/USB hub/USB_UP_DM', '/USB hub/VBUS_UP'
draw(UP, [(181.25, 8.24), (181.25, 7.2), (180.25, 7.2), (180.25, 12.3), (180.5, 12.55), (180.5, 14.9)])
draw(UM, [(180.75, 8.24), (180.75, 9.3), (181.75, 9.3)]); draw(UM, [(181.75, 8.24), (181.75, 12.3), (181.5, 12.55), (181.5, 14.9)])
draw(VB, [(181.0, 13.12), (181.0, 12.05)]); via(VB, (181.0, 12.05))
draw('GND', [(181.0, 13.88), (181.0, 14.85)]); via('GND', (181.0, 14.85))
for i in range(25):       # vias under the hub's thermal pad, 5 x 5 at 1 mm
    via('GND', (195.0 + i % 5 - 2, 25.0 + i // 5 - 2))
S6, D8 = 30.4, 85.6
for c, (pp, pm) in ((6, (11, 12)), (5, (8, 9)), (4, (6, 7)), (3, (3, 4)), (2, (1, 2))):
    a, d, e, g = pad('U40', pp), pad('U40', pm), pad(f'U{c}', 93), pad(f'U{c}', 92)
    lay(f'USB_C{c}_DP', f'USB_C{c}_DM', ((a[0] + d[0]) / 2, S6), 2, ((e[0] + g[0]) / 2, D8), 2, a, d, e, g)
a, d = pad('U40', 59), pad('U40', 58)
ep, em = (180.5, 14.9), (181.5, 14.9)
lay(UP, UM, (181.0, 17.0), 2, (189.6, (a[1] + d[1]) / 2), 0, ep, em, a, d, first=(181.0, 16.1))
# cluster 1: down inside the hub's pad ring, 10 mm on B.Cu, up again left of the upstream pair
a, d, e, g = pad('U40', 53), pad('U40', 54), pad('U1', 93), pad('U1', 92)
DP, DM = 'USB_C1_DP', 'USB_C1_DM'
for n, q, y in ((DP, a, 23.15), (DM, d, 23.85)):
    s = -1 if n == DP else 1
    draw(n, [q, (191.2, q[1]), (191.5, y)]); via(n, (191.5, y))
    draw(n, [(191.5, y), (190.9, 23.5 + s * HALF), (181.6, 23.5 + s * HALF), (181.0, y)], pcbnew.B_Cu); via(n, (181.0, y))
for y in (22.3, 24.7):
    via('GND', (181.0, y))
lay(DP, DM, (180.1, 23.5), 4, ((e[0] + g[0]) / 2, D8), 2, (181.0, 23.15), (181.0, 23.85), e, g)
pcbnew.SaveBoard(PCB, b)
