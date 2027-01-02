# Changelog

What changed, newest first. The boards have revisions and the firmware has numbers. The Pi software has no version number, so it is listed by date.

Finished files for the console servers and power switches are on the [releases page](https://github.com/TheKingOfChaos/Console-Server/releases).

## 2027-01-02

### Added
- **"Alert on fault" tick box for each power output** on the Power setup page (admin). Off by default. When ticked, LibreNMS alerts if the board wants the output on but it has no power.
- **Each power output in LibreNMS**: a state sensor per output (`on`, `off`, `offAlert`) with its name, grouped under its Power Switch, and the alert rule *power output off*. After updating, replace `mibs/consoleserver/` in LibreNMS and run `librenms/alert_rules.py` again (see [LibreNMS](docs/librenms.md)).
  An output must be off by fault for at least 3 readings in a row (2 minutes or more) before it alerts; longer on a board with a long wait after a power cut or a long time between two outputs, so the normal one-by-one turn-on after a power cut never alerts.

### Changed
- **A silent Power Switch leaves SNMP and LibreNMS after the Pi restarts.** Before, a power board that was known once stayed *not answering* for ever, also after a reboot. Now it shows as not answering only until console-snmp.service starts again (a reboot or `setup.sh`), and **Remove** on the Power page takes it out at once. It comes back as soon as it answers.

## 2027-01-01

### Added
- **Estimated cost** on the page of every board, without the Raspberry Pi, for 5 and 10 boards. `tools/board_cost.py` calculates it again with new prices.
- `CLAUDE.md`: the rule that documents and diagrams are updated together with every change. `tools/check_links.py` checks the links between the documents.

## 2026-12-31

### Added
- **USB-C sockets for your own devices: one on Console Server 48 (J26), two on Console Server 32 (J26 and J27).** At the rear edge, USB 2.0, 5 V 0.5 A each. New order files, 3D files and parts lists.
  Boards ordered with older files do not have them.
- **Firmware 0x03 for Console Server 48 and 32**, for these sockets. Run `setup.sh` on the Pi again too: on the 32, a serial adapter in J27 must not get the name of a console port.
- **Releases** with the order files, 3D models and firmware of [Console Server 48 Rev A](https://github.com/TheKingOfChaos/Console-Server/releases/tag/console-server-48-rev-A), [Console Server 32 Rev A](https://github.com/TheKingOfChaos/Console-Server/releases/tag/console-server-32-rev-A), [Power Switch 16 Rev A](https://github.com/TheKingOfChaos/Console-Server/releases/tag/power-switch-16-rev-A) and [Power Switch 32 Rev A](https://github.com/TheKingOfChaos/Console-Server/releases/tag/power-switch-32-rev-A).
- **Console Server 32**: 32 ports on one board. It is Console Server 48 without ports 33 to 48. Board, order files, 3D files and guides.
- **Firmware 0x02 for Console Server 48 and 32**: one file for both, `housekeeping-48-32.hex`. It finds out which board it is on. It replaces `housekeeping-48.hex`.
- Pi software knows Console Server 32: port names, web pages, `hk-status`, SNMP and serial numbers `TKOC-32-…`.
- **Power Switch 32**: 32 switched 230 V outputs on one board. Board, order files, 3D files and guides.
- **Power page and `power-switch`** show a Power Switch 32 as one board with outputs 1 to 32. It needs the new firmware file `power-switch-32.hex` in both of its chips. The file for Power Switch 16 is unchanged.
- SNMP and LibreNMS: the current of inputs C and D. Copy the MIB and `os_discovery/consoleserver.yaml` to LibreNMS again.
- Pictures of the web pages of Console Server 48, Console Server 32 and Power Switch 32 in the guides.

### Changed
- **Console Server 32 is 45 mm shorter: 265 × 155 mm instead of 310 × 155 mm.** The empty strip to the right of the RJ45 blocks is gone. The two right corner slots moved from 305 to 260 mm, so they no longer match those of Power Switch 32. The slot H9 at the rear edge is gone, as it would be only 25 mm from a corner slot.
  The circuit is the same. New order files and 3D files.
- **Console Server 48: the memory of the USB hub (U44) is now 24C02/TR (C316692)**. JLCPCB had only 6 pieces left of 24LC02B-I/SN. Either part works on the board.
- **Console Server 16, Rev C1 and Rev D: the memory of the USB hub (U20) is now 24C02/TR (C316692) too.** Only the parts lists and the schematic changed: the Gerber files and the firmware are the same. Rev B keeps the old part.
- Console Server 48 and 32: the title blocks of the schematics now say Rev A. They said Rev D, from the 16-port board. The circuit is the same.
- Power Switch 32: a line in the title blocks of the schematic said Power Switch 16. The circuit is the same.
- **Console Server 48: the 24 V input is now at the rear edge**, beside the fan headers and the plugs of the Pi. Its fuses, supply diodes and noise filter moved with it, and so did fan headers J24 and J25.
  Do not use order files made before this date for a box that needs the wires at the back.

## 2026-12-27

### Added
- **SSH keys** for local users: log in to the console ports without typing a password. Under **Account → Manage keys**.
- **Ansible**: install the software and set up users, SSH keys, ports, SNMP, LDAP, LLDP and time servers from files. See [the guide](docs/pi-ansible.md).
- **LibreNMS** and other SNMP systems: voltages, currents, lost supplies, console ports and Power Switch 16, with ten alert rules. See [the guide](docs/librenms.md).
- `console-web-admin export` and `apply`: the same settings as text, from the shell of the Pi.

### Changed
- **Power** is in the menu only when a Power Switch 16 has been found.
- SNMP presents the device as a console server, not as Linux (`sysObjectID`). Add the files to LibreNMS **before** you update the Pi.
- `console-web-admin reset-password` also logs the user out of the web page.

## 2026-12-26

### Added
- **Console Server 48**: 48 ports on one board with six CH348L. Board, order files, 3D files, guides, and its own firmware **0x01**.
- **Power Switch 16**: add-on with 16 switched 230 V outputs. Board, order files, 3D files, guides and firmware.
- Pi software: the CH348L driver, port names and pages for Console Server 48.
- Pi software: the **Power** page and the `power-switch` command.
- Parts maps and parts lists for Rev C1 and Rev D.
- For every product: user manual, reference, development guide and editable diagrams. For the project: testing guide, this changelog and a security page.
- The [MIT license](LICENSE).
- Security problems can be reported [privately on GitHub](SECURITY.md#report-a-problem).

### Changed
- One folder for each product. `rev-B/`, `rev-C1/`, `rev-D/` and `firmware/` are now in `console-server-16/`, and the command line tools of the Pi in `pi/tools/`.

### Security
- Web page: requests over 256 KB are refused before they are read. A very large one could use up the memory of the Pi, without a login (CVE-2026-42561).
- SSH: a special connection from a user with a login could freeze SSH and the web page (CVE-2026-62949). It is now closed.
- Debian 13 has not fixed these two, so [update the console software](docs/pi-install.md#update).

### Fixed
- **Rev C1 and Rev D: the Pi's 5 V ran through one thin trace.** Do not use order files made before this date. See
  [Rev C1](console-server-16/docs/rev-c1.md#5-v-and-24-v-copper-fixed-2026-12-26).

## 2026-12-25

### Added
- **Rev D**: two 24 V supplies, with LEDs and a warning when one is lost.
- **Rev C1**: Rev C with a resistor that tells the firmware which board it is.
- Firmware **0x04**: watches the two supplies of Rev D and finds out the board revision.
- Firmware **0x05**: knows Rev C1 from its resistor.
- Firmware **0x06**: sets up the USB hub by itself, and the board number can be set with a command.
- Firmware **0x07**: a serial number that can be set once.
- Web page: board numbers and serial numbers, logo and colours.
- Guides for Rev C1, Rev D and the Pi software.

## 2026-12-23

### Added
- Certificates: your own DNS servers for the DNS methods.

### Fixed
- SNMP communities of 6 characters are accepted.

## 2026-12-15

### Added
- Certificates from Let's Encrypt and other ACME servers, renewed by themselves.
- NTP servers on the Settings page.

## 2026-12-14

### Added
- **SSH straight to a port**: 3001 to 3048, only for connected boards.
- **Rev C**: connectors for a fan and I²C modules. Replaced by Rev C1 before any board was made.

### Changed
- The ports are called serial1 to serial48.

## 2026-12-13

### Added
- **Raspberry Pi software**: conserver, fixed port names, board readings in the log.
- **Web page**: users and roles, directory login (LDAP), consoles in the browser, status, housekeeping, network, SNMP, LLDP and certificate.
- Firmware **0x02**: 24 V current. Firmware **0x03**: the board revision can be marked in the chip.

## 2026-12-12

### Added
- Firmware **0x01** for the ATtiny, and `hk-status`.
- **Rev B** is running with a Raspberry Pi. The first tests showed that its switch Q1 does not turn on, so the Pi's 5 V is too low. Corrected in Rev C.

## 2026-10-31

### Added
- **Rev B**: 150 × 155 mm, jumpers to start one section at a time, LEDs for the voltages, current measurement, 24 V terminal.

## 2026-10-11

### Added
- **Rev A**: the first design. Never built.
