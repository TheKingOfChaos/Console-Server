# Documentation

![How the products fit together](diagrams/products.svg)

## The products

| | Console Server 16 | Console Server 48 | Console Server 32 | Power Switch 16 | Power Switch 32 |
|---|---|---|---|---|---|
| **Start here** | [Overview](../console-server-16/README.md) | [Overview](../console-server-48/README.md) | [Overview](../console-server-32/README.md) | [Overview](../power-16/README.md) | [Overview](../power-32/README.md) |
| Daily use | [User manual](../console-server-16/docs/user-manual.md) | [User manual](../console-server-48/docs/user-manual.md) | [User manual](../console-server-32/docs/user-manual.md) | [User manual](../power-16/docs/user-manual.md) | [User manual](../power-32/docs/user-manual.md) |
| Order | [Rev C1](../console-server-16/docs/rev-c1.md), [Rev D](../console-server-16/docs/rev-d.md) | [Ordering](../console-server-48/docs/ordering.md) | [Ordering](../console-server-32/docs/ordering.md) | [Ordering](../power-16/docs/ordering.md) | [Ordering](../power-32/docs/ordering.md) |
| Build and first start | [Build](../console-server-16/docs/build.md) | [Build](../console-server-48/docs/build.md) | [Build](../console-server-32/docs/build.md) | [Build](../power-16/docs/build.md) | [Build](../power-32/docs/build.md) |
| Connectors, jumpers, wiring | [Hardware](../console-server-16/docs/hardware.md) | [Hardware](../console-server-48/docs/hardware.md) | [Hardware](../console-server-32/docs/hardware.md) | [Wiring and box](../power-16/docs/wiring.md) | [Wiring and box](../power-32/docs/wiring.md) |
| Something does not work | [Troubleshooting](../console-server-16/docs/troubleshooting.md) | [Troubleshooting](../console-server-48/docs/troubleshooting.md) | [Troubleshooting](../console-server-32/docs/troubleshooting.md) | [Troubleshooting](../power-16/docs/troubleshooting.md) | [Troubleshooting](../power-32/docs/troubleshooting.md) |
| How it behaves in detail | [Reference](../console-server-16/docs/reference.md) | [Reference](../console-server-48/docs/reference.md) | [Reference](../console-server-32/docs/reference.md) | [Reference](../power-16/docs/reference.md) | [Reference](../power-32/docs/reference.md) |
| Firmware | [Firmware guide](../console-server-16/docs/firmware.md) | [Firmware](../console-server-48/firmware/housekeeping/README.md) | [the same as 48](../console-server-48/firmware/housekeeping/README.md) | [Firmware](../power-16/firmware/README.md) | [the same as 16](../power-16/firmware/README.md) |
| Find a part | [Parts map](../console-server-16/docs/parts.md) | [Parts list](../console-server-48/docs/parts.md) | [Parts list](../console-server-32/docs/parts.md) | [Parts list](../power-16/docs/parts.md) | [Parts list](../power-32/docs/parts.md) |
| Why it is made this way | [Rev D design record](../console-server-16/rev-D/README.md) | [Design notes](../console-server-48/docs/design.md) | [Design notes](../console-server-32/docs/design.md) | [Design notes](../power-16/docs/design.md) | [Design notes](../power-32/docs/design.md) |
| Change it | [Development](../console-server-16/docs/development.md) | [Development](../console-server-48/docs/development.md) | [Development](../console-server-32/docs/development.md) | [Development](../power-16/docs/development.md) | [Development](../power-32/docs/development.md) |

Problems with the login or the web page are in the [troubleshooting guide for Console Server 16](../console-server-16/docs/troubleshooting.md#login-and-web-page),
also for the other boards.

## The Raspberry Pi

The same software runs with all the boards.

| I want to… | Read |
|---|---|
| install the software on the Pi | [Installation](pi-install.md) |
| watch the console servers and get alerts | [LibreNMS](librenms.md) |
| install and set up one or many with Ansible | [Ansible](pi-ansible.md) |
| open a console port, or switch a power output | [User guide](pi-user-guide.md) |
| manage users, network, certificates, SNMP, backups | [Administrator guide](pi-admin-guide.md) |
| change the software, or see how it works | [How the software works](pi-architecture.md) |
| look up every detail of the setup | [Pi reference](../pi/README.md) |

## The whole project

| Document | Contents |
|---|---|
| [Testing](testing.md) | what is tested, how to run it, and what is not tested |
| [Diagrams](diagrams/README.md) | all drawings, and how to change them |
| [Changelog](../CHANGELOG.md) | what changed, and when |
| [Security](../SECURITY.md) | known limits, and how to report a problem |

## About these documents

- The screenshots show the real web interface with made-up names, addresses and readings.
- The original software designs are in [`superpowers/`](superpowers/). They use the folder names from before the folders were rearranged.
- [`build.md`](build.md) and [`firmware.md`](firmware.md) here only point to the new place: the release pages link to them.
