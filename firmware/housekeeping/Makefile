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

$(BIN)/$(TARGET).elf: $(SRC) src/feeds.h src/hub.h src/serial.h
	mkdir -p $(BIN)
	avr-gcc $(CFLAGS) $(LDFLAGS) -o $@ $<
	avr-size $@

$(BIN)/$(TARGET).hex: $(BIN)/$(TARGET).elf
	avr-objcopy -O ihex -R .eeprom $< $@

flash: $(BIN)/$(TARGET).hex
	pymcuprog -t uart -u $(PORT) -d $(MCU) write -f $< --erase --verify

# Board identity in the USERROW (kept by the chip erase in `make flash`, so do it once per board):
# byte 0 revision letter, byte 1 fitted options (bit 0 = U35, bit 1 = dual 24 V feed). The firmware reads it at start-up.
UPDI = pymcuprog -t uart -u $(PORT) -d $(MCU)
rev-b:
	$(UPDI) write -m user_row -o 0 -l 0x42 0x00
	$(UPDI) reset
rev-c:
	$(UPDI) write -m user_row -o 0 -l 0x43 0x01
	$(UPDI) reset
rev-d:
	$(UPDI) write -m user_row -o 0 -l 0x44 0x03
	$(UPDI) reset
# board number (USERROW byte 2). Easier from the Pi: hk-status set-board
board-1 board-2 board-3:
	$(UPDI) write -m user_row -o 2 -l $(@:board-%=%)
	$(UPDI) reset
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

.PHONY: all flash rev-b rev-c rev-d board-1 board-2 board-3 userrow test hub-files clean
