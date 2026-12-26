"""Draw the maps of all parts and write the parts list, from the KiCad boards. Run it again after a board change
(tools/doc_diagrams.py does that too).

    python3 tools/parts_map.py      writes docs/img/rev-c1-parts.svg, docs/img/rev-d-parts.svg and docs/parts.md
"""
import os
import re
from html import escape

import pcbnew

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
K, OX, OY, GRID = 14, 60, 130, 10                            # px per mm, board corner in the picture, mm per square
PI = (84, -3, 56, 68)                                        # x, y, w, h of a fitted Pi, mm from the board corner
COLS = 'ABCDEFGHIJKLMNO'
SECTIONS = [('Power', 'Power', '#fde2dc', '#c0392b'), ('USB hub', 'USB hub', '#e4dcf7', '#6b46c1'),
            ('FT1', 'FT1', '#d5f0e3', '#1d7f55'), ('FT2', 'FT2', '#eaf6c9', '#6a8a12'), ('FT3', 'FT3', '#d5f0e3', '#1d7f55'),
            ('FT4', 'FT4', '#eaf6c9', '#6a8a12'), ('Pi', 'Pi', '#dbe9fb', '#2563ab'),
            ('Housekeeping MCU', 'ATtiny', '#fff6bf', '#a08300'), ('Ports', 'Console ports', '#e6eaee', '#5b6875'),
            ('Root', 'Mounting', '#ffffff', '#8794a1')]
SEC = {s[0]: s for s in SECTIONS}
KINDS = [('U', 'Chips'), ('J', 'Connectors and jumpers'), ('JP', 'Solder jumpers'), ('D', 'Diodes and LEDs'), ('F', 'Fuses'),
         ('Q', 'Transistors'), ('L', 'Coils'), ('FB', 'Ferrite beads'), ('X', 'Crystals'), ('R', 'Resistors'),
         ('C', 'Capacitors'), ('TP', 'Test points'), ('H', 'Mounting holes')]
mm = pcbnew.ToMM


def split(ref):
    m = re.fullmatch(r'([A-Z]+)(\d+)', ref)
    return m[1], int(m[2])


def parts(pcb):
    """{ref: dict} with positions in mm from the board's top left corner."""
    b = pcbnew.LoadBoard(pcb)
    e = b.GetBoardEdgesBoundingBox()
    x0, y0 = mm(e.GetLeft()) + .05, mm(e.GetTop()) + .05     # the box includes half of the outline's 0.1 mm line
    w, h = round(mm(e.GetWidth()) - .1), round(mm(e.GetHeight()) - .1)
    out = {}
    for f in b.GetFootprints():
        ref = f.GetReference()
        if ref.startswith('LOGO'):
            continue
        if f.IsFlipped():
            raise SystemExit(f'{ref} is on the back: the map shows only the top')
        q = [g.GetBoundingBox() for g in f.GraphicalItems() if g.GetLayer() == pcbnew.F_Fab and g.GetClass() == 'PCB_SHAPE']
        q += [p.GetBoundingBox() for p in f.Pads()]
        l, t = min(mm(v.GetLeft()) for v in q) - x0, min(mm(v.GetTop()) for v in q) - y0
        r, u = max(mm(v.GetRight()) for v in q) - x0, max(mm(v.GetBottom()) for v in q) - y0
        cx, cy = min(max((l + r) / 2, 0), w - .01), min(max((t + u) / 2, 0), h - .01)
        out[ref] = dict(box=(l, t, r, u), value=f.GetValue(), dnp=f.IsDNP(), section=SEC[f.GetSheetname()],
                        square=f'{COLS[int(cx // GRID)]}{int(cy // GRID) + 1}')
    return out, w, h


