# Power Switch 16

An add-on for the console server: **16 switched 230 V outputs**, 300 W each, controlled over I²C.

**DANGER: 230 V.** The board must be in a closed, earthed metal box. A qualified electrician must check it before it is connected. An output that is off is
**not** safe to touch: only L is switched.

> **Status 2026-12-26: schematic and layout proposal. The control side is not routed. No firmware, no Pi software, nothing ordered or built.**

![Layout](docs/layout.png)

| | |
|---|---|
| Size | 400 × 112.5 mm, 2 layers, 2 oz (70 µm) copper |
| 230 V in | J7 (input A) feeds outputs 1–8, J8 (input B) feeds 9–16. 16 A each, screw terminals, each on its own 16 A breaker |
| 230 V out | J11–J26 along the opposite edge, screw terminals L, N, PE |
| Each output | fuse T3.15A H 250 V (5 × 20 mm, ceramic, in a holder with cover), then a relay for 120 A start-up current |
| Current | measured on the two inputs only, about 0 to 23 A |
| Control | I²C, address 0x34 to 0x37. Electrically separated from the console server. |
| Supply | 24 V DC on J3, about 0.3 A with all outputs on |

## Linking boards

- **I²C:** J20 or J21 of the console server → J1. J2 → J1 of the next board. The pins are the same on all of them: GND, 3.3 V, SCL, SDA.
- **24 V:** J4 → J3 of the next board.
- **Address:** join JP1 on the second board. With JP1 and JP2 there can be four boards.
- **230 V is not linked.** Every board needs its own two inputs.
- Keep the I²C cables short, under about 1 m in all. The length has not been tested.

## How it is to behave (firmware not written)

- Outputs turn on one at a time, with a delay that can be set. Linked boards wait for each other.
- After a power cut, the outputs that were on come back one by one.
- They stay as they are while the Pi or the console server restarts. They drop out while the ATtiny itself gets new firmware.
- When an output turns on, the current of its input should rise. If not, the Pi can warn. Devices under about 10 W may be too small to see.

## Distances

| Between | Distance | Rule in `power-16.kicad_dru` |
|---|---|---|
| 230 V and the control side | at least 8.5 mm | 8 mm |
| the same, at the pins of the current sensors T1 and T2 | 5.1 mm | 5 mm |
| L, N and PE | at least 3 mm | 3 mm |
| the two contacts of a relay | 2.6 mm, set by the relay | 2.5 mm |

These are my design targets. They have not been checked by a test house. The sensors are tested to 3.2 kV by their maker, the relays to 5 kV.

## Files

```
python3 tools/design.py       # schematic
python3 tools/footprints.py   # footprints from the makers' drawings
python3 tools/build_pcb.py    # places the parts and draws the 230 V copper (rewrites the board!)
tools/erc.sh                  # electrical check
tools/drc.sh power-16.kicad_pcb
```
