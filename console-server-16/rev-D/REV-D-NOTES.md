# Rev D notes: dual 24 V input

**Status (2026-12-25): on `main`. Not ordered, not built. Rev C1 is in [`rev-C1/`](../rev-C1/).** The order files in `jlcpcb/`, both BOMs and
the models and pictures in `3d/` are Rev D.

## What changed

J10 is now a 3-way screw terminal for two redundant 24 V supplies. Either one runs the whole chain.

```
J10.1 A+  -> F3 5 A -> D17 -+
J10.2 GND (both supplies)   +-> +24V_RAW -> J3/J4 chain, and this board's F2 -> Q2 -> R68 -> +24V
J10.3 B+  -> F4 5 A -> D18 -+
```

| Ref | Part | LCSC |
|---|---|---|
| J10 | WJ500V-5.08-03P, 3-way 5.08 mm screw terminal | C72334 |
| F3, F4 | 0440005.WRA, 5 A 63 V fast 1206 fuse | C1972666 |
| D17, D18 | SS510C, 100 V 5 A Schottky, SMC | C3014037 |
| D19, D20 (+ R70, R71 22k) | feed A / feed B LEDs, after the fuses | C965805 |
| R72 100k, R73 47k, R74 2.2k, C176 100 nF | feed sense to the ATtiny's PA7 | |

- C46 moved to the top edge beside J23, and TP1 moved below F2. Every other Rev C part keeps its place.
- Built by `tools/revd_board.py` (cut, place, route, fill) from the Rev C board.
- If the stock KiCad libraries are not in `/usr/share/kicad`, set `KICAD_SYMBOLS` and `KICAD_FOOTPRINTS`.

## Wiring

- Supply A plus to screw 1, supply B plus to screw 3, **both minus wires to screw 2** (a twin ferrule).
- Use isolated 24 V supplies. If the 0 V is earthed, earth it at one point only.
- Put the supplies on separate mains breakers.

## Mixing with Rev B and Rev C boards

J3/J4 and J8/J9 have the same pinout and position as before, so old boards fit anywhere in the chain.

- Connect the supplies to a Rev D board. **Leave J10 on old boards empty**: it goes straight to the chain with no
  diode and no feed fuse.
- Wire both supplies to board 1. Once chained, J10 on the other boards faces the board before it and can't take a wire.
- The chain itself (+24V_RAW) is shared. A short on it takes both feeds down.

## Feed sense (firmware 0x04)

Voltage on PA7 with 24 V feeds: A only 0.49 V, B only 1.05 V, both 1.55 V, none 0 V. It scales with the feed voltage.
Firmware 0x04 compares it with the board's own +24V, so the supply voltage does not matter. FEED_LOST (STATUS2 bit 2)
is set when a supply that was alive disappears, and shows on the web card, in `hk-status` and in the console-hk log.
It does not drive the ALERT line.

- A board fed over the chain has nothing on J10. It reads 0 V, which is not a fault.
- **A supply that is already dead when the board starts is shown as off, but raises no FEED_LOST.**
- Keep the two supplies within about 10 % of each other. If B is more than about 20 % lower, A can read as off.
- Mark each board once with `make rev-d`. Unmarked Rev D boards are detected too: R74 (2.2k on PA7) is also the
  board ID (Rev C1 has 22k there, firmware 0x05). Don't change R74 without looking at `feeds.h`.

Tested on a PC only (`make test`), not on a real board.

## Logo

The TKOC Computer And Design logo (25 mm) is on the top silkscreen, left of the Pi, added by `tools/add_logo.py`.
Under it is the serial number field: `TKOC-D-` and a white box for four handwritten digits, added by [`serial_box.py`](../tools/serial_box.py).
It is in the same place as on Rev C1.

## Pin 1 marks

Headers, sockets and small connectors have a printed "1", crystals and U22 a dot (`tools/pin1_marks.py`), the same as on
Rev C1. The other parts have a triangle, cathode bar or plus sign from their footprint.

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

- `tools/fix_5v.py` and then `tools/fix_24v.py` made the change: wide areas on the bottom layer and more vias. PI_SDA, PI_SCL,
  PI3.3, LED_A and INA_SDA partly moved to In2. No part moved, so the parts lists and placement files are the same.
- These are calculated values (copper at about 70 °C). Nothing has been measured on a board.
- **Check on a new board:** with the Pi running, TP3 to TP39 must be under 40 mV. The old layout gives about 0.27 V per amp.

## Before ordering

- Measure the total 24 V current of a full chain: F3, F4, D17 and D18 each carry all of it when one feed is down.
- Measure D17/D18 temperature at that current in the cabinet.
- In JLCPCB's placement preview, check the new parts: D17/D18 (cathode band up, towards F2), D19/D20, F3/F4 and J10
  (wire side to the board edge).

Checked on 2026-12-25:

- C72334 against its drawing: pitch 5.08 mm, pins 0.9 x 0.8 mm (1.2 mm across) in 1.3 mm holes, body 10 mm deep. The
  drawing suggests 1.5 mm holes, so the fit is snug. The tab on its end leaves about 1.1 mm to J9.
- Live JLCPCB stock covers 5 boards for every part. Lowest: J5 43, U20 48, U6 52.

## Bench test

1. One supply at a time: the matching LED lights and the board runs.
2. Both on, full load: pull A, then B. The Pi must not reset, and `hk-status` must show the right supply off and FEED_LOST.
3. One feed reversed, the other good: the board runs and nothing gets hot.
4. A Rev C board chained at each side.
