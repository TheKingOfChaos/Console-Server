"""JLCPCB order files: tools/jlc_export.py [--full]   -> jlcpcb/

JLCPCB fits the SMD parts and the through-hole parts go on the hand-solder list. With --full JLCPCB fits those too (files *_full_*).
Everything is read from the board. Not fitted: DNP parts, test points, holes, solder jumpers.

  console-server-48_gerbers.zip          the PCB
  console-server-48_bom_jlc.csv          assembly BOM
  console-server-48_cpl_jlc.csv          pick-and-place, with JLCPCB's rotations (ROT below)
  console-server-48_placement_check.csv  not uploaded: where pin 1, + or the cathode must be in JLCPCB's preview
  console-server-48_hand_solder.csv      not uploaded: through-hole parts to buy and solder

It stops if the parts in the files and on the board do not match, or a drill file does not have the board's holes.
"""
import collections
import csv
import os
import re
import subprocess
import sys
import tempfile
import zipfile

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from product import PCB, NAME, ROOT, CLUSTERS
OUT = os.path.join(ROOT, 'jlcpcb')
LAYERS = 'F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts'
CAPS = ('C100114', '2.54 mm jumper cap')                      # one on pins 1-2 of each supply header
CAP_ON = ['J11', 'J12', 'J13'] + [f'J{k}' for k in range(31, 31 + CLUSTERS)]
# same spec, JLCPCB "basic" part: no extended-part fee
JLC_BASIC = {'C111134': 'C25819', 'C22548': 'C21190', 'C91185': 'C28323', 'C77091': 'C12891'}
# JLCPCB's zero rotation against KiCad's: footprint, degrees to add, sure. Sure = in a public table for KiCad users
# (matthewlai/JLCKicadTools, bennymeg/JLC-Plugin-for-KiCad) and not contradicted in the other.
ROT = [(r'LQFP-', 270, True), (r'SOIC-', 270, True), (r'MSOP-', 270, True), (r'SOT-223', 180, True), (r'CP_Elec_', 180, True),
       (r'USB_C_Receptacle_HRO', 180, True),
       (r'SOT-23-', 180, False),                              # the tables disagree: 180 or 270
       (r'(TI_SO-PowerPAD|Texas_HSOP)', 270, False),          # not in a table: same family as SOIC
       (r'WSON-12', 270, False),                              # from the pads of JLCPCB's own footprint of C2861545
       (r'(USB2517I|SOT886|TO-252|JST_SH_)', 0, False)]       # not in a table: left as KiCad has it
mm = 1e6


def run(*cmd):
    subprocess.run(cmd, check=True, capture_output=True)


def refkey(r):
    i = len(r.rstrip('0123456789'))
    return r[:i], int(r[i:] or 0)


def field(f, n):
    return f.GetFieldText(n).strip() if f.HasField(n) else ''


def where(f):
    """What to look for, and on which side of the part it sits seen from above."""
    pads = {p.GetNumber(): p for p in f.Pads() if p.GetNumber()}
    if f.GetReference() in ('J1', 'J26', 'J27'):
        return 'USB-C opening', 'top (board edge)'
    box = pcbnew.BOX2I(next(iter(pads.values())).GetPosition())
    for p in pads.values():
        box.Merge(p.GetPosition())
    c, q = box.Centre(), pads['1'].GetPosition()
    dx, dy = (q.x - c.x) / mm, (q.y - c.y) / mm
    side = ' '.join(s for s in ('top' if dy < -0.2 else 'bottom' if dy > 0.2 else '', 'left' if dx < -0.2 else 'right' if dx > 0.2 else '') if s)
    r = f.GetReference()
    return ('cathode' if r[0] == 'D' else '+' if 'CP_Elec' in f.GetFPIDAsString() else 'pin 1'), side


full = '--full' in sys.argv
tag = '_full' if full else ''
os.makedirs(OUT, exist_ok=True)
b = pcbnew.LoadBoard(PCB)
fps = {f.GetReference(): f for f in b.GetFootprints()}
buy = {r: f for r, f in fps.items() if not f.IsDNP() and not f.IsExcludedFromBOM()}
tht = {r for r, f in buy.items() if r[0] == 'J' and f.GetAttributes() & pcbnew.FP_THROUGH_HOLE}     # L1 says through-hole too, but is SMD
missing = [r for r, f in buy.items() if not field(f, 'LCSC')]
if missing:
    sys.exit('no LCSC number: ' + ' '.join(missing))
fit = {r: f for r, f in buy.items() if full or r not in tht}

