# Console Server 32: hardware reference

[Map](#board-map) · [24 V](#24-v-wiring) · [Console ports](#console-ports) · [Connectors](#connectors) · [USB sockets](#usb-sockets) · [Supply jumpers](#supply-jumpers) · [Solder jumpers](#solder-jumpers) ·
[LEDs](#leds) · [Test points](#test-points) · [Addresses](#bus-addresses) · [Serial number](#serial-number) · [Size](#size-and-mounting)

## Board map

![Connectors, supply jumpers, main chips and fuses](img/board-map.svg)

The console data goes over USB: J1 → hub U40 → four CH348L chips (U1–U4) with 8 ports each → MAX3232E → RJ45. The ATtiny (U41) measures the voltages
and resets the USB chips. The console ports work without it once the hub has its settings.

## 24 V wiring

J10 is at the rear edge, between the fan headers J23 and J24. The wires go in from behind.

| J10 screw, from left to right **seen from behind** | Wire |
|---|---|
| 1 (A+) | plus of supply A |
| 2 (GND) | minus of **both** supplies |
| 3 (B+) | plus of supply B |

The names are also printed beside the screws.

- **20 to 26 V DC.** Above 26 V the surge diode D3 can start to conduct.
- With one supply, use A+ and GND.
- Each supply must be able to run everything alone: about 1.9 A at 24 V with a Pi at full load and 0.5 A of fans. Take 24 V, 3 A or more.
- Use two isolated supplies, set to the same voltage. If the 0 V is earthed, earth it at one point only.
- Fuses: F3 for supply A and F4 for supply B, 5 A each. F2, 3 A, for the board. A reversed supply does no harm.

## Console ports

![RJ45 pinout](../../console-server-16/docs/img/rj45.svg)

- RS-232 levels, three wires: pin 3 is data in, pin 6 is data out, pins 4 and 5 are GND. No handshake lines.
- Use an ordinary **straight** network cable to a Cisco console port, not a rollover cable.
- **8 data bits only, 1200 baud or faster**, up to 250 kbit/s. New ports start at 9600 baud, 8N1.
- All ports share the ground of the board. They are not isolated.

| Jacks | Name on the Pi | Linux device | SSH port | Chip | Supply jumper |
|---|---|---|---|---|---|
| P01–P08 | serial1–serial8 | `/dev/rs232-32/p01`–`p08` | 3001–3008 | U1 | J31 |
| P09–P16 | serial9–serial16 | `p09`–`p16` | 3009–3016 | U2 | J32 |
| P17–P24 | serial17–serial24 | `p17`–`p24` | 3017–3024 | U3 | J33 |
| P25–P32 | serial25–serial32 | `p25`–`p32` | 3025–3032 | U4 | J34 |

The jacks sit in two rows, marked `P02 / P01`, `P04 / P03` and so on. The jack's data sheet does not say which row has the odd numbers. Check it once with a
loopback plug (pin 3 to pin 6).

## Connectors

| Connector | Pins, from pin 1 | Use |
|---|---|---|
| J1 | USB-C, printed USB-C TO PI | To a USB port of the Pi. Data only: it does not power the board. |
| J2 | 2 × 20 | The Pi's GPIO header. It also carries 5 V **to** the Pi. |
| J6 | Pi TX, GND, Pi RX | The Pi's own serial console, RS-232 levels |
| J7 | UPDI, GND, 3.3 V | Programs the ATtiny |
| J10 | A+, GND, B+ | 24 V in, see above |
| J19 | TX, GND, RX | ATtiny debug port, 3.3 V, 115200 8N1 |
| J20, J21 | GND, 3.3 V, SCL, SDA | I²C, 3.3 V, for example an OLED. Some modules swap GND and VCC, so check yours. |
| J22 | Qwiic / STEMMA QT | the same I²C bus |
| J23, J24, J25 | GND, +24 V | 24 V fans, always on. **0.5 A for all three together.** |
| J26, J27 | USB-C, printed USB 1 and USB 2 | [For your own USB devices](#usb-sockets) |
| J51, J52 | RJ45 | P01–P16, P17–P32 |

Pin 1 has a square pad. The pin names are printed on the back of the board. The Pi's pins are used as on the [16-port boards](../../console-server-16/docs/hardware.md#connectors).

## USB sockets

J26 and J27 are at the rear edge, on both sides of J1 seen from above. What you plug in shows up on the Pi, for example a memory stick, a serial adapter or a modem.

| | |
|---|---|
| USB | 2.0, up to 480 Mbit/s, shared with the console ports through the cable at J1 |
| Power | 5 V, **0.5 A for each socket**. It is only on while something is plugged in. A short circuit is limited to about 1.7 A. |
| Works when | the board has 24 V, jumpers J11, J12 and J13 are fitted, and the hub has its settings |

- **Do not mix them up with J1.** J1 goes to the Pi. These two are for devices.
- The 5 V comes from the same converter as the Pi's. Pi, its own USB devices and these sockets may take 5 A together.
- **Reset board** also disconnects what is plugged in here. Do not press it while a memory stick is being written.
- Do not plug in another console server, or a hub with CH348 serial adapters: their ports could get the names of this board's ports.

## Supply jumpers

Each section gets its power through a 3-pin header. **Jumper on pins 1–2 = on.** Never put a jumper on pins 2–3: that joins the section to GND.

| Header | Section | Pin 1 |
|---|---|---|
| J11 | 5 V converter, which feeds the Pi | 24 V |
| J12 | 3.3 V converter | 24 V |
| J13 | USB hub and USB socket J27 | 3.3 V |
| J31–J34 | port groups C1–C4, see [Console ports](#console-ports) | 3.3 V |

- Put an ammeter across pins 1–2 to measure what a section draws.
- With the jumper off you can feed the section from a bench supply on pins 2 (+) and 3 (GND).

## Solder jumpers

Leave both as they are. They sit under the Pi.

| Jumper | As delivered | Change it to |
|---|---|---|
| JP1 | open: the Pi's ID memory (U45) is write-protected | joined: U45 can be written |
| JP2 | pads 1 and 2 joined: 100 nF on the 24 V measurement | pads 2 and 3 joined: 22 µF, smoother but slower |

## LEDs

![LEDs and test points](img/leds-testpoints.svg)

| LED | Printed | On means |
|---|---|---|
| D5, D6, D7, D8, from top to bottom | 24V, 5V, 3V3, MCU | that voltage is present. MCU is the ATtiny's own 3.3 V. |
| D19, D20 | A OK, B OK | supply A or B is on, measured after its fuse |
| D10 | PI 5V | the Pi gets 5 V |
| D12 | MCU | one short flash a second = normal. Fast blinking = alert. Steady or dark = the ATtiny is not running. |
| D11 | HUB | the USB hub has power |
| D14, D16, D22, D24 | PWR | port group C1, C2, C3, C4 has power |
| D13, D15, D21, D23 | USB | the serial chip of group C1–C4 is connected to the Pi over USB. It does not show traffic. |

## Test points

All on the top side. They can be reached with the Pi fitted. Measure against a GND point close by.

| Test point | Signal | Expect |
|---|---|---|
| TP1 | 24 V after the supply diodes | supply voltage minus about 0.5 V |
| TP2 | 24 V after F2, the reverse protection and the filter | just below TP1 |
| TP3, TP39 | +5 V at the converter, and near the Pi | 5.09 V. The difference is under 40 mV with the Pi running. |
| TP4 | +3.3 V | 3.33 V |
| TP5 | the ATtiny's 3.3 V | 3.28 V |
| TP7 | 5 V to the Pi, after Q1 | within 50 mV of TP39 |
| TP8 | 3.3 V **from** the Pi | 3.3 V |
| TP37, TP38 | gate and VCAP of the Pi's 5 V switch | about 10 V above TP39 |
| TP9, TP10 | I²C to the Pi: SDA, SCL | 3.3 V with a Pi fitted |
| TP11, TP12 | the Pi's serial console, TX and RX | 3.3 V when nothing is sent |
| TP13 | 5 V from the Pi's USB port | 5 V |
| TP14, TP21 | reset of the hub, and of the serial chips | 3.3 V, low during a reset |
| TP15, TP16 | memory of the hub: SDA, SCL | 3.3 V with J13 fitted |
| TP18 | supply sense | at 24 V: A 0.49 V, B 1.05 V, both 1.55 V, none 0 V |
| TP19, TP20 | ALERT, RESET_REQ | 3.3 V and 0 V with a Pi fitted |
| TP22, TP23 | current sensors: SDA, SCL | 3.28 V, short pulses to 0 V |
| TP27, TP29, TP31, TP33 | 3.3 V of port group C1, C2, C3, C4 | 3.33 V |
| TP6, TP17, TP24, TP25, TP28, TP30, TP32, TP34, TP40 | GND | 0 V |

## Bus addresses

| Bus | Address | Device |
|---|---|---|
| Pi (`i2c-1`) | 0x30 | ATtiny. Always 0x30: this board has no board number. |
| | free for J20–J22 | keep off 0x30–0x32. An OLED is usually 0x3C or 0x3D. |
| ATtiny | 0x40, 0x41, 0x42 | U47: 5 V. U48: 3.3 V. U49: 24 V input. Voltage and current of each. |

**Do not connect other console boards to the same Pi.** Their port names and address would clash.

## Serial number

1. Write four digits in the white box after `TKOC-32-`, for example `0001`, with a fine permanent marker.
2. Run `hk-status list` to see the id of the board, then save the same number: `hk-status set-serial 7f5f TKOC-32-0001`. Use your own id.

**It can be saved only once.** Check the digits first.

## Size and mounting

- 310 × 155 mm, 1.6 mm thick. The RJ45 blocks are the highest parts, 25.25 mm above the board.
- Six M3 slots. Four near the corners, 5 mm from the edges, at the **same places as the corner holes of Power Switch 32**. One at the top edge 235 mm from the left, and one
  257 mm from the left and 66 mm from the top. These two have no counterpart on Power Switch 32. Use all six: you push plugs into the board.
- The Pi sits face down on four M2.5 × 11 mm standoffs. Its plugs stick out 23 mm past the top edge and reach 3.6 mm below the underside of the board.
- **1U box Adam Hall 87407V** (listed outside size 484 × 44.5 × 250 mm): the board with the plugs of the Pi is 178 mm deep and by the drawing about 31 mm high, standoffs under it not
  included. The inside of the box is not published and **nobody has tried it**: measure it first. The front plate needs an opening for the RJ45 blocks, the rear one for
  the Pi, J10 and the wires. Power Switch 32 needs a box of its own.
