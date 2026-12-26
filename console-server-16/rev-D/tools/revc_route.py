"""Rev C: route the new connections with the grid maze router (tools/maze.py), one per process.

    python3 tools/revc_route.py            all connections in order, each in a fresh process
    python3 tools/revc_route.py NAME       one connection

A connection either joins two points, or joins a start point to the nearest existing copper
of its net (pads and tracks, outside an excluded circle around the new parts).
"""
import math
import os
import subprocess
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import maze  # noqa: E402

PCB = os.path.join(os.path.dirname(HERE), 'usb-console-server.kicad_pcb')
F, I2, B = pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu
ALL = [F, I2, B]
SIG = dict(width=0.15, via=(0.5, 0.25), clearance=0.15)
PWR = [dict(width=w, via=v, clearance=0.3) for w, v in ((0.8, (0.8, 0.4)), (0.6, (0.6, 0.3)), (0.5, (0.6, 0.3)))]
SIG24 = [dict(width=0.15, via=(0.5, 0.25), clearance=c) for c in (0.3, 0.2)]  # signals near +24V copper
P5 = dict(width=0.2, via=(0.5, 0.25), clearance=0.15)


def pad(b, ref, num):
    p = next(p for p in b.FindFootprintByReference(ref).Pads() if p.GetNumber() == num)
    pos = (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y))
    return pos, [l for l in ALL if p.IsOnLayer(l)]


def local(b, ref, x):
    """A point on the axis of a rotated two-terminal footprint, x mm from its centre (pad 1 at -x)."""
    f = b.FindFootprintByReference(ref)
    a = math.radians(f.GetOrientationDegrees())
    cx, cy = pcbnew.ToMM(f.GetPosition().x), pcbnew.ToMM(f.GetPosition().y)
    return (round(cx + x * math.cos(a), 4), round(cy - x * math.sin(a), 4))


# name: (net, start (ref, pad) | (ref, axis offset) | point, goal (ref, pad) | ('net', exclude centre, radius, box), opts)
CONNS = [
    ('isns5_p', '/Power/ISNS5_P', ('R10', -2.0), ('U23', '1'), SIG),
    ('isns5_n', '/Power/ISNS5_N', ('R10', 2.0), ('U23', '2'), SIG),
    ('isns33_p', '/Power/ISNS33_P', ('R11', -0.6), ('U24', '1'), SIG),
    ('isns33_n', '/Power/ISNS33_N', ('R11', 0.6), ('U24', '2'), SIG),
    ('rev24', '/Power/24V_REV', (59.6, 93.71), ('R68', '1'), PWR),
    ('out24', '+24V', ('R68', '4'), ('net', (79.5, 89.0), 3.0, (70, 81, 100, 85)), PWR),
    ('sda', 'INA_SDA', ('U35', '4'), ('net', (80.2, 93.8), 4.0, None), SIG24),
    ('scl', 'INA_SCL', ('U35', '5'), ('net', (80.2, 93.8), 4.0, None), SIG24),
    ('vs', '+3V3_MCU', ('C175', '1'), ('net', (80.2, 93.8), 4.5, None), SIG24),
    ('pitx', '/Pi/UPDI_PITX', ('J2', '32'), ('R69', '1'), SIG),
    ('updi', 'UPDI', ('J2', '33'), ('R69', '2'), SIG),
    ('updi2', 'UPDI', ('R69', '2'), ('net', (168.0, 46.5), 4.0, None), SIG),
    # +5V copper that used to pass through U23 pin 2 (now ISNS5_N): TP3 and the B.Cu feed via
    ('p5_tp3', '+5V', ('TP3', '1'), (71.45, 70.075, 'all'), P5),
    ('p5_link', '+5V', (71.45, 70.075, 'all'), (78.412, 62.138, 'all'), P5),
]


def endpoint(b, spec):
    if len(spec) == 3:                         # (x, y, 'all'): a via
        return spec[:2], ALL, spec[:2]
    if isinstance(spec[0], (int, float)):
        return spec, [F], None
    ref, k = spec
    if isinstance(k, (int, float)):
        return local(b, ref, k), [F], None
    pos, layers = pad(b, ref, k)
    return pos, layers, pos


