# Power Switch 16: ordering

## Ordering from JLCPCB

**First test one relay with your largest switch:** turn it on and off about 50 times, then check that it still turns off. The relay is the weak point.

| File in `jlcpcb/` | Use |
|---|---|
| `power-16_gerbers.zip` | upload: the board |
| `power-16_bom_jlc.csv`, `power-16_cpl_jlc.csv` | upload for assembly: 69 small parts on the top side |
| `power-16_hand_solder.csv` | 50 through-hole parts and 16 fuses to buy and solder yourself |
| `power-16_placement_check.csv` | compare with JLCPCB's preview before you pay |

Choose:

| Setting | Value |
|---|---|
| Layers, thickness | 2, 1.6 mm, FR-4 |
| **Outer copper weight** | **2 oz. Not the default 1 oz: the 230 V copper is made for 2 oz.** |
| Assembly | top side only |
| Everything else | the default |

- **Check the preview:** pin 1, + and cathode of every part in the check list. The rotations come from public tables and have not been tried in an order.
- **ATtiny3216 (C1340355):** only 52 in stock at JLCPCB on 2026-12-26. All other parts have more than 1000.
- **Fuses:** T3.15A H 250 V, 5 × 20 mm, **ceramic and slow**: Littelfuse 02153.15MXP, C142723 at LCSC and JLCPCB. Do not use fast (F) or glass (L) fuses.
- The parts and fuses cost about 37 USD for one board, or 29 USD each for 10 boards (JLCPCB, 2026-12-29), without board, assembly, shipping and tax.
- The ATtiny comes empty: [program it](../firmware/README.md#programming) before 230 V is connected.

The board keeps to JLCPCB's limits for 2 oz copper: tracks and gaps at least 0.2 mm (limit 0.16), ring around holes at least 0.26 mm (limit 0.254).
