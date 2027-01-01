# Console Server 32

32 RS-232 console ports on one board, with a Raspberry Pi. You reach the ports from a browser or with SSH.

It is [Console Server 48](../console-server-48/README.md) without ports 33 to 48, on a shorter board. [Power Switch 32](../power-32/README.md) has 32 switched outputs to go with
the 32 ports. The two boards do not fit beside each other in a 19 inch box, so each needs its own.

![The board with a Raspberry Pi 5](3d/console-server-32-with-pi5-iso.png)

## Overview

![System overview: devices, board, Raspberry Pi and network](docs/diagrams/system-overview.svg)

| | |
|---|---|
| Size | 265 × 155 mm, 4 layers. 45 mm shorter than Power Switch 32, so the two right corner holes are not at the same places. The Pi's plugs need about 23 mm more at the top edge |
| Ports | P01–P32, two 2×8 RJ45 blocks, RxD / TxD / GND, Cisco console pinout, shared ground |
| Serial | 4 × CH348L (8 ports each) → 16 × MAX3232E |
| USB | One USB-C cable to the Pi, USB2517I hub. **Two free USB-C sockets** for your own devices, 5 V 0.5 A each |
| Power | Two 24 V inputs as on Rev D, 5 V for the Pi, 3.3 V, separate 3.3 V for the ATtiny |
| Chaining | None |
| Limits | 8 data bits only, 1200 baud or faster. The driver is not part of the standard Linux kernel ([more](../console-server-48/docs/design.md#limits-of-the-ch348l)) |

## Status

**Nothing has been built or tested on hardware.**

| Part | State |
|---|---|
| Board | drawn and routed. KiCad's checks show 0 errors |
| Order files | ready for JLCPCB, also in the [Rev A release](https://github.com/TheKingOfChaos/Console-Server/releases/tag/console-server-32-rev-A) |
| Firmware 0x03 | the same file as for Console Server 48. Tested on a PC |
| Pi software | tested on a PC. The CH348L driver has not been tried on a Pi |
| Noise (EMC) | not calculated for this board. For Console Server 48 the long RJ45 cables are [at risk](../console-server-48/docs/design.md#emc-check-calculated-not-measured) |

## Estimated cost

Without the Raspberry Pi.

<!-- cost -->
Estimate of 2027-01-01, in US dollars:

| USD for each board | Order of 5 boards | Order of 10 boards |
|---|--:|--:|
| Parts | 67 | 61 |
| Bare board | 15 | 11 |
| Assembly by JLCPCB | 41 | 26 |
| **Total for each board** | **about 125** | **about 100** |
| Whole order | about 620 | about 980 |
<!-- /cost -->

- **Included:** the board, all parts, and JLCPCB soldering all of them, also the through-hole parts. That needs the full set of files from the [release](https://github.com/TheKingOfChaos/Console-Server/releases/tag/console-server-32-rev-A). The jumper caps are included.
- **Not included:** the Raspberry Pi, the 24 V supply, the box, cables, shipping, customs and VAT, and the few spare parts JLCPCB adds.
- The parts are JLCPCB's prices on that day. The bare board and the assembly are calculated from JLCPCB's prices of December 2026. **Nobody has asked for a real quote yet**, so look at
  the price in JLCPCB's order page before you pay.
- JLCPCB makes at least 5 boards. To get the figures again with new prices: `python3 tools/board_cost.py --write` in the top folder.

## Quick start

1. [Test a CH348 module on a Pi](docs/ordering.md#before-ordering). This can save an order that does not work.
2. [Order the board](docs/ordering.md).
3. [Build it and start it](docs/build.md), one section at a time.
4. [Install the software](../docs/pi-install.md) with the board connected and switched on.
5. Open `https://<hostname>.local/`, log in and open a port.

## Documentation

| Document | Contents |
|---|---|
| [User manual](docs/user-manual.md) | **daily use**: lights, a warning, restart, updates, replacing the board |
| [Ordering](docs/ordering.md) | what to test first, and the files for JLCPCB |
| [Build and first start](docs/build.md) | **a new board**: solder, first power, program, test |
| [Hardware reference](docs/hardware.md) | wiring, connectors, jumpers, LEDs, test points, size |
| [Reference](docs/reference.md) | how the board behaves in detail: limits, alert, reset, port names |
| [Firmware](../console-server-48/firmware/housekeeping/README.md) | shared with Console Server 48: registers, and how to program the ATtiny |
| [Troubleshooting](docs/troubleshooting.md) | what to check when something does not work |
| [Parts list](docs/parts.md), [schematic](docs/schematic.pdf) | every part, and the circuit |
| [Design notes](docs/design.md) | what is different from Console Server 48, port map, power, 3D files |
| [Development](docs/development.md) | folders, building the firmware, changing the board |
| [Diagrams](../docs/diagrams/README.md) | all drawings, and how to change them |
| [Guides for the Pi](../docs/README.md#the-raspberry-pi) | installation, users, network, backup |
| [Testing](../docs/testing.md) | what is tested, and what is not |

## Safety

- 24 V DC only, 20 to 26 V, from a supply that is safely separated from the mains (SELV or PELV).
- Never fit a jumper while the power is on.
- All ports share one ground, which is also the ground of the supply.
- Do not connect other console boards to the same Pi: their port names would clash.
- Whoever reaches a console port can often reset the device behind it. See [Security](../SECURITY.md).
