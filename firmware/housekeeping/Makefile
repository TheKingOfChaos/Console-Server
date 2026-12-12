# Housekeeping MCU firmware (ATtiny3216, U6). Needs avr-gcc with avr-libc >= 2.1
# (Debian 13 / Raspberry Pi OS trixie: sudo apt install gcc-avr avr-libc binutils-avr).
MCU    = attiny3216
TARGET = housekeeping
SRC    = src/main.c
BIN    = bin
CFLAGS = -mmcu=$(MCU) -Os -std=gnu11 -Wall -Wextra -ffunction-sections -fdata-sections
LDFLAGS = -mmcu=$(MCU) -Wl,--gc-sections

# Programming over UPDI (J7: 1 UPDI, 2 GND, 3 +3V3_MCU) with a USB-serial adapter
# ("SerialUPDI": adapter TX through 1k to RX, RX to UPDI) and pymcuprog:
PORT ?= /dev/ttyUSB0

all: $(BIN)/$(TARGET).hex

$(BIN)/$(TARGET).elf: $(SRC)
	mkdir -p $(BIN)
	avr-gcc $(CFLAGS) $(LDFLAGS) -o $@ $<
	avr-size $@

$(BIN)/$(TARGET).hex: $(BIN)/$(TARGET).elf
	avr-objcopy -O ihex -R .eeprom $< $@

flash: $(BIN)/$(TARGET).hex
	pymcuprog -t uart -u $(PORT) -d $(MCU) write -f $< --erase --verify

clean:
	rm -f $(BIN)/$(TARGET).elf $(BIN)/$(TARGET).hex

.PHONY: all flash clean
