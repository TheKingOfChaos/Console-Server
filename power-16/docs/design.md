# Power Switch 16: design notes

Why the board is made as it is. For people who change it, or who must judge its safety. **Nothing has been built or tested by a test house.**

![One output, from the breaker to the device](diagrams/output-path.svg)

## Distances

| Between | Distance | Rule in `power-16.kicad_dru` |
|---|---|---|
| 230 V and the control side | at least 8.0 mm | 8 mm |
| the same, at the pins of the current sensors T1 and T2 | 5.0 mm | 5 mm |
| L, N and PE | at least 3 mm | 3 mm |
| the same, at the pins of the output terminals | at least 2.5 mm | 2.5 mm |
| input A and input B (can be different phases) | 5.0 mm | 3 mm, measured separately |

These are the design targets. They have not been checked by a test house. The sensors are tested to 3.2 kV by their maker, the relays to 4 kV.

The relay is the weak point: test one with the largest switch before ordering many. The earlier 400 × 112.5 mm version with a 120 A relay is in `old-400mm/`.

## Notes for the firmware

- Shift registers: QH of each chip drives its first output, QA its last. U4 = outputs 1–8, U5 = 9–16, U4 is first in the chain. This keeps the tracks from crossing.
- `OE_N` is pulled up: all relays stay off until the firmware has cleared the registers.

## 3D files and pictures

In `3d/`, made on 2026-12-26 with `tools/make_3d.sh`:

- `power-16.step.zip`: the board with its parts, for designing a box. `power-16.glb`: the same for 3D viewers.
- Pictures: [from above](../3d/power-16-top.png), [below](../3d/power-16-bottom.png), and both at an angle ([1](../3d/power-16-iso.png), [2](../3d/power-16-bottom-iso.png)).

The relays, fuse holders, current sensors and 230 V terminals are simple blocks with the outside sizes from the makers' drawings (`tools/models.py`). The see-through
blocks are the clear covers of the fuse holders and input terminals.
