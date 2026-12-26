# Rev D board guide

Rev D has **two 24 V inputs**. Either supply can run the whole chain, and the Pi tells you when one is lost. It is ready to
order but **has not been built yet**.

The design files are in [`rev-D/`](../rev-D/). Connectors, jumpers, LEDs and test points are in the
[hardware reference](hardware.md).

## Board map

![Rev D board map](img/rev-d-board.svg)

## Power

![Rev D power path](img/rev-d-power.svg)

- Each supply has its own 5 A fuse (F3, F4) and diode (D17, D18). A dead, shorted or reversed supply cannot pull the other
  one down.
- The supply with the higher voltage carries most of the load. **When one is gone, the other carries all of it.**
- Behind the diodes the chain is shared. A short on J3/J4 takes both supplies down.
- F2 (2 A) protects only the board it sits on. From there on the board works like [Rev C1](rev-c1.md#power).

## Wiring

![Rev D wiring of J10](img/rev-d-wiring.svg)

| J10 screw | Wire |
|---|---|
| 1 (A+) | plus of supply A |
| 2 (GND) | minus of **both** supplies, in a twin ferrule |
| 3 (B+) | plus of supply B |

- Use two isolated 24 V DC supplies on separate mains breakers.
- Set them to the same voltage, within about 10 %. If B is more than about 20 % lower, A can be shown as off.
- If the 0 V is earthed, earth it at one point only.
- With one supply, use A+ and GND. The board runs normally.
- **In a chain, the Rev D board must be board 1**, and both supplies go to its J10. Leave J10 empty on Rev B and C1 boards:
  it has no diode or fuse there.

## Supply monitoring

| What happens | LEDs | Web page and `hk-status` |
|---|---|---|
| Both supplies on | A and B on | A on, B on |
| One disappears while running | its LED goes out | that supply is off, and `FEED_LOST` appears after 0.5 s |
| It comes back | its LED comes on | `FEED_LOST` clears by itself |
| One was already off at start-up | its LED is off | shown as off, but **no** `FEED_LOST` |
| The board gets its 24 V over the chain | both off | both off. This is normal. |

- The log gets a warning at the next 5-minute reading: `journalctl -t console-hk`.
- If you have removed a supply on purpose, press **Clear alert** on the Housekeeping page to accept it.
- `FEED_LOST` does not pull the ALERT line, and the MCU LED does not change.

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

The files are in [`rev-D/jlcpcb/`](../rev-D/jlcpcb/), and in the
[Rev D release](https://github.com/TheKingOfChaos/Console-Server/releases/tag/rev-D).

| Upload | JLCPCB places everything | JLCPCB places the SMD parts |
|---|---|---|
| Board | `usb-console-server_gerbers.zip` | the same |
| BOM | `usb-console-server_full_bom_jlc.csv` (85 lines) | `usb-console-server_bom_jlc.csv` (69 lines) |
| Placement | `usb-console-server_full_cpl_jlc.csv` (330 parts) | `usb-console-server_cpl_jlc.csv` (310 parts) |
| You add | the 7 jumper caps | the parts in `usb-console-server_hand_solder.csv` |

Board settings: 4 layers, 150 × 155 mm, 1.6 mm, impedance control with stackup **JLC04161H-3313**.

**Before you order:**

1. Measure the 24 V current of a full chain. One supply has to carry all of it when the other is gone. Near 4 A or above, F3, F4,
   D17 and D18 need to be bigger.
2. In JLCPCB's preview, check the rotation of every part. The bands of D17 and D18 point to the top edge, and J10 opens to
   the left edge.
3. J10's pins fit tightly: 1.2 mm across in 1.3 mm holes.

## Check a new board

Follow [Build and first start](build.md), then test the two supplies:

1. Switch on A alone, then B alone. The matching LED lights and the board runs.
2. Switch on both, with a Pi and full load. Switch off A, then B. **The Pi must not restart**, and `hk-status` must show the
   right supply as off, with `FEED_LOST`.
3. Reverse one supply while the other is on. The board runs and nothing gets hot.
4. Run the full load on one supply in the closed cabinet and measure the temperature of D17 and D18.
5. If you mix revisions, repeat test 2 with the older board chained.

`hk-status` must say `hardware: Rev D (detected, not marked)`. Use firmware 0x07 or later.

More background: [`REV-D-NOTES.md`](../rev-D/REV-D-NOTES.md).
