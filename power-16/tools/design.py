"""Power Switch 16: 16 switched 230 V outputs, I2C control, as a KiCad hierarchical schematic.

Run:  python3 tools/design.py      writes the .kicad_sch files and lib/power16.kicad_sym
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kicadlib import SymbolLib, build_custom, write_library
from schgen import Project, Writer, SheetRef, sheet_symbol, allocate_refs, POWER_NETS

PROJ = 'power-16'
OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# LCSC numbers, JLCPCB catalogue 2026-12-26
LCSC = {'relay': 'C185873', 'ct': 'C2985662', 'out': 'C474915', 'in': 'C162697', 'holder': 'C842712', 'uln': 'C845537', 'hc595': 'C5144558',
        'mcu': 'C1340355', 'iso': 'C179739', 'ldo': 'C5296732', 'tb2': 'C8465', 'hdr4': 'C124378', 'hdr3': 'C49257', 'ptc': 'C39831904', 'ss34': 'C8678',
        'tvs': 'C148225', 'c100u': 'C72480', 'led': 'C965805', '100nF': 'C14663', '1uF': 'C29936', '10uF': 'C15850', '10nF': 'C57112',
        '10k': 'C25804', '1k': 'C22548', '4.7k': 'C23162', '100R': 'C22775', '240R': 'C23350', '390R': 'C23151', '100k': 'C25803', '1uF50': 'C91185'}
R0603, C0603, LED = 'Resistor_SMD:R_0603_1608Metric', 'Capacitor_SMD:C_0603_1608Metric', 'LED_SMD:LED_0603_1608Metric'
lib = SymbolLib()
build_custom(lib)
P = Project(PROJ, lib)
part = lambda k, **kw: dict({'LCSC': LCSC[k]}, **kw)


def row(sh, x, y, items, dx=15.24):
    """Vertical two-pin parts side by side: (ref, value, top net, bottom net)."""
    for ref, value, a, b, *rest in items:
        key = rest[0] if rest else value
        kind = ref[0]
        fp = {'R': R0603, 'C': C0603}[kind] if len(rest) < 2 else rest[1]
        lid = 'Device:C_Polarized' if key == 'c100u' else f'Device:{kind}'
        sh.add(lid, (x, y), ref, value, {'1': a, '2': b}, fp=fp, fields=part(key))
        x += dx


# ------------------------------------------------------------------ control sheet
c = P.sheet('control.kicad_sch', 'Control: I2C, ATtiny, relay drivers')
c.text('I2C IN AND LINK\nJ1 comes from J20 or J21 of the console server, J2 goes to the next board: same pins.\n'
       'U1 isolates the bus, so a board without 24 V does not block it and the grounds stay apart.\n'
       'The pull-ups of the bus are on the console server.', (20, 20))
bus = {'1': 'BUS_GND', '2': 'BUS_3V3', '3': 'BUS_SCL', '4': 'BUS_SDA'}
for ref, x, v in (('J1', 30, 'I2C IN'), ('J2', 60, 'I2C LINK')):
    c.add('Connector:Conn_01x04_Pin', (x, 55), ref, v, bus, fp='Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical', fields=part('hdr4'))
c.add('Isolator:ISO1540', (105, 55), 'U1', 'ISO1540DR', {'1': '+3.3V', '2': 'SDA', '3': 'SCL', '4': 'GND', '5': 'BUS_GND', '6': 'BUS_SCL', '7': 'BUS_SDA', '8': 'BUS_3V3'},
      fp='Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', fields=part('iso', Note='side 2 (35 mA) to the long bus, side 1 to the ATtiny'))
row(c, 30, 90, [('C1', '100nF', 'BUS_3V3', 'BUS_GND'), ('C2', '100nF', '+3.3V', 'GND'), ('R1', '4.7k', '+3.3V', 'SDA'), ('R2', '4.7k', '+3.3V', 'SCL')])

c.text('24 V IN AND LINK, 3.3 V\nRelay coils: 16 x 8.3 mA = 0.13 A. J3 and J4 are joined: wire J4 to J3 of the next board.\n'
       'F33 is behind the link and protects this board only. D34 stops a reversed supply. U2: 1.25 V x (1 + 390/240) = 3.28 V.', (160, 20))
tb = 'TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal'
for ref, x, v in (('J3', 170, '24V IN'), ('J4', 195, '24V LINK')):
    c.add('Connector:Screw_Terminal_01x02', (x, 55), ref, v, {'1': '24V_IN', '2': 'GND'}, fp=tb, fields=part('tb2'))
c.add('Device:Polyfuse', (220, 55), 'F33', '0.5A 30V', {'1': '24V_IN', '2': '24V_F'}, fp='Fuse:Fuse_1206_3216Metric', fields=part('ptc', MPN='SMD1206P050TF/30'))
c.add('Device:D_Schottky', (242, 55), 'D34', 'SS34', {'1': '+24V', '2': '24V_F'}, fp='Diode_SMD:D_SMA', fields=part('ss34'))
c.add('Diode:SMAJ26A', (262, 55), 'D35', 'SMAJ26A', {'1': '+24V', '2': 'GND'}, rot=90, fp='Diode_SMD:D_SMA', fields=part('tvs'))
c.add('Regulator_Linear:LM317_SOT-223', (315, 50), 'U2', 'LM317', {'1': 'ADJ', '2': '+3.3V', '3': '+24V'}, fp='Package_TO_SOT_SMD:SOT-223-3_TabPin2', fields=part('ldo'))
row(c, 170, 90, [('C3', '100uF', '+24V', 'GND', 'c100u', 'Capacitor_SMD:CP_Elec_8x10.5'), ('C4', '1uF', '+24V', 'GND', '1uF50', 'Capacitor_SMD:C_0805_2012Metric'), ('R3', '240R', '+3.3V', 'ADJ'),
                 ('R4', '390R', 'ADJ', 'GND'), ('C5', '10uF', '+3.3V', 'GND', '10uF', 'Capacitor_SMD:C_0805_2012Metric'), ('R5', '100k', '+24V', 'SENSE24'), ('R6', '4.7k', 'SENSE24', 'GND'), ('C6', '100nF', 'SENSE24', 'GND')])
for net, x in (('GND', 345), ('+24V', 360), ('BUS_GND', 375), ('BUS_3V3', 390)):
    c.add('power:PWR_FLAG', (x, 85), '#FLG', 'PWR_FLAG', {'1': net})

c.text('CONTROLLER\nAddress 0x34 + jumpers: JP1 adds 1, JP2 adds 2. Second board: join JP1. Up to four boards.\n'
       'OE_N is pulled up, so all relays are off until the firmware has cleared the shift registers.', (20, 115))
c.add('MCU_Microchip_ATtiny:ATtiny3216-S', (60, 160), 'U3', 'ATtiny3216-SF',
      {'1': '+3.3V', '2': 'RCLK', '3': 'OE_N', '4': 'CT_A', '5': 'CT_B', '6': 'VMID', '7': 'SENSE24', '8': 'DBG_RXD', '9': 'DBG_TXD', '10': 'SDA', '11': 'SCL',
       '12': 'LED_STAT', '13': 'SPARE', '14': 'ADDR0', '15': 'ADDR1', '16': 'UPDI', '17': 'SER', '18': 'QBACK', '19': 'SRCLK', '20': 'GND'},
      fp='Package_SO:SOIC-20W_7.5x12.8mm_P1.27mm', fields=part('mcu'))
for ref, x, net in (('JP1', 110, 'ADDR0'), ('JP2', 135, 'ADDR1')):
    c.add('Jumper:SolderJumper_2_Open', (x, 140), ref, 'ADDR +1' if ref == 'JP1' else 'ADDR +2', {'1': net, '2': 'GND'}, fp='Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm', in_bom=False)
c.add('Connector:Conn_01x03_Pin', (110, 165), 'J5', 'UPDI', {'1': 'UPDI', '2': 'GND', '3': '+3.3V'}, fp='Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical', fields=part('hdr3'))
c.add('Connector:Conn_01x03_Pin', (135, 165), 'J6', 'DEBUG', {'1': 'DBG_TXD', '2': 'GND', '3': 'DBG_RXD'}, fp='Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical', fields=part('hdr3'))
c.add('Connector:TestPoint', (120, 185), 'TP1', 'SPARE', {'1': 'SPARE'}, fp='TestPoint:TestPoint_Pad_D1.5mm', in_bom=False)
row(c, 30, 205, [('C7', '100nF', '+3.3V', 'GND'), ('R7', '10k', '+3.3V', 'OE_N'), ('R8', '1k', 'LED_STAT', 'STAT_A')])
c.add('Device:LED', (85, 205), 'D33', 'green', {'1': 'GND', '2': 'STAT_A'}, rot=90, fp=LED, fields=part('led'))

c.text('INPUT CURRENT\nT1, T2: 2000:1. 16 A gives 8 mA x 100 R = 0.80 V rms, 1.13 V peak around 1.64 V. The ADC range ends at 23 A.', (20, 225))
row(c, 30, 250, [('R9', '10k', '+3.3V', 'VMID'), ('R10', '10k', 'VMID', 'GND'), ('C8', '10uF', 'VMID', 'GND', '10uF', 'Capacitor_SMD:C_0805_2012Metric'), ('R11', '100R', 'CTA_S', 'VMID'), ('R12', '1k', 'CTA_S', 'CT_A'),
                 ('C9', '10nF', 'CT_A', 'GND'), ('R13', '100R', 'CTB_S', 'VMID'), ('R14', '1k', 'CTB_S', 'CT_B'), ('C10', '10nF', 'CT_B', 'GND')])

c.text('RELAY DRIVERS\nU4 outputs 1-8, U5 outputs 9-16. QH drives the first output of each chip, QA the last. The LED of an output lights when its relay coil has power.', (185, 115))
Q = ['7', '6', '5', '4', '3', '2', '1', '15']                # output 1 is QH ... output 8 is QA: no crossing tracks
for b in range(2):
    y, o = 160 + 65 * b, 8 * b
    n = {q: f'DRV{o + i + 1}' for i, q in enumerate(Q)}
    n.update({'8': 'GND', '9': 'CHAIN' if b == 0 else 'QBACK', '10': '+3.3V', '11': 'SRCLK', '12': 'RCLK', '13': 'OE_N', '14': 'SER' if b == 0 else 'CHAIN', '16': '+3.3V'})
    c.add('74xx:74HC595', (215, y), f'U{4 + b}', '74HC595D', n, fp='Package_SO:SOIC-16_3.9x9.9mm_P1.27mm', fields=part('hc595'))
    n = {str(i + 1): f'DRV{o + i + 1}' for i in range(8)}
    n.update({str(18 - i): f'COIL{o + i + 1}' for i in range(8)})
    n.update({'9': 'GND', '10': '+24V'})
    c.add('Transistor_Array:ULN2803A', (275, y), f'U{6 + b}', 'ULN2803A', n, fp='Package_SO:SOIC-18W_7.5x11.6mm_P1.27mm', fields=part('uln'))
    row(c, 325, y, [(f'C{11 + b}', '100nF', '+3.3V', 'GND')])

# ------------------------------------------------------------------ the two output banks
banks = []
for b, name in enumerate('AB'):
    s = P.sheet(f'bank_{name.lower()}.kicad_sch', f'Outputs {8 * b + 1}-{8 * b + 8}, input {name}')
    s.text(f'230 V INPUT {name}: 16 A, protected by a 16 A breaker in the installation.\nDANGER: 230 V. Each output: relay, fuse, terminal. One terminal block serves two outputs: L on the upper level, N on the lower. Only L is switched; N and PE go straight through.', (20, 20))
    s.add('Connector:Screw_Terminal_01x03', (35, 55), f'J{7 + b}', f'230V IN {name}', {'1': f'L{name}_IN', '2': f'N{name}', '3': 'PE'}, fp='power16:HB9500M-9.5-3P', fields=part('in'))
    s.add('power16:ZHTM104B', (90, 55), f'T{b + 1}', 'ZHTM104B', {'P1': f'L{name}', 'P2': f'L{name}_IN', 'S1': f'CT{name}_S', 'S2': 'VMID'}, fields=part('ct'))
    for i in range(8):
        k = 8 * b + i + 1
        x, y = 25 + 190 * (i // 4), 95 + 45 * (i % 4)
        s.add('Device:Fuse', (x, y), f'F{k}', 'T3.15A H 250V', {'1': f'LO{k}', '2': f'LF{k}'}, fp='power16:Fuseholder_PTF-15_5x20',
              fields=part('holder', Fuse='5x20 mm ceramic, slow, T3.15A H 250 V, for example Littelfuse 0215003.MXP', MPN='PTF-15'))
        s.add('power16:HF46F-G', (x + 50, y), f'K{k}', 'HF46F-G/24-HS1T', {'A1': '+24V', 'A2': f'COIL{k}', '13': f'L{name}', '14': f'LF{k}'}, fields=part('relay'))
        if i % 2 == 0:
            s.add('Connector:Screw_Terminal_01x06', (x + 95, y), f'J{11 + (k - 1) // 2}', f'OUT {k} + {k + 1}', {'1': f'LO{k}', '2': f'LO{k + 1}', '3': 'PE', '4': f'N{name}', '5': f'N{name}', '6': 'PE'},
                  fp='power16:KF127A-5.08-2x3P', fields=part('out', Pins='1-3 upper level L, L, PE; 4-6 lower level N, N, PE'))
        s.add('Device:LED', (x + 120, y), f'D{k}', 'green', {'1': f'COIL{k}', '2': f'LEDA{k}'}, rot=90, fp=LED, fields=part('led'))
        s.add('Device:R', (x + 140, y), f'R{20 + k}', '10k', {'1': '+24V', '2': f'LEDA{k}'}, fp=R0603, fields=part('10k'))
    banks.append(s)

root = P.sheet('power-16.kicad_sch', 'Power Switch 16')
P.root = root
root.text('POWER SWITCH 16\n16 switched 230 V outputs of 300 W, two 16 A inputs with 8 outputs each, controlled over I2C from the console server.\n'
          'Outputs 1-8 are on input A, 9-16 on input B. Boards can be linked: J2 to J1 and J4 to J3 of the next board.', (20, 20), 2)
for i in range(5):
    root.add('Mechanical:MountingHole', (30 + 20 * i, 160), f'H{i + 1}', 'M3', {}, fp='MountingHole:MountingHole_3.2mm_M3', in_bom=False)
P.sheet_refs = [SheetRef('Control', c, (30, 60), (45, 60), [], 2), SheetRef('Bank A', banks[0], (110, 60), (45, 60), [], 3), SheetRef('Bank B', banks[1], (190, 60), (45, 60), [], 4)]


def build():
    order = [root.file] + [r.sheet.file for r in P.sheet_refs]
    P.instance_paths = {root.file: ['/' + root.uuid]}
    for r in P.sheet_refs:
        P.instance_paths[r.sheet.file] = [f'/{root.uuid}/{r.uuid}']
    allocate_refs(P, order)
    where = {}
    for f, sh in P.sheets.items():
        for ps in sh.symbols:
            for n in ps.nets.values():
                where.setdefault(n, set()).add(f)
    kind = lambda f, n: 'power' if n in POWER_NETS else 'global' if len(where[n]) > 1 else 'label'
    W = Writer(P, kind, {})
    extra = [sheet_symbol(P, r)[0] for r in P.sheet_refs]
    for f in order:
        open(os.path.join(OUT, f), 'w').write(W.sheet_file(P.sheets[f], extra if f == root.file else ()))
    write_library(lib, os.path.join(OUT, 'lib', 'power16.kicad_sym'))


if __name__ == '__main__':
    build()
    print('schematic written')
