# Power Switch 32: design notes

Why the board is made as it is. For people who change it, or who must judge its safety. **Nothing has been built or tested by a test house.**

## Two Power Switch 16 on one board

The routed layout of [Power Switch 16](../../power-16/docs/design.md) is placed twice, side by side. So the 230 V part keeps the distances that were measured there, and the firmware is the same program. What is new:

| | |
|---|---|
| Depth | 155 mm instead of 150: 5 mm more between the fuses and the relays |
| The seam | PE of both halves is one piece of copper from the outputs to J8 and J9 |
| Joined | I²C, 24 V and GND run along the edge below J8 and J9, 8 mm from their 230 V pins. I²C on the bottom, 24 V and GND on the top. |
| JP3 | joined, so the right half is 0x35 |
| Screws | one hole between J8 and J9 instead of two at the edge, where the tracks are now |

48 outputs did not fit: 48 cables with glands do not go into a 1U box.

## One output

![One output, from the breaker to the device](../../power-16/docs/diagrams/output-path.svg)

## Distances

Measured from the copper with `tools/measure.py` on 2026-12-31, on both sides of the board and through it:

| Between | Distance | Rule in `power-32.kicad_dru` |
|---|---|---|
| 230 V and the control side | 8.0 mm | 8 mm |
| the same, at the pins of the current sensors T1 to T4 | 5.0 mm | 5 mm |
| L, N and PE | at least 3 mm | 3 mm |
| the same, at the pins of the output terminals | at least 2.5 mm | 2.5 mm |
| input A and B, input C and D (can be different phases) | 5.0 mm | 3 mm, measured separately |
| input B and C, at the seam | 11.6 mm | 3 mm, measured separately |
| **PE and the control side** | **2.0 mm** | 2 mm |

- **PE and the control side** are 4 mm apart on Power Switch 16. Here it is 2 mm below J8 and J9, to make room for the joined tracks. Neither of the two is live. Whoever approves the box should know it.
- PE of J9 goes to the seam through about 3 mm wide copper on both sides of the board. The PE strips at the outer edges are 2.3 mm.
- These are the design targets. They have not been checked by a test house. The sensors are tested to 3.2 kV by their maker, the relays to 4 kV.

The relay is the weak point: test one with the largest switch before ordering.

## 3D files and pictures

In `3d/`, made with `tools/make_3d.sh`:

- `power-32.step.zip`: the board with its parts, for designing a box. `power-32.glb`: the same for 3D viewers.
- Pictures: [from above](../3d/power-32-top.png), [below](../3d/power-32-bottom.png), and both at an angle ([1](../3d/power-32-iso.png), [2](../3d/power-32-bottom-iso.png)).

The relays, fuse holders, current sensors and 230 V terminals are simple blocks with the outside sizes from the makers' drawings.
