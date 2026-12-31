# Housekeeping firmware for Console Server 48 and 32 (ATtiny3216, U41)

Version **0x03**. **It has not run on a board yet.** Its logic for the supplies, the hub memory and the serial
number passes its PC tests (`make test`).

Ready to program: [`bin/housekeeping-48-32.hex`](bin/housekeeping-48-32.hex), **one file for [Console Server 48](../../README.md) and [Console Server 32](../../../console-server-32/README.md)**.
At the start it finds out which of the two it is on, and gives the hub and the Pi the right name and number of ports.

Only for these boards. The 16-port firmware sets up another hub, and this one leaves the hub memory alone when it finds itself on another board.

## What it does

- Measures 24 V, 5 V and 3.3 V every 100 ms, and sees which of the two supplies is on.
- Writes the USB hub's settings into its memory (U44) when that is empty. The same bytes are in [`../hub-eeprom/`](../hub-eeprom/): `hub.bin`, and `hub-32.bin` for Console Server 32.
- Resets the hub and the serial chips when the Pi asks for it.
- Answers the Pi over I²C at **0x30**, and flashes LED D12.

The registers are those of the [16-port firmware 0x07](../../../console-server-16/firmware/housekeeping/README.md#register-map), with these differences:

| Register | Here |
|---|---|
| 0x01 FW_VERSION | 0x03. These boards have their own version numbers. 0x03 turns on the hub ports of the USB sockets J26 and J27. |
| 0x02 BOARD | always 0 |
| 0x19 HW_REV | `A` |
| 0x30 SERIAL_REV | `A` |
| 0x33 MODEL | 48 or 32. The 16-port boards read 0xFF here. |

## Program it

With a 3.3 V USB serial adapter and a 1 kΩ resistor on J7. The board must have 24 V.

| J7 | Connect |
|---|---|
| 1 UPDI | adapter RX, and adapter TX through the 1 kΩ resistor |
| 2 GND | adapter GND |
| 3 3.3 V | nothing |

```
pip install pymcuprog
pymcuprog -t uart -u /dev/ttyUSB0 -d attiny3216 ping
pymcuprog -t uart -u /dev/ttyUSB0 -d attiny3216 write -f housekeeping-48-32.hex --erase --verify
```

On Windows use your COM port, for example `-u COM5`. From the Pi on the board it is `/dev/ttyAMA5` on a Pi 4. On a Pi 5 look at `ls /dev/ttyAMA*`.

**Never change the fuses.** Setting the UPDI pin to RESET locks the chip until you use a 12 V programmer.

## Build it

`make` needs avr-gcc with avr-libc 2.1 or later: `sudo apt install gcc-avr avr-libc binutils-avr` on Debian 13. The file in `bin/` was built on 2026-12-31 with avr-gcc 7.3 and
avr-libc 2.2.
