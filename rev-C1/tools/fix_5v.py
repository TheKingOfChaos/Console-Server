"""Wide copper for the Pi's 5 V on Rev C1 and Rev D: tools/fix_5v.py in.kicad_pcb out.kicad_pcb

Up to Rev D the only copper from R10 to Q1 was one 0.15 mm trace (83 mm, about 0.27 ohm), because signals cut the
5 V area on In2, and Q1's output reached J2 through one via and 0.6 mm on In2 (0.015 mm thick). This puts 5 V areas on
B.Cu (R10 to Q1) and on F.Cu and B.Cu (Q1 to J2), adds vias, and moves PI_SDA, PI_SCL, PI3.3 and LED_A out of the way.
No part moves. Run it once per board. Check with tools/rail_path.py and tools/rail_solve.py.
"""
import collections, heapq, sys
import numpy as np
import pcbnew
SRC, OUT = sys.argv[1:3]
F, I1, I2, B = pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu
mm = pcbnew.FromMM; O = 30.0
P = lambda x, y: pcbnew.VECTOR2I(mm(float(x) + O), mm(float(y) + O))
U = lambda v: (v.x / 1e6 - O, v.y / 1e6 - O)
b = pcbnew.LoadBoard(SRC); done = collections.Counter()
assert not any(z.GetZoneName() == 'P5V_MAIN_B' for z in b.Zones()), 'this board has the fix already'
for z in b.Zones():
    z.UnFill()                      # else new vias take the net of the old fill they land in

# 1. what goes: the thin 5 V trace, Q1's thin output on In2, and the four signals that cross the new areas
near = lambda p, q: abs(p[0] - q[0]) < .02 and abs(p[1] - q[1]) < .02
GO = [('+5V', B, [(71.66, 54.74), (54.41, 37.49), (54.36, 37.49), (54.26, 37.39), (54.16, 37.39), (54.11, 37.34), (53.61, 37.34), (48.46, 32.19)]),
      ('PI_5V', I2, [(131.9, 57.93), (134.14, 57.93), (136.47, 57.93)]),
      ('PI_SDA', I2, [(133.13, 55.93)]), ('PI_SDA', None, [(133.13, 55.93)]), ('PI_SDA', F, [(134.08, 57.98)]),
      ('PI_SCL', F, [(136.38, 52.7), (136.38, 57.27), (138.36, 59.25), (138.36, 66.42)]),
      ('PI3.3', B, [(129.63, 65.2), (135.23, 59.6)]),
      ('/Housekeeping MCU/LED_A', B, [(132.24, 55.27), (132.24, 57.77)]), ('/Housekeeping MCU/LED_A', None, [(131.64, 59.22)]),
      ('/Housekeeping MCU/LED_A', I2, [(131.54, 59.12), (131.56, 59.1), (138.44, 59.1)])]
used = set()
for t in list(b.GetTracks()):
    via = t.GetClass() == 'PCB_VIA'
    for net, l, pts in GO:
        if t.GetNetname() == net and (l is None if via else l == t.GetLayer()):
            hit = [q for q in pts if near(U(t.GetStart()), q) or near(U(t.GetEnd()), q)]
            if hit:
                used |= {(net, l, q) for q in hit}; done['removed ' + net] += 1; b.Delete(t); break
want = {(n, l, q) for n, l, ps in GO for q in ps}
assert used == want, f'not the expected board, not found: {want - used}'

# 2. the areas. H5 and H7 carry the Pi's standoffs, so the areas keep away from the screw heads (2.5 mm radius)
MAIN = [(47.7, 22.4), (54, 22.4), (58, 24), (72, 38), (88, 53.6), (127.6, 53.6), (127.6, 58.6), (132.0, 58.6), (132.0, 63.2), (128, 67),
        (95, 67), (91, 63), (91, 58.3), (73, 58.3), (52, 37.3), (47.7, 32.8)]
PI_F = [(127.75, 54.7), (132.6, 54.7), (134.0, 57.3), (136.7, 57.3), (136.7, 53.2), (139.1, 53.2), (139.1, 58.9), (133.2, 58.9), (132.3, 58.1), (127.75, 58.1)]
PI_B = [(127.9, 54.7), (134.0, 54.7), (134.0, 57.3), (136.7, 57.3), (136.7, 53.2), (139.1, 53.2), (139.1, 58.9), (132.4, 58.9), (132.3, 58.3), (127.9, 58.3)]
def outline(z, pts):
    z.Outline().RemoveAllContours()
    for x, y in pts:
        z.AppendCorner(P(x, y), -1)
