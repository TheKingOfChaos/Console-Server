# LibreNMS

LibreNMS can show the voltages, supplies, console ports and power outputs of your console servers, and send you an alert when something is wrong.

![Console servers in LibreNMS](diagrams/librenms.svg)

> **Tested** with LibreNMS 26.12.2 and a simulated console server. Not yet with a real one.

## Install

**Do the LibreNMS part first.** An updated console server says that it is a console server and no longer Linux. A LibreNMS without these files then shows it
as *Generic*, or as an RF-Power-Monitor if it only knows that one.

### 1. Copy the files into LibreNMS

On the LibreNMS server, in a copy of this repository:

```
L=/opt/librenms
sudo cp librenms/os_detection/consoleserver.yaml $L/resources/definitions/os_detection/
sudo cp librenms/os_discovery/consoleserver.yaml $L/resources/definitions/os_discovery/
sudo mkdir -p $L/mibs/consoleserver
sudo cp pi/snmp/TKOC-CONSOLE-SERVER-MIB.txt $L/mibs/consoleserver/TKOC-CONSOLE-SERVER-MIB
sudo cp librenms/images/os/consoleserver.svg $L/html/images/os/
sudo cp librenms/images/logos/consoleserver.svg $L/html/images/logos/
sudo cp -r librenms/plugins/ConsoleServer $L/app/Plugins/
sudo chown -R librenms:librenms $L/mibs/consoleserver $L/app/Plugins/ConsoleServer
sudo -u librenms sh -c "cd $L && ./lnms config:clear"
```

- **Updating from an older version:** replace `mibs/consoleserver/` too (the second `cp` above), because the MIB has a new table for the power outputs. Then run `alert_rules.py` again (step 4) for the new rule.
- **Do not skip the last line.** LibreNMS remembers the old list of devices until you run it.
- The plugin line is optional. It adds a **Switch** box with the switch and port the console server is plugged into.
- **LibreNMS in Docker:** the paths are the same inside the container. Mount the files there, or they are gone when the container is made again.

### 2. Update the console server

