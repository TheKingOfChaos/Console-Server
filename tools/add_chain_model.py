"""Two boards chained, with a Raspberry Pi 5 on board 1, as one STEP.

Writes 3d/usb-console-server-2-boards-with-pi5.step (not in git: over GitHub's size limit)
and 3d/usb-console-server-2-boards-with-pi5.step.zip (the same STEP, compressed; in git).

  python tools/add_chain_model.py                     # downloads the official Pi 5 model
  python tools/add_chain_model.py path/to/rpi-5b.step

Board 2 sits right of board 1 with its J4/J9 sockets pushed fully onto board 1's J3/J8
headers: the socket mouth (pad x - 10.09) meets the header body's far face (pad x + 4.04).
Both put the pin centre 1.27 mm above the board, so only X moves. The board edges end up
0.685 mm apart. Board 2 is the same board STEP placed twice, so the file is no bigger than
the one-board file. The Pi is placed and simplified as in add_pi5_model.py (needs OCP 7.9).
"""
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import add_pi5_model as m  # noqa: E402

from OCP.gp import gp_Trsf, gp_Vec  # noqa: E402
from OCP.TopLoc import TopLoc_Location  # noqa: E402
from OCP.TDocStd import TDocStd_Document  # noqa: E402
from OCP.TCollection import TCollection_ExtendedString  # noqa: E402
from OCP.TDataStd import TDataStd_Name  # noqa: E402
from OCP.XCAFDoc import XCAFDoc_DocumentTool  # noqa: E402
from OCP.STEPCAFControl import STEPCAFControl_Writer  # noqa: E402
from OCP.STEPControl import STEPControl_AsIs  # noqa: E402
from OCP.IFSelect import IFSelect_RetDone  # noqa: E402

HEADER_X, SOCKET_X = 177.4, 40.845          # J3/J8 and J4/J9 pad 1 x (KiCad mm)
DX = (HEADER_X + 4.04) - (SOCKET_X - 10.09)  # 150.685 mm, board 1 -> board 2
OUT = os.path.join(m.ROOT, '3d', 'usb-console-server-2-boards-with-pi5.step')
OUT_ZIP = OUT + '.zip'


def name(label, text):
    TDataStd_Name.Set_s(label, TCollection_ExtendedString(text))


def main():
    t = m.pi_location()
    m.check(t)
    doc = TDocStd_Document(TCollection_ExtendedString('XmlOcaf'))
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    board = m.read(doc, m.BOARD)
    pi = m.simplified_pi(m.pi5_step(sys.argv[1] if len(sys.argv) > 1 else None), doc)
    asm = st.NewShape()
    name(asm, 'usb-console-server: 2 boards chained + Raspberry Pi 5')
    name(st.AddComponent(asm, board, TopLoc_Location()), 'Board 1 (Pi board)')
    shift = gp_Trsf()
    shift.SetTranslation(gp_Vec(DX, 0, 0))
    name(st.AddComponent(asm, board, TopLoc_Location(shift)),
         'Board 2 (J4/J9 plugged onto board 1 J3/J8)')
    name(st.AddComponent(asm, pi, TopLoc_Location(t)), 'Raspberry Pi 5, face down on board 1 J2')
    st.UpdateAssemblies()
    w = STEPCAFControl_Writer()
    w.SetColorMode(True)
    w.SetNameMode(True)
    w.Transfer(asm, STEPControl_AsIs)
    if w.Write(OUT) != IFSelect_RetDone:
        sys.exit('could not write ' + OUT)
    with zipfile.ZipFile(OUT_ZIP, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(OUT, os.path.basename(OUT))
    print(f'board 2 at +{DX:.3f} mm in X')
    print(f'wrote {OUT} ({os.path.getsize(OUT) / 1e6:.1f} MB)')
    print(f'wrote {OUT_ZIP} ({os.path.getsize(OUT_ZIP) / 1e6:.1f} MB)')


if __name__ == '__main__':
    main()
