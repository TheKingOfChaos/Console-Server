"""Parts list with today's JLCPCB stock and price: tools/bom.py [boards, default 10] -> bom/power-32_bom.csv
Read from the board's footprints. The 32 fuses are not on the board, so they are added here."""
import collections, concurrent.futures as cf, csv, datetime, json, os, re, subprocess, sys
import pcbnew
P = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N = int(sys.argv[1]) if len(sys.argv) > 1 else 10
FUSE = 'C142723'   # Littelfuse 02153.15MXP: T3.15A H 250 V, ceramic, slow, breaks 1500 A

def part(c):
    for _ in range(3):
        o = subprocess.run(['adom-jlcpcb', 'part', c], capture_output=True, text=True, timeout=30).stdout
        if '{' in o and 'OK' in o:
            return c, json.loads(o[o.index('{'):o.rindex('}') + 1])['components'][0], o.split('\n')[0]
    return c, None, ''

g = collections.defaultdict(list)
b = pcbnew.LoadBoard(os.path.join(P, 'power-32.kicad_pcb'))
for f in b.GetFootprints():
    if f.IsDNP() or f.IsExcludedFromBOM():
        continue
    d = dict(f.GetFieldsText())
    g[(d.get('LCSC', ''), f.GetValue(), f.GetFPIDAsString(), d.get('Spec', ''))].append(f.GetReference())
g[(FUSE, 'T3.15A H 250V', '5x20 mm', 'ceramic, slow')] = [f'in F{n}' for n in range(1, 33)]
with cf.ThreadPoolExecutor(6) as ex:
    info = {c: (i, l) for c, i, l in ex.map(part, sorted({k[0] for k in g if k[0]}))}
key = lambda r: (r.startswith('in '), re.sub(r'\d', '', r), int(re.sub(r'\D', '', r)))   # the fuses last
total, day = 0, datetime.date.today().isoformat()
with open(os.path.join(P, 'bom/power-32_bom.csv'), 'w', newline='') as fh:
    w = csv.writer(fh)
    w.writerow(['Reference', 'Qty', 'Value', 'Footprint', 'Spec', 'MPN', 'Source', 'LCSC', 'Stock', 'Stock date', 'USD each', 'JLCPCB type'])
    for (c, v, fp, sp), refs in sorted(g.items(), key=lambda x: key(sorted(x[1], key=key)[0])):
        i, line = info.get(c, (None, ''))
        m = re.search(r'([\d,]+) in stock', line)
        stock = int(m.group(1).replace(',', '')) if m else -1
        need = N * len(refs)
        usd = next((t['usd'] for t in reversed(i['price_tiers']) if t['from'] <= need), i['price_tiers'][0]['usd']) if i and i.get('price_tiers') else 0
        total += usd * len(refs)
        w.writerow(['in F1-F32' if c == FUSE else ','.join(sorted(refs, key=key)), len(refs), v, fp, sp, i['mfr'] if i else '', 'JLCPCB', c, stock, day, usd,
                    'basic' if i and i['is_basic'] else 'extended'])
        if not i or stock < need * 2 or usd * len(refs) > 4:
            print(('LOW ' if stock < need else 'thin' if stock < need * 2 else '    '), c, v, i['mfr'] if i else 'NOT FOUND', 'x', len(refs), 'stock', stock, f'${usd * len(refs):.2f} a board')
print(len(g), 'lines,', sum(map(len, g.values())), f'parts; ${total:.0f} a board in parts at {N} boards')
