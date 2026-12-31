"""Make the board from the finished Console Server 48 board. Run after design.py:  tools/run.sh design.py; python3 tools/build_pcb.py

../console-server-48/console-server-48.kicad_pcb is cut off at 265 mm. The serial chips C5 and C6 and ports 33-48 all lie to the right of
CUT, so they go with their copper. Everything else stays where it was, with the same names and the same routed copper.
The two right corner slots move to x 260 mm, just right of the last RJ45 block. A second USB-C socket, J27, goes on hub port 5,
which C6 leaves free. The print is made by tools/run.sh silkscreen.py.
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
from usb_sockets import Edit, cell, pair  # noqa: E402

mm, OUT = pcbnew.FromMM, os.path.join(ROOT, 'console-server-32.kicad_pcb')
OX = OY = 30.0
W, W48, CUT = 265.0, 390.0, 253.6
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
SECOND = {'J27', 'U52', 'U53', 'C321', 'C322', 'C323', 'C324', 'R91', 'R92'}     # the second socket, placed further down
root = '/' + design.root.uuid
for f in list(b.GetFootprints()):
    r = f.GetReference()
    if r not in want:
        assert X(f.GetPosition().x) > CUT or r == 'H9', r      # H9 would stand 25 mm from H4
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
assert set(want) - set(fps) == SECOND and set(fps) < set(want), set(fps) ^ set(want)
next(f for f in fps['R45'].GetFields() if f.GetName() == 'Note').SetText('one pull-up for all four CH348L')
fps['H3'].SetPosition(P(W - 5, 150)); fps['H4'].SetPosition(P(W - 5, 5))

# copper: the parts' own copper goes, the 7 mm grid of ground vias stays
def grid(t):
    x, y = X(t.GetPosition().x), X(t.GetPosition().y)
    return t.GetClass() == 'PCB_VIA' and abs((x - 3) % 7) < .01 and x < W - 2 and (x, y) == (round(x), round(y, 1))
rst = lambda x, y: x > 217.9 and y > 88                       # reset line behind its last chip, U4
near = lambda t, x, y, r: (t.GetPosition() - P(x, y)).EuclideanNorm() < mm(r)
for t in list(b.GetTracks()):
    n, xs = t.GetNetname(), (X(t.GetStart().x), X(t.GetEnd().x))
    if GONE.match(n) or (n == 'UART_RST_N' and rst(max(xs), X(t.GetStart().y))) or (max(xs) > CUT + 3 and not (n == 'GND' and grid(t))) \
            or (n == 'GND' and t.GetClass() == 'PCB_VIA' and (near(t, W - 5, 5, 4.2) or near(t, W - 5, 150, 4.2))):
        b.Delete(t)
have = [t.GetPosition() for t in b.GetTracks() if t.GetClass() == 'PCB_VIA']
gnd = b.FindNet('GND')
for t in b.GetTracks():
    if t.GetNetname() == ID[0]:
        t.SetNet(b.FindNet(ID[1]))
q = {p.GetNumber(): p.GetPosition() for p in fps['U41'].Pads()}
t = pcbnew.PCB_TRACK(b); t.SetStart(q['6']); t.SetEnd(q['7']); t.SetWidth(mm(.25)); t.SetLayer(pcbnew.F_Cu); t.SetNet(b.FindNet(ID[1])); b.Add(t)
box = [f.GetBoundingBox(False) for f in b.GetFootprints() if X(f.GetPosition().x) > 240 or f.GetReference() == 'J52']
for x in (231, 238, 255, 262):
    for y in [3 + 7 * k for k in range(22 if x > 250 else 2)]:   # 231 and 238: where H9 was
        p = P(x, y)
        if (x > W - 10 and not 9 < y < 145) or any((p - q).EuclideanNorm() < mm(3) for q in have) or any(q.GetInflated(mm(.6)).Contains(p) for q in box):
            continue
        v = pcbnew.PCB_VIA(b); v.SetPosition(p); v.SetWidth(mm(.5)); v.SetDrill(mm(.25)); v.SetNet(gnd); b.Add(v)

# the second USB-C socket: J26's cell 45.9 mm further along the edge, 5 V on B.Cu under J26 and J1, the pair round the memory U44 to hub port 5
SHIFT = 45.9
e = Edit(b); e.rename('U40')
hub33 = e.bd.net('+3V3_HUB')                                  # used on two sheets here, so its name has no sheet in it
for i in [p for f in b.GetFootprints() for p in f.Pads()] + list(b.GetTracks()) + list(b.Zones()):
    if i.GetNetname() == '/USB hub/+3V3_HUB':
        i.SetNet(hub33)
tp = fps['TP17']; old = tp.GetPosition()                      # the ground test point makes room
for t in list(b.GetTracks()):
    if t.GetNetname() == 'GND' and (t.GetStart() - old).EuclideanNorm() < mm(2):
        b.Delete(t)
tp.SetPosition(P(221.5, 14)); e.track('GND', pcbnew.F_Cu, .3, (221.5, 14), (221.5, 16)); e.via('GND', 221.5, 16)
cell(e, 2, SHIFT)
fps['R29'].Move(pcbnew.VECTOR2I(0, mm(.25)))                 # clear of U52
c = 160 + SHIFT
r, l = pair([(c, 16.1), (c, 16.25), (c + .45, 16.7), (213.9, 16.7), (214.5, 17.3), (214.5, 34.19), (214.0, 34.69), (198.6, 34.69), (196.5, 32.59), (196.5, 30.4)])
e.track('USB_S2_DP', pcbnew.F_Cu, .16, *r, (196.75, 29.44)); e.track('USB_S2_DM', pcbnew.F_Cu, .16, *l, (196.25, 29.44))
e.track('PI_5V', pcbnew.B_Cu, 1.5, (151.5, 5.1), (149.8 + SHIFT, 5.1))
e.area('PI_5V', 'P5V_USB2_B', pcbnew.B_Cu, [(149.0 + SHIFT, 4.35), (154.6 + SHIFT, 4.35), (154.6 + SHIFT, 8.7), (149.0 + SHIFT, 8.7)])
e.done()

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
o = b.GetBoardEdgesBoundingBox()
print(f'{pcbnew.ToMM(o.GetWidth()):.1f} x {pcbnew.ToMM(o.GetHeight()):.1f} mm (with the line), {len(b.GetFootprints())} parts, {len(b.GetTracks())} tracks and vias')
