"""JLCPCB order files: tools/jlc_export.py   -> jlcpcb/

JLCPCB fits the SMD parts; the through-hole parts (all of the 230 V side) go on the hand-solder list.
Everything is read from the board. Not fitted: test points, holes, solder jumpers.

  power-16_gerbers.zip          the PCB
  power-16_bom_jlc.csv          assembly BOM
  power-16_cpl_jlc.csv          pick-and-place, with JLCPCB's rotations (ROT below)
  power-16_placement_check.csv  not uploaded: where pin 1, + or the cathode must be in JLCPCB's preview
  power-16_hand_solder.csv      not uploaded: through-hole parts and fuses to buy

It stops if the board breaks JLCPCB's limits for 2 oz copper, if the parts in the files and on the board do not match, or if a drill
file does not have the board's holes.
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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = 'power-16'
PCB, OUT = os.path.join(ROOT, NAME + '.kicad_pcb'), os.path.join(ROOT, 'jlcpcb')
LAYERS = 'F.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts'
FUSES = ('02153.15MXP', '16 + spares', 'fuse 5x20 mm ceramic, slow, T3.15A H 250 V (Littelfuse 0215 series; from Mouser or DigiKey)')
# https://jlcpcb.com/capabilities/pcb-capabilities 2026-12-26, 2 layers, 2 oz: track and gap, ring around plated holes
TRACK, RING = .16, .254
# same spec, JLCPCB "basic" part: no extended-part fee
JLC_BASIC = {'C22548': 'C21190', 'C91185': 'C28323'}
# JLCPCB's zero rotation against KiCad's: footprint, degrees to add, sure. Sure = in a public table for KiCad users
# (matthewlai/JLCKicadTools, bennymeg/JLC-Plugin-for-KiCad) and not contradicted in the other.
ROT = [(r'LQFP-', 270, True), (r'SOIC-', 270, True), (r'MSOP-', 270, True), (r'SOT-223', 180, True), (r'CP_Elec_', 180, True)]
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
    box = pcbnew.BOX2I(next(iter(pads.values())).GetPosition())
    for p in pads.values():
        box.Merge(p.GetPosition())
    c, q = box.Centre(), pads['1'].GetPosition()
    dx, dy = (q.x - c.x) / mm, (q.y - c.y) / mm
    side = ' '.join(s for s in ('top' if dy < -0.2 else 'bottom' if dy > 0.2 else '', 'left' if dx < -0.2 else 'right' if dx > 0.2 else '') if s)
    r = f.GetReference()
    return ('cathode' if r[0] == 'D' else '+' if 'CP_Elec' in f.GetFPIDAsString() else 'pin 1'), side


os.makedirs(OUT, exist_ok=True)
b = pcbnew.LoadBoard(PCB)
fps = {f.GetReference(): f for f in b.GetFootprints()}
buy = {r: f for r, f in fps.items() if not f.IsDNP() and not f.IsExcludedFromBOM()}
tht = {r for r, f in buy.items() if any(p.GetDrillSize().x for p in f.Pads())}
thin = [t for t in b.GetTracks() if t.GetClass() != 'PCB_VIA' and t.GetWidth() < TRACK * mm]
ring = [v for v in b.GetTracks() if v.GetClass() == 'PCB_VIA' and v.GetWidth(pcbnew.F_Cu) - v.GetDrillValue() < 2 * RING * mm]
ring += [p for f in fps.values() for p in f.Pads() if p.GetDrillSize().x and p.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH
         and min(p.GetSize(pcbnew.F_Cu).x - p.GetDrillSize().x, p.GetSize(pcbnew.F_Cu).y - p.GetDrillSize().y) < 2 * RING * mm]
if thin or ring:
    sys.exit(f'not possible with 2 oz copper: {len(thin)} tracks under {TRACK} mm, {len(ring)} holes with a ring under {RING} mm')
missing = [r for r, f in buy.items() if not field(f, 'LCSC')]
if missing:
    sys.exit('no LCSC number: ' + ' '.join(missing))
fit = {r: f for r, f in buy.items() if r not in tht}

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
with open(os.path.join(OUT, f'{NAME}_bom_jlc.csv'), 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['Comment', 'Designator', 'Footprint', 'LCSC Part #'])
    for (c, v, fp), refs in sorted(groups.items(), key=lambda k: refkey(min(k[1], key=refkey))):
        w.writerow([v, ','.join(sorted(refs, key=refkey)), fp, c])

check = []
with open(os.path.join(OUT, f'{NAME}_cpl_jlc.csv'), 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
    for r in sorted(fit, key=refkey):
        p, name = placed[r], fit[r].GetFPIDAsString().split(':')[-1]
        add, sure = next(((a, s) for k, a, s in ROT if re.match(k, name)), (0, True))
        rot = (float(p['Rot']) + add) % 360
        w.writerow([r, f"{float(p['PosX']):.4f}mm", f"{float(p['PosY']):.4f}mm", 'Top' if p['Side'].lower().startswith('top') else 'Bottom', f'{rot:.1f}'])
        if r[0] in 'UDQXJ' or 'CP_Elec' in name:
            check.append((sure, r, name, *where(fit[r]), f'{rot:.0f}'))
with open(os.path.join(OUT, f'{NAME}_placement_check.csv'), 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['Check', 'Designator', 'Footprint', 'Look for', 'Must be at', 'Rotation in the file'])
    for sure, *row in sorted(check, key=lambda k: (k[0], refkey(k[1]))):
        w.writerow(['normal' if sure else 'FIRST: rotation not certain', *row])

hand = collections.defaultdict(list)
for r in sorted(tht, key=refkey):
    hand[(field(buy[r], 'LCSC'), buy[r].GetFPIDAsString().split(':')[-1])].append(r)
with open(os.path.join(OUT, NAME + '_hand_solder.csv'), 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['LCSC Part Number', 'Qty per board', 'Footprint', 'Designators'])
    for (c, fp), refs in hand.items():
        w.writerow([c, len(refs), fp, ' '.join(refs)])
    w.writerow([*FUSES, 'in F1-F16'])
s = b.GetBoardEdgesBoundingBox()
print(f'board {s.GetWidth() / mm:.1f} x {s.GetHeight() / mm:.1f} mm, {b.GetCopperLayerCount()} layers; zip {len(files)} files; holes {holes}')
print(f'BOM {len(groups)} lines, {len(fit)} parts, {sum(placed[r]["Side"].lower() != "top" for r in fit)} on the bottom; by hand {len(tht)}')
