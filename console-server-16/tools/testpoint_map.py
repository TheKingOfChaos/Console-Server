"""Draw the test point maps in docs/img/ from the KiCad boards. Run it again after moving a test point
(tools/doc_diagrams.py does that too).

    python3 tools/testpoint_map.py      writes rev-c1-testpoints.svg and rev-d-testpoints.svg
"""
import math
import os
import re
from xml.sax.saxutils import escape

import pcbnew

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
K, OX, OY = 7.2, 40, 96                                      # px per mm, board corner in the picture
PI = (84, -3, 56, 68)                                        # x, y, w, h of a fitted Pi, mm from the board corner
GROUPS = [('power', '#c0392b', r'24V|5V|3V3|3\.3V|PI3\.3|PI_5V|VBUS'), ('GND', '#1f2933', r'^GND$'),
          ('Pi 5 V switch', '#a4500f', r'GATE|VCAP'), ('Pi signals', '#1769aa', r'^PI|ALERT|RESET_REQ'),
          ('USB hub', '#7b3fa0', r'^HUB'), ('FT1–FT4', '#1e7d4f', r'VCORE|VCC3|FTDI'),
          ('ATtiny', '#8a6d00', r'INA_|PA7')]
SHOW = {'PI_5V': 'PI5V', 'Q1_GATE': 'GATE', 'LM_VCAP': 'VCAP', 'PI3.3': 'PI3.3'}


def kind(v):
    order = [2, 1, 5, 3, 6, 4, 0]                            # PITXD before "PI...", VCC3 before the rails
    for i in order:
        if re.search(GROUPS[i][2], v) and not (i == 3 and v in ('PI_5V', 'PI3.3')):
            return GROUPS[i]
    raise SystemExit(f'no group for {v}')