for z in b.Zones():                 # the old areas at both ends, made larger
    if z.GetZoneName() == 'P5V_OUT_F':
        outline(z, [(43.3, 22.14), (53.6, 22.14), (53.6, 27.94), (43.3, 27.94)]); done['larger area'] += 1
    elif z.GetZoneName() == 'P5V_DIODE_F':
        outline(z, [(122.8, 55.9), (127.5, 55.9), (127.5, 58.75), (131.7, 58.75), (131.7, 63.6), (122.8, 63.6)]); done['larger area'] += 1
    elif z.GetNetname() == 'PI_5V' and z.GetFirstLayer() == F:
        z.SetZoneName('PI_5V_F'); outline(z, PI_F); done['larger area'] += 1
assert done['larger area'] == 3
for net, name, pts in (('+5V', 'P5V_MAIN_B', MAIN), ('PI_5V', 'PI_5V_B', PI_B)):
    z = pcbnew.ZONE(b); z.SetLayer(B); z.SetNet(b.FindNet(net)); z.SetZoneName(name); z.SetAssignedPriority(9)
    outline(z, pts); z.SetLocalClearance(mm(0.3)); z.SetMinThickness(mm(0.25)); z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL); b.Add(z)

# 3. the four signals again, on a 0.1 mm grid: free on In2, not through the new areas
R = 0.1; X0, Y0, X1, Y1 = 118.0, 46.0, 147.0, 71.0; NX, NY = int((X1 - X0) / R) + 1, int((Y1 - Y0) / R) + 1
YY, XX = np.mgrid[0:NY, 0:NX] * R; XX = XX + X0; YY = YY + Y0; LAY = (F, I2, B)
def capsule(a, c, r):
    dx, dy = c[0] - a[0], c[1] - a[1]; d = dx * dx + dy * dy
    k = np.clip(((XX - a[0]) * dx + (YY - a[1]) * dy) / d, 0, 1) if d else 0
    return (XX - a[0] - k * dx) ** 2 + (YY - a[1] - k * dy) ** 2 < r * r
def inside(pts, g):
    m = np.zeros_like(XX, bool); s = np.zeros_like(m)
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        m |= capsule((x1, y1), (x2, y2), g)
        if y1 != y2:
            s ^= ((y1 > YY) != (y2 > YY)) & (XX < (x2 - x1) * (YY - y1) / (y2 - y1) + x1)
    return m | s
def blocked(net, r, gap=0.17):
    """per layer: where the centre of round copper with radius r may not be"""
    m = [np.zeros_like(XX, bool) for _ in LAY]
    for f in b.GetFootprints():
        for p in f.Pads():
            q = p.GetBoundingBox(); hole = p.HasHole(); npth = p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH
            g = r + (1.15 if npth and p.GetDrillSize().x == mm(2.7) else max(gap, 0.25) if npth else gap)
            a, c = U(q.GetOrigin()), U(q.GetEnd())
            for i, l in enumerate(LAY):
                if (p.IsOnLayer(l) or hole) and p.GetNetname() != net:
                    m[i] |= (XX > a[0] - g) & (XX < c[0] + g) & (YY > a[1] - g) & (YY < c[1] + g)
    for t in b.GetTracks():
        if t.GetNetname() != net:
            v = t.GetClass() == 'PCB_VIA'; w = (t.GetWidth(F) if v else t.GetWidth()) / 2e6
            for i, l in enumerate(LAY):
                if v or t.GetLayer() == l:
                    m[i] |= capsule(U(t.GetStart()), U(t.GetEnd()), w + r + gap)
    if net not in ('+5V', 'PI_5V'):
        m[0] |= inside(PI_F, r + 0.3); m[2] |= inside(PI_B, r + 0.3) | inside(MAIN, r + 0.3)
    return m
def holes(r):
    m = np.zeros_like(XX, bool)     # drill to drill 0.25 mm, any net; no via in a pad
    for t in b.GetTracks():
        if t.GetClass() == 'PCB_VIA':
            m |= capsule(U(t.GetPosition()), U(t.GetPosition()), t.GetDrillValue() / 2e6 + r + 0.27)
    for f in b.GetFootprints():
        for p in f.Pads():
            q = p.GetBoundingBox(); a, c = U(q.GetOrigin()), U(q.GetEnd()); g = r + 0.27
            m |= (XX > a[0] - g) & (XX < c[0] + g) & (YY > a[1] - g) & (YY < c[1] + g)
    return m
def add_via(net, x, y, d, h):
    v = pcbnew.PCB_VIA(b); v.SetPosition(P(x, y)); v.SetWidth(mm(d)); v.SetDrill(mm(h)); v.SetNet(b.FindNet(net)); b.Add(v)
