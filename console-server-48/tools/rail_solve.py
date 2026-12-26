"""Resistance of a supply path and the current in its vias, solved on a 0.2 mm grid over all copper layers.
tools/rail_solve.py board net amps from.pad to.pad[,to.pad..]"""
import os, math, sys
import numpy as np
import pcbnew
f, net, amps, a, zs = sys.argv[1:6]; amps = float(amps); G = 0.2
RHO = 1.72e-5 * 1.2                                    # ohm mm, copper at about 70 C
b = pcbnew.LoadBoard(f); 'POURS_FILLED' in os.environ or pcbnew.ZONE_FILLER(b).Fill(b.Zones())
L = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]; T = [.035, .0152, .0152, .035]
pads = {f'{q.GetReference()}.{p.GetNumber()}': p for q in b.GetFootprints() for p in q.Pads() if p.GetNetname() == net}
poly = [pcbnew.SHAPE_POLY_SET() for _ in L]; vias = []
for i, l in enumerate(L):
    for p in pads.values():
        if p.IsOnLayer(l): p.TransformShapeToPolygon(poly[i], l, 0, 5000, pcbnew.ERROR_INSIDE)
    for t in b.GetTracks():
        if t.GetNetname() == net and (t.GetClass() == 'PCB_VIA' or t.GetLayer() == l): t.TransformShapeToPolygon(poly[i], l, 0, 5000, pcbnew.ERROR_INSIDE)
    for z in b.Zones():
        if z.GetNetname() == net and z.GetFirstLayer() == l: poly[i].BooleanAdd(z.GetFilledPolysList(l))
    poly[i].Simplify()
bb = [p.BBox() for p in poly if p.OutlineCount()]
x0, y0 = min(q.GetLeft() for q in bb) / 1e6, min(q.GetTop() for q in bb) / 1e6
nx, ny = int((max(q.GetRight() for q in bb) / 1e6 - x0) / G) + 2, int((max(q.GetBottom() for q in bb) / 1e6 - y0) / G) + 2
on = np.zeros((4, ny, nx), bool)
for i in range(4):
    for k in range(poly[i].OutlineCount()):
        u = poly[i].UnitSet(k); q = u.BBox()
        for y in range(max(0, int((q.GetTop() / 1e6 - y0) / G)), min(ny, int((q.GetBottom() / 1e6 - y0) / G) + 2)):
            for x in range(max(0, int((q.GetLeft() / 1e6 - x0) / G)), min(nx, int((q.GetRight() / 1e6 - x0) / G) + 2)):
                if u.Collide(pcbnew.VECTOR2I(int((x0 + x * G) * 1e6), int((y0 + y * G) * 1e6)), 0): on[i, y, x] = True
gx = np.stack([(on[i, :, 1:] & on[i, :, :-1]) * (T[i] / RHO) for i in range(4)])
gy = np.stack([(on[i, 1:] & on[i, :-1]) * (T[i] / RHO) for i in range(4)])
gz = []
def barrel(pos, d, name):
    x, y = round((pos.x / 1e6 - x0) / G), round((pos.y / 1e6 - y0) / G)
    ls = [i for i in range(4) if on[i, y, x]]; Z = [0, .21, 1.27, 1.5]
    for p, q in zip(ls, ls[1:]):
        gz.append((p, q, y, x, math.pi * d * .02 / (RHO * (Z[q] - Z[p])), name))
for t in b.GetTracks():
    if t.GetNetname() == net and t.GetClass() == 'PCB_VIA': barrel(t.GetPosition(), t.GetDrillValue() / 1e6, 'via')
for k, p in pads.items():
    if p.HasHole(): barrel(p.GetPosition(), p.GetDrillSize().x / 1e6, k)
