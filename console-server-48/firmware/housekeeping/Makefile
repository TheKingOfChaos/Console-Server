# Housekeeping MCU firmware for Console Server 48 and 32 (ATtiny3216, U41). Needs avr-gcc with avr-libc >= 2.1
# (Debian 13 / Raspberry Pi OS trixie: sudo apt install gcc-avr avr-libc binutils-avr).
MCU    = attiny3216
TARGET = housekeeping-48-32
SRC    = src/main.c
BIN    = bin
CFLAGS = -mmcu=$(MCU) -Os -std=gnu11 -Wall -Wextra -ffunction-sections -fdata-sections
LDFLAGS = -mmcu=$(MCU) -Wl,--gc-sections

# Programming over UPDI (J7: 1 UPDI, 2 GND, 3 +3V3_MCU) with a USB-serial adapter
# ("SerialUPDI": adapter TX through 1k to RX, RX to UPDI) and pymcuprog:
PORT ?= /dev/ttyUSB0

all: $(BIN)/$(TARGET).hex

$(BIN)/$(TARGET).elf: $(SRC) src/feeds.h src/hub.h src/serial.h
	mkdir -p $(BIN)
	avr-gcc $(CFLAGS) $(LDFLAGS) -o $@ $<
	avr-size $@

$(BIN)/$(TARGET).hex: $(BIN)/$(TARGET).elf
	avr-objcopy -O ihex -R .eeprom $< $@

flash: $(BIN)/$(TARGET).hex
	pymcuprog -t uart -u $(PORT) -d $(MCU) write -f $< --erase --verify

UPDI = pymcuprog -t uart -u $(PORT) -d $(MCU)
userrow:
	$(UPDI) read -m user_row -o 0 -b 7

# the logic without registers, on this machine (needs only gcc)
test:
	mkdir -p $(BIN)
	$(CC) -std=gnu11 -Wall -Wextra -o $(BIN)/test_feeds test/test_feeds.c
	$(BIN)/test_feeds
	$(CC) -std=gnu11 -Wall -Wextra -o $(BIN)/test_hub test/test_hub.c
	$(BIN)/test_hub ../hub-eeprom

# the hub EEPROM images, for an external programmer (the firmware writes the same bytes by itself)
hub-files:
	mkdir -p $(BIN) ../hub-eeprom
	$(CC) -std=gnu11 -Wall -Wextra -o $(BIN)/test_hub test/test_hub.c
	$(BIN)/test_hub ../hub-eeprom write

clean:
	rm -f $(BIN)/test_feeds $(BIN)/test_hub
	rm -f $(BIN)/$(TARGET).elf $(BIN)/$(TARGET).hex

.PHONY: all flash userrow test hub-files clean
