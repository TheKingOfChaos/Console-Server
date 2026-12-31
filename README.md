# Console Server

RS-232 console ports for network equipment, on a Raspberry Pi. You reach the ports from a browser or with SSH.

![Three 16-port boards with one Raspberry Pi](console-server-16/rev-D/3d/usb-console-server-3-boards-iso.png)

## Overview

![How the products fit together](docs/diagrams/products.svg)

## Products

| Folder | What it is | State |
|---|---|---|
| [`console-server-16/`](console-server-16/README.md) | 16 ports per board. One, two or three boards share one Pi: up to 48 ports | Rev B built, one board running. Rev C1 and Rev D ready to order, not built |
| [`console-server-48/`](console-server-48/README.md) | 48 ports on one board | Ready to order, not built |
| [`console-server-32/`](console-server-32/README.md) | 32 ports on one board, the size of Power Switch 32 | Ready to order, not built |
| [`power-16/`](power-16/README.md) | Power Switch 16: add-on with 16 switched 230 V outputs | Ready to order, not built |
| [`power-32/`](power-32/README.md) | Power Switch 32: the same with 32 outputs on one board | Ready to order, not built |

## Shared by all products

| Folder | What it is |
|---|---|
| [`pi/`](pi/README.md) | Software for the Raspberry Pi: ports, web page, SSH. Its command line tools are in `pi/tools/` |
| [`librenms/`](librenms/README.md) | Files for LibreNMS: voltages, ports, supplies and alerts |
| [`ansible/`](ansible/README.md) | Installs and sets up many console servers from files on your PC |
| [`docs/`](docs/README.md) | Guides for the Pi, and a list of all guides |

## Quick start

1. Choose a product above and follow **Quick start** on its page.
2. [Install the software](docs/pi-install.md) on the Raspberry Pi.
3. Give your users the [user guide](docs/pi-user-guide.md).

## Documentation

| Document | Contents |
|---|---|
| [All guides](docs/README.md) | every document, sorted by product |
| [Testing](docs/testing.md) | what is tested, how to run it, and what is not tested |
| [Diagrams](docs/diagrams/README.md) | all drawings, which you can edit in Excalidraw |
| [Changelog](CHANGELOG.md) | what changed, and when |
| [Security](SECURITY.md) | known limits, and how to report a problem |

## Safety

- **Power Switch 16 and 32 carry 230 V.** They must be in a closed, earthed metal box, and an electrician must check them.
- Only Console Server 16 Rev B has been built. Treat every other board as a first prototype: follow its build guide step by step.
- Console ports give deep access to your equipment. Keep the console server on a management network.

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

Finished order files and 3D models of the console servers and power switches are also on the
[releases page](https://github.com/TheKingOfChaos/Console-Server/releases).

## License

[MIT](LICENSE), for the software, the firmware, the boards and the documents.

Files from others keep their own terms: the parts from EasyEDA/LCSC in the `lib/` and `tools/vendor/` folders, and the Raspberry Pi 5 model
(MIT, [Raspberry Pi's license](console-server-16/rev-D/3d/RaspberryPi5-LICENSE.txt)) inside some of the 3D files.
