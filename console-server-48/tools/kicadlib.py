"""Symbol library access: load stock KiCad symbols, flatten `extends`,
and build the project-specific symbols."""
import copy
import math
import os

from sexp import Sym, parse, find, first

def stock(kind, env):
    """KiCad's own libraries: $env, the Linux package, or the Windows install seen from WSL."""
    for p in (os.environ.get(env), f'/usr/share/kicad/{kind}', f'/mnt/c/Program Files/KiCad/10.0/share/kicad/{kind}'):
        if p and os.path.isdir(p):
            return p
    raise SystemExit(f'KiCad {kind} not found: set {env}')


STOCK_SYM = stock('symbols', 'KICAD_SYMBOLS')


def _rename_units(sym, old, new):
    for u in find(sym, 'symbol'):
        if u[1].startswith(old + '_'):
            u[1] = new + u[1][len(old):]


class SymbolLib:
    """Caches symbol definitions as flattened S-expressions keyed by lib_id."""

    def __init__(self):
        self._files = {}
        self.custom = {}          # name -> sexp (lib "console_server")

    def _file(self, lib):
        if lib not in self._files:
            root = parse(open(f'{STOCK_SYM}/{lib}.kicad_sym').read())
            self._files[lib] = {s[1]: s for s in find(root, 'symbol')}
        return self._files[lib]

    def _flat(self, lib, name):
        syms = self._file(lib)
        s = copy.deepcopy(syms[name])
        ext = first(s, 'extends')
        if not ext:
            return s
        parent = self._flat(lib, ext[1])
        out = copy.deepcopy(parent)
        out[1] = name
        _rename_units(out, ext[1], name)
        child_props = {p[1]: p for p in find(s, 'property')}
        for i, e in enumerate(out):
            if isinstance(e, list) and e and e[0] == 'property' and e[1] in child_props:
                out[i] = child_props.pop(e[1])
        idx = max(i for i, e in enumerate(out) if isinstance(e, list) and e and e[0] == 'property')
        for p in child_props.values():
            idx += 1
            out.insert(idx, p)
        return out

    def get(self, lib_id):
        """Return (flattened sexp named lib_id, pin table)."""
        lib, name = lib_id.split(':', 1)
        if lib == 'console_server':
            s = copy.deepcopy(self.custom[name])
        else:
            s = self._flat(lib, name)
        s[1] = lib_id
        return s, pin_table(s)


def pin_table(sym):
    """{unit: {number: dict(x, y, angle, length, name, type, hidden)}} with unit 0 = common."""
    name = sym[1].split(':')[-1]
    units = {}
    for u in find(sym, 'symbol'):
        tail = u[1][len(name) + 1:] if u[1].startswith(name + '_') else u[1].rsplit('_', 2)[-2] + '_' + u[1].rsplit('_', 1)[-1]
        unit, style = (int(v) for v in tail.split('_'))
        if style not in (0, 1):
            continue
        for p in find(u, 'pin'):
            at = first(p, 'at')
            hidden = any(e == 'hide' or (isinstance(e, list) and e[:2] == ['hide', 'yes']) for e in p)
            units.setdefault(unit, {})[str(first(p, 'number')[1])] = dict(
                x=float(at[1]), y=float(at[2]), angle=float(at[3]) if len(at) > 3 else 0.0,
                length=float(first(p, 'length')[1]), name=first(p, 'name')[1],
                type=str(p[1]), hidden=hidden)
    return units


def unit_pins(table, unit):
    pins = dict(table.get(0, {}))
    pins.update(table.get(unit, {}))
    return pins


# ---------------------------------------------------------------- builders

def _font(size=1.27):
    return [Sym('effects'), [Sym('font'), [Sym('size'), size, size]]]


def _prop(name, value, x=0, y=0, hide=False, rot=0):
    eff = _font()
    if hide:
        eff.append([Sym('hide'), Sym('yes')])
    return [Sym('property'), name, value, [Sym('at'), x, y, rot], eff]


