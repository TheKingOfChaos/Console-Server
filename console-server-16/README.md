# Console Server 16

16 RS-232 console ports on one board. One, two or three identical boards share one Raspberry Pi: up to 48 ports.
You reach the ports from a browser or with SSH.

![Three boards chained on one Raspberry Pi](docs/img/chain.svg)

## Guides

| I want to… | Read |
|---|---|
| choose between Rev C1 and Rev D | [the table below](#which-board) |
| wire, order or check a **Rev C1** board | [Rev C1 board guide](docs/rev-c1.md) |
| wire, order or check a **Rev D** board | [Rev D board guide](docs/rev-d.md) |
| solder a board and start it the first time | [Build and first start](docs/build.md) |
| look up a connector, jumper, LED or test point | [Hardware reference](docs/hardware.md) |
| find a part on the board, for example R45 | [Parts map](docs/parts.md) |
| update or change the ATtiny firmware | [Firmware guide](docs/firmware.md) |
| fix something that does not work | [Troubleshooting](docs/troubleshooting.md) |
| install and use the software on the Pi | [Guides for the Pi](../docs/README.md) |

## Which board

| | Rev B | Rev C1 | Rev D |
|---|---|---|---|
| State | built, one board running | ready to order, **not built yet** | ready to order, **not built yet** |
| 24 V input (J10) | one supply | one supply | **two supplies**, either one runs the whole chain |
| Fuse and diode on the input | none for the chain | none for the chain | 5 A fuse and diode for each supply |
| 24 V current measurement | no | yes (U35) | yes (U35) |
| Shows a lost supply | no | no | yes: LEDs, web page and log |
| Program the ATtiny from the Pi | with added wires | yes | yes |
| Fan and I²C connectors | no | yes | yes |
| Known fault | Q1 does not switch on: the Pi's 5 V is too low | none known | none known |
| Board ID resistor R74 | none | 22 kΩ | 2.2 kΩ |
| Design files | [`rev-B/`](rev-B/) | [`rev-C1/`](rev-C1/) | [`rev-D/`](rev-D/) |

- **One 24 V supply:** take Rev C1.
- **Two 24 V supplies:** take Rev D as board 1. The other boards can be Rev B, C1 or D.
- Rev C was replaced by Rev C1 before any board was made. The two differ only in R74, the logo and the pin 1 marks.

## Folders

| Folder | Contents |
|---|---|
| [`rev-D/`](rev-D/README.md) | newest board: KiCad project, order files, 3D models, scripts, design record |
| [`rev-C1/`](rev-C1/README.md) | board for one 24 V supply, complete in the same way |
| [`rev-B/`](rev-B/README.md) | the board that was built |
| [`firmware/`](firmware/housekeeping/README.md) | firmware for the ATtiny, the same for all revisions |
| [`docs/`](docs/) | the guides above |
| `tools/` | scripts that use more than one revision |

- Each revision opens on its own in KiCad 10: open `usb-console-server.kicad_pro` in its folder.
- The pictures and the parts list in the guides are made from the Rev C1 and Rev D boards by [`tools/doc_diagrams.py`](tools/doc_diagrams.py).
  Run it again after a board change.
- Why the boards are made as they are: [Rev D design record](rev-D/README.md), [Rev C notes](rev-C1/REV-C-NOTES.md) and
  [Rev D notes](rev-D/REV-D-NOTES.md).
