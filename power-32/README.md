# Power Switch 32

An add-on for the console servers: **32 switched 230 V outputs**, 300 W each, controlled over I²C. It is made of two [Power Switch 16](../power-16/README.md)
circuits on one board, for a 1U rack box.

**DANGER: 230 V.** The board must be in a closed, earthed metal box. A qualified electrician must check it before it is connected. An output that is off is
**not** safe to touch: only L is switched.

![Board from above](3d/power-32-top.png)

## Status: layout proposal

**Nothing has been ordered, built or tested on hardware.** The [order files](docs/ordering.md) are ready. There are no guides for this board yet.

| Part | State |
|---|---|
| Board | drawn and routed. KiCad's checks show 0 errors and 0 warnings |
| 230 V distances | the same as on Power Switch 16, measured in the drawing with `tools/measure.py`. PE to the control side is 2 mm (4 mm there), where I²C and 24 V pass J8 and J9 |
| Firmware and Power page | those of Power Switch 16. The Pi sees two boards, 0x34 and 0x35. Not tried with this board |
| Box | the inside of the Adam Hall 87407V has not been measured |

## Overview

| | |
|---|---|
| Size | 310 × 155 mm, 2 layers, 2 oz (70 µm) copper. The screw holes do not match [Console Server 48](../console-server-48/README.md) |
| 230 V in | J7 (A), J8 (B), J9 (C), J10 (D): 16 A each, 8 outputs each, each on its own 16 A breaker |
| 230 V out | J11–J26 along the opposite edge, two outputs each |
| Circuit 1 | outputs 1–16, inputs A and B, address 0x34 |
| Circuit 2 | outputs 17–32, inputs C and D, address 0x35 (JP3 is joined on the board) |
| Between the circuits | I²C, 24 V, GND and PE are joined on the board. No cables: connect the Pi's I²C to J1 and 24 V to J3. J2, J4 and J31–J34 are on the same lines |
| Supply | 24 V DC on J3, about 0.4 A with all outputs on |
| Screws | nine M3 holes. The two in the middle at the output edge are only 10 mm apart: one screw is enough there |

## Changing the board

The layout is made from the finished Power Switch 16 board, so change that one first.

```
python3 tools/design.py       # schematic
python3 tools/build_pcb.py    # the board, from ../power-16/power-16.kicad_pcb (rewrites the board!)
tools/erc.sh                  # electrical check
tools/drc.sh power-32.kicad_pcb
python3 tools/measure.py      # the 230 V distances, from the copper itself
tools/make_3d.sh              # 3D files and pictures
python3 tools/jlc_export.py   # JLCPCB order files
python3 tools/bom.py 10       # parts, stock and prices for 10 boards
```
