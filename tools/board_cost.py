#!/usr/bin/env python3
"""Estimated cost of each board, without the Raspberry Pi: tools/board_cost.py [--write]

Parts: JLCPCB's price today, read with adom-jlcpcb. Board and assembly: the formulas below.
--write puts the tables into the pages, between the lines <!-- cost --> and <!-- /cost -->.
Needs KiCad's pcbnew and adom-jlcpcb.

The prices for the bare board and the assembly were read from JLCPCB's quote page on 2026-12-08 to 11 by
https://github.com/RaemondBW/jlc-quoter. Assembly fees are also on https://jlcpcb.com/help/article/pcb-assembly-price
Not included: shipping, customs, VAT, spare parts that JLCPCB adds, X-ray."""
import concurrent.futures as cf, csv, datetime, json, math, os, re, subprocess, sys
import pcbnew

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORDERS = (5, 10)
C16 = 'console-server-16/rev-%s/usb-console-server.kicad_pcb'
C16_LOOSE = 'console-server-16/rev-%s/jlcpcb/usb-console-server_full_loose_parts.csv'
# name: board, size in m2, layers, outer copper oz, smallest via hole mm, parts bought loose
BOARDS = {
    'Rev C1': (C16 % 'C1', .150 * .155, 4, 1, .2, C16_LOOSE % 'C1'),
    'Rev D': (C16 % 'D', .150 * .155, 4, 1, .2, C16_LOOSE % 'D'),
    'Console Server 48': ('console-server-48/console-server-48.kicad_pcb', .390 * .155, 4, 1, .25, 'console-server-48/jlcpcb/console-server-48_hand_solder.csv'),
    'Console Server 32': ('console-server-32/console-server-32.kicad_pcb', .265 * .155, 4, 1, .25, 'console-server-32/jlcpcb/console-server-32_hand_solder.csv'),
    'Power Switch 16': ('power-16/power-16.kicad_pcb', .155 * .150, 2, 2, .3, 'power-16/jlcpcb/power-16_loose_parts.csv'),
    'Power Switch 32': ('power-32/power-32.kicad_pcb', .310 * .155, 2, 2, .3, 'power-32/jlcpcb/power-32_loose_parts.csv'),
}
PAGES = {'console-server-16': ('Rev C1', 'Rev D'), 'console-server-48': ('Console Server 48',), 'console-server-32': ('Console Server 32',),
         'power-16': ('Power Switch 16',), 'power-32': ('Power Switch 32',)}
LOOSE = ('C100114', 'C142723')   # jumper caps and fuses: never soldered


def up(x):
    return math.ceil(x * 10 - 1e-6) / 10


def bare(m2, layers, oz, via, n):
    """One order of n boards, 5 to 30, lead-free HASL, each board under 650 cm2."""
    a = m2 * n
    fee, rate = {2: (4, 96.25), 4: (25, 123.3)}[layers]
    usd = fee + up(a * rate) + up(1.053 + 4.5 * a if layers == 2 else 4.96 + 4.965 * a)
    if oz == 2:
        usd += up(33.08 + 66.16 * a)
    if via < .3:
        usd += 16.54 + (16.54 if via >= .25 else 24.81) * a
    return usd


def assembly(smd_joints, tht_joints, feeders, n):
    """One order, Economic, one side: setup, stencil, nitrogen, extended parts, solder joints."""
    return 8.24 + 1.55 + .83 + .0165 * n + 3.09 * feeders + .0017 * smd_joints * n + (3.61 + .0165 * tht_joints * n if tht_joints else 0)


