"""Put the user's USB-C socket J26 on the finished board, on hub port 7: tools/usb_sockets.py [BOARD [OUT]]

At the rear edge between the Pi and J1. J26 and its ESD chip are J1 and U46 over again, 21 mm to the left. 5 V comes from the Pi's side of
the ideal diode, on B.Cu. console-server-32/tools/build_pcb.py uses cell() and pair() for the second socket of the 32-port board.
Coordinates in mm from the board's corner; those of a cell are J26's, moved by dx for the other one.
"""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_pcb  # noqa: E402
from build_pcb import Board, P, netlist  # noqa: E402
from product import NAME, ROOT as PROJ  # noqa: E402

build_pcb.NAME, build_pcb.PROJ = NAME, PROJ

mm = pcbnew.FromMM
F, B = pcbnew.F_Cu, pcbnew.B_Cu
MODELS3D = '${KIPRJMOD}/lib/console_server.3dshapes'
J1X = 181.0


def pair(pts, w=0.32):
    """the two lines w apart along a middle line: (right of the way, left of the way)"""
    res = ([], [])
    for i, (x, y) in enumerate(pts):
        a = pts[i - 1] if i else None; c = pts[i + 1] if i + 1 < len(pts) else None
        d = []
        for p, q in ((a, (x, y)), ((x, y), c)):
            if p and q:
                L = ((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2) ** .5; d.append(((q[0] - p[0]) / L, (q[1] - p[1]) / L))
        n0, n1 = (-d[0][1], d[0][0]), (-d[-1][1], d[-1][0])   # y points down: this is the right-hand side
        k = w / 2 / (1 + n0[0] * n1[0] + n0[1] * n1[1])
        ox, oy = (n0[0] + n1[0]) * k, (n0[1] + n1[1]) * k
        res[0].append((x + ox, y + oy)); res[1].append((x - ox, y - oy))
    return res


class Edit:
    """New parts and copper on a loaded board; done() clears ground vias out of the way."""

    def __init__(self, b):
        self.b = b
        bd = self.bd = Board.__new__(Board)
        bd.b, bd.box, bd.warn = b, {}, []
        bd.fps = {f.GetReference(): f for f in b.GetFootprints()}
        bd.nets = {str(k): v for k, v in b.GetNetsByName().items()}
        bd.comps, bd.pins = netlist()
        self.new, self.areas, self.pads = [], [], []
        for z in b.Zones():
            z.UnFill()

    def part(self, r, x, y, a=0, model=None):
        self.bd.add(r, self.bd.comps[r]); f = self.bd.fps[r]
        f.SetOrientationDegrees(a); f.SetPosition(P(x, y)); self.pads += list(f.Pads())
        if model:
            f.Models().clear(); m = pcbnew.FP_3DMODEL(); m.m_Filename = os.path.join(MODELS3D, model[0])
            m.m_Offset = pcbnew.VECTOR3D(*model[1]); m.m_Rotation = pcbnew.VECTOR3D(*model[2]); f.Models().push_back(m)

    def rename(self, ref):
        """a part that is on the board already takes the nets of the new schematic"""
        for p in self.bd.fps[ref].Pads():
            n = self.bd.pins[ref].get(p.GetNumber())
            if n and n != p.GetNetname():
                p.SetNet(self.bd.net(n))

    def track(self, net, layer, w, *pts):
        for p, q in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(self.b); t.SetStart(P(*p)); t.SetEnd(P(*q)); t.SetWidth(mm(w)); t.SetLayer(layer)
            t.SetNet(self.bd.net(net)); t.SetLocked(True); self.new.append(t)

    def via(self, net, x, y, d=0.5):
        v = pcbnew.PCB_VIA(self.b); v.SetPosition(P(x, y)); v.SetWidth(mm(d)); v.SetDrill(mm(0.3 if d > .5 else 0.25))
        v.SetNet(self.bd.net(net)); v.SetLocked(True); self.new.append(v)

    def area(self, net, name, layer, pts):
        z = pcbnew.ZONE(self.b); z.SetLayer(layer); z.SetNet(self.bd.net(net)); z.SetZoneName(name); z.SetAssignedPriority(30 + len(self.areas))
        for p in pts:
            z.AppendCorner(P(*p), -1)
        z.SetLocalClearance(mm(0.2)); z.SetMinThickness(mm(0.25)); z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL); self.areas.append(z)

    def done(self):
        gone = []
        for t in self.b.GetTracks():
            if t.GetClass() == 'PCB_VIA' and t.GetNetname() == 'GND':
                hit = any(z.IsOnLayer(l) and z.Outline().Collide(t.GetPosition(), t.GetWidth(F) // 2 + mm(.1)) for z in self.areas for l in (F, B))
                for l in (F, B):
                    s = t.GetEffectiveShape(l)
                    hit |= any(o.IsOnLayer(l) and o.GetEffectiveShape(l).Collide(s, mm(.1 if o.GetNetname() == 'GND' else .19))
                               for o in self.new + self.pads)
                if hit:
                    gone.append(t)
        print('ground vias taken out at', sorted((round(t.GetPosition().x / 1e6 - 30, 1), round(t.GetPosition().y / 1e6 - 30, 1)) for t in gone))
        for t in gone:
            self.b.Remove(t)
        for o in self.new + self.areas:
            self.b.Add(o)


def cell(e, k, dx):
    """socket J(25 + k) with its switch, ESD chip and small parts"""
    X = lambda *pts: [(x + dx, y) for x, y in pts]
    g = '/USB sockets/'
    dp, dm, vb, c1, c2, ref, sh = f'USB_S{k}_DP', f'USB_S{k}_DM', f'{g}VBUS_S{k}', f'{g}S{k}_CC1', f'{g}S{k}_CC2', f'{g}S{k}_REF', f'{g}S{k}_SHIELD'
    c = 300 + 10 * k
    e.part(f'J{25 + k}', 160 + dx, 4.2, 180, ('USB-C_SMD-TYPE-C-31-M-12.step', (0, 1.39, 0), (0, 0, 180)))
    e.part(f'U{49 + 2 * k}', 160 + dx, 13.5, 0, ('SOT886_L1.5-W1.0-H0.5-P0.50-LS1.00-BL.step', (0, 0, 0), (0, 0, 0)))
    e.part(f'U{48 + 2 * k}', 152.8 + dx, 12.0, 0, ('WSON-12_L3.0-W2.0-H0.8-P0.50.step', (0, 0, 0), (0, 0, 0)))
    for r, x, y, a in ((f'C{c + 1}', 149.75, 4.2, 180), (f'C{c + 2}', 151.6, 8.9, 0), (f'C{c + 3}', 163.4, 10.94, 0), (f'R{71 + 10 * k}', 156.9, 13.4, 0),
                       (f'R{72 + 10 * k}', 164.4, 13.3, 180), (f'C{c + 4}', 164.4, 15.1, 180)):
        e.part(r, x + dx, y, a)
    # D+ and D- and the socket's ground: J1's copper
    for t in list(e.b.GetTracks()):
        n, v = t.GetNetname(), t.GetClass() == 'PCB_VIA'
        p, q = [(z.x / 1e6 - 30, z.y / 1e6 - 30) for z in (t.GetStart(), t.GetEnd())]
        if n in ('/USB hub/USB_UP_DP', '/USB hub/USB_UP_DM') and max(p[1], q[1]) < 16.2:
            e.track(dp if n.endswith('DP') else dm, F, .16, *[(x - J1X + 160 + dx, y) for x, y in (p, q)])
        elif n == 'GND' and not v and t.GetLayer() == F and 177 < min(p[0], q[0]) and max(p[0], q[0]) < 184.95 and 8 < min(p[1], q[1]) < 8.4 and max(p[1], q[1]) < 9.5:
            e.track('GND', F, .2, *[(x - J1X + 160 + dx, y) for x, y in (p, q)])
    e.via('GND', 156.75 + dx, 9.38); e.via('GND', 163.25 + dx, 9.38); e.via('GND', 163.94 + dx, 8.94)
    e.track('GND', F, .16, *X((160, 13.88), (160, 14.85))); e.via('GND', 160 + dx, 14.85)
    # 5 V in: from B.Cu through five vias to the capacitors and the switch
    e.area('PI_5V', f'P5V_S{k}_F', F, X((151.3, 3.3), (154.4, 3.3), (154.4, 7.7), (151.5, 7.7), (151.5, 10.35), (152.1, 10.35), (152.1, 11.45), (150.35, 11.45), (149.2, 10.2), (149.2, 5.6), (151.3, 5.6)))
    for x, y in ((149.65, 6.2), (150.4, 6.2), (149.65, 6.95), (150.4, 6.95), (151.15, 6.95)):
        e.via('PI_5V', x + dx, y, .6)
    # switched 5 V out: to both sides of the socket, joined on B.Cu
    e.area(vb, f'VBUS_S{k}_F', F, X((153.5, 9.9), (157.25, 9.9), (157.25, 7.6), (157.85, 7.6), (157.85, 10.95), (153.5, 10.95)))
    e.area(vb, f'VBUS_S{k}_R', F, X((161.65, 9.6), (162.15, 9.4), (162.15, 7.6), (162.75, 7.6), (162.75, 9.7), (163.0, 10.2), (163.0, 11.6), (161.65, 11.6)))
    for x, y in ((157.0, 10.45), (157.6, 10.45), (162.0, 9.95), (162.0, 10.6), (160.0, 10.94)):
        e.via(vb, x + dx, y)
    e.track(vb, B, .9, *X((157.1, 10.6), (162.0, 10.6))); e.track(vb, F, .3, *X((160, 10.94), (160, 11.86))); e.track(vb, F, .15, *X((160, 11.86), (160, 13.12)))
    # configuration pins, current reference, enable
    e.track(c2, F, .15, *X((158.25, 8.24), (158.25, 10.85), (157.85, 11.25), (153.75, 11.25)))
    e.track(c1, F, .15, *X((161.25, 8.24), (161.25, 11.9), (161.5, 12.25))); e.via(c1, 161.5 + dx, 12.25)
    e.track(c1, B, .15, *X((161.5, 12.25), (156.9, 12.25))); e.via(c1, 156.9 + dx, 12.25); e.track(c1, F, .15, *X((156.9, 12.25), (153.75, 12.25)))
    e.track(ref, F, .15, *X((153.75, 12.75), (155.42, 12.75), (156.07, 13.4)))
    e.track('GND', F, .2, *X((157.73, 13.4), (158.55, 13.2))); e.via('GND', 158.55 + dx, 13.2)
    e.track('+3.3V' if k == 1 else '+3V3_HUB', F, .15, *X((151.85, 12.25), (151.0, 12.25)))
    e.via(e.new[-1].GetNetname(), 151.0 + dx, 12.25)
    e.track('GND', F, .2, *X((151.85, 11.75), (153.75, 11.75)))
    for y in (10.93, 12.0, 13.07):
        e.via('GND', 152.8 + dx, y)
    # ground of the capacitors, shield
    e.track('GND', F, .3, *X((152.55, 8.9), (153.6, 9.2))); e.via('GND', 153.6 + dx, 9.2)
    for x in (147.0, 148.2):
        e.track('GND', F, .3, *X((x, 4.2), (x, 2.5))); e.via('GND', x + dx, 2.5)
    e.track('GND', F, .3, *X((164.35, 10.94), (164.1, 12.1))); e.via('GND', 164.1 + dx, 12.1)
    e.track(sh, B, .2, *X((164.32, 7.33), (164.32, 8.4), (164.75, 8.83), (164.75, 12.5))); e.via(sh, 164.75 + dx, 12.5)
    e.track(sh, F, .2, *X((164.75, 12.5), (165.23, 13.3), (165.23, 15.1)))
    e.track(sh, F, .15, *X((155.68, 7.33), (155.68, 3.15), (164.32, 3.15), (164.32, 7.33)))


def main():
    pcb = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PROJ, NAME + '.kicad_pcb')
    out = sys.argv[2] if len(sys.argv) > 2 else pcb
    b = pcbnew.LoadBoard(pcb)
    if b.FindFootprintByReference('J26'):
        sys.exit('J26 is on this board already')
    e = Edit(b); e.rename('U40'); cell(e, 1, 0)
    dp, dm = 'USB_S1_DP', 'USB_S1_DM'
    # the pair to the hub: along C1's, then under it on B.Cu. At the hub D+ goes round the other via, so the pair arrives crossed (PRTSP bit 7)
    r, l = pair([(160, 16.1), (160, 17.0), (163.7, 20.7), (177.9, 20.7), (178.55, 21.35), (178.55, 22.0)])
    y = l[2][1]                                               # three steps aside make D- 2 mm longer: D+ is longer at both ends
    l[3:3] = [q for x in (166.5, 169.5, 172.5) for q in ((x, y), (x + .8, y - .8), (x + 1.2, y - .8), (x + 2.0, y))]
    e.track(dp, F, .16, *r, (178.2, 22.45)); e.track(dm, F, .16, *l, (178.9, 22.45)); e.via(dp, 178.2, 22.45); e.via(dm, 178.9, 22.45)
    r, l = pair([(178.55, 22.85), (178.55, 23.6), (179.61, 24.66), (190.5, 24.66)])
    e.track(dp, B, .16, (178.2, 22.45), *r, (191.03, 25.35), (191.7, 25.35), (192.15, 24.9), (192.15, 24.35))
    e.track(dm, B, .16, (178.9, 22.45), *l, (191.15, 24.5), (191.5, 24.85))
    e.via(dp, 192.15, 24.35); e.via(dm, 191.5, 24.85)
    e.track(dp, F, .16, (190.56, 24.25), (190.95, 24.35), (192.15, 24.35)); e.track(dm, F, .16, (190.56, 24.75), (191.0, 24.8), (191.5, 24.85))
    for t in list(b.GetTracks()):                             # C49's ground via makes way
        if t.GetNetname() == 'GND' and any((p - P(187.48, 24.92)).EuclideanNorm() < mm(.03) for p in (t.GetStart(), t.GetEnd())):
            b.Remove(t)
        elif t.GetNetname() == 'HUB_SCL' and t.GetLayer() == B and abs(t.GetStart().y - P(0, 14.25).y) < 20000 and abs(t.GetEnd().y - P(0, 14.25).y) < 20000 \
                and min(t.GetStart().x, t.GetEnd().x) < P(150, 0).x:
            ends = sorted((t.GetStart().x / 1e6 - 30, t.GetEnd().x / 1e6 - 30)); b.Remove(t)
    e.track('GND', F, .2, (188.36, 24.92), (187.4, 25.4)); e.via('GND', 187.4, 25.4); e.via('GND', 177.4, 22.0); e.via('GND', 179.75, 22.2)
    # HUB_SCL steps over the 5 V copper
    e.track('HUB_SCL', B, .2, (ends[0], 14.25), (153.7, 14.25)); e.via('HUB_SCL', 153.7, 14.25); e.track('HUB_SCL', F, .2, (153.7, 14.25), (158.9, 14.25))
    e.via('HUB_SCL', 158.9, 14.25); e.track('HUB_SCL', B, .2, (158.9, 14.25), (ends[1], 14.25))
    # 5 V from the Pi's capacitors
    e.area('PI_5V', 'P5V_USB_LINK_F', F, [(139.4, 57.05), (144.3, 52.15), (144.3, 54.0), (139.4, 58.9)])
    e.area('PI_5V', 'P5V_USB_F', F, [(144.2, 50.1), (149.4, 50.1), (149.4, 53.2), (144.2, 53.2)])
    for x in (147.3, 148.1, 148.9):
        for y in (50.7, 51.6, 52.5):
            e.via('PI_5V', x, y, .6)
    e.area('PI_5V', 'P5V_USB_B', B, [(146.8, 50.1), (149.3, 50.1), (154.15, 45.2), (154.15, 8.7), (149.0, 8.7), (149.0, 4.35), (154.6, 4.35), (154.6, 8.4), (156.15, 9.9), (156.15, 46.1), (149.0, 53.2), (146.8, 53.2)])
    e.done()
    b.SetFileName(out); pcbnew.SaveBoard(out, b)
    b = pcbnew.LoadBoard(out); pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(out, b)
    print('J26 placed and routed')


if __name__ == '__main__':
    main()
