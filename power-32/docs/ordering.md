# Power Switch 32: ordering

## Before you order

1. **Test one relay with your largest switch:** turn it on and off about 50 times, then check that it still turns off. The relay is the weak point, and this board has 32.
2. **Measure the inside of the box.** The board is 310 × 155 mm.
3. This board has not been built before. Order the smallest quantity first.

## Ordering from JLCPCB

The [Rev A release](https://github.com/TheKingOfChaos/Console-Server/releases/tag/power-switch-32-rev-A) has the same files in one zip.

| File in `jlcpcb/` | Use |
|---|---|
| `power-32_gerbers.zip` | upload: the board |
| `power-32_bom_jlc.csv`, `power-32_cpl_jlc.csv` | upload for assembly: all 238 parts, 100 of them through-hole, all on the top side |
| `power-32_loose_parts.csv` | not uploaded: the 32 fuses to buy, for example from LCSC |
| `power-32_placement_check.csv` | compare with JLCPCB's preview before you pay |

Choose:

| Setting | Value |
|---|---|
| Size | 310 × 155 mm |
| Layers, thickness | 2, 1.6 mm, FR-4 |
| **Outer copper weight** | **2 oz. Not the default 1 oz: the 230 V copper is made for 2 oz.** |
| Assembly | top side only |
| Everything else | the default |

- **Check the preview:** pin 1, + and cathode of every part in the check list. The rotations come from public tables and have not been tried in an order.
- **Through-hole parts (marked FIRST in the check list):** JLCPCB's own zero position and rotation for them are not known. Every pin must sit on its hole in the preview. Move or turn the part there if it does not. If JLCPCB cannot fit a part, leave it out of the order and [solder it yourself](../../power-16/docs/build.md#1-look-and-solder).
- **Through-hole price:** JLCPCB's help page says 3.50 USD plus 0.0173 USD a pin. This board has 352 such pins: about 6 USD a board.
- **ATtiny3216 (C1340355):** two for each board, and only 52 in stock at JLCPCB on 2026-12-31. The current sensor ZHTM104B (four for each board) has 841. All other parts have more than 2000.
- **Fuses:** T3.15A H 250 V, 5 × 20 mm, **ceramic and slow**: Littelfuse 02153.15MXP, C142723 at LCSC and JLCPCB. Do not use fast (F) or glass (L) fuses.
- The parts and fuses cost about 70 USD for one board, or 57 USD each for 10 boards (JLCPCB, 2026-12-31), without board, assembly, shipping and tax. The list is in [`bom/`](../bom/).
- The two ATtinys come empty: [program both](../../power-16/firmware/README.md#programming), circuit 1 on J5 and circuit 2 on J35, before 230 V is connected.

The board keeps to JLCPCB's limits for 2 oz copper: tracks and gaps at least 0.2 mm (limit 0.16), ring around holes at least 0.26 mm (limit 0.254).

## Making the files again

```
python3 tools/jlc_export.py   # everything in jlcpcb/
python3 tools/bom.py 10       # parts list with today's stock and prices, for 10 boards
```
