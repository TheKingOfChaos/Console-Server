"""Make the board from the finished Console Server 48 board. Run after design.py:  tools/run.sh design.py; python3 tools/build_pcb.py

../console-server-48/console-server-48.kicad_pcb is cut off at 310 mm. The serial chips C5 and C6 and ports 33-48 all lie to the right of
CUT, so they go with their copper. Everything else stays where it was, with the same names and the same routed copper.
The two right corner slots move to x 305 mm: the four corners are those of Power Switch 32. The print is made by tools/run.sh silkscreen.py.
"""
import os
import re
import shutil
import sys
import tempfile

os.environ['CONSOLE_PORTS'] = '32'
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
P48 = os.path.join(os.path.dirname(ROOT), 'console-server-48')
sys.path.insert(0, os.path.join(P48, 'tools'))
import pcbnew  # noqa: E402
import design  # noqa: E402

mm, OUT = pcbnew.FromMM, os.path.join(ROOT, 'console-server-32.kicad_pcb')
OX = OY = 30.0
W, W48, CUT = 310.0, 390.0, 253.6
X = lambda v: pcbnew.ToMM(v) - OX
P = lambda x, y: pcbnew.VECTOR2I(mm(x + OX), mm(y + OY))
GONE = re.compile(r'/?(C5|C6)/|/?USB_C[56]_D|/?P(3[3-9]|4\d)_|/?Ports 33-48/')

src = os.path.join(P48, 'console-server-48.kicad_pcb')
blocks = re.split(r'(?=\n\t\()', open(src).read())            # without the print; grouped items cannot be deleted through pcbnew
printed = lambda k: (k.startswith('\n\t(gr_') and '.SilkS"' in k) or k.startswith('\n\t(group "SILK48"') or (k.startswith('\n\t(footprint ') and '"Reference" "LOGO1"' in k)
with tempfile.TemporaryDirectory() as d:
    t = os.path.join(d, 'console-server-32.kicad_pcb')
    open(t, 'w').write(''.join(k for k in blocks if not printed(k)) + (')\n' if printed(blocks[-1]) else ''))
    for e in ('.kicad_pro', '.kicad_dru'):
        shutil.copy(os.path.join(ROOT, 'console-server-32' + e), d)
    b = pcbnew.LoadBoard(t)

ID = '/Housekeeping MCU/ID0', '/Housekeeping MCU/ID1'         # joined at U41: tells the firmware that this is the 32-port board

# parts
want = {}
design.build()
for f, sh in design.P.sheets.items():
    for i, path in enumerate(design.P.instance_paths[f]):
        for ps in sh.symbols:
            if not ps.refs[path].startswith('#'):
                want[ps.refs[path]] = path + '/' + ps.uuid
root = '/' + design.root.uuid
for f in list(b.GetFootprints()):
    r = f.GetReference()
    if r not in want:
        assert X(f.GetPosition().x) > CUT, r
        b.Delete(f)
        continue
    if f.GetPath().AsString().count('/') == 1:                # parts of the top sheet
        f.SetPath(pcbnew.KIID_PATH(want[r][len(root):])); f.SetSheetfile('console-server-32.kicad_sch')
    for p in f.Pads():
        if p.GetNetname() == ID[0]:
            p.SetNet(b.FindNet(ID[1]))
        if GONE.match(p.GetNetname()):
            assert r == 'U40', r
            n = p.GetNumber(); name = {'8': 'USBDN4_DM{slash}PRT_DIS_M4', '9': 'USBDN4_DP{slash}PRT_DIS_P4', '11': 'USBDN5_DM{slash}PRT_DIS_M5', '12': 'USBDN5_DP{slash}PRT_DIS_P5'}[n]
            net = pcbnew.NETINFO_ITEM(b, f'unconnected-(U40-{name}-Pad{n})'); b.Add(net); p.SetNet(net)
fps = {f.GetReference(): f for f in b.GetFootprints()}
assert set(fps) == set(want), set(fps) ^ set(want)
next(f for f in fps['R45'].GetFields() if f.GetName() == 'Note').SetText('one pull-up for all four CH348L')
fps['H3'].SetPosition(P(305, 150)); fps['H4'].SetPosition(P(305, 5))

