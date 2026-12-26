# Documentation

The console server puts up to 48 RS-232 console ports on one Raspberry Pi. It is one, two or three identical boards with
16 RJ45 ports each. You reach the ports from a browser or with SSH.

**The newer board with all 48 ports on one board has its own guides: [Console Server 48](../console-server-48/docs/README.md).** The pages about the Pi
below are for both.

![Three boards chained on one Raspberry Pi](img/chain.svg)

## Find what you need

| I want to… | Read |
|---|---|
| choose between Rev C1 and Rev D | [the table below](#which-board) |
| wire, order or check a **Rev C1** board | [Rev C1 board guide](rev-c1.md) |
| wire, order or check a **Rev D** board | [Rev D board guide](rev-d.md) |
| solder a board and start it the first time | [Build and first start](build.md) |
| look up a connector, jumper, LED or test point | [Hardware reference](hardware.md) |
| find a part on the board, for example R45 | [Parts map](parts.md) |
| wire, build or check the **48-port board** | [Console Server 48](../console-server-48/docs/README.md) |
| switch **230 V outputs** | [Power Switch 16](../power-16/README.md), its [guides](../power-16/docs/README.md) |
| install the software on the Pi | [Pi: installation](pi-install.md) |
| open a console port | [Pi: user guide](pi-user-guide.md) |
| manage users, network, certificates, SNMP, backups | [Pi: administrator guide](pi-admin-guide.md) |
| change the Pi software, or see how it works | [Pi: how the software works](pi-architecture.md) |
| update or change the ATtiny firmware | [Firmware guide](firmware.md) |
| fix something that does not work | [Troubleshooting](troubleshooting.md) |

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
| Design files | [`rev-B/`](../rev-B/) | [`rev-C1/`](../rev-C1/) | repository root |

- **One 24 V supply:** take Rev C1.
- **Two 24 V supplies:** take Rev D as board 1. The other boards can be Rev B, C1 or D.
- Rev C was replaced by Rev C1 before any board was made. The two differ only in R74, the logo and the pin 1 marks.

## About these documents

- The hardware pictures and the parts list are made from the KiCad boards by
  [`tools/doc_diagrams.py`](../tools/doc_diagrams.py). Run it again after a board change.
- The screenshots show the real web interface with made-up names, addresses and readings.
- Design decisions, routing and change history are in the [main README](../README.md), [`REV-C-NOTES.md`](../REV-C-NOTES.md)
  and [`REV-D-NOTES.md`](../REV-D-NOTES.md). The original software designs are in [`superpowers/`](superpowers/).
