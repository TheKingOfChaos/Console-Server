"""One BOM with everything on a board: SMD parts (fitted by JLCPCB), through-hole parts (hand-soldered)
and the loose jumper caps.

    python3 tools/bom_complete.py      writes bom/usb-console-server_bom_complete.csv

Reads bom/usb-console-server_bom.csv (kicad-cli export, DNP excluded) and the hand-solder set and loose
parts from tools/jlc_export.py. Test points and mounting holes are not in the BOM (copper only).
"""
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from jlc_export import EXTRA, HAND_SOLDER  # noqa: E402

SRC = os.path.join(PROJ, 'bom', 'usb-console-server_bom.csv')
OUT = os.path.join(PROJ, 'bom', 'usb-console-server_bom_complete.csv')


def refkey(r):
    m = re.match(r'([A-Z]+)(\d+)', r)
    return (m.group(1), int(m.group(2))) if m else (r, 0)


def main():
    rows = []
    for r in csv.DictReader(open(SRC)):
        refs = sorted(r['Designator'].split(','), key=refkey)
        tht = [x for x in refs if x in HAND_SOLDER]
        smd = [x for x in refs if x not in HAND_SOLDER]
        for group, kind, who in ((smd, 'SMD', 'JLCPCB assembly'), (tht, 'Through-hole', 'Hand solder')):
            if group:
                rows.append({'Qty per board': len(group), 'Designators': ','.join(group), 'Value': r['Value'],
                             'Footprint': r['Footprint'].split(':')[-1], 'LCSC': r['LCSC'], 'Spec': r['Spec'],
                             'Mounting': kind, 'Fitted by': who, 'Note': r['Note']})
    for lcsc, qty, value, note in EXTRA:
        rows.append({'Qty per board': qty, 'Designators': '-', 'Value': value, 'Footprint': '-', 'LCSC': lcsc,
                     'Spec': '', 'Mounting': 'Loose part', 'Fitted by': 'Hand (fit on the header)', 'Note': note})
    order = {'SMD': 0, 'Through-hole': 1, 'Loose part': 2}
    rows.sort(key=lambda r: (order[r['Mounting']], refkey(r['Designators'].split(',')[0])))
    cols = ['Item', 'Qty per board', 'Designators', 'Value', 'Footprint', 'LCSC', 'Spec', 'Mounting', 'Fitted by', 'Note']
    with open(OUT, 'w', newline='') as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        for i, r in enumerate(rows, 1):
            w.writerow({'Item': i, **r})
    n = {k: sum(r['Qty per board'] for r in rows if r['Mounting'] == k) for k in order}
    lines = {k: sum(1 for r in rows if r['Mounting'] == k) for k in order}
    print(f'{OUT}: {len(rows)} lines; SMD {lines["SMD"]} lines / {n["SMD"]} parts, '
          f'through-hole {lines["Through-hole"]} lines / {n["Through-hole"]} parts, loose {n["Loose part"]}')


if __name__ == '__main__':
    main()