# copper: the parts' own copper goes, the 7 mm grid of ground vias stays
def grid(t):
    x, y = X(t.GetPosition().x), X(t.GetPosition().y)
    return t.GetClass() == 'PCB_VIA' and abs((x - 3) % 7) < .01 and x < W - 2 and (x, y) == (round(x), round(y, 1))
rst = lambda x, y: x > 217.9 and y > 88                       # reset line behind its last chip, U4
near = lambda t, x, y, r: (t.GetPosition() - P(x, y)).EuclideanNorm() < mm(r)
for t in list(b.GetTracks()):
    n, xs = t.GetNetname(), (X(t.GetStart().x), X(t.GetEnd().x))
    if GONE.match(n) or (n == 'UART_RST_N' and rst(max(xs), X(t.GetStart().y))) or (max(xs) > CUT + 3 and not (n == 'GND' and grid(t))) \
            or (n == 'GND' and t.GetClass() == 'PCB_VIA' and (near(t, 305, 5, 4.2) or near(t, 305, 150, 4.2))):
        b.Delete(t)
have = [t.GetPosition() for t in b.GetTracks() if t.GetClass() == 'PCB_VIA']
gnd = b.FindNet('GND')
for t in b.GetTracks():
    if t.GetNetname() == ID[0]:
        t.SetNet(b.FindNet(ID[1]))
q = {p.GetNumber(): p.GetPosition() for p in fps['U41'].Pads()}
t = pcbnew.PCB_TRACK(b); t.SetStart(q['6']); t.SetEnd(q['7']); t.SetWidth(mm(.25)); t.SetLayer(pcbnew.F_Cu); t.SetNet(b.FindNet(ID[1])); b.Add(t)
box = [f.GetBoundingBox(False) for f in b.GetFootprints() if X(f.GetPosition().x) > 240 or f.GetReference() == 'J52']
for x in [255 + 7 * k for k in range(8)] + [307]:
    for y in [3 + 7 * k for k in range(22)]:
        p = P(x, y)
        if (x == 307 and y < 10) or (x > 300 and y > 145) or (x > 300 and y < 9) or any((p - q).EuclideanNorm() < mm(3) for q in have) or any(q.GetInflated(mm(.6)).Contains(p) for q in box):
            continue
        v = pcbnew.PCB_VIA(b); v.SetPosition(p); v.SetWidth(mm(.5)); v.SetDrill(mm(.25)); v.SetNet(gnd); b.Add(v)

# areas and outline
for z in list(b.Zones()):
    if GONE.match(z.GetNetname()):
        b.Delete(z)
        continue
    z.UnFill(); o = z.Outline()
    for i in range(o.TotalVertices()):
        v = o.CVertex(i)
        if X(v.x) > W:
            assert abs(X(v.x) - (W48 - .6)) < .01, z.GetZoneName()
            o.SetVertex(i, pcbnew.VECTOR2I(mm(W - .6 + OX), v.y))
for g in b.GetDrawings():
    if g.GetLayer() == pcbnew.Edge_Cuts:
        a, z = X(g.GetStart().x), X(g.GetEnd().x)
        if min(a, z) > W48 - 3:
            g.Move(pcbnew.VECTOR2I(mm(W - W48), 0))
        elif max(a, z) > W48 - 3:
            (g.SetEnd if z > a else g.SetStart)(pcbnew.VECTOR2I(mm(W - 2 + OX), g.GetStart().y))
    else:
        assert X(g.GetBoundingBox().GetRight()) < W, g
b.SetFileName(OUT); pcbnew.SaveBoard(OUT, b)
b = pcbnew.LoadBoard(OUT); pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(OUT, b)
e = b.GetBoardEdgesBoundingBox()
print(f'{pcbnew.ToMM(e.GetWidth()):.1f} x {pcbnew.ToMM(e.GetHeight()):.1f} mm (with the line), {len(b.GetFootprints())} parts, {len(b.GetTracks())} tracks and vias')
