# Power Switch 32

An add-on for the console server: **32 switched 230 V outputs**, 300 W each, controlled over I²C. It is two [Power Switch 16](../power-16/README.md) circuits on one board.

**DANGER: 230 V.** The board must be in a closed, earthed metal box. A qualified electrician must check it before it is connected. An output that is off is
**not** safe to touch: only L is switched.

![Board from above](3d/power-32-top.png)

[From below](3d/power-32-bottom.png) · [at an angle](3d/power-32-iso.png)

## Overview

![System overview: 230 V side, control side and console server](docs/diagrams/system-overview.svg)

| | |
|---|---|
| Size | 310 × 155 mm; the output terminals stand 19.2 mm above the board; 2 layers, 2 oz (70 µm) copper |
| 230 V in | J7 (A) feeds outputs 1–8, J8 (B) 9–16, J9 (C) 17–24, J10 (D) 25–32. 16 A each, screw terminals, each on its own 16 A breaker |
| 230 V out | J11–J26 along the opposite edge, two-level screw terminals, two outputs each: L on the upper level, N on the lower, an earth screw beside them |
| Each output | relay HF46F-G (10 A, start-up class TV-3), then a fuse T3.15A H 250 V (5 × 20 mm, ceramic, in a holder with cover) |
| Current | measured on the four inputs only, about 0 to 23 A |
| Control | I²C on J1, for both halves. On the Pi it is one board with outputs 1 to 32. Electrically separated from the console server. |
| Supply | 24 V DC on J3, for both halves, about 0.4 A with all outputs on |

## Status

**Nothing has been ordered, built or tested on hardware.**

| Part | State |
|---|---|
| Board | drawn and routed. KiCad's checks show 0 errors and 0 warnings. The [230 V distances](docs/design.md#distances) are measured in the drawing |
| Order files | ready for JLCPCB, also in the [Rev A release](https://github.com/TheKingOfChaos/Console-Server/releases/tag/power-switch-32-rev-A) |
| Firmware, Power page and `power-switch` | made for this board, tested against a simulated board |
| The relay with real equipment | **not tested.** It is the weak point: [test one first](docs/ordering.md#before-you-order) |
| The 1U box Adam Hall 87407V | **not tried**, and its inside is [not measured](docs/wiring.md#the-1u-rack-box-adam-hall-87407v) |
| Electrical safety, CE marking | no test house has checked it |

## Estimated cost

Without the Raspberry Pi.

<!-- cost -->
Estimate of 2027-01-01, in US dollars:

| USD for each board | Order of 5 boards | Order of 10 boards |
|---|--:|--:|
| Parts | 57 | 55 |
| Bare board | 16 | 12 |
| Assembly by JLCPCB | 15 | 11 |
| **Total for each board** | **about 85** | **about 80** |
| Whole order | about 440 | about 780 |
<!-- /cost -->

- **Included:** the board, all parts, and JLCPCB soldering all of them, also the through-hole parts. The board has 2 oz copper. The 32 fuses are included.
- **Not included:** the Raspberry Pi, the 24 V supply, the earthed metal box, 230 V cables and sockets, breakers, the electrician, shipping, customs and VAT, and the few spare parts JLCPCB adds.
- The parts are JLCPCB's prices on that day. The bare board and the assembly are calculated from JLCPCB's prices of December 2026. **Nobody has asked for a real quote yet**, so look at
  the price in JLCPCB's order page before you pay.
- JLCPCB makes at least 5 boards. To get the figures again with new prices: `python3 tools/board_cost.py --write` in the top folder.

## Quick start

1. Test one relay with your largest switch and measure your box, then [order the board](docs/ordering.md). Choose **2 oz** copper.
2. [Build it and test it](docs/build.md) with 24 V only.
3. Let an electrician [connect 230 V](docs/wiring.md), in the closed box.
4. Open the [Power page](../docs/pi-user-guide.md#power) and give the outputs names.

## Documentation

| Document | Contents |
|---|---|
| [User manual](docs/user-manual.md) | **daily use**: switching, lights, a warning, a fuse |
| [Ordering](docs/ordering.md) | what to test first, and the files for JLCPCB |
| [Build and first start](docs/build.md) | **a new board**: solder, measure, program, test, 230 V |
| [Wiring and box](docs/wiring.md) | **for the electrician**: 230 V, 24 V, address, the 1U box |
| [Reference](docs/reference.md) | the two halves, and what is different from Power Switch 16 |
| [Firmware](../power-16/firmware/README.md) | shared with Power Switch 16: registers, and how to program the ATtiny |
| [Troubleshooting](docs/troubleshooting.md) | what to check when something does not work |
| [Parts list](docs/parts.md), [board map](docs/img/board-map.svg), [schematic](docs/schematic.pdf) | every part, and the circuit |
| [Design notes](docs/design.md) | distances, how the halves are joined, 3D files |
| [Development](docs/development.md) | folders, scripts, changing the board |
| [Diagrams](../docs/diagrams/README.md) | all drawings, and how to change them |
| [Settings on the Pi](../docs/pi-admin-guide.md#power-switch-16-and-32) | names, delay, limit, after a power cut |
| [Testing](../docs/testing.md) | what is tested, and what is not |

## Safety

- Everything that has to do with 230 V is work for a qualified electrician.
- Disconnect **all four** inputs before the box is opened. They can be on different phases.
- Every input needs its own 16 A breaker.
- Only for network equipment. No motors, heaters or battery chargers.
- Never fit a larger or another kind of fuse than T3.15A **H** 250 V, ceramic.
- Do not use it where somebody can be hurt if an output stays on: a relay can weld together.
