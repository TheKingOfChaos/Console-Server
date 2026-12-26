# Console Server 48

48 RS-232 console ports on one board, with a Raspberry Pi. It is a separate product from the 16-port boards in the
folder above and shares no files with them.

**Status: schematic, firmware, placement and routing done. Nothing has been built or tested on hardware.**

![The routed board, without the ground pours](docs/routing.png)

(Picture from 2026-12-25, before the copper near the Pi's screws was changed.)

| | |
|---|---|
| Size | 390 × 155 mm, 4 layers. The Pi's plugs need about 23 mm more at the top edge |
| Ports | P01–P48, three 2×8 RJ45 blocks, RxD / TxD / GND, Cisco console pinout, shared ground |
| Serial | 6 × CH348L (8 ports each) → 24 × MAX3232E |
| USB | One USB-C cable to the Pi, USB2517I hub, 6 of 7 ports used |
| Power | Two 24 V inputs as on Rev D, 5 V for the Pi, 3.3 V, separate 3.3 V for the ATtiny |
| Chaining | None |

## Limits of the CH348L

- 8 data bits only (no 7-bit devices) and 1200 baud or faster. MAX3232E: up to 250 kbit/s.
- Its Linux driver is not part of the standard kernel. It has to be built on the Pi.

## Port map

The clusters and jacks follow the order of the chip pins, so the traces do not cross. The Pi's port names must use this table.

| Cluster | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| Jacks | P01–P08 | P09–P16 | P17–P24 | P25–P32 | P33–P40 | P41–P48 |
| Hub port | 6 | 1 | 2 | 3 | 4 | 5 |

| Jack in the cluster | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| CH348L UART | 5 | 6 | 1 | 7 | 2 | 0 | 3 | 4 |

## Routing

KiCad's rule check: 0 open connections, 0 clearance errors, 0 differences from the schematic.

| Layer | Use |
|---|---|
| F.Cu | Signals, the USB pairs, power pours, ground pour |
| In1 | Ground only |
| In2 | +3.3 V, one 3.3 V area per cluster and for the hub, a few traces |
| B.Cu | Wide 5 V and 24 V pours, a few signals, ground pour |

| USB pair | Up | C1 | C2 | C3 | C4 | C5 | C6 |
|---|---|---|---|---|---|---|---|
| Length, mm | 29 | 206 | 117 | 70 | 69 | 115 | 171 |
| D+ / D− difference, mm | 1.5 | 0.5 | 0 | 0 | 0 | 0 | 0 |

0.16 mm traces, 0.15 mm gap, for 90 Ω over In1 on JLC04161H-3313. Only C1 changes layer: 10 mm on B.Cu under the upstream pair.
The upstream difference includes the short links that join the two plug directions at J1.

### Supply paths

Rev D's 5 V copper was not used here: until 2026-12-26 the Pi's current went through a single 0.15 mm trace there. This board has wide pours instead.
Only ground lies within 2.6 mm of the Pi's four standoff holes (H5 to H8), so a screw or standoff cannot short a supply or signal.
`tools/screw_check.py` checks it. `tools/screw_clearance.py` made that change on 2026-12-26.

Solved at full load with `tools/check_rails.sh`:

| Path | Current | Resistance | Loss |
|---|---|---|---|
| 5 V converter to Q1 | 5 A | 5.3 mΩ | 27 mV |
| Q1 to the Pi header | 5 A | 1.4 mΩ | 7 mV |
| 24 V input to J12 | 1.35 A | 6.5 mΩ | 9 mV |
| J12 to J11 | 1.25 A | 27 mΩ | 34 mV |
| J11 to the 5 V converter | 1.25 A | 36 mΩ | 44 mV |

**Heat**, worst case in still air with estimated part losses: D1 about 70 to 85 °C above the air, U8 50 to 60 °C, hub U40 25 to 35 °C.
D1 needs airflow or more copper if the Pi really draws 5 A. `adom-fields` misses some vias in the 5 V pour and shows a neck
there that is not real; `tools/rail_path.py` and `tools/rail_solve.py` both show the vias carry the current.

## Power budget (calculated)

| 3.3 V load | Worst case |
|---|---|
| Hub, 7 ports high speed (datasheet maximum) | 460 mA |
| 6 × CH348L at 55 mA (datasheet maximum) | 330 mA |
| 24 × MAX3232E with all lines loaded (estimate) | 130 mA |
| LEDs and pull-ups (estimate) | 40 mA |
| **Total** | **about 1.0 A of 3.5 A** |

At 24 V: about 1.35 A with the Pi taking its full 5 A, plus up to 0.3 A for a fan. Fuse F2 is 2 A.

## Firmware

[`firmware/housekeeping/`](firmware/housekeeping/), version 0x01, from the 16-port firmware 0x07 with the same registers.
Differences: the USB2517I settings, always I²C address 0x30, register 0x33 = 48, and it recognises its own board (ID1 and ID0
both high). On another board it does not write the hub memory. The PC tests pass and it compiles for the ATtiny3216; it has not run on hardware.

## Before ordering

1. **Test a CH348 module on the Pi** with the driver: all 8 ports, unplug and replug, a reboot, a kernel update.
2. Tidy the silkscreen: about 320 warnings, mostly text over pads or other text.
3. Decide on cooling for D1, EMC check, then the JLCPCB order files.
4. Add CH348L support to the Pi software: port names, `hk-status`, web pages.

## Rebuild

```
python3 tools/verify_netlist.py   # writes the schematic and compares every net
tools/erc.sh                      # electrical rules check
python3 tools/build_pcb.py        # places the board. OVERWRITES the .kicad_pcb, so not after routing has started
tools/render.sh out.png           # picture of the board
tools/route_all.sh                # places and routes from the start, about 12 minutes. OVERWRITES the .kicad_pcb
tools/drc.sh console-server-48.kicad_pcb; python3 tools/open_nets.py; python3 tools/pairs.py   # board checks
python3 tools/bom.py 10           # parts list with today's stock and prices, for 10 boards
```
