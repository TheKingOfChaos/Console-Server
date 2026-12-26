"""Add a Raspberry Pi 5 to the board's 3D model.

Writes 3d/usb-console-server-with-pi5.step (not in git: over GitHub's size limit) and
3d/usb-console-server-with-pi5.step.zip (the same STEP, compressed; this one is in git).

The Pi sits FACE DOWN on J2, on the 11 mm standoffs (H5-H8), turned so its USB/Ethernet
end hangs past our top edge (see build_pcb.py: pi_to_board, place_pi_header).

  python tools/add_pi5_model.py                     # downloads the official Pi 5 model
  python tools/add_pi5_model.py path/to/rpi-5b.step

Needs OCP 7.9 (pip install "cadquery-ocp<7.10"; OCP 8 renamed classes this script uses). The Pi 5 model is Raspberry Pi Ltd's official STEP
(https://datasheets.raspberrypi.com/rpi5/RaspberryPi5-step.zip, MIT licence, see
3d/RaspberryPi5-LICENSE.txt). It is not stored in the repo.

The Pi is simplified for enclosure work: solids smaller than MIN_PART mm in every direction
(0201/0402 passives, ~2350 of its ~2690 solids) are left out. Everything that sets the
outline stays: PCB, SoC, RAM, RP1, connectors, GPIO header, USB/Ethernet jacks. Colours are
kept per part colour.

Placement, from the Pi model's frame (x 0..85 along the long edge, jacks at x=85, y 0..56 with
the GPIO header at y=52.5, z up, its PCB top at z=1.31) to the board STEP (KiCad page mm,
Y flipped, our board top at z=1.6):
    X = 114 + y      (KiCad X = 170 - (56 - y), builder: x0 - ly with x0 = OX + PI_X0 = 170)
    Y = x - 95       (KiCad Y = 95 - x,         builder: y0 - lx with y0 = OY + 65 = 95)
    Z = 13.91 - z    (face down; Pi PCB top at 1.6 + 11 = 12.6)
Checked against the PCB: Pi holes land on H5-H8 and GPIO pins 1/40 on J2 pads 1/40.
"""
import io
import os
import sys
import tempfile
import urllib.request
import zipfile

from OCP.gp import gp_Trsf, gp_Ax3, gp_Pnt, gp_Dir
from OCP.TopLoc import TopLoc_Location
from OCP.STEPCAFControl import STEPCAFControl_Reader, STEPCAFControl_Writer
from OCP.STEPControl import STEPControl_AsIs
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ColorSurf, XCAFDoc_ColorGen
from OCP.TDF import TDF_LabelSequence
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_SOLID, TopAbs_FACE
from OCP.TopoDS import TopoDS_Compound
from OCP.BRep import BRep_Builder
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB
from OCP.IFSelect import IFSelect_RetDone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOARD = os.path.join(ROOT, '3d', 'usb-console-server.step')
OUT = os.path.join(ROOT, '3d', 'usb-console-server-with-pi5.step')
OUT_ZIP = OUT + '.zip'
PI5_URL = 'https://datasheets.raspberrypi.com/rpi5/RaspberryPi5-step.zip'

BOARD_TOP = 1.6        # board thickness: KiCad's STEP puts the board bottom at z = 0
STANDOFF = 11.0        # M2.5 x 11 mm standoffs: our top surface to the Pi's component side
PI_PCB_TOP = 1.31      # z of the Pi PCB's top surface in the Pi 5 model
MIN_PART = 1.5         # mm: Pi parts smaller than this in every direction are left out


def pi5_step(arg):
    if arg:
        return arg
    cache = os.path.join(tempfile.gettempdir(), 'rpi5-step')    # kept out of the repo
    path = os.path.join(cache, 'rpi-5b_no_graphics.step')
    if not os.path.exists(path):
        os.makedirs(cache, exist_ok=True)
        print('downloading', PI5_URL)
        req = urllib.request.Request(PI5_URL, headers={'User-Agent': 'Mozilla/5.0'})  # 403 without one
        data = urllib.request.urlopen(req).read()
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            name = next(n for n in z.namelist() if n.lower().endswith('.step'))
            with open(path, 'wb') as f:
                f.write(z.read(name))
    return path


def pi_location():
    """Pi model frame -> board frame: X = 114 + y, Y = x - 95, Z = 13.91 - z."""
    t = gp_Trsf()
    # Pi axes in board space: z -> -Z, x -> +Y (so y -> +X); a proper rotation, det = +1
    t.SetTransformation(gp_Ax3(gp_Pnt(114.0, -95.0, BOARD_TOP + STANDOFF + PI_PCB_TOP),
                               gp_Dir(0, 0, -1), gp_Dir(0, 1, 0)), gp_Ax3())
    return t


