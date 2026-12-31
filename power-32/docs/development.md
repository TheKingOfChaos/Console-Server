# Power Switch 32: development

For people who change the board. The firmware is built together with that of [Power Switch 16](../../power-16/docs/development.md#firmware), and the Power page is part of the [software on the Pi](../../docs/pi-architecture.md).

## Folders

| In `power-32/` | Contents |
|---|---|
| `power-32.kicad_pro` | the KiCad 10 project, with the schematic and the board |
| `power-32.kicad_dru` | the rules for the 230 V distances |
| `jlcpcb/`, `bom/` | [order files](ordering.md), parts with stock and prices |
| `3d/` | [3D models and pictures](design.md#3d-files-and-pictures) |
| `lib/` | symbols, footprints and 3D models, the same as in `power-16/lib/` |
| `tools/` | the scripts below. They also use scripts in `power-16/tools/` |
| `docs/` | the guides |

## Scripts

**The board is made from the finished Power Switch 16 board.** Change that one first, then run these. Changes made by hand in KiCad are lost.

```
python3 tools/design.py       # schematic: two Power Switch 16 circuits, with new names for the second
python3 tools/build_pcb.py    # the board, from ../power-16/power-16.kicad_pcb (rewrites the board!)
tools/erc.sh                  # electrical check
tools/drc.sh power-32.kicad_pcb
python3 tools/measure.py      # measures the 230 V distances from the copper itself
python3 tools/jlc_export.py   # JLCPCB order files; stops if the board is not possible with 2 oz copper
python3 tools/bom.py 10       # parts list with today's stock and prices, for 10 boards
python3 tools/docs.py         # maps, wiring, parts list and schematic PDF in docs/
tools/make_3d.sh              # 3D files and pictures
```

- The names in the second half come from `ref2()` and `net2()` in `design.py`: J1 becomes J31, U3 becomes U13, F1 becomes F17.
- The tracks that join the halves are `JOIN` in `build_pcb.py`, with fixed coordinates. `build_pcb.py` stops if a net does not match the schematic, and `drc.sh` shows if a changed Power Switch 16 is in their way.

After a change to the board:

1. Run `tools/drc.sh` and `tools/measure.py`. Every 230 V distance must still be as in the [design notes](design.md#distances).
2. Write the order files, the documents and the 3D files again.

All tests: [Testing](../../docs/testing.md).
