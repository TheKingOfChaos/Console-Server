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
    for layer, g, w in (('F.Fab', 0, .1), ('F.SilkS', .12, .12), ('F.CrtYd', 0 if 'KF128' in name else .1, .05)):
        o.append(f' (fp_rect (start {x0 - g:.2f} {y0 - g:.2f}) (end {x1 + g:.2f} {y1 + g:.2f}) (stroke (width {w}) (type solid)) (fill no) (layer "{layer}"))')
    if front is not None:
        o.append(f' (fp_line (start {x0:.2f} {front:.2f}) (end {x1:.2f} {front:.2f}) (stroke (width 0.3) (type solid)) (layer "F.Fab"))')
    for n, x, y, w, h, dw, dh in pads:
        shape = 'rect' if n == '1' else 'oval' if w != h else 'circle'
        drill = f'(drill {dw})' if dw == dh else f'(drill oval {dw} {dh})'
        o.append(f' (pad "{n}" thru_hole {shape} (at {x} {y}) (size {w} {h}) {drill} (layers "*.Cu" "*.Mask"))')
    open(os.path.join(D, name + '.kicad_mod'), 'w').write('\n'.join(o) + '\n)\n')


# HF115F-I datasheet p. 176: 29 x 12.7 body, coil pins 2.6 from the end, contacts at 20.16 and 25.20, rows 7.56, holes 1.3
fp('Relay_HF115F-I_1H3', 'Hongfa HF115F-I 1 form A, 5 mm', [('A1', 0, 0, 2.2, 2.2, 1.3, 1.3), ('A2', 0, 7.56, 2.2, 2.2, 1.3, 1.3)] +
   [(n, x, y, 2.4, 2.4, 1.3, 1.3) for n, x in (('13', 20.16), ('14', 25.2)) for y in (0, 7.56)], (-2.6, -2.57, 26.4, 10.13))
# KF128-7.62 drawing rev A: holes 1.4, pins 5.2 from the wire side (here the lower side), depth 10.5
fp('KF128-7.62-3P', 'KEFA KF128-7.62 screw terminal, 24 A', [(str(i + 1), 7.62 * i, 0, 2.6, 2.6, 1.4, 1.4) for i in range(3)], (-3.81, -5.3, 19.05, 5.2), 5.2)
# HB9500M-9.5 drawing: pins 1.5 x 0.7, 3.95 from the closed side, depth 16
fp('HB9500M-9.5-3P', 'Kangnex HB9500M-9.5 barrier terminal with cover, 32 A', [(str(i + 1), 9.5 * i, 0, 3.6, 3.6, 1.9, 1.9) for i in range(3)], (-5.5, -3.95, 24.5, 12.05), 12.05)
# PTF-15 drawing 009: pins 0.4 x 1.2, 22.6 apart, cover 26.6 x 9
fp('Fuseholder_PTF-15_5x20', 'XFCN PTF-15 holder with cover for 5 x 20 mm fuses, 250 V 6.3 A', [('1', 0, 0, 2.8, 2.8, 1.5, 1.5), ('2', 22.6, 0, 2.8, 2.8, 1.5, 1.5)], (-2, -4.5, 24.6, 4.5))
# ZHTM104B p. 2: S pins 0.8 dia, 12.8 apart; P2 7.5 and P1 16.95 above them, bars 4.0 x 1.5
fp('CT_ZHTM104B', 'Zhenhengtong ZHTM104B current transformer 20 A 2000:1', [('S1', 6.4, 0, 1.8, 1.8, 1.1, 1.1), ('S2', -6.4, 0, 1.8, 1.8, 1.1, 1.1),
   ('P2', 0, -7.5, 5.6, 3.2, 4.4, 1.9), ('P1', 0, -16.95, 5.6, 3.2, 4.4, 1.9)], (-8.5, -17.9, 8.5, 2.4))
print(sorted(os.listdir(D)))
