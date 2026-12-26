# Power Switch 16

An add-on for the console server: **16 switched 230 V outputs**, 300 W each, controlled over I²C.

**DANGER: 230 V.** The board must be in a closed, earthed metal box. A qualified electrician must check it before it is connected. An output that is off is
**not** safe to touch: only L is switched.

> **Status 2026-12-26: the board is drawn and fully routed, and KiCad's checks show 0 errors and 0 warnings. The [firmware](firmware/README.md) is written and tested on a PC only. The [Power page](../docs/pi-user-guide.md#power) of the web interface is tested against a simulated board. The [order files](#ordering-from-jlcpcb) and the [build guide](docs/build.md) are ready. Nothing is ordered or built.**

![Board from above](docs/board-top.png)

**[Documentation](docs/README.md)**: [wiring and box](docs/wiring.md) · [build and first start](docs/build.md) · [troubleshooting](docs/troubleshooting.md) · [schematic](docs/schematic.pdf)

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

## Ordering from JLCPCB

**First test one relay with your largest switch:** turn it on and off about 50 times, then check that it still turns off. The relay is the weak point.

| File in `jlcpcb/` | Use |
|---|---|
| `power-16_gerbers.zip` | upload: the board |
| `power-16_bom_jlc.csv`, `power-16_cpl_jlc.csv` | upload for assembly: 69 small parts on the top side |
| `power-16_hand_solder.csv` | 50 through-hole parts and 16 fuses to buy and solder yourself |
| `power-16_placement_check.csv` | compare with JLCPCB's preview before you pay |

Choose:

| Setting | Value |
|---|---|
| Layers, thickness | 2, 1.6 mm, FR-4 |
| **Outer copper weight** | **2 oz. Not the default 1 oz: the 230 V copper is made for 2 oz.** |
| Assembly | top side only |
| Everything else | the default |

- **Check the preview:** pin 1, + and cathode of every part in the check list. The rotations come from public tables and have not been tried in an order.
- **ATtiny3216 (C1340355):** only 52 in stock at JLCPCB on 2026-12-26. All other parts have more than 1000.
- **Fuses:** T3.15A H 250 V, 5 × 20 mm, **ceramic and slow**, for example Littelfuse 02153.15MXP. Do not use fast (F) or glass (L) fuses.
- The parts cost about 35 USD for one board (prices for small numbers), without board, assembly, fuses, shipping and tax.
- The ATtiny comes empty: [program it](firmware/README.md#programming) before 230 V is connected.

The board keeps to JLCPCB's limits for 2 oz copper: tracks and gaps at least 0.2 mm (limit 0.16), ring around holes at least 0.26 mm (limit 0.254).

## 3D files and pictures

In `3d/`, made on 2026-12-26 with `tools/make_3d.sh`:

- `power-16.step.zip`: the board with its parts, for designing a box. `power-16.glb`: the same for 3D viewers.
- Pictures: [from above](3d/power-16-top.png), [below](3d/power-16-bottom.png), and both at an angle ([1](3d/power-16-iso.png), [2](3d/power-16-bottom-iso.png)).

The relays, fuse holders, current sensors and 230 V terminals are simple blocks with the outside sizes from the makers' drawings (`tools/models.py`). The see-through
blocks are the clear covers of the fuse holders and input terminals.

## Files

```
python3 tools/design.py       # schematic
python3 tools/footprints.py   # footprints from the makers' drawings
python3 tools/build_pcb.py    # places the parts, draws the 230 V copper and the coil tracks (rewrites the board!)
python3 tools/route.py        # routes the rest of the control side (4 to 8 minutes), pours the ground copper
python3 tools/silkscreen.py   # printed text, last step
python3 tools/measure.py      # measures the 230 V distances from the copper itself
python3 tools/jlc_export.py   # JLCPCB order files; stops if the board is not possible with 2 oz copper
python3 tools/models.py       # simple 3D models of the 230 V parts
tools/make_3d.sh              # 3D files and pictures
python3 tools/docs.py         # maps, parts list and schematic PDF in docs/
python3 tools/bom.py 10       # parts list with today's stock and prices, for 10 boards
tools/erc.sh                  # electrical check
tools/drc.sh power-16.kicad_pcb
```
