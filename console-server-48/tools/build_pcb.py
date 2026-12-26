"""Build console-server-48.kicad_pcb: every footprint placed, no copper yet.

  power, Raspberry Pi, MCU   at their Rev D positions (read from tools/revd_layout.json), so its copper can be reused
  hub + USB-C                top middle
  six CH348L clusters        one template, above their own four jack columns
  three RJ45 blocks          bottom edge
Run from anywhere:  python3 tools/build_pcb.py
"""
import collections
import json
import os
import subprocess
import sys
import tempfile

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from sexp import parse, find, first  # noqa: E402

NAME = 'console-server-48'
STOCK_FP = os.path.expanduser(os.environ.get('KICAD_CACHE', '~/.cache/console-server-48')) + '/footprints'
OX, OY = 30.0, 30.0
W, H = 390.0, 155.0
PITCH = 119.0                # block to block: the shield pins of two blocks need room between them
RJ_Y = H - 16.49
RJ_X = [W / 2 + PITCH * k for k in (-1, 0, 1)]
CL_W = 57.5
CL_X = [x + s * 28.75 for x in RJ_X for s in (-1, 1)]         # cluster centres
Y_CH, Y_MAX = 95.0, 118.5
HUB = (195.0, 25.0)
FILTER = {'L3': (42.4, 62.0, 0), 'C301': (39.3, 68.3, 270), 'C302': (42.5, 68.3, 270)}     # 24 V input filter, copper in input_filter.py
FANS = {'J24': (48.0, 4.0, 0), 'J25': (62.0, 4.0, 0)}         # wired in fan_headers.py
DIODE2 = {'D29': (18.5, 12.7, 0)}                            # in parallel with D1, copper in d1_copper.py
mm, to = pcbnew.FromMM, pcbnew.ToMM


def P(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


def netlist():
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, 'n.net')
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', path,
                        os.path.join(PROJ, NAME + '.kicad_sch')], check=True, capture_output=True)
        root = parse(open(path).read())
    comps, pins = {}, collections.defaultdict(dict)
    for c in find(first(root, 'components'), 'comp'):
        props = {first(p, 'name')[1]: (first(p, 'value')[1] if first(p, 'value') else '') for p in find(c, 'property')}
        fields = {first(f, 'name')[1]: (f[2] if len(f) > 2 and not isinstance(f[2], list) else '')
                  for f in find(first(c, 'fields') or [], 'field')}
        sp = first(c, 'sheetpath')
        comps[first(c, 'ref')[1]] = dict(value=first(c, 'value')[1], fp=first(c, 'footprint')[1], sheet=first(sp, 'names')[1],
                                         path=first(sp, 'tstamps')[1] + first(c, 'tstamps')[1], fields=fields, props=props)
    for n in find(first(root, 'nets'), 'net'):
        for node in find(n, 'node'):
            pins[first(node, 'ref')[1]][first(node, 'pin')[1]] = first(n, 'name')[1]
    return comps, pins


