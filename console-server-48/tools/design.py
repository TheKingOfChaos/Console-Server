"""Console Server 48: 48 RS-232 ports on one board, as a KiCad hierarchical schematic. With CONSOLE_PORTS=32: Console Server 32.
Derived from the Rev D generator (../../console-server-16/rev-D/tools/design.py); this copy is on its own from here on.

Run:  python3 tools/design.py      (from the project directory)
Writes the .kicad_sch files, the project library and the .kicad_pro.
"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sexp import Sym, dump
from kicadlib import SymbolLib, build_custom, write_library
from schgen import (Project, Writer, SheetRef, sheet_symbol, allocate_refs, uid, POWER_NETS, _wire, snap)
from parts import LCSC, spec
from product import PORTS, BLOCKS, CLUSTERS, NAME as PROJ, ROOT as OUT

SIX = {4: 'four', 6: 'six'}[CLUSTERS]

FP = dict(
    R='Resistor_SMD:R_0603_1608Metric', C='Capacitor_SMD:C_0603_1608Metric',
    C0805='Capacitor_SMD:C_0805_2012Metric', C1206='Capacitor_SMD:C_1206_3216Metric',
    C1210='Capacitor_SMD:C_1210_3225Metric', FB='Inductor_SMD:L_0603_1608Metric',
    LED='LED_SMD:LED_0603_1608Metric', SOD123='Diode_SMD:D_SOD-123',
)

lib = SymbolLib()
build_custom(lib)
P = Project(PROJ, lib)


def flds(key=None, **extra):
    f = {}
    if key and key in LCSC:
        f['LCSC'] = LCSC[key]
    if key:
        s = spec(key)
        if s:
            f['Spec'] = s
    f.update(extra)
    return f


class Row:
    """A row of vertical two-pin parts. Pin 1 (top) gets net a, pin 2 (bottom) net b."""
    def __init__(self, sh, x, y, dx=10.16):
        self.sh, self.x, self.y, self.dx = sh, x, y, dx

    def _put(self, lib_id, prefix, value, a, b, fp, key, dnp=False, ref=None, **kw):
        p = self.sh.add(lib_id, (self.x, self.y), ref or prefix, value, {'1': a, '2': b}, fp=fp,
                        fields=flds(key, **kw.pop('extra', {})), dnp=dnp, **kw)
        self.x += self.dx
        return p

    def R(self, value, a, b, key=None, fp=FP['R'], **kw):
        return self._put('Device:R', 'R', value, a, b, fp, key or f'R:{value}', **kw)

    def C(self, value, a, b, key=None, fp=FP['C'], **kw):
        return self._put('Device:C', 'C', value, a, b, fp, key or f'C:{value}', **kw)

    def CP(self, value, a, b, key, fp, **kw):
        return self._put('Device:C_Polarized', 'C', value, a, b, fp, key, **kw)

    def FB(self, a, b, **kw):
        return self._put('Device:FerriteBead_Small', 'FB', 'BLM18KG601SN1D', a, b, FP['FB'], 'FB:BLM18KG601SN1D', **kw)

    def L(self, value, a, b, key, fp, **kw):
        return self._put('Device:L', 'L', value, a, b, fp, key, **kw)

    def gap(self, n=1):
        self.x += self.dx * n


def flag(sh, net, x, y):
    return sh.add('power:PWR_FLAG', (x, y), '#FLG', 'PWR_FLAG', {'1': net})


# =====================================================================
# Power: 24 V input protection, inter-board power, 5 V / 3.3 V bucks, MCU LDO
# =====================================================================
pw = P.sheet('power.kicad_sch', 'Power: 24 V input, rails')
pw.text('24 V INPUT PROTECTION\n'
        'Order: fuse -> high-side P-FET (reverse block) -> TVS -> bulk.\n'
        'FET drain faces the supply; nothing in the ground path (I2C between boards references GND).\n'
        'One board, no chain: +24V_RAW is only the joint of the two feeds.\n'
        'SMAJ26A clamps at 42.1 V worst case: below the LM317 40 V in-out limit with 3.3 V out,\n'
        'and inside the 60 V rating of both bucks.', (20, 22))
pw.add('Connector:Screw_Terminal_01x03', (35, 110), 'J10', '24V IN A/B', {'1': 'FEED_A', '2': 'GND', '3': 'FEED_B'},
       fp='TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal',
       fields=flds('J:TB3_508', Note='A+ / common GND / B+, 5.08 mm screw terminal, 18 A'))
pw.text('J10: two redundant 24 V supplies, A+ / GND / B+. Combined by F3/F4 and D17/D18 (bottom of\n'
        'the sheet) into +24V_RAW. The two supplies share their 0 V here.', (50, 108), 1.27)
flag(pw, '+24V_RAW', 100, 60)
flag(pw, 'GND', 110, 60)
# fuse, FET, gate clamp
pw.add('Device:Fuse', (130, 70), 'F2', 'JFC1206-1300FS', {'1': '+24V_RAW', '2': '24V_FUSED'},
       fp='Fuse:Fuse_1206_3216Metric', fields=flds('F:JFC1206-3A', Note='3 A fast 63 V DC, I2t 1.39 A2s'))
pw.add('console_server:IRFR5305', (160, 70), 'Q2', 'IRFR5305TRPBF', {'1': 'Q2_GATE', '2': '24V_FUSED', '3': '24V_REV'},
       rot=90, fp='console_server:TO-252-3_L6.5-W6.1-P4.58-LS9.9-BR',
       fields=flds('Q:IRFR5305', Note='P-ch 55 V 65 mOhm; drain to input'))
r = Row(pw, 150, 100)
r.R('10k', 'Q2_GATE', 'GND', ref='R34')
pw.add('Device:D_Zener', (175, 95), 'D4', 'BZT52C15', {'1': '24V_REV', '2': 'Q2_GATE'}, rot=90, fp=FP['SOD123'],
       fields=flds('D:BZT52C15', Note='15 V gate clamp, cathode to source'))
pw.add('Diode:SMAJ26A', (195, 95), 'D3', 'SMAJ26A', {'1': '24V_REV', '2': 'GND'}, rot=90,
       fields=flds('D:SMAJ26A', Note='26 V standoff, 42.1 V max clamp'))
r = Row(pw, 210, 95)
r.CP('100uF', '+24V', 'GND', 'C:100uF63', 'Capacitor_SMD:CP_Elec_10x10.5', ref='C46')
r.C('100nF', '+24V', 'GND')
flag(pw, '+24V', 235, 85)

# 5 V buck, TPS54560B
pw.text('+5V BUCK (Raspberry Pi, 5 A)\nTPS54560B: 60 V, 5 A, Eco-mode pulse skipping at light load:\n'
        'fsw = 400 kHz (RT 243k).\n'
        'Vout = 0.8 V x (1 + 53.6k/10k) = 5.09 V.\n'
        'COMPENSATION VALUES ARE A STARTING POINT: re-derive in TI WEBENCH for the final L/Cout.', (20, 125))
pw.add('Regulator_Switching:TPS54560BDDA', (70, 175), 'U8', 'TPS54560BDDAR',
       {'1': 'BOOT5', '2': '24V_BUCK5', '3': None, '4': 'RT5', '5': 'FB5', '6': 'COMP5', '7': 'GND', '8': 'SW5', '9': 'GND'},
       fp='Package_SO:Texas_HSOP-8-1EP_3.9x4.9mm_P1.27mm_ThermalVias', fields=flds('U:TPS54560B'), label_len=5.08)
pw.text('EN left open: internal pull-up enables the part.', (40, 195), 1.27)
r = Row(pw, 20, 215)
r.C('10uF', '24V_BUCK5', 'GND', key='C:10uF50', fp=FP['C1210'])
r.C('10uF', '24V_BUCK5', 'GND', key='C:10uF50', fp=FP['C1210'])
r.C('100nF', '24V_BUCK5', 'GND')
r.R('243k', 'RT5', 'GND')
r.R('16.9k', 'COMP5', 'COMP5_RC')
r.C('4.7nF', 'COMP5_RC', 'GND')
r.C('47pF', 'COMP5', 'GND')
r.C('100nF', 'BOOT5', 'SW5')
r.gap()
r.L('10uH', 'SW5', '+5V_BUCK', 'L:SRP1265A', 'console_server:L_Bourns_SRP1265A', extra={'MPN': 'TMPC1265HP-100MG-D', 'Note': 'Isat 15.5 A, Irms 10 A (SRP1265A-100M equivalent)'})
pw.add('Device:D_Schottky', (r.x + 4, 215), 'D', 'B560C', {'1': 'SW5', '2': 'GND'}, rot=90, fp='Diode_SMD:D_SMC',
       fields=flds('D:B560C'))
r.gap(2)
r.R('53.6k', '+5V_BUCK', 'FB5')
r.R('10k', 'FB5', 'GND')
for _ in range(4):
    r.C('22uF', '+5V_BUCK', 'GND', key='C:22uF', fp=FP['C1206'])
flag(pw, '+5V', r.x + 5, 205)

# 3.3 V buck, TPS54360B
pw.text(f'+3.3V BUCK ({CLUSTERS}x CH348L, hub, {PORTS // 2}x MAX3232E: ~1.0 A worst case, see README.md)\nTPS54360B: 60 V, 3.5 A, Eco-mode. fsw = 400 kHz.\n'
        'Vout = 0.8 V x (1 + 31.6k/10k) = 3.33 V.', (220, 125))
pw.add('Regulator_Switching:TPS54360DDA', (270, 175), 'U9', 'TPS54360BDDAR',
       {'1': 'BOOT3', '2': '24V_BUCK3', '3': None, '4': 'RT3', '5': 'FB3', '6': 'COMP3', '7': 'GND', '8': 'SW3', '9': 'GND'},
       fp='Package_SO:TI_SO-PowerPAD-8_ThermalVias', fields=flds('U:TPS54360B'), label_len=5.08)
r = Row(pw, 220, 215)
r.C('10uF', '24V_BUCK3', 'GND', key='C:10uF50', fp=FP['C1210'])
r.C('100nF', '24V_BUCK3', 'GND')
r.R('243k', 'RT3', 'GND')
r.R('16.9k', 'COMP3', 'COMP3_RC')
r.C('4.7nF', 'COMP3_RC', 'GND')
r.C('47pF', 'COMP3', 'GND')
r.C('100nF', 'BOOT3', 'SW3')
r.gap()
r.L('10uH', 'SW3', '+3V3_BUCK', 'L:SRP7028A', 'Inductor_SMD:L_Bourns_SRP7028A_7.3x6.6mm', extra={'MPN': 'SRP7028A-100M', 'Note': 'Isat 6 A, Irms 3.5 A'})
pw.add('Device:D_Schottky', (r.x + 4, 215), 'D', 'B360A', {'1': 'SW3', '2': 'GND'}, rot=90, fp='Diode_SMD:D_SMA',
       fields=flds('D:B360A'))
r.gap(2)
r.R('31.6k', '+3V3_BUCK', 'FB3')
r.R('10k', 'FB3', 'GND')
for _ in range(3):
    r.C('22uF', '+3V3_BUCK', 'GND', key='C:22uF', fp=FP['C1206'])
flag(pw, '+3.3V', r.x + 5, 205)

# Rev B bring-up: each buck input through a 3-pin header (supply - section - GND)
pw.text('BRING-UP HEADERS\n1 = supply, 2 = section, 3 = GND. Jumper 1-2 = normal.\n'
        'Off = section unpowered; meter across 1-2 = current;\nbench supply on 2-3 = feed the section alone.\n'
        'A jumper on 2-3 only grounds the dead section.', (118, 140), 1.27)
for i, (ref, net) in enumerate((('J11', '24V_BUCK5'), ('J12', '24V_BUCK3'))):
    pw.add('Connector_Generic:Conn_01x03', (130 + 35 * i, 185), ref, 'BUCK5_IN' if i == 0 else 'BUCK3_IN',
           {'1': '+24V', '2': net, '3': 'GND'}, fp='Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical',
           fields=flds('J:1x03_hdr', Note='bring-up jumper, 1.2 A max'), rot=180)
    flag(pw, net, 145 + 35 * i, 172)
flag(pw, '+5V_BUCK', 140, 205)
flag(pw, '+3V3_BUCK', 175, 205)

# current sense: shunt between buck output and rail, INA219 on the MCU's private I2C bus
pw.text('RAIL CURRENT SENSE\nINA219 on INA_SDA/INA_SCL (MCU bus, powered from +3V3_MCU).\n'
        'U47 0x40: 5 mOhm on +5V (25 mV at 5 A). U48 0x41: 10 mOhm on +3.3V.\n'
        'Buck feedback is taken BEFORE the shunt.\n'
        'REV C: four-terminal shunt footprints; IN+/IN- are their own nets from the sense pads (Kelvin).', (318, 128), 1.27)
r = Row(pw, 300, 160)
for step, (ref, val, hi, sp, sn, lo, key, fp, note) in zip((24, 20), (
        ('R10', '5m', '+5V_BUCK', 'ISNS5_P', 'ISNS5_N', '+5V', 'R:5m2512', 'R_2512_Kelvin', '+5V shunt, Kelvin'),
        ('R11', '10m', '+3V3_BUCK', 'ISNS33_P', 'ISNS33_N', '+3.3V', 'R:10m1206', 'R_1206_Kelvin', '+3.3V shunt, Kelvin'))):
    pw.add('Device:R_Shunt', (r.x, r.y), ref, val, {'1': hi, '2': sp, '3': sn, '4': lo},
           fp='console_server:' + fp, fields=flds(key, Note=note))
    r.x += step                       # the 4-pin shunt symbol and its sense labels need the room
r.C('100nF', '+3V3_MCU', 'GND')
r.C('100nF', '+3V3_MCU', 'GND')
for i, (ref, hi, lo, a0) in enumerate((('U47', 'ISNS5_P', 'ISNS5_N', 'GND'), ('U48', 'ISNS33_P', 'ISNS33_N', '+3V3_MCU'))):
    pw.add('Sensor_Energy:INA219AxDCN', (318 + 45 * i, 184), ref, 'INA219AIDCNR',
           {'1': hi, '2': lo, '3': 'GND', '4': '+3V3_MCU', '5': 'INA_SCL', '6': 'INA_SDA', '7': a0, '8': 'GND'},
           fp='Package_TO_SOT_SMD:SOT-23-8', fields=flds('U:INA219'), label_len=5.08)

# power-good LEDs, ~1 mA each
pw.text('RAIL LEDs, green, ~1 mA: on = rail present.', (100, 234), 1.27)
r = Row(pw, 105, 250)
for net, rv in (('+24V', '22k'), ('+5V', '2.2k'), ('+3.3V', '470'), ('+3V3_MCU', '470')):
    led_a = 'LEDA_' + net.strip('+').replace('.', 'V').replace('_', '')
    r.R(rv, net, led_a)
    pw.add('Device:LED', (r.x - 3, 268), 'D', 'green', {'2': led_a, '1': 'GND'}, rot=90, fp=FP['LED'],
           fields=flds('D:LED_G', Note=f'{net} present'))
    r.gap(0.5)

# MCU rail: LM317 off the protected 24 V
pw.text('+3V3_MCU: independent LM317 off +24V, so the MCU outlives the rails it monitors.\n'
        'R9 = 240R sets 5.2 mA minimum load - do not raise it. Vout = 1.25 x (1 + 390/240) = 3.28 V.\n'
        'Dissipation ~315 mW. SOT-223 tab is the OUTPUT (3.3 V pour), not GND.', (290, 22))
pw.add('Regulator_Linear:LM317_SOT-223', (330, 70), 'U7', 'LM317', {'1': 'LM317_ADJ', '2': '+3V3_MCU', '3': '+24V'},
       fields=flds('U:LM317'))
r = Row(pw, 300, 100)
r.C('1uF', '+24V', 'GND', key='C:1uF50', fp=FP['C0805'])
r.R('240', '+3V3_MCU', 'LM317_ADJ', ref='R9', extra={'Note': '1.25V/240R = 5.2 mA min load; do not raise'})
r.R('390', 'LM317_ADJ', 'GND')
r.C('10uF', '+3V3_MCU', 'GND', key='C:10uF', fp=FP['C0805'])
r.C('100nF', '+3V3_MCU', 'GND')

# =====================================================================
# Raspberry Pi interface
# =====================================================================
pi = P.sheet('pi.kicad_sch', 'Raspberry Pi interface')
pi.text('RASPBERRY PI 40-PIN HEADER\n'
        'Fitted as a HAT-style 2x20 socket: the Pi sits below this board on standoffs, holes on the HAT pattern.\n'
        'PI_SDA/PI_SCL: the Pi has 1.8k pull-ups on GPIO2/3. Board-side pull-ups are DNP - more would\n'
        'drop the effective pull-up too low. RESET_REQ is active-high: GPIO17 defaults to pull-down at boot.', (20, 22))
pi_nets = {str(n): None for n in range(1, 41)}
pi_nets.update({'1': 'PI3.3', '17': 'PI3.3', '2': 'PI_5V', '4': 'PI_5V', '3': 'PI_SDA', '5': 'PI_SCL', '7': 'ALERT',
                '8': 'PITXD', '10': 'PIRXD', '11': 'RESET_REQ', '27': 'ID_SD', '28': 'ID_SC',
                '32': 'UPDI_PITX', '33': 'UPDI'})   # Rev C: second Pi UART programs the ATtiny
for g in (6, 9, 14, 20, 25, 30, 34, 39):
    pi_nets[str(g)] = 'GND'
pi.add('Connector_Generic:Conn_02x20_Odd_Even', (80, 110), 'J2', 'RPi GPIO 2x20', pi_nets,
       fp='Connector_PinSocket_2.54mm:PinSocket_2x20_P2.54mm_Vertical', fields=flds('J:2x20_skt'), label_len=5.08)
flag(pi, 'PI3.3', 40, 150)
r = Row(pi, 25, 160)
r.R('4.7k', 'PI3.3', 'PI_SDA', dnp=True, extra={'Note': 'DNP - Pi has 1.8k on board'})
r.R('4.7k', 'PI3.3', 'PI_SCL', dnp=True, extra={'Note': 'DNP - Pi has 1.8k on board'})

# ideal diode
pi.text('IDEAL DIODE: LM74700-Q1 + AO4430 (30 V, 7.5 mOhm, SOIC-8) blocks back-feed from the Pi\'s own USB-C.\n'
        'C24 (VCAP) connects to ANODE per the LM74700 datasheet; rated >= 25 V. 100 nF = 2.3 ms turn-on delay.\n'
        'Rev C: SOIC-8 instead of the 3x3 DFN - on Rev B board 1 the DFN conducted through its body diode\n'
        '(gate only 1.3 V above source, 0.46 V drop, Pi 5 shuts down). Leaded pins can be inspected and probed.', (170, 22))
pi.add('Transistor_FET:IRF8721PBF-1', (230, 60), 'Q1', 'AO4430', {'1': '+5V', '4': 'Q1_GATE', '5': 'PI_5V'},
       fp='Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', fields=flds('Q:AO4430'))
pi.add('Power_Management:LM74700', (230, 90), 'U43', 'LM74700QDBVRQ1',
       {'1': 'LM_VCAP', '2': 'GND', '3': '+5V', '4': 'PI_5V', '5': 'Q1_GATE', '6': '+5V'}, fields=flds('U:LM74700'))
r = Row(pi, 260, 85)
r.C('100nF', 'LM_VCAP', '+5V', key='C:100nF50', ref='C24', extra={'Note': 'VCAP to ANODE, >=25 V'})
r.C('10uF', '+5V', 'GND', key='C:10uF', fp=FP['C0805'])
pi.add('Diode:SMAJ6.0A', (300, 92), 'D', 'SMAJ6.0A', {'1': 'PI_5V', '2': 'GND'}, rot=90, fields=flds('D:SMAJ6.0A'))
r = Row(pi, 315, 85)
r.CP('470uF', 'PI_5V', 'GND', 'C:470uF10', 'Capacitor_SMD:CP_Elec_6.3x7.7')
r.CP('220uF', 'PI_5V', 'GND', 'C:220uF10', 'Capacitor_SMD:CP_Elec_6.3x5.4')
r.C('10uF', 'PI_5V', 'GND', key='C:10uF', fp=FP['C0805'])
flag(pi, 'PI_5V', 360, 80)
r = Row(pi, 370, 85)
r.R('2.2k', 'PI_5V', 'LEDA_PI5V')
pi.add('Device:LED', (r.x - 3, 105), 'D', 'green', {'2': 'LEDA_PI5V', '1': 'GND'}, rot=90, fp=FP['LED'],
       fields=flds('D:LED_G', Note='Pi 5 V present'))

# HAT ID EEPROM
pi.text('HAT ID EEPROM on ID_SD / ID_SC (pins 27/28). Bridge JP to GND to write.', (170, 125))
pi.add('Memory_EEPROM:24LC32', (200, 150), 'U45', '24LC32A-I/SN',
       {'1': 'GND', '2': 'GND', '3': 'GND', '4': 'GND', '5': 'ID_SD', '6': 'ID_SC', '7': 'EE_WP', '8': 'PI3.3'},
       fp='Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', fields=flds('U:24LC32A'))
r = Row(pi, 240, 145)
r.R('3.9k', 'PI3.3', 'ID_SD')
r.R('3.9k', 'PI3.3', 'ID_SC')
r.R('10k', 'PI3.3', 'EE_WP')
r.C('100nF', 'PI3.3', 'GND')
pi.add('Jumper:SolderJumper_2_Open', (290, 150), 'JP', 'WP_EN', {'1': 'EE_WP', '2': 'GND'},
       fp='Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm', in_bom=False)

# Pi console UART -> RS-232 on a 3-pin header
pi.text('Pi console UART (GPIO14/15) to RS-232 on a 3-pin header. VCC from PI3.3: unpowered on boards without a Pi.\n'
        'Header: TX - GND - RX, ground in the centre.', (170, 190))
pi.add('Interface_UART:MAX3232', (230, 240), 'U42', 'SP3232EEN-L/TR',
       {'1': 'DBG_C1P', '3': 'DBG_C1N', '4': 'DBG_C2P', '5': 'DBG_C2N', '2': 'DBG_VP', '6': 'DBG_VN',
        '11': 'PITXD', '12': 'PIRXD', '14': 'DBG_TX', '13': 'DBG_RX', '10': 'GND', '9': None, '7': None, '8': None,
        '15': 'GND', '16': 'PI3.3'},
       fp='Package_SO:SOIC-16_3.9x9.9mm_P1.27mm', fields=flds('U:SP3232'))
r = Row(pi, 290, 230)
r.C('100nF', 'DBG_C1P', 'DBG_C1N')
r.C('100nF', 'DBG_C2P', 'DBG_C2N')
r.C('100nF', 'DBG_VP', 'GND')
r.C('100nF', 'GND', 'DBG_VN')
r.C('100nF', 'PI3.3', 'GND')
pi.add('Connector_Generic:Conn_01x03', (370, 240), 'J6', 'PI_CONSOLE', {'1': 'DBG_TX', '2': 'GND', '3': 'DBG_RX'},
       fp='Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical', fields=flds('J:1x03_hdr'), rot=180)

# =====================================================================
# USB upstream + hub
# =====================================================================
hub = P.sheet('hub.kicad_sch', 'USB upstream and hub')
hub.text('USB-C UPSTREAM. PRTR5V0U2F routed THROUGH (pins 1/6 one channel, 3/4 the other) - no stub.\n'
         'Chosen over USBLC6 for its GND-VCC diode: protected with no host / no VBUS present.\n'
         'CC1/CC2 terminate in 5.1k Rd only. A6/B6 and A7/B7 tied for either orientation.', (20, 22))
hub.add('Connector:USB_C_Receptacle_USB2.0_16P', (45, 85), 'J1', 'USB-C',
        {'A1': 'GND', 'A12': 'GND', 'B1': 'GND', 'B12': 'GND', 'A4': 'VBUS_UP', 'A9': 'VBUS_UP', 'B4': 'VBUS_UP',
         'B9': 'VBUS_UP', 'A5': 'CC1', 'B5': 'CC2', 'A6': 'USB_UP_DP', 'B6': 'USB_UP_DP', 'A7': 'USB_UP_DM',
         'B7': 'USB_UP_DM', 'A8': None, 'B8': None, 'SH': 'USB_SHIELD'},
        fp='Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12', fields=flds('J:USBC'), label_len=5.08)
hub.add('console_server:PRTR5V0U2F', (110, 70), 'U46', 'PRTR5V0U2F',
        {'1': 'USB_UP_DP', '6': 'USB_UP_DP', '3': 'USB_UP_DM', '4': 'USB_UP_DM', '5': 'VBUS_UP', '2': 'GND'},
        fields=flds('U:PRTR5V0U2F'))
r = Row(hub, 20, 125)
r.R('5.1k', 'CC1', 'GND')
r.R('5.1k', 'CC2', 'GND')
r.C('1uF', 'VBUS_UP', 'GND', key='C:1uF50', fp=FP['C0805'], ref='C174')
r.R('47k', 'VBUS_UP', 'VBUS_DET')
r.R('100k', 'VBUS_DET', 'GND')
r.R('1M', 'USB_SHIELD', 'GND')
r.C('4.7nF', 'USB_SHIELD', 'GND', key='C:4.7nF')

HUB_SOCKETS = {1: 7} if PORTS == 48 else {1: 7, 2: 5}      # USB-C socket for the user -> hub port
HUB_PORT = {1: 6, 2: 1, 3: 2, 4: 3, 5: 4, 6: 5}      # cluster -> hub port; the Pi's udev rules use the same table
hub.text('USB2517I HUB, I2C-EEPROM config mode: CFG_SEL[2:0] = 011 (DS00001598C table 5-2). Straps are ignored:\n'
         f'the 24C02 carries ports {"1-6" if PORTS == 48 else "1-3 and 6"} non-removable, self-powered, strings.\n'
         f'PORT SWAP: D+/D- of ports {"1-7" if PORTS == 48 else "1-3, 6 and 7"} are crossed at the hub for routing. PRTSP (0xFA) = {"0xFE" if PORTS == 48 else "0xDE"} in the EEPROM\n'
         f'image, or no CH348L enumerates. Cluster 1..{CLUSTERS} = hub port {",".join(str(p) for c, p in HUB_PORT.items() if c <= CLUSTERS)} (the order the pins sit around the hub).\n'
         'R28 (SCL / CFG_SEL0 pull-up) is also the strap: firmware must release SCL/SDA before HUB_MR_N.\n'
         'OCSx_N have internal pull-ups; PRTPWRx and LEDs are unused. ' + ('Port 7 = USB socket J26.' if PORTS == 48 else 'Port 7 = USB socket J26, port 5 = USB socket J27.\nPort 4 has nothing connected (the 48-port board has C5 there).'), (150, 22))
hub_nets = {str(n): None for n in range(1, 66)}
hub_nets.update({'5': 'VDDA33', '10': 'VDDA33', '52': 'VDDA33', '57': 'VDDA33', '13': 'GND', '19': 'GND',
                 '24': '+3V3_HUB', '46': '+3V3_HUB', '64': '+3V3_HUB', '25': 'VDD18', '62': 'VDD18PLL',
                 '40': 'HUB_SDA', '41': 'HUB_SCL', '42': 'CFG_SEL1', '43': 'HUB_MR_N', '44': 'VBUS_DET', '45': 'LOCAL_PWR',
                 '58': 'USB_UP_DM', '59': 'USB_UP_DP', '60': 'HUB_XO', '61': 'HUB_XI', '63': 'RBIAS', '65': 'GND'})
# hub port -> (DM pin, DP pin); PRTSP swaps the pair, so the DM pin carries D+
HUB_PINS = {1: (1, 2), 2: (3, 4), 3: (6, 7), 4: (8, 9), 5: (11, 12), 6: (53, 54)}
for cl, hp in HUB_PORT.items():
    if cl > CLUSTERS:
        continue
    dm, dp = HUB_PINS[hp]
    hub_nets[str(dm)], hub_nets[str(dp)] = f'USB_C{cl}_DP', f'USB_C{cl}_DM'
hub_nets.update({'55': 'USB_S1_DP', '56': 'USB_S1_DM'})      # port 7 is crossed too
if 2 in HUB_SOCKETS:
    hub_nets.update({'11': 'USB_S2_DM', '12': 'USB_S2_DP'})  # port 5 is not
hub.add('console_server:USB2517I', (215, 130), 'U40', 'USB2517I-JZX', hub_nets, fields=flds('U:USB2517I'),
        fp='console_server:USB2517I-JZX', label_len=5.08)
hub.add('Device:Crystal_GND24', (300, 100), 'X1', '24MHz', {'1': 'HUB_XI', '3': 'HUB_XO', '2': 'GND', '4': 'GND'},
        fp='Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm', fields=flds('X:24M', Note='XL2EL89COI-111YLC-24M, CL 12 pF'))
r = Row(hub, 290, 125)
r.C('15pF', 'HUB_XI', 'GND', ref='C62', extra={'Note': 'C0G, matched to 12 pF CL'})
r.C('15pF', 'HUB_XO', 'GND', ref='C63', extra={'Note': 'C0G, matched to 12 pF CL'})
r.R('1M', 'HUB_XI', 'HUB_XO', ref='R43', dnp=True, extra={'Note': 'DNP - feedback is internal'})
r = Row(hub, 150, 200)
r.R('10k', '+3V3_HUB', 'HUB_SCL', ref='R28', extra={'Note': 'SCL pull-up AND CFG_SEL0 strap'})
r.R('10k', '+3V3_HUB', 'CFG_SEL1')
r.R('10k', '+3V3_HUB', 'HUB_SDA')
r.R('10k', '+3V3_HUB', 'LOCAL_PWR')
r.R('10k', '+3V3_HUB', 'HUB_MR_N')
r.C('100nF', 'HUB_MR_N', 'GND')
r.R('12k', 'RBIAS', 'GND', key='R:12k')
r.C('1uF', 'VDD18', 'GND', key='C:1uF')
r.C('100nF', 'VDD18', 'GND')
r.C('1uF', 'VDD18PLL', 'GND', key='C:1uF')
r.C('100nF', 'VDD18PLL', 'GND')
r = Row(hub, 150, 245)
r.FB('+3V3_HUB', 'VDDA33')
r.C('4.7uF', '+3V3_HUB', 'GND', key='C:4.7uF', fp=FP['C0805'])
r.C('4.7uF', 'VDDA33', 'GND', key='C:4.7uF', fp=FP['C0805'])
for _ in range(4):
    r.C('100nF', 'VDDA33', 'GND')
for _ in range(3):
    r.C('100nF', '+3V3_HUB', 'GND')
flag(hub, 'VDDA33', r.x + 5, 235)
hub.text('Hub config EEPROM - private bus, written by the MCU.', (300, 160))
hub.add('Memory_EEPROM:24LC02', (330, 190), 'U44', '24C02/TR',
        {'1': 'GND', '2': 'GND', '3': 'GND', '4': 'GND', '5': 'HUB_SDA', '6': 'HUB_SCL', '7': 'GND', '8': '+3V3_HUB'},
        fp='Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', fields=flds('U:24C02'))
Row(hub, 360, 185).C('100nF', '+3V3_HUB', 'GND')
hub.text('HUB BRING-UP HEADER: 1 = +3.3V, 2 = +3V3_HUB, 3 = GND. Jumper 1-2 = normal.\n'
         'With the hub unpowered the MCU must keep\nHUB_SDA/SCL/MR_N tri-stated (no back-powering).', (300, 212), 1.27)
hub.add('Connector_Generic:Conn_01x03', (310, 240), 'J13', 'HUB_3V3', {'1': '+3.3V', '2': '+3V3_HUB', '3': 'GND'},
        fp='Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical',
        fields=flds('J:1x03_hdr', Note='bring-up jumper'), rot=180)
flag(hub, '+3V3_HUB', 325, 228)
r = Row(hub, 345, 232)
r.R('470', '+3V3_HUB', 'LEDA_HUB')
hub.add('Device:LED', (r.x - 3, 248), 'D', 'green', {'2': 'LEDA_HUB', '1': 'GND'}, rot=90, fp=FP['LED'],
        fields=flds('D:LED_G', Note='hub section powered'))

# =====================================================================
# USB-C sockets for the user, on the free hub ports
# =====================================================================
us = P.sheet('usb.kicad_sch', 'USB-C socket' + 's' * (len(HUB_SOCKETS) > 1) + ' for the user')
us.text('USB 2.0 downstream, each socket on its own hub port. TPS25821: type-C source controller and 5 V switch in one.\n'
        'VBUS is off until something is plugged in (Rd seen on CC1 or CC2), and off again when it is pulled out.\n'
        'CHG to GND = the socket offers the USB default, 500 mA. The switch limits a fault at 1.6-1.84 A.\n'
        '5 V is taken after the ideal diode Q1, so it shares the 5 A of the 5 V converter with the Pi.\n'
        'EN from 3.3 V: with the board off and the Pi on its own supply, the sockets stay dead.', (20, 22))
for k, hp in HUB_SOCKETS.items():
    y0, vb = 40 + 100 * (k - 1), f'VBUS_S{k}'
    us.text(f'USB {k} = hub port {hp}', (25, y0 + 8), 2)
    us.add('Connector:USB_C_Receptacle_USB2.0_16P', (45, y0 + 40), f'J{25 + k}', f'USB {k}',
           {'A1': 'GND', 'A12': 'GND', 'B1': 'GND', 'B12': 'GND', 'A4': vb, 'A9': vb, 'B4': vb, 'B9': vb,
            'A5': f'S{k}_CC1', 'B5': f'S{k}_CC2', 'A6': f'USB_S{k}_DP', 'B6': f'USB_S{k}_DP', 'A7': f'USB_S{k}_DM',
            'B7': f'USB_S{k}_DM', 'A8': None, 'B8': None, 'SH': f'S{k}_SHIELD'},
           fp='Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12', fields=flds('J:USBC'), label_len=5.08)
    us.add('console_server:PRTR5V0U2F', (125, y0 + 40), f'U{49 + 2 * k}', 'PRTR5V0U2F',
           {'1': f'USB_S{k}_DP', '6': f'USB_S{k}_DP', '3': f'USB_S{k}_DM', '4': f'USB_S{k}_DM', '5': vb, '2': 'GND'},
           fields=flds('U:PRTR5V0U2F'))
    us.add('console_server:TPS25821', (215, y0 + 40), f'U{48 + 2 * k}', 'TPS25821DSSR',
           {'1': 'PI_5V', '2': 'PI_5V', '3': 'GND', '4': '+3.3V' if k == 1 else '+3V3_HUB', '5': None, '6': None, '7': None, '8': f'S{k}_REF',
            '9': f'S{k}_CC1', '10': 'GND', '11': f'S{k}_CC2', '12': vb, '13': 'GND'}, fields=flds('U:TPS25821'), label_len=5.08)
    r = Row(us, 270, y0 + 40, dx=17.78)
    r.CP('220uF', 'PI_5V', 'GND', 'C:220uF10', 'Capacitor_SMD:CP_Elec_6.3x5.4', ref=f'C{301 + 10 * k}', extra={'Note': 'bulk at the switch input'})
    r.C('10uF', 'PI_5V', 'GND', key='C:10uF', fp=FP['C0805'], ref=f'C{302 + 10 * k}')
    r.C('4.7uF', vb, 'GND', key='C:4.7uF', fp=FP['C0805'], ref=f'C{303 + 10 * k}', extra={'Note': 'stay under 10 uF here'})
    r.R('100k', f'S{k}_REF', 'GND', ref=f'R{71 + 10 * k}')
    r.R('1M', f'S{k}_SHIELD', 'GND', ref=f'R{72 + 10 * k}')
    r.C('4.7nF', f'S{k}_SHIELD', 'GND', key='C:4.7nF', ref=f'C{304 + 10 * k}')

# =====================================================================
# CH348L cluster (instantiated once per 8 ports): CH348L + crystal + 4x MAX3232E = 8 ports
# =====================================================================
ft = P.sheet('uart.kicad_sch', f'CH348L cluster (x{CLUSTERS}): 8 UARTs -> 8 RS-232 ports')
# Jack 1..8 of the cluster (left to right) -> UART of the CH348L, in the order the pins sit around the chip.
# The Pi's udev rules use the same table.
UART_OF_JACK = (5, 6, 1, 7, 2, 0, 3, 4)
CH_TXD = {0: 68, 1: 25, 2: 47, 3: 78, 4: 80, 5: 15, 6: 17, 7: 33}
CH_RXD = {0: 69, 1: 26, 2: 48, 3: 79, 4: 83, 5: 16, 6: 18, 7: 34}
ft.text(f'ONE OF {SIX.upper()} IDENTICAL CLUSTERS. CH348L (datasheet 1C): one 3.3 V supply, VIO = VCC, 8 MHz crystal.\n'
        'D+/D- go straight to the hub, no series resistors. RESET has an internal 40k pull-up.\n'
        'TEST to GND. CFG to GND: DTRx pins are DTR, not RS-485 direction (unused either way).\n'
        'RTS0 (pin 71) stays open: a pull-down there would switch the internal EEPROM off.\n'
        '8 data bits only, 1200 baud and up. Modem pins open, as the datasheet allows.\n'
        'Jacks 1-8 = UART 5,6,1,7,2,0,3,4: the order of the pins around the chip.', (20, 22))
ft_nets = {str(n): None for n in range(1, 101)}
for g in (10, 19, 20, 27, 37, 49, 74, 99, 94, 7):
    ft_nets[str(g)] = 'GND'
for v in (11, 28, 75, 21, 22, 50, 100):
    ft_nets[str(v)] = 'VCC3'
ft_nets.update({'12': 'XI', '13': 'XO', '14': 'UART_RST_N', '29': 'ACT_N', '92': 'USB_DM', '93': 'USB_DP'})
for j, u in enumerate(UART_OF_JACK, 1):
    ft_nets[str(CH_TXD[u])], ft_nets[str(CH_RXD[u])] = f'TXD_{j}', f'RXD_{j}'
ft.add('console_server:CH348L', (90, 145), lambda i: f'U{i + 1}', 'CH348L', ft_nets,
       fp='Package_QFP:LQFP-100_14x14mm_P0.5mm', fields=flds('U:CH348L'), label_len=5.08)
ft.add('Device:Crystal_GND24', (170, 90), 'X', '8MHz', {'1': 'XI', '3': 'XO', '2': 'GND', '4': 'GND'},
       fp='Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm', fields=flds('X:8M', Note='3225-8.00-12-10-10/4B, CL 12 pF'))
r = Row(ft, 160, 115)
r.C('15pF', 'XI', 'GND', extra={'Note': 'C0G, matched to 12 pF CL'})
r.C('15pF', 'XO', 'GND', extra={'Note': 'C0G, matched to 12 pF CL'})
r = Row(ft, 150, 145)
for _ in range(6):
    r.C('100nF', 'VCC3', 'GND', extra={'Note': 'CH348L VCC / VIO pin'})
r = Row(ft, 150, 172)
r.C('10uF', 'VCC3', 'GND', key='C:10uF', fp=FP['C0805'], extra={'Note': 'local bulk'})
r.R('470', 'VCC3', 'LEDA_ACT')
ft.add('Device:LED', (r.x - 3, 190), 'D', 'green', {'2': 'LEDA_ACT', '1': 'ACT_N'}, rot=90, fp=FP['LED'],
       fields=flds('D:LED_G', Note='on = the Pi has found this chip'))
ft.text('RS-232: MAX3232E (+-15 kV ESD, 250 kbit/s guaranteed), 3-wire.\n'
        'Flying caps and V+/V- reservoirs tight to the chip.', (240, 22))
for k in range(4):
    a, b, y = 2 * k + 1, 2 * k + 2, 62 + 58 * k
    ft.add('Interface_UART:MAX3232', (270, y), (lambda kk: (lambda i: f'U{11 + 4 * i + kk}'))(k), 'MAX3232EIDR',
           {'1': f'C1P_{a}', '3': f'C1N_{a}', '4': f'C2P_{a}', '5': f'C2N_{a}', '2': f'VP_{a}', '6': f'VN_{a}',
            '11': f'TXD_{a}', '12': f'RXD_{a}', '10': f'TXD_{b}', '9': f'RXD_{b}',
            '14': f'TX232_{a}', '13': f'RX232_{a}', '7': f'TX232_{b}', '8': f'RX232_{b}', '15': 'GND', '16': 'VCC3'},
           fp='Package_SO:SOIC-16_3.9x9.9mm_P1.27mm', fields=flds('U:MAX3232E'), label_len=5.08)
    r = Row(ft, 325, y - 5)
    r.C('100nF', f'C1P_{a}', f'C1N_{a}')
    r.C('100nF', f'C2P_{a}', f'C2N_{a}')
    r.C('100nF', f'VP_{a}', 'GND')
    r.C('100nF', 'GND', f'VN_{a}')
    r.C('100nF', 'VCC3', 'GND')
ft.text('BRING-UP HEADER: 1 = +3.3V, 2 = VCC3 (this cluster), 3 = GND.\nJumper 1-2 = normal.', (150, 212), 1.27)
ft.add('Connector_Generic:Conn_01x03', (165, 240), lambda i: f'J{31 + i}', 'UART_3V3', {'1': '+3.3V', '2': 'VCC3', '3': 'GND'},
       fp='Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical',
       fields=flds('J:1x03_hdr', Note='bring-up jumper'), rot=180)
flag(ft, 'VCC3', 183, 228)
r = Row(ft, 200, 232)
r.R('470', 'VCC3', 'LEDA_PWR')
ft.add('Device:LED', (r.x - 3, 248), 'D', 'green', {'2': 'LEDA_PWR', '1': 'GND'}, rot=90, fp=FP['LED'],
       fields=flds('D:LED_G', Note='cluster powered'))
ft.hier = {'USB_DP': 'bidirectional', 'USB_DM': 'bidirectional', 'UART_RST_N': 'input'}
for ch in range(1, 9):
    ft.hier[f'TX232_{ch}'] = 'output'
    ft.hier[f'RX232_{ch}'] = 'input'

# =====================================================================
# Serial ports: one 2x8 ganged RJ45 block
# =====================================================================
port_sheets = []
for blk in range(BLOCKS):
    first, jref, sh_net = 16 * blk + 1, f'J{51 + blk}', f'RJ_SHIELD{blk + 1}'
    pt = P.sheet(f'ports{blk + 1}.kicad_sch', f'RS-232 console ports P{first:02d}-P{first + 15:02d}')
    port_sheets.append(pt)
    pt.text('HC-RJ45-059D-2x8-2-04: one 2x8 ganged block, 16 jacks, NO MAGNETICS (8 signal pins per jack).\n'
            'Cisco console pinout (rolled in the PCB): 3 = RxD in, 6 = TxD out, 4/5 = GND, 1/2/7/8 open.\n'
            'Straight-through Cat5 patch cables work. Column j: pads 24j+1..8 = odd port, 24j+9..16 = even port.\n'
            'Which row is odd is not in the vendor data: check with a 3-6 loopback, as on Rev B.', (20, 22))
    for n in range(16):
        port = first + n
        pt.add('console_server:HC-RJ45-059D-2x8', (40 + (n % 8) * 46, 90 + (n // 8) * 70), jref, 'HC-RJ45-059D-2x8-2-04',
               {str(24 * (n // 2) + 8 * (n % 2) + c): net for c, net in
                {1: None, 2: None, 3: f'P{port:02d}_RXD', 4: 'GND', 5: 'GND', 6: f'P{port:02d}_TXD', 7: None, 8: None}.items()},
               unit=n + 1, fields=flds('J:RJ45x16'), label_len=5.08)
    pt.add('console_server:HC-RJ45-059D-2x8', (60, 240), jref, 'HC-RJ45-059D-2x8-2-04', {'193': sh_net}, unit=17,
           fields=flds('J:RJ45x16'))
    pt.text('SHIELD: the 16 shells of this block, joined to GND at one point.', (90, 225))
    r = Row(pt, 100, 255)
    r.R('0', sh_net, 'GND', key='R:0')
    r.R('1M', sh_net, 'GND', dnp=True)
    r.C('4.7nF', sh_net, 'GND', key='C:4.7nF', dnp=True)

# =====================================================================
# Housekeeping MCU + inter-board signal harness
# =====================================================================
ID0 = 'ID0' if PORTS == 48 else 'ID1'                       # the two ID pins are joined on the 32-port board
mc = P.sheet('mcu.kicad_sch', 'Housekeeping MCU and inter-board link')
mc.text('ATtiny3216 at 10 MHz (internal 20 MHz / 2; 20 MHz needs 4.5 V). I2C target to the Pi at 0x30.\n'
        'Keep a pre-computed register snapshot so a read never stretches SCL (Broadcom BSC). 100 kHz.\n'
        'Tri-state PC2/PC3 (hub EEPROM bus) whenever +3.3V is down - the MCU outlives it by design.\n'
        'ALERT is open-drain in firmware; pull-up to PI3.3 so it exists only with a Pi (no back-power).\n'
        'Do not fuse PA0 to RESET: recovering UPDI needs a 12 V pulse.', (20, 22))
mc.add('MCU_Microchip_ATtiny:ATtiny3216-S', (90, 130), 'U41', 'ATtiny3216-SF',
       {'1': '+3V3_MCU', '2': 'SENSE_24V', '3': 'INA_SDA', '4': 'INA_SCL', '5': 'FEED_SENSE', '6': 'ID1', '7': ID0,
        '8': 'DBG_RXD', '9': 'DBG_TXD', '10': 'PI_SDA', '11': 'PI_SCL', '12': 'HUB_MR_N', '13': 'UART_RST_N',
        '14': 'HUB_SDA', '15': 'HUB_SCL', '16': 'UPDI', '17': 'LED_STATUS', '18': 'ALERT', '19': 'RESET_REQ',
        '20': 'GND'},
       fields=flds('U:ATtiny3216'), label_len=5.08)
r = Row(mc, 30, 185)
r.C('100nF', '+3V3_MCU', 'GND')
r.C('1uF', '+3V3_MCU', 'GND', key='C:1uF')
mc.add('Connector:TestPoint', (60, 175), 'TP', 'PA7', {'1': 'FEED_SENSE'}, fp='TestPoint:TestPoint_Pad_D1.5mm',
       in_bom=False)
mc.add('Connector_Generic:Conn_01x03', (40, 75), 'J7', 'UPDI', {'1': 'UPDI', '2': 'GND', '3': '+3V3_MCU'},
       fp='Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical', fields=flds('J:1x03_hdr'), rot=180)
mc.text('UPDI: GND in the centre. A reversed plug swaps\n+3V3 and UPDI but never the reference.', (20, 85), 1.27)

mc.text('RAIL MONITORING: +24V on the ADC (~2.0 V at nominal vs internal 2.5 V ref). +5V and +3.3V voltage AND\n'
        'current come from the two INA219s (power sheet) on PA5/PA6 = INA_SDA/INA_SCL, bit-banged, own pull-ups.\n'
        'Senses protected +24V, not +24V_RAW. JP2 selects 100 nF (default) or 22 uF on the 24 V tap:\n'
        'SHIP ON 100 nF - 22 uF x 3.9k = 86 ms averages away the dip the monitor exists to catch.', (170, 22))
r = Row(mc, 175, 55)
r.R('47k', '+24V', 'SENSE_24V')
r.R('4.3k', 'SENSE_24V', 'GND')
r.C('100nF', 'TAP24_A', 'GND')
r.C('22uF', 'TAP24_B', 'GND', key='C:22uF', fp=FP['C1206'])
r.gap()
r.R('4.7k', '+3V3_MCU', 'INA_SDA')
r.R('4.7k', '+3V3_MCU', 'INA_SCL')
mc.add('Jumper:SolderJumper_3_Bridged12', (200, 85), 'JP2', '100n/22u', {'1': 'TAP24_A', '2': 'SENSE_24V', '3': 'TAP24_B'},
       fp='Jumper:SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm', in_bom=False)

mc.text(f'MODEL ID: ID1 and ID0 both HIGH = Console Server {"48, or 32 if they are joined" if PORTS == 48 else "48, or 32 if they are joined as here"}. Rev B/C1/D never use this code (their straps pull\n'
        'at least one low), so each firmware can tell it is on the wrong board.', (170, 110))
r = Row(mc, 180, 140)
r.R('10k', '+3V3_MCU', 'ID1')
r.R('10k', '+3V3_MCU', ID0)
r.gap()
r.R('10k', 'PI3.3', 'ALERT')
r.R('100k', 'RESET_REQ', 'GND')
r.R('10k', '+3.3V', 'UART_RST_N', extra={'Note': f'one pull-up for all {SIX} CH348L'})
r.gap()
r.R('1k', 'LED_STATUS', 'LED_A')
mc.add('Device:LED', (r.x + 5, 150), 'D', 'green', {'2': 'LED_A', '1': 'GND'}, rot=90, fp=FP['LED'],
       fields=flds('D:LED_G', Note='heartbeat = healthy; solid or dark = hung'))

mc.text('MCU UART: J19 = TX (PB2) - GND - RX (PB3), USART0 default pins.\n'
        '3.3 V, 115200 8N1.', (20, 208), 1.27)
mc.add('Connector_Generic:Conn_01x03', (40, 228), 'J19', 'MCU_UART', {'1': 'DBG_TXD', '2': 'GND', '3': 'DBG_RXD'},
       fp='Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical', fields=flds('J:1x03_hdr'), rot=180)
# =====================================================================
# Test points: every rail, ground near each cluster of probing, the buses and
# the reset/alert lines. Pads only (no BOM line); kept out from under the Pi.
# =====================================================================
TP_BIG = 'TestPoint:TestPoint_Pad_D1.5mm'
TP_SMALL = 'TestPoint:TestPoint_Pad_D1.0mm'


def test_points(sh, x, y, items, label=None):
    if label:
        sh.text(label, (x - 2, y - 9), 1.27)
    for i, (net, big) in enumerate(items):
        sh.add('Connector:TestPoint', (x + i * 12.7, y), 'TP', net.split('/')[-1], {'1': net},
               fp=TP_BIG if big else TP_SMALL, in_bom=False)


test_points(pw, 25, 270, [('+24V_RAW', True), ('+24V', True), ('+5V', True), ('+3.3V', True), ('+3V3_MCU', True),
                          ('GND', True)], 'TEST POINTS - rails')
test_points(pi, 25, 270, [('PI_5V', True), ('PI3.3', True), ('PI_SDA', False), ('PI_SCL', False), ('PITXD', False),
                          ('PIRXD', False)], 'TEST POINTS - Pi power, I2C, console UART (TTL side)')
test_points(hub, 25, 275, [('VBUS_UP', True), ('HUB_MR_N', False), ('HUB_SDA', False), ('HUB_SCL', False),
                           ('GND', True)], 'TEST POINTS - hub')
test_points(ft, 60, 265, [('VCC3', True), ('GND', True)], 'TP: cluster 3.3 V, GND')
test_points(mc, 25, 268, [('ALERT', False), ('RESET_REQ', False), ('UART_RST_N', False), ('INA_SDA', False),
                          ('INA_SCL', False)], 'TEST POINTS - alert, resets, INA bus')
for pt in port_sheets:
    test_points(pt, 160, 268, [('GND', True)], 'TP: scope ground near the jacks')

# =====================================================================
# Rev C additions. Kept AFTER every other symbol on their sheets: symbol UUIDs follow the order
# of symbols on a sheet, and appending keeps every Rev B part linked to its footprint.
# =====================================================================
pw.text('24 V INPUT CURRENT\n'
        'R68 10 mOhm Kelvin shunt after the reverse block, TVS and L3; U49 INA237 (85 V, 16-bit; INA228 is a\n'
        'pin-compatible 20-bit drop-in) at 0x42 (A1 = GND, A0 = SDA) on the INA bus. VBUS from the load side.\n'
        'ADCRANGE = 1 (+-40.96 mV): 4 A full scale. The 47k/4.3k ADC divider stays as a backup reading.', (145, 20), 1.27)
pw.add('Device:R_Shunt', (165, 48), 'R68', '10m', {'1': '24V_FILT', '2': 'ISNS24_P', '3': 'ISNS24_N', '4': '+24V'},
       fp='console_server:R_1206_Kelvin', fields=flds('R:10m1206', Note='+24V input shunt, Kelvin'))
pw.add('Sensor_Energy:INA228', (215, 54), 'U49', 'INA237AIDGSR',
       {'1': 'GND', '2': 'INA_SDA', '3': None, '4': 'INA_SDA', '5': 'INA_SCL', '6': '+3V3_MCU', '7': 'GND',
        '8': 'ISNS24_N', '9': 'ISNS24_N', '10': 'ISNS24_P'},
       fp='Package_SO:MSOP-10_3x3mm_P0.5mm', fields=flds('U:INA237'), label_len=5.08)
r = Row(pw, 250, 42)
r.C('100nF', '+3V3_MCU', 'GND', ref='C175')

pi.text('UPDI FROM THE PI: GPIO12/13 = uart5 on a Pi 4 (dtoverlay=uart5, /dev/ttyAMA5),\n'
        'uart4 on a Pi 5 (dtoverlay=uart4-pi5). TX through R69 4.7k, RX direct: pymcuprog -t uart.\n'
        'J7 stays for an external programmer on boards without a Pi.', (20, 200), 1.27)
r = Row(pi, 40, 228)
r.R('4.7k', 'UPDI_PITX', 'UPDI', ref='R69', extra={'Note': 'Pi GPIO12 TX to UPDI'})

# Rev C: ideal-diode test points below the Pi (Q1 and U43 sit under it), so the gate drive can be
# measured with the Pi fitted. Gate - +5V should be about 10 V; VCAP - +5V likewise.
pi.text('IDEAL-DIODE TEST POINTS, outside the Pi footprint: GATE (Q1 pin 4), VCAP (U43 pin 1),\n'
        '+5V (Q1 source) and GND. With the Pi running: GATE and VCAP about 10 V above +5V; +5V to TP PI_5V < 50 mV.',
        (80, 205), 1.27)
for i, (ref, n, big) in enumerate((('TP37', 'Q1_GATE', True), ('TP38', 'LM_VCAP', True), ('TP39', '+5V', True),
                                    ('TP40', 'GND', True))):
    pi.add('Connector:TestPoint', (85 + i * 12.7, 228), ref, n, {'1': n}, fp=TP_BIG if big else TP_SMALL, in_bom=False)

# Rev C: I2C expansion on the Pi's bus (PI_SDA/PI_SCL, the same bus the MCUs answer on at 0x30-0x32).
mc.text('I2C EXPANSION: J20 next to the RJ45 block (front, e.g. a 4-pin OLED), J21 + J22 Qwiic at the top edge.\n'
        'J20/J21 = GND - 3V3 - SCL - SDA (the usual 4-pin OLED order). J22 = Qwiic/STEMMA QT: GND - 3V3 - SDA - SCL.\n'
        'No pull-ups here: the Pi (1.8k) and R17/R18 already pull the bus up; modules often add their own.\n'
        'Keep clear of 0x30-0x32 (the housekeeping MCUs). An SSD1306/SH1106 OLED is at 0x3C/0x3D.', (300, 120), 1.27)
for i, ref in enumerate(('J20', 'J21')):
    mc.add('Connector_Generic:Conn_01x04', (320 + i * 30, 150), ref, 'I2C', {'1': 'GND', '2': '+3.3V', '3': 'PI_SCL',
           '4': 'PI_SDA'}, fp='Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical', fields=flds('J:1x04_hdr_v'),
           rot=180)
mc.add('Connector_Generic_MountingPin:Conn_01x04_MountingPin', (390, 150), 'J22', 'QWIIC',
       {'1': 'GND', '2': '+3.3V', '3': 'PI_SDA', '4': 'PI_SCL', 'MP': 'GND'},
       fp='Connector_JST:JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal', fields=flds('J:SH4_qwiic'), rot=180)

# Rev C: 24 V fan header from the protected, measured +24V (after F2, the reverse block and R68).
pw.text('FANS: J23, J24, J25 = GND - +24V, always on, for 24 V fans: 0.5 A for all three together (F2 is 3 A).\nFed from +24V after R68, so U49 counts the fans in the input current.', (300, 230), 1.27)
pw.add('Connector_Generic:Conn_01x02', (320, 255), 'J23', 'FAN 24V', {'1': 'GND', '2': '+24V'},
       fp='Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical', fields=flds('J:XH2'), rot=180)

# =====================================================================
# Rev D additions (appended, like Rev C's, to keep the older symbols' UUIDs).
# Two 24 V feeds, each fused and diode-isolated, joined on +24V_RAW.
# =====================================================================
pw.text('DUAL 24 V FEED: either supply runs the board.\n'
        'Diodes isolate the feeds and block a reversed one.\n'
        'LEDs also bleed the diode leakage of a dead feed.\n'
        'FEED_SENSE at 24 V: A 0.49, B 1.05, both 1.55, none 0 V.', (182, 227), 1.27)
r = Row(pw, 188, 250, dx=17)
for ref, f in (('F3', 'A'), ('F4', 'B')):
    r._put('Device:Fuse', 'F', '0440005.WRA', f'FEED_{f}', f'FEED_{f}_F', 'Fuse:Fuse_1206_3216Metric', 'F:0440005',
           ref=ref, extra={'Note': '5 A 63 V DC fast; F2 (3 A) opens first on a board fault'})
for ref, f in (('D17', 'A'), ('D18', 'B')):
    pw.add('Device:D_Schottky', (r.x, 250), ref, 'SS510C', {'1': '+24V_RAW', '2': f'FEED_{f}_F'}, rot=270,
           fp='Diode_SMD:D_SMC', fields=flds('D:SS510C', Note='100 V 5 A, feed isolation'))
    r.gap()
r = Row(pw, 250, 250)
for ref, f in (('R70', 'A'), ('R71', 'B')):
    r.R('22k', f'FEED_{f}_F', f'LEDA_FEED_{f}', ref=ref)
r.R('100k', 'FEED_A_F', 'FEED_SENSE', ref='R72', extra={'Note': 'feed A weight'})
r.R('47k', 'FEED_B_F', 'FEED_SENSE', ref='R73', extra={'Note': 'feed B weight'})
r.R('2.2k', 'FEED_SENSE', 'GND', ref='R74')
for i, (ref, f) in enumerate((('D19', 'A'), ('D20', 'B'))):
    pw.add('Device:LED', (242 + 13 * i, 276), ref, 'green', {'2': f'LEDA_FEED_{f}', '1': 'GND'}, rot=90, fp=FP['LED'],
           fields=flds('D:LED_G', Note=f'feed {f} present'))
# 24 V input filter (Console Server 48, 2026-12-26). Without it the converters' 400 kHz input ripple reaches the supply cable
# about 48 dB over CISPR 32 class B. Figures: tools/emc_conducted.py (noise), tools/filter_check.py (stability, plug-in).
pw.text('24 V INPUT FILTER: C301, C302 on the cable side, L3, then C46 and the converters\' own 10 uF.\n'
        'Calculated 16 dB under CISPR 32 class B at full load. C46 (100 uF, 0.35 ohm) damps it: do not\n'
        'replace it with a low-ESR part. L3 is L2\'s part: 6 A saturation, 3.5 A rms, 75 mOhm.', (25, 45), 1.27)
r = Row(pw, 40, 75, dx=16)
for ref in ('C301', 'C302'):
    r.C('10uF', '24V_REV', 'GND', key='C:10uF50', fp=FP['C1210'], ref=ref, extra={'Note': 'line side of L3'})
r.L('10uH', '24V_REV', '24V_FILT', 'L:SRP7028A', 'Inductor_SMD:L_Bourns_SRP7028A_7.3x6.6mm', ref='L3',
    extra={'MPN': 'SRP7028A-100M', 'Note': 'Isat 6 A, Irms 3.5 A; 24 V input filter'})
for ref, x in (('J24', 355), ('J25', 385)):                   # two more fans, same socket as J23
    pw.add('Connector_Generic:Conn_01x02', (x, 243), ref, 'FAN 24V', {'1': 'GND', '2': '+24V'},
           fp='Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical', fields=flds('J:XH2'), rot=180)
# second diode for the 5 V converter: halves the heat in D1 (tools/d1_copper.py)
pw.add('Device:D_Schottky', (165, 236), 'D29', 'B560C', {'1': 'SW5', '2': 'GND'}, rot=90, fp='Diode_SMD:D_SMC',
       fields=flds('D:B560C', Note='in parallel with D1, shares its heat'))
r = Row(mc, 75, 185)
r.C('100nF', 'FEED_SENSE', 'GND', ref='C176')
mc.text('FEED_SENSE: which 24 V feeds are alive, weighted sum on PA7 (AIN7).', (72, 200), 1.27)

# =====================================================================
# Root sheet
# =====================================================================
root = P.sheet(f'{PROJ}.kicad_sch', f'Console Server {PORTS} - top level')
P.root = root
root.text(f'CONSOLE SERVER {PORTS} - {PORTS} RS-232 console ports on one board, with a Raspberry Pi.\n'
          f'Signal: Pi USB -> USB-C -> USB2517I hub -> {CLUSTERS}x CH348L -> {PORTS // 2}x MAX3232E -> {PORTS}x RJ45 (Cisco console, 3-wire).\n'
          'Power: two 24 V feeds -> fuse / reverse-block / TVS -> 5 V (Pi), 3.3 V (logic), LM317 3.3 V (MCU).\n'
          f'Every section (5 V buck, 3.3 V buck, hub, clusters 1-{CLUSTERS}) sits behind a 3-pin bring-up header.', (20, 22))
mh = [('H1', 'MountingSlot_3.2x6mm'), ('H2', 'MountingSlot_3.2x6mm'), ('H3', 'MountingSlot_3.2x6mm'),
      ('H4', 'MountingSlot_3.2x6mm'), ('H5', 'Pi'), ('H6', 'Pi'), ('H7', 'Pi'), ('H8', 'Pi')]
for i, (ref, kind) in enumerate(mh):
    root.add('Mechanical:MountingHole', (30 + 12 * i, 270), ref, 'M3 slot' if kind != 'Pi' else 'M2.5 Pi',
             fp='console_server:MountingSlot_3.2x6mm' if kind != 'Pi' else 'MountingHole:MountingHole_2.7mm_M2.5',
             in_bom=False)
root.text('H1-H4: slotted chassis mounts .\n'
          'H5-H8: Raspberry Pi HAT pattern, 58 x 49 mm.', (30, 255), 1.27)

for i, y in enumerate((9, 10)):                       # a board this wide needs support between the corners
    if y == 9 and PORTS == 32:                        # there it would stand 25 mm from the corner slot H4
        continue
    root.add('Mechanical:MountingHole', (140 + 12 * i, 270), f'H{y}', 'M3 slot', fp='console_server:MountingSlot_3.2x6mm',
             in_bom=False)
sheets = [('Power', pw), ('Pi', pi), ('USB hub', hub), ('Housekeeping MCU', mc)] + [
    (f'Ports {16 * i + 1:02d}-{16 * i + 16:02d}', sh) for i, sh in enumerate(port_sheets)]
P.sheet_refs = []
page = 2
for i, (name, sh) in enumerate(sheets):
    P.sheet_refs.append(SheetRef(name, sh, (20 + 55 * i, 60), (42, 25), [], page))
    page += 1
P.sheet_refs.append(SheetRef('USB sockets', us, (185, 205), (42, 25), [], page + CLUSTERS))
for k in range(CLUSTERS):
    pins = [('USB_DP', 'bidirectional', 'left', f'USB_C{k + 1}_DP'),
            ('USB_DM', 'bidirectional', 'left', f'USB_C{k + 1}_DM'),
            ('UART_RST_N', 'input', 'left', 'UART_RST_N')]
    for j in range(1, 9):
        port = 8 * k + j
        pins.append((f'TX232_{j}', 'output', 'right', f'P{port:02d}_TXD'))
        pins.append((f'RX232_{j}', 'input', 'right', f'P{port:02d}_RXD'))
    P.sheet_refs.append(SheetRef(f'C{k + 1}', ft, (30 + 65 * k, 120), (24, 48), pins, page))
    page += 1
root.text(f'C1..C{CLUSTERS}: one CH348L cluster each. C1 serves P01-P08 and sits at the port-01 end of the board.', (20, 200), 1.27)

# =====================================================================
# Build
# =====================================================================

def classify(project):
    """Decide label kind per (sheet, net)."""
    where = {}
    for f, sh in project.sheets.items():
        for ps in sh.symbols:
            for net in ps.nets.values():
                if net:
                    where.setdefault(net, set()).add(f)
    for sr in project.sheet_refs:
        for _, _, _, net in sr.pins:
            where.setdefault(net, set()).add(root.file)

    def kind(file, net):
        if net in POWER_NETS:
            return 'power'
        if file == ft.file:
            return 'hier' if net in ft.hier else 'label'
        return 'global' if len(where.get(net, ())) > 1 or file == root.file else 'label'
    return kind, where


def build():
    os.makedirs(os.path.join(OUT, 'lib'), exist_ok=True)
    order = [root.file] + [sr.sheet.file for sr in P.sheet_refs if sr.sheet is not ft] + [ft.file]
    P.instance_paths = {root.file: ['/' + root.uuid]}
    for sr in P.sheet_refs:
        P.instance_paths.setdefault(sr.sheet.file, []).append(f'/{root.uuid}/{sr.uuid}')
    # without the third block its parts' numbers stay free, so every part has the same name on both boards
    allocate_refs(P, order, () if PORTS == 48 else ('R51', 'R52', 'C59', 'TP26'))
    kind, where = classify(P)
    W = Writer(P, kind, ft.hier)
    # root sheet: sheet symbols and their label stubs
    extra = []
    for sr in P.sheet_refs:
        e, items = sheet_symbol(P, sr)
        extra.append(e)
        for it in items:
            if isinstance(it, tuple):
                _, net, x, y, dx, dy, seed = it
                W.power(root, extra, net, x, y, dx, dy, seed)
            else:
                extra.append(it)
    for f in order:
        sh = P.sheets[f]
        txt = W.sheet_file(sh, extra if sh is root else ())
        with open(os.path.join(OUT, f), 'w') as fh:
            fh.write(txt)
    write_library(lib, os.path.join(OUT, 'lib', 'console_server.kicad_sym'))
    # single-instance nets used on one sheet only would be fine as local labels; report globals
    return where


if __name__ == '__main__':
    build()
    print('schematic written')
