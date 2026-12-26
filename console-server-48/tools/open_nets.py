"""Open connections per net (exact, unlike the DRC report, which stops at 499): tools/open_nets.py [board]"""
import collections, os, sys
import pcbnew
HERE = os.path.dirname(os.path.abspath(__file__))
def opens(path):
    b = pcbnew.LoadBoard(path)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.BuildConnectivity(); con = b.GetConnectivity()
    out = {}
    pads = collections.defaultdict(list)
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetCode() > 0 and p.GetNumber():
                pads[p.GetNetname()].append((f.GetReference() + '.' + p.GetNumber(), p))
    for n, ps in pads.items():
        seen, groups = set(), []
        for name, p in ps:
            if p.m_Uuid.AsString() in seen:
                continue
            todo, grp = [p], []
            done = {p.m_Uuid.AsString()}
            while todo:
                q = todo.pop()
                for c in con.GetConnectedItems(q):
                    u = c.m_Uuid.AsString()
                    if u not in done:
                        done.add(u); todo.append(c)
            grp = [m for m, r in ps if r.m_Uuid.AsString() in done]
            seen |= done; groups.append(grp)
        if len(groups) > 1:
            out[n] = groups
    return out, b.GetConnectivity().GetUnconnectedCount(True)
if __name__ == '__main__':
    o, n = opens(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '../console-server-48.kicad_pcb'))
    tot = sum(len(g) - 1 for g in o.values())
    print(tot, 'open connections by pad groups on', len(o), 'nets; KiCad says', n)
    pre = sys.argv[2].split(',') if len(sys.argv) > 2 else ['']
    for k, g in sorted(o.items()):
        if any(k.startswith(p) for p in pre):
            print(' ', k, ' | '.join(','.join(x[:5]) + ('..' if len(x) > 5 else '') for x in sorted(g, key=len)[:7]))
