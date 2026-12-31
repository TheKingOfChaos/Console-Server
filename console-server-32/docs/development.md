# Console Server 32: development

For people who change the board. The software on the Pi is in [How the software works](../../docs/pi-architecture.md).

**The board is made from Console Server 48 by scripts.** Change the 48-port board first, then run the scripts below. Do not route this board by hand: the next run overwrites it.

## Folders

| In `console-server-32/` | Contents |
|---|---|
| `console-server-32.kicad_pro` | the KiCad 10 project, with the schematic and the board |
| `jlcpcb/`, `bom/` | [order files](ordering.md), parts with stock and prices |
| `3d/` | [3D models and pictures](design.md#3d-files-and-pictures) |
| `lib/` | symbols, footprints and 3D models, a copy of those of Console Server 48 |
| `tools/` | `build_pcb.py` cuts the board. `run.sh` runs a script of `../console-server-48/tools/` for this board |
| `docs/` | the guides |

The firmware is in [`console-server-48/firmware/`](../../console-server-48/firmware/housekeeping/README.md): one file for both boards, `housekeeping-48-32.hex`.

![What the ATtiny does](diagrams/firmware-flow.svg)

## Scripts

```
tools/run.sh design.py            # writes the schematic
python3 tools/build_pcb.py        # cuts the 48-port board. OVERWRITES the .kicad_pcb
tools/run.sh silkscreen.py console-server-32.kicad_pcb console-server-32.kicad_pcb   # the print, after every build_pcb.py
```

Then check:

```
tools/run.sh verify_netlist.py; tools/run.sh erc.sh
tools/run.sh drc.sh console-server-32.kicad_pcb
tools/run.sh open_nets.py; tools/run.sh pairs.py; tools/run.sh screw_check.py; tools/run.sh check_rails.sh
```

And write the files again:

```
tools/run.sh jlc_export.py        # JLCPCB order files
tools/run.sh docs.py              # maps, parts list and schematic PDF in docs/
tools/run.sh make_3d.sh           # 3D files and pictures
tools/run.sh bom.py 10            # parts list with today's stock and prices, for 10 boards
```

`run.sh` sets `CONSOLE_PORTS=32`, which `../console-server-48/tools/product.py` reads. `build_pcb.py` stops when a part of ports 33 to 48 has moved to the left of the cut.

All tests: [Testing](../../docs/testing.md).
