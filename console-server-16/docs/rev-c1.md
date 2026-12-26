# Rev C1 board guide

Rev C1 has **one 24 V input**. It is ready to order but **has not been built yet**.

The design files are in [`rev-C1/`](../rev-C1/). Connectors, jumpers, LEDs and test points are in the
[hardware reference](hardware.md).

## Board map

![Rev C1 board map](img/rev-c1-board.svg)

## Power

![Rev C1 power path](img/rev-c1-power.svg)

- J10 is connected straight to the chain. **F2 (2 A) protects only the board it sits on**, not the chain.
- Q2 blocks reversed polarity and D3 clamps surges, on each board separately.
- U35 measures the voltage and current each board takes from the 24 V.
- U7 gives the ATtiny its own 3.3 V, so it keeps working when J11 and J12 are off.
- Q1 and U19 stop a Pi with its own USB-C supply from feeding the board.

## Wiring

![Rev C1 wiring of J10](img/rev-c1-wiring.svg)

| J10 screw | Wire |
|---|---|
| 1 (+24V) | plus of the 24 V supply |
| 2 (GND) | minus of the 24 V supply |

- Use 24 V DC. The ATtiny reports a problem below 20 V and above 28 V.
- **Put a fuse in the plus wire.** The board has none for the chain. 5 A matches what Rev D has on board.
- With several boards, connect J10 of board 1 only.

## 5 V and 24 V copper, fixed 2026-12-26

Order files made before this date have a fault: the Pi's 5 V ran through one 0.15 mm trace, 83 mm long, and the board's own
24 V through thin traces on an inner layer. **Do not order from them.**

| Path | Before | Now | Loss now |
|---|---|---|---|
| 5 V, R10 to Q1 | about 270 mΩ | 6.7 mΩ | 33 mV at 5 A |
| 5 V, Q1 to the Pi header J2 | 16 mΩ | 1.6 mΩ | 8 mV at 5 A |
| 24 V, Q2 to R68 | 51 mΩ | 3.2 mΩ | 5 mV at 1.7 A |
| 24 V, R68 to J12 | about 170 mΩ | 7.5 mΩ | 13 mV at 1.7 A |
| 24 V, J12 to J11 | 22 to 28 mΩ | 4.3 mΩ | 5 mV at 1.25 A |
| 24 V, J11 to U8 | 48 mΩ | 6.9 mΩ | 9 mV at 1.25 A |

- `rev-D/tools/fix_5v.py` and then `rev-D/tools/fix_24v.py` made the change: wide areas on the bottom layer and more vias. PI_SDA, PI_SCL,
  PI3.3, LED_A and INA_SDA partly moved to In2. No part moved, so the parts lists and placement files are the same.
- These are calculated values (copper at about 70 °C). Nothing has been measured on a board.
- **Check on a new board:** with the Pi running, TP3 to TP39 must be under 40 mV. The old layout gives about 0.27 V per amp.

## Order it

The files are in [`rev-C1/jlcpcb/`](../rev-C1/jlcpcb/), and in the
[Rev C1 release](https://github.com/TheKingOfChaos/Console-Server/releases/tag/rev-C1). **Do not take the ones in
`rev-D/jlcpcb/`: those are Rev D.**

| Upload | JLCPCB places everything | JLCPCB places the SMD parts |
|---|---|---|
| Board | `usb-console-server_gerbers.zip` | the same |
| BOM | `usb-console-server_full_bom_jlc.csv` | `usb-console-server_bom_jlc.csv` |
| Placement | `usb-console-server_full_cpl_jlc.csv` | `usb-console-server_cpl_jlc.csv` (299 parts) |
| You add | the 7 jumper caps | the parts in `usb-console-server_hand_solder.csv` |

Board settings: 4 layers, 150 × 155 mm, 1.6 mm, impedance control with stackup **JLC04161H-3313**.

Before you pay, check the rotation of every part in JLCPCB's preview.

## Check a new board

Follow [Build and first start](build.md). Special to Rev C1:

- `hk-status` must say `hardware: Rev C1 (detected, not marked)`.
- It needs firmware **0x07 or later**. Firmware 0x04 takes a Rev C1 for a Rev D.
- `24V in` must show about the same current as your bench supply.
- With a Pi fitted, measure TP39 (5 V) against TP7 (PI_5V). The difference must be under 50 mV. This is the fault Rev B has.

## What is different from Rev B

- The Pi's 5 V switch Q1 is a larger part whose pins can be checked and measured.
- 24 V voltage and current are measured (R68, U35).
- The 5 V and 3.3 V current readings are more accurate.
- The Pi can program the ATtiny through its 40-pin header.
- There are connectors for a fan (J23) and I²C modules (J20–J22), and test points TP37–TP40.
- R74 (22 kΩ) tells the firmware which board it runs on.

Details: [`rev-C1/README.md`](../rev-C1/README.md).
