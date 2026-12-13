# Housekeeping MCU firmware (ATtiny3216, U6)

| Folder | Contents |
|---|---|
| `src/` | Source code (`main.c`) |
| `bin/` | Built firmware: `housekeeping.hex` is what you program. `make` also writes `housekeeping.elf`, which git ignores. |

## What it does

- **I2C target to the Raspberry Pi** on PI_SDA/PI_SCL (TWI0, PB1/PB0) at **0x30 + board index** from the ID straps: board 1 = 0x30, board 2 = 0x31, board 3 = 0x32. 100 kHz. Reads come from a ready-made register snapshot, so the Pi's I2C controller (which mishandles clock stretching) never waits on a calculation.
- **Rail monitoring, every 100 ms:**
  - +24V on PA4: ADC with the 2.5 V reference, through the 47k/4.3k divider.
  - +5V and +3.3V: voltage and current from INA219 U23 (0x40, 5 mΩ shunt) and U24 (0x41, 10 mΩ shunt), on a software I2C bus on PA5/PA6.
- **ALERT** (PA2, open-drain) goes low while a masked status bit is latched. By default only +24V low (< 20 V) is masked.
- **RESET_REQ** (PA3), active high from the Pi: a rising edge resets the USB hub (HUB_MR_N) and then the four FT4232H (FTDI_RST_N), 20 ms. The reset lines are open-drain, and PC2/PC3 (the hub's EEPROM bus) are never driven.
- **Status LED** (PA1): a 100 ms flash every second, or a fast blink while ALERT is active.
- **Debug UART on J19:** TX PB2, RX PB3, 115200 8N1, open-drain, because the SPARE lines are shared over the board link. It prints a banner at boot, and sending `s` prints the rails.
- **Clock and watchdog:** 10 MHz (internal 20 MHz ÷ 2), with a ~1 s watchdog.

## Register map

16-bit values are little-endian.

| Reg | Name | R/W | Contents |
|---|---|---|---|
| 0x00 | WHO_AM_I | R | 0xC5 |
| 0x01 | FW_VERSION | R | 0x03 (0x02 added the Rev C 24 V input monitor, 0x03 the USERROW board identity) |
| 0x02 | BOARD | R | board index from the straps (0 = board 1) |
| 0x03 | STATUS | R | live bits: 0 V24_LOW (< 20 V), 1 V24_HIGH (> 28 V), 2 V5_BAD (outside 4.75–5.35 V), 3 V33_BAD (outside 3.14–3.47 V), 4 INA5_FAIL, 5 INA33_FAIL, 6 RESET_REQ, 7 ALERT |
| 0x04 | ALERT_LATCH | R | masked status bits latched since the last clear |
| 0x05 | ALERT_MASK | R/W | which status bits drive ALERT (default 0x01) |
| 0x06 | V24_MV | R | u16, mV |
| 0x08 | V5_MV | R | u16, mV |
| 0x0A | I5_MA | R | s16, mA (2 mA steps) |
| 0x0C | V33_MV | R | u16, mV |
| 0x0E | I33_MA | R | s16, mA (1 mA steps) |
| 0x10 | UPTIME_S | R | u32, seconds |
| 0x14 | RESETS | R | hub/FTDI resets done |
| 0x15 | RESET_CAUSE | R | RSTCTRL.RSTFR at start-up |
| 0x16 | STATUS2 | R | fw 0x02: bit 0 INA24_FAIL (U35 should be fitted but does not answer; never set when the USERROW says U35 is not fitted, always set on an unmarked Rev B), bit 1 PWR_IMPLAUSIBLE (input > 2 W and the 5 V + 3.3 V output power exceeds it by > 5 %) |
| 0x17 | INA24_ID | R | fw 0x02: 0x37 = INA237, 0x28 = INA228, 0 = not found |
| 0x18 | CMD | W | 0x01 reset hub + FTDI, 0x02 hub only, 0x03 FTDI only, 0x10 clear the ALERT latch. Reads back the last command done. |
| 0x19 | HW_REV | R | fw 0x03: USERROW byte 0, the board revision letter (`B` = 0x42, `C` = 0x43), or 0 when not marked |
| 0x1A | V24IN_MV | R | fw 0x02: u16, mV, 24 V input behind the reverse-polarity FET (U35 VBUS) |
| 0x1C | I24_MA | R | fw 0x02: s16, mA, 24 V input current through R68 (10 mΩ) |
| 0x1E | P24_10MW | R | fw 0x02: u16, input power in 10 mW steps |

From the Pi: `python3 tools/hk_status.py` (board 1), `python3 tools/hk_status.py 0x31` (board 2), or `python3 tools/hk_status.py 0x30 reset`.

## Building

You need avr-gcc with avr-libc 2.1 or later. On the Raspberry Pi (Debian 13):

```
sudo apt install gcc-avr avr-libc binutils-avr
make
```

## Programming over UPDI (J7)

J7 pinout: 1 UPDI, 2 GND, 3 +3V3_MCU. The MCU runs from its own LM317, so only the 24 V input needs power.

Use a 3.3 V USB-serial adapter as a **SerialUPDI** programmer:
- Connect the adapter's RX straight to UPDI (J7 pin 1).
- Connect the adapter's TX to the same point through a 1 kΩ resistor.
- Connect GND to J7 pin 2.

Then:

```
pip install pymcuprog
pymcuprog -t uart -u COM45 -d attiny3216 ping
pymcuprog -t uart -u COM45 -d attiny3216 write -f bin/housekeeping.hex --erase --verify
```

On Linux, use `-u /dev/ttyUSB0`, or `make flash PORT=/dev/ttyUSB0`.

**Leave the fuses alone.** The factory defaults (20 MHz oscillator, PA0 as UPDI) are what this firmware expects. **Never** set RSTPINCFG to RESET: recovering UPDI then needs a 12 V pulse.

## Marking the board revision (USERROW)

The board revision lives in the ATtiny's 32-byte **USERROW** (0x1300), not in its EEPROM. `make flash` runs a chip erase, which wipes the EEPROM but leaves the USERROW alone, so a board is marked once and stays marked through firmware updates.

| Byte | Contents | Rev B | Rev C |
|---|---|---|---|
| 0 | revision letter, served in HW_REV (0x19) | `0x42` (`B`) | `0x43` (`C`) |
| 1 | fitted options: bit 0 = U35 (24 V input monitor) | `0x00` | `0x01` |
| 2–31 | spare, leave at 0xFF | | |

With U35 marked as not fitted, the firmware never probes it: STATUS2 stays clear and the 24 V input registers read 0. A blank USERROW (all 0xFF) behaves like firmware 0x02: U35 is probed, and a board without it reports INA24_FAIL.

Mark a board over UPDI (same wiring as programming), then check it:

```
make rev-b PORT=/dev/ttyUSB0     # or: make rev-c
make userrow PORT=/dev/ttyUSB0   # prints the two bytes
```

The firmware reads the USERROW at start-up; both targets reset the MCU afterwards. The J19 banner then ends in `rev B u35 not fitted`, and `hk-status` prints `hardware: Rev B`.

## Checking it

1. **Status LED:** a short flash every second.
2. **J19 at 115200 baud:** the banner, for example `console-server housekeeping fw 0x01 board 1 i2c 0x30 reset cause 0x01`. Send `s` for the rails.
3. **On the Pi:** `i2cdetect -y 1` shows 0x30, plus 0x31 and 0x32 for boards 2 and 3 on the link. `python3 tools/hk_status.py` prints the rails.
