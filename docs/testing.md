# Testing

![How it is tested](diagrams/test-layers.svg)

## What is tested

| Layer | Covers | Last run |
|---|---|---|
| Pi software | login, roles, lockout, directory, port names, SSH, terminals, settings, root helper, certificates, power outputs, settings from a file, readings for SNMP, web scripts | 2026-12-31: 997 tests passed |
| LibreNMS files | numbers against the MIB, alert rules, and a simulated console server with a real `snmpd` | 2026-12-31: 29 tests passed; the one with a real `snmpd` last ran on 2026-12-27. Also tried by hand in LibreNMS 26.12.2 |
| Ansible role | the real `ansible-playbook` with a simulated Pi: check, install, second run, errors, no passwords in the output | 2026-12-27: 9 tests passed with ansible-core 2.16, 2.19 and 2.21 |
| Firmware, 16-port | lost supply, board revision, hub memory, board and serial number | 2026-12-31: about 38,900 checks passed |
| Firmware, Console Server 48 and 32 | the same for their own hub and board | 2026-12-31: about 33,000 checks passed |
| Firmware, Power Switch 16 and 32 | order, delays, limits, commands, saved state, power cut | 2026-12-31: about 205,000 checks passed |
| Boards | KiCad's electrical and design rules, and the schematic against the design. Power Switch 16 and 32: the 230 V distances | 2026-12-31: no errors on Rev C1, Rev D, Console Server 48 and 32, Power Switch 16 and 32. Rev C1 and Rev D have warnings, mostly about printed text and the KiCad libraries |
| Order files | compared with the board each time they are written | with every export |

There is no automatic test on GitHub. Run the tests before you commit.

## Run them

**Pi software**, on Linux:

```
cd pi/web
python3 -m venv ~/venv-console && ~/venv-console/bin/pip install -r requirements-dev.txt
~/venv-console/bin/python -m pytest -q
~/venv-console/bin/python -m pytest -q tests/test_power.py      # only one file
```

**Ansible role**, in the same environment:

```
~/venv-console/bin/pip install ansible-core
PATH=~/venv-console/bin:$PATH python -m pytest -q ansible/tests      # from the top folder, about 3 minutes
```

**LibreNMS files**, in the same environment, with `snmpd` and `snmp` from Debian:

```
~/venv-console/bin/python -m pytest -q librenms/test      # from the top folder
```

**Firmware**, needs only `make` and `gcc`:

```
make -C console-server-16/firmware/housekeeping test
make -C console-server-48/firmware/housekeeping test
make -C power-16/firmware test
```

**Boards**, needs KiCad 10:

| Board | Command, in the folder of the product |
|---|---|
| Console Server 48 | `tools/erc.sh`, `tools/drc.sh console-server-48.kicad_pcb`, `python3 tools/open_nets.py`, `python3 tools/pairs.py` |
| Console Server 32 | `tools/run.sh erc.sh`, `tools/run.sh drc.sh console-server-32.kicad_pcb`, `tools/run.sh open_nets.py`, `tools/run.sh pairs.py` |
| Power Switch 16 | `tools/erc.sh`, `tools/drc.sh power-16.kicad_pcb`, `python3 tools/measure.py` |
| Power Switch 32 | `tools/erc.sh`, `tools/drc.sh power-32.kicad_pcb`, `python3 tools/measure.py` |
| Console Server 16 | open the project in `rev-C1/` or `rev-D/` and run the electrical and design rule checks in KiCad |

**Documents**: `python3 tools/check_links.py` finds broken links between them.

## On hardware

| | State |
|---|---|
| Console Server 16 Rev B with a Raspberry Pi 4 | one board, running |
| Firmware 0x07 of Console Server 16 | not on a board yet |
| Firmware of Console Server 48 and 32 (0x03), and of the power switches (0x01) | not on a board yet |
| Raspberry Pi 5 | not tested |
| Console Server 16 Rev C1 and Rev D, Console Server 48, Console Server 32, Power Switch 16, Power Switch 32 | **not built** |

For a new board, the build guide says what to measure at each step: [16](../console-server-16/docs/build.md), [48](../console-server-48/docs/build.md), [32](../console-server-32/docs/build.md),
[Power Switch 16](../power-16/docs/build.md), [Power Switch 32](../power-32/docs/build.md).

Two scripts test real ports from a PC, with the board's USB cable in the PC. They need Python with `pyserial`:

| Script in `pi/tools/` | Does |
|---|---|
| `loopback_test.py` | 16-port board: sends and receives on every port with loopback plugs (pin 3 to 6) |
| `console_peek.py COM49` | presses Enter on one port and shows what the device answers |

## What no test covers

- the readings for SNMP and LibreNMS on a real Pi: the console server was simulated
- the Ansible role on a real Pi: `setup.sh` and the system commands are simulated in its tests
- the CH348L driver on a real Pi, also after a kernel update
- the relays of Power Switch 16 and 32 with real equipment. They can weld together at the switch-on current.
- heat, noise (EMC) and electrical safety: calculated or designed for, not measured
- the parts of the firmware that touch the chip (`main.c`)
- the USB-C sockets J26 and J27 of Console Server 48 and 32: 5 V, the current limit and the data
- long cables, more than one Power Switch 16 on the same I²C cable, and Power Switch 32, which is two of them