class Board:
    def __init__(self, comps, pins):
        self.b, self.comps, self.pins = pcbnew.CreateEmptyBoard(), comps, pins
        self.b.SetCopperLayerCount(4)
        self.nets, self.fps, self.box, self.warn = {}, {}, {}, []
        for ref, c in comps.items():
            self.add(ref, c)

    def net(self, name):
        if name not in self.nets:
            self.nets[name] = pcbnew.NETINFO_ITEM(self.b, name)
            self.b.Add(self.nets[name])
        return self.nets[name]

    def add(self, ref, c):
        lib, name = c['fp'].split(':')
        fp = pcbnew.FootprintLoad(f'{PROJ}/lib/{lib}.pretty' if lib == 'console_server' else f'{STOCK_FP}/{lib}.pretty', name)
        assert fp, c['fp']
        fp.SetFPID(pcbnew.LIB_ID(lib, name)); fp.SetReference(ref); fp.SetValue(c['value'])
        fp.SetPath(pcbnew.KIID_PATH(c['path']))
        fp.SetSheetname(c['sheet'].strip('/').split('/')[-1] or 'Root'); fp.SetSheetfile(c['props'].get('Sheetfile', ''))
        for k, v in c['fields'].items():
            if k in ('Footprint', 'Reference', 'Value'):
                continue
            if k in ('Datasheet', 'Description'):
                fp.GetField(pcbnew.FIELD_T_DATASHEET if k == 'Datasheet' else pcbnew.FIELD_T_DESCRIPTION).SetText(v)
            else:
                f = pcbnew.PCB_FIELD(fp, pcbnew.FIELD_T_USER, k)
                f.SetText(v); f.SetVisible(False); f.SetLayer(pcbnew.F_Fab); fp.Add(f)
        fp.SetDNP('dnp' in c['props']); fp.SetExcludedFromBOM('exclude_from_bom' in c['props'])
        for pad in fp.Pads():
            n = self.pins[ref].get(pad.GetNumber())
            if n:
                pad.SetNet(self.net(n))
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8))); fp.Reference().SetTextThickness(mm(0.12))
        self.b.Add(fp); self.fps[ref] = fp

    def bounds(self, ref):
        fp = self.fps[ref]
        bs = [p.GetBoundingBox() for p in fp.Pads()]
        c = fp.GetCourtyard(pcbnew.F_CrtYd)
        if c.OutlineCount():
            bs.append(c.BBox())
        return (min(to(b.GetLeft()) for b in bs) - OX, min(to(b.GetTop()) for b in bs) - OY,
                max(to(b.GetRight()) for b in bs) - OX, max(to(b.GetBottom()) for b in bs) - OY)

    def clash(self, bx, gap=0.0):
        return [r for r, b in self.box.items() if bx[0] < b[2] + gap and bx[2] > b[0] - gap and bx[1] < b[3] + gap and bx[3] > b[1] - gap]

    def place(self, ref, x, y, rot=0, check=True):
        fp = self.fps[ref]
        fp.SetOrientationDegrees(rot); fp.SetPosition(P(x, y))
        bx = self.bounds(ref)
        if check and self.clash(bx, -0.02):
            self.warn.append((ref, self.clash(bx, -0.02)))
        self.box[ref] = bx

    def near(self, ref, x, y, rots=(0, 90), gap=0.15, reach=12.0, region=None):
        """closest free spot to (x, y)"""
        fp, n = self.fps[ref], int(reach / 0.5)
        for dx, dy in sorted(((i * 0.5, j * 0.5) for i in range(-n, n + 1) for j in range(-n, n + 1)), key=lambda p: p[0] ** 2 + p[1] ** 2):
            for rot in rots:
                fp.SetOrientationDegrees(rot); fp.SetPosition(P(x + dx, y + dy))
                bx = self.bounds(ref)
                if bx[0] < 0.6 or bx[1] < 0.6 or bx[2] > W - 0.6 or bx[3] > H - 0.6:
                    continue
                if region and (bx[0] < region[0] or bx[1] < region[1] or bx[2] > region[2] or bx[3] > region[3]):
                    continue
                if not self.clash(bx, gap):
                    self.box[ref] = bx
                    return
        raise RuntimeError(f'no room for {ref} near {x:.1f},{y:.1f}')

    def pad(self, ref, num):
        p = next(p for p in self.fps[ref].Pads() if p.GetNumber() == str(num)).GetPosition()
        return to(p.x) - OX, to(p.y) - OY


def last(n):
    return n.split('/')[-1]


def signature(value, nets):
    return value, tuple(sorted((p, last(n)) for p, n in nets.items() if not last(n).startswith('unconnected')))


def text(bd, s, x, y, size=1.0, layer=pcbnew.F_SilkS):
    t = pcbnew.PCB_TEXT(bd.b)
    t.SetText(s); t.SetPosition(P(x, y)); t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size))); t.SetTextThickness(mm(size * 0.15))
    t.SetMirrored(layer == pcbnew.B_SilkS)
    bd.b.Add(t)


