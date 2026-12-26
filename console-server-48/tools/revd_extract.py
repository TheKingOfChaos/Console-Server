"""Read part positions of the Rev D board into tools/revd_layout.json (positions relative to the board corner)."""
import json, os
import pcbnew
HERE = os.path.dirname(os.path.abspath(__file__))
REN = {'FTDI_RST_N': 'UART_RST_N', 'SPARE1': 'DBG_TXD', 'SPARE2': 'DBG_RXD'}
b = pcbnew.LoadBoard(os.path.join(HERE, '../../console-server-16/rev-D/usb-console-server.kicad_pcb'))
to, out = pcbnew.ToMM, []
for f in b.GetFootprints():
    p = f.GetPosition()
    nets = {}
    for q in f.Pads():
        n = q.GetNetname()
        if n:
            nets[q.GetNumber()] = '/'.join(REN.get(s, s) for s in n.split('/'))
    val = REN.get(f.GetValue(), f.GetValue())
    out.append(dict(ref=f.GetReference(), value=val, x=round(to(p.x) - 30, 4), y=round(to(p.y) - 30, 4), rot=f.GetOrientationDegrees(), nets=nets))
json.dump({'source': 'Rev D, usb-console-server.kicad_pcb', 'parts': out}, open(os.path.join(HERE, 'revd_layout.json'), 'w'), indent=0)
print(len(out), 'parts')
