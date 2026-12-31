# Console Server 32: troubleshooting

Start with `hk-status` on the Pi. For logins, the web page and the ports themselves, see the
[general troubleshooting](../../console-server-16/docs/troubleshooting.md#a-console-port).

## Power

| You see | Check |
|---|---|
| No LEDs at all | 24 V on J10 and its polarity, F3 (A) or F4 (B), then F2 |
| A OK or B OK is off | that supply, its wire, then F3 (A) or F4 (B) |
| A OK and B OK are on, 24V is off | F2 |
| Only 24V and MCU are on | jumpers J11 and J12 |
| 5V is on, PI 5V is off, with a Pi fitted | TP39 has 5 V but TP7 does not: Q1 or U43 |
| The Pi restarts or reports under-voltage | TP3 against TP39, and TP39 against TP7 |
| F2 has blown | a short circuit, or more than 0.5 A of fans. Fit a 3 A fuse for 63 V: JFC1206-1300FS. |

## USB and ports

| You see | Check |
|---|---|
| `hk-status`: no answer from 0x30 | ATtiny programmed? LED D12 flashing? Was the Pi restarted after the installation? |
| `lsusb` does not show `0424:2517` | USB cable from J1, jumper J13, LED HUB. ATtiny programmed? It sets up the hub. |
| The hub is there, but not four `1a86:55d9` | jumpers J31–J34 and the PWR LEDs. Then `hk-status`: the USB hub memory must be `ok`. If it is `foreign`, run `hk-status 0x30 write-hub`. |
| Four chips, but no `/dev/ttyCH9344USB0` | the driver: `dkms status`, then `sudo sh ch348-driver.sh` again |
| **All 32 ports are gone after a system update** | the driver was not built for the new kernel. The same two commands. |
| `/dev/ttyCH9344USB0` is there, but `/dev/rs232-32` is empty | `hk-status`: the USB hub memory must be `ok`. Then run `setup.sh` again. |
| `hk-status` says Console Server 48 instead of 32 | pins 6 and 7 of U41: they must be joined. Check the solder joint of both pins. |
| A device in J26 or J27 is not found, but the console ports work | the hub memory: `hk-status` must say `ok`. Older settings leave these sockets off: program firmware 0x03 or later. Then try another cable. |
| A device in J26 or J27 has no power | it needs a USB-C cable or a USB-C plug adapter that asks for power. Jumper J13 for J27. Is the device a short circuit, or does it take more than 1.7 A? |
| 8 ports in a row are missing | the jumper, PWR LED and USB LED of [that group](hardware.md#console-ports) |
| One port does not work | loopback plug, pin 3 to 6 |
| Odd characters | the speed. 7 data bits and speeds under 1200 baud do not work on this board. |
| All ports hang | Housekeeping page → **Reset board** |

## Messages

They mean the same as on the [16-port boards](../../console-server-16/docs/troubleshooting.md#messages-from-the-board). The current sensors have other names here: `INA5_FAIL` is U47, `INA33_FAIL`
is U48 and `INA24_FAIL` is U49.
