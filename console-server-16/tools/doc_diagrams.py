"""Draw the hardware diagrams in docs/img/ (SVG) from the real boards.

  python3 tools/doc_diagrams.py          # needs KiCad 10's Python module (pcbnew)

Part positions, pin numbers and net names are read from rev-D/usb-console-server.kicad_pcb and
rev-C1/usb-console-server.kicad_pcb, so run it again after a board change. It also runs testpoint_map.py and
parts_map.py (the parts list docs/parts.md). The program stops if a net it
draws is not on the pin it draws it on.
"""
import os
import sys
from html import escape

import pcbnew

import parts_map
import testpoint_map

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'docs', 'img')
FONT = "'Segoe UI', Helvetica, Arial, 'DejaVu Sans', sans-serif"
INK, MUTED, LINE = '#1f2933', '#5b6875', '#8794a1'
# fill, stroke per kind of thing; the same colours mean the same thing in every diagram
C = dict(v24=('#fde2dc', '#c0392b'), v5=('#fdeccd', '#c77700'), v33=('#fff6bf', '#a08300'), usb=('#dbe9fb', '#2563ab'),
         sig=('#e4dcf7', '#6b46c1'), rs=('#d5f0e3', '#1d7f55'), ic=('#e6eaee', '#5b6875'), gnd=('#eceff1', '#455a64'),
         led=('#c9f2b8', '#2f8f1f'), tp=('#ffffff', '#8794a1'), net=('#d3eef2', '#14748a'), white=('#ffffff', '#8794a1'))


class Svg:
    def __init__(self, w, h, title):
        self.w, self.h, self.title, self.b = w, h, title, []

    def rect(self, x, y, w, h, kind='white', r=5, dash=None, sw=1.5, fill=None):
        f, s = C[kind]
        self.b.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{r}" fill="{fill or f}" '
                      f'stroke="{s}" stroke-width="{sw}"' + (f' stroke-dasharray="{dash}"' if dash else '') + '/>')

    def text(self, x, y, s, size=13, anchor='middle', color=INK, bold=False, rot=None, mono=False):
        self.b.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" fill="{color}"'
                      + (' font-weight="600"' if bold else '') + (' font-family="Consolas, monospace"' if mono else '')
                      + (f' transform="rotate({rot} {x:.1f} {y:.1f})"' if rot else '') + f'>{escape(s)}</text>')

    def line(self, pts, kind='ic', sw=2, arrow=False, dash=None, color=None):
        col = color or C[kind][1]
        p = ' '.join(f'{x:.1f},{y:.1f}' for x, y in pts)
        self.b.append(f'<polyline points="{p}" fill="none" stroke="{col}" stroke-width="{sw}" stroke-linejoin="round"'
                      + (f' stroke-dasharray="{dash}"' if dash else '') + '/>')
        if arrow:
            (x0, y0), (x1, y1) = pts[-2:]
            n = max(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** .5, .01)
            ux, uy, a = (x1 - x0) / n, (y1 - y0) / n, 5 + sw * 1.6
            self.b.append(f'<polygon points="{x1:.1f},{y1:.1f} {x1 - ux * a - uy * a * .5:.1f},{y1 - uy * a + ux * a * .5:.1f} '
                          f'{x1 - ux * a + uy * a * .5:.1f},{y1 - uy * a - ux * a * .5:.1f}" fill="{col}"/>')

    def dot(self, x, y, kind='ic', r=4):
        self.b.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{C[kind][1]}"/>')

    def circle(self, x, y, r, kind='white'):
        self.b.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{C[kind][0]}" stroke="{C[kind][1]}" stroke-width="1.3"/>')

    def box(self, x, y, w, h, lines, kind='white', size=13, dash=None):
        """A box with centred lines; the first one bold."""
        self.rect(x, y, w, h, kind, dash=dash)
        lines = [lines] if isinstance(lines, str) else lines
        step = size + 4
        y0 = y + h / 2 - (len(lines) - 1) * step / 2 + size * .36
        for i, s in enumerate(lines):
            self.text(x + w / 2, y0 + i * step, s, size if i == 0 else size - 1.5, bold=i == 0,
                      color=INK if i == 0 else MUTED)

    def save(self, name):
        s = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" '
             f'font-family="{FONT}" role="img" aria-label="{escape(self.title)}"><title>{escape(self.title)}</title>\n'
             f'<rect width="{self.w}" height="{self.h}" rx="8" fill="#ffffff"/>\n' + '\n'.join(self.b) + '\n</svg>\n')
        with open(os.path.join(OUT, name), 'w', encoding='utf-8', newline='\n') as f:
            f.write(s)
        print(name)


