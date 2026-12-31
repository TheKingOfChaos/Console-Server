# Troubleshooting

Start with `hk-status` on the Pi. If the board answers and its status is `-`, power is fine and the problem is in USB, the cable or
the settings.

For power and USB on Console Server 48 and 32, use the page for [48](../../console-server-48/docs/troubleshooting.md) or [32](../../console-server-32/docs/troubleshooting.md): the part numbers here are not the same there.

## Power

| You see | Check |
|---|---|
| No LEDs at all | 24 V on J10 and its polarity, then F2. Rev D: F3 and F4 too. |
| Only 24V and MCU are on | jumpers J11 and J12 |
| 5V is on, PI5V is off, with a Pi fitted | TP39 has 5 V but TP7 does not: Q1 or U19 |
| The Pi restarts, or the web page shows UNDER-VOLTAGE | TP39 against TP7. More than 50 mV means that Q1 is not switched on. This is the known Rev B fault. |
| Rev D: LED A or B is off | that supply, its wire, then F3 (A) or F4 (B) |
| One board is dead and the others work | F2 on that board |
| All boards are dead | the supply, its fuse, or a short on the chain |

## Boards and USB

| You see | Check |
|---|---|
| `hk-status`: no answer from 0x30 | ATtiny programmed? MCU LED flashing? Was the Pi restarted after the installation? |
| Board 2 does not answer at 0x31 | `hk-status list`: does it still have number 1? Are J8 and J9 pushed fully together? |
| Two boards answer wrongly | the same [board number](hardware.md#board-number) twice. `hk-status list` shows it. |
| `lsusb` shows no hub | USB cable from J1, jumper J13, hub LED. ATtiny programmed with firmware 0x06? It sets up the hub. |
| `lsusb` shows the hub but no FT4232H | jumpers J14–J17. Then `hk-status`: the USB hub memory must be `ok`. |
| The FT4232H are there, but `/dev/rs232` is empty | `hk-status`: the USB hub memory must be `ok`. If it is `foreign`, run `hk-status 0x30 write-hub`. |
| Only four ports are missing | the jumper and LED of that FT section |
| Status page: `3 of 4 ports` | "ports" are the four FT sections here. One is missing. |
| All ports of a board hang | Housekeeping page → **Reset board** |

Useful commands:

```
lsusb
ls -l /dev/rs232
i2cdetect -y 1          # shows 30, 31 and 32
systemctl status console-web conserver-server
```

## A console port

| You see | Check |
|---|---|
| Nothing on the screen | press Enter. Then the cable: an ordinary **straight** network cable, in the device's *console* port. |
| Odd characters | the speed, on the Ports page |
| You can read but not type | your role is Viewer, or someone else has write access: **Take write access** |
| `down` on the Ports page | is the device under `/dev/rs232`? See above. |
| It works on one jack and not on another | loopback plug (pin 3 to 6). What you type must come back. |
| Nothing works with a rollover cable | the board already crosses the wires. Use a straight cable. |

## Login and web page

| You see | Do |
|---|---|
| The browser warns about the certificate | normal with the self-signed one. See [Certificate](../../docs/pi-admin-guide.md#certificate). |
| Too many failed attempts | wait 15 minutes, or `sudo systemctl restart console-web`, which logs everyone out |
| Forgotten Admin password | `sudo console-web-admin reset-password admin` on the Pi |
| LDAP users cannot log in | **Test** on the LDAP page. A local Admin always works. |
| The page does not open | `systemctl status console-web`, then `journalctl -u console-web -n 50` |
| The page does not open after an address change | wait for the rollback time (120 seconds unless you changed it), then use the old address |
| SSH: connection refused on 3017 | board 2 is not connected. Only connected boards listen. |
| SSH warns that the host key has changed | expected after a new installation without restoring the backup. Otherwise find out why first. |

## Messages from the board

From `hk-status`, the Housekeeping page and `journalctl -t console-hk`:

| Message | Means | Do |
|---|---|---|
| `V24_LOW` | 24 V is, or was, below 20 V | check the supply and its load, then **Clear alert** |
| `V24_HIGH` | above 28 V | set the supply lower |
| `V5_BAD` | 5 V is outside 4.75–5.35 V | jumper J11, or too much load. Normal while J11 is off. |
| `V33_BAD` | 3.3 V is outside 3.135–3.465 V | jumper J12. Normal while J12 is off. |
| `INA5_FAIL`, `INA33_FAIL`, `INA24_FAIL` | a current sensor does not answer | U23, U24 or U35. The ports still work. |
| `PWR_IMPLAUSIBLE` | more power out than in | one of the current readings is wrong |
| `FEED_LOST` | Rev D: a 24 V supply has disappeared | the supply, its breaker, F3 or F4 |
| `ALERT` | an alert is stored | read the other messages, then **Clear alert** |
| `RESET_REQ` | the Pi holds the reset line high | GPIO17 on the Pi |
| `the mark does not match the board` | the board was marked as another revision | mark it again: [`make rev-c` or `make rev-d`](../firmware/housekeeping/README.md#marking-the-board-revision-userrow) |

## Ask for help

Open an [issue](https://github.com/TheKingOfChaos/Console-Server/issues) with the board revision, the output of `hk-status` and
`console -u`, and what you did. Remove names, addresses and passwords first. The repository is public.
