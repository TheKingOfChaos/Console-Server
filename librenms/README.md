# LibreNMS files

Make LibreNMS know the console servers. The guide is [docs/librenms.md](../docs/librenms.md).

| Here | What it is |
|---|---|
| `os_detection/`, `os_discovery/` | how LibreNMS recognises a console server, and its sensors |
| `images/` | the icon |
| `plugins/ConsoleServer/` | the **Switch** box on the device page (optional) |
| `alert_rules.py` | makes the alert rules |
| `test/simulate.py` | a made-up console server, to try LibreNMS without one |
| `test/test_librenms.py` | tests: `python3 -m pytest librenms/test` |

The MIB file is [`pi/snmp/TKOC-CONSOLE-SERVER-MIB.txt`](../pi/snmp/TKOC-CONSOLE-SERVER-MIB.txt).
