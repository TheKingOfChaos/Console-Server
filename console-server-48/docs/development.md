# Console Server 48: development

For people who change the board or its firmware. The software on the Pi is in [How the software works](../../docs/pi-architecture.md).

## Folders

| In `console-server-48/` | Contents |
|---|---|
| `console-server-48.kicad_pro` | the KiCad 10 project, with the schematic and the board |
| `firmware/housekeeping/` | [firmware](../firmware/housekeeping/README.md) for the ATtiny |
| `firmware/hub-eeprom/` | the hub memory contents as a file |
| `jlcpcb/`, `bom/` | [order files](ordering.md), parts with stock and prices |
| `3d/` | [3D models and pictures](design.md#3d-files-and-pictures) |
| `lib/` | symbols, footprints and 3D models |
| `tools/` | the scripts below. [Console Server 32](../../console-server-32/docs/development.md) uses them too, with `CONSOLE_PORTS=32` |
| `aiflow/` | requirements and the input for the noise check |
| `docs/` | the guides |

## Firmware

![What the ATtiny does](diagrams/firmware-flow.svg)

It started as a copy of the 16-port firmware 0x07 and has the same registers. The two are separate since then: **a fault in one must be looked for in both.**

```
sudo apt install make gcc gcc-avr avr-libc binutils-avr
cd console-server-48/firmware/housekeeping
make test        # on the PC, no board needed
make             # writes bin/housekeeping-48-32.hex
make flash PORT=/dev/ttyUSB0
```

Give a changed firmware a new version number, and add it to the [changelog](../../CHANGELOG.md).

## Scripts

```
python3 tools/verify_netlist.py   # writes the schematic and compares every net
tools/erc.sh                      # electrical rules check
python3 tools/build_pcb.py        # places the board. OVERWRITES the .kicad_pcb, so not after routing has started
tools/render.sh out.png           # picture of the board
tools/route_all.sh                # places and routes from the start, about 12 minutes. OVERWRITES the .kicad_pcb
tools/drc.sh console-server-48.kicad_pcb; python3 tools/open_nets.py; python3 tools/pairs.py   # board checks
python3 tools/jlc_export.py       # JLCPCB order files
python3 tools/docs.py             # maps, parts list and schematic PDF in docs/
tools/make_3d.sh                  # 3D files and pictures
python3 tools/bom.py 10           # parts list with today's stock and prices, for 10 boards
```

`route_all.sh` has not been run end to end. Known problem: since 2026-12-26 Rev D has its own wide 5 V and 24 V pours, and `revd_copper.py`
copies them, so three of them overlap the ones from `power_paths.py`. Leave them out there before routing again. The board in this folder is not affected.

After a change to the board: run the board checks, then write the order files, the documents and the 3D files again. Then make
[Console Server 32](../../console-server-32/docs/development.md#scripts) again: it is cut from this board.

All tests: [Testing](../../docs/testing.md).