zp, zq, zy, zx = [np.array([g[i] for g in gz], int) for i in range(4)]; zg = np.array([g[4] for g in gz])
def cells(name):
    p = pads[name]; c = np.zeros_like(on)
    for i, l in enumerate(L):
        if p.IsOnLayer(l):
            s = p.GetEffectiveShape(l); q = p.GetBoundingBox()
            for y in range(max(0, int((q.GetTop() / 1e6 - y0) / G)), min(ny, int((q.GetBottom() / 1e6 - y0) / G) + 2)):
                for x in range(max(0, int((q.GetLeft() / 1e6 - x0) / G)), min(nx, int((q.GetRight() / 1e6 - x0) / G) + 2)):
                    if s.Collide(pcbnew.VECTOR2I(int((x0 + x * G) * 1e6), int((y0 + y * G) * 1e6)), 0): c[i, y, x] = True
    return c & on
src = cells(a); dst = np.zeros_like(on)
for z in zs.split(','): dst |= cells(z)
BIG = 1e7; fix = (src | dst) * BIG
def A(v):
    r = fix * v
    d = gx * (v[:, :, 1:] - v[:, :, :-1]); r[:, :, 1:] += d; r[:, :, :-1] -= d
    d = gy * (v[:, 1:] - v[:, :-1]); r[:, 1:] += d; r[:, :-1] -= d
    if len(zg):
        d = zg * (v[zq, zy, zx] - v[zp, zy, zx]); np.add.at(r, (zq, zy, zx), d); np.add.at(r, (zp, zy, zx), -d)
    return r
D = fix + 1e-9; D[:, :, 1:] += gx; D[:, :, :-1] += gx; D[:, 1:] += gy; D[:, :-1] += gy
if len(zg): np.add.at(D, (zq, zy, zx), zg); np.add.at(D, (zp, zy, zx), zg)
rhs = src * BIG * 1.0; v = src * 1.0; r = rhs - A(v); z = r / D; p = z.copy(); rz = (r * z).sum(); r0 = 1.0
for it in range(12000):
    q = A(p); al = rz / (p * q).sum(); v += al * p; r -= al * q
    if it % 50 == 0 and np.abs(r).max() < 1e-4: break
    z = r / D; n = (r * z).sum(); p = z + n / rz * p; rz = n
def flow(m):                                             # current leaving the cells m
    d = gx * (v[:, :, 1:] - v[:, :, :-1]); e = gy * (v[:, 1:] - v[:, :-1])
    t = (d * (m[:, :, :-1].astype(int) - m[:, :, 1:])).sum() + (e * (m[:, :-1].astype(int) - m[:, 1:])).sum()
    return t + (zg * (v[zq, zy, zx] - v[zp, zy, zx]) * (m[zp, zy, zx].astype(int) - m[zq, zy, zx])).sum() if len(zg) else t
I = abs(flow(src)); s = amps / I
print(f'{net} {a} -> {zs}: {1000 / I:.2f} mOhm, {1000 * s:.0f} mV and {s * amps:.2f} W at {amps} A ({it} rounds; in = {I:.1f}, out = {abs(flow(dst)):.1f})')
c = sorted(zip(np.abs(zg * (v[zq, zy, zx] - v[zp, zy, zx])) * s, zx * G + x0 - 30, zy * G + y0 - 30, [g[5] for g in gz]), reverse=True)
print('  most in one via or pin:', [(round(float(i), 2), round(float(x), 1), round(float(y), 1), k) for i, x, y, k in c[:5]])
jx, jy = np.zeros_like(v), np.zeros_like(v)
jx[:, :, :-1] = np.abs(gx * (v[:, :, 1:] - v[:, :, :-1])); jy[:, :-1] = np.abs(gy * (v[:, 1:] - v[:, :-1]))
j = np.hypot(jx, jy) * s / G * ~(src | dst)
for i, nm in enumerate(('F.Cu', 'In1', 'In2', 'B.Cu')):
    if j[i].max() > 0.3:
        y, x = np.unravel_index(j[i].argmax(), j[i].shape); print(f'  {nm}: densest {j[i].max():.1f} A per mm width at ({x * G + x0 - 30:.1f}, {y * G + y0 - 30:.1f})')