class Board:
    def __init__(self, path):
        b = pcbnew.LoadBoard(path)
        mm = pcbnew.ToMM
        e = b.GetBoardEdgesBoundingBox()
        ox, oy = mm(e.GetX()) + .05, mm(e.GetY()) + .05
        self.fp = {}
        for f in b.GetFootprints():
            pads = [(p.GetNumber(), p.GetNetname().split('/')[-1], mm(p.GetPosition().x) - ox, mm(p.GetPosition().y) - oy)
                    for p in f.Pads()]
            box = f.GetCourtyard(pcbnew.F_CrtYd).BBox()
            if not box.GetWidth():
                box = f.GetBoundingBox(False)
            self.fp[f.GetReference()] = dict(v=f.GetValue(), pads=pads, x=mm(f.GetPosition().x) - ox, y=mm(f.GetPosition().y) - oy,
                                             box=(mm(box.GetX()) - ox, mm(box.GetY()) - oy, mm(box.GetWidth()), mm(box.GetHeight())))

    def pins(self, ref):
        out = {}
        for n, net, _, _ in self.fp[ref]['pads']:
            out.setdefault(n, net)
        return out

    def check(self, ref, **want):
        have = self.pins(ref)
        for pin, net in want.items():
            if have.get(pin.lstrip('p')) != net:
                sys.exit(f'{ref} pin {pin}: the board has {have.get(pin.lstrip("p"))}, the diagram says {net}')


# ------------------------------------------------------------------ board map
KIND = dict(J='usb', U='ic', D='v24', F='v24', Q='v24', L='ic', X='ic', R='ic')


