"""Simple 3D models of the five parts KiCad has none of: python3 tools/models.py

Blocks with the outside sizes from the makers' drawings (mm), good enough to design a box around the board. Writes lib/power16.3dshapes/*.step
and puts them on the board. Only the models on the board change, nothing that is manufactured.
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'lib', 'power16.3dshapes')
BLACK, GREEN, METAL, BEIGE, CLEAR, BLUE, WHITE = (.12, .12, .13), (.12, .45, .2), (.75, .75, .77), (.8, .7, .5), (.82, .88, .92), (.1, .16, .3), (.93, .92, .88)


def pin(x, y, w, d, below):
    return METAL, (x - w / 2, y - d / 2, -below, x + w / 2, y + d / 2, .2)


# colour, (x0, y0, z0, x1, y1, z1) in the footprint's own axes: y down as on the board, z up from the board
PARTS = {
    'Relay_HF46F-G': [(BLUE, (-1.05, -5.85, 0, 19.45, 1.15, 15.3))] + [pin(x, y, .8, .4, 3.4) for x, y in ((0, 0), (0, -4.7), (11.5, 0), (18.5, 0))],
    'KF127A-5.08-2x3P': [(GREEN, (-2.54, -4.6, 0, 12.7, 4.2, 19.2)), (GREEN, (-5.08, -14.4, 0, 10.16, -4.6, 10.1))]
    + [(BLACK, (5.08 * i - 1.4, -4.65, 11.6, 5.08 * i + 1.4, -4.55, 15.2)) for i in range(3)] + [(BLACK, (5.08 * i - 3.94, -14.45, 2, 5.08 * i - 1.14, -14.35, 5.6)) for i in range(3)]
    + [(METAL, (5.08 * i - 1.5, -1.5, 19.15, 5.08 * i + 1.5, 1.5, 19.25)) for i in range(3)] + [(METAL, (5.08 * i - 4.04, -10.5, 10.05, 5.08 * i - 1.04, -7.5, 10.15)) for i in range(3)]
    + [pin(5.08 * i, 0, .9, .5, 4) for i in range(3)] + [pin(5.08 * i - 2.54, -10.16, .9, .5, 4) for i in range(3)],
    'HB9500M-9.5-3P': [(BLACK, (-5.5, -3.95, 0, 24.5, 12.05, 7)), (BLACK, (-5.5, -3.95, 7, 24.5, -1.95, 13)), (CLEAR, (-5.4, -2.2, 13, 24.4, 11.5, 16.8))]
    + [(BLACK, (x, -1.95, 7, x + 1.5, 11, 13)) for x in (-5.5, 4, 13.5, 23)] + [(METAL, (9.5 * i - 3.4, 1, 7, 9.5 * i + 3.4, 8.5, 10)) for i in range(3)] + [pin(9.5 * i, 0, 1.5, .7, 5.3) for i in range(3)],
    'Fuseholder_PTF-15_5x20': [(BEIGE, (.2, -4.5, 0, 22.4, 4.5, 5.5)), (METAL, (0, -3, 5.5, 5.5, 3, 12.5)), (METAL, (17.1, -3, 5.5, 22.6, 3, 12.5)), (WHITE, (5.5, -2.5, 6.5, 17.1, 2.5, 11.5)), (CLEAR, (-2, -4.5, 5.6, 24.6, 4.5, 15.2))] + [pin(x, 0, .4, 1.2, 5.5) for x in (0, 22.6)],
    'CT_ZHTM104B': [(BLACK, (-8.5, -17.9, 0, 8.5, 2.4, 10)), (METAL, (-2, -17.7, 10, 2, -6.75, 11.5))]
    + [pin(x, 0, .8, .8, 4) for x in (6.4, -6.4)] + [pin(0, y, 4, 1.5, 4) for y in (-7.5, -16.95)],
}


def step(name, boxes):
    L = []

    def a(s):
        L.append(s); return f'#{len(L)}'
    pt = lambda p: a("CARTESIAN_POINT('',(%s))" % ','.join(f'{float(v):.4f}' for v in p))
    dr = lambda p: a("DIRECTION('',(%s))" % ','.join(f'{float(v):.1f}' for v in p))
    ax = lambda p, z, x: a(f"AXIS2_PLACEMENT_3D('',{pt(p)},{dr(z)},{dr(x)})")
    app = a("APPLICATION_CONTEXT('core data for automotive mechanical design processes')")
    a(f"APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,{app})")
    ctx = a(f"PRODUCT_CONTEXT('',{app},'mechanical')"); prod = a(f"PRODUCT('{name}','{name}','',({ctx}))"); a(f"PRODUCT_RELATED_PRODUCT_CATEGORY('part',$,({prod}))")
    form = a(f"PRODUCT_DEFINITION_FORMATION('','',{prod})"); pc = a(f"PRODUCT_DEFINITION_CONTEXT('part definition',{app},'design')")
    shape = a(f"PRODUCT_DEFINITION_SHAPE('','',{a(f'PRODUCT_DEFINITION({chr(39)*2},{chr(39)*2},{form},{pc})')})")
    mm, rad, sr = a('(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.))'), a('(NAMED_UNIT(*)PLANE_ANGLE_UNIT()SI_UNIT($,.RADIAN.))'), a('(NAMED_UNIT(*)SI_UNIT($,.STERADIAN.)SOLID_ANGLE_UNIT())')
    unc = a(f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-04),{mm},'distance_accuracy_value','')")
    geo = a(f"(GEOMETRIC_REPRESENTATION_CONTEXT(3)GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT(({unc}))GLOBAL_UNIT_ASSIGNED_CONTEXT(({mm},{rad},{sr}))REPRESENTATION_CONTEXT('',''))")
    solids, styles = [], []
    for colour, (x0, y0, z0, x1, y1, z1) in boxes:
        y0, y1 = -y1, -y0                                   # models have y up
        P = [(x, y, z) for z in (z0, z1) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        V, edges = [a(f"VERTEX_POINT('',{pt(p)})") for p in P], {}

        def edge(i, j):
            k = (min(i, j), max(i, j))
            if k not in edges:
                d = [P[k[1]][n] - P[k[0]][n] for n in range(3)]; s = sum(abs(v) for v in d)
                line = a(f"LINE('',{pt(P[k[0]])},{a(f'VECTOR({chr(39)*2},{dr([v / s for v in d])},1.)')})")
                edges[k] = a(f"EDGE_CURVE('',{V[k[0]]},{V[k[1]]},{line},.T.)")
            return a(f"ORIENTED_EDGE('',*,*,{edges[k]},{'.T.' if i < j else '.F.'})")
        faces = []
        for c, n, x in (((0, 3, 2, 1), (0, 0, -1), (1, 0, 0)), ((4, 5, 6, 7), (0, 0, 1), (1, 0, 0)), ((0, 1, 5, 4), (0, -1, 0), (1, 0, 0)), ((1, 2, 6, 5), (1, 0, 0), (0, 1, 0)),
                        ((2, 3, 7, 6), (0, 1, 0), (1, 0, 0)), ((3, 0, 4, 7), (-1, 0, 0), (0, 1, 0))):
            loop = a("EDGE_LOOP('',(%s))" % ','.join([edge(i, j) for i, j in zip(c, c[1:] + c[:1])]))
            faces.append(a(f"ADVANCED_FACE('',({a(f'FACE_OUTER_BOUND({chr(39)*2},{loop},.T.)')}),{a(f'PLANE({chr(39)*2},{ax(P[c[0]], n, x)})')},.T.)"))
        s = a(f"MANIFOLD_SOLID_BREP('',{a('CLOSED_SHELL({0},({1}))'.format(chr(39) * 2, ','.join(faces)))})"); solids.append(s)
        rgb = a(f"COLOUR_RGB('',{colour[0]:.3f},{colour[1]:.3f},{colour[2]:.3f})")
        fill = a(f"FILL_AREA_STYLE('',({a(f'FILL_AREA_STYLE_COLOUR({chr(39)*2},{rgb})')}))")
        look = [a(f'SURFACE_STYLE_FILL_AREA({fill})')]
        if colour is CLEAR:                                 # the covers: see-through
            look.append(a(f"SURFACE_STYLE_RENDERING_WITH_PROPERTIES($,{rgb},({a('SURFACE_STYLE_TRANSPARENT(0.75)')}))"))
        side = a(f"SURFACE_SIDE_STYLE('',({','.join(look)}))")
        styles.append(a(f"STYLED_ITEM('',({a(f'PRESENTATION_STYLE_ASSIGNMENT(({a(f'SURFACE_STYLE_USAGE(.BOTH.,{side})')}))')}),{s})"))
    a(f"SHAPE_DEFINITION_REPRESENTATION({shape},{a('ADVANCED_BREP_SHAPE_REPRESENTATION({0},({1}),{2})'.format(chr(39) * 2, ','.join([ax((0, 0, 0), (0, 0, 1), (1, 0, 0))] + solids), geo))})")
    a("MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',(%s),%s)" % (','.join(styles), geo))
    head = f"ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('simplified, sizes from the maker''s drawing'),'2;1');\nFILE_NAME('{name}.step','2026-12-26T00:00:00',(''),(''),'models.py','','');\nFILE_SCHEMA(('AUTOMOTIVE_DESIGN {{ 1 0 10303 214 1 1 1 1 }}'));\nENDSEC;\nDATA;\n"
    open(os.path.join(OUT, name + '.step'), 'w').write(head + '\n'.join(f'#{i}={s};' for i, s in enumerate(L, 1)) + '\nENDSEC;\nEND-ISO-10303-21;\n')


if __name__ == '__main__':
    import pcbnew
    os.makedirs(OUT, exist_ok=True)
    for n, boxes in PARTS.items():
        step(n, boxes)
    path = os.path.join(ROOT, 'power-16.kicad_pcb'); b = pcbnew.LoadBoard(path); k = 0
    for f in b.GetFootprints():
        n = f.GetFPID().GetUniStringLibItemName()
        if n in PARTS:
            f.Models().clear(); m = pcbnew.FP_3DMODEL(); m.m_Filename = '${KIPRJMOD}/lib/power16.3dshapes/' + n + '.step'; f.Models().push_back(m); k += 1
    pcbnew.SaveBoard(path, b); print(len(PARTS), 'models,', k, 'parts on the board')
