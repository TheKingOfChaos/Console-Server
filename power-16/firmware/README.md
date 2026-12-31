# Firmware of Power Switch 16 and Power Switch 32 (ATtiny3216)

> **Tested on a PC only.** No board exists yet, so nothing here has run on the chip. Do the [first start](#first-start) before 230 V is connected.

| File | Contents |
|---|---|
| `src/power.h` | the logic: order of the outputs, limits, commands, saved state |
| `src/main.c` | the chip: measuring, I²C, relay drivers, EEPROM |
| `test/test_power.c` | PC test of `power.h`: `make test` (needs only gcc) |
| `bin/power-switch-16.hex` | what you program in a Power Switch 16 |
| `bin/power-switch-32.hex` | the same program for **both** chips of a [Power Switch 32](../../power-32/README.md). It also tells the Pi that the two belong together. |
| `../tools/pwr.py` | control from the Raspberry Pi |

## What it does

- **One output at a time**, 1.0 s apart. Off is at once.
- **After a power cut** it waits 5 s, then the outputs that were on come back one by one. Can be set to "stay off" or "all on".
- **Linked boards** wait their turn after a power cut: board 2 starts 16 s after board 1. Outputs that you turn on yourself on two boards at the same time are not coordinated.
- **Limit:** while an input measures 14.0 A or more, nothing more is turned on at that input. It never turns anything off: the 16 A breaker and the fuses protect against overload.
- **24 V too low** (under 14 V): all off. One by one again when it is back over 20 V.
- **Relay drivers** are tested before they get power, then checked at every change and once a second. If the check fails three times in a row, all outputs go off until the test passes.
- The state is saved 2 s after a change. A change less than 2 s before a power cut is lost.
- **LED:** a short flash every second = OK. Fast = 24 V low, driver fault or an input at its limit. Very fast = `pwr.py blink`.

The firmware knows that a relay has been told to switch, not that it did. The only sign is that the current of the input rises.

## From the Pi

Use the [Power page](../../docs/pi-user-guide.md#power), or the shell. `setup.sh` installs this tool as `power-switch`.

```
python3 pwr.py                   # status
python3 pwr.py on 3 7 12
python3 pwr.py off 3
python3 pwr.py cycle 5 10        # off for 10 s, then on
python3 pwr.py set restore off   # last, off or all
python3 pwr.py -b 2 on 1         # the second board
```

## First start

1. **No 230 V.** Connect only 24 V to J3. Program the chip (below). The LED flashes once a second.
2. Connect J1 to the console server. `pwr.py` must show the board, about 24 V, 0 A, and `NO_SAVED_STATE`.
3. `pwr.py on 1`, then 2, and so on. The relay clicks and the output's LED lights. With a multimeter: L of the input to L of the output has contact only when it is on, with the fuse fitted.
4. Remove the 24 V and connect it again. The outputs come back one by one.
5. The rest is for a qualified electrician, in the closed, earthed box: 230 V, then a known load on each input, and compare the current with a meter.

## Programming

**Disconnect 230 V first.** The board needs 24 V. J5: 1 UPDI, 2 GND, 3 3.3 V (output, leave it open).

Use a 3.3 V USB-serial adapter: RX straight to UPDI, TX to UPDI through 1 kΩ, GND to GND.

```
pip install pymcuprog
pymcuprog -t uart -u /dev/ttyUSB0 -d attiny3216 write -f bin/power-switch-16.hex --erase --verify
```

- Power Switch 32: use `bin/power-switch-32.hex`, once through J5 and once through J35.
- All outputs go off while programming, and stay off after it: `--erase` also clears the saved state and the settings.
- Never change the fuses.
- J6 (1 TX, 2 GND, 3 RX, 115200 baud, 3.3 V): send `s` for the status as text.

To build: `sudo apt install make gcc-avr avr-libc binutils-avr`, then `make`. The files in `bin/` were built with avr-gcc 7.3 and avr-libc 2.2.

## Registers

Address 0x34 + JP1 + 2 × JP2, 100 kHz. 16-bit values: low byte first. Output 1 is bit 0.

| Reg | Contents |
|---|---|
| 0x00 | 0xC6 |
| 0x01 | firmware version |
| 0x02 | board, 0 = first |
| 0x03 | status: bit 0 24 V low, 1 driver fault, 2 / 3 input A / B at its limit and something waits, 4 outputs waiting to turn on, 5 started without a saved state |
| 0x04 | u16, outputs that are wanted on |
| 0x06 | u16, outputs that are on now |
| 0x08 | u16, outputs in a power cycle |
| 0x0A, 0x0C | u16, current of input A, B in mA |
| 0x0E | u16, 24 V supply in mV |
| 0x10 | u32, seconds since start |
| 0x14 | counts the commands received |
| 0x15 | last command: 1 OK, 2 check value wrong, 3 not accepted |
| 0x16 | reason for the last restart (RSTCTRL.RSTFR) |
| 0x17 | driver errors |
| 0x18–0x1B | settings: delay (0.1 s), after a power cut (0 off, 1 last, 2 all), wait at start (s), limit (0.1 A) |
| 0x1C | u16, 3.3 V supply in mV |
| 0x1E | 32: this chip is one half of a Power Switch 32. 0: a Power Switch 16 |
| 0x20–0x2F | per output: rise of the input current when it came on, 10 mA steps, 0xFF = not known |
| 0x30–0x39 | serial number of the chip |
| 0x40 | command, write only |

**Command:** one write of 5 bytes to 0x40: operation, two bytes, argument, CRC-8.

| Operation | Two bytes | Argument |
|---|---|---|
| 1 on, 2 off | outputs, low byte first | 0 |
| 3 power cycle (only outputs that are wanted on) | outputs | seconds off, 2–255 |
| 4 setting | number 0–3, value | 0 |
| 5 flash the LED | 0, 0 | seconds |

The CRC-8 (polynomial 0x07, start 0) covers the 7-bit address and the first four bytes. So noise on the cable, or a command for another board, does not switch an output.
A command is ignored if it is longer or shorter than this.
