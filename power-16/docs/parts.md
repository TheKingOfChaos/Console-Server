# Parts list

Made from the board by `tools/docs.py`. Left and top are the distances in mm from the top left corner of the board to the middle of the part, seen from above with the output terminals at the top.
For terminals, relays, sensors and fuse holders it is their first pin. Order numbers and prices are in [`bom/`](../bom/).

[Connectors](#connectors) · [Fuses](#fuses) · [Relays](#relays) · [Current sensors](#current-sensors) · [Chips](#chips) · [Solder jumpers](#solder-jumpers) · [Diodes and LEDs](#diodes-and-leds) · [Resistors](#resistors) · [Capacitors](#capacitors) · [Test points](#test-points) · [Holes, M3](#holes-m3)

## Connectors

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| J1 | I2C IN | I2C from the console server | 44 | 146 |
| J2 | I2C LINK | I2C to the next board | 58 | 146 |
| J3 | 24V IN | 24 V in | 74 | 144 |
| J4 | 24V LINK | 24 V to the next board | 87 | 144 |
| J5 | UPDI | programming the ATtiny | 88 | 130 |
| J6 | DEBUG | status as text | 60 | 129 |
| J7 | 230V IN A | 230 V input A, outputs 1-8 | 14 | 138 |
| J8 | 230V IN B | 230 V input B, outputs 9-16 | 122 | 138 |
| J11 | OUT 1 + 2 | outputs 1 and 2 | 23 | 14 |
| J12 | OUT 3 + 4 | outputs 3 and 4 | 38 | 14 |
| J13 | OUT 5 + 6 | outputs 5 and 6 | 53 | 14 |
| J14 | OUT 7 + 8 | outputs 7 and 8 | 68 | 14 |
| J15 | OUT 9 + 10 | outputs 9 and 10 | 84 | 14 |
| J16 | OUT 11 + 12 | outputs 11 and 12 | 99 | 14 |
| J17 | OUT 13 + 14 | outputs 13 and 14 | 114 | 14 |
| J18 | OUT 15 + 16 | outputs 15 and 16 | 129 | 14 |

## Fuses

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| F1 | T3.15A H 250V | output 1 | 23 | 25 |
| F2 | T3.15A H 250V | output 2 | 30 | 52 |
| F3 | T3.15A H 250V | output 3 | 38 | 25 |
| F4 | T3.15A H 250V | output 4 | 46 | 52 |
| F5 | T3.15A H 250V | output 5 | 53 | 25 |
| F6 | T3.15A H 250V | output 6 | 61 | 52 |
| F7 | T3.15A H 250V | output 7 | 68 | 25 |
| F8 | T3.15A H 250V | output 8 | 76 | 52 |
| F9 | T3.15A H 250V | output 9 | 84 | 25 |
| F10 | T3.15A H 250V | output 10 | 91 | 52 |
| F11 | T3.15A H 250V | output 11 | 99 | 25 |
| F12 | T3.15A H 250V | output 12 | 107 | 52 |
| F13 | T3.15A H 250V | output 13 | 114 | 25 |
| F14 | T3.15A H 250V | output 14 | 122 | 52 |
| F15 | T3.15A H 250V | output 15 | 129 | 25 |
| F16 | T3.15A H 250V | output 16 | 137 | 52 |
| F33 | 0.5A 30V | 24 V, resets itself | 70 | 135 |

## Relays

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| K1 | HF46F-G/24-HS1T | output 1 | 23 | 96 |
| K2 | HF46F-G/24-HS1T | output 2 | 30 | 96 |
| K3 | HF46F-G/24-HS1T | output 3 | 38 | 96 |
| K4 | HF46F-G/24-HS1T | output 4 | 46 | 96 |
| K5 | HF46F-G/24-HS1T | output 5 | 53 | 96 |
| K6 | HF46F-G/24-HS1T | output 6 | 61 | 96 |
| K7 | HF46F-G/24-HS1T | output 7 | 68 | 96 |
| K8 | HF46F-G/24-HS1T | output 8 | 76 | 96 |
| K9 | HF46F-G/24-HS1T | output 9 | 84 | 96 |
| K10 | HF46F-G/24-HS1T | output 10 | 91 | 96 |
| K11 | HF46F-G/24-HS1T | output 11 | 99 | 96 |
| K12 | HF46F-G/24-HS1T | output 12 | 107 | 96 |
| K13 | HF46F-G/24-HS1T | output 13 | 114 | 96 |
| K14 | HF46F-G/24-HS1T | output 14 | 122 | 96 |
| K15 | HF46F-G/24-HS1T | output 15 | 129 | 96 |
| K16 | HF46F-G/24-HS1T | output 16 | 137 | 96 |

## Current sensors

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| T1 | ZHTM104B | input A | 35 | 116 |
| T2 | ZHTM104B | input B | 120 | 116 |

## Chips

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| U1 | ISO1540DR | separates I2C from the console server | 55 | 136 |
| U2 | LM317 | 3.3 V supply | 100 | 132 |
| U3 | ATtiny3216-SF | controller | 78 | 113 |
| U4 | 74HC595D | outputs 1-8 | 58 | 122 |
| U5 | 74HC595D | outputs 9-16 | 98 | 122 |
| U6 | ULN2803A | relay driver 1-8 | 58 | 110 |
| U7 | ULN2803A | relay driver 9-16 | 98 | 110 |

## Solder jumpers

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| JP1 | ADDR +1 | address +1 | 76 | 122 |
| JP2 | ADDR +2 | address +2 | 78 | 122 |

## Diodes and LEDs

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| D1 | green | output 1 | 18 | 100 |
| D2 | green | output 2 | 26 | 100 |
| D3 | green | output 3 | 34 | 100 |
| D4 | green | output 4 | 41 | 100 |
| D5 | green | output 5 | 49 | 100 |
| D6 | green | output 6 | 57 | 100 |
| D7 | green | output 7 | 64 | 100 |
| D8 | green | output 8 | 72 | 100 |
| D9 | green | output 9 | 79 | 100 |
| D10 | green | output 10 | 87 | 100 |
| D11 | green | output 11 | 95 | 100 |
| D12 | green | output 12 | 102 | 100 |
| D13 | green | output 13 | 110 | 100 |
| D14 | green | output 14 | 118 | 100 |
| D15 | green | output 15 | 125 | 100 |
| D16 | green | output 16 | 133 | 100 |
| D33 | green | status LED | 72 | 125 |
| D34 | SS34 | 24 V the wrong way round | 76 | 136 |
| D35 | SMAJ26A | 24 V too high for a moment | 83 | 134 |

## Resistors

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| R1 | 4.7k |  | 60 | 133 |
| R2 | 4.7k |  | 63 | 133 |
| R3 | 240R |  | 92 | 135 |
| R4 | 390R |  | 92 | 137 |
| R5 | 100k |  | 66 | 108 |
| R6 | 4.7k |  | 66 | 111 |
| R7 | 10k |  | 89 | 113 |
| R8 | 1k |  | 70 | 125 |
| R9 | 10k |  | 43 | 116 |
| R10 | 10k |  | 43 | 118 |
| R11 | 100R |  | 40 | 114 |
| R12 | 1k |  | 43 | 110 |
| R13 | 100R |  | 115 | 114 |
| R14 | 1k |  | 112 | 110 |
| R21 | 10k | LED of output 1 | 22 | 100 |
| R22 | 10k | LED of output 2 | 29 | 100 |
| R23 | 10k | LED of output 3 | 37 | 100 |
| R24 | 10k | LED of output 4 | 45 | 100 |
| R25 | 10k | LED of output 5 | 52 | 100 |
| R26 | 10k | LED of output 6 | 60 | 100 |
| R27 | 10k | LED of output 7 | 68 | 100 |
| R28 | 10k | LED of output 8 | 75 | 100 |
| R29 | 10k | LED of output 9 | 83 | 100 |
| R30 | 10k | LED of output 10 | 90 | 100 |
| R31 | 10k | LED of output 11 | 98 | 100 |
| R32 | 10k | LED of output 12 | 106 | 100 |
| R33 | 10k | LED of output 13 | 113 | 100 |
| R34 | 10k | LED of output 14 | 121 | 100 |
| R35 | 10k | LED of output 15 | 128 | 100 |
| R36 | 10k | LED of output 16 | 136 | 100 |

## Capacitors

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| C1 | 100nF |  | 50 | 138 |
| C2 | 100nF |  | 50 | 133 |
| C3 | 100uF |  | 104 | 144 |
| C4 | 1uF |  | 107 | 132 |
| C5 | 10uF |  | 97 | 138 |
| C6 | 100nF |  | 66 | 114 |
| C7 | 100nF |  | 87 | 113 |
| C8 | 10uF |  | 43 | 120 |
| C9 | 10nF |  | 43 | 112 |
| C10 | 10nF |  | 112 | 112 |
| C11 | 100nF |  | 50 | 122 |
| C12 | 100nF |  | 105 | 122 |

## Test points

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| TP1 | SPARE | spare pin of U3 | 73 | 121 |

## Holes, M3

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| H1 | M3 |  | 5 | 5 |
| H2 | M3 |  | 150 | 5 |
| H3 | M3 |  | 5 | 145 |
| H4 | M3 |  | 150 | 145 |
| H5 | M3 |  | 78 | 128 |
