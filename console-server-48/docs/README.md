# Console Server 48: documentation

One board with 48 RS-232 console ports and a Raspberry Pi. **Nothing has been built yet**, so the values to expect are calculated.

| I want to… | Read |
|---|---|
| wire the board, or look up a connector, jumper, LED or test point | [Hardware reference](hardware.md) |
| solder a board and start it the first time | [Build and first start](build.md) |
| find out why something does not work | [Troubleshooting](troubleshooting.md) |
| find a part on the board | [Parts list](parts.md) |
| see the circuit | [Schematic (PDF)](schematic.pdf) |
| program the ATtiny | [Firmware](../firmware/housekeeping/README.md) |
| order boards | [Ordering from JLCPCB](../README.md#ordering-from-jlcpcb) |
| design an enclosure | [3D files](../README.md#3d-files-and-pictures) and [size](hardware.md#size-and-mounting) |
| know why it is designed this way | [Design notes](../README.md) |

The Pi software is the same as for the 16-port boards: [installation](../../docs/pi-install.md), [user guide](../../docs/pi-user-guide.md),
[administrator guide](../../docs/pi-admin-guide.md). What differs is in the [Pi README](../../pi/README.md#console-server-48).

The maps, the parts list and the PDF are made by `tools/docs.py`. Run it again after a board change.
