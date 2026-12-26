# Power Switch 16

An add-on for the console server: **16 switched 230 V outputs**, 300 W each, controlled over I²C.

**DANGER: 230 V.** The board must be in a closed, earthed metal box. A qualified electrician must check it before it is connected. An output that is off is
**not** safe to touch: only L is switched.

> **Status 2026-12-26: the board is drawn and fully routed, and KiCad's checks show 0 errors and 0 warnings. The [firmware](firmware/README.md) is written and tested on a PC only. The [Power page](../docs/pi-user-guide.md#power) of the web interface is tested against a simulated board. Nothing is ordered or built.**

![Board from above](docs/board-top.png)

[From below](docs/board-bottom.png) · [with the copper of both sides](docs/layout.png)

| | |
|---|---|
| Size | 155 × 150 mm, the same outline and corner holes as Rev C1 / Rev D turned a quarter; the output terminals stand 19.2 mm above the board; 2 layers, 2 oz (70 µm) copper |
| 230 V in | J7 (input A) feeds outputs 1–8, J8 (input B) feeds 9–16. 16 A each, screw terminals, each on its own 16 A breaker |
| 230 V out | J11–J18 along the opposite edge, two-level screw terminals, two outputs each: L on the upper level, N on the lower, an earth screw beside them |
| Each output | relay HF46F-G (10 A, start-up class TV-3), then a fuse T3.15A H 250 V (5 × 20 mm, ceramic, in a holder with cover) |
| Current | measured on the two inputs only, about 0 to 23 A |
| Control | I²C, address 0x34 to 0x37. Electrically separated from the console server. |
| Supply | 24 V DC on J3, about 0.2 A with all outputs on |

## Linking boards

- **I²C:** J20 or J21 of the console server → J1. J2 → J1 of the next board. The pins are the same on all of them: GND, 3.3 V, SCL, SDA.
- **24 V:** J4 → J3 of the next board.
- **Address:** join JP1 on the second board. With JP1 and JP2 there can be four boards.
- **230 V is not linked.** Every board needs its own two inputs.
- Keep the I²C cables short, under about 1 m in all. The length has not been tested.

## How it behaves

- Outputs turn on one at a time, with a delay that can be set. After a power cut, linked boards wait for each other.
- After a power cut, the outputs that were on come back one by one. Can be set to stay off, or to turn all on.
- They stay as they are while the Pi or the console server restarts. They drop out while the ATtiny itself gets new firmware.
- Nothing more is turned on at an input that measures 14 A or more (can be set).
- When an output turns on, the current of its input should rise. The Power page and `tools/pwr.py` show by how much. Devices under about 10 W may be too small to see.

## Distances

| Between | Distance | Rule in `power-16.kicad_dru` |
|---|---|---|
| 230 V and the control side | at least 8.0 mm | 8 mm |
| the same, at the pins of the current sensors T1 and T2 | 5.0 mm | 5 mm |
| L, N and PE | at least 3 mm | 3 mm |
| the same, at the pins of the output terminals | at least 2.5 mm | 2.5 mm |
| input A and input B (can be different phases) | 5.0 mm | 3 mm, measured separately |

These are my design targets. They have not been checked by a test house. The sensors are tested to 3.2 kV by their maker, the relays to 4 kV.

The relay is the weak point: test one with the largest switch before ordering many. The earlier 400 × 112.5 mm version with a 120 A relay is in `old-400mm/`.

## Notes for the firmware

- Shift registers: QH of each chip drives its first output, QA its last. U4 = outputs 1–8, U5 = 9–16, U4 is first in the chain. This keeps the tracks from crossing.
- `OE_N` is pulled up: all relays stay off until the firmware has cleared the registers.

## Files

```
python3 tools/design.py       # schematic
python3 tools/footprints.py   # footprints from the makers' drawings
python3 tools/build_pcb.py    # places the parts, draws the 230 V copper and the coil tracks (rewrites the board!)
python3 tools/route.py        # routes the rest of the control side, pours the ground copper
python3 tools/silkscreen.py   # printed text, last step
python3 tools/measure.py      # measures the 230 V distances from the copper itself
tools/erc.sh                  # electrical check
tools/drc.sh power-16.kicad_pcb
```