[Update it](pi-install.md#update), then turn on SNMP under **Settings → SNMP**. Use v3 if you can.

### 3. Add it to LibreNMS

**New:** Devices → Add Device, with the same v3 user or community.

**Already there:** run the discovery once, on the LibreNMS server:

```
sudo -u librenms sh -c "cd /opt/librenms && ./lnms device:discover <name or address>"
```

The operating system changes to **TKOC Console Server**.

### 4. Make the alert rules

Make an API token in LibreNMS as an administrator, and save it in a file. Then run this on any PC:

```
python3 librenms/alert_rules.py --url https://librenms.example.net --token-file token.txt --dry-run     # only shows
python3 librenms/alert_rules.py --url https://librenms.example.net --token-file token.txt
```

It makes a device group and eleven rules. New console servers join the group by themselves. Run it again after an update of this repository: it changes only what
is different.

**The rules show alerts in LibreNMS, but send nothing yet.** Set up an alert transport (mail, chat) in LibreNMS and use it for these rules.

If you also use LibreNMS's own rules for all devices, one fault can give two alerts. `--exclude-boards-from-global` prevents that. Try it with `--dry-run` first.

## What you see

![Sensors of a console server with faults](img/librenms-sensors.png)

This one has faults: 5 V too low and one 24 V supply gone on board 2, one port missing, and a hot Pi.

| Sensor | Values |
|---|---|
| Console ports | `ok`, `someDown`, `serviceDown`; how many are open and in use |
| Board | `ok`, `problem`, `notAnswering` |
| 24 V, 5 V, 3.3 V of each board | state, voltage and current |
| 24 V supplies (Rev D, Console Server 48 and 32) | `ok`, `lost` when one of the two is gone |
| 24 V input (Rev D, Console Server 48 and 32) | current and power |
| Measuring | `bad` when a measuring chip on the board does not answer |
| Raspberry Pi | temperature, and `underVoltage` when it gets too little |
| Power Switch 16 and 32 | state, 24 V, current of inputs A and B (A to D on Power Switch 32), outputs that are on, current limit, state of each output with its name (`on`, `off`, `offAlert`) |
| Age of the readings | seconds. More than 300 means that they have stopped |

- A value the board does not have is left out. Rev B has no 24 V input meter, for example.
- **Inventory** has the boards with revision, firmware and serial number.
- Processor, memory, storage, network traffic and the switch neighbour work as for other Linux devices.

## Alerts

![The alert rules](img/librenms-alert-rules.png)

| Rule | Level | Do |
|---|---|---|
| device down | critical | check power and network |
| board not answering | critical | [Troubleshooting](../console-server-16/docs/troubleshooting.md) |
| 24 V supply lost | critical | the board runs on the other supply. Check the one that is gone, and its fuse |
| voltage out of range | critical | [messages from the board](../console-server-16/docs/troubleshooting.md#messages-from-the-board) |
| console service down | critical | `systemctl status conserver-server` |
| console ports missing | warning | a USB cable, or a board without power |
| power board fault | critical | troubleshooting for [Power Switch 16](../power-16/docs/troubleshooting.md) or [32](../power-32/docs/troubleshooting.md) |
| power input at its limit | warning | no more outputs can be turned on. Move something to the other input |
| power output off | critical | an output ticked *Alert on fault* has no power: current limit, relay driver, or a dead output; see the troubleshooting for [Power Switch 16](../power-16/docs/troubleshooting.md) or [32](../power-32/docs/troubleshooting.md) |
| Raspberry Pi too hot | warning, over 82 °C | check the fan and the air |
| readings stopped | warning | `journalctl -u console-snmp` |

*Power output off* is off by default for every output. Tick **Alert on fault** for an output on the Power setup page of the console server to get it. It alerts only when the board wants the output on and it has no power, not when someone turns it off.
It waits until the board has had time to turn its outputs on one by one after a power cut: at least 3 readings in a row
(2 minutes or more), longer with a long *wait after a power cut* or *time between two outputs* on the Power setup page
(up to 16 readings with the maximums, 255 s and 10 s).

LibreNMS asks every 5 minutes, and the readings are up to a minute old. So an alert can come about 6 minutes after the fault, and a short fault between two
questions is not seen. The console server sends no SNMP traps.

A board that was already silent when the Pi started is not known, so it gives no *board not answering*. Board 1 is the exception: it must always be there.
The same goes for power boards, without an exception: a Power Switch that stops answering shows as not answering until
console-snmp.service starts again (a reboot or `setup.sh`), and then leaves LibreNMS until it answers again. Pressing
**Remove** on the Power page takes it out of LibreNMS at once.

## It does not work

| Problem | Do |
|---|---|
| Shown as *Generic* or *Linux* | step 1, with `config:clear`, then discover again |
| Shown as RF-Power-Monitor | the same. `consoleserver.yaml` is missing in `os_detection/` |
| Right name, but no sensors | on the Pi: `systemctl status console-snmp` and `journalctl -u console-snmp` |
| No answer at all | is SNMP on, and is the LibreNMS server in the list of allowed networks? |
| The page of the device gives an error | take the **Switch** box away: Settings → Plugins, and disable ConsoleServer |

Read the values without LibreNMS:

```
snmpwalk -v2c -c <community> <address> .1.3.6.1.4.1.63050.100
```

## Try it without a console server

`simulate.py` answers as a console server with two boards and a Power Switch 16. It needs `snmpd`, but no administrator rights:

```
python3 librenms/test/simulate.py --port 1161                       # all well
python3 librenms/test/simulate.py --port 1162 --fault supply        # the picture above. Also: silent, old
```

Add it to LibreNMS with community `demo-comm1` and the port you chose.
