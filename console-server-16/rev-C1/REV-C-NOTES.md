# Rev C notes

Changes for the next board revision, found while bringing up Rev B board 1 (December 2026).

**Status (2026-12-12): items 1-3 are in the Rev C design files on branch `rev-c`.** See "What changed in Rev C"
in the README. Item 2 uses an INA237AIDGSR (pin-compatible with the INA228, which had no stock anywhere) at 0x42.
Firmware 0x02 reads U35 (2026-12-13, running on board 1). The Pi 5 power issue is traced to Q1 (below); Rev C
uses an AO4430 in SOIC-8. Still open: the R10/R11 mV measurement and the C24 reading on board 1.

## Hardware changes

### 1. Program the ATtiny from the Pi (UPDI on a spare Pi UART)

**Rev B:** UPDI (U6 pin 16, PA0) goes only to J7. To program the ATtiny you need an external
programmer, or wires soldered to the J2 socket. The Pi's routed UART (GPIO14/15, J2 pins 8/10)
can't be used: the MAX3232 (U18) receiver output drives the Pi's RXD line all the time.

**Rev C:** route a second Pi UART to UPDI:

| J2 pin | Pi GPIO | Connect to |
|---|---|---|
| 32 | GPIO12 (TX) | 4.7 kΩ → UPDI (U6 pin 16) |
| 33 | GPIO13 (RX) | UPDI directly |

- On a Pi 4, GPIO12/13 are `uart5` (`dtoverlay=uart5`, `/dev/ttyAMA5`).
- On a Pi 5, they are `uart4` (`dtoverlay=uart4-pi5`).
- Both pins are unused on Rev B.
- Keep J7 as it is, for boards without a Pi.

This setup is proven on Rev B board 1 with two wires on the J2 solder side and an 8.8 kΩ resistor:
`pymcuprog -t uart -u /dev/ttyAMA5` pings, writes and verifies at 115200 baud.

### 2. Current sense on the 24 V input

**Rev B:** +24V has only the 47k/4.3k divider into the ATtiny ADC (PA4), so input current and power are
not measured. The INA219 used on +5V and +3.3V is rated to only 26 V on its bus input, which is too
close to a 24 V cabinet bus (often set to 26–28 V, with spikes on top).

**Rev C:** add an INA226 (36 V) or INA228 (85 V, 20-bit) on the 24 V input, after the reverse-block:
- shunt about 10–20 mΩ, Kelvin-connected;
- on the existing INA bus (PA5/PA6), at a free address such as 0x44;
- keep the ADC divider as a backup reading.

Firmware: add an I24 register (and P24 if wanted). With input power measured, the firmware can compare
power in against power out, which flags a bad current sensor (see item 3).

### 3. Check the INA219 sense routing (+5V and +3.3V)

On board 1 the current readings are too high to be real:

| | Power |
|---|---|
| Input (bench supply, 24 V × 0.9 A) | about 21.5 W |
| +5V as measured (5.10 V × 3.6 A) | 18.4 W |
| +3.3V as measured (3.35 V × 1.33 A) | 4.5 W |

Both bucks run from +24V, so the two rails can't deliver more than the input. With normal buck losses
they should total about 18–19 W, so together they read at least 20–25 % high. The 3.6 A on +5V is more
than a Pi 4 draws even at full load.

Still to measure: the mV across R10 (5 mΩ, +5V) and R11 (10 mΩ, +3.3V). Depending on the result:
- route the IN+/IN- sense traces as true Kelvin connections to the inner edge of the shunt pads; or
- correct the shunt value or footprint in the BOM.

## Open issues to resolve before Rev C

- **Pi 5 from the board's 5 V:** a Pi 5 fed through J2 pins 2/6 did not boot (power LED went green,
  then steady red). **Cause found 2026-12-13 on board 1: Q1 is not switched on.**
  - TP3 (+5V, before Q1) 5.06 V, TP7 (PI5V) 4.6 V with the Pi booting: 0.46 V across Q1, its body diode.
  - Gate (U19 pin 5) 6.4 V, only 1.3 V above the source; the LM74700 should drive it about 10-12 V above.
  - The Pi 4 runs too, but under-voltage and throttled (`vcgencmd get_throttled` = 0x50005). The Pi 5
    switches itself off at about 4.6-4.7 V.
  - Rev C: Q1 is an AO4430 (30 V, 7.5 mOhm, LCSC C5224297) in SOIC-8, same pinout, so every lead can be
    inspected and probed. See the README.
  - Still to measure on board 1: the voltage across C24 (U19 VCAP to +5V). About 10 V or more: U19 works and
    the DFN (its source/gate pads, hidden under the body) is at fault. Only 1-2 V: U19's charge pump.
  - Workaround on board 1: a wire from TP3 to TP7 bypasses Q1 (no back-feed protection while fitted).

## Notes for software, no hardware change

- **Pi 4 I2C:** the BCM2835 I2C controller mishandles the clock stretch the ATtiny's TWI inserts
  before each byte, and flips bit 7 in about 1 % of reads. Use the software I2C driver on the same pins:
  ```
  # /boot/firmware/config.txt, instead of dtparam=i2c_arm=on
  dtoverlay=i2c-gpio,bus=1,i2c_gpio_sda=2,i2c_gpio_scl=3,i2c_gpio_delay_us=2
  ```
  With this driver, 1000 reads in a row came back with no errors. The Pi 5's I2C controller handles
  clock stretching correctly.
