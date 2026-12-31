"""USB pair report: length per layer, vias, mismatch and how much of the run is coupled: tools/pairs.py [board]"""
import math, os, sys
import pcbnew
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from product import PCB, CLUSTERS
b = pcbnew.LoadBoard(sys.argv[1] if len(sys.argv) > 1 else PCB)
PAIRS = [('/USB hub/USB_UP_DP', '/USB hub/USB_UP_DM')] + [(f'USB_C{i}_DP', f'USB_C{i}_DM') for i in range(1, CLUSTERS + 1)] + [(f'USB_S{i}_DP', f'USB_S{i}_DM') for i in ((1,) if CLUSTERS == 6 else (1, 2))]
def segs(n):
    return [t for t in b.GetTracks() if t.GetNetname() == n]
def dist(p, s):
    (x, y), (ax, ay), (bx, by) = p, s[0], s[1]
    d = (bx - ax) ** 2 + (by - ay) ** 2
    k = 0 if not d else max(0, min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / d))
    return math.hypot(x - ax - k * (bx - ax), y - ay - k * (by - ay))
xy = lambda v: (v.x / 1e6, v.y / 1e6)
for pr in PAIRS:
    line, T, L = [], {}, {}
    for n in pr:
        ts = segs(n); T[n] = [(xy(t.GetStart()), xy(t.GetEnd()), t.GetLayerName(), t.GetWidth() / 1e6) for t in ts if t.GetClass() != 'PCB_VIA']
        per = {}
        for s in T[n]:
            per[s[2]] = per.get(s[2], 0) + math.dist(s[0], s[1])
        L[n] = sum(per.values())
        line.append(f"{n[-2:]} " + ' '.join(f'{k} {v:.1f}' for k, v in sorted(per.items())) + f" vias {sum(t.GetClass() == 'PCB_VIA' for t in ts)}")
    a, c = pr; tot = ok = 0
    for s in T[a]:
        k = max(1, int(math.dist(s[0], s[1]) / 0.25))
        for i in range(k):
            p = tuple(s[0][j] + (s[1][j] - s[0][j]) * (i + .5) / k for j in (0, 1))
            g = min([dist(p, q) for q in T[c] if q[2] == s[2]] or [99])
            tot += 1; ok += 0.28 < g < 0.36
    print(f"{a[-9:-3]:7} {' | '.join(line)} | mismatch {abs(L[a] - L[c]):.2f} mm | coupled {100 * ok // max(tot, 1)} % | widths {sorted({s[3] for n in pr for s in T[n]})}")
