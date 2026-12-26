# Firmware guide

The ATtiny3216 (U6) on every board measures the voltages, watches the 24 V supplies, and sets up and resets the USB chips. One
firmware file runs on Rev B, C1 and D. The version is **0x07**. Console Server 48 has [its own firmware](../../console-server-48/firmware/housekeeping/README.md): never swap the two.

The full register map, the build steps and the board marking are in
[`firmware/housekeeping/README.md`](../firmware/housekeeping/README.md).

> Firmware 0x07 has been tested on a PC, not on a board yet. After the first update, check that `hk-status` shows the right
> board revision.

## What it does

```mermaid
flowchart TD
    S([Start]) --> P[Read the board number:<br>set by command, or ID0 and ID1]
    P --> R[Find the board revision]
    R --> L{{Main loop}}
    L --> Q[Carry out a reset asked for by the Pi]
    Q --> M[Every 100 ms: measure 24 V, 5 V, 3.3 V<br>and on Rev D the two supplies]
    M --> H[Hub powered for 1 s?<br>Check its memory once]
    H --> C[Compare with the limits]
    C --> A[Set or release ALERT, blink the LED]
    A --> W[Put the readings in the registers for the Pi]
    W --> L
```

- If the loop stops for about a second, the watchdog restarts the ATtiny.
- The Pi reads a finished copy of the registers, so it never waits for a measurement.

| Limit | Reported as |
|---|---|
| 24 V below 20 V, or above 28 V | `V24_LOW`, `V24_HIGH` |
| 5 V outside 4.75–5.35 V | `V5_BAD` |
| 3.3 V outside 3.135–3.465 V | `V33_BAD` |
| a sensor does not answer | `INA5_FAIL`, `INA33_FAIL`, `INA24_FAIL` |
| the outputs give more power than the input | `PWR_IMPLAUSIBLE`: a sensor is wrong |
| Rev D: a supply has disappeared | `FEED_LOST` |

Only `V24_LOW` pulls the ALERT line by default. ALERT stays on until you clear it (`hk-status 0x30 clear-alert`, or the button on
the web page).

## How it knows the board

```mermaid
flowchart TD
    A{Marked in the<br>USERROW?} -- yes --> M[Use the mark]
    A -- no --> B{Resistor from<br>PA7 to GND?}
    B -- none --> RB[Rev B]
    B -- 22 kΩ --> RC[Rev C1]
    B -- 2.2 kΩ --> RD[Rev D]
    M --> X{Same as the resistor says?}
    X -- no --> W[Warning in hk-status]
```

You do not need to mark a board. If you do (`make rev-b`, `make rev-c`, `make rev-d`), the mark survives firmware updates.

## How it sets up the USB hub

```mermaid
flowchart TD
    A[Hub has had power for 1 s] --> B{What is in<br>the hub's memory?}
    B -- right contents --> OK[ok]
    B -- empty, or ours with<br>another board number --> W[Hold the hub in reset, write,<br>read back, restart the hub]
    W --> OK
    B -- something else --> F[Leave it alone:<br>foreign]
    B -- no answer --> E[error]
```

- The result is in `hk-status`. The ports only drop when something has to be written.
- **foreign** means that somebody programmed the chip another way, for example on a board from before firmware 0x06. It keeps working, and its ports
  keep their names. `hk-status 0x30 write-hub` replaces the contents, and from then on the port names follow the board number.

## Serial number

The ATtiny also keeps the [serial number](hardware.md#serial-number) of the board, for example `TKOC-D-0001`. It accepts one only
while it has none. After that it refuses every other number, and a firmware update does not remove it.

## Program it

### From the Pi

This works for the board the Pi sits on, on Rev C1 and Rev D. `setup.sh` has already installed `pymcuprog` and switched the
extra serial port on. Copy `housekeeping.hex` to the Pi, then:

```
pymcuprog -t uart -u /dev/ttyAMA5 -d attiny3216 ping
pymcuprog -t uart -u /dev/ttyAMA5 -d attiny3216 write -f housekeeping.hex --erase --verify
```

`/dev/ttyAMA5` is right for a Pi 4. A Pi 5 uses another port: look at `ls /dev/ttyAMA*` and try `ping`.

### With a USB adapter on J7

Use this for boards without a Pi, and for the first start. You need a **3.3 V** USB serial adapter and a 1 kΩ resistor. The board
must have 24 V.

| J7 | Connect |
|---|---|
| 1 UPDI | adapter RX, and adapter TX through the 1 kΩ resistor |
| 2 GND | adapter GND |
| 3 3.3 V | nothing |

```
pip install pymcuprog
pymcuprog -t uart -u COM5 -d attiny3216 write -f housekeeping.hex --erase --verify
```

Use your own port instead of `COM5` (on Linux, for example `/dev/ttyUSB0`).

**Never change the fuses.** Setting the UPDI pin to RESET locks the chip until you use a 12 V programmer.

The file is [`firmware/housekeeping/bin/housekeeping.hex`](../firmware/housekeeping/bin/housekeeping.hex), also in every
[release](https://github.com/TheKingOfChaos/Console-Server/releases) from Rev C1 on.

## Check it

```
$ hk-status
board 1 at 0x30, firmware 0x07, up 86400 s, reset cause 0x01, 0 hub/FTDI resets
  +24V   23.98 V
  +5V    5.092 V   2480 mA
  +3.3V  3.331 V    640 mA
  hardware: Rev D (detected, not marked)
  board number: set (id 3fa2)   USB hub memory: ok
  serial number: TKOC-D-0001
  24V feeds: A on  B on  (sense 1545 mV)
  24V in  23.96 V    742 mA   17.77 W  (INA237)
  status: -   alert latch: -   alert mask: V24_LOW
  status2: -
```

The numbers are an example. `-` means no problem.
