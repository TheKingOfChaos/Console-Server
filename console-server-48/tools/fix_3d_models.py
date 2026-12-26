"""Point L2, L3, J1, U8 and U9 at 3D models that exist (as ../console-server-16/rev-D/tools/fix_3d_models.py does for the 16-port boards): tools/fix_3d_models.py

Only the models change, nothing that is manufactured.
"""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'console-server-16', 'rev-D', 'tools'))
from fix_3d_models import MODELS  # noqa: E402

PCB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'console-server-48.kicad_pcb')
b = pcbnew.LoadBoard(PCB)
for ref, (path, off, rot) in {**MODELS, 'L3': MODELS['L2']}.items():
    models = b.FindFootprintByReference(ref).Models()
    models.clear()
    m = pcbnew.FP_3DMODEL(); m.m_Filename = path; m.m_Offset = pcbnew.VECTOR3D(*off); m.m_Rotation = pcbnew.VECTOR3D(*rot)
    models.push_back(m)
    print(ref, path)
pcbnew.SaveBoard(PCB, b)