def place_revd(bd):
    """Power, Pi and MCU parts where Rev D has them, matched by value and nets (references differ)."""
    pool = collections.defaultdict(list)
    for r in json.load(open(os.path.join(HERE, 'revd_layout.json')))['parts']:
        pool[signature(r['value'], r['nets'])].append(r)
    miss = []
    for ref, c in bd.comps.items():
        if c['sheet'].split('/')[1] not in ('Power', 'Pi', 'Housekeeping MCU'):
            continue
        if ref in FILTER or ref in FANS or ref in DIODE2:
            bd.place(ref, *{**FILTER, **FANS, **DIODE2}[ref]); continue
        # the 24 V filter changed three capacitor values and R68's supply net
        value = '2.2uF' if ref in ('C2', 'C3', 'C12') else c['value']
        got = pool[signature(value, {p: n.replace('24V_FILT', '24V_REV') for p, n in bd.pins[ref].items()} if ref == 'R68' else bd.pins[ref])]
        same = [g for g in got if g['ref'] == ref] or got
        if same:
            g = same[0]; got.remove(g)
            bd.place(ref, g['x'], g['y'], g['rot'])
        else:
            miss.append(ref)
    return miss


def cluster(bd, k):
    cx, top = CL_X[k], f'/C{k + 1}/'
    mine = [r for r, c in bd.comps.items() if c['sheet'] == top]
    net = lambda r: {last(n) for n in bd.pins[r].values()}
    by = lambda pre, *nets: next(r for r in mine if r.rstrip('0123456789') == pre and set(nets) <= net(r) and r not in bd.box
                                 and bd.comps[r]['value'] != '10uF')
    ch = f'U{k + 1}'
    bd.place(ch, cx, Y_CH)
    bd.place(by('X', 'XI', 'XO'), cx - 13.6, Y_CH - 0.4, 90)
    bd.near(by('C', 'XI', 'GND'), cx - 13.6, Y_CH - 4.2, (0,))
    bd.near(by('C', 'XO', 'GND'), cx - 13.6, Y_CH + 3.4, (0,))
    # decoupling: one capacitor beside each supply pin (21/22 share one)
    for pin, dx, dy, rot in ((11, -2.6, 0, 0), (21, -2.6, 0.2, 0), (28, 0, 2.4, 90), (50, 0, 2.4, 90), (75, 2.6, 0, 0), (100, 0, -2.4, 90)):
        x, y = bd.pad(ch, pin)
        bd.near(by('C', 'VCC3', 'GND'), x + dx, y + dy, (rot,), gap=0.05, reach=5)
    # RS-232: four transceivers over their own jack pairs, capacitors in the same places at each
    for m in range(4):
        u, x, a = f'U{11 + 4 * k + m}', cx + 14.375 * (m - 1.5), 2 * m + 1
        bd.place(u, x, Y_MAX, 90)
        for nets, dx, dy, rot in (((f'C1P_{a}', f'C1N_{a}'), -6.35, 4.1, 90), ((f'C2P_{a}', f'C2N_{a}'), 6.35, 4.1, 90),
                                  ((f'VP_{a}', 'GND'), -4.8, -5.5, 0), ((f'VN_{a}', 'GND'), 1.9, 6.1, 90)):
            bd.place(by('C', *nets), x + dx, Y_MAX + dy, rot)
        bd.place(by('C', 'VCC3', 'GND'), x + 3.5, Y_MAX - 5.5, 0)
    # header, LEDs, bulk and test points in the band above, clear of the USB pair (it comes down at pins 92/93)
    y = Y_CH - 15.5
    bd.place(f"J{31 + k}", cx + 10.5, y, 90)
    text(bd, f'C{k + 1} 3V3', cx + 13, y - 2.7, 0.9)
    pwr = next(r for r in mine if r[0] == 'D' and 'LEDA_PWR' in net(r)); act = next(r for r in mine if r[0] == 'D' and 'LEDA_ACT' in net(r))
    bd.place(pwr, cx + 19.2, y - 1); bd.place(act, cx + 19.2, y + 1.2)
    text(bd, 'PWR', cx + 26, y - 1, 0.7); text(bd, 'USB', cx + 26, y + 1.2, 0.7)
    bd.place(by('R', 'LEDA_PWR'), cx + 22.6, y - 1); bd.place(by('R', 'LEDA_ACT'), cx + 22.6, y + 1.2)
    bd.near(next(r for r in mine if bd.comps[r]['value'] == '10uF'), cx + 13, y + 4)
    bd.near(next(r for r in mine if r[:2] == 'TP' and 'VCC3' in net(r)), cx + 17, y + 4.4, (0,))
    bd.near(next(r for r in mine if r[:2] == 'TP' and 'GND' in net(r)), cx + 21, y + 4.4, (0,))


