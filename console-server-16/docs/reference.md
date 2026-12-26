# Console Server 16: reference

How the board behaves in detail. Daily use is in the [user manual](user-manual.md), connectors and jumpers in the [hardware reference](hardware.md), registers in
the [firmware README](../firmware/housekeeping/README.md#register-map).

## From a jack to a user

![From the jack to the user](diagrams/console-path.svg)

- Port = 16 × (board − 1) + jack. Jack P05 on board 2 is serial21, SSH port 3021.
- The name depends on the board number and the jack, not on which USB socket of the Pi is used.
- FT1 has jacks P01–P04, FT2 P05–P08, FT3 P09–P12, FT4 P13–P16.
- 1200 to 230400 baud on the web page, always 8N1, no flow control.

## Power

![Power](diagrams/power-tree.svg)

| | |
|---|---|
| Input | 20 to 26 V DC. Below 20 V is reported as low, above 28 V as high. Above 26 V the surge diode can start to conduct. |
| Wrong way round | does no harm, nothing works |
| Two supplies, Rev D | the one with the higher voltage carries the load. If it fails, the other takes over without a break. |
| ATtiny | has its own 3.3 V from the 24 V, without a jumper. So it can report that the others are missing. |
| Pi | gets 5 V through Q1, which stops current from going back into the board |

## Measuring and warning

![What the ATtiny does](diagrams/firmware-flow.svg)

| | |
|---|---|
| Measures | every 0.1 s |
| 24 V | OK from 20 to 28 V |
| 5 V | OK from 4.75 to 5.35 V |
| 3.3 V | OK from 3.14 to 3.47 V |
| Lost 24 V supply (Rev D) | reported after 0.5 s, only if that supply has been on before |
| Alert | pulls the ALERT line low and flashes the LED fast. As delivered only for 24 V low. Stays until it is cleared. |
| Log on the Pi | every 5 minutes: `journalctl -t console-hk` |

A fault that is over between two entries is still seen if it was a 24 V fault, because the alert stays. Short faults of other kinds can be missed.

## Reset

- The Pi can ask over I²C or with GPIO17. The hub and the four serial chips are held in reset for 20 ms. The ports come back after a few seconds.
- conserver opens the ports again by itself. What a device sends in between is lost.
- **Watchdog:** if the firmware stops for about a second, the ATtiny restarts. The ports are not reset by that.
- A restart of the Pi does not reset the board.

## The hub's memory

The hub reads its name, `HUB1` to `HUB3`, from a small memory chip. The ATtiny looks at it once, one second after the hub gets power:

| It finds | It does |
|---|---|
| the right contents | nothing |
| nothing, or our contents with another board number | writes it and restarts the hub |
| something else | leaves it alone and reports `foreign` |

## Board number and serial number

![Giving a board its number](diagrams/board-number.svg)

| | Board number | Serial number |
|---|---|---|
| Is for | port names and the I²C address | telling boards apart for ever |
| Values | 1 to 3 | `TKOC-D-0001` to `TKOC-D-9999`, with `B`, `C1` or `D` |
| Can be changed | at any time | never |
| Set with | `hk-status set-board`, or the web page | `hk-status set-serial`, or the web page |
| Firmware | 0x06 or later | 0x07 or later |

| Board | I²C address |
|---|---|
| 1 | 0x30 |
| 2 | 0x31 |
| 3 | 0x32 |

## What survives

| | Restart | Firmware update |
|---|---|---|
| Board number, serial number, revision mark | yes | yes |
| Hub memory | yes | yes |
| Alert | no: it comes back if the fault is still there | no |
| Alert mask | no: 24 V low only | no |
| Port names, labels and speeds | yes, they are on the Pi | yes |
