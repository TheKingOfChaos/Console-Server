# Power Switch 16 firmware (ATtiny3216, U3). Needs avr-gcc with avr-libc for this chip
# (Debian 13 / Raspberry Pi OS trixie: sudo apt install gcc-avr avr-libc binutils-avr).
MCU = attiny3216
CC_AVR ?= avr-gcc
OBJCOPY ?= avr-objcopy
PORT ?= /dev/ttyUSB0
CFLAGS = -mmcu=$(MCU) -Os -std=gnu11 -Wall -Wextra -Wno-misleading-indentation -ffunction-sections -fdata-sections -Wl,--gc-sections $(EXTRA)

all: bin/power-switch-16.hex

bin/power-switch-16.elf: src/main.c src/power.h
	mkdir -p bin
	$(CC_AVR) $(CFLAGS) -o $@ $<

bin/power-switch-16.hex: bin/power-switch-16.elf
	$(OBJCOPY) -O ihex -R .eeprom $< $@

# J5: 1 UPDI, 2 GND, 3 3.3 V. This erases the saved state: all outputs stay off afterwards.
flash: bin/power-switch-16.hex
	pymcuprog -t uart -u $(PORT) -d $(MCU) write -f $< --erase --verify

# the logic, on this computer (needs only gcc)
test:
	mkdir -p bin
	$(CC) -std=gnu11 -O2 -Wall -Wextra -Wno-misleading-indentation -o bin/test_power test/test_power.c -lm
	bin/test_power

clean:
	rm -f bin/*.elf bin/test_*

.PHONY: all flash test clean
