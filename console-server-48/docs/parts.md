# Parts list

Made from the board by `tools/docs.py`. Left and top are the distances in mm from the top left corner of the board to the middle of the part, seen from above with the RJ45 blocks at the bottom.
Order numbers and prices are in [`bom/`](../bom/).

Not fitted: C57, C58, C59, R17, R18, R43, R48, R50, R52.

[Chips](#chips) · [Connectors and jumpers](#connectors-and-jumpers) · [Solder jumpers](#solder-jumpers) · [Fuses](#fuses) · [Transistors](#transistors) · [Diodes and LEDs](#diodes-and-leds) · [Coils](#coils) · [Ferrite beads](#ferrite-beads) · [Crystals](#crystals) · [Resistors](#resistors) · [Capacitors](#capacitors) · [Test points](#test-points) · [Holes](#holes)

## Chips

| Part | Value | Belongs to | Left | Top |
|---|---|---|---|---|
| U1 | CH348L | C1 | 47 | 95 |
| U2 | CH348L | C2 | 105 | 95 |
| U3 | CH348L | C3 | 166 | 95 |
| U4 | CH348L | C4 | 224 | 95 |
| U5 | CH348L | C5 | 285 | 95 |
| U6 | CH348L | C6 | 343 | 95 |
| U7 | LM317 | 24 V input and converters | 96 | 52 |
| U8 | TPS54560BDDAR | 24 V input and converters | 16 | 30 |
| U9 | TPS54360BDDAR | 24 V input and converters | 16 | 50 |
| U11 | MAX3232EIDR | C1 | 26 | 118 |
| U12 | MAX3232EIDR | C1 | 40 | 118 |
| U13 | MAX3232EIDR | C1 | 54 | 118 |
| U14 | MAX3232EIDR | C1 | 69 | 118 |
| U15 | MAX3232EIDR | C2 | 83 | 118 |
| U16 | MAX3232EIDR | C2 | 98 | 118 |
| U17 | MAX3232EIDR | C2 | 112 | 118 |
| U18 | MAX3232EIDR | C2 | 126 | 118 |
| U19 | MAX3232EIDR | C3 | 145 | 118 |
| U20 | MAX3232EIDR | C3 | 159 | 118 |
| U21 | MAX3232EIDR | C3 | 173 | 118 |
| U22 | MAX3232EIDR | C3 | 188 | 118 |
| U23 | MAX3232EIDR | C4 | 202 | 118 |
| U24 | MAX3232EIDR | C4 | 217 | 118 |
| U25 | MAX3232EIDR | C4 | 231 | 118 |
| U26 | MAX3232EIDR | C4 | 245 | 118 |
| U27 | MAX3232EIDR | C5 | 264 | 118 |
| U28 | MAX3232EIDR | C5 | 278 | 118 |
| U29 | MAX3232EIDR | C5 | 292 | 118 |
| U30 | MAX3232EIDR | C5 | 307 | 118 |
| U31 | MAX3232EIDR | C6 | 321 | 118 |
| U32 | MAX3232EIDR | C6 | 336 | 118 |
| U33 | MAX3232EIDR | C6 | 350 | 118 |
| U34 | MAX3232EIDR | C6 | 364 | 118 |
| U40 | USB2517I-JZX | USB hub | 195 | 25 |
| U41 | ATtiny3216-SF | ATtiny | 106 | 34 |
| U42 | SP3232EEN-L/TR | Raspberry Pi | 112 | 12 |
| U43 | LM74700QDBVRQ1 | Raspberry Pi | 125 | 58 |
| U44 | 24C02/TR | USB hub | 209 | 28 |
| U45 | 24LC32A-I/SN | Raspberry Pi | 125 | 26 |
| U46 | PRTR5V0U2F | USB hub | 181 | 14 |
| U47 | INA219AIDCNR | 24 V input and converters | 46 | 36 |
| U48 | INA219AIDCNR | 24 V input and converters | 45 | 50 |
| U49 | INA237AIDGSR | 24 V input and converters | 50 | 64 |
| U50 | TPS25821DSSR | USB sockets | 153 | 12 |
| U51 | PRTR5V0U2F | USB sockets | 160 | 14 |

## Connectors and jumpers

| Part | Value | Belongs to | Left | Top |
|---|---|---|---|---|
| J1 | USB-C | USB hub | 181 | 4 |
| J2 | RPi GPIO 2x20 | Raspberry Pi | 135 | 57 |
| J6 | PI_CONSOLE | Raspberry Pi | 145 | 24 |
| J7 | UPDI | ATtiny | 145 | 13 |
| J10 | 24V IN A/B | 24 V input and converters | 54 | 5 |
| J11 | BUCK5_IN | 24 V input and converters | 4 | 34 |
| J12 | BUCK3_IN | 24 V input and converters | 4 | 54 |
| J13 | HUB_3V3 | USB hub | 213 | 8 |
| J19 | MCU_UART | ATtiny | 145 | 35 |
| J20 | I2C | ATtiny | 8 | 130 |
| J21 | I2C | ATtiny | 144 | 80 |
| J22 | QWIIC | ATtiny | 142 | 74 |
| J23 | FAN 24V | 24 V input and converters | 16 | 4 |
| J24 | FAN 24V | 24 V input and converters | 62 | 4 |
| J25 | FAN 24V | 24 V input and converters | 75 | 4 |
| J26 | USB 1 | USB sockets | 160 | 4 |
| J31 | UART_3V3 | C1 | 58 | 80 |
| J32 | UART_3V3 | C2 | 115 | 80 |
| J33 | UART_3V3 | C3 | 177 | 80 |
| J34 | UART_3V3 | C4 | 234 | 80 |
| J35 | UART_3V3 | C5 | 296 | 80 |
| J36 | UART_3V3 | C6 | 353 | 80 |
| J51 | HC-RJ45-059D-2x8-2-04 | Ports 01-16 | 76 | 139 |
| J52 | HC-RJ45-059D-2x8-2-04 | Ports 17-32 | 195 | 139 |
| J53 | HC-RJ45-059D-2x8-2-04 | Ports 33-48 | 314 | 139 |

## Solder jumpers

| Part | Value | Belongs to | Left | Top |
|---|---|---|---|---|
| JP1 | WP_EN | Raspberry Pi | 129 | 30 |
| JP2 | 100n/22u | ATtiny | 100 | 25 |

## Fuses

| Part | Value | Belongs to | Left | Top |
|---|---|---|---|---|
| F2 | JFC1206-1300FS | 24 V input and converters | 57 | 29 |
| F3 | 0440005.WRA | 24 V input and converters | 60 | 14 |
| F4 | 0440005.WRA | 24 V input and converters | 53 | 14 |

## Transistors

| Part | Value | Belongs to | Left | Top |
|---|---|---|---|---|
| Q1 | AO4430 | Raspberry Pi | 130 | 58 |
| Q2 | IRFR5305TRPBF | 24 V input and converters | 57 | 38 |

## Diodes and LEDs

| Part | Value | Belongs to | Left | Top |
|---|---|---|---|---|
| D1 | B560C | 24 V input and converters | 18 | 20 |
| D2 | B360A | 24 V input and converters | 21 | 44 |
| D3 | SMAJ26A | 24 V input and converters | 63 | 37 |
| D4 | BZT52C15 | 24 V input and converters | 56 | 43 |
| D5 | green | 24 V input and converters | 3 | 43 |
| D6 | green | 24 V input and converters | 3 | 45 |
| D7 | green | 24 V input and converters | 3 | 47 |
| D8 | green | 24 V input and converters | 3 | 50 |
| D9 | SMAJ6.0A | Raspberry Pi | 117 | 58 |
| D10 | green | Raspberry Pi | 148 | 67 |
| D11 | green | USB hub | 213 | 11 |
| D12 | green | ATtiny | 143 | 67 |
| D13 | green | C1 | 66 | 81 |
| D14 | green | C1 | 66 | 78 |
| D15 | green | C2 | 124 | 81 |
| D16 | green | C2 | 124 | 78 |
| D17 | SS510C | 24 V input and converters | 60 | 21 |
| D18 | SS510C | 24 V input and converters | 53 | 21 |
| D19 | green | 24 V input and converters | 72 | 12 |
| D20 | green | 24 V input and converters | 72 | 18 |
| D21 | green | C3 | 185 | 81 |
| D22 | green | C3 | 185 | 78 |
| D23 | green | C4 | 243 | 81 |
| D24 | green | C4 | 243 | 78 |
| D25 | green | C5 | 304 | 81 |
| D26 | green | C5 | 304 | 78 |
| D27 | green | C6 | 362 | 81 |
| D28 | green | C6 | 362 | 78 |
| D29 | B560C | 24 V input and converters | 18 | 13 |

## Coils

| Part | Value | Belongs to | Left | Top |
|---|---|---|---|---|
| L1 | 10uH | 24 V input and converters | 31 | 30 |
| L2 | 10uH | 24 V input and converters | 28 | 50 |
| L3 | 10uH | 24 V input and converters | 54 | 48 |

## Ferrite beads

| Part | Value | Belongs to | Left | Top |
|---|---|---|---|---|
| FB1 | BLM18KG601SN1D | USB hub | 202 | 27 |

## Crystals

| Part | Value | Belongs to | Left | Top |
|---|---|---|---|---|
| X1 | 24MHz | USB hub | 185 | 31 |
| X2 | 8MHz | C1 | 34 | 95 |
| X3 | 8MHz | C2 | 91 | 95 |
| X4 | 8MHz | C3 | 153 | 95 |
| X5 | 8MHz | C4 | 210 | 95 |
| X6 | 8MHz | C5 | 272 | 95 |
| X7 | 8MHz | C6 | 329 | 95 |

## Resistors

| Part | Value | Belongs to | Left | Top |
|---|---|---|---|---|
| R1 | 243k | 24 V input and converters | 10 | 32 |
| R2 | 16.9k | 24 V input and converters | 20 | 26 |
| R3 | 53.6k | 24 V input and converters | 38 | 38 |
| R4 | 10k | 24 V input and converters | 20 | 37 |
| R5 | 243k | 24 V input and converters | 12 | 57 |
| R6 | 16.9k | 24 V input and converters | 20 | 57 |
| R7 | 31.6k | 24 V input and converters | 40 | 54 |
| R8 | 10k | 24 V input and converters | 20 | 60 |
| R9 | 240 | 24 V input and converters | 91 | 45 |
| R10 | 5m | 24 V input and converters | 46 | 28 |
| R11 | 10m | 24 V input and converters | 40 | 50 |
| R12 | 22k | 24 V input and converters | 7 | 43 |
| R13 | 2.2k | 24 V input and converters | 7 | 45 |
| R14 | 470 | 24 V input and converters | 7 | 47 |
| R15 | 470 | 24 V input and converters | 7 | 50 |
| R16 | 390 | 24 V input and converters | 91 | 47 |
| R17 | 4.7k (not fitted) | Raspberry Pi | 130 | 53 |
| R18 | 4.7k (not fitted) | Raspberry Pi | 132 | 53 |
| R19 | 2.2k | Raspberry Pi | 132 | 69 |
| R20 | 3.9k | Raspberry Pi | 132 | 22 |
| R21 | 3.9k | Raspberry Pi | 141 | 22 |
| R22 | 10k | Raspberry Pi | 129 | 22 |
| R23 | 5.1k | USB hub | 184 | 13 |
| R24 | 5.1k | USB hub | 178 | 11 |
| R25 | 47k | USB hub | 193 | 16 |
| R26 | 100k | USB hub | 192 | 14 |
| R27 | 1M | USB hub | 190 | 9 |
| R28 | 10k | USB hub | 196 | 18 |
| R29 | 10k | USB hub | 196 | 14 |
| R30 | 10k | USB hub | 198 | 18 |
| R31 | 10k | USB hub | 188 | 18 |
| R32 | 10k | USB hub | 202 | 29 |
| R33 | 12k | USB hub | 188 | 33 |
| R34 | 10k | 24 V input and converters | 52 | 41 |
| R35 | 470 | USB hub | 216 | 12 |
| R36 | 47k | ATtiny | 100 | 22 |
| R37 | 4.3k | ATtiny | 98 | 30 |
| R38 | 4.7k | ATtiny | 98 | 32 |
| R39 | 4.7k | ATtiny | 98 | 34 |
| R40 | 10k | ATtiny | 100 | 43 |
| R41 | 10k | ATtiny | 98 | 40 |
| R42 | 10k | ATtiny | 144 | 102 |
| R43 | 1M (not fitted) | USB hub | 184 | 27 |
| R44 | 100k | ATtiny | 144 | 104 |
| R45 | 10k | ATtiny | 112 | 42 |
| R46 | 1k | ATtiny | 112 | 26 |
| R47 | 0 | Ports 01-16 | 16 | 131 |
| R48 | 1M (not fitted) | Ports 01-16 | 16 | 134 |
| R49 | 0 | Ports 17-32 | 248 | 109 |
| R50 | 1M (not fitted) | Ports 17-32 | 252 | 109 |
| R51 | 0 | Ports 33-48 | 374 | 131 |
| R52 | 1M (not fitted) | Ports 33-48 | 374 | 134 |
| R53 | 470 | C1 | 70 | 81 |
| R54 | 470 | C1 | 70 | 78 |
| R55 | 470 | C2 | 127 | 81 |
| R56 | 470 | C2 | 127 | 78 |
| R57 | 470 | C3 | 189 | 81 |
| R58 | 470 | C3 | 189 | 78 |
| R59 | 470 | C4 | 246 | 81 |
| R60 | 470 | C4 | 246 | 78 |
| R61 | 470 | C5 | 308 | 81 |
| R62 | 470 | C5 | 308 | 78 |
| R63 | 470 | C6 | 365 | 81 |
| R64 | 470 | C6 | 365 | 78 |
| R68 | 10m | 24 V input and converters | 50 | 59 |
| R69 | 4.7k | Raspberry Pi | 141 | 17 |
| R70 | 22k | 24 V input and converters | 67 | 12 |
| R71 | 22k | 24 V input and converters | 67 | 18 |
| R72 | 100k | 24 V input and converters | 67 | 14 |
| R73 | 47k | 24 V input and converters | 67 | 16 |
| R74 | 2.2k | 24 V input and converters | 72 | 16 |
| R81 | 100k | USB sockets | 157 | 13 |
| R82 | 1M | USB sockets | 164 | 13 |

## Capacitors

| Part | Value | Belongs to | Left | Top |
|---|---|---|---|---|
| C1 | 100nF | 24 V input and converters | 91 | 57 |
| C2 | 10uF | 24 V input and converters | 12 | 36 |
| C3 | 10uF | 24 V input and converters | 11 | 24 |
| C4 | 100nF | 24 V input and converters | 12 | 21 |
| C5 | 4.7nF | 24 V input and converters | 26 | 22 |
| C6 | 47pF | 24 V input and converters | 20 | 34 |
| C7 | 100nF | 24 V input and converters | 10 | 28 |
| C8 | 22uF | 24 V input and converters | 41 | 24 |
| C9 | 22uF | 24 V input and converters | 41 | 28 |
| C10 | 22uF | 24 V input and converters | 41 | 32 |
| C11 | 22uF | 24 V input and converters | 41 | 35 |
| C12 | 10uF | 24 V input and converters | 12 | 44 |
| C13 | 100nF | 24 V input and converters | 12 | 54 |
| C14 | 4.7nF | 24 V input and converters | 24 | 57 |
| C15 | 47pF | 24 V input and converters | 20 | 54 |
| C16 | 100nF | 24 V input and converters | 12 | 42 |
| C17 | 22uF | 24 V input and converters | 35 | 46 |
| C18 | 22uF | 24 V input and converters | 35 | 50 |
| C19 | 22uF | 24 V input and converters | 35 | 54 |
| C20 | 100nF | 24 V input and converters | 42 | 46 |
| C21 | 100nF | 24 V input and converters | 48 | 47 |
| C22 | 1uF | 24 V input and converters | 4 | 29 |
| C23 | 10uF | 24 V input and converters | 43 | 39 |
| C24 | 100nF | Raspberry Pi | 122 | 55 |
| C25 | 100nF | 24 V input and converters | 89 | 52 |
| C26 | 10uF | Raspberry Pi | 122 | 61 |
| C27 | 470uF | Raspberry Pi | 145 | 49 |
| C28 | 220uF | Raspberry Pi | 145 | 59 |
| C29 | 10uF | Raspberry Pi | 131 | 66 |
| C30 | 100nF | Raspberry Pi | 117 | 6 |
| C31 | 100nF | Raspberry Pi | 107 | 6 |
| C32 | 100nF | Raspberry Pi | 108 | 19 |
| C33 | 100nF | Raspberry Pi | 105 | 7 |
| C34 | 100nF | Raspberry Pi | 108 | 22 |
| C35 | 100nF | Raspberry Pi | 128 | 64 |
| C36 | 4.7nF | USB hub | 188 | 9 |
| C37 | 100nF | USB hub | 193 | 18 |
| C38 | 1uF | USB hub | 202 | 25 |
| C39 | 100nF | USB hub | 204 | 25 |
| C40 | 1uF | USB hub | 188 | 29 |
| C41 | 100nF | USB hub | 186 | 27 |
| C42 | 4.7uF | USB hub | 203 | 21 |
| C43 | 4.7uF | USB hub | 200 | 33 |
| C44 | 100nF | USB hub | 188 | 36 |
| C45 | 100nF | USB hub | 188 | 22 |
| C46 | 100uF | 24 V input and converters | 32 | 8 |
| C47 | 100nF | USB hub | 186 | 23 |
| C48 | 100nF | USB hub | 200 | 36 |
| C49 | 100nF | USB hub | 190 | 18 |
| C50 | 100nF | USB hub | 185 | 34 |
| C51 | 100nF | USB hub | 206 | 22 |
| C52 | 100nF | USB hub | 218 | 5 |
| C53 | 100nF | ATtiny | 149 | 20 |
| C54 | 1uF | ATtiny | 96 | 27 |
| C55 | 100nF | ATtiny | 97 | 20 |
| C56 | 22uF | ATtiny | 103 | 18 |
| C57 | 4.7nF (not fitted) | Ports 01-16 | 16 | 128 |
| C58 | 4.7nF (not fitted) | Ports 17-32 | 244 | 109 |
| C59 | 4.7nF (not fitted) | Ports 33-48 | 374 | 128 |
| C60 | 15pF | C1 | 34 | 91 |
| C61 | 15pF | C1 | 34 | 98 |
| C62 | 15pF | USB hub | 182 | 33 |
| C63 | 15pF | USB hub | 188 | 26 |
| C64 | 100nF | C1 | 36 | 89 |
| C65 | 100nF | C1 | 36 | 100 |
| C66 | 100nF | C1 | 42 | 106 |
| C67 | 100nF | C1 | 53 | 106 |
| C68 | 100nF | C1 | 58 | 89 |
| C69 | 100nF | C1 | 41 | 84 |
| C70 | 10uF | C1 | 60 | 84 |
| C71 | 100nF | C1 | 19 | 123 |
| C72 | 100nF | C1 | 32 | 123 |
| C73 | 100nF | C1 | 21 | 113 |
| C74 | 100nF | C1 | 28 | 125 |
| C75 | 100nF | C1 | 29 | 113 |
| C76 | 100nF | C1 | 34 | 123 |
| C77 | 100nF | C1 | 46 | 123 |
| C78 | 100nF | C1 | 35 | 113 |
| C79 | 100nF | C1 | 42 | 125 |
| C80 | 100nF | C1 | 44 | 113 |
| C81 | 100nF | C1 | 48 | 123 |
| C82 | 100nF | C1 | 61 | 123 |
| C83 | 100nF | C1 | 50 | 113 |
| C84 | 100nF | C1 | 56 | 125 |
| C85 | 100nF | C1 | 58 | 113 |
| C86 | 100nF | C1 | 62 | 123 |
| C87 | 100nF | C1 | 75 | 123 |
| C88 | 100nF | C1 | 64 | 113 |
| C89 | 100nF | C1 | 71 | 125 |
| C90 | 100nF | C1 | 72 | 113 |
| C91 | 15pF | C2 | 91 | 91 |
| C92 | 15pF | C2 | 91 | 98 |
| C93 | 100nF | C2 | 94 | 89 |
| C94 | 100nF | C2 | 94 | 100 |
| C95 | 100nF | C2 | 100 | 106 |
| C96 | 100nF | C2 | 111 | 106 |
| C97 | 100nF | C2 | 116 | 89 |
| C98 | 100nF | C2 | 99 | 84 |
| C99 | 10uF | C2 | 118 | 84 |
| C100 | 100nF | C2 | 77 | 123 |
| C101 | 100nF | C2 | 90 | 123 |
| C102 | 100nF | C2 | 78 | 113 |
| C103 | 100nF | C2 | 85 | 125 |
| C104 | 100nF | C2 | 87 | 113 |
| C105 | 100nF | C2 | 91 | 123 |
| C106 | 100nF | C2 | 104 | 123 |
| C107 | 100nF | C2 | 93 | 113 |
| C108 | 100nF | C2 | 99 | 125 |
| C109 | 100nF | C2 | 101 | 113 |
| C110 | 100nF | C2 | 106 | 123 |
| C111 | 100nF | C2 | 118 | 123 |
| C112 | 100nF | C2 | 107 | 113 |
| C113 | 100nF | C2 | 114 | 125 |
| C114 | 100nF | C2 | 115 | 113 |
| C115 | 100nF | C2 | 120 | 123 |
| C116 | 100nF | C2 | 133 | 123 |
| C117 | 100nF | C2 | 122 | 113 |
| C118 | 100nF | C2 | 128 | 125 |
| C119 | 100nF | C2 | 130 | 113 |
| C120 | 15pF | C3 | 153 | 91 |
| C121 | 15pF | C3 | 153 | 98 |
| C122 | 100nF | C3 | 155 | 89 |
| C123 | 100nF | C3 | 155 | 100 |
| C124 | 100nF | C3 | 161 | 106 |
| C125 | 100nF | C3 | 172 | 106 |
| C126 | 100nF | C3 | 177 | 89 |
| C127 | 100nF | C3 | 160 | 84 |
| C128 | 10uF | C3 | 179 | 84 |
| C129 | 100nF | C3 | 138 | 123 |
| C130 | 100nF | C3 | 151 | 123 |
| C131 | 100nF | C3 | 140 | 113 |
| C132 | 100nF | C3 | 147 | 125 |
| C133 | 100nF | C3 | 148 | 113 |
| C134 | 100nF | C3 | 153 | 123 |
| C135 | 100nF | C3 | 165 | 123 |
| C136 | 100nF | C3 | 154 | 113 |
| C137 | 100nF | C3 | 161 | 125 |
| C138 | 100nF | C3 | 163 | 113 |
| C139 | 100nF | C3 | 167 | 123 |
| C140 | 100nF | C3 | 180 | 123 |
| C141 | 100nF | C3 | 169 | 113 |
| C142 | 100nF | C3 | 175 | 125 |
| C143 | 100nF | C3 | 177 | 113 |
| C144 | 100nF | C3 | 181 | 123 |
| C145 | 100nF | C3 | 194 | 123 |
| C146 | 100nF | C3 | 183 | 113 |
| C147 | 100nF | C3 | 190 | 125 |
| C148 | 100nF | C3 | 191 | 113 |
| C149 | 15pF | C4 | 210 | 91 |
| C150 | 15pF | C4 | 210 | 98 |
| C151 | 100nF | C4 | 213 | 89 |
| C152 | 100nF | C4 | 213 | 100 |
| C153 | 100nF | C4 | 219 | 106 |
| C154 | 100nF | C4 | 230 | 106 |
| C155 | 100nF | C4 | 235 | 89 |
| C156 | 100nF | C4 | 218 | 84 |
| C157 | 10uF | C4 | 237 | 84 |
| C158 | 100nF | C4 | 196 | 123 |
| C159 | 100nF | C4 | 209 | 123 |
| C160 | 100nF | C4 | 197 | 113 |
| C161 | 100nF | C4 | 204 | 125 |
| C162 | 100nF | C4 | 206 | 113 |
| C163 | 100nF | C4 | 210 | 123 |
| C164 | 100nF | C4 | 223 | 123 |
| C165 | 100nF | C4 | 212 | 113 |
| C166 | 100nF | C4 | 218 | 125 |
| C167 | 100nF | C4 | 220 | 113 |
| C168 | 100nF | C4 | 225 | 123 |
| C169 | 100nF | C4 | 237 | 123 |
| C170 | 100nF | C4 | 226 | 113 |
| C171 | 100nF | C4 | 233 | 125 |
| C172 | 100nF | C4 | 234 | 113 |
| C173 | 100nF | C4 | 239 | 123 |
| C174 | 1uF | USB hub | 185 | 11 |
| C175 | 100nF | 24 V input and converters | 54 | 64 |
| C176 | 100nF | ATtiny | 82 | 36 |
| C177 | 100nF | C4 | 252 | 123 |
| C178 | 100nF | C4 | 241 | 113 |
| C179 | 100nF | C4 | 247 | 125 |
| C180 | 100nF | C4 | 249 | 113 |
| C181 | 15pF | C5 | 272 | 91 |
| C182 | 15pF | C5 | 272 | 98 |
| C183 | 100nF | C5 | 274 | 89 |
| C184 | 100nF | C5 | 274 | 100 |
| C185 | 100nF | C5 | 280 | 106 |
| C186 | 100nF | C5 | 291 | 106 |
| C187 | 100nF | C5 | 296 | 89 |
| C188 | 100nF | C5 | 279 | 84 |
| C189 | 10uF | C5 | 298 | 84 |
| C190 | 100nF | C5 | 257 | 123 |
| C191 | 100nF | C5 | 270 | 123 |
| C192 | 100nF | C5 | 259 | 113 |
| C193 | 100nF | C5 | 266 | 125 |
| C194 | 100nF | C5 | 267 | 113 |
| C195 | 100nF | C5 | 272 | 123 |
| C196 | 100nF | C5 | 284 | 123 |
| C197 | 100nF | C5 | 273 | 113 |
| C198 | 100nF | C5 | 280 | 125 |
| C199 | 100nF | C5 | 282 | 113 |
| C200 | 100nF | C5 | 286 | 123 |
| C201 | 100nF | C5 | 299 | 123 |
| C202 | 100nF | C5 | 288 | 113 |
| C203 | 100nF | C5 | 294 | 125 |
| C204 | 100nF | C5 | 296 | 113 |
| C205 | 100nF | C5 | 300 | 123 |
| C206 | 100nF | C5 | 313 | 123 |
| C207 | 100nF | C5 | 302 | 113 |
| C208 | 100nF | C5 | 309 | 125 |
| C209 | 100nF | C5 | 310 | 113 |
| C210 | 15pF | C6 | 329 | 91 |
| C211 | 15pF | C6 | 329 | 98 |
| C212 | 100nF | C6 | 332 | 89 |
| C213 | 100nF | C6 | 332 | 100 |
| C214 | 100nF | C6 | 338 | 106 |
| C215 | 100nF | C6 | 349 | 106 |
| C216 | 100nF | C6 | 354 | 89 |
| C217 | 100nF | C6 | 337 | 84 |
| C218 | 10uF | C6 | 356 | 84 |
| C219 | 100nF | C6 | 315 | 123 |
| C220 | 100nF | C6 | 328 | 123 |
| C221 | 100nF | C6 | 316 | 113 |
| C222 | 100nF | C6 | 323 | 125 |
| C223 | 100nF | C6 | 325 | 113 |
| C224 | 100nF | C6 | 329 | 123 |
| C225 | 100nF | C6 | 342 | 123 |
| C226 | 100nF | C6 | 331 | 113 |
| C227 | 100nF | C6 | 337 | 125 |
| C228 | 100nF | C6 | 339 | 113 |
| C229 | 100nF | C6 | 344 | 123 |
| C230 | 100nF | C6 | 356 | 123 |
| C231 | 100nF | C6 | 345 | 113 |
| C232 | 100nF | C6 | 352 | 125 |
| C233 | 100nF | C6 | 353 | 113 |
| C234 | 100nF | C6 | 358 | 123 |
| C235 | 100nF | C6 | 371 | 123 |
| C236 | 100nF | C6 | 360 | 113 |
| C237 | 100nF | C6 | 366 | 125 |
| C238 | 100nF | C6 | 368 | 113 |
| C301 | 10uF | 24 V input and converters | 66 | 34 |
| C302 | 10uF | 24 V input and converters | 70 | 34 |
| C311 | 220uF | USB sockets | 150 | 4 |
| C312 | 10uF | USB sockets | 152 | 9 |
| C313 | 4.7uF | USB sockets | 163 | 11 |
| C314 | 4.7nF | USB sockets | 164 | 15 |

## Test points

| Part | Value | Belongs to | Left | Top |
|---|---|---|---|---|
| TP1 | +24V_RAW | 24 V input and converters | 51 | 28 |
| TP2 | +24V | 24 V input and converters | 8 | 52 |
| TP3 | +5V | 24 V input and converters | 43 | 42 |
| TP4 | +3.3V | 24 V input and converters | 46 | 45 |
| TP5 | +3V3_MCU | 24 V input and converters | 45 | 54 |
| TP6 | GND | 24 V input and converters | 8 | 58 |
| TP7 | PI_5V | Raspberry Pi | 139 | 69 |
| TP8 | PI3.3 | Raspberry Pi | 129 | 68 |
| TP9 | PI_SDA | Raspberry Pi | 135 | 67 |
| TP10 | PI_SCL | Raspberry Pi | 135 | 70 |
| TP11 | PITXD | Raspberry Pi | 142 | 10 |
| TP12 | PIRXD | Raspberry Pi | 144 | 43 |
| TP13 | VBUS_UP | USB hub | 176 | 11 |
| TP14 | HUB_MR_N | USB hub | 189 | 15 |
| TP15 | HUB_SDA | USB hub | 213 | 23 |
| TP16 | HUB_SCL | USB hub | 210 | 23 |
| TP17 | GND | USB hub | 203 | 11 |
| TP18 | PA7 | ATtiny | 81 | 33 |
| TP19 | ALERT | ATtiny | 144 | 99 |
| TP20 | RESET_REQ | ATtiny | 144 | 107 |
| TP21 | UART_RST_N | ATtiny | 225 | 40 |
| TP22 | INA_SDA | ATtiny | 48 | 50 |
| TP23 | INA_SCL | ATtiny | 48 | 53 |
| TP24 | GND | Ports 01-16 | 16 | 137 |
| TP25 | GND | Ports 17-32 | 256 | 109 |
| TP26 | GND | Ports 33-48 | 374 | 137 |
| TP27 | VCC3 | C1 | 64 | 84 |
| TP28 | GND | C1 | 68 | 84 |
| TP29 | VCC3 | C2 | 122 | 84 |
| TP30 | GND | C2 | 126 | 84 |
| TP31 | VCC3 | C3 | 183 | 84 |
| TP32 | GND | C3 | 187 | 84 |
| TP33 | VCC3 | C4 | 241 | 84 |
| TP34 | GND | C4 | 245 | 84 |
| TP35 | VCC3 | C5 | 302 | 84 |
| TP36 | GND | C5 | 306 | 84 |
| TP37 | Q1_GATE | Raspberry Pi | 120 | 68 |
| TP38 | LM_VCAP | Raspberry Pi | 116 | 68 |
| TP39 | +5V | Raspberry Pi | 120 | 72 |
| TP40 | GND | Raspberry Pi | 116 | 72 |
| TP41 | VCC3 | C6 | 360 | 84 |
| TP42 | GND | C6 | 364 | 84 |

## Holes

| Part | Value | Belongs to | Left | Top |
|---|---|---|---|---|
| H1 | M3 slot | Root | 5 | 5 |
| H2 | M3 slot | Root | 5 | 150 |
| H3 | M3 slot | Root | 385 | 150 |
| H4 | M3 slot | Root | 385 | 5 |
| H5 | M2.5 Pi | Root | 136 | 62 |
| H6 | M2.5 Pi | Root | 136 | 4 |
| H7 | M2.5 Pi | Root | 88 | 62 |
| H8 | M2.5 Pi | Root | 88 | 4 |
| H9 | M3 slot | Root | 235 | 5 |
| H10 | M3 slot | Root | 257 | 66 |