with tempfile.TemporaryDirectory() as td:
    g = os.path.join(td, 'g'); os.makedirs(g)
    run('kicad-cli', 'pcb', 'export', 'gerbers', '--layers', LAYERS, '--subtract-soldermask', '--no-netlist', '-o', g + '/', PCB)
    run('kicad-cli', 'pcb', 'export', 'drill', '--format', 'excellon', '--excellon-units', 'mm', '--excellon-separate-th',
        '--generate-map', '--map-format', 'gerberx2', '-o', g + '/', PCB)
    holes = {}
    for k in ('PTH', 'NPTH'):
        holes[k] = len(re.findall(r'^X[-\d.]+Y[-\d.]+', open(f'{g}/{NAME}-{k}.drl').read(), re.M))
    files = sorted(os.listdir(g))
    with zipfile.ZipFile(os.path.join(OUT, NAME + '_gerbers.zip'), 'w', zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(os.path.join(g, f), f)
    pos = os.path.join(td, 'pos.csv')
    run('kicad-cli', 'pcb', 'export', 'pos', '--format', 'csv', '--units', 'mm', '--side', 'both', '--exclude-dnp', '-o', pos, PCB)
    placed = {p['Ref']: p for p in csv.DictReader(open(pos))}
drilled = [p for f in fps.values() for p in f.Pads() if p.GetDrillSize().x]
npth = sum(p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH for p in drilled)
want = {'PTH': len(drilled) - npth + sum(t.GetClass() == 'PCB_VIA' for t in b.GetTracks()), 'NPTH': npth}
if holes != want:
    sys.exit(f'holes in the drill files {holes}, on the board {want}')
if set(fit) - set(placed):
    sys.exit('not in the position file: ' + ' '.join(set(fit) - set(placed)))

groups = collections.defaultdict(list)
for r, f in fit.items():
    c = field(f, 'LCSC')
    groups[(JLC_BASIC.get(c, c), f.GetValue(), f.GetFPIDAsString().split(':')[-1])].append(r)
with open(os.path.join(OUT, f'{NAME}{tag}_bom_jlc.csv'), 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['Comment', 'Designator', 'Footprint', 'LCSC Part #'])
    for (c, v, fp), refs in sorted(groups.items(), key=lambda k: refkey(min(k[1], key=refkey))):
        w.writerow([v, ','.join(sorted(refs, key=refkey)), fp, c])

check = []
with open(os.path.join(OUT, f'{NAME}{tag}_cpl_jlc.csv'), 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
    for r in sorted(fit, key=refkey):
        p, name = placed[r], fit[r].GetFPIDAsString().split(':')[-1]
        add, sure = next(((a, s) for k, a, s in ROT if re.match(k, name)), (0, True))
        rot = (float(p['Rot']) + add) % 360
        w.writerow([r, f"{float(p['PosX']):.4f}mm", f"{float(p['PosY']):.4f}mm", 'Top' if p['Side'].lower().startswith('top') else 'Bottom', f'{rot:.1f}'])
        if r[0] in 'UDQXJ' or 'CP_Elec' in name:
            check.append((sure, r, name, *where(fit[r]), f'{rot:.0f}'))
with open(os.path.join(OUT, f'{NAME}{tag}_placement_check.csv'), 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['Check', 'Designator', 'Footprint', 'Look for', 'Must be at', 'Rotation in the file'])
    for sure, *row in sorted(check, key=lambda k: (k[0], refkey(k[1]))):
        w.writerow(['normal' if sure else 'FIRST: rotation not certain', *row])

if not full:
    hand = collections.defaultdict(list)
    for r in sorted(tht, key=refkey):
        hand[(field(buy[r], 'LCSC'), buy[r].GetFPIDAsString().split(':')[-1])].append(r)
    with open(os.path.join(OUT, NAME + '_hand_solder.csv'), 'w', newline='') as fh:
        w = csv.writer(fh); w.writerow(['LCSC Part Number', 'Qty per board', 'Footprint', 'Designators'])
        for (c, fp), refs in hand.items():
            w.writerow([c, len(refs), fp, ' '.join(refs)])
        w.writerow([CAPS[0], len(CAP_ON), CAPS[1], 'pins 1-2 of ' + ' '.join(CAP_ON)])
s = b.GetBoardEdgesBoundingBox()
print(f'board {s.GetWidth() / mm:.1f} x {s.GetHeight() / mm:.1f} mm, {b.GetCopperLayerCount()} layers; zip {len(files)} files; holes {holes}')
print(f'BOM {len(groups)} lines, {len(fit)} parts, {sum(placed[r]["Side"].lower() != "top" for r in fit)} on the bottom; by hand {0 if full else len(tht)}; not fitted (DNP): '
      + ' '.join(sorted((r for r, f in fps.items() if f.IsDNP()), key=refkey)))
