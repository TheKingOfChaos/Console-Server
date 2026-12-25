# USB hub EEPROM images (U20, 24LC02B)

You normally do not need these files. Housekeeping firmware 0x06 or later writes the same bytes into an empty U20 by itself.

Use them with an external programmer (24C02, 256 bytes), for example before soldering U20. To program U20 on the board, hold the
hub in reset. The bus is on TP15 (SDA) and TP16 (SCL), 3.3 V.

| File | Board | Hub serial number |
|---|---|---|
| `hub-board1.bin` | 1 | `HUB1` |
| `hub-board2.bin` | 2 | `HUB2` |
| `hub-board3.bin` | 3 | `HUB3` |

Made by `make hub-files` in [`../housekeeping`](../housekeeping/) from `src/hub.h`. `make test` checks that they still match.
The register meanings are in Microchip's USB251xB/xBi datasheet (DS00001692C), section 5.1.
