"""Does a supply reach its load without thin traces? tools/rail_path.py board net from.pad to.pad
Leaves out every trace narrower than each width in turn and tells whether the two pads are still joined.
Every separate piece of a pour counts on its own (KiCad's own list treats a cut pour as one item)."""
import os, sys
import pcbnew

def pieces(b, net):
    """(name, layers, shape per layer) for every pad, via, trace and pour piece on the net; the pours as filled now"""
    out = []; cu = [l for l in b.GetEnabledLayers().CuStack()]
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() == net:
                ls = [l for l in cu if p.IsOnLayer(l)]
                out.append((f'{f.GetReference()}.{p.GetNumber()}', 99, {l: p.GetEffectiveShape(l) for l in ls}))
    for t in b.GetTracks():
        if t.GetNetname() == net:
            v = t.GetClass() == 'PCB_VIA'
            out.append(('via' if v else 'trace', 99 if v else t.GetWidth() / 1e6, {l: t.GetEffectiveShape(l) for l in (cu if v else [t.GetLayer()])}))
    for z in b.Zones():
        if z.GetNetname() == net:
            l = z.GetFirstLayer(); s = z.GetFilledPolysList(l)
            out += [('pour ' + z.GetZoneName(), 99, {l: s.UnitSet(i)}) for i in range(s.OutlineCount())]
    return out

def joined(items, a, z, w):
    items = [i for i in items if i[1] >= w - 1e-6]
    todo = [i for i, x in enumerate(items) if x[0] == a]; seen = set(todo); goal = {i for i, x in enumerate(items) if x[0] == z}
    assert todo and goal, 'pad not on this net'
    def touch(p, q):
        for l in p[2].keys() & q[2].keys():
            s, r = p[2][l], q[2][l]
            if isinstance(s, pcbnew.SHAPE_POLY_SET) and isinstance(r, pcbnew.SHAPE_POLY_SET):
                continue
            if isinstance(r, pcbnew.SHAPE_POLY_SET):
                s, r = r, s
            if s.Collide(r, 1000):
                return True
        return False
    while todo:
        p = items[todo.pop()]
        for i, q in enumerate(items):
            if i not in seen and touch(p, q):
                seen.add(i); todo.append(i)
    return bool(goal & seen)

if __name__ == '__main__':
    f, net, a, z = sys.argv[1:5]
    b = pcbnew.LoadBoard(f); 'POURS_FILLED' in os.environ or pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    it = pieces(b, net)
    print('/'.join(f.split('/')[-2:]), net, a, '->', z, {w: joined(it, a, z, w) for w in (0.1, 0.2, 0.3, 0.5, 0.8, 1.2)})