def _pin(num, name, x, y, angle, typ='passive', length=2.54, hide=False):
    p = [Sym('pin'), Sym(typ), Sym('line'), [Sym('at'), x, y, angle], [Sym('length'), length]]
    if hide:
        p.append([Sym('hide'), Sym('yes')])
    p += [[Sym('name'), name, _font()], [Sym('number'), str(num), _font()]]
    return p


def _rect(x1, y1, x2, y2):
    return [Sym('rectangle'), [Sym('start'), x1, y1], [Sym('end'), x2, y2],
            [Sym('stroke'), [Sym('width'), 0.254], [Sym('type'), Sym('default')]],
            [Sym('fill'), [Sym('type'), Sym('background')]]]


def _text(t, x, y, size=1.27):
    return [Sym('text'), t, [Sym('at'), x, y, 0], _font(size)]


def _set_prop_at(s, name, x, y):
    for e in s:
        if isinstance(e, list) and len(e) > 2 and e[0] == 'property' and e[1] == name:
            e[3] = [Sym('at'), x, y, 0]


def _symbol_shell(name, ref, value, fp='', ds='', desc='', pin_names_offset=1.016, hide_pin_numbers=False):
    s = [Sym('symbol'), name]
    if hide_pin_numbers:
        s.append([Sym('pin_numbers'), [Sym('hide'), Sym('yes')]])
    s += [[Sym('pin_names'), [Sym('offset'), pin_names_offset]],
          [Sym('exclude_from_sim'), Sym('no')], [Sym('in_bom'), Sym('yes')], [Sym('on_board'), Sym('yes')],
          _prop('Reference', ref, 0, 0), _prop('Value', value, 0, -2.54),
          _prop('Footprint', fp, 0, 0, hide=True), _prop('Datasheet', ds, 0, 0, hide=True),
          _prop('Description', desc, 0, 0, hide=True)]
    return s


def box_symbol(name, ref, value, left, right, fp='', ds='', desc='', top=(), bottom=(), width=15.24):
    """Rectangular IC symbol. left/right/top/bottom: lists of (num, name, type) or None for a gap."""
    rows = max(len(left), len(right), 1)
    h = (rows + 1) * 2.54
    half_w = width / 2
    top_y = round(h / 2 / 2.54) * 2.54
    s = _symbol_shell(name, ref, value, fp, ds, desc)
    _set_prop_at(s, 'Reference', 0, top_y + 1.27)
    _set_prop_at(s, 'Value', 0, top_y - (rows + 1) * 2.54 - 1.27)
    body = [Sym('symbol'), f'{name}_0_1', _rect(-half_w, top_y, half_w, top_y - (rows + 1) * 2.54)]
    pins = [Sym('symbol'), f'{name}_1_1']
    for i, p in enumerate(left):
        if p:
            pins.append(_pin(p[0], p[1], -half_w - 2.54, top_y - 2.54 * (i + 1), 0, p[2] if len(p) > 2 else 'passive'))
    for i, p in enumerate(right):
        if p:
            pins.append(_pin(p[0], p[1], half_w + 2.54, top_y - 2.54 * (i + 1), 180, p[2] if len(p) > 2 else 'passive'))
    s += [body, pins]
    return s


def clone_fet(lib, base, name, mapping, value, fp, extra=None):
    """Clone Device:Q_xMOS renumbering D/G/S pins; extra = {letter: [more pin numbers]} stacked + hidden."""
    s, _ = lib.get(f'Device:{base}')
    s = copy.deepcopy(s)
    s[1] = name
    _rename_units(s, base, name)
    for u in find(s, 'symbol'):
        new = []
        for e in u:
            new.append(e)
            if isinstance(e, list) and e and e[0] == 'pin':
                letter = first(e, 'number')[1]
                first(e, 'number')[1] = mapping[letter]
                for n in (extra or {}).get(letter, []):
                    dup = copy.deepcopy(e)
                    first(dup, 'number')[1] = n
                    dup.insert(5, [Sym('hide'), Sym('yes')])
                    new.append(dup)
        u[:] = new
    for p in find(s, 'property'):
        if p[1] == 'Value':
            p[2] = value
        if p[1] == 'Footprint':
            p[2] = fp
    pn = first(s, 'pin_numbers')
    if pn:
        s.remove(pn)
    return s