def hub(bd):
    hx, hy = HUB
    mine = [r for r, c in bd.comps.items() if c['sheet'] == '/USB hub/']
    net = lambda r: {last(n) for n in bd.pins[r].values()}
    bd.place('U40', hx, hy, 90)               # pin 1-16 side faces down, towards the clusters
    bd.place('J1', hx - 14, 4.2, 180)
    bd.place('U46', hx - 14, 13.5)
    bd.place('X1', *(lambda p: (p[0] - 5.5, p[1] + 3.5))(bd.pad('U40', 61)), 0)
    bd.place('U44', hx + 14, hy + 3, 90)
    bd.place('J13', hx + 18, 8, 90); text(bd, 'HUB 3V3', hx + 18, 4.6, 0.8)
    led = next(r for r in mine if r[0] == 'D'); bd.place(led, hx + 18, 11.4)
    todo = [r for r in mine if r not in bd.box]
    hubpads = collections.defaultdict(list)
    for a in ('U40', 'X1', 'J1', 'U44', led, 'J13'):
        for p, n in bd.pins[a].items():
            hubpads[last(n)].append((a, p))
    used = set()

    def key(r):
        n = net(r)
        return (0 if n & {'VDD18', 'VDD18PLL', 'RBIAS', 'HUB_XI', 'HUB_XO'} else 1 if n & {'VDDA33'} else 2 if bd.comps[r]['value'] == '100nF' else 3, r)
    for r in sorted(todo, key=key):
        spots = [t for n in net(r) - {'GND'} for t in hubpads.get(n, [])]
        free = [t for t in spots if t not in used] or spots
        # crystal capacitors at the crystal, everything else at the hub pin first
        free.sort(key=lambda t: ({'X1': 0, 'U40': 1}.get(t[0], 2) if net(r) & {'HUB_XI', 'HUB_XO'} else {'U40': 0}.get(t[0], 1)))
        if free:
            a, p = free[0]; used.add((a, p)); x, y = bd.pad(a, p)
            ax, ay = to(bd.fps[a].GetPosition().x) - OX, to(bd.fps[a].GetPosition().y) - OY
            d = max(abs(x - ax), abs(y - ay), 0.1)
            x, y = x + 2.2 * (x - ax) / d, y + 2.2 * (y - ay) / d
        else:
            x, y = hx + 8, hy - 14
        # x 171..: the five pairs leave the hub downwards between hx-6 and hx+6
        bd.box['_usb'] = (hx - 4.4, hy + 5.6, hx + 3.2, hy + 30); bd.box['_up'] = (hx - 15.5, 9, hx - 12.5, hy + 1)
        bd.near(r, x, y, reach=16, gap=0.25)
    bd.box.pop('_usb'); bd.box.pop('_up')


