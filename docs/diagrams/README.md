# Diagrams

Every drawing is two files: `.excalidraw`, which you can edit, and `.svg`, the picture in the guides. Open the first one at
[excalidraw.com](https://excalidraw.com) (drag the file in), or in VS Code with the Excalidraw extension.

## All products

| Diagram | Shows | Used in |
|---|---|---|
| [products](products.svg) | how the products, the Pi and the network fit together | [front page](../../README.md), [guides](../README.md) |
| [pi-software](pi-software.svg) | the programs on the Pi, and who talks to whom | [How the software works](../pi-architecture.md) |
| [login](login.svg) | lockout, local user, directory, role | [How the software works](../pi-architecture.md#logging-in), [administrator guide](../pi-admin-guide.md) |
| [librenms](librenms.svg) | from the boards to LibreNMS and its alerts | [LibreNMS](../librenms.md) |
| [ansible](ansible.svg) | from your files to the console servers | [Ansible](../pi-ansible.md) |
| [test-layers](test-layers.svg) | what is tested on a PC and on hardware | [Testing](../testing.md) |

## Console Server 16

| Diagram | Shows | Used in |
|---|---|---|
| [system-overview](../../console-server-16/docs/diagrams/system-overview.svg) | devices, board, Pi and network | [overview](../../console-server-16/README.md), [user manual](../../console-server-16/docs/user-manual.md) |
| [console-path](../../console-server-16/docs/diagrams/console-path.svg) | one port from the jack to the web page | [reference](../../console-server-16/docs/reference.md), [How the software works](../pi-architecture.md) |
| [power-tree](../../console-server-16/docs/diagrams/power-tree.svg) | from 24 V to every part of the board, with fuses and jumpers | [reference](../../console-server-16/docs/reference.md) |
| [firmware-flow](../../console-server-16/docs/diagrams/firmware-flow.svg) | what the ATtiny does, again and again | [firmware](../../console-server-16/docs/firmware.md), [reference](../../console-server-16/docs/reference.md), [development](../../console-server-16/docs/development.md) |
| [board-number](../../console-server-16/docs/diagrams/board-number.svg) | how a board gets its number while others have the same | [reference](../../console-server-16/docs/reference.md) |

## Console Server 48

| Diagram | Shows | Used in |
|---|---|---|
| [system-overview](../../console-server-48/docs/diagrams/system-overview.svg) | devices, board, Pi and network | [overview](../../console-server-48/README.md), [user manual](../../console-server-48/docs/user-manual.md) |
| [console-path](../../console-server-48/docs/diagrams/console-path.svg) | one port from the jack to the web page | [reference](../../console-server-48/docs/reference.md), [design notes](../../console-server-48/docs/design.md) |
| [power-tree](../../console-server-48/docs/diagrams/power-tree.svg) | from 24 V to every part of the board, with fuses and jumpers | [reference](../../console-server-48/docs/reference.md), [design notes](../../console-server-48/docs/design.md) |
| [firmware-flow](../../console-server-48/docs/diagrams/firmware-flow.svg) | what the ATtiny does, again and again | [reference](../../console-server-48/docs/reference.md), [development](../../console-server-48/docs/development.md) |

## Console Server 32

| Diagram | Shows | Used in |
|---|---|---|
| [system-overview](../../console-server-32/docs/diagrams/system-overview.svg) | devices, board, Pi and network | [overview](../../console-server-32/README.md), [user manual](../../console-server-32/docs/user-manual.md) |
| [console-path](../../console-server-32/docs/diagrams/console-path.svg) | one port from the jack to the web page | [reference](../../console-server-32/docs/reference.md), [design notes](../../console-server-32/docs/design.md) |
| [power-tree](../../console-server-32/docs/diagrams/power-tree.svg) | from 24 V to every part of the board, with fuses and jumpers | [reference](../../console-server-32/docs/reference.md), [design notes](../../console-server-32/docs/design.md) |
| [firmware-flow](../../console-server-32/docs/diagrams/firmware-flow.svg) | what the ATtiny does, again and again | [reference](../../console-server-32/docs/reference.md), [development](../../console-server-32/docs/development.md) |

## Power Switch 16

| Diagram | Shows | Used in |
|---|---|---|
| [system-overview](../../power-16/docs/diagrams/system-overview.svg) | the 230 V side, the control side and the console server | [overview](../../power-16/README.md) |
| [output-path](../../power-16/docs/diagrams/output-path.svg) | L, N and PE of one output, from the breaker to the device | [reference](../../power-16/docs/reference.md), [design notes](../../power-16/docs/design.md) |
| [turn-on](../../power-16/docs/diagrams/turn-on.svg) | the rules for turning an output on | [reference](../../power-16/docs/reference.md) |
| [power-cut](../../power-16/docs/diagrams/power-cut.svg) | what is saved, and what comes back | [reference](../../power-16/docs/reference.md), [user manual](../../power-16/docs/user-manual.md) |
| [command](../../power-16/docs/diagrams/command.svg) | from the button on the web page to the relay | [reference](../../power-16/docs/reference.md) |

## Power Switch 32

| Diagram | Shows | Used in |
|---|---|---|
| [system-overview](../../power-32/docs/diagrams/system-overview.svg) | the four inputs, the two halves and the console server | [overview](../../power-32/README.md), [reference](../../power-32/docs/reference.md) |

The guides for Power Switch 32 also use output-path and power-cut of Power Switch 16.

Board maps, pinouts and wiring pictures are not here. The scripts in each product's `tools/` draw them from the KiCad files.

## Changing a diagram

[`make_diagrams.py`](make_diagrams.py) makes all the `.excalidraw` files. Change the script, or change a file in Excalidraw, **but not both**: the script
overwrites what you did by hand.

```
pip install playwright && playwright install chromium     # once
python3 docs/diagrams/make_diagrams.py                    # the .excalidraw files
python3 docs/diagrams/render.py                           # the .svg files, needs internet
python3 docs/diagrams/render.py turn-on                   # only one
```

The script checks the layout and stops with an error if a line crosses a box or a text, or if a text does not fit in its box. Look at the picture anyway.
