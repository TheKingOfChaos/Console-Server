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

## Order it

The files are in [`rev-C1/jlcpcb/`](../rev-C1/jlcpcb/), and in the
[Rev C1 release](https://github.com/TheKingOfChaos/Console-Server/releases/tag/rev-C1). **Do not take the ones in the top-level
`jlcpcb/`: those are Rev D.**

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
- It needs firmware **0x06 or later**. Firmware 0x04 takes a Rev C1 for a Rev D.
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
