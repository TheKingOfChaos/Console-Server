# Console Server

RS-232 console ports for network equipment, on a Raspberry Pi. You reach the ports from a browser or with SSH.

![Three 16-port boards with one Raspberry Pi](console-server-16/rev-D/3d/usb-console-server-3-boards-iso.png)

## Products

| Folder | What it is | State |
|---|---|---|
| [`console-server-16/`](console-server-16/README.md) | 16 ports per board. One, two or three boards share one Pi: up to 48 ports | Rev B built, one board running. Rev C1 and Rev D ready to order, not built |
| [`console-server-48/`](console-server-48/README.md) | 48 ports on one board | Ready to order, not built |
| [`power-16/`](power-16/README.md) | Power Switch 16: add-on with 16 switched 230 V outputs | Ready to order, not built |

## Shared by all products

| Folder | What it is |
|---|---|
| [`pi/`](pi/README.md) | Software for the Raspberry Pi: ports, web page, SSH. Its command line tools are in `pi/tools/` |
| [`docs/`](docs/README.md) | Guides for the Pi, and a list of all guides |

Looking for something? Start with [the list of guides](docs/README.md).

## Inside a product folder

| Folder | Contents |
|---|---|
| `docs/` | guides, maps and parts list |
| `firmware/` | program for the small processor on the board |
| `jlcpcb/`, `bom/` | order files and parts to buy |
| `3d/` | 3D models and pictures |
| `lib/` | symbols, footprints and 3D models used by the board |
| `tools/` | scripts that make and check the board and its files |

The KiCad 10 project is in the product folder itself. The 16-port board has one project for each revision, in `rev-B/`, `rev-C1/` and
`rev-D/`, each with its own order files, library and scripts.

Finished order files and 3D models of the 16-port board are also on the
[releases page](https://github.com/TheKingOfChaos/Console-Server/releases).