def check(t):
    pts = {'hole H7': ((3.5, 3.5), (117.5, -91.5)), 'hole H6': ((61.5, 52.5), (166.5, -33.5)),
           'GPIO pin 1 / J2 pad 1': ((8.37, 51.23), (165.23, -86.63)),
           'GPIO pin 40 / J2 pad 40': ((56.63, 53.77), (167.77, -38.37))}
    for name, ((x, y), (ex, ey)) in pts.items():
        p = gp_Pnt(x, y, PI_PCB_TOP).Transformed(t)
        assert abs(p.X() - ex) < 0.01 and abs(p.Y() - ey) < 0.01, (name, p.X(), p.Y())
        assert abs(p.Z() - (BOARD_TOP + STANDOFF)) < 0.01, (name, p.Z())
    print('placement checked: Pi holes on H6/H7, GPIO pins 1 and 40 on J2 pads 1 and 40')


def read(doc, path):
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    r = STEPCAFControl_Reader()
    r.SetColorMode(True)
    r.SetNameMode(True)
    if r.ReadFile(path) != IFSelect_RetDone or not r.Transfer(doc):
        sys.exit('could not read ' + path)
    seq = TDF_LabelSequence()
    st.GetFreeShapes(seq)
    return seq.Value(seq.Length())


def simplified_pi(pi_path, doc):
    """Add the Pi to `doc` as one assembly: its parts >= MIN_PART, one compound per colour."""
    src = TDocStd_Document(TCollection_ExtendedString('XmlOcaf'))
    root = XCAFDoc_DocumentTool.ShapeTool_s(src.Main()).GetShape_s(read(src, pi_path))
    ct = XCAFDoc_DocumentTool.ColorTool_s(src.Main())

    def colour(s):
        c = Quantity_Color()
        for sub in [s] + [f for f in faces(s)][:1]:
            for kind in (XCAFDoc_ColorSurf, XCAFDoc_ColorGen):
                if ct.GetColor(sub, kind, c):
                    return round(c.Red(), 3), round(c.Green(), 3), round(c.Blue(), 3)
        return None

    def faces(s):
        e = TopExp_Explorer(s, TopAbs_FACE)
        while e.More():
            yield e.Current()
            e.Next()

    groups, kept, dropped = {}, 0, 0
    e = TopExp_Explorer(root, TopAbs_SOLID)
    while e.More():
        s = e.Current()
        b = Bnd_Box()
        BRepBndLib.Add_s(s, b)
        x0, y0, z0, x1, y1, z1 = b.Get()
        if max(x1 - x0, y1 - y0, z1 - z0) >= MIN_PART:
            groups.setdefault(colour(s), []).append(s)
            kept += 1
        else:
            dropped += 1
        e.Next()
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    nct = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    pi = st.NewShape()
    TDataStd_Name.Set_s(pi, TCollection_ExtendedString('Raspberry Pi 5 (simplified)'))
    for rgb, solids in groups.items():
        comp = TopoDS_Compound()
        bb = BRep_Builder()
        bb.MakeCompound(comp)
        for s in solids:
            bb.Add(comp, s)
        lab = st.AddShape(comp, False)
        if rgb:
            nct.SetColor(lab, Quantity_Color(*rgb, Quantity_TOC_RGB), XCAFDoc_ColorSurf)
        st.AddComponent(pi, lab, TopLoc_Location())
    print(f'Pi 5: kept {kept} parts, left out {dropped} smaller than {MIN_PART} mm')
    return pi


def main():
    t = pi_location()
    check(t)
    doc = TDocStd_Document(TCollection_ExtendedString('XmlOcaf'))
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    board = read(doc, BOARD)
    pi = simplified_pi(pi5_step(sys.argv[1] if len(sys.argv) > 1 else None), doc)
    asm = st.NewShape()
    TDataStd_Name.Set_s(asm, TCollection_ExtendedString('usb-console-server with Raspberry Pi 5'))
    st.AddComponent(asm, board, TopLoc_Location())
    c = st.AddComponent(asm, pi, TopLoc_Location(t))
    TDataStd_Name.Set_s(c, TCollection_ExtendedString('Raspberry Pi 5, face down on J2'))
    st.UpdateAssemblies()
    w = STEPCAFControl_Writer()
    w.SetColorMode(True)
    w.SetNameMode(True)
    w.Transfer(asm, STEPControl_AsIs)
    if w.Write(OUT) != IFSelect_RetDone:
        sys.exit('could not write ' + OUT)
    with zipfile.ZipFile(OUT_ZIP, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(OUT, os.path.basename(OUT))
    print(f'wrote {OUT} ({os.path.getsize(OUT) / 1e6:.1f} MB)')
    print(f'wrote {OUT_ZIP} ({os.path.getsize(OUT_ZIP) / 1e6:.1f} MB)')


if __name__ == '__main__':
    main()
