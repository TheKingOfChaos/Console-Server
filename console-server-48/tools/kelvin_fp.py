"""Rev C: four-terminal (Kelvin) footprints for two-terminal chip shunts.

Pads 1 and 4 are the stock power pads (current in / out). Pads 2 and 3 are small copper-only
sense pads (no mask opening, no paste) on the INNER edge of pads 1 and 4, joined to them by a
net tie ("1, 2" and "4, 3"). The sense pads stick out into the gap under the resistor body, so
the sense traces leave from the inner edge and run out of the gap in parallel, clear of the
current path. Pin numbering matches KiCad's Device:R_Shunt symbol (1/4 power, 2/3 sense).

    python3 tools/kelvin_fp.py      writes lib/console_server.pretty/R_1206_Kelvin and R_2512_Kelvin
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), 'lib', 'console_server.pretty')
STOCK = '/usr/share/kicad/footprints/Resistor_SMD.pretty'

SENSE_W = 0.5      # along the resistor axis: 0.1 mm overlap on the power pad + 0.4 mm into the gap
SENSE_H = 0.5


def build(stock, name, inner, desc):
    text = open(os.path.join(STOCK, stock + '.kicad_mod')).read()
    text = text.replace(f'(footprint "{stock}"', f'(footprint "{name}"', 1)
    text = re.sub(r'\(descr "[^"]*"\)', f'(descr "{desc}")', text, count=1)
    text = re.sub(r'\(property "Value" "[^"]*"', f'(property "Value" "{name}"', text, count=1)
    text = text.replace('(pad "2" smd', '(pad "4" smd', 1)
    cx = inner + 0.1 - SENSE_W / 2          # sense pad centre, |x|: 0.1 mm on the power pad, the rest in the gap
    pads = ''
    for num, sx in (('2', -cx), ('3', cx)):
        pads += (f'\t(pad "{num}" smd rect\n\t\t(at {sx:.4f} 0)\n\t\t(size {SENSE_W} {SENSE_H})\n'
                 f'\t\t(layers "F.Cu")\n\t)\n')
    # sense pads go after the last pad; net tie groups go before the first pad
    last = text.rfind('\t(pad ')
    end = text.find('\n\t)\n', last) + len('\n\t)\n')
    text = text[:end] + pads + text[end:]
    first = text.find('\t(pad ')
    text = text[:first] + '\t(net_tie_pad_groups "1, 2" "4, 3")\n' + text[first:]
    path = os.path.join(OUT, name + '.kicad_mod')
    open(path, 'w').write(text)
    return path


def main():
    os.makedirs(OUT, exist_ok=True)
    print(build('R_1206_3216Metric', 'R_1206_Kelvin', 0.9,
                'Rev C: 1206 chip shunt with Kelvin sense pads 2/3 on the inner pad edges (net tie 1-2, 4-3)'))
    print(build('R_2512_6332Metric', 'R_2512_Kelvin', 2.35,
                'Rev C: 2512 chip shunt with Kelvin sense pads 2/3 on the inner pad edges (net tie 1-2, 4-3)'))


if __name__ == '__main__':
    main()