def outline(bd):
    r = 2.0
    def add(shape, a, b, c=None):
        s = pcbnew.PCB_SHAPE(bd.b); s.SetShape(shape)
        if c:
            s.SetCenter(P(*c)); s.SetStart(P(*a)); s.SetArcAngleAndEnd(pcbnew.EDA_ANGLE(90, pcbnew.DEGREES_T), True)
        else:
            s.SetStart(P(*a)); s.SetEnd(P(*b))
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1)); bd.b.Add(s)
    for a, b in (((r, 0), (W - r, 0)), ((W, r), (W, H - r)), ((W - r, H), (r, H)), ((0, H - r), (0, r))):
        add(pcbnew.SHAPE_T_SEGMENT, a, b)
    for c, a in (((r, r), (0, r)), ((W - r, r), (W - r, 0)), ((W - r, H - r), (W, H - r)), ((r, H - r), (r, H))):
        add(pcbnew.SHAPE_T_ARC, a, None, c)


def netclasses():
    """Rev D's classes and rules, with this board's net names."""
    pro = os.path.join(PROJ, NAME + '.kicad_pro')
    d = json.load(open(pro))
    pats = d['net_settings']['netclass_patterns']
    pats[:] = [p for p in pats if not any(s in p['pattern'] for s in ('VCORE', 'VPLL', 'VPHY', 'VDD18'))]
    pats += [{'netclass': 'Power', 'pattern': '*/VDD18'}, {'netclass': 'Power', 'pattern': '*/VDD18PLL'}]
    json.dump(d, open(pro, 'w'), indent=2)


def main():
    comps, pins = netlist()
    bd = Board(comps, pins)
    ds = bd.b.GetDesignSettings(); ds.SetBoardThickness(mm(1.6))
    for i in range(3):
        bd.place(f'J{51 + i}', RJ_X[i], RJ_Y)
        for j in range(8):
            n = 16 * i + 2 * j
            text(bd, f'P{n + 2:02d} / P{n + 1:02d}', RJ_X[i] - 48.9 + 13.97 * j, RJ_Y - 12.9, 0.9)
    miss = place_revd(bd)
    for ref, (x, y) in {'H1': (5, 5), 'H2': (5, H - 5), 'H3': (W - 5, H - 5), 'H4': (W - 5, 5), 'H9': (W / 2 + 40, 5), 'H10': (W / 2 + 62, 66)}.items():
        bd.place(ref, x, y)
    for r in json.load(open(os.path.join(HERE, 'revd_layout.json')))['parts']:
        if r['ref'] in ('H5', 'H6', 'H7', 'H8'):
            bd.place(r['ref'], r['x'], r['y'], r['rot'])
    rst = next(r for r in bd.box if r[:2] == 'TP' and 'UART_RST_N' in {last(n) for n in pins[r].values()})
    del bd.box[rst]
    for k in range(6):
        cluster(bd, k)
    hub(bd)
    bd.near(rst, HUB[0] + 30, 40, (0,))
    for r in miss:                                   # parts Rev D does not have
        nets = {last(n) for n in pins[r].values()} - {'GND'}
        x, y = next(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for a, b in bd.box.items() if a[0] == 'U' and nets & {last(n) for n in pins.get(a, {}).values()})
        bd.near(r, x, y, reach=25)
    for i in range(3):                               # shield parts and scope ground beside / between the blocks
        for j, r in enumerate(sorted(r for r, c in comps.items() if c['sheet'] == f'/Ports {16 * i + 1:02d}-{16 * i + 16:02d}/' and r[0] != 'J')):
            x, y = ((16.5, 128 + 3 * j) if i == 0 else (373.5, 128 + 3 * j) if i == 2 else (RJ_X[1] + 57.6 - 9 + 4 * j, 108.6))
            bd.near(r, x, y, (0,), reach=20)
    outline(bd)
    netclasses()
    out = os.path.join(PROJ, NAME + '.kicad_pcb')
    bd.b.SetFileName(out); pcbnew.SaveBoard(out, bd.b)
    json.dump({r: b for r, b in bd.box.items()}, open('/tmp/console-server-48-boxes.json', 'w'))
    print(len(comps), 'footprints,', len(bd.nets), 'nets; not placed:', [r for r in comps if r not in bd.box] or 'none')
    print('new next to Rev D parts:', miss)
    print('overlaps:', bd.warn or 'none')


if __name__ == '__main__':
    main()
