"""USB2517I thermal pad to Microchip's drawing 64QFN-4704-9x9B (DS00001598C page 54): 4.7 x 4.7 mm pad,
paste as 4 x 4 dots of 0.75 mm between a 5 x 5 grid of vias at 1.0 mm. Changes the library part and a placed board."""
import os, sys
import pcbnew
P = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); MM = pcbnew.FromMM
def fix(f):
    d = [p for p in f.Pads() if p.GetNumber() == '']
    assert len(d) == 16, len(d)
    for i, p in enumerate(d):
        p.SetShape(pcbnew.PAD_SHAPE_CIRCLE); p.SetSize(pcbnew.VECTOR2I(MM(0.75), MM(0.75)))
        p.SetFPRelativePosition(pcbnew.VECTOR2I(MM(i % 4 - 1.5), MM(i // 4 - 1.5)))
    for p in f.Pads():
        if p.GetNumber() == '65':
            p.SetSize(pcbnew.VECTOR2I(MM(4.7), MM(4.7)))
    for m in f.Models():
        m.m_Filename = m.m_Filename.replace('EP6x6mm', 'EP4.1x4.1mm')   # nearest stock model, looks only
lib = os.path.join(P, 'lib/console_server.pretty')
f = pcbnew.FootprintLoad(lib, 'USB2517I-JZX'); fix(f); pcbnew.FootprintSave(lib, f)
b = pcbnew.LoadBoard(sys.argv[1]); fix(b.FindFootprintByReference('U40')); pcbnew.SaveBoard(sys.argv[1], b)
