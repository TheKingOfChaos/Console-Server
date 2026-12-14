"""Render a coloured STEP assembly to PNGs offscreen, with no KiCad and no display.

    python tools/render_step.py 3d/usb-console-server-3-boards-with-pi5.step
    python tools/render_step.py IN.step --out 3d/my-name --width 2400 --height 1350

Writes <out>-iso.png (overall, from the front left), <out>-top.png (straight down) and
<out>-pi-closeup.png (the Pi and the joint between boards 1 and 2; --focus and --dist move it).
The overall and top views zoom out until the whole model is in frame, then crop. <out> defaults to the
STEP's path without "-with-pi5.step".

Each part is meshed once and placed as often as the assembly uses it, so three boards cost
no more than one. Colours come from the STEP (per face, else per part).
Needs the OCP venv (cadquery-ocp 7.9, see add_pi5_model.py) plus vtk, numpy and Pillow.
"""
import argparse

import numpy as np
import vtk
from PIL import Image
from vtk.util import numpy_support as ns

from OCP.BRep import BRep_Tool
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.IFSelect import IFSelect_RetDone
from OCP.Quantity import Quantity_Color
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TCollection import TCollection_AsciiString, TCollection_ExtendedString
from OCP.TDF import TDF_Label, TDF_LabelSequence, TDF_Tool
from OCP.TDocStd import TDocStd_Document
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from OCP.XCAFDoc import (XCAFDoc_ColorGen, XCAFDoc_ColorSurf, XCAFDoc_ColorTool,
                         XCAFDoc_DocumentTool, XCAFDoc_ShapeTool)

GREY = (0.6, 0.6, 0.6)
CLOSEUP_FOCUS = (175.0, -95.0, 8.0)   # board STEP frame: the Pi on board 1 and the 1-2 joint


def read(path):
    doc = TDocStd_Document(TCollection_ExtendedString('XmlOcaf'))
    r = STEPCAFControl_Reader()
    r.SetColorMode(True)
    r.SetNameMode(True)
    if r.ReadFile(path) != IFSelect_RetDone or not r.Transfer(doc):
        raise SystemExit('could not read ' + path)
    return (doc, XCAFDoc_DocumentTool.ShapeTool_s(doc.Main()),   # keep doc: the tools live in it
            XCAFDoc_DocumentTool.ColorTool_s(doc.Main()))


def colour(ct, obj):
    c = Quantity_Color()
    for kind in (XCAFDoc_ColorSurf, XCAFDoc_ColorGen):
        ok = (XCAFDoc_ColorTool.GetColor_s(obj, kind, c) if isinstance(obj, TDF_Label)
              else ct.GetColor(obj, kind, c))
        if ok:
            return c.Red(), c.Green(), c.Blue()
    return None


def mesh(st, ct, lab, rgb):
    """Triangles of one simple shape, grouped by colour: [(points, triangles, rgb)]."""
    shape = st.GetShape_s(lab)
    BRepMesh_IncrementalMesh(shape, 0.08, False, 0.4, True)
    groups = {}
    e = TopExp_Explorer(shape, TopAbs_FACE)
    while e.More():
        f = TopoDS.Face_s(e.Current())
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(f, loc)
        if tri is not None:
            tr = loc.Transformation()
            pts = np.array([[p.X(), p.Y(), p.Z()] for p in
                            (tri.Node(i).Transformed(tr) for i in range(1, tri.NbNodes() + 1))])
            ts = np.array([tri.Triangle(i).Get() for i in range(1, tri.NbTriangles() + 1)]) - 1
            if f.Orientation() == TopAbs_REVERSED:
                ts = ts[:, [0, 2, 1]]
            g = groups.setdefault(colour(ct, f) or rgb, [[], [], 0])
            g[0].append(pts)
            g[1].append(ts + g[2])
            g[2] += len(pts)
        e.Next()
    return [(np.vstack(p), np.vstack(t), c) for c, (p, t, _) in groups.items()]


def collect(st, ct):
    """Walk the assembly: {part key: meshes} and [(part key, 4x4 placement)]."""
    meshes, placed = {}, []

    def walk(lab, m, rgb):
        rgb = colour(ct, lab) or rgb
        if XCAFDoc_ShapeTool.IsReference_s(lab):
            ref = TDF_Label()
            XCAFDoc_ShapeTool.GetReferredShape_s(lab, ref)
            t = XCAFDoc_ShapeTool.GetLocation_s(lab).Transformation()
            loc = np.eye(4)
            for i in range(3):
                for j in range(4):
                    loc[i, j] = t.Value(i + 1, j + 1)
            walk(ref, m @ loc, rgb)
        elif XCAFDoc_ShapeTool.IsAssembly_s(lab):
            seq = TDF_LabelSequence()
            XCAFDoc_ShapeTool.GetComponents_s(lab, seq)
            for i in range(1, seq.Length() + 1):
                walk(seq.Value(i), m, rgb)
        else:
            entry = TCollection_AsciiString()
            TDF_Tool.Entry_s(lab, entry)
            key = (entry.ToCString(), rgb)
            if key not in meshes:
                meshes[key] = mesh(st, ct, lab, rgb or GREY)
            placed.append((key, m))

    seq = TDF_LabelSequence()
    st.GetFreeShapes(seq)
    for i in range(1, seq.Length() + 1):
        walk(seq.Value(i), np.eye(4), None)
    return meshes, placed


