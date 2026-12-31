# Console Server 48: design notes

Why the board is made as it is, and what was calculated. For people who change it. **Nothing has been built, so nothing here is measured on a board.**

Size, connectors and jumpers are in the [hardware reference](hardware.md), the scripts in [Development](development.md).

![From the jack to the user](diagrams/console-path.svg)

## Limits of the CH348L

- 8 data bits only (no 7-bit devices) and 1200 baud or faster. MAX3232E: up to 250 kbit/s.
- Its Linux driver is not part of the standard kernel. [`pi/ch348-driver.sh`](../../pi/ch348-driver.sh) builds it on the Pi, again for every new kernel.

## Port map

The clusters and jacks follow the order of the chip pins, so the traces do not cross. The Pi's port names must use this table.

| Cluster | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| Jacks | P01–P08 | P09–P16 | P17–P24 | P25–P32 | P33–P40 | P41–P48 |
| Hub port | 6 | 1 | 2 | 3 | 4 | 5 |

Hub port 7 goes to USB socket J26.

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

| USB pair | Up | C1 | C2 | C3 | C4 | C5 | C6 | J26 |
|---|---|---|---|---|---|---|---|---|
| Length, mm | 29 | 206 | 117 | 70 | 69 | 115 | 171 | 51 |
| D+ / D− difference, mm | 1.5 | 0.5 | 0 | 0 | 0 | 0 | 0 | 1.7 |

0.16 mm traces, 0.15 mm gap, for 90 Ω over In1 on JLC04161H-3313. Two pairs change layer: C1 with 10 mm on B.Cu under the upstream pair, and J26 with 15 mm
on B.Cu under the upstream pair and C1. The differences at J1 and J26 include the short links that join the two plug directions.

### Supply paths

Rev D's 5 V copper was not used here: until 2026-12-26 the Pi's current went through a single 0.15 mm trace there. This board has wide pours instead.
Only ground lies within 2.6 mm of the Pi's four standoff holes (H5 to H8), so a screw or standoff cannot short a supply or signal.
`tools/screw_check.py` checks it. `tools/screw_clearance.py` made that change on 2026-12-26.

Solved at full load with `tools/check_rails.sh`:

| Path | Current | Resistance | Loss |
|---|---|---|---|
| 5 V converter to Q1 | 5 A | 5.5 mΩ | 27 mV |
| Q1 to the Pi header | 5 A | 1.4 mΩ | 7 mV |
| 24 V input to J12, 20 V supply, with fans | 2.1 A | 5.5 mΩ | 12 mV |
| J12 to J11, the same | 2.0 A | 9.7 mΩ | 19 mV |
| J11 to the 5 V converter, 20 V supply | 1.5 A | 36 mΩ | 53 mV |
| J11 to the fan header J23 | 0.5 A | 50 mΩ | 25 mV |
| Q1 to USB socket J26's switch, at the switch's limit | 1.7 A | 23 mΩ | 39 mV |

**Heat**, calculated, above the air, still air, Pi at 5 A: D1 about 53 °C, D29 about 50 °C, U8 50 to 60 °C, hub U40 25 to 35 °C. D29 is the same
diode in parallel with D1 (`tools/d1_copper.py`, also 90 vias to the ground layers); with D1 alone it was 68 °C. The figures take 0.95 W in each diode (estimated); if
they share the current badly (1.3 W and 0.65 W) D1 reaches about 56 °C. Moving air takes off another 17 °C or so. `adom-fields` misses some vias in the 5 V pour and shows a neck
there that is not real; `tools/rail_path.py` and `tools/rail_solve.py` both show the vias carry the current.

![Power](diagrams/power-tree.svg)

## Power budget (calculated)

| 3.3 V load | Worst case |
|---|---|
| Hub, 7 ports high speed (datasheet maximum) | 460 mA |
| 6 × CH348L at 55 mA (datasheet maximum) | 330 mA |
| 24 × MAX3232E with all lines loaded (estimate) | 130 mA |
| LEDs and pull-ups (estimate) | 40 mA |
| **Total** | **about 1.0 A of 3.5 A** |

At 24 V: about 1.35 A with the Pi taking its full 5 A, plus up to 0.5 A for the fans. Fuse F2 is 3 A.

**5 V:** the converter gives 5 A for the Pi, the Pi's own USB devices and USB socket J26 together. The socket offers 0.5 A.

**Fans:** J23, J24 and J25 along the top edge, 2-pin JST XH, pin 1 GND, pin 2 +24 V, always on, no speed control. The 0.5 A is for all three
together, for example three 24 V fans of 0.16 A. At a 20 V supply the board alone takes about 1.6 A, and a 3 A fuse should carry no more than about 2.2 A
all the time with 40 °C air around it (75 %, and a little less for the heat). In 60 °C air, use a 24 V supply.

