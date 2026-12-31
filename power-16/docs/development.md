# Power Switch 16: development

For people who change the board or its firmware. The Power page is part of the [software on the Pi](../../docs/pi-architecture.md).

## Folders

| In `power-16/` | Contents |
|---|---|
| `power-16.kicad_pro` | the KiCad 10 project, with the schematic and the board |
| `power-16.kicad_dru` | the rules for the 230 V distances |
| `firmware/` | [firmware](../firmware/README.md) for the ATtiny |
| `jlcpcb/`, `bom/` | [order files](ordering.md), parts with stock and prices |
| `3d/` | [3D models and pictures](design.md#3d-files-and-pictures) |
| `lib/` | symbols, footprints and 3D models |
| `tools/` | the scripts below, and `pwr.py`, which is `power-switch` on the Pi |
| `aiflow/` | the requirements |
| `old-400mm/` | an earlier, longer version with another relay. Not finished, not in use |
| `docs/` | the guides |

## Firmware

| File | Contents |
|---|---|
| `src/power.h` | the rules: order, limits, commands, saved state. All of it is tested on a PC. |
| `src/main.c` | the chip: measuring, I²C, relay drivers, memory. Not tested. |
| `test/test_power.c` | the PC test |

```
sudo apt install make gcc gcc-avr avr-libc binutils-avr
cd power-16/firmware
make test        # on the PC, no board needed
make             # writes bin/power-switch-16.hex and bin/power-switch-32.hex
```

**Do not program a board while 230 V is connected.**

## Scripts

```
python3 tools/design.py       # schematic
python3 tools/footprints.py   # footprints from the makers' drawings
python3 tools/build_pcb.py    # places the parts, draws the 230 V copper and the coil tracks (rewrites the board!)
python3 tools/route.py        # routes the rest of the control side (4 to 8 minutes), pours the ground copper
python3 tools/silkscreen.py   # printed text, last step
python3 tools/measure.py      # measures the 230 V distances from the copper itself
python3 tools/jlc_export.py   # JLCPCB order files; stops if the board is not possible with 2 oz copper
python3 tools/models.py       # simple 3D models of the 230 V parts
tools/make_3d.sh              # 3D files and pictures
python3 tools/docs.py         # maps, parts list and schematic PDF in docs/
python3 tools/bom.py 10       # parts list with today's stock and prices, for 10 boards
tools/erc.sh                  # electrical check
tools/drc.sh power-16.kicad_pcb
```

After a change to the board:

1. Run `tools/drc.sh` and `tools/measure.py`. Every 230 V distance must still be as in the [design notes](design.md#distances).
2. Write the order files, the documents and the 3D files again.

All tests: [Testing](../../docs/testing.md).