def power_symbol(lib, base, name):
    """Clone a power symbol (power:+24V style) under a new net name."""
    s, _ = lib.get(f'power:{base}')
    s = copy.deepcopy(s)
    s[1] = name
    _rename_units(s, base, name)
    for p in find(s, 'property'):
        if p[1] == 'Value':
            p[2] = name
        if p[1] == 'Description':
            p[2] = f'Power symbol creates a global label with name "{name}"'
    for u in find(s, 'symbol'):
        for e in u:
            if isinstance(e, list) and e and e[0] == 'pin':
                first(e, 'name')[1] = name
    return s


def rj45_block(name='HC-RJ45-059D-2x8'):
    """16-port ganged RJ45 block: units 1-16 = ports, unit 17 = shell + unused LED pins.

    Port P(2j+1) (lower jack, column j) contact c -> pad 24j+c
    Port P(2j+2) (upper jack, column j) contact c -> pad 24j+8+c
    LED pads 24j+17..24j+24, shell pads 193-196.
    """
    s = _symbol_shell(name, 'J', 'HC-RJ45-059D-2x8-2-04', fp='console_server:RJ45_HC-RJ45-059D-2x8',
                      ds='https://www.lcsc.com/product-detail/C46261623.html',
                      desc='2x8 ganged RJ45 block, shielded, no magnetics', pin_names_offset=0.762)
    _set_prop_at(s, 'Reference', 0, 12.7)
    _set_prop_at(s, 'Value', 0, -12.7)
    labels = {1: 'NC', 2: 'NC', 3: 'RxD', 4: 'GND', 5: 'GND', 6: 'TxD', 7: 'NC', 8: 'NC'}
    for port in range(1, 17):
        j = (port - 1) // 2
        base = 24 * j + (0 if port % 2 else 8)
        u = [Sym('symbol'), f'{name}_{port}_1', _rect(-5.08, 11.43, 5.08, -11.43),
             _text(f'P{port:02d}', 0, 12.7 - 2.54, 1.27)]
        for c in range(1, 9):
            u.append(_pin(base + c, f'{c} {labels[c]}', -7.62, 8.89 - 2.54 * (c - 1), 0, 'passive'))
        s.append(u)
    shell = [Sym('symbol'), f'{name}_17_1', _rect(-5.08, 5.08, 5.08, -5.08), _text('SHELL', 0, 0, 1.27)]
    for i, n in enumerate((193, 194, 195, 196)):
        shell.append(_pin(n, 'SHIELD', 0, -7.62, 90, 'passive', hide=(i > 0)))
    for j in range(8):
        for k in range(17, 25):
            shell.append(_pin(24 * j + k, 'LED', 0, 7.62, 270, 'no_connect', hide=True))
    s.append(shell)
    return s


