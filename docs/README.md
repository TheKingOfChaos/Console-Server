# Documentation

## The Raspberry Pi

The same software runs with all the boards.

| I want to… | Read |
|---|---|
| install the software on the Pi | [Installation](pi-install.md) |
| open a console port, or switch a power output | [User guide](pi-user-guide.md) |
| manage users, network, certificates, SNMP, backups | [Administrator guide](pi-admin-guide.md) |
| change the software, or see how it works | [How the software works](pi-architecture.md) |
| look up every detail of the setup | [Pi reference](../pi/README.md) |

## The boards

| | Console Server 16 | Console Server 48 | Power Switch 16 |
|---|---|---|---|
| Start here | [Overview](../console-server-16/README.md) | [Overview](../console-server-48/docs/README.md) | [Overview](../power-16/docs/README.md) |
| Choose, wire and order | [Rev C1](../console-server-16/docs/rev-c1.md), [Rev D](../console-server-16/docs/rev-d.md) | [Hardware](../console-server-48/docs/hardware.md), [order files](../console-server-48/README.md) | [Wiring](../power-16/docs/wiring.md), [order files](../power-16/README.md) |
| Build and first start | [Build](../console-server-16/docs/build.md) | [Build](../console-server-48/docs/build.md) | [Build](../power-16/docs/build.md) |
| Connectors, jumpers, test points | [Hardware](../console-server-16/docs/hardware.md) | [Hardware](../console-server-48/docs/hardware.md) | [Wiring](../power-16/docs/wiring.md) |
| Find a part | [Parts map](../console-server-16/docs/parts.md) | [Parts list](../console-server-48/docs/parts.md) | [Parts list](../power-16/docs/parts.md) |
| Firmware | [Firmware guide](../console-server-16/docs/firmware.md) | [Firmware](../console-server-48/firmware/housekeeping/README.md) | [Firmware](../power-16/firmware/README.md) |
| Something does not work | [Troubleshooting](../console-server-16/docs/troubleshooting.md) | [Troubleshooting](../console-server-48/docs/troubleshooting.md) | [Troubleshooting](../power-16/docs/troubleshooting.md) |

Problems with the login or the web page are in the [troubleshooting guide for Console Server 16](../console-server-16/docs/troubleshooting.md#login-and-web-page),
also for the other boards.

## About these documents

- The screenshots show the real web interface with made-up names, addresses and readings.
- The original software designs are in [`superpowers/`](superpowers/). They use the folder names from before the folders were rearranged.
- [`build.md`](build.md) and [`firmware.md`](firmware.md) here only point to the new place: the release pages link to them.
