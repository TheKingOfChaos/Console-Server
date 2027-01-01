# Console Server 16

16 RS-232 console ports on one board. One, two or three identical boards share one Raspberry Pi: up to 48 ports.
You reach the ports from a browser or with SSH.

![Three boards chained on one Raspberry Pi](docs/img/chain.svg)

## Overview

![System overview: devices, board, Raspberry Pi and network](docs/diagrams/system-overview.svg)

- The board turns RS-232 into USB. The Raspberry Pi opens all ports, logs them, and shares them over the network.
- An ATtiny on each board measures the supplies, sets up the USB chips and can restart them.
- 24 V feeds the first board. It feeds the Pi and the other boards.

## Status

| Part | State |
|---|---|
| Rev B | built, one board running with a Raspberry Pi 4. Has a known fault in the Pi's 5 V |
| Rev C1 and Rev D | ready to order. **Not built, not tested** |
| Firmware 0x07 | tested on a PC, not on a board yet |
| Pi software | tested on a PC and with Rev B on a Pi 4. Not tested on a Pi 5 |
| EMC, CE marking | not tested |

## Estimated cost

Without the Raspberry Pi.

<!-- cost -->
Estimate of 2027-01-01, in US dollars:

| USD for each board | Rev C1, 5 boards | Rev C1, 10 boards | Rev D, 5 boards | Rev D, 10 boards |
|---|--:|--:|--:|--:|
| Parts | 81 | 75 | 81 | 75 |
| Bare board | 13 | 8 | 13 | 8 |
| Assembly by JLCPCB | 36 | 21 | 37 | 22 |
| **Total for each board** | **about 130** | **about 105** | **about 130** | **about 105** |
| Whole order | about 650 | about 1040 | about 660 | about 1060 |
<!-- /cost -->

- **Included:** the board, all parts, and JLCPCB soldering all of them, also the through-hole parts. The FT4232H chips are about 54 USD of it.
- Rev B is not in the table, because it has a known fault.
- **Not included:** the Raspberry Pi, the 24 V supply, the box, shipping, customs and VAT, and the few spare parts JLCPCB adds.
- The parts are JLCPCB's prices on that day. The bare board and the assembly are calculated from JLCPCB's prices of December 2026. **Nobody has asked for a real quote yet**, so look at
  the price in JLCPCB's order page before you pay.
- JLCPCB makes at least 5 boards. To get the figures again with new prices: `python3 tools/board_cost.py --write` in the top folder.

## Quick start

1. Choose a board in [the table below](#which-board), and order it from its guide: [Rev C1](docs/rev-c1.md) or [Rev D](docs/rev-d.md).
2. [Build it and start it](docs/build.md), one section at a time.
3. [Install the software](../docs/pi-install.md) on the Pi.
4. Open `https://<hostname>.local/`, log in and open a port.

## Documentation

| Document | Contents |
|---|---|
| [User manual](docs/user-manual.md) | **daily use**: lights, a warning, restart, firmware update, replacing a board |
| [Build and first start](docs/build.md) | **a new board**: solder, first power, program, test, chain |
| [Rev C1](docs/rev-c1.md), [Rev D](docs/rev-d.md) | wiring and order files for each board |
| [Hardware reference](docs/hardware.md) | connectors, jumpers, LEDs, test points, board and serial number, size |
| [Reference](docs/reference.md) | how the board behaves in detail: limits, alert, reset, port names |
| [Firmware guide](docs/firmware.md) | what the ATtiny does, and how to program it |
| [Troubleshooting](docs/troubleshooting.md) | what to check when something does not work |
| [Parts map](docs/parts.md) | where every part is |
| [Development](docs/development.md) | folders, building the firmware, changing a board |
| [Diagrams](../docs/diagrams/README.md) | all drawings, and how to change them |
| [Guides for the Pi](../docs/README.md#the-raspberry-pi) | installation, users, network, backup |
| [Testing](../docs/testing.md) | what is tested, and what is not |

## Safety

- 24 V DC only, 20 to 26 V, from a supply that is safely separated from the mains (SELV or PELV).
- Never fit a jumper or plug in a board while the power is on.
- All ports share one ground, which is also the ground of the supply.
- Whoever reaches a console port can often reset the device behind it. See [Security](../SECURITY.md).

## Which board

| | Rev B | Rev C1 | Rev D |
|---|---|---|---|
| State | built, one board running | ready to order, **not built yet** | ready to order, **not built yet** |
| 24 V input (J10) | one supply | one supply | **two supplies**, either one runs the whole chain |
| Fuse and diode on the input | none for the chain | none for the chain | 5 A fuse and diode for each supply |
| 24 V current measurement | no | yes (U35) | yes (U35) |
| Shows a lost supply | no | no | yes: LEDs, web page and log |
| Program the ATtiny from the Pi | with added wires | yes | yes |
| Fan and I²C connectors | no | yes | yes |
| Known fault | Q1 does not switch on: the Pi's 5 V is too low | none known | none known |
| Board ID resistor R74 | none | 22 kΩ | 2.2 kΩ |
| Design files | [`rev-B/`](rev-B/) | [`rev-C1/`](rev-C1/) | [`rev-D/`](rev-D/) |

- **One 24 V supply:** take Rev C1.
- **Two 24 V supplies:** take Rev D as board 1. The other boards can be Rev B, C1 or D.
- Rev C was replaced by Rev C1 before any board was made. The two differ only in R74, the logo and the pin 1 marks.

## Folders

See [Development](docs/development.md#folders). Each revision opens on its own in KiCad 10: open `usb-console-server.kicad_pro` in its folder.