def build_custom(lib):
    c = {}
    c['PRTR5V0U2F'] = box_symbol(
        'PRTR5V0U2F', 'U', 'PRTR5V0U2F',
        left=[(1, 'IO1'), None, (3, 'IO2')], right=[(6, 'IO1'), None, (4, 'IO2')],
        fp='console_server:SOT886_L1.5-W1.0-P0.50-LS1.00-BL',
        ds='https://assets.nexperia.com/documents/data-sheet/PRTR5V0U2F_PRTR5V0U2K.pdf',
        desc='Dual-line USB ESD protection, rail-to-rail, SOT886', width=10.16)
    # VCC / GND on the bottom edge via left/right extension
    c['PRTR5V0U2F'][-1] += [_pin(5, 'VCC', -2.54, 7.62, 270, 'passive'), _pin(2, 'GND', -2.54, -7.62 - 2.54, 90, 'passive')]
    c['PRTR5V0U2F'][-2][2] = _rect(-5.08, 5.08, 5.08, -7.62)
    # pin tables: Adom wiki adom/ch348l and adom/usb2517i-jzx, checked against the makers' datasheets
    c['CH348L'] = box_symbol('CH348L', 'U', 'CH348L',
        left=[(11, 'VCC', 'power_in'), (28, 'VCC', 'power_in'), (75, 'VCC', 'power_in'), (21, 'VIO', 'power_in'), (22, 'VIO', 'power_in'), (50, 'VIO', 'power_in'), (100, 'VIO', 'power_in'), None, (12, 'XI', 'input'), (13, 'XO', 'output'), (14, 'RESET', 'input'), (7, 'CFG', 'input'), (94, 'TEST', 'input'), None, (92, 'UD-', 'bidirectional'), (93, 'UD+', 'bidirectional'), None, (10, 'GND', 'power_in'), (19, 'GND', 'power_in'), (20, 'GND', 'power_in'), (27, 'GND', 'power_in'), (37, 'GND', 'power_in'), (49, 'GND', 'power_in'), (74, 'GND', 'power_in'), (99, 'GND', 'power_in'), None, (1, 'DCD5/GPIO40', 'bidirectional'), (2, 'RI5/GPIO41', 'bidirectional'), (3, 'DSR1/GPIO27', 'bidirectional'), (4, 'DCD1/GPIO28', 'bidirectional'), (5, 'RI1/GPIO29', 'bidirectional'), (6, 'NC', 'no_connect'), (8, 'NC', 'no_connect'), (9, 'NC', 'no_connect'), (23, 'CTS1/GPIO2', 'bidirectional'), (24, 'RTS1/GPIO3', 'bidirectional'), (30, 'DTR1/TNOW1/GPIO9', 'bidirectional'), (31, 'CTS6/GPIO16', 'bidirectional'), (32, 'RTS6/GPIO17', 'bidirectional'), (35, 'CTS7/GPIO18', 'bidirectional'), (36, 'RTS7/GPIO19', 'bidirectional'), (38, 'DSR7/GPIO45', 'bidirectional'), (39, 'DCD7/GPIO46', 'bidirectional'), (40, 'RI7/GPIO47', 'bidirectional'), (41, 'DSR6/GPIO42', 'bidirectional'), (42, 'DCD6/GPIO43', 'bidirectional'), (43, 'RI6/GPIO44', 'bidirectional'), (44, 'DSR3/GPIO33', 'bidirectional'), (45, 'DCD3/GPIO34', 'bidirectional'), (46, 'RI3/GPIO35', 'bidirectional'), (51, 'CTS3/GPIO6', 'bidirectional'), (52, 'CTS2/GPIO4', 'bidirectional'), (53, 'RTS2/GPIO5', 'bidirectional'), (54, 'RTS3/GPIO7', 'bidirectional'), (55, 'DSR2/GPIO30', 'bidirectional'), (56, 'DCD2/GPIO31', 'bidirectional')],
        right=[(15, 'TXD5', 'output'), (16, 'RXD5', 'input'), (17, 'TXD6', 'output'), (18, 'RXD6', 'input'), (25, 'TXD1', 'output'), (26, 'RXD1', 'input'), (33, 'TXD7', 'output'), (34, 'RXD7', 'input'), (47, 'TXD2', 'output'), (48, 'RXD2', 'input'), (68, 'TXD0', 'output'), (69, 'RXD0', 'input'), (78, 'TXD3', 'output'), (79, 'RXD3', 'input'), (80, 'TXD4', 'output'), (83, 'RXD4', 'input'), None, (29, 'ACT', 'output'), (76, 'TX_S', 'output'), (77, 'RX_S', 'output'), None, None, None, None, None, None, (57, 'RI2/GPIO32', 'bidirectional'), (58, 'NC', 'no_connect'), (59, 'NC', 'no_connect'), (60, 'DSR0/GPIO24', 'bidirectional'), (61, 'DCD0/GPIO26', 'bidirectional'), (62, 'RI0/GPIO25', 'bidirectional'), (63, 'DTR4/TNOW4/GPIO20', 'bidirectional'), (64, 'DTR5/TNOW5/GPIO21', 'bidirectional'), (65, 'DTR6/TNOW6/GPIO22', 'bidirectional'), (66, 'DTR7/TNOW7/GPIO23', 'bidirectional'), (67, 'DTR2/TNOW2/GPIO10', 'bidirectional'), (70, 'CTS0/GPIO0', 'bidirectional'), (71, 'RTS0/GPIO1', 'bidirectional'), (72, 'DTR0/TNOW0/GPIO8', 'bidirectional'), (73, 'NC', 'no_connect'), (81, 'NC', 'no_connect'), (82, 'NC', 'no_connect'), (84, 'NC', 'no_connect'), (85, 'NC', 'no_connect'), (86, 'DSR4/GPIO36', 'bidirectional'), (87, 'DCD4/GPIO37', 'bidirectional'), (88, 'RI4/GPIO38', 'bidirectional'), (89, 'DTR3/TNOW3/GPIO11', 'bidirectional'), (90, 'CTS4/GPIO12', 'bidirectional'), (91, 'RTS4/GPIO13', 'bidirectional'), (95, 'CTS5/GPIO14', 'bidirectional'), (96, 'RTS5/GPIO15', 'bidirectional'), (97, 'NC', 'no_connect'), (98, 'DSR5/GPIO39', 'bidirectional')],
        fp='Package_QFP:LQFP-100_14x14mm_P0.5mm', ds='https://www.wch-ic.com/downloads/CH348DS1_PDF.html',
        desc='USB 2.0 high-speed to 8 UARTs, LQFP-100', width=40.64)
    c['USB2517I'] = box_symbol('USB2517I', 'U', 'USB2517I-JZX',
        left=[(24, 'VDD33CR', 'power_in'), (46, 'VDD33', 'power_in'), (64, 'VDD33PLL', 'power_in'), (5, 'VDDA33', 'power_in'), (10, 'VDDA33', 'power_in'), (52, 'VDDA33', 'power_in'), (57, 'VDDA33', 'power_in'), None, (25, 'VDD18', 'passive'), (62, 'VDD18PLL', 'passive'), (63, 'RBIAS', 'passive'), None, (61, 'XTAL1/CLKIN', 'input'), (60, 'XTAL2', 'output'), (43, 'RESET_N', 'input'), None, (13, 'CFG_SEL2', 'input'), (42, 'HS_IND/CFG_SEL1', 'bidirectional'), (41, 'SCL/SMBCLK/CFG_SEL0', 'bidirectional'), (40, 'SDA/SMBDATA/NON_REM1', 'bidirectional'), (45, 'SUSP_IND/LOCAL_PWR/NON_REM0', 'bidirectional'), (44, 'VBUS_DET', 'input'), (19, 'TEST', 'input'), None, (58, 'USBUP_DM', 'bidirectional'), (59, 'USBUP_DP', 'bidirectional'), (65, 'EP', 'power_in')],
        right=[(1, 'USBDN1_DM/PRT_DIS_M1', 'bidirectional'), (2, 'USBDN1_DP/PRT_DIS_P1', 'bidirectional'), None, (3, 'USBDN2_DM/PRT_DIS_M2', 'bidirectional'), (4, 'USBDN2_DP/PRT_DIS_P2', 'bidirectional'), None, (6, 'USBDN3_DM/PRT_DIS_M3', 'bidirectional'), (7, 'USBDN3_DP/PRT_DIS_P3', 'bidirectional'), None, (8, 'USBDN4_DM/PRT_DIS_M4', 'bidirectional'), (9, 'USBDN4_DP/PRT_DIS_P4', 'bidirectional'), None, (11, 'USBDN5_DM/PRT_DIS_M5', 'bidirectional'), (12, 'USBDN5_DP/PRT_DIS_P5', 'bidirectional'), None, (53, 'USBDN6_DM/PRT_DIS_M6', 'bidirectional'), (54, 'USBDN6_DP/PRT_DIS_P6', 'bidirectional'), None, (55, 'USBDN7_DM/PRT_DIS_M7', 'bidirectional'), (56, 'USBDN7_DP/PRT_DIS_P7', 'bidirectional'), None, (14, 'LED_B7_N', 'bidirectional'), (15, 'LED_A7_N/PRT_SWP7', 'bidirectional'), (16, 'LED_B6_N', 'bidirectional'), (17, 'LED_A6_N/PRT_SWP6', 'bidirectional'), (18, 'LED_B5_N', 'bidirectional'), (20, 'PRTPWR4', 'output'), (21, 'OCS4_N', 'input'), (22, 'OCS3_N', 'input'), (23, 'PRTPWR3', 'output'), (26, 'PRTPWR2', 'output'), (27, 'OCS2_N', 'input'), (28, 'OCS1_N', 'input'), (29, 'PRTPWR1', 'output'), (30, 'PRTPWR5', 'output'), (31, 'LED_A5_N/PRT_SWP5', 'bidirectional'), (32, 'LED_B4_N', 'bidirectional'), (33, 'LED_A4_N/PRT_SWP4', 'bidirectional'), (34, 'LED_B3_N/GANG_EN', 'bidirectional'), (35, 'OCS5_N', 'input'), (36, 'PRTPWR7', 'output'), (37, 'OCS7_N', 'input'), (38, 'OCS6_N', 'input'), (39, 'PRTPWR6', 'output'), (47, 'LED_A3_N/PRT_SWP3', 'bidirectional'), (48, 'LED_B2_N/BOOST1', 'bidirectional'), (49, 'LED_A2_N/PRT_SWP2', 'bidirectional'), (50, 'LED_B1_N/BOOST0', 'bidirectional'), (51, 'LED_A1_N/PRT_SWP1', 'bidirectional')],
        fp='console_server:USB2517I-JZX',
        ds='https://ww1.microchip.com/downloads/en/DeviceDoc/USB2517-USB2517i-Data-Sheet-00001598C.pdf',
        desc='7-port USB 2.0 hub, QFN-64', width=40.64)
    c['TPS25821'] = box_symbol('TPS25821', 'U', 'TPS25821DSSR',      # SLVSE24C page 3
        left=[(1, 'IN', 'power_in'), (2, 'IN', 'power_in'), None, (4, 'EN', 'input'), (3, 'CHG', 'input'), None, (8, 'REF', 'passive'), None, (10, 'GND', 'power_in'), (13, 'EP', 'power_in')],
        right=[(12, 'OUT', 'power_out'), None, (9, 'CC1', 'bidirectional'), (11, 'CC2', 'bidirectional'), None, (5, '~{FAULT}', 'open_collector'), (6, '~{SINK}', 'open_collector'), (7, '~{POL}', 'open_collector')],
        fp='Package_SON:WSON-12-1EP_3x2mm_P0.5mm_EP1x2.65', ds='https://www.ti.com/lit/ds/symlink/tps25821.pdf',
        desc='USB type-C source controller with 1.7 A power switch, WSON-12', width=20.32)
    c['IRFR5305'] = clone_fet(lib, 'Q_PMOS', 'IRFR5305', {'G': '1', 'D': '2', 'S': '3'}, 'IRFR5305TRPBF',
                              'console_server:TO-252-3_L6.5-W6.1-P4.58-LS9.9-BR')
    c['HC-RJ45-059D-2x8'] = rj45_block()
    for net, base in (('+24V_RAW', '+24V'), ('+3V3_MCU', '+3.3V'), ('PI3.3', '+3.3V'), ('PI_5V', '+5V')):
        c[net] = power_symbol(lib, base, net)
    lib.custom.update(c)
    return c


def write_library(lib, path):
    from sexp import dump
    out = [Sym('kicad_symbol_lib'), [Sym('version'), 20251024], [Sym('generator'), 'console_server_gen'],
           [Sym('generator_version'), '10.0']]
    for name, s in lib.custom.items():
        out.append(copy.deepcopy(s))
    with open(path, 'w') as f:
        f.write(dump(out) + '\n')
