"""N boards chained (default 2), with a Raspberry Pi 5 on board 1, as one STEP.

Writes 3d/usb-console-server-<N>-boards-with-pi5.step (not in git: over GitHub's size limit)
and the same name + .zip (compressed; in git).

  python tools/add_chain_model.py                       # 2 boards, downloads the Pi 5 model
  python tools/add_chain_model.py --boards 3
  python tools/add_chain_model.py --boards 3 path/to/rpi-5b.step

Each board sits right of the one before with its J4/J9 sockets pushed fully onto that board's J3/J8
headers: the socket mouth (pad x - 10.09) meets the header body's far face (pad x + 4.04).
Both put the pin centre 1.27 mm above the board, so only X moves. The board edges end up
0.685 mm apart. Every board is the same board STEP placed again, so the file is no bigger
than the one-board file. The Pi is placed and simplified as in add_pi5_model.py (needs OCP 7.9).
"""
import argparse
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
DX = (HEADER_X + 4.04) - (SOCKET_X - 10.09)  # 150.685 mm from one board to the next


def name(label, text):
    TDataStd_Name.Set_s(label, TCollection_ExtendedString(text))


def main():
    ap = argparse.ArgumentParser(description='N chained boards + Raspberry Pi 5 as one STEP')
    ap.add_argument('--boards', type=int, default=2, help='number of boards (default 2)')
    ap.add_argument('pi5_step', nargs='?', help='Pi 5 STEP (downloaded if left out)')
    a = ap.parse_args()
    if a.boards < 1:
        sys.exit('--boards must be at least 1')
    out = os.path.join(m.ROOT, '3d', f'usb-console-server-{a.boards}-boards-with-pi5.step')
    out_zip = out + '.zip'
    t = m.pi_location()
    m.check(t)
    doc = TDocStd_Document(TCollection_ExtendedString('XmlOcaf'))
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    board = m.read(doc, m.BOARD)
    pi = m.simplified_pi(m.pi5_step(a.pi5_step), doc)
    asm = st.NewShape()
    name(asm, f'usb-console-server: {a.boards} boards chained + Raspberry Pi 5')
    for i in range(a.boards):
        shift = gp_Trsf()
        shift.SetTranslation(gp_Vec(i * DX, 0, 0))
        name(st.AddComponent(asm, board, TopLoc_Location(shift)),
             'Board 1 (Pi board)' if i == 0 else f'Board {i + 1} (J4/J9 plugged onto board {i} J3/J8)')
    name(st.AddComponent(asm, pi, TopLoc_Location(t)), 'Raspberry Pi 5, face down on board 1 J2')
    st.UpdateAssemblies()
    w = STEPCAFControl_Writer()
    w.SetColorMode(True)
    w.SetNameMode(True)
    w.Transfer(asm, STEPControl_AsIs)
    if w.Write(out) != IFSelect_RetDone:
        sys.exit('could not write ' + out)
    with zipfile.ZipFile(out_zip, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(out, os.path.basename(out))
    print(f'{a.boards} boards, {DX:.3f} mm apart in X')
    print(f'wrote {out} ({os.path.getsize(out) / 1e6:.1f} MB)')
    print(f'wrote {out_zip} ({os.path.getsize(out_zip) / 1e6:.1f} MB)')


if __name__ == '__main__':
    main()
