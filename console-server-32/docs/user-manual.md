# Console Server 32: user manual

For the person who looks after a console server that is already running. Opening a port and typing in it is in the
[user guide](../../docs/pi-user-guide.md). A new board is in [Build and first start](build.md).

**No board has been built yet.** This page says how it is meant to work.

## What is connected to what

![System overview](diagrams/system-overview.svg)

Jack P01 is serial1 and SSH port 3001, P02 is serial2 and 3002, and so on to P32, serial32 and 3032.

- Use an ordinary **straight** network cable to a console port with the Cisco pinout. No rollover cable.
- The device must use 8 data bits and at least 1200 baud.

## Is everything fine?

**On the board:**

| LED | Normal |
|---|---|
| MCU (D12) | one short flash a second |
| 24V, 5V, 3V3, MCU, PI 5V, HUB | on |
| A OK, B OK | on for each 24 V supply that you have connected |
| PWR and USB of each port group | all eight on |

**On the web page:** **Status** shows how many of the four serial chips are found, **Housekeeping** the voltages. Problems are red.

![Housekeeping page](../../docs/img/web-housekeeping-32.png)

**Ports** has all 32 ports:

![Ports page](../../docs/img/web-ports-32.png)

**In the shell of the Pi:** `hk-status`. `status: -` means no problem.

## When there is a warning

The MCU LED flashes fast when the 24 V is, or was, too low. It keeps flashing until somebody clears it.

1. Read the message on the Housekeeping page, and look it up in
   [the list of messages](../../console-server-16/docs/troubleshooting.md#messages-from-the-board).
2. Find the cause: the supply, its fuse, the wires.
3. Press **Clear alert**.

`FEED_LOST` means that one of two 24 V supplies is gone. The board runs on the other one. The LED does not flash fast for this. It is on the Housekeeping page and
in the log: `journalctl -t console-hk -p warning`.

**Nobody gets a message by itself.** Add the console server to [LibreNMS](../../docs/librenms.md), or let your log system watch for warnings from `console-hk`.

## Restart

| What hangs | Do |
|---|---|
| one port | **Take write access**, then close and open it again |
| many ports | Housekeeping → **Reset board**. **All 32 ports drop for a few seconds**, and so does what is plugged into J26 and J27. |
| everything | restart the Pi: `sudo reboot`. The connected devices are not affected. |

## Turn it off

1. `sudo poweroff` on the Pi, and wait half a minute.
2. Switch off the 24 V. Both supplies, if there are two.

Without step 1 the memory card can be damaged.

## Updates

| Update | Watch out for |
|---|---|
| **The Pi's system** | a new Linux kernel needs the serial driver to be built again. That happens by itself, but **if it fails, all 32 ports are gone**. Try it on a spare Pi first. Afterwards check `dkms status`. |
| Console software | [Update](../../docs/pi-install.md#update) |
| Firmware of the ATtiny | [Program it](../../console-server-48/firmware/housekeeping/README.md#program-it), only with `housekeeping-48-32.hex`. The serial number survives. |

If the ports are gone: `sudo sh ch348-driver.sh`, see [Troubleshooting](troubleshooting.md#usb-and-ports).

## Replace the board

1. [Turn it off](#turn-it-off). Mark every cable with its jack.
2. Move the Pi and the jumpers. A new board also needs [firmware](../../console-server-48/firmware/housekeeping/README.md#program-it), before it is used.
3. Switch on. The port names, labels and speeds are on the Pi, so they still fit.
4. [Test every port](build.md#6-test-every-port) you use.

## Now and then

| When | Do |
|---|---|
| every month | look for warnings: `journalctl -t console-hk -p warning` |
| every few months | update the Pi as above, and make a [backup](../../docs/pi-admin-guide.md#backup-and-restore) |
| once a year | tighten the 24 V screws, with the power off. Remove dust, also from the fans. |
| with two supplies, once a year | switch off supply A for a minute, then B. The board must keep running and show it. |