def scene(meshes, placed):
    ren = vtk.vtkRenderer()
    ren.SetBackground(0.13, 0.14, 0.16)
    ren.SetBackground2(0.30, 0.32, 0.36)
    ren.GradientBackgroundOn()
    mappers = {}
    for key, parts in meshes.items():
        mappers[key] = []
        for pts, ts, rgb in parts:
            pd = vtk.vtkPolyData()
            vp = vtk.vtkPoints()
            vp.SetData(ns.numpy_to_vtk(pts.astype(np.float64), deep=True))
            pd.SetPoints(vp)
            offsets = np.arange(0, 3 * len(ts) + 1, 3, dtype=np.int64)
            cells = vtk.vtkCellArray()
            cells.SetData(ns.numpy_to_vtkIdTypeArray(offsets, deep=True),
                          ns.numpy_to_vtkIdTypeArray(ts.astype(np.int64).ravel(), deep=True))
            pd.SetPolys(cells)
            normals = vtk.vtkPolyDataNormals()
            normals.SetInputData(pd)
            normals.SetFeatureAngle(35)
            mp = vtk.vtkPolyDataMapper()
            mp.SetInputConnection(normals.GetOutputPort())
            mp.ScalarVisibilityOff()
            mappers[key].append((mp, rgb))
    for key, m in placed:
        vm = vtk.vtkMatrix4x4()
        for i in range(4):
            for j in range(4):
                vm.SetElement(i, j, m[i, j])
        for mp, rgb in mappers[key]:
            a = vtk.vtkActor()
            a.SetMapper(mp)
            a.SetUserMatrix(vm)
            p = a.GetProperty()
            p.SetColor(*rgb)
            p.SetAmbient(0.18)
            p.SetDiffuse(0.85)
            p.SetSpecular(0.25)
            p.SetSpecularPower(30)
            ren.AddActor(a)
    vtk.vtkLightKit().AddLightsToRenderer(ren)
    return ren


def crop(path, margin=40):
    """Trim the background (a vertical gradient) around the model."""
    im = Image.open(path).convert('RGB')
    a = np.asarray(im).astype(int)
    ys, xs = np.where(np.abs(a - a[:, :1, :]).sum(2) > 30)
    if len(xs):
        im.crop((max(xs.min() - margin, 0), max(ys.min() - margin, 0),
                 min(xs.max() + margin, im.width), min(ys.max() + margin, im.height))).save(path)


def main():
    ap = argparse.ArgumentParser(description='Render a STEP assembly to PNGs offscreen')
    ap.add_argument('step')
    ap.add_argument('--out', help='output prefix (default: the STEP path without -with-pi5.step)')
    ap.add_argument('--width', type=int, default=2400)
    ap.add_argument('--height', type=int, default=1350)
    ap.add_argument('--focus', default='%g,%g,%g' % CLOSEUP_FOCUS,
                    help='close-up focus X,Y,Z in the STEP frame (default: the board 1-2 joint)')
    ap.add_argument('--dist', type=float, default=330, help='close-up camera distance, mm (default 330)')
    a = ap.parse_args()
    out = a.out or a.step.removesuffix('.step').removesuffix('-with-pi5')

    doc, st, ct = read(a.step)
    meshes, placed = collect(st, ct)
    print(f'{len(meshes)} parts meshed, {len(placed)} placed')
    ren = scene(meshes, placed)
    rw = vtk.vtkRenderWindow()
    rw.SetOffScreenRendering(1)
    rw.SetMultiSamples(8)
    rw.AddRenderer(ren)
    rw.SetSize(a.width, a.height)
    ren.ResetCamera()
    b = ren.ComputeVisiblePropBounds()
    centre = np.array([(b[0] + b[1]) / 2, (b[2] + b[3]) / 2, (b[4] + b[5]) / 2])

    def grab():
        rw.Render()
        g = vtk.vtkWindowToImageFilter()
        g.SetInput(rw)
        g.ReadFrontBufferOff()
        g.Update()
        return g

    def clipped(g):
        """True if the model touches the image border (background is a vertical gradient)."""
        img = g.GetOutput()
        w, h, _ = img.GetDimensions()
        a = ns.vtk_to_numpy(img.GetPointData().GetScalars()).reshape(h, w, -1)[:, :, :3].astype(int)
        fg = np.abs(a - a[:, :1, :]).sum(2) > 30
        return fg[:, :3].any() or fg[:, -3:].any() or fg[:3, :].any() or fg[-3:, :].any()

    def shot(name, focus, direction, up, angle, dist=None, zoom=None, trim=True):
        cam = ren.GetActiveCamera()
        d = np.array(direction, float)
        d /= np.linalg.norm(d)
        cam.SetFocalPoint(*focus)
        cam.SetPosition(*(np.array(focus) + d * (dist or 900)))
        cam.SetViewUp(*up)
        cam.SetViewAngle(angle)
        if zoom:
            ren.ResetCamera()
            cam.Zoom(zoom)
            ren.ResetCameraClippingRange()
            g = grab()
            while clipped(g) and zoom > 0.6:     # back off until the whole model is in frame
                cam.Zoom(0.95)
                zoom *= 0.95
                ren.ResetCameraClippingRange()
                g = grab()
        else:
            ren.ResetCameraClippingRange()
            g = grab()
        w = vtk.vtkPNGWriter()
        w.SetFileName(name)
        w.SetInputConnection(g.GetOutputPort())
        w.Write()
        if trim:
            crop(name)
        print('wrote', name, '%dx%d' % Image.open(name).size)

    shot(out + '-iso.png', centre, (-0.25, -1.0, 0.85), (0, 0, 1), 25, zoom=1.9)
    shot(out + '-top.png', centre, (0, 0, 1), (0, 1, 0), 25, zoom=1.45)
    shot(out + '-pi-closeup.png', [float(v) for v in a.focus.split(',')], (0.55, -1.0, 0.7), (0, 0, 1), 30,
         dist=a.dist, trim=False)


if __name__ == '__main__':
    main()
