"""Put the TKOC Computer And Design logo on the top silkscreen, in place. Run once per board.

    python3 tools/add_logo.py

The footprint is lib/console_server.pretty/TKOC_Full_25mm (from github.com/TheKingOfChaos/Logos, pcb/).
It sits left of the Pi, so it stays visible with a Pi fitted, with the logo's clear space (2.3 mm) kept
free and no via hole in the lettering. Only silkscreen: no copper, not in the BOM or placement files.
"""
import os
import sys

import pcbnew

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PCB = os.path.join(PROJ, 'usb-console-server.kicad_pcb')
LIB, NAME, AT = 'console_server', 'TKOC_Full_25mm', (98.2, 79.5)

b = pcbnew.LoadBoard(PCB)
if any(str(f.GetFPID().GetLibItemName()) == NAME for f in b.GetFootprints()):
    sys.exit('the logo is already on this board')
fp = pcbnew.FootprintLoad(os.path.join(PROJ, 'lib', LIB + '.pretty'), NAME)
fp.SetFPID(pcbnew.LIB_ID(LIB, NAME))
fp.SetReference('LOGO1')
fp.Reference().SetVisible(False)
b.Add(fp)
fp.SetPosition(pcbnew.VECTOR2I(*(pcbnew.FromMM(v) for v in AT)))
pcbnew.SaveBoard(PCB, b)
print('logo placed at', AT)
