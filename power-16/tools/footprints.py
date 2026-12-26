"""Footprints drawn from the makers' drawings (mm, seen from the top). Run: python3 tools/footprints.py"""
import os
D = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib', 'power16.pretty')


def fp(name, descr, pads, body, front=None):
    """pads: (number, x, y, pad w, pad h, drill w, drill h); body: x0 y0 x1 y1; front: y of the wire side."""
    x0, y0, x1, y1 = body
    o = [f'(footprint "{name}" (version 20241229) (generator "power16") (layer "F.Cu")', f' (descr "{descr}") (attr through_hole)',
         f' (property "Reference" "REF**" (at {(x0 + x1) / 2:.2f} {y0 - 1.2:.2f} 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))',
         f' (property "Value" "{name}" (at {(x0 + x1) / 2:.2f} {(y0 + y1) / 2:.2f} 0) (layer "F.Fab") (hide yes) (effects (font (size 1 1) (thickness 0.15))))',
         f' (fp_text user "${{REFERENCE}}" (at {(x0 + x1) / 2:.2f} {(y0 + y1) / 2:.2f} 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))']
    for layer, g, w in (('F.Fab', 0, .1), ('F.SilkS', .12, .12), ('F.CrtYd', 0 if 'KF127A' in name else .1, .05)):
        o.append(f' (fp_rect (start {x0 - g:.2f} {y0 - g:.2f}) (end {x1 + g:.2f} {y1 + g:.2f}) (stroke (width {w}) (type solid)) (fill no) (layer "{layer}"))')
    if 'KF127A' in name:                                    # stepped: the lower level sits half a pitch aside
        o = [l for l in o if 'fp_rect' not in l]
        for layer, w in (('F.Fab', .1), ('F.SilkS', .12), ('F.CrtYd', .05)):
            pts = [(x0, y1), (x1, y1), (x1, -4.6), (x1 - 2.54, -4.6), (x1 - 2.54, y0), (x0 - 2.54, y0), (x0 - 2.54, -4.6), (x0, -4.6)]
            o.append(f' (fp_poly (pts {" ".join(f"(xy {a:.2f} {b:.2f})" for a, b in pts)}) (stroke (width {w}) (type solid)) (fill no) (layer "{layer}"))')
    if front is not None:
        o.append(f' (fp_line (start {x0:.2f} {front:.2f}) (end {x1:.2f} {front:.2f}) (stroke (width 0.3) (type solid)) (layer "F.Fab"))')
    for n, x, y, w, h, dw, dh in pads:
        shape = 'rect' if n == '1' else 'oval' if w != h else 'circle'
        drill = f'(drill {dw})' if dw == dh else f'(drill oval {dw} {dh})'
        o.append(f' (pad "{n}" thru_hole {shape} (at {x} {y}) (size {w} {h}) {drill} (layers "*.Cu" "*.Mask"))')
    # printed outline: just inside the body, with gaps at the pads; nothing on the wire side, which is the board edge
    o = [l for l in o if 'F.SilkS' not in l or 'property' in l]
    i = .25 if 'KF127A' in name else .1
    p = [(x0 + i, y1 - i), (x1 - i, y1 - i), (x1 - i, y0 + i), (x0 + i, y0 + i)]
    if 'KF127A' in name:
        p = [(x0 + i, y1 - i), (x1 - i, y1 - i), (x1 - i, -4.35), (x1 - 2.54 - i, -4.35), (x1 - 2.54 - i, y0 + .8), (x0 - 2.54 + i, y0 + .8), (x0 - 2.54 + i, -4.85), (x0 + i, -4.85)]
    for (ax, ay), (bx, by) in zip(p, p[1:] + p[:1]):
        n = max(1, round(((bx - ax) ** 2 + (by - ay) ** 2) ** .5 / .1)); run = None
        for k in range(n + 1):
            x, y = ax + (bx - ax) * k / n, ay + (by - ay) * k / n
            free = all(abs(x - q[1]) > q[3] / 2 + .25 or abs(y - q[2]) > q[4] / 2 + .25 for q in pads) and not ('KF127A' in name and y < y0 + .9 and ay == by) and not ('HB9500M' in name and y > y1 - .2)
            if free and run is None:
                run = (x, y)
            if run and (not free or k == n):
                if (x, y) != run:
                    o.append(f' (fp_line (start {run[0]:.2f} {run[1]:.2f}) (end {x:.2f} {y:.2f}) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))')
                run = None
    o.append(f' (model "${{KIPRJMOD}}/lib/power16.3dshapes/{name}.step" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))')
    open(os.path.join(D, name + '.kicad_mod'), 'w').write('\n'.join(o) + '\n)\n')


# HF46F-G datasheet p. 136 (hole pattern there is seen from below): 20.5 x 7 body, coil pins 4.7 apart, contacts at 11.5 and 18.5, holes 1.1
fp('Relay_HF46F-G', 'Hongfa HF46F-G 1 form A, 7 mm', [('A1', 0, 0, 2, 2, 1.1, 1.1), ('A2', 0, -4.7, 2, 2, 1.1, 1.1), ('13', 11.5, 0, 2.2, 2.2, 1.1, 1.1), ('14', 18.5, 0, 2.2, 2.2, 1.1, 1.1)], (-1.05, -5.85, 19.45, 1.15))
# KF127A-5.08 drawing rev A: 1-3 upper level, 4-6 lower level 10.16 in front and 2.54 aside, depth 18.6, holes 1.4. Pole 1 on the right seen from the wire side
fp('KF127A-5.08-2x3P', 'KEFA KF127A-5.08 two-level screw terminal, 15 A 250 V', [(str(i + 1), 5.08 * i, 0, 2.2, 2.2, 1.4, 1.4) for i in range(3)] +
   [(str(i + 4), 5.08 * i - 2.54, -10.16, 2.2, 2.2, 1.4, 1.4) for i in range(3)], (-2.54, -14.4, 12.7, 4.2), -14.4)
# HB9500M-9.5 drawing: pins 1.5 x 0.7, 3.95 from the closed side, depth 16
fp('HB9500M-9.5-3P', 'Kangnex HB9500M-9.5 barrier terminal with cover, 32 A', [(str(i + 1), 9.5 * i, 0, 3.6, 3.6, 1.9, 1.9) for i in range(3)], (-5.5, -3.95, 24.5, 12.05), 12.05)
# PTF-15 drawing 009: pins 0.4 x 1.2, 22.6 apart, cover 26.6 x 9
fp('Fuseholder_PTF-15_5x20', 'XFCN PTF-15 holder with cover for 5 x 20 mm fuses, 250 V 6.3 A', [('1', 0, 0, 2.8, 2.8, 1.5, 1.5), ('2', 22.6, 0, 2.8, 2.8, 1.5, 1.5)], (-2, -4.5, 24.6, 4.5))
# ZHTM104B p. 2: S pins 0.8 dia, 12.8 apart; P2 7.5 and P1 16.95 above them, bars 4.0 x 1.5
fp('CT_ZHTM104B', 'Zhenhengtong ZHTM104B current transformer 20 A 2000:1', [('S1', 6.4, 0, 1.8, 1.8, 1.1, 1.1), ('S2', -6.4, 0, 1.8, 1.8, 1.1, 1.1),
   ('P2', 0, -7.5, 5.6, 3.2, 4.4, 1.9), ('P1', 0, -16.95, 5.6, 3.2, 4.4, 1.9)], (-8.5, -17.9, 8.5, 2.4))
print(sorted(os.listdir(D)))