def net_points(b, net, centre, radius, box):
    pts = []

    def keep(x, y):
        if math.dist((x, y), centre) < radius:
            return False
        return box is None or (box[0] <= x <= box[2] and box[1] <= y <= box[3])
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() == net:
                x, y = pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)
                if keep(x, y):
                    pts.append(((x, y), [l for l in ALL if p.IsOnLayer(l)]))
    for t in b.GetTracks():
        if t.GetNetname() != net:
            continue
        if t.Type() == pcbnew.PCB_VIA_T:
            x, y = pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y)
            if keep(x, y):
                pts.append(((x, y), ALL))
            continue
        if t.GetLayer() not in ALL:
            continue
        x1, y1 = pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y)
        x2, y2 = pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y)
        n = max(1, int(math.dist((x1, y1), (x2, y2)) / 0.5))
        for i in range(n + 1):
            x, y = x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n
            if keep(x, y):
                pts.append(((x, y), [t.GetLayer()]))
    return pts


def run(name):
    net, s, g, opts = next((c[1], c[2], c[3], c[4]) for c in CONNS if c[0] == name)
    for opt in (opts if isinstance(opts, list) else [opts]):
        if attempt(name, net, s, g, opt) == 0:
            return 0
    print(f'FAIL {name}')
    return 1


def smooth(b, net, res, opt):
    """String-pull each run: keep a corner only where the straight line past it would hit copper
    of another net (checked on the maze grid, at the route's own width and clearance)."""
    runs, vias = res
    out = []
    for layer, pts in runs:
        if len(pts) < 3:
            out.append((layer, pts))
            continue
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        g = maze.Grid(b, net, (min(xs) - 2, min(ys) - 2, max(xs) + 2, max(ys) + 2),
                      opt['width'], opt['clearance'], opt['via'][0])
        ends = (pts[0], pts[-1])

        def clear(a, c):
            n = max(2, int(math.dist(a, c) / (maze.RES / 2)))
            for k in range(n + 1):
                x, y = a[0] + (c[0] - a[0]) * k / n, a[1] + (c[1] - a[1]) * k / n
                if min(math.dist((x, y), e) for e in ends) < 0.2:
                    continue
                i, j = g.cell(x, y)
                if not (0 <= i < g.ny and 0 <= j < g.nx) or g.block[layer][i, j]:
                    return False
            return True
        new, i = [pts[0]], 0
        while i < len(pts) - 1:
            j = len(pts) - 1
            while j > i + 1 and not clear(pts[i], pts[j]):
                j -= 1
            new.append(pts[j])
            i = j
        out.append((layer, new))
    return out, vias


def attempt(name, net, s, g, opt):
    b = pcbnew.LoadBoard(PCB)
    start, sl, _ = endpoint(b, s)
    edge = b.GetBoardEdgesBoundingBox()
    board_box = (pcbnew.ToMM(edge.GetLeft()), pcbnew.ToMM(edge.GetTop()),
                 pcbnew.ToMM(edge.GetRight()), pcbnew.ToMM(edge.GetBottom()))
    kw = dict(width=opt['width'], clearance=opt['clearance'], via=opt['via'], board_box=board_box, via_cost=40)
    if g[0] == 'net':
        goals = net_points(b, net, g[1], g[2], g[3])
        if not goals:
            raise SystemExit(f'{name}: no copper of {net} to join')
        near = min(goals, key=lambda p: math.dist(p[0], start))
        far = max(math.dist(p[0], start) for p in goals)
        res = None
        for margin in (4.0, 8.0, 14.0):
            use = [p for p in goals if math.dist(p[0], start) < math.dist(near[0], start) + 2 * margin]
            res = maze.route(b, net, start, near[0], sl, near[1], margin=margin, extra_goals=use, **kw)
            if res:
                break
        goal, gl = None, None
    else:
        goal, gl, _ = endpoint(b, g)
        res = None
        for margin in (3.0, 6.0, 12.0):
            res = maze.route(b, net, start, goal, sl, gl, margin=margin, **kw)
            if res:
                break
    if not res:
        return 1
    res = smooth(b, net, res, opt)
    runs, vias = res
    maze.commit(b, net, res, width=opt['width'], via=opt['via'], start=start, goal=goal,
                start_layers=sl, goal_layers=gl)
    pcbnew.SaveBoard(PCB, b)
    length = sum(math.dist(a, c) for _, pts in runs for a, c in zip(pts, pts[1:]))
    print(f'OK {name} (w {opt["width"]}, clr {opt["clearance"]}): {len(runs)} runs on {sorted({pcbnew.LayerName(l) for l, _ in runs})}, '
          f'{len(vias)} vias, {length:.1f} mm')
    return 0


if __name__ == '__main__':
    if len(sys.argv) > 1:
        sys.exit(run(sys.argv[1]))
    bad = 0
    for c in CONNS:
        r = subprocess.run([sys.executable, __file__, c[0]], capture_output=True, text=True)
        print((r.stdout.strip().splitlines() or [f'{c[0]}: exit {r.returncode} {r.stderr[-300:]}'])[-1])
        bad += r.returncode != 0
    sys.exit(bad)
