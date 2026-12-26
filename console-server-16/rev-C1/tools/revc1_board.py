"""Rev C1: add the board ID resistor R74 (22k, PA7 to GND) to the finished Rev C board in place.

    python3 tools/revc1_board.py       run once, after tools/design.py; everything else stays where it is

Firmware 0x05 tells the revisions apart by this resistor: none = Rev B, 22k = Rev C1, 2.2k = Rev D.
On Windows-only library installs set KICAD_SYMBOLS / KICAD_FOOTPRINTS.
"""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_pcb  # noqa: E402
from revc_board import PCB, V, load_fp, mm  # noqa: E402

NET = '/Housekeeping MCU/MCU_PA7'
TRACKS = [(NET, 0.2, (111.35, 63.365), (111.175, 66.2)), ('GND', 0.3, (112.825, 66.2), (113.5, 64.5))]
VIA = (113.5, 64.5)      # between the PA7 and INA_SDA tracks on In2


def main():
    comps, pinnet = build_pcb.load_netlist()
    b = pcbnew.LoadBoard(PCB)
    new = set(comps) - {f.GetReference() for f in b.GetFootprints()}
    if new != {'R74'}:
        sys.exit(f'expected only R74 to be new, got {new}')
    c = comps['R74']
    fp = load_fp(c['footprint'])
    fp.SetReference('R74')
    fp.SetValue(c['value'])
    for k, v in c['fields'].items():
        if k in ('Footprint', 'Reference', 'Value'):
            continue
        if k in ('Datasheet', 'Description'):
            fp.GetField(pcbnew.FIELD_T_DATASHEET if k == 'Datasheet' else pcbnew.FIELD_T_DESCRIPTION).SetText(v)
            continue
        fld = pcbnew.PCB_FIELD(fp, pcbnew.FIELD_T_USER, k)
        fld.SetText(v)
        fld.SetVisible(False)
        fld.SetLayer(pcbnew.F_Fab)
        fp.Add(fld)
    fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
    fp.Reference().SetTextThickness(mm(0.12))
    b.Add(fp)
    fp.SetPosition(V(112.0, 66.2))
    fp.Reference().SetPosition(V(112.0, 67.6))
    for f in b.GetFootprints():
        c = comps.get(f.GetReference())
        if c:
            f.SetPath(pcbnew.KIID_PATH(c['path']))
            f.SetSheetname(c['sheet'].strip('/').split('/')[-1] or 'Root')
            f.SetSheetfile(c['props'].get('Sheetfile', ''))
    for p in fp.Pads():
        p.SetNet(b.FindNet(pinnet[('R74', p.GetNumber())]))
    for name, w, p, q in TRACKS:
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(V(*p))
        t.SetEnd(V(*q))
        t.SetWidth(mm(w))
        t.SetLayer(pcbnew.F_Cu)
        t.SetNet(b.FindNet(name))
        b.Add(t)
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(V(*VIA))
    v.SetWidth(mm(0.6))
    v.SetDrill(mm(0.3))
    v.SetNet(b.FindNet('GND'))
    b.Add(v)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)
    s = open(PCB).read()
    for old, rev in (('USB CONSOLE SERVER  rev C ', 'USB CONSOLE SERVER  rev C1 '), ('\t\t(rev "C")', '\t\t(rev "C1")')):
        if s.count(old) != 1:
            sys.exit(f'{old!r} found {s.count(old)} times')
        s = s.replace(old, rev)
    open(PCB, 'w').write(s)
    print('placed R74', [(p.GetNumber(), p.GetNetname()) for p in fp.Pads()])


if __name__ == '__main__':
    main()
