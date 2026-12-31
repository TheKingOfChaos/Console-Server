# Parts list

Made from the board by `tools/docs.py`. Left and top are the distances in mm from the top left corner of the board to the middle of the part, seen from above with the output terminals at the top.
For terminals, relays, sensors and fuse holders it is their first pin. Order numbers and prices are in [`bom/`](../bom/).

[Connectors](#connectors) · [Fuses](#fuses) · [Relays](#relays) · [Current sensors](#current-sensors) · [Chips](#chips) · [Solder jumpers](#solder-jumpers) · [Diodes and LEDs](#diodes-and-leds) · [Resistors](#resistors) · [Capacitors](#capacitors) · [Test points](#test-points) · [Holes, M3](#holes-m3)

## Connectors

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| J1 | I2C IN | I2C from the console server | 44 | 152 |
| J2 | I2C LINK | I2C to a second board | 58 | 152 |
| J3 | 24V IN | 24 V in | 74 | 149 |
| J4 | 24V LINK | 24 V to a second board | 87 | 149 |
| J5 | UPDI | programming the ATtiny, circuit 1 | 88 | 134 |
| J6 | DEBUG | status as text, circuit 1 | 60 | 134 |
| J7 | 230V IN A | 230 V input A, outputs 1-8 | 14 | 143 |
| J8 | 230V IN B | 230 V input B, outputs 9-16 | 122 | 143 |
| J9 | 230V IN C | 230 V input C, outputs 17-24 | 169 | 143 |
| J10 | 230V IN D | 230 V input D, outputs 25-32 | 277 | 143 |
| J11 | OUT 1 + 2 | outputs 1 and 2 | 23 | 14 |
| J12 | OUT 3 + 4 | outputs 3 and 4 | 38 | 14 |
| J13 | OUT 5 + 6 | outputs 5 and 6 | 53 | 14 |
| J14 | OUT 7 + 8 | outputs 7 and 8 | 68 | 14 |
| J15 | OUT 9 + 10 | outputs 9 and 10 | 84 | 14 |
| J16 | OUT 11 + 12 | outputs 11 and 12 | 99 | 14 |
| J17 | OUT 13 + 14 | outputs 13 and 14 | 114 | 14 |
| J18 | OUT 15 + 16 | outputs 15 and 16 | 129 | 14 |
| J19 | OUT 17 + 18 | outputs 17 and 18 | 178 | 14 |
| J20 | OUT 19 + 20 | outputs 19 and 20 | 193 | 14 |
| J21 | OUT 21 + 22 | outputs 21 and 22 | 208 | 14 |
| J22 | OUT 23 + 24 | outputs 23 and 24 | 223 | 14 |
| J23 | OUT 25 + 26 | outputs 25 and 26 | 239 | 14 |
| J24 | OUT 27 + 28 | outputs 27 and 28 | 254 | 14 |
| J25 | OUT 29 + 30 | outputs 29 and 30 | 269 | 14 |
| J26 | OUT 31 + 32 | outputs 31 and 32 | 284 | 14 |
| J31 | I2C IN | I2C, joined with J1 | 199 | 152 |
| J32 | I2C LINK | I2C, joined with J1 | 213 | 152 |
| J33 | 24V IN | 24 V, joined with J3 | 230 | 149 |
| J34 | 24V LINK | 24 V, joined with J3 | 242 | 149 |
| J35 | UPDI | programming the ATtiny, circuit 2 | 244 | 134 |
| J36 | DEBUG | status as text, circuit 2 | 215 | 134 |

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
| F17 | T3.15A H 250V | output 17 | 178 | 25 |
| F18 | T3.15A H 250V | output 18 | 185 | 52 |
| F19 | T3.15A H 250V | output 19 | 193 | 25 |
| F20 | T3.15A H 250V | output 20 | 201 | 52 |
| F21 | T3.15A H 250V | output 21 | 208 | 25 |
| F22 | T3.15A H 250V | output 22 | 216 | 52 |
| F23 | T3.15A H 250V | output 23 | 223 | 25 |
| F24 | T3.15A H 250V | output 24 | 231 | 52 |
| F25 | T3.15A H 250V | output 25 | 239 | 25 |
| F26 | T3.15A H 250V | output 26 | 246 | 52 |
| F27 | T3.15A H 250V | output 27 | 254 | 25 |
| F28 | T3.15A H 250V | output 28 | 262 | 52 |
| F29 | T3.15A H 250V | output 29 | 269 | 25 |
| F30 | T3.15A H 250V | output 30 | 277 | 52 |
| F31 | T3.15A H 250V | output 31 | 284 | 25 |
| F32 | T3.15A H 250V | output 32 | 292 | 52 |
| F33 | 0.5A 30V | 24 V, resets itself, circuit 1 | 70 | 140 |
| F34 | 0.5A 30V | 24 V, resets itself, circuit 2 | 224 | 140 |

## Relays

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| K1 | HF46F-G/24-HS1T | output 1 | 23 | 102 |
| K2 | HF46F-G/24-HS1T | output 2 | 30 | 102 |
| K3 | HF46F-G/24-HS1T | output 3 | 38 | 102 |
| K4 | HF46F-G/24-HS1T | output 4 | 46 | 102 |
| K5 | HF46F-G/24-HS1T | output 5 | 53 | 102 |
| K6 | HF46F-G/24-HS1T | output 6 | 61 | 102 |
| K7 | HF46F-G/24-HS1T | output 7 | 68 | 102 |
| K8 | HF46F-G/24-HS1T | output 8 | 76 | 102 |
| K9 | HF46F-G/24-HS1T | output 9 | 84 | 102 |
| K10 | HF46F-G/24-HS1T | output 10 | 91 | 102 |
| K11 | HF46F-G/24-HS1T | output 11 | 99 | 102 |
| K12 | HF46F-G/24-HS1T | output 12 | 107 | 102 |
| K13 | HF46F-G/24-HS1T | output 13 | 114 | 102 |
| K14 | HF46F-G/24-HS1T | output 14 | 122 | 102 |
| K15 | HF46F-G/24-HS1T | output 15 | 129 | 102 |
| K16 | HF46F-G/24-HS1T | output 16 | 137 | 102 |
| K17 | HF46F-G/24-HS1T | output 17 | 178 | 102 |
| K18 | HF46F-G/24-HS1T | output 18 | 185 | 102 |
| K19 | HF46F-G/24-HS1T | output 19 | 193 | 102 |
| K20 | HF46F-G/24-HS1T | output 20 | 201 | 102 |
| K21 | HF46F-G/24-HS1T | output 21 | 208 | 102 |
| K22 | HF46F-G/24-HS1T | output 22 | 216 | 102 |
| K23 | HF46F-G/24-HS1T | output 23 | 223 | 102 |
| K24 | HF46F-G/24-HS1T | output 24 | 231 | 102 |
| K25 | HF46F-G/24-HS1T | output 25 | 239 | 102 |
| K26 | HF46F-G/24-HS1T | output 26 | 246 | 102 |
| K27 | HF46F-G/24-HS1T | output 27 | 254 | 102 |
| K28 | HF46F-G/24-HS1T | output 28 | 262 | 102 |
| K29 | HF46F-G/24-HS1T | output 29 | 269 | 102 |
| K30 | HF46F-G/24-HS1T | output 30 | 277 | 102 |
| K31 | HF46F-G/24-HS1T | output 31 | 284 | 102 |
| K32 | HF46F-G/24-HS1T | output 32 | 292 | 102 |

## Current sensors

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| T1 | ZHTM104B | input A | 35 | 121 |
| T2 | ZHTM104B | input B | 120 | 121 |
| T3 | ZHTM104B | input C | 190 | 121 |
| T4 | ZHTM104B | input D | 275 | 121 |

## Chips

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| U1 | ISO1540DR | separates I2C from the console server, circuit 1 | 55 | 141 |
| U2 | LM317 | 3.3 V supply, circuit 1 | 100 | 137 |
| U3 | ATtiny3216-SF | controller, circuit 1 | 78 | 118 |
| U4 | 74HC595D | outputs 1-8 | 58 | 128 |
| U5 | 74HC595D | outputs 9-16 | 98 | 128 |
| U6 | ULN2803A | relay driver 1-8 | 58 | 115 |
| U7 | ULN2803A | relay driver 9-16 | 98 | 115 |
| U11 | ISO1540DR | separates I2C from the console server, circuit 2 | 210 | 141 |
| U12 | LM317 | 3.3 V supply, circuit 2 | 255 | 137 |
| U13 | ATtiny3216-SF | controller, circuit 2 | 232 | 118 |
| U14 | 74HC595D | outputs 17-24 | 212 | 128 |
| U15 | 74HC595D | outputs 25-32 | 252 | 128 |
| U16 | ULN2803A | relay driver 17-24 | 212 | 115 |
| U17 | ULN2803A | relay driver 25-32 | 252 | 115 |

## Solder jumpers

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| JP1 | ADDR +1 | address +1 | 76 | 127 |
| JP2 | ADDR +2 | address +2 | 78 | 127 |
| JP3 | ADDR +1 | address +1, joined on the board | 230 | 127 |
| JP4 | ADDR +2 | address +2 | 234 | 127 |

## Diodes and LEDs

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| D1 | green | output 1 | 18 | 105 |
| D2 | green | output 2 | 26 | 105 |
| D3 | green | output 3 | 34 | 105 |
| D4 | green | output 4 | 41 | 105 |
| D5 | green | output 5 | 49 | 105 |
| D6 | green | output 6 | 57 | 105 |
| D7 | green | output 7 | 64 | 105 |
| D8 | green | output 8 | 72 | 105 |
| D9 | green | output 9 | 79 | 105 |
| D10 | green | output 10 | 87 | 105 |
| D11 | green | output 11 | 95 | 105 |
| D12 | green | output 12 | 102 | 105 |
| D13 | green | output 13 | 110 | 105 |
| D14 | green | output 14 | 118 | 105 |
| D15 | green | output 15 | 125 | 105 |
| D16 | green | output 16 | 133 | 105 |
| D17 | green | output 17 | 174 | 105 |
| D18 | green | output 18 | 181 | 105 |
| D19 | green | output 19 | 189 | 105 |
| D20 | green | output 20 | 196 | 105 |
| D21 | green | output 21 | 204 | 105 |
| D22 | green | output 22 | 212 | 105 |
| D23 | green | output 23 | 219 | 105 |
| D24 | green | output 24 | 227 | 105 |
| D25 | green | output 25 | 234 | 105 |
| D26 | green | output 26 | 242 | 105 |
| D27 | green | output 27 | 250 | 105 |
| D28 | green | output 28 | 257 | 105 |
| D29 | green | output 29 | 265 | 105 |
| D30 | green | output 30 | 273 | 105 |
| D31 | green | output 31 | 280 | 105 |
| D32 | green | output 32 | 288 | 105 |
| D33 | green | status LED, circuit 1 | 72 | 130 |
| D34 | SS34 | 24 V the wrong way round | 76 | 140 |
| D35 | SMAJ26A | 24 V too high for a moment | 83 | 139 |
| D36 | green | status LED, circuit 2 | 227 | 130 |
| D37 | SS34 | 24 V the wrong way round | 230 | 140 |
| D38 | SMAJ26A | 24 V too high for a moment | 238 | 139 |

## Resistors

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| R1 | 4.7k |  | 60 | 138 |
| R2 | 4.7k |  | 63 | 138 |
| R3 | 240R |  | 92 | 140 |
| R4 | 390R |  | 92 | 142 |
| R5 | 100k |  | 66 | 112 |
| R6 | 4.7k |  | 66 | 116 |
| R7 | 10k |  | 89 | 118 |
| R8 | 1k |  | 70 | 130 |
| R9 | 10k |  | 43 | 121 |
| R10 | 10k |  | 43 | 123 |
| R11 | 100R |  | 40 | 119 |
| R12 | 1k |  | 43 | 116 |
| R13 | 100R |  | 115 | 119 |
| R14 | 1k |  | 112 | 116 |
| R21 | 10k | LED of output 1 | 22 | 105 |
| R22 | 10k | LED of output 2 | 29 | 105 |
| R23 | 10k | LED of output 3 | 37 | 105 |
| R24 | 10k | LED of output 4 | 45 | 105 |
| R25 | 10k | LED of output 5 | 52 | 105 |
| R26 | 10k | LED of output 6 | 60 | 105 |
| R27 | 10k | LED of output 7 | 68 | 105 |
| R28 | 10k | LED of output 8 | 75 | 105 |
| R29 | 10k | LED of output 9 | 83 | 105 |
| R30 | 10k | LED of output 10 | 90 | 105 |
| R31 | 10k | LED of output 11 | 98 | 105 |
| R32 | 10k | LED of output 12 | 106 | 105 |
| R33 | 10k | LED of output 13 | 113 | 105 |
| R34 | 10k | LED of output 14 | 121 | 105 |
| R35 | 10k | LED of output 15 | 128 | 105 |
| R36 | 10k | LED of output 16 | 136 | 105 |
| R37 | 10k | LED of output 17 | 177 | 105 |
| R38 | 10k | LED of output 18 | 184 | 105 |
| R39 | 10k | LED of output 19 | 192 | 105 |
| R40 | 10k | LED of output 20 | 200 | 105 |
| R41 | 10k | LED of output 21 | 207 | 105 |
| R42 | 10k | LED of output 22 | 215 | 105 |
| R43 | 10k | LED of output 23 | 223 | 105 |
| R44 | 10k | LED of output 24 | 230 | 105 |
| R45 | 10k | LED of output 25 | 238 | 105 |
| R46 | 10k | LED of output 26 | 245 | 105 |
| R47 | 10k | LED of output 27 | 253 | 105 |
| R48 | 10k | LED of output 28 | 261 | 105 |
| R49 | 10k | LED of output 29 | 268 | 105 |
| R50 | 10k | LED of output 30 | 276 | 105 |
| R51 | 10k | LED of output 31 | 283 | 105 |
| R52 | 10k | LED of output 32 | 291 | 105 |
| R61 | 4.7k |  | 216 | 138 |
| R62 | 4.7k |  | 218 | 138 |
| R63 | 240R |  | 248 | 140 |
| R64 | 390R |  | 248 | 142 |
| R65 | 100k |  | 222 | 112 |
| R66 | 4.7k |  | 222 | 116 |
| R67 | 10k |  | 244 | 118 |
| R68 | 1k |  | 224 | 130 |
| R69 | 10k |  | 198 | 121 |
| R70 | 10k |  | 198 | 123 |
| R71 | 100R |  | 195 | 119 |
| R72 | 1k |  | 198 | 116 |
| R73 | 100R |  | 270 | 119 |
| R74 | 1k |  | 267 | 116 |

## Capacitors

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| C1 | 100nF |  | 50 | 144 |
| C2 | 100nF |  | 50 | 138 |
| C3 | 100uF |  | 104 | 148 |
| C4 | 1uF |  | 107 | 137 |
| C5 | 10uF |  | 97 | 143 |
| C6 | 100nF |  | 66 | 120 |
| C7 | 100nF |  | 87 | 118 |
| C8 | 10uF |  | 43 | 126 |
| C9 | 10nF |  | 43 | 118 |
| C10 | 10nF |  | 112 | 118 |
| C11 | 100nF |  | 50 | 128 |
| C12 | 100nF |  | 105 | 128 |
| C21 | 100nF |  | 204 | 144 |
| C22 | 100nF |  | 204 | 138 |
| C23 | 100uF |  | 260 | 148 |
| C24 | 1uF |  | 262 | 137 |
| C25 | 10uF |  | 252 | 143 |
| C26 | 100nF |  | 222 | 120 |
| C27 | 100nF |  | 242 | 118 |
| C28 | 10uF |  | 198 | 126 |
| C29 | 10nF |  | 198 | 118 |
| C30 | 10nF |  | 267 | 118 |
| C31 | 100nF |  | 205 | 128 |
| C32 | 100nF |  | 260 | 128 |

## Test points

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| TP1 | SPARE | spare pin of U3 | 73 | 126 |
| TP2 | SPARE | spare pin of U13 | 228 | 126 |

## Holes, M3

| Part | Value | Used for | Left | Top |
|---|---|---|---|---|
| H1 | M3 |  | 5 | 5 |
| H2 | M3 |  | 150 | 5 |
| H3 | M3 |  | 5 | 150 |
| H4 | M3 |  | 155 | 146 |
| H5 | M3 |  | 78 | 134 |
| H6 | M3 |  | 160 | 5 |
| H7 | M3 |  | 305 | 5 |
| H9 | M3 |  | 305 | 150 |
| H10 | M3 |  | 232 | 134 |
