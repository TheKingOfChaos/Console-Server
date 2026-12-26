"""Put the serial number field on the top silkscreen, in place. Run once per board.

    python3 tools/serial_box.py             Rev D: "TKOC-D-" and a white box
    python3 tools/serial_box.py rev-C1      Rev C1: "TKOC-C1-" and a white box

The box takes four handwritten digits (fine permanent marker). It sits under the logo and is as wide as the logo,
so it stays visible with a Pi fitted. Only silkscreen: no copper, not in the BOM or placement files.
"""
import os
import sys

import pcbnew

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUB = sys.argv[1] if len(sys.argv) > 1 else 'rev-D'
PCB = os.path.join(PROJ, SUB, 'usb-console-server.kicad_pcb')
PREFIX = {'rev-D': 'TKOC-D-', 'rev-C1': 'TKOC-C1-'}[SUB]
LEFT, RIGHT, TOP, BOTTOM = 85.7, 110.7, 86.5, 91.5           # the logo ends at 110.7 and 84.1
BOX = 13.5                                                   # 3.4 mm per digit
SIZE, WIDTH, TEXT_Y = 1.4, 0.22, 89.3                        # below the via row at y = 88
iu, mm = pcbnew.FromMM, pcbnew.ToMM

b = pcbnew.LoadBoard(PCB)
if any(g.GetName() == 'SERIAL' for g in b.Groups()):
    sys.exit('this board already has the serial number field')
grp = pcbnew.PCB_GROUP(b)
grp.SetName('SERIAL')
b.Add(grp)

t = pcbnew.PCB_TEXT(b)
t.SetText(PREFIX)
t.SetLayer(pcbnew.F_SilkS)
t.SetTextSize(pcbnew.VECTOR2I(iu(SIZE), iu(SIZE)))
t.SetTextThickness(iu(WIDTH))
t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_RIGHT)
t.SetPosition(pcbnew.VECTOR2I(iu(RIGHT - BOX - 0.5), iu(TEXT_Y)))
b.Add(t)
grp.AddItem(t)
if mm(t.GetBoundingBox().GetLeft()) < LEFT - 1.5:
    sys.exit('the text is too wide')

r = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_RECT)
r.SetLayer(pcbnew.F_SilkS)
r.SetFilled(True)
r.SetWidth(iu(0.15))
r.SetStart(pcbnew.VECTOR2I(iu(RIGHT - BOX), iu(TOP)))
r.SetEnd(pcbnew.VECTOR2I(iu(RIGHT), iu(BOTTOM)))
b.Add(r)
grp.AddItem(r)
pcbnew.SaveBoard(PCB, b)
bb = t.GetBoundingBox()
print(PREFIX, 'x', round(mm(bb.GetLeft()), 1), '-', round(mm(bb.GetRight()), 1), 'box', RIGHT - BOX, '-', RIGHT)
