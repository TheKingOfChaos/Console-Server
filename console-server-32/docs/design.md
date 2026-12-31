# Console Server 32: design notes

Why the board is made as it is. For people who change it. **Nothing has been built, so nothing here is measured on a board.**

The board is [Console Server 48](../../console-server-48/README.md) cut off at 265 mm. Its [design notes](../../console-server-48/docs/design.md) are valid here too: the limits
of the CH348L, the supply paths, heat, the 24 V input filter and the noise check. This page has only what is different.

![From the jack to the user](diagrams/console-path.svg)

## What is different from Console Server 48

| | Console Server 48 | Console Server 32 |
|---|---|---|
| Size | 390 × 155 mm | 265 × 155 mm |
| Ports, RJ45 blocks | 48, three | 32, two |
| Serial chips | six CH348L, 24 MAX3232E | four CH348L, 16 MAX3232E |
| Corner slots on the right | 385 mm from the left | 260 mm, close beside the last RJ45 block |
| Slot H9 at the rear edge | yes | no: it would be 25 mm from the corner slot H4 |
| Hub port 4 | C5 | nothing connected |
| Hub port 5 | C6 | second USB-C socket, J27 |
| ID pins of the ATtiny (U41, pins 6 and 7) | separate, each with its own pull-up | joined by a track |
| Name in the hub, model register | Console Server 48, 48 | Console Server 32, 32 |

- Everything else is at the same place, with the same traces. A part has the **same name on both boards**. So some numbers are missing here, for example R51 and U5.
- C5, C6 and J53 were all to the right of the cut. The area there is empty now, about 55 mm wide, with ground on all outer layers and vias every 7 mm.
- The RJ45 blocks keep their place, so they are not in the middle of the front edge: they reach from 18 to 253 mm.
- **How the firmware knows the board:** at the start it pulls ID1 low for a moment. If ID0 follows, the pins are joined and it is a Console Server 32. On the 16-port boards one of the pins
  is always low, and the firmware does not do this there.
- **J27** is a copy of [J26](../../console-server-48/docs/design.md#power-budget-calculated), 45.9 mm further along the rear edge. Its 5 V runs on B.Cu under J26 and J1. Its D+ and D− are not swapped at the hub, so byte 0xFA of the hub
  memory is 0xDE here and 0xFE on the 48. The test point TP17 and the resistor R29 moved a little to make room.
- **The empty hub port 4 stays on.** When a port is disabled, the hub gives the ports behind it new numbers (its data sheet, DS00001598). The Pi's port names use those numbers.

## Port map

The Pi's port names must use this table.

| Cluster | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| Jacks | P01–P08 | P09–P16 | P17–P24 | P25–P32 |
| Hub port | 6 | 1 | 2 | 3 |

Hub port 7 goes to USB socket J26, port 5 to J27. The Pi gives nothing on those two ports a console name.

| Jack in the cluster | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| CH348L UART | 5 | 6 | 1 | 7 | 2 | 0 | 3 | 4 |

## Checks

KiCad's rule check: 0 open connections, 0 clearance errors, 0 differences from the schematic. It has 4 warnings, all of them also on Console Server 48: vias that
connect to only one layer. The supply paths were solved again for this board and give the same resistance as on Console Server 48.
From Q1 to the switch of J27 it is 41 mΩ: 69 mV at the switch's limit of 1.7 A.

**Not calculated again:** heat and noise. The converters, the input filter and their copper are the same, and the load is a little lower.

| USB pair | Up | C1 | C2 | C3 | C4 | J26 | J27 |
|---|---|---|---|---|---|---|---|
| Length, mm | 29 | 206 | 117 | 70 | 69 | 51 | 59 |
| D+ / D− difference, mm | 1.5 | 0.5 | 0 | 0 | 0 | 1.7 | 0 |

## Power budget (calculated)

![Power](diagrams/power-tree.svg)

| 3.3 V load | Worst case |
|---|---|
| Hub (datasheet maximum, 7 ports) | 460 mA |
| 4 × CH348L at 55 mA (datasheet maximum) | 220 mA |
| 16 × MAX3232E with all lines loaded (estimate) | 90 mA |
| LEDs and pull-ups (estimate) | 30 mA |
| **Total** | **about 0.8 A of 3.5 A** |

**5 V:** the converter gives 5 A for the Pi, the Pi's own USB devices and both sockets together. Each socket offers 0.5 A.

At 24 V: about 1.3 A with the Pi taking its full 5 A, plus up to 0.5 A for the fans. Fuse F2 is 3 A.

## 3D files and pictures

In `3d/`, made on 2026-12-31 with `tools/run.sh make_3d.sh`:

- `console-server-32.step.zip`: the board with its parts, for enclosure design. `console-server-32.glb`: the same for 3D viewers.
- `console-server-32-with-pi5.step.zip`: with a Raspberry Pi 5 on J2 and 11 mm standoffs (186 MB unpacked). Its smallest parts are left out.
- Pictures: top, bottom, both at an angle, and two with the Pi.
