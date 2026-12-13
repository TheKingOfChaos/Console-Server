# Raspberry Pi software

Sets up the Pi as the console server: conserver on every RS-232 jack, stable port names, and a
housekeeping logger. Tested on a Pi 4 with Raspberry Pi OS (Debian 13 trixie), board 1 Rev B.

## Install

From the repo root on your PC:

```
scp -r pi tools/hk_status.py admin@<pi>:console-setup/
ssh -t admin@<pi> sudo sh console-setup/pi/setup.sh
```

The script is safe to run again. Reboot only if it changed `/boot/firmware/config.txt`.

## What it sets up

| Part | What it does |
|---|---|
| Packages | conserver-server/-client, i2c-tools, git, tio, picocom, screen, python3-serial |
| `config.txt` | `enable_uart=1`, UPDI UART (`uart5` on Pi 4, `uart4-pi5` on Pi 5), software I2C on GPIO2/3 (REV-C-NOTES.md) |
| `99-console-server.rules` | `/dev/rs232/b<board>p<jack>`, e.g. `b1p01` = board 1 jack P01. Keyed on the FT4232H EEPROM serial `HUB<board>-P<cluster>` and channel, so names follow the jack. |
| `conserver.cf` | 48 consoles `b1p01`…`b3p16`, 9600 8N1, every port logged to `/var/log/conserver/<name>.log`. Ports on boards that are not chained show as `down`. |
| `console-hk.timer` | every 5 min logs the MCU readings of boards 1–3 (0x30–0x32) to the journal |
| `hk-status`, `pymcuprog` | on the PATH, in `/usr/local/bin` |

## Using it

SSH into the Pi, then:

```
console -u                 # list ports and who is on them
console b1p05              # connect to jack P05 on board 1
console -s b1p05           # watch only (spy)
```

Inside a session: `Ctrl-E c .` disconnects, `Ctrl-E c l 1` sends a break, `Ctrl-E c ?` lists the rest.
Several people can be on one port; one has write access at a time (`Ctrl-E c f` takes it).

Other baud rates: edit the line in `/etc/conserver/conserver.cf`, e.g.

```
console b1p03 { include rs232; device /dev/rs232/b1p03; baud 115200; }
```

then `sudo systemctl reload conserver-server`. Put the change in `pi/conserver.cf` too, or the next setup run puts back 9600.

Housekeeping: `hk-status` (board 1), `hk-status 0x31` (board 2), `journalctl -t console-hk` for the history.
Program the ATtiny from the Pi: `pymcuprog -t uart -u /dev/ttyAMA5 -d attiny3216 ping` (Pi 4).

Access is local only: conserver listens for clients from 127.0.0.1 and trusts them, so SSH is the only gate.
