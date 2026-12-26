# Console Server 16: development

For people who change the board or its firmware. The software on the Pi is in [How the software works](../../docs/pi-architecture.md).

## Folders

| Folder in `console-server-16/` | Contents |
|---|---|
| [`rev-D/`](../rev-D/README.md) | newest board: KiCad 10 project, order files, 3D models, scripts, design record |
| [`rev-C1/`](../rev-C1/README.md) | board for one 24 V supply, complete in the same way |
| [`rev-B/`](../rev-B/README.md) | the board that was built |
| [`firmware/housekeeping/`](../firmware/housekeeping/README.md) | firmware for the ATtiny, the same for all revisions |
| `firmware/hub-eeprom/` | the hub memory contents as files, for an external programmer |
| `docs/` | the guides |
| `tools/` | scripts that use more than one revision |

Why the boards are made as they are: [Rev D design record](../rev-D/README.md), [Rev C notes](../rev-C1/REV-C-NOTES.md),
[Rev D notes](../rev-D/REV-D-NOTES.md).

## Firmware

![What the ATtiny does](diagrams/firmware-flow.svg)

| File in `src/` | Contents | PC test |
|---|---|---|
| `main.c` | the chip: measuring, I²C, resets, LED | none |
| `feeds.h` | which 24 V supply is on, which revision this is | `test_feeds.c` |
| `hub.h` | hub memory, board number | `test_hub.c` |
| `serial.h` | serial number | `test_hub.c` |

```
sudo apt install make gcc gcc-avr avr-libc binutils-avr
cd console-server-16/firmware/housekeeping
make test        # on the PC, no board needed
make             # writes bin/housekeeping.hex
make flash PORT=/dev/ttyUSB0
```

When you change it:

1. Put rules in a `.h` file, so that they can be tested without a chip.
2. Give it a new version number in `main.c`, and add it to the register map and the [changelog](../../CHANGELOG.md).
3. Never reuse a register for something else: `hk-status` must still read older boards.
4. Test it on Rev B, C1 and D. The same file runs on all three.

## The board

Open `rev-D/usb-console-server.kicad_pro` in KiCad 10. The scripts in `rev-D/tools/` and what each does are in the
[design record](../rev-D/README.md). The important ones:

| Script | Does |
|---|---|
| `verify_netlist.py` | compares the schematic with the design in `design.py` |
| `jlc_export.py` | writes the order files, and stops if they do not match the board |
| `render_step.py` | 3D models |

After a change to a board:

1. Run KiCad's electrical and design rule checks.
2. Write the order files again.
3. Draw the maps and the parts list again: `python3 tools/doc_diagrams.py` in `console-server-16/`.

**A board that has been ordered is not changed.** Make a new revision in its own folder, with its own ID resistor (R74), so that the firmware can tell them apart.

All tests: [Testing](../../docs/testing.md).