def load(name):
    pcb, *_, loose = BOARDS[name]
    parts, smd, tht, placed = {}, 0, 0, 0
    kinds = {}
    folder = os.path.join(ROOT, os.path.dirname(pcb), 'jlcpcb')
    bom = next(f for f in sorted(os.listdir(folder)) if f.endswith('_bom_jlc.csv') and '_full_' not in f)
    order = {ref: r['LCSC Part #'] for r in csv.DictReader(open(os.path.join(folder, bom), encoding='utf-8-sig'))
             for ref in re.split(r'[, ]+', r['Designator'])}   # the order files use some other part numbers than the board
    for f in pcbnew.LoadBoard(os.path.join(ROOT, pcb)).GetFootprints():
        c = order.get(f.GetReference()) or dict(f.GetFieldsText()).get('LCSC', '')
        if f.IsDNP() or f.IsExcludedFromBOM() or not c or c in LOOSE:
            continue
        through = any(p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH for p in f.Pads()) and not f.GetAttributes() & pcbnew.FP_SMD
        pins = len({(p.GetNumber(), p.GetPosition().x, p.GetPosition().y) for p in f.Pads() if p.GetNumber()})
        parts[c] = parts.get(c, 0) + 1
        kinds[c] = through
        placed += 1
        smd, tht = (smd, tht + pins) if through else (smd + pins, tht)
    for r in csv.DictReader(open(os.path.join(ROOT, loose), encoding='utf-8-sig')):
        if r['LCSC Part Number'] in LOOSE:
            parts[r['LCSC Part Number']] = int(re.match(r'\d+', r['Qty per board'])[0])
    return parts, kinds, smd, tht, placed


def price(c):
    for _ in range(3):
        o = subprocess.run(['adom-jlcpcb', 'part', c], capture_output=True, text=True, timeout=40).stdout
        try:
            p = json.loads(o[o.index('{'):o.rindex('}') + 1])['components'][0]
            if p['price_tiers']:
                return c, p
        except (ValueError, KeyError, IndexError):
            pass
    sys.exit(f'no price for {c}')


def usd(p, n):
    return next((t['usd'] for t in reversed(p['price_tiers']) if t['from'] <= n), p['price_tiers'][0]['usd'])


def main():
    data = {b: load(b) for b in BOARDS}
    with cf.ThreadPoolExecutor(6) as ex:
        info = dict(ex.map(price, sorted({c for d in data.values() for c in d[0]})))
    cost = {}
    for b, (parts, kinds, smd, tht, placed) in data.items():
        feeders = sum(1 for c, through in kinds.items() if not through and not info[c]['is_basic'] and not info[c]['is_preferred'])
        for n in ORDERS:
            cost[b, n] = (sum(usd(info[c], n * q) * q for c, q in parts.items()), bare(*BOARDS[b][1:5], n) / n, assembly(smd, tht, feeders, n) / n)
        print(f'{b}: {placed} parts soldered, {smd} SMD joints, {tht} through-hole pins, {feeders} extended types;',
              '; '.join(f'{n} boards: parts {cost[b, n][0]:.2f} board {cost[b, n][1]:.2f} assembly {cost[b, n][2]:.2f} = {sum(cost[b, n]):.2f}' for n in ORDERS))
    if '--write' not in sys.argv:
        return
    day = datetime.date.today().isoformat()
    for page, names in PAGES.items():
        cols = [(b, n) for b in names for n in ORDERS]
        head = [f'{b}, {n} boards' if len(names) > 1 else f'Order of {n} boards' for b, n in cols]
        rows = ['| USD for each board | ' + ' | '.join(head) + ' |', '|---|' + '--:|' * len(cols)]
        for i, label in enumerate(('Parts', 'Bare board', 'Assembly by JLCPCB')):
            rows.append(f'| {label} | ' + ' | '.join(f'{cost[c][i]:.0f}' for c in cols) + ' |')
        rows.append('| **Total for each board** | ' + ' | '.join(f'**about {5 * round(sum(cost[c]) / 5)}**' for c in cols) + ' |')
        rows.append('| Whole order | ' + ' | '.join(f'about {10 * round(sum(cost[c]) * c[1] / 10)}' for c in cols) + ' |')
        f = os.path.join(ROOT, page, 'README.md')
        s = open(f).read()
        s, k = re.subn(r'(<!-- cost -->\n).*?(\n<!-- /cost -->)', lambda m: m[1] + f'Estimate of {day}, in US dollars:\n\n' + '\n'.join(rows) + m[2], s, flags=re.S)
        if k != 1:
            sys.exit(f'{f}: no place for the cost table')
        open(f, 'w').write(s)


if __name__ == '__main__':
    main()
