# Console Server 16: user manual

For the person who looks after a console server that is already running. Opening a port and typing in it is in the
[user guide](../../docs/pi-user-guide.md). A new board is in [Build and first start](build.md).

## What is connected to what

![System overview](diagrams/system-overview.svg)

| Board | Jacks | Port names | SSH ports |
|---|---|---|---|
| 1 | P01–P16 | serial1–serial16 | 3001–3016 |
| 2 | P01–P16 | serial17–serial32 | 3017–3032 |
| 3 | P01–P16 | serial33–serial48 | 3033–3048 |

Use an ordinary **straight** network cable to a console port with the Cisco pinout. No rollover cable.

## Is everything fine?

**On the board:**

| LED | Normal |
|---|---|
| MCU, right of the Pi | one short flash a second |
| 24V, 5V, 3V3, MCU on the left edge | on. On a board without a Pi, 5V is off if J11 is not fitted. |
| PI5V | on, on the board with the Pi |
| Hub, and the four under J14–J17 | on |
| A and B, Rev D only | on for each 24 V supply that you have connected |

**On the web page:** **Status** shows the ports of every board, **Housekeeping** the voltages. Problems are red.

**In the shell of the Pi:** `hk-status`, and `hk-status 0x31`, `0x32` for boards 2 and 3. `status: -` means no problem.

## When there is a warning

The MCU LED flashes fast when the 24 V is, or was, too low. It keeps flashing until somebody clears it.

1. Read the message on the Housekeeping page, and look it up in [Troubleshooting](troubleshooting.md#messages-from-the-board).
2. Find the cause: the supply, its fuse, the wires.
3. Press **Clear alert**.

`FEED_LOST` means that one of two 24 V supplies on a Rev D board is gone. The board runs on the other one. The LED does not flash fast for this. It is on the
Housekeeping page and in the log: `journalctl -t console-hk -p warning`.

**Nobody gets a message by itself.** Add the console server to [LibreNMS](../../docs/librenms.md), or let your log system watch for warnings from `console-hk`.

## Restart a board

| What hangs | Do |
|---|---|
| one port | **Take write access**, then close and open it again |
| all ports of one board | Housekeeping → **Reset board**. Its 16 ports drop for a few seconds. |
| everything | restart the Pi: `sudo reboot`. The connected devices are not affected. |

## Turn it off

1. `sudo poweroff` on the Pi, and wait half a minute.
2. Switch off the 24 V. All supplies, if there are two.

Without step 1 the memory card can be damaged.

## Update the firmware

You need it only when the [changelog](../../CHANGELOG.md) names something you want. The program is in [Firmware guide](firmware.md#program-it). Do it when nobody
uses the ports.

The board number, the serial number and the revision mark survive an update.

## Replace a board

1. Note its board number: `hk-status list`.
2. [Turn it off](#turn-it-off). Mark every cable with its jack.
3. Move the jumpers. A new board also needs [firmware](firmware.md#program-it), before it is used.
4. Connect the new board and switch on. If you have more than one board, two of them can now have number 1. That is fine for the next step.
5. Give it the [old number](hardware.md#board-number). The port names, labels and speeds then fit again.
6. [Test every port](build.md#7-test-every-port) you use.

A new Pi or memory card: see [Backup and restore](../../docs/pi-admin-guide.md#backup-and-restore).

## Now and then

| When | Do |
|---|---|
| every month | look for warnings: `journalctl -t console-hk -p warning` |
| every few months | update the Pi, and make a [backup](../../docs/pi-admin-guide.md#backup-and-restore) |
| once a year | tighten the 24 V screws, with the power off. Remove dust. |
| Rev D with two supplies, once a year | switch off supply A for a minute, then B. The board must keep running and show it. |
