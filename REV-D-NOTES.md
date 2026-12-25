# Rev D notes: dual 24 V input

**Status (2026-12-25): draft on branch `rev-d`. Not ordered, not built.** The order files in `jlcpcb/`, the STEP
models in `3d/` and `bom/usb-console-server_bom_complete.csv` are still Rev C. Do not order Rev D from them.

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
- With several Rev D boards, A and B can be wired to each one, so a failed fuse, diode or terminal on one board
  does not matter.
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
It is in the same place as on Rev C1.

## Before ordering

- Confirm the C72334 drawing against the MKDS-1,5-3-5.08 footprint (pin size, body depth, wire side).
- Measure the total 24 V current of a full chain: F3, F4, D17 and D18 each carry all of it when one feed is down.
- Measure D17/D18 temperature at that current in the cabinet.
- Regenerate the order files and the 3D models.

## Bench test

1. One supply at a time: the matching LED lights and the board runs.
2. Both on, full load: pull A, then B. The Pi must not reset, and `hk-status` must show the right supply off and FEED_LOST.
3. One feed reversed, the other good: the board runs and nothing gets hot.
4. A Rev C board chained at each side.