def draw(P, bw, bh, title, out):
    s = []
    X, Y = (lambda x: OX + x * K), (lambda y: OY + y * K)
    W, H = round(OX * 2 + bw * K + 60), round(OY + bh * K + 60)

    def text(x, y, t, size, fill='#1f2933', bold=False, anchor='middle', extra=''):
        s.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size:.1f}" text-anchor="{anchor}" fill="{fill}"'
                 + (' font-weight="600"' if bold else '') + f'{extra}>{escape(t)}</text>')

    s.append(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')
    text(W / 2, 40, title, 30, bold=True)
    x = OX
    for _, name, fill, line in SECTIONS[:-1]:
        s.append(f'<rect x="{x}" y="60" width="26" height="18" rx="3" fill="{fill}" stroke="{line}" stroke-width="1.5"/>')
        text(x + 34, 75, name, 18, anchor='start')
        x += 72 + 10.5 * len(name)
    s.append(f'<rect x="{x}" y="60" width="26" height="18" rx="3" fill="#fff" stroke="#8794a1" stroke-width="1.5" stroke-dasharray="4 3"/>')
    text(x + 34, 75, 'not fitted', 18, anchor='start')
    s.append(f'<rect x="{OX}" y="{OY}" width="{bw * K:.1f}" height="{bh * K:.1f}" rx="8" fill="#f7faf8" stroke="#455a64" stroke-width="3"/>')
    for i in range(int(-(-bw // GRID))):
        if i:
            s.append(f'<path d="M{X(i * GRID):.1f} {OY}V{Y(bh):.1f}" stroke="#d3dae1"/>')
        text(X(i * GRID + min(GRID, bw - i * GRID) / 2), OY - 14, COLS[i], 22, '#5b6875', True)
    for i in range(int(-(-bh // GRID))):
        if i:
            s.append(f'<path d="M{OX} {Y(i * GRID):.1f}H{X(bw):.1f}" stroke="#d3dae1"/>')
        text(OX - 24, Y(i * GRID + min(GRID, bh - i * GRID) / 2) + 7, str(i + 1), 22, '#5b6875', True)
    s.append(f'<rect x="{X(PI[0]):.1f}" y="{Y(PI[1]):.1f}" width="{PI[2] * K}" height="{PI[3] * K}" rx="10" fill="none" '
             'stroke="#14748a" stroke-width="2" stroke-dasharray="12 8"/>')
    text(X(118), Y(46), 'under the Raspberry Pi', 22, '#14748a')
    area = lambda p: (p['box'][2] - p['box'][0]) * (p['box'][3] - p['box'][1])
    for ref, p in sorted(P.items(), key=lambda i: -area(i[1])):
        l, t, r, u = p['box']
        w, h, cx, cy = (r - l) * K, (u - t) * K, X((l + r) / 2), Y((t + u) / 2)
        _, _, fill, line = p['section']
        look = f'fill="{"#fff" if p["dnp"] else fill}" stroke="{line}" stroke-width="1.2"' + (' stroke-dasharray="4 3"' if p['dnp'] else '')
        s.append(f'<g><title>{ref}: {escape(p["value"])}, {p["square"]}{", not fitted" if p["dnp"] else ""}</title>')
        if split(ref)[0] in ('TP', 'H'):
            s.append(f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{w / 2:.1f}" ry="{h / 2:.1f}" {look}/>')
        else:
            s.append(f'<rect x="{X(l):.1f}" y="{Y(t):.1f}" width="{w:.1f}" height="{h:.1f}" rx="2" {look}/>')
        turn = h > w * 1.2
        a, c = (h, w) if turn else (w, h)
        size = min(c * .85, a / (.68 * len(ref)), 24)
        text(cx, cy + size * .36, ref, size, bold=True, extra=f' transform="rotate(-90 {cx:.1f} {cy:.1f})"' if turn else '')
        s.append('</g>')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
                f'font-family="\'Segoe UI\', Helvetica, Arial, \'DejaVu Sans\', sans-serif" role="img" '
                f'aria-label="{title}"><title>{title}</title>\n' + '\n'.join(s) + '\n</svg>\n')
    print(os.path.basename(out), len(P), 'parts')


def page(C1, D, out):
    s = ['# Parts map', '',
         '<!-- Written by tools/parts_map.py. Do not edit it by hand. -->', '',
         'Every part on the board, and where to find it. The board is divided into squares of 10 × 10 mm: letters from left to right,',
         'numbers from top to bottom. All parts are on the top side.', '',
         '1. Find the part in the list below. It gives the square, for example **C7**.',
         '2. Open the map of your board and look in that square.', '',
         'The labels are small: open the picture and zoom in.', '',
         '- [Rev D map](img/rev-d-parts.svg)', '- [Rev C1 map](img/rev-c1-parts.svg)', '',
         '![Rev D parts map](img/rev-d-parts.svg)', '',
         '## Parts list', '',
         ' · '.join(f'[{n}](#{n.lower().replace(" ", "-")})' for _, n in KINDS), '',
         'A dash means that the board does not have this part. FT1 to FT4 are the four USB chips with their ports, see',
         '[Power jumpers](hardware.md#power-jumpers). What each connector and test point does is in the',
         '[hardware reference](hardware.md).', '']
    left = set(C1) | set(D)
    for k, name in KINDS:
        refs = sorted((r for r in left if split(r)[0] == k), key=split)
        left -= set(refs)
        s += [f'### {name}', '', '| Part | Value | Section | Rev C1 | Rev D |', '|---|---|---|---|---|']
        for r in refs:
            c, d = C1.get(r), D.get(r)
            p = d or c
            both = lambda f: f(p) if not (c and d) or f(c) == f(d) else f'{f(c)} (Rev C1), {f(d)} (Rev D)'
            v, section = both(lambda q: q['value']), both(lambda q: q['section'][1])
            if (c and c['dnp']) or (d and d['dnp']):
                v += ', not fitted'
            if (c and d) and c['dnp'] != d['dnp']:
                raise SystemExit(f'{r} differs between the boards: say so in the list')
            s.append(f'| {r} | {v.replace("|", "/")} | {section} | {c["square"] if c else "–"} | {d["square"] if d else "–"} |')
        s.append('')
    if left:
        raise SystemExit(f'no heading for {sorted(left)}')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(s))
    print(os.path.basename(out))


def main():
    img = os.path.join(PROJ, 'docs', 'img')
    C1, w, h = parts(os.path.join(PROJ, 'rev-C1', 'usb-console-server.kicad_pcb'))
    draw(C1, w, h, 'Rev C1: all parts, seen from the top', os.path.join(img, 'rev-c1-parts.svg'))
    D, w, h = parts(os.path.join(PROJ, 'rev-D', 'usb-console-server.kicad_pcb'))
    draw(D, w, h, 'Rev D: all parts, seen from the top', os.path.join(img, 'rev-d-parts.svg'))
    page(C1, D, os.path.join(PROJ, 'docs', 'parts.md'))


if __name__ == '__main__':
    main()