def board_map(b, rev, name):
    k, mx, my = 5.4, 250, 92                       # px per mm, left and top margin
    W, H = int(150 * k + 2 * mx), int(155 * k + my + 60)
    s = Svg(W, H, f'Rev {rev} board map, seen from the top')
    X, Y = lambda x: mx + x * k, lambda y: my + y * k
    s.text(W / 2, 28, f'Rev {rev}: where everything is (top side, 150 × 155 mm)', 19, bold=True)
    s.rect(X(0), Y(0), 150 * k, 155 * k, 'gnd', r=6, sw=2, fill='#f7faf8')
    s.rect(X(84), Y(-3), 56 * k, 68 * k, 'net', r=8, dash='7 5', fill='#eef8fa')
    s.text(X(108), Y(21), 'Raspberry Pi', 17, color=C['net'][1], bold=True)
    s.text(X(108), Y(24.5), 'fitted face down, on ONE board only', 12, color=C['net'][1])

    def part(ref, kind=None, label=True, size=11):
        x, y, w, h = b.fp[ref]['box']
        s.rect(X(x), Y(y), w * k, h * k, kind or KIND.get(ref[0], 'white'), r=2, sw=1.2)
        if label:
            v = h > w * 1.6 and w * k < 40
            s.text(X(x + w / 2) + (4 if v else 0), Y(y + h / 2) + (0 if v else 4), ref, size, rot=-90 if v else None)

    for h in ('H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'H7', 'H8'):
        s.circle(X(b.fp[h]['x']), Y(b.fp[h]['y']), 9 if h < 'H5' else 7)
    for r in ('U1', 'U2', 'U3', 'U4', 'U5', 'U6', 'U7', 'U8', 'U9', 'L1', 'L2', 'U23', 'U24', 'U35',
              *[f'U{n}' for n in range(10, 19)]):
        part(r, size=10 if r in ('U23', 'U24', 'U35', 'U5') else 11)
    for r in ('F2', 'Q2', 'D3', 'F3', 'F4', 'D17', 'D18', 'Q1'):
        if r in b.fp:
            part(r, 'ic' if r == 'Q1' else None, size=10)
    part('J5', 'rs', label=False)
    x, y, w, h = b.fp['J5']['box']
    for j in range(8):                             # one column per two ports: odd pads 1-8, even pads 9-16
        cx = b.fp['J5']['pads'][0][2]
        p = [q for q in b.fp['J5']['pads'] if q[1] in (f'P{2 * j + 1:02d}_TXD', f'P{2 * j + 1:02d}_RXD')]
        cx = sum(q[2] for q in p) / 2
        s.text(X(cx), Y(138), f'P{2 * j + 2:02d}', 12, bold=True)
        s.text(X(cx), Y(142), f'P{2 * j + 1:02d}', 12, bold=True)
        s.text(X(cx), Y(147), 'RJ45', 10, color=MUTED)
    for r in (*[f'J{n}' for n in (1, 2, 3, 4, 6, 7, 8, 9, 11, 12, 13, 14, 15, 16, 17, 19, 20, 21, 22, 23)], 'J10'):
        part(r, 'v24' if r in ('J3', 'J4', 'J10', 'J11', 'J12', 'J23') else 'v33' if r in ('J13', 'J14', 'J15', 'J16', 'J17')
             else 'sig' if r in ('J8', 'J9', 'J20', 'J21', 'J22') else 'usb', size=11)
    for r, f in b.fp.items():
        if r[:2] == 'TP':
            s.circle(X(f['x']), Y(f['y']), 4, 'tp')
        elif f['v'] == 'green':
            x, y, w, h = f['box']
            s.rect(X(x), Y(y), w * k, h * k, 'led', r=1, sw=1)
    for i in range(4):
        u = b.fp[f'U{i + 1}']
        s.text(X(u['x']), Y(u['y'] + 9.5), f'FT{i + 1}: P{4 * i + 1:02d}–P{4 * i + 4:02d}', 12, bold=True)

    def side(items, left):
        """callouts in a margin: (ref, text); spread so they do not touch"""
        it = []
        for ref, *txt in items:
            x, y, w, h = b.fp[ref]['box']
            it.append([Y(y + h / 2), X(x) if left else X(x + w), txt, Y(y + h / 2)])
        it.sort(key=lambda t: t[0])
        for i in range(1, len(it)):
            it[i][0] = max(it[i][0], it[i - 1][0] + 13 * len(it[i - 1][2]) + 9)
        for y, px, txt, py in it:
            tx = X(0) - 26 if left else X(150) + 62
            s.line([(px, py), (X(0) - 8 if left else X(150) + 48, py), (tx + (3 if left else -3), y)], color=LINE, sw=1)
            for i, t in enumerate(txt):
                s.text(tx, y + 4 + 13 * i, t, 12 if i == 0 else 11, 'end' if left else 'start', INK if i == 0 else MUTED, bold=i == 0)

    d = 'F3' in b.fp
    side([('J11', 'J11  5 V buck jumper'), ('D5', 'LEDs: 24V, 5V, 3V3, MCU', 'top to bottom'), ('J12', 'J12  3.3 V buck jumper'),
          ('J10', 'J10  24 V in', 'A+ / GND / B+' if d else '+24 V / GND', 'wires from the left'),
          ('J9', 'J9  link socket', 'mates J8 of the board', 'to the left'), ('J4', 'J4  24 V chain socket', 'mates J3 of the board', 'to the left'),
          ('J20', 'J20  I²C header', 'GND 3V3 SCL SDA')], True)
    side([('J7', 'J7  UPDI', 'programs the ATtiny'), ('J6', 'J6  Pi console', 'RS-232: TX GND RX'), ('J19', 'J19  ATtiny debug UART', 'TX GND RX, 3.3 V'),
          ('J2', 'J2  Raspberry Pi, 40 pins'), ('D10', 'LEDs: MCU heartbeat, PI5V'), ('J22', 'J22  Qwiic, I²C'), ('J21', 'J21  I²C header', 'GND 3V3 SCL SDA'),
          ('J8', 'J8  link header', 'to the next board'), ('J3', 'J3  24 V chain header', 'to the next board')], False)
    for ref, tx, t in (('J23', 20, 'J23  24 V fan'), ('J13', 48, 'J13  hub jumper'), ('J1', 73, 'J1  USB-C to the Pi')):
        x, y, w, h = b.fp[ref]['box']
        s.line([(X(tx), Y(-5.6)), (X(x + w / 2), Y(y))], color=LINE, sw=1)
        s.text(X(tx), Y(-7), t, 12, bold=True)
    s.text(X(118), Y(-7), 'Pi USB and Ethernet jacks (over the edge)', 12, color=C['net'][1], bold=True)
    s.text(X(78), Y(69.3), 'J14–J17: jumpers for FT1–FT4', 12, bold=True)
    if d:
        x, y, w, h = b.fp['D19']['box']
        s.text(X(x + w) + 4, Y(y + h / 2) + 4, 'A', 11, 'start', bold=True)
        s.text(X(x + w) + 4, Y(b.fp['D20']['box'][1] + h / 2) + 4, 'B', 11, 'start', bold=True)
    # legend
    lx, ly = X(0), H - 30
    for kind, t in (('v24', '24 V'), ('v33', '3.3 V jumper'), ('usb', 'USB, Pi, debug'), ('sig', 'link and I²C'), ('rs', 'console ports'), ('ic', 'chips, coils'), ('led', 'LED')):
        s.rect(lx, ly - 11, 14, 14, kind, r=2)
        s.text(lx + 20, ly + 1, t, 12, 'start')
        lx += 38 + 6.6 * len(t)
    s.circle(lx + 6, ly - 4, 4, 'tp')
    s.text(lx + 16, ly + 1, 'test point', 12, 'start')
    s.save(name)


# ------------------------------------------------------------------ power
def power(b, rev, name):
    d = rev == 'D'
    b.check('J11', p1='+24V', p2='24V_BUCK5')
    b.check('J12', p1='+24V', p2='24V_BUCK3')
    b.check('F2', p1='+24V_RAW', p2='24V_FUSED')
    b.check('Q2', p2='24V_FUSED', p3='24V_REV')
    b.check('J23', p2='+24V')
    if d:
        b.check('J10', p1='FEED_A', p2='GND', p3='FEED_B')
        b.check('F3', p1='FEED_A', p2='FEED_A_F')
        b.check('F4', p1='FEED_B', p2='FEED_B_F')
        b.check('D17', p1='+24V_RAW', p2='FEED_A_F')
        b.check('D18', p1='+24V_RAW', p2='FEED_B_F')
    else:
        b.check('J10', p1='+24V_RAW', p2='GND')
    s = Svg(1180, 660, f'Rev {rev} power path')
    s.text(590, 30, f'Rev {rev}: from 24 V to every part of the board', 19, bold=True)
    y0 = 118                                       # height of the 24 V row
    if d:
        s.box(20, 70, 96, 40, ['Supply A', '24 V'], 'v24')
        s.box(20, 126, 96, 40, ['Supply B', '24 V'], 'v24')
        for y, a in ((90, 'A'), (146, 'B')):
            n = 0 if a == 'A' else 1
            s.box(150, y - 18, 58, 36, ['J10.1' if a == 'A' else 'J10.3'], 'v24', 12)
            s.box(230, y - 18, 58, 36, [f'F{3 + n}', '5 A'], 'v24', 12)
            s.box(310, y - 18, 66, 36, [f'D{17 + n}', 'diode'], 'v24', 12)
            for x0, x1 in ((116, 150), (208, 230), (288, 310)):
                s.line([(x0, y), (x1, y)], 'v24', 2.5)
            s.line([(376, y), (400, y), (400, y0), (424, y0)], 'v24', 2.5, arrow=a == 'A')
        s.text(262, 182, 'LEDs D19 (A) and D20 (B) after the fuses', 11, color=MUTED)
        s.text(262, 197, 'R72, R73, R74: which supply is on → ATtiny PA7', 11, color=MUTED)
        rx = 424
    else:
        s.box(20, y0 - 22, 110, 44, ['Supply', '24 V'], 'v24')
        s.box(200, y0 - 22, 90, 44, ['J10.1', '2-way terminal'], 'v24', 12)
        s.line([(130, y0), (200, y0)], 'v24', 2.5)
        s.line([(290, y0), (424, y0)], 'v24', 2.5, arrow=True)
        s.text(357, y0 - 10, 'no fuse here', 11, color=MUTED)
        rx = 424
    s.box(rx, y0 - 24, 104, 48, ['+24V_RAW', 'the chain'], 'v24', 12)
    s.box(rx - 12, 200 if not d else 214, 128, 44, ['J3 / J4', 'to the other boards'], 'v24', 12)
    s.line([(rx + 52, y0 + 24), (rx + 52, 200 if not d else 214)], 'v24', 2.5, arrow=True)
    x = rx + 104
    for w, ls in ((62, ['F2', '2 A']), (92, ['Q2, D3', 'reverse, surge']), (86, ['R68 + U35', 'measures 24 V'])):
        s.line([(x, y0), (x + 20, y0)], 'v24', 2.5, arrow=True)
        s.box(x + 20, y0 - 24, w, 48, ls, 'v24', 12)
        x += 20 + w
    s.line([(x, y0), (x + 24, y0)], 'v24', 2.5, arrow=True)
    s.box(x + 24, y0 - 24, 96, 48, ['+24V', 'this board'], 'v24', 13)
    bus = x + 72
    # the four things on +24V
    s.line([(bus, y0 + 24), (bus, 280), (60, 280), (60, 586)], 'v24', 2.5)
    s.box(960, 200, 180, 44, ['J23  fan header', 'always on, about 0.3 A max'], 'v24', 12)
    s.line([(bus, 222), (960, 222)], 'v24', 2, arrow=True)
    s.dot(bus, 222, 'v24')

    def buck(y, jp, u, shunt, rail, kind, vtxt, name_):
        s.line([(60, y), (90, y)], 'v24', 2.5, arrow=True)
        s.dot(60, y, 'v24')
        s.box(90, y - 24, 100, 48, [jp, 'jumper 1–2'], 'v24', 12)
        s.box(214, y - 24, 128, 48, [u, name_], 'ic', 12)
        s.box(366, y - 24, 118, 48, [shunt, 'measures the rail'], 'ic', 12)
        s.box(508, y - 24, 90, 48, [rail, vtxt], kind, 13)
        s.line([(190, y), (214, y)], 'v24', 2.5, arrow=True)
        s.line([(342, y), (366, y)], kind, 2.5, arrow=True)
        s.line([(484, y), (508, y)], kind, 2.5, arrow=True)

    buck(330, 'J11', 'U8 buck, 5 A', 'R10 + U23', '+5V', 'v5', '5.09 V', 'TPS54560B')
    s.line([(598, 330), (640, 330)], 'v5', 2.5, arrow=True)
    s.box(640, 306, 150, 48, ['Q1 + U19', 'ideal diode: no back-feed'], 'ic', 12)
    s.line([(790, 330), (832, 330)], 'v5', 2.5, arrow=True)
    s.box(832, 306, 90, 48, ['PI_5V', 'LED PI5V'], 'v5', 13)
    s.line([(922, 330), (964, 330)], 'v5', 2.5, arrow=True)
    s.box(964, 306, 176, 48, ['J2 → Raspberry Pi', 'on one board only'], 'net', 13)
    buck(440, 'J12', 'U9 buck, 3.5 A', 'R11 + U24', '+3.3V', 'v33', '3.33 V', 'TPS54360B')
    s.line([(598, 440), (630, 440)], 'v33', 2.5)
    s.line([(630, 396), (630, 540)], 'v33', 2.5)
    for y, jp, t in ((396, 'J13', ['USB hub U5', '+3V3_HUB']), (446, 'J14–J17', ['FT1–FT4, one jumper each', 'FT4232H + 2× MAX3232E'])):
        s.line([(630, y), (660, y)], 'v33', 2.5, arrow=True)
        s.box(660, y - 19, 104, 38, [jp, 'jumper 1–2'], 'v33', 12)
        s.line([(764, y), (832, y)], 'v33', 2.5, arrow=True)
        s.box(832, y - 21, 308, 42, t, 'usb', 12)
    s.line([(630, 500), (832, 500)], 'v33', 2.5, arrow=True)
    s.box(832, 480, 308, 40, ['J20, J21, J22', 'I²C add-ons, 3.3 V (no jumper)'], 'sig', 12)
    s.line([(630, 540), (832, 540)], 'v33', 2.5, arrow=True)
    s.box(832, 526, 308, 28, ['Reset pull-up for FT1–FT4'], 'ic', 11)
    s.line([(60, 586), (214, 586)], 'v24', 2.5, arrow=True)
    s.box(214, 562, 128, 48, ['U7 LM317', 'own small regulator'], 'ic', 12)
    s.line([(342, 586), (508, 586)], 'v33', 2.5, arrow=True)
    s.box(508, 562, 112, 48, ['+3V3_MCU', '3.28 V'], 'v33', 13)
    s.line([(620, 586), (832, 586)], 'v33', 2.5, arrow=True)
    s.box(832, 562, 308, 48, ['ATtiny3216 U6, U23, U24, U35', 'on whenever the board has 24 V'], 'sig', 12)
    s.text(590, 640, 'Ground is common to the whole chain. A jumper that is off leaves its section without power.', 12, color=MUTED)
    s.save(name)


# ------------------------------------------------------------------ J10 wiring
def wiring(b, rev, name):
    d = rev == 'D'
    pins = [('1', 'FEED_A' if d else '+24V_RAW'), ('2', 'GND')] + ([('3', 'FEED_B')] if d else [])
    b.check('J10', **{'p' + n: net for n, net in pins})
    s = Svg(900, 400 if d else 330, f'Rev {rev} 24 V wiring')
    s.text(450, 30, f'Rev {rev}: wiring the 24 V terminal J10', 19, bold=True)
    if d:
        s.box(30, 70, 170, 96, ['Power supply A', '24 V DC, isolated'], 'v24')
        s.box(30, 250, 170, 96, ['Power supply B', '24 V DC, isolated'], 'v24')
    else:
        s.box(30, 100, 170, 130, ['Power supply', '24 V DC'], 'v24')
    tx, ty, step = 480, 90 if d else 100, 72
    s.rect(tx + 70, ty - 40, 250, step * len(pins) + 70 if d else 230, 'gnd', fill='#f7faf8')
    s.text(tx + 195, ty - 18, f'Board 1, left edge (Rev {rev})', 13, bold=True)
    s.rect(tx, ty, 116, step * len(pins), 'v24', sw=2)
    names = {'1': 'A+' if d else '+24V', '2': 'GND', '3': 'B+'}
    ys = {}
    for i, (n, _) in enumerate(pins):
        y = ty + step * i + step / 2
        ys[n] = y
        s.circle(tx + 34, y, 15, 'white')
        s.line([(tx + 25, y - 8), (tx + 43, y + 8)], 'ic', 3)
        s.text(tx + 58, y + 5, names[n], 15, 'start', bold=True)
        s.text(tx + 128, y + 5, f'screw {n}', 13, 'start', MUTED)
    s.text(tx + 210, ty + step * len(pins) + (20 if d else 40), 'J10', 15, bold=True)
    if d:
        for y, sg in ((94, '+'), (142, '−'), (274, '−'), (322, '+')):
            s.circle(200, y, 11, 'white')
            s.text(200, y + 5, sg, 15, bold=True)
        s.line([(212, 94), (330, 94), (330, ys['1']), (tx, ys['1'])], 'v24', 4)
        s.line([(212, 322), (430, 322), (430, ys['3']), (tx, ys['3'])], 'v24', 4)
        s.line([(212, 142), (380, 142), (380, ys['2'] - 5), (tx, ys['2'] - 5)], 'gnd', 4)
        s.line([(212, 274), (380, 274), (380, ys['2'] + 5), (tx, ys['2'] + 5)], 'gnd', 4)
        s.text(286, 214, 'both minus wires', 12, color=MUTED)
        s.text(286, 229, 'in screw 2 (twin ferrule)', 12, color=MUTED)
        s.text(450, 382, 'Use separate mains breakers. Set both supplies to the same voltage, within about 10 %.', 12, color=MUTED)
    else:
        for y, sg in ((ys['1'], '+'), (ys['2'], '−')):
            s.circle(200, y, 11, 'white')
            s.text(200, y + 5, sg, 15, bold=True)
        s.line([(212, ys['1']), (tx, ys['1'])], 'v24', 4)
        s.line([(212, ys['2']), (tx, ys['2'])], 'gnd', 4)
        s.box(300, ys['1'] - 17, 90, 34, ['fuse'], 'v24', 12)
        s.text(345, ys['1'] - 26, 'yours, in the cabinet', 12, color=MUTED)
        s.text(450, 312, 'J10 goes straight to the chain: F2 protects only its own board, so fuse the feed outside the board.', 12, color=MUTED)
    s.save(name)


# ------------------------------------------------------------------ chain
def chain(b):
    for r in ('J3', 'J4'):
        b.check(r, p1='+24V_RAW', p2='GND', p3='GND', p4='+24V_RAW')
    for r in ('J8', 'J9'):
        b.check(r, p2='PI_SDA', p3='PI_SCL', p5='ALERT', p6='RESET_REQ')
    s = Svg(1120, 560, 'Three boards chained')
    s.text(560, 30, 'Three boards on one Raspberry Pi: 48 ports', 19, bold=True)
    s.box(150, 58, 240, 60, ['Raspberry Pi', 'plugged into J2 of board 1'], 'net', 15)
    s.box(20, 66, 100, 44, ['Network', 'Ethernet'], 'net', 12)
    s.line([(120, 88), (150, 88)], 'net', 3)
    for i in range(3):
        x = 70 + i * 345
        s.rect(x, 200, 310, 270, 'gnd', r=8, sw=2, fill='#f7faf8')
        s.text(x + 155, 262, f'Board {i + 1}', 20, bold=True)
        s.text(x + 155, 283, f'I²C address 0x{0x30 + i:02x}', 13, color=MUTED)
        s.box(x + 196, 200, 60, 32, ['J1'], 'usb', 12)
        s.box(x, 302, 46, 40, ['J9'], 'sig', 13)
        s.box(x + 264, 302, 46, 40, ['J8'], 'sig', 13)
        s.box(x, 356, 46, 40, ['J4'], 'v24', 13)
        s.box(x + 264, 356, 46, 40, ['J3'], 'v24', 13)
        s.line([(x + 46, 322), (x + 264, 322)], 'sig', 2, dash='5 4')
        s.line([(x + 46, 376), (x + 264, 376)], 'v24', 3)
        s.text(x + 155, 316, 'I²C, alert, reset', 11, color=MUTED)
        s.text(x + 155, 370, '24 V', 11, color=MUTED)
        s.box(x + 40, 424, 230, 40, [f'serial{16 * i + 1} – serial{16 * i + 16}', f'jacks P01–P16, SSH {3001 + 16 * i}–{3016 + 16 * i}'], 'rs', 13)
        if i:
            s.line([(x - 35, 322), (x, 322)], 'sig', 5)
            s.line([(x - 35, 376), (x, 376)], 'v24', 6)
        px = x + 226                                # USB cable: J1 of every board to a USB port of the Pi
        top = [None, 100, 76][i]
        if i == 0:
            s.line([(px, 200), (px, 160), (340, 160), (340, 118)], 'usb', 3)
        else:
            s.line([(px, 200), (px, top), (390, top)], 'usb', 3)
    s.line([(170, 118), (170, 200)], 'net', 5)
    s.text(162, 166, 'J2', 13, 'end', bold=True)
    s.text(760, 66, 'one USB cable from J1 of every board to the Pi', 13, color=C['usb'][1], bold=True)
    s.line([(14, 412), (70, 412)], 'v24', 5)
    s.text(12, 436, '24 V', 13, 'start', C['v24'][1], bold=True)
    s.text(12, 452, 'to J10', 12, 'start', C['v24'][1])
    s.text(560, 500, 'J3 and J8 plug straight into J4 and J9 of the next board, without a cable. The gap between the boards is 0.7 mm.', 13)
    s.text(560, 522, 'Rev B, C1 and D boards can be mixed. Connect the 24 V to board 1 only, and a Rev D board must be board 1 to use two supplies.', 13)
    s.text(560, 544, 'Give each board its own number from the Pi: hk-status set-board.', 12, color=MUTED)
    s.save('chain.svg')


# ------------------------------------------------------------------ signal path + buses
def signals(b):
    b.check('U6', p10='PI_SDA', p11='PI_SCL', p3='INA_SDA', p4='INA_SCL', p12='HUB_MR_N', p13='FTDI_RST_N', p16='UPDI', p18='ALERT', p19='RESET_REQ')
    b.check('J2', p3='PI_SDA', p5='PI_SCL', p7='ALERT', p11='RESET_REQ', p33='UPDI')
    s = Svg(1120, 600, 'Signals on one board')
    s.text(560, 30, 'Signals on one board', 19, bold=True)
    s.box(30, 90, 170, 70, ['Raspberry Pi', 'USB port'], 'net', 15)
    s.box(260, 90, 100, 70, ['J1', 'USB-C'], 'usb', 14)
    s.box(420, 90, 130, 70, ['U5', 'USB hub'], 'usb', 14)
    s.line([(200, 125), (260, 125)], 'usb', 3)
    s.line([(360, 125), (420, 125)], 'usb', 3)
    s.line([(550, 125), (590, 125)], 'usb', 3)
    s.line([(590, 90), (590, 294)], 'usb', 3)
    for i in range(4):
        y = 90 + i * 68
        s.line([(590, y), (620, y)], 'usb', 3, arrow=True)
        s.box(620, y - 26, 140, 52, [f'U{i + 1}  FT4232H', f'FT{i + 1}: USB to 4 UARTs'], 'usb', 12)
        s.line([(760, y), (800, y)], 'rs', 3)
        s.box(800, y - 26, 130, 52, [f'U{10 + 2 * i}, U{11 + 2 * i}', 'MAX3232E: RS-232'], 'rs', 12)
        s.line([(930, y), (970, y)], 'rs', 3)
        s.box(970, y - 26, 124, 52, [f'P{4 * i + 1:02d} – P{4 * i + 4:02d}', 'RJ45 jacks'], 'rs', 13)
    s.box(30, 380, 170, 190, ['Raspberry Pi', 'GPIO header J2'], 'net', 15)
    s.box(420, 380, 170, 190, ['U6  ATtiny3216', 'housekeeping', '0x30 / 0x31 / 0x32'], 'sig', 14)
    for y, t, kind in ((400, 'I²C (pins 3, 5)', 'sig'), (440, 'ALERT (pin 7)', 'sig'), (480, 'RESET_REQ (pin 11)', 'sig'),
                       (520, 'UPDI programming (pins 32, 33)', 'usb')):
        s.line([(200, y), (420, y)], kind, 2)
        s.text(310, y - 5, t, 11, color=MUTED)
    s.line([(222, 400), (222, 368)], 'sig', 2)
    s.dot(222, 400, 'sig')
    s.box(60, 334, 190, 34, ['J20, J21, J22: I²C add-ons'], 'sig', 11)
    s.line([(485, 380), (485, 160)], 'ic', 2, arrow=True)
    s.text(478, 260, 'HUB_MR_N: resets the hub', 11, 'end', MUTED)
    s.line([(540, 380), (540, 340), (690, 340), (690, 320)], 'ic', 2, arrow=True)
    s.text(700, 345, 'FTDI_RST_N: resets all four FT4232H', 11, 'start', MUTED)
    s.line([(590, 420), (690, 420)], 'sig', 2)
    s.text(640, 415, 'I²C', 11, color=MUTED)
    for i, (t, a) in enumerate((('U23', '+5 V sensor, 0x40'), ('U24', '+3.3 V sensor, 0x41'), ('U35', '24 V input sensor, 0x42'))):
        s.box(690 + i * 138, 396, 128, 48, [t, a], 'ic', 11)
    s.line([(590, 480), (690, 480)], 'ic', 2)
    s.box(690, 460, 128, 40, ['PA4', '24 V voltage'], 'v24', 11)
    s.box(828, 460, 266, 40, ['PA7', 'board ID; Rev D: also the two supplies'], 'v24', 11)
    s.line([(590, 535), (690, 535)], 'usb', 2)
    s.box(690, 515, 197, 40, ['J7', 'UPDI programmer'], 'usb', 11)
    s.box(897, 515, 197, 40, ['J19', 'debug UART, 115200 baud'], 'usb', 11)
    s.save('signals.svg')


# ------------------------------------------------------------------ connector pins
NICE = {'+24V_RAW': '+24 V', '+24V': '+24 V', '+3.3V': '3.3 V', '+3V3_MCU': '3.3 V', 'PI_SDA': 'SDA', 'PI_SCL': 'SCL', 'RESET_REQ': 'RESET',
        'DBG_TX': 'TX', 'DBG_RX': 'RX', 'FEED_A': 'A+', 'FEED_B': 'B+', '24V_BUCK5': 'buck', '24V_BUCK3': 'buck', '+3V3_HUB': 'hub', 'VCC3': 'FT',
        'VBUS_UP': 'VBUS', 'USB_UP_DP': 'D+', 'USB_UP_DM': 'D−', 'PI3.3': '3.3 V', 'PI_5V': '5 V', 'PITXD': 'TXD', 'PIRXD': 'RXD',
        'ID_SD': 'ID SD', 'ID_SC': 'ID SC', 'UPDI_PITX': 'UPDI', 'P01_RXD': 'RxD', 'P01_TXD': 'TxD'}


def pinouts(d, c1):
    rows = [('J10', d, 'J10, Rev D', '24 V in, screws'), ('J10', c1, 'J10, Rev C1', '24 V in, screws'), ('J3', d, 'J3, J4', '24 V chain'),
            ('J8', d, 'J8, J9', 'link between boards'), ('J11', d, 'J11, J12', '5 V and 3.3 V buck'), ('J13', d, 'J13', 'hub power'),
            ('J14', d, 'J14–J17', 'FT1–FT4 power'), ('J6', d, 'J6', 'Pi console, RS-232'), ('J7', d, 'J7', 'UPDI programmer'),
            ('J19', d, 'J19', 'ATtiny debug, 3.3 V'), ('J20', d, 'J20, J21', 'I²C headers'), ('J22', d, 'J22', 'Qwiic, I²C'), ('J23', d, 'J23', '24 V fan')]
    s = Svg(960, 362 + 46 * len(rows), 'Connector pinouts')
    s.text(480, 30, 'Connector pins (on headers, pin 1 is the square pad and has a printed 1)', 19, bold=True)
    for i, (ref, b, t, sub) in enumerate(rows):
        y = 60 + 46 * i
        s.text(24, y + 16, t, 14, 'start', bold=True)
        s.text(24, y + 31, sub, 11, 'start', MUTED)
        for j, (n, net) in enumerate((n, v) for n, v in b.pins(ref).items() if n.isdigit()):
            net = {'SPARE1': 'TX', 'SPARE2': 'RX'}.get(net, net) if ref == 'J19' else net
            kind = ('gnd' if net == 'GND' else 'v24' if '24V' in net or 'FEED' in net else 'v33' if '3' in net and 'V' in net or net == 'VCC3' else
                    'rs' if net.startswith('DBG') else 'sig')
            x = 190 + j * 84
            s.rect(x, y, 78, 36, kind, r=3 if n != '1' else 0, sw=1.5 if n != '1' else 2.5)
            s.text(x + 8, y + 23, n, 11, 'start', MUTED)
            s.text(x + 45, y + 24, NICE.get(net, net), 13, bold=True)

    def cell(x, y, w, n, net, first=False, size=12, stack=True):
        free = not net or net.startswith('unconnected')      # not on the connector, or connected to nothing
        t = '–' if free else NICE.get(net, net)
        kind = ('white' if free else 'gnd' if net == 'GND' else 'v24' if t in ('VBUS', '5 V') else 'v33' if t == '3.3 V' else
                'rs' if t.lower() in ('rxd', 'txd') else 'sig')
        s.rect(x, y, w, 36, kind, r=0 if first else 3, sw=2.5 if first else .8 if free else 1.5)
        s.text(x + (w / 2 if stack else 8), y + (13 if stack else 23), n, 10 if stack else 11, 'middle' if stack else 'start', MUTED)
        s.text(x + w / 2 + (0 if stack else 6), y + (28 if stack else 24), t, size, color=LINE if free else INK, bold=not free)

    for b in (d, c1):                                        # these three are the same on both boards
        if any(b.pins(r) != d.pins(r) for r in ('J1', 'J2', 'J5')):
            sys.exit('J1, J2 or J5 differs between the boards: the pinout drawing shows only one')
    rx = [int(n) for n, v in d.pins('J5').items() if v.endswith('_RXD')]
    j5 = d.pins('J5')
    if len(rx) != 16 or any((j5[str(n + 1)], j5[str(n + 2)], j5[str(n + 3)]) != ('GND', 'GND', j5[str(n)][:4] + 'TXD') for n in rx):
        sys.exit('the jacks of J5 are not all wired the same')
    y = 60 + 46 * len(rows)
    for t, sub, dy in (('J5, each jack', 'console port, RS-232', 0), ('J1', 'USB-C, data to the Pi', 46)):
        s.text(24, y + dy + 16, t, 14, 'start', bold=True)
        s.text(24, y + dy + 31, sub, 11, 'start', MUTED)
    for n in range(1, 9):
        cell(190 + (n - 1) * 84, y, 78, str(n), j5[str(n)], size=13, stack=False)
    for i in range(24):
        n = 'AB'[i // 12] + str(i % 12 + 1)
        cell(190 + i % 12 * 62.8, y + 46 + i // 12 * 40, 58, n, d.pins('J1').get(n))
    s.text(190, y + 138, 'VBUS is only measured: the USB cable does not power the board. The connector has no pins A2, A3, A10, A11 (and B).',
           11, 'start', MUTED)
    s.text(24, y + 172, 'J2, Raspberry Pi header', 14, 'start', bold=True)
    s.text(222, y + 172, '(the numbers are the Pi’s own pin numbers; – is not connected)', 11, 'start', MUTED)
    for n in range(1, 41):
        cell(24 + (n - 1) // 2 * 45.8, y + 184 + (n - 1) % 2 * 40, 42, str(n), d.pins('J2')[str(n)], n == 1, 10.5)
    s.text(24, y + 278, '3.3 V comes from the Pi. 5 V goes to the Pi. UPDI programs the ATtiny. RESET is RESET_REQ.', 11, 'start', MUTED)
    s.save('pinouts.svg')


def rj45(b):
    b.check('J5', p3='P01_RXD', p4='GND', p5='GND', p6='P01_TXD')
    s = Svg(820, 330, 'RJ45 console port pinout')
    s.text(410, 30, 'Console port (RJ45) to a Cisco-style console port', 19, bold=True)
    s.text(130, 66, 'Console server jack', 14, bold=True)
    s.text(690, 66, 'Device console port (RJ45)', 14, bold=True)
    left = {3: 'RxD (in)', 4: 'GND', 5: 'GND', 6: 'TxD (out)'}
    right = {3: 'TxD (out)', 4: 'GND', 5: 'GND', 6: 'RxD (in)'}
    for n in range(1, 9):
        y = 92 + (n - 1) * 24
        k = {3: 'rs', 6: 'usb', 4: 'gnd', 5: 'gnd'}.get(n)
        for x, t in ((40, left), (600, right)):
            s.rect(x, y - 10, 180, 20, k or 'white', r=2, sw=1)
            s.text(x + 14, y + 4, str(n), 12, bold=True)
            s.text(x + 100, y + 4, t.get(n, 'not used'), 12, color=INK if n in t else LINE)
        s.line([(220, y), (600, y)], k or 'white', 3 if k else 1, dash=None if k else '4 4')
    s.text(410, 304, 'Use an ordinary straight network patch cable, not a rollover cable: the crossing is done on the board.', 13)
    s.save('rj45.svg')


def main():
    os.makedirs(OUT, exist_ok=True)
    d = Board(os.path.join(ROOT, 'rev-D', 'usb-console-server.kicad_pcb'))
    c1 = Board(os.path.join(ROOT, 'rev-C1', 'usb-console-server.kicad_pcb'))
    for b, rev, f in ((c1, 'C1', 'rev-c1'), (d, 'D', 'rev-d')):
        board_map(b, rev, f'{f}-board.svg')
        power(b, rev, f'{f}-power.svg')
        wiring(b, rev, f'{f}-wiring.svg')
    chain(d)
    signals(d)
    pinouts(d, c1)
    rj45(d)
    testpoint_map.main()
    parts_map.main()


if __name__ == '__main__':
    main()