def route(net, width, start, sl, end, el):
    bl = blocked(net, width / 2); vb = blocked(net, 0.25); nov = vb[0] | vb[1] | vb[2] | holes(0.125)
    cell = lambda p: (round((p[0] - X0) / R), round((p[1] - Y0) / R))
    s, e = cell(start), cell(end); cost = {}; prev = {}; q = []
    for l in sl:
        cost[(l, *s)] = 0; heapq.heappush(q, (0, (l, *s)))
    while q:
        c, n = heapq.heappop(q); l, x, y = n
        c = cost[n]
        if (x, y) == e and l in el:
            break
        if n in prev and prev[n][1]:
            continue
        prev[n] = (prev.get(n, (None,))[0], True)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            u, w = x + dx, y + dy
            if 0 <= u < NX and 0 <= w < NY and not bl[l][w, u]:
                pn = prev[n][0]; turn = 0.3 if pn and pn[0] == l and (x - pn[1], y - pn[2]) != (dx, dy) else 0
                k = c + (1.4142 if dx and dy else 1) * (1.0 if l != 0 else 1.1) + turn
                if k < cost.get((l, u, w), 1e9):
                    cost[(l, u, w)] = k; prev[(l, u, w)] = (n, False)
                    heapq.heappush(q, (k + 1.0 * max(abs(u - e[0]), abs(w - e[1])), (l, u, w)))
        if not nov[y, x]:
            for m in range(3):
                if m != l and c + 12 < cost.get((m, x, y), 1e9):
                    cost[(m, x, y)] = c + 12; prev[(m, x, y)] = (n, False)
                    heapq.heappush(q, (c + 12 + max(abs(x - e[0]), abs(y - e[1])), (m, x, y)))
    else:
        raise SystemExit(f'no way found for {net}')
    path = [n]
    while prev[n][0]:
        n = prev[n][0]; path.append(n)
    path.reverse(); at = lambda k: start if k == 0 else end if k == len(path) - 1 else (X0 + path[k][1] * R, Y0 + path[k][2] * R)
    i = nv = 0; length = 0
    while i < len(path) - 1:
        if path[i][0] != path[i + 1][0]:
            add_via(net, *at(i), 0.5, 0.25); nv += 1; i += 1; continue
        d = (path[i + 1][1] - path[i][1], path[i + 1][2] - path[i][2]); j = i + 1
        while j + 1 < len(path) and path[j + 1][0] == path[i][0] and (path[j + 1][1] - path[j][1], path[j + 1][2] - path[j][2]) == d:
            j += 1
        t = pcbnew.PCB_TRACK(b); t.SetStart(P(*at(i))); t.SetEnd(P(*at(j))); t.SetWidth(mm(width)); t.SetLayer(LAY[path[i][0]]); t.SetNet(b.FindNet(net)); b.Add(t)
        length += t.GetLength() / 1e6; i = j
    print(f'  {net}: {length:.1f} mm, {nv} vias')
ALL = (0, 1, 2)
route('PI3.3', 0.3, (135.23, 56.63), ALL, (129.15, 65.2), ALL)
route('PI_SDA', 0.2, (135.23, 54.09), ALL, (135.23, 67.09), (0,))
route('PI_SCL', 0.2, (135.23, 51.55), ALL, (135.23, 69.55), (0,))
route('/Housekeeping MCU/LED_A', 0.2, (128.79, 48.32), ALL, (142.51, 63.16), ALL)

# 4. vias between the areas: net, box, most
for net, (x0, y0, x1, y1), most in (('+5V', (48.2, 22.8, 53.2, 27.5), 14), ('+5V', (124.2, 59.0, 131.5, 63.2), 12), ('PI_5V', (132.4, 57.2, 138.6, 58.5), 5)):
    X0, Y0 = x0, y0; NX, NY = int((x1 - x0) / R) + 1, int((y1 - y0) / R) + 1
    YY, XX = np.mgrid[0:NY, 0:NX] * R; XX = XX + X0; YY = YY + Y0
    m = blocked(net, 0.3, 0.2); no = m[0] | m[1] | m[2] | holes(0.15); k = 0
    for i in np.lexsort((XX.ravel(), YY.ravel())):
        iy, ix = divmod(int(i), NX)
        if k < most and not no[iy, ix]:
            add_via(net, XX[iy, ix], YY[iy, ix], 0.6, 0.3); no |= capsule((XX[iy, ix], YY[iy, ix]), (XX[iy, ix], YY[iy, ix]), 0.95); k += 1
    done['new vias ' + net] += k
pcbnew.SaveBoard(OUT, b); b = pcbnew.LoadBoard(OUT); pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(OUT, b); print(' ', dict(done))