**F2** is a JFC1206-1300FS, 3 A fast, 63 V. Do not fit Littelfuse 0468003 instead: it is the 3 A version of the earlier 2 A fuse, but only rated for 32 V.
`tools/fan_feed.py` makes this change on the board, with wider 24 V tracks from F2 to Q2 and from J12 past J11 to the fans.
`tools/fan_headers.py` puts J24 and J25 on the board, and `tools/rear_input.py` moves them to their place beside J10.

**USB socket:** J26 has a TPS25821 (U50). It is the type-C controller and the 5 V switch in one: 5 V is only on when a device is plugged in, and a fault gets 1.6 to 1.84 A at most.
Its CHG pin is at GND, so the socket offers the USB default of 0.5 A. The 5 V is taken after Q1, and the switch is enabled by the 3.3 V: a Pi with its own supply cannot feed the socket while the board is off.
Shield, ESD chip and D+/D− copper are the same as at J1. D+ and D− of hub port 7 are swapped at the hub, and byte 0xFA of the hub memory puts that right.
`tools/usb_sockets.py` makes this change on the board.

**24 V input:** at the rear edge since 2026-12-31, so the wires come in at the back of the case with the plugs of the Pi. The fuses F2 to F4, the supply diodes, Q2, D3 and the
noise filter stand right behind it, so the 24 V without fuse or filter stays short and away from the two converters. `tools/rear_input.py` makes this change on the board.

## EMC check (calculated, not measured)

Calculated before USB socket J26 was added, and not repeated.

`adom-fields analyze --board console-server-48.kicad_pcb --spec aiflow/emc-spec.json --pitch 0.4 --with emc,esd --out DIR`, against CISPR 32 class B.
That spec makes the tool judge the 3.3 V converter; the 5 V figures come from a run with only the 5 V converter's nets.
Assumed: 8 ns switching edges, 2 m supply cable, 0.3 m USB cable, 3 m RJ45 cables.

| Check | Result |
|---|---|
| Noise into the 24 V cable | Pass with the input filter, 16 dB margin at full load (48 dB over the limit without it) |
| Radiated by the cables (RJ45, supply, USB) | **At risk**: from about 14 dB over to 6 dB under for the RJ45 cables. The model is an upper bound |
| Radiated by the 5 V converter itself | Pass, 29 dB margin |
| USB pairs | 98 Ω in this tool, 90 Ω by the JLC stackup; within USB's ±15 % |
| ESD | USB data has a protection chip; RJ45 lines rely on the MAX3232E's own protection |

### 24 V input filter

C301 and C302 (10 µF 50 V) on the cable side, L3 (10 µH, the same part as L2), then C46 and the converters. C2, C3 and C12 are now the same
10 µF 50 V part instead of 2.2 µF 100 V. It sits between the surge diode D3 and the current shunt R68. `tools/input_filter.py` puts it on the board, and `tools/rear_input.py` moves it to the new input.

| Check | Result | Script |
|---|---|---|
| Noise, full load | 16 dB under the limit; 6 dB if capacitors are 40 % and the coil 20 % lower | `tools/emc_conducted.py` |
| Stability with the converters | at least 26 dB, 19 dB with a worn-out C46 | `tools/filter_check.py` |
| Plugging in a live 26 V supply | 37 V at the 50 V capacitors, 29 V at the converters, F2 holds | `tools/filter_check.py` |
| Copper, Q2 to L3 | 0.7 mΩ, 2 mV at 2.1 A | `tools/check_rails.sh` |

C46 damps the filter with its own resistance: do not replace it with a low-ESR part. L3 loses about 0.2 W at full load.
The capacitors are taken as 5 µF each at 24 V. Common-mode noise is not in these figures; only a measurement shows it.

## Silkscreen

`tools/silkscreen.py IN OUT` prints both faces and can be run again. Top: references, port numbers, connector and pin names, lamps, test points,
pin 1 marks, logo, name, revision and a serial field (`TKOC-48-` and a white box). Bottom: pin names at every header and tables for power,
supply jumpers, RJ45 pins and headers. KiCad reports no silkscreen warnings. Six references have no room and are only on the assembly
drawing (F.Fab): C37, C38, C49, R13, R14, TP22. The 26 V limit at J10 is the working voltage of the surge diode D3 (SMAJ26A).

## 3D files and pictures

In `3d/`, made on 2026-12-31 with `tools/make_3d.sh`:

- `console-server-48.step.zip`: the board with its parts, for enclosure design. `console-server-48.glb`: the same for 3D viewers.
- `console-server-48-with-pi5.step.zip`: with a Raspberry Pi 5 on J2, 11 mm standoffs (199 MB unpacked), made with `tools/pi5_3d.py`. Its smallest parts are left out.
- Pictures: top, bottom, both at an angle, and two with the Pi.

Checked in the model: apart from J2 no board part touches the Pi, the smallest gap is 5.8 mm. The Pi's USB and Ethernet jacks stick out 23 mm past the top edge and
reach 3.6 mm below the underside of the board, so leave room there in an enclosure. The highest parts, the RJ45 blocks, are 25.25 mm above the board; their model is a simplified
box made from the datasheet drawing.
