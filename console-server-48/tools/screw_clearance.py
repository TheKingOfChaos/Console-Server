"""Clears the copper under the Pi's standoff screws: tools/screw_clearance.py in.kicad_pcb out.kicad_pcb
Made for the board routed on 2026-12-25, run once. The 5 V areas are cut back at H5 and H7, USB_C1 goes round H6, and
PI3.3, PI_SDA and PI_SCL go past H5 on In2. A new route gets the same from power_paths.py and usb_pairs.py.
"""
import os, sys
import pcbnew
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_pcb import P  # noqa: E402
from power_paths_shapes import P5, PI  # noqa: E402
SRC, OUT = sys.argv[1:3]; F, I2, B = pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu; VIA = None
b = pcbnew.LoadBoard(SRC); mm = pcbnew.FromMM
for z in b.Zones():
    z.UnFill()
    pts = {'P5V_MAIN_B': P5, 'PI_5V_B': PI, 'PI_5V_LINK_F': PI}.get(z.GetZoneName())
    if pts:
        z.Outline().RemoveAllContours()
        for x, y in pts:
            z.AppendCorner(P(x, y), -1)
at = lambda v, q: abs(v.x - P(*q).x) < mm(.03) and abs(v.y - P(*q).y) < mm(.03)
GO = [('PI3.3', F, (136.376, 57.776)), ('PI3.3', F, (136.376, 59.022)), ('PI3.3', VIA, (134.948, 60.45)), ('PI3.3', B, (133.786, 61.612)),
      ('PI3.3', B, (133.786, 64.048)), ('PI3.3', B, (132.628, 65.206)), ('PI_SDA', F, (134.08, 57.98)), ('PI_SDA', VIA, (133.131, 55.931)),
      ('PI_SDA', I2, (133.131, 55.931)), ('PI_SCL', F, (136.376, 52.696)), ('PI_SCL', F, (136.376, 57.267)), ('PI_SCL', F, (138.36, 59.251)),
      ('PI_SCL', F, (138.36, 66.42)), ('PI_5V', VIA, (134.8, 58)), ('PI_5V', VIA, (135.8, 58)), ('PI_5V', I2, (131.9, 57.93)),
      ('PI_5V', I2, (134.14, 57.93)), ('PI_5V', I2, (136.468, 57.932)), ('USB_C1_DM', F, (139.136, 1.755)), ('USB_C1_DM', F, (107.564, 1.755)),
      ('USB_C1_DP', F, (139.264, 1.445)), ('USB_C1_DP', F, (107.436, 1.445))]
hit = set()
for t in list(b.GetTracks()):
    l = VIA if t.GetClass() == 'PCB_VIA' else t.GetLayer()
    m = [g for g in GO if g[0] == t.GetNetname() and g[1] == l and (at(t.GetStart(), g[2]) or at(t.GetEnd(), g[2]))]
    if m:
        hit |= set(m); b.Delete(t)
assert hit == set(GO), f'not the expected board: {set(GO) - hit}'
def line(net, w, l, *pts):
    for p, q in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b); t.SetStart(P(*p)); t.SetEnd(P(*q)); t.SetWidth(mm(w)); t.SetLayer(l); t.SetNet(b.FindNet(net)); b.Add(t)
def via(net, x, y):
    v = pcbnew.PCB_VIA(b); v.SetPosition(P(x, y)); v.SetWidth(mm(.5)); v.SetDrill(mm(.25)); v.SetNet(b.FindNet(net)); b.Add(v)
line('PI3.3', .3, I2, (135.23, 56.63), (135.23, 57.47), (131.0, 61.7), (131.0, 63.9), (129.694, 65.206), (128.981, 65.206))
line('PI_SDA', .2, I2, (135.23, 54.09), (136.6, 55.46), (136.6, 57.7), (137.8, 58.9), (139.0, 58.9), (139.1, 59.0), (139.1, 64.0), (138.1, 65.0), (136.9, 65.0))
via('PI_SDA', 136.9, 65.0); line('PI_SDA', .2, F, (136.9, 65.0), (135.23, 66.67), (135.23, 67.09))
line('PI_SCL', .2, I2, (135.23, 51.55), (136.58, 52.9), (138.8, 52.9), (139.7, 53.8), (139.7, 63.2))
via('PI_SCL', 139.7, 63.2); line('PI_SCL', .2, F, (139.7, 63.2), (139.7, 63.4), (137.0, 66.1), (137.0, 67.78), (135.23, 69.55))
# USB_C1 round H6: same pitch, one bend each way, so both lines keep the same length
A, Y = 125.0, 6.29; D = Y - 1.445; J = 161.164 - (23.345 - Y); K = 161.036 - (23.655 - Y - .31)
line('USB_C1_DP', .16, F, (54.645, 54.236), (107.436, 1.445), (A, 1.445), (A + D, Y), (J, Y), (161.164, 23.345))
line('USB_C1_DM', .16, F, (54.955, 54.364), (107.564, 1.755), (A - .128, 1.755), (A - .128 + D, Y + .31), (K, Y + .31), (161.036, 23.655))
pcbnew.SaveBoard(OUT, b); b = pcbnew.LoadBoard(OUT); pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(OUT, b)
