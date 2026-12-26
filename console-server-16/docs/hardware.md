# Hardware reference

Everything here is the same on Rev C1 and Rev D, except where it says otherwise. The 24 V input is in the
[Rev C1](rev-c1.md) and [Rev D](rev-d.md) guides. To find any other part, use the [parts map](parts.md).

- [Signals](#signals) · [Console ports](#console-ports) · [Connectors](#connectors) · [Jumpers](#power-jumpers) · [Solder jumpers](#solder-jumpers) ·
  [LEDs](#leds) · [Test points](#test-points) · [Bus addresses](#bus-addresses) · [Board number](#board-number) ·
  [Chaining](#chaining-boards) · [Size](#size-and-mounting)

## Signals

![Signals on one board](img/signals.svg)

- **USB carries the console data.** Every board has its own USB cable from J1 to the Pi. The hub U5 splits it over four
  FT4232H chips, FT1–FT4, with four ports each.
- **The ATtiny (U6) looks after the board.** It measures the voltages and currents, resets the USB chips when asked, and
  answers the Pi over I²C. The console ports work without it.

## Console ports

![RJ45 pinout](img/rj45.svg)

- RS-232 levels, three wires (RxD, TxD, GND). There are no handshake lines.
- The ports start at 9600 baud, 8N1. Change the speed on the web interface's Ports page.
- The board has room for jacks **P01–P16**. The Pi names them **serial1–serial48** over all boards:

| Board | Jacks | Name on the Pi | Linux device | SSH port |
|---|---|---|---|---|
| 1 | P01–P16 | serial1–serial16 | `/dev/rs232/b1p01`–`b1p16` | 3001–3016 |
| 2 | P01–P16 | serial17–serial32 | `/dev/rs232/b2p01`–`b2p16` | 3017–3032 |
| 3 | P01–P16 | serial33–serial48 | `/dev/rs232/b3p01`–`b3p16` | 3033–3048 |

So the number is **16 × (board − 1) + jack**. Board 2 jack P05 is serial21, SSH port 3021.

The jacks sit in two rows. The board is marked `P02 / P01`, `P04 / P03` and so on above each pair. The jack's data sheet does
not say which row carries the odd numbers, so check it once with a loopback plug (pin 3 to pin 6).

## Connectors

![Connector pins](img/pinouts.svg)

| Connector | Where | Use |
|---|---|---|
| J1 | top edge | USB-C to a USB port of the Pi. Data only: it does not power the board. |
| J2 | right, under the Pi | The Pi's 40-pin header. Fit a Pi on **one** board only. |
| J3, J4 | right and left edge | 24 V to the next board. J3 plugs into J4. |
| J5 | bottom edge | The 16 console ports |
| J6 | right edge | The Pi's own serial console, RS-232 levels |
| J7 | right edge | Programs the ATtiny (UPDI) |
| J8, J9 | right and left edge | I²C, alert and reset to the next board. J8 plugs into J9. |
| J10 | left edge | 24 V in. [Rev C1](rev-c1.md#wiring) and [Rev D](rev-d.md#wiring) differ. |
| J11–J17 | see the board map | [Power jumpers](#power-jumpers) |
| J19 | right edge | ATtiny debug port, 3.3 V, 115200 8N1. It shares the two SPARE wires of the link, so use it on one board at a time. |
| J20, J21 | front left, right edge | I²C, 3.3 V: for example a 4-pin OLED. Some modules swap GND and VCC, so check yours. |
| J22 | right edge | I²C, Qwiic / STEMMA QT |
| J23 | top edge | 24 V fan, always on, up to about 0.3 A |

**Pi header J2.** The board uses these pins and leaves the rest free:

| Pin | GPIO | Use |
|---|---|---|
| 1, 17 | – | 3.3 V **from** the Pi, for the parts that only work with a Pi |
| 2, 4 | – | 5 V **to** the Pi |
| 3, 5 | 2, 3 | I²C to the ATtiny and J20–J22 |
| 7 | 4 | ALERT, low when an ATtiny reports a problem |
| 8, 10 | 14, 15 | The Pi's serial console, to J6 |
| 11 | 17 | RESET_REQ, high resets the USB chips of every board |
| 27, 28 | 0, 1 | HAT ID EEPROM |
| 32, 33 | 12, 13 | Programs the ATtiny of the board the Pi sits on |
| 6, 9, 14, 20, 25, 30, 34, 39 | – | GND |

## Power jumpers

Each section gets its power through a 3-pin header. **Jumper on pins 1–2 = normal.**

| Header | Section | Pin 1 |
|---|---|---|
| J11 | 5 V supply, which feeds the Pi | 24 V |
| J12 | 3.3 V supply | 24 V |
| J13 | USB hub | 3.3 V |
| J14, J15, J16, J17 | FT1 (P01–P04), FT2 (P05–P08), FT3 (P09–P12), FT4 (P13–P16) | 3.3 V |

- Take a jumper off to switch that section off.
- Put an ammeter across pins 1–2 to measure what the section draws.
- Feed the section from a bench supply on pins 2 (+) and 3 (GND), with the jumper off.

## Solder jumpers

These are small pads on the board that you join with solder. **You normally leave both as they are.** They sit under the Pi, so take
the Pi off first.

| Jumper | As delivered | Change it to |
|---|---|---|
| JP1 | Open: the Pi's HAT memory (U21) is write-protected | Join the two pads to allow writing to U21 |
| JP2 | Pads 1 and 2 joined: 100 nF on the ATtiny's 24 V measurement | Cut the copper between pads 1 and 2 and join 2 and 3: 22 µF, for a smoother but slower reading |

## LEDs

| LED | Where | On means |
|---|---|---|
| 24V, 5V, 3V3, MCU (D5–D8) | left edge, top to bottom | that voltage is present. MCU is the ATtiny's own 3.3 V. |
| MCU (D12) | right of the Pi | one short flash a second = normal. Fast blinking = alert. Steady or dark = the ATtiny is not running. |
| PI5V (D10) | right of the Pi | the Pi gets 5 V |
| Hub (D11) | under J13 | the USB hub has power |
| D13–D16 | under J14–J17 | that FT section has power |
| A, B (D19, D20) | right of J10, **Rev D only** | 24 V supply A or B is on, measured after its fuse |

## Test points

There are 40, all on the top side, and all of them can be reached with the Pi fitted. Measure against a GND point close by.

![Test points on Rev D](img/rev-d-testpoints.svg)

Rev C1 is the same except for **TP1**: it is right of J10 there, and below F2 on Rev D. See the
[Rev C1 map](img/rev-c1-testpoints.svg).

| Test point | Signal | Expect |
|---|---|---|
| TP1 | +24V_RAW, shared by the chain | supply voltage (Rev D: one diode drop lower) |
| TP2 | +24V of this board | just below TP1 |
| TP3, TP39 | +5V | 5.09 V |
| TP4 | +3.3V | 3.33 V |
| TP5 | +3V3_MCU | 3.28 V |
| TP7 | PI_5V, after Q1 | within 50 mV of TP39 |
| TP8 | PI3.3, from the Pi | 3.3 V |
| TP37, TP38 | GATE and VCAP of the Pi's 5 V switch | about 10 V above TP39 |
| TP9, TP10 | I²C to the Pi: SDA, SCL | 3.3 V with a Pi fitted, short pulses to 0 V when it reads the boards |
| TP11, TP12 | Pi serial console, TX and RX | 3.3 V when nothing is sent, with the Pi running |
| TP13 | VBUS_UP, 5 V from the Pi's USB port | 5 V |
| TP14, TP21 | HUB_MR_N, FTDI_RST_N | 3.3 V, low during a reset |
| TP15, TP16 | HUB_SDA, HUB_SCL (hub EEPROM) | 3.3 V with J13 fitted |
| TP18 | PA7, board ID (Rev D: supply sense too) | Rev D at 24 V: A 0.49 V, B 1.05 V, both 1.55 V, none 0 V. Rev C1: 0 V |
| TP19, TP20 | ALERT, RESET_REQ | 3.3 V and 0 V with a Pi fitted |
| TP22, TP23 | INA_SDA, INA_SCL (current sensors) | 3.28 V, short pulses to 0 V ten times a second |
| TP25, TP28, TP31, TP34 | 1.8 V core of FT1–FT4 | 1.8 V |
| TP26, TP29, TP32, TP35 | 3.3 V of FT1–FT4 | 3.33 V |
| TP6, TP17, TP24, TP27, TP30, TP33, TP36, TP40 | GND | 0 V |

## Bus addresses

There are two separate buses:

| Bus | Address | Device |
|---|---|---|
| Pi (`i2c-1`), shared by the chain | 0x30, 0x31, 0x32 | ATtiny of board 1, 2, 3 |
| | free for J20–J22 | keep off 0x30–0x32. An OLED is usually 0x3C or 0x3D. |
| ATtiny, separate on each board | 0x40 | U23, +5 V voltage and current |
| | 0x41 | U24, +3.3 V voltage and current |
| | 0x42 | U35, 24 V input voltage and current |

## Board number

Every board has the same parts, and **every new board starts as board 1**. You set the number on the web interface's
[Housekeeping page](../../docs/pi-admin-guide.md#board-numbers-and-serial-numbers), or from the shell of the Pi:

```
hk-status list                 # all boards and their ids
hk-status blink b71c           # which one is it? Its MCU LED flashes fast
hk-status set-board b71c 2     # make it board 2
hk-status swap-boards 1 2      # exchange two numbers
```

- This works while several boards still have the same number.
- The number decides the I²C address (0x30, 0x31, 0x32) and the names of the console ports. The ports of the board drop for a few
  seconds when it changes.
- The ATtiny remembers it, also after a firmware update.
- It needs firmware 0x06 or later on every board.
- Tick the number in the BOARD ID box on the back of the board.

**Without a command:** as long as no number is set, two 0 Ω resistors near U6 decide. Remove R45 for board 2, or R42 for board 3.
`hk-status set-board <id> auto` goes back to them.

## Serial number

Rev C1 and Rev D have a white box under the logo, with `TKOC-C1-` or `TKOC-D-` printed in front of it.

1. Write the four digits in the box with a fine permanent marker, for example `0001` for the first board. Let it dry.
2. Save the same number in the board, on the web interface's [Housekeeping page](../../docs/pi-admin-guide.md#board-numbers-and-serial-numbers)
   or from the shell of the Pi:

```
hk-status set-serial 3fa2 TKOC-D-0001
```

- **This works only once.** After that the firmware refuses every other number, and a firmware update keeps it. Check the digits
  before you save them.
- It needs firmware 0x07 or later.
- It has nothing to do with the [board number](#board-number), which you can change at any time.
- The firmware protects the number against mistakes, not against someone who connects a programmer to J7 and wipes it.
- A Rev B board has no printed box, but it can store a number: `TKOC-B-0001`.

## Chaining boards

![Three boards chained](img/chain.svg)

1. Switch off the 24 V.
2. Push J4 and J9 of the next board onto J3 and J8 of the board to its left.
3. Run a USB cable from J1 of every board to the Pi.
4. Connect the 24 V to J10 of **board 1**, the left-most one. J10 on the other boards is blocked by the board beside it.
5. Switch on, and give each board its own [board number](#board-number).

Rev B, C1 and D use the same chain connectors, so they can be mixed.

## Size and mounting

- The board is 150 × 155 mm. Two chained boards are 300.7 mm wide and three are 451.4 mm, plus the pins of J3 and J8 on the
  last board. Three boards with a Pi measure about 459 × 178.5 × 27 mm.
- Four M3 slots, one in each corner, hold the board. Let the cabinet hold the boards, not the chain connectors.
- The Pi sits face down on four M2.5 × 11 mm standoffs. Leave about 23 mm beyond the top edge for its USB and network plugs.
- 3D models of one, two and three boards: [`rev-D/3d/`](../rev-D/3d/) (Rev D) and [`rev-C1/3d/`](../rev-C1/3d/).