def draw(pcb, title, out):
    b = pcbnew.LoadBoard(pcb)
    e, mm = b.GetBoardEdgesBoundingBox(), pcbnew.ToMM
    x0, y0, bw, bh = (round(mm(v), 1) for v in (e.GetLeft(), e.GetTop(), e.GetWidth(), e.GetHeight()))
    px = lambda x: OX + (x - x0) * K
    py = lambda y: OY + (y - y0) * K
    W, H = round(OX * 2 + bw * K + 40), round(OY + bh * K + 56)
    s, tps = [], []
    l, t, r, u = OX + PI[0] * K, OY + PI[1] * K, OX + (PI[0] + PI[2]) * K, OY + (PI[1] + PI[3]) * K
    boxes = [(l, t, l, u), (r, t, r, u), (l, u, r, u)]       # labels stay clear of the parts and of the Pi's outline

    def rect(x, y, w, h, fill, line, extra=''):
        s.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{fill}" stroke="{line}" {extra}/>')

    def text(x, y, t, size, fill='#1f2933', bold=False, anchor='start'):
        s.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" fill="{fill}"'
                 f'{" font-weight=" + chr(34) + "600" + chr(34) if bold else ""}>{escape(t)}</text>')

    rect(0, 0, W, H, '#ffffff', 'none', 'rx="8"')
    text(W / 2, 30, title, 20, bold=True, anchor='middle')
    rect(OX, OY, bw * K, bh * K, '#f7faf8', '#455a64', 'stroke-width="2" rx="6"')
    rect(OX + PI[0] * K, OY + PI[1] * K, PI[2] * K, PI[3] * K, '#eef8fa', '#14748a', 'stroke-dasharray="7 5" rx="8"')
    text(OX + 112 * K, OY + 23 * K, 'Raspberry Pi', 17, '#14748a', True, 'middle')
    for f in b.GetFootprints():
        r = f.GetReference()
        if re.fullmatch(r'TP\d+', r):
            p = f.GetPosition()
            if f.IsFlipped():
                raise SystemExit(f'{r} is on the back')
            tps.append((int(r[2:]), px(mm(p.x)), py(mm(p.y)), f.GetValue(),
                        (re.findall(r'/(FT\d)/', f.Pads()[0].GetNetname()) or [''])[0]))
        elif re.fullmatch(r'J\d+|U\d+|L\d+|Q[12]|F\d+|D1[78]|H\d', r):
            q = [g.GetBoundingBox() for g in f.GraphicalItems() if g.GetLayer() == pcbnew.F_Fab
                 and g.GetClass() == 'PCB_SHAPE'] or [f.GetBoundingBox(False)]
            l, t = min(mm(v.GetLeft()) for v in q), min(mm(v.GetTop()) for v in q)
            w, h = max(mm(v.GetRight()) for v in q) - l, max(mm(v.GetBottom()) for v in q) - t
            if r[0] == 'H':
                p = f.GetPosition()
                cx, cy = px(mm(p.x)), py(mm(p.y))
                boxes.append((cx - 9, cy - 9, cx + 9, cy + 9))
                s.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="9" fill="#fff" stroke="#8794a1"/>')
                continue
            rect(px(l), py(t), w * K, h * K, '#e6eaee', '#9aa5b1', 'rx="2"')
            boxes.append((px(l), py(t), px(l) + w * K, py(t) + h * K))
            cx, cy = px(l) + w * K / 2, py(t) + h * K / 2
            name = 'console ports' if w > 80 else r
            turn = f' transform="rotate(-90 {cx:.1f} {cy:.1f})"' if h > 1.6 * w and w * K < 9 * len(name) + 6 else ''
            s.append(f'<text x="{cx:.1f}" y="{cy + 4:.1f}" font-size="{11 if w > 3.5 and h > 1.8 else 9}" '
                     f'text-anchor="middle" fill="#5b6875"{turn}>{name}</text>')
    # labels: the nearest free place around each point, the crowded points first
    dots = [(x - 7, y - 7, x + 7, y + 7) for _, x, y, *_ in tps]
    placed, lines = [], []
    hit = lambda a, c, m=1: a[0] < c[2] + m and c[0] < a[2] + m and a[1] < c[3] + m and c[1] < a[3] + m

    def cross(x1, y1, x2, y2, c):
        return any(hit((x1 + (x2 - x1) * i / 20, y1 + (y2 - y1) * i / 20) * 2, c, 1) for i in range(21))
    near = lambda p: sorted(math.hypot(p[1] - q[1], p[2] - q[2]) for q in tps)[3]
    for n, x, y, v, chip in sorted(tps, key=near):
        g, name = kind(v), f'{chip} {SHOW.get(v, v)}'.strip()
        w, best = max(7.6 * len(f'TP{n}') + 4, 6.4 * len(name) + 4), None
        for d in range(10, 100, 4):
            for a in range(0, 360, 15):
                ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
                cx, cy = x + ca * (d + w / 2), y + sa * (d + 13)
                box = (cx - w / 2, cy - 13, cx + w / 2, cy + 13)
                ex, ey = min(max(x, box[0]), box[2]), min(max(y, box[1]), box[3])
                if box[0] < OX + 3 or box[2] > OX + bw * K - 3 or box[1] < OY + 3 or box[3] > OY + bh * K - 3:
                    continue
                if any(hit(box, c) for c in boxes + dots + [q[0] for q in placed]) or any(cross(*q, box) for q in lines):
                    continue
                if any(cross(x, y, ex, ey, c) for c in [q for q in dots if q[0] != x - 7 or q[1] != y - 7]
                       + [q[0] for q in placed]):
                    continue
                score = math.hypot(ex - x, ey - y) + (0 if a % 90 == 0 else 3)
                if best is None or score < best[0]:
                    best = (score, box, ex, ey)
            if best:
                break
        if not best:
            raise SystemExit(f'no room for the label of TP{n}')
        placed.append((best[1], n, name, g[1]))
        lines.append((x, y, best[2], best[3]))
    for (x, y, ex, ey), q in zip(lines, placed):
        if math.hypot(ex - x, ey - y) > 10:
            s.append(f'<path d="M{x:.1f} {y:.1f}L{ex:.1f} {ey:.1f}" stroke="{q[3]}" stroke-width="1"/>')
    for n, x, y, v, _ in tps:
        s.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5.5" fill="#ffd75e" stroke="{kind(v)[1]}" stroke-width="2.2"/>')
    for box, n, name, col in placed:
        cx = (box[0] + box[2]) / 2
        text(cx, box[1] + 11, f'TP{n}', 12.5, col, True, 'middle')
        text(cx, box[1] + 23, name, 10, col, False, 'middle')
    x = OX
    for g in GROUPS:
        s.append(f'<circle cx="{x + 7}" cy="{H - 26}" r="5.5" fill="#ffd75e" stroke="{g[1]}" stroke-width="2.2"/>')
        text(x + 18, H - 21.5, g[0], 13, g[1], True)
        x += 48 + 8 * len(g[0])
    with open(out, 'w', encoding='utf-8') as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
                f'font-family="\'Segoe UI\', Helvetica, Arial, \'DejaVu Sans\', sans-serif" role="img" '
                f'aria-label="{title}"><title>{title}</title>\n' + '\n'.join(s) + '\n</svg>\n')
    print(os.path.basename(out), len(placed), 'test points')


def main():
    for sub, rev, out in (('rev-C1', 'Rev C1', 'rev-c1'), ('rev-D', 'Rev D', 'rev-d')):
        draw(os.path.join(PROJ, sub, 'usb-console-server.kicad_pcb'), f'{rev}: test points, seen from the top',
             os.path.join(PROJ, 'docs', 'img', out + '-testpoints.svg'))


if __name__ == '__main__':
    main()
