# Parts map

<!-- Written by tools/parts_map.py. Do not edit it by hand. -->

Every part on the board, and where to find it. The board is divided into squares of 10 × 10 mm: letters from left to right,
numbers from top to bottom. All parts are on the top side.

1. Find the part in the list below. It gives the square, for example **C7**.
2. Open the map of your board and look in that square.

The labels are small: open the picture and zoom in.

- [Rev D map](img/rev-d-parts.svg)
- [Rev C1 map](img/rev-c1-parts.svg)

![Rev D parts map](img/rev-d-parts.svg)

## Parts list

[Chips](#chips) · [Connectors and jumpers](#connectors-and-jumpers) · [Solder jumpers](#solder-jumpers) · [Diodes and LEDs](#diodes-and-leds) · [Fuses](#fuses) · [Transistors](#transistors) · [Coils](#coils) · [Ferrite beads](#ferrite-beads) · [Crystals](#crystals) · [Resistors](#resistors) · [Capacitors](#capacitors) · [Test points](#test-points) · [Mounting holes](#mounting-holes)

A dash means that the board does not have this part. FT1 to FT4 are the four USB chips with their ports, see
[Power jumpers](hardware.md#power-jumpers). What each connector and test point does is in the
[hardware reference](hardware.md).

### Chips

| Part | Value | Section | Rev C1 | Rev D |
|---|---|---|---|---|
| U1 | FT4232HL | FT1 | D10 | D10 |
| U2 | FT4232HL | FT2 | G10 | G10 |
| U3 | FT4232HL | FT3 | I10 | I10 |
| U4 | FT4232HL | FT4 | L10 | L10 |
| U5 | USB2514BI-AEZG-TR | USB hub | H3 | H3 |
| U6 | ATtiny3216-SF | ATtiny | K4 | K4 |
| U7 | LM317 | Power | J6 | J6 |
| U8 | TPS54560BDDAR | Power | B4 | B4 |
| U9 | TPS54360BDDAR | Power | B6 | B6 |
| U10 | MAX3232EIDR | FT1 | C12 | C12 |
| U11 | MAX3232EIDR | FT1 | D12 | D12 |
| U12 | MAX3232EIDR | FT2 | F12 | F12 |
| U13 | MAX3232EIDR | FT2 | G12 | G12 |
| U14 | MAX3232EIDR | FT3 | I12 | I12 |
| U15 | MAX3232EIDR | FT3 | J12 | J12 |
| U16 | MAX3232EIDR | FT4 | L12 | L12 |
| U17 | MAX3232EIDR | FT4 | M12 | M12 |
| U18 | SP3232EEN-L/TR | Pi | L2 | L2 |
| U19 | LM74700QDBVRQ1 | Pi | M6 | M6 |
| U20 | 24LC02B-I/SN | USB hub | I3 | I3 |
| U21 | 24LC32A-I/SN | Pi | M3 | M3 |
| U22 | PRTR5V0U2F | USB hub | H2 | H2 |
| U23 | INA219AIDCNR | Power | E4 | E4 |
| U24 | INA219AIDCNR | Power | E6 | E6 |
| U31 | 93LC46BT-I/SN | FT1 | C9 | C9 |
| U32 | 93LC46BT-I/SN | FT2 | F9 | F9 |
| U33 | 93LC46BT-I/SN | FT3 | J9 | J9 |
| U34 | 93LC46BT-I/SN | FT4 | K9 | K9 |
| U35 | INA237AIDGSR | Power | F7 | F7 |

### Connectors and jumpers

| Part | Value | Section | Rev C1 | Rev D |
|---|---|---|---|---|
| J1 | USB-C | USB hub | H1 | H1 |
| J2 | RPi GPIO 2x20 | Pi | N4 | N4 |
| J3 | PWR_CHAIN | Power | O13 | O13 |
| J4 | PWR_CHAIN | Power | A13 | A13 |
| J5 | HC-RJ45-059D-2x8-2-04 | Console ports | H14 | H14 |
| J6 | PI_CONSOLE | Pi | O3 | O3 |
| J7 | UPDI | ATtiny | O2 | O2 |
| J8 | LINK | ATtiny | O11 | O11 |
| J9 | LINK | ATtiny | A11 | A11 |
| J10 | 24V IN (Rev C1), 24V IN A/B (Rev D) | Power | A8 | A9 |
| J11 | BUCK5_IN | Power | A4 | A4 |
| J12 | BUCK3_IN | Power | A6 | A6 |
| J13 | HUB_3V3 | USB hub | E1 | E1 |
| J14 | FT_3V3 | FT1 | D8 | D8 |
| J15 | FT_3V3 | FT2 | H8 | H8 |
| J16 | FT_3V3 | FT3 | J8 | J8 |
| J17 | FT_3V3 | FT4 | M8 | M8 |
| J19 | MCU_UART | ATtiny | O4 | O4 |
| J20 | I2C | ATtiny | A14 | A14 |
| J21 | I2C | ATtiny | O9 | O9 |
| J22 | QWIIC | ATtiny | O8 | O8 |
| J23 | FAN 24V | Power | B1 | B1 |

### Solder jumpers

| Part | Value | Section | Rev C1 | Rev D |
|---|---|---|---|---|
| JP1 | WP_EN | Pi | M4 | M4 |
| JP2 | 100n/22u | ATtiny | J3 | J3 |

### Diodes and LEDs

| Part | Value | Section | Rev C1 | Rev D |
|---|---|---|---|---|
| D1 | B560C | Power | B3 | B3 |
| D2 | B360A | Power | C5 | C5 |
| D3 | SMAJ26A | Power | D7 | D7 |
| D4 | BZT52C15 | Power | C7 | C7 |
| D5 | green | Power | A5 | A5 |
| D6 | green | Power | A5 | A5 |
| D7 | green | Power | A5 | A5 |
| D8 | green | Power | A5 | A5 |
| D9 | SMAJ6.0A | Pi | L6 | L6 |
| D10 | green | Pi | O7 | O7 |
| D11 | green | USB hub | E2 | E2 |
| D12 | green | ATtiny | O7 | O7 |
| D13 | green | FT1 | D8 | D8 |
| D14 | green | FT2 | G8 | G8 |
| D15 | green | FT3 | I8 | I8 |
| D16 | green | FT4 | M8 | M8 |
| D17 | SS510C | Power | – | A7 |
| D18 | SS510C | Power | – | B7 |
| D19 | green | Power | – | C8 |
| D20 | green | Power | – | C8 |

### Fuses

| Part | Value | Section | Rev C1 | Rev D |
|---|---|---|---|---|
| F2 | 0468002.NRHF | Power | B7 | B7 |
| F3 | 0440005.WRA | Power | – | B8 |
| F4 | 0440005.WRA | Power | – | B9 |

### Transistors

| Part | Value | Section | Rev C1 | Rev D |
|---|---|---|---|---|
| Q1 | AO4430 | Pi | N6 | N6 |
| Q2 | IRFR5305TRPBF | Power | C7 | C7 |

### Coils

| Part | Value | Section | Rev C1 | Rev D |
|---|---|---|---|---|
| L1 | 10uH | Power | D4 | D4 |
| L2 | 10uH | Power | C6 | C6 |

### Ferrite beads

| Part | Value | Section | Rev C1 | Rev D |
|---|---|---|---|---|
| FB1 | BLM18KG601SN1D | USB hub | F2 | F2 |
| FB2 | BLM18KG601SN1D | FT1 | D9 | D9 |
| FB3 | BLM18KG601SN1D | FT1 | D9 | D9 |
| FB4 | BLM18KG601SN1D | FT2 | F11 | F11 |
| FB5 | BLM18KG601SN1D | FT2 | E12 | E12 |
| FB6 | BLM18KG601SN1D | FT3 | I11 | I11 |
| FB7 | BLM18KG601SN1D | FT3 | J11 | J11 |
| FB8 | BLM18KG601SN1D | FT4 | K12 | K12 |
| FB9 | BLM18KG601SN1D | FT4 | K11 | K11 |

### Crystals

| Part | Value | Section | Rev C1 | Rev D |
|---|---|---|---|---|
| X1 | 24MHz | USB hub | G2 | G2 |
| X2 | 12MHz | FT1 | C9 | C9 |
| X3 | 12MHz | FT2 | F9 | F9 |
| X4 | 12MHz | FT3 | H9 | H9 |
| X5 | 12MHz | FT4 | K9 | K9 |

### Resistors

| Part | Value | Section | Rev C1 | Rev D |
|---|---|---|---|---|
| R1 | 243k | Power | A4 | A4 |
| R2 | 16.9k | Power | C3 | C3 |
| R3 | 53.6k | Power | D4 | D4 |
| R4 | 10k | Power | C4 | C4 |
| R5 | 243k | Power | B6 | B6 |
| R6 | 16.9k | Power | C6 | C6 |
| R7 | 31.6k | Power | E6 | E6 |
| R8 | 10k | Power | C6 | C6 |
| R9 | 240 | Power | J5 | J5 |
| R10 | 5m | Power | E3 | E3 |
| R11 | 10m | Power | E6 | E6 |
| R12 | 22k | Power | A5 | A5 |
| R13 | 2.2k | Power | A5 | A5 |
| R14 | 470 | Power | A5 | A5 |
| R15 | 470 | Power | A5 | A5 |
| R16 | 390 | Power | J5 | J5 |
| R17 | 4.7k, not fitted | Pi | M6 | M6 |
| R18 | 4.7k, not fitted | Pi | N6 | N6 |
| R19 | 2.2k | Pi | N7 | N7 |
| R20 | 3.9k | Pi | N3 | N3 |
| R21 | 3.9k | Pi | O3 | O3 |
| R22 | 10k | Pi | M3 | M3 |
| R23 | 5.1k | USB hub | H1 | H1 |
| R24 | 5.1k | USB hub | H2 | H2 |
| R25 | 47k | USB hub | I1 | I1 |
| R26 | 100k | USB hub | H2 | H2 |
| R27 | 1M | USB hub | I2 | I2 |
| R28 | 10k | USB hub | F2 | F2 |
| R29 | 10k | USB hub | F1 | F1 |
| R30 | 10k | USB hub | F1 | F1 |
| R31 | 10k | USB hub | F1 | F1 |
| R32 | 10k | USB hub | G1 | G1 |
| R33 | 10k | USB hub | G1 | G1 |
| R34 | 10k | Power | D7 | D7 |
| R35 | 12k | USB hub | H2 | H2 |
| R36 | 470 | USB hub | G1 | G1 |
| R37 | 47k | ATtiny | J3 | J3 |
| R38 | 4.3k | ATtiny | J3 | J3 |
| R39 | 4.7k | ATtiny | J4 | J4 |
| R40 | 4.7k | ATtiny | J4 | J4 |
| R41 | 10k | ATtiny | J5 | J5 |
| R42 | 0 | ATtiny | J4 | J4 |
| R43 | 1M, not fitted | USB hub | G2 | G2 |
| R44 | 10k | ATtiny | J4 | J4 |
| R45 | 0 | ATtiny | J5 | J5 |
| R46 | 10k | ATtiny | O11 | O11 |
| R47 | 100k | ATtiny | O11 | O11 |
| R48 | 10k | ATtiny | L5 | L5 |
| R49 | 1k | ATtiny | L3 | L3 |
| R50 | 0 | Console ports | N14 | N14 |
| R51 | 1M, not fitted | Console ports | N14 | N14 |
| R52 | 12k | FT1 | C10 | C10 |
| R53 | 2.2k | FT1 | B8 | B8 |
| R54 | 10k | FT1 | D8 | D8 |
| R55 | 470 | FT1 | D8 | D8 |
| R56 | 12k | FT2 | E9 | E9 |
| R57 | 2.2k | FT2 | E8 | E8 |
| R58 | 10k | FT2 | E11 | E11 |
| R59 | 470 | FT2 | E12 | E12 |
| R60 | 12k | FT3 | H9 | H9 |
| R61 | 2.2k | FT3 | J9 | J9 |
| R62 | 10k | FT3 | J11 | J11 |
| R63 | 470 | FT3 | H11 | H11 |
| R64 | 12k | FT4 | K9 | K9 |
| R65 | 2.2k | FT4 | K8 | K8 |
| R66 | 10k | FT4 | K12 | K12 |
| R67 | 470 | FT4 | K11 | K11 |
| R68 | 10m | Power | E6 | E6 |
| R69 | 4.7k | Pi | O2 | O2 |
| R70 | 22k | Power | – | B8 |
| R71 | 22k | Power | – | B8 |
| R72 | 100k | Power | – | C8 |
| R73 | 47k | Power | – | B8 |
| R74 | 22k (Rev C1), 2.2k (Rev D) | ATtiny (Rev C1), Power (Rev D) | I4 | C8 |

### Capacitors

| Part | Value | Section | Rev C1 | Rev D |
|---|---|---|---|---|
| C1 | 100nF | Power | J6 | J6 |
| C2 | 2.2uF | Power | B4 | B4 |
| C3 | 2.2uF | Power | B3 | B3 |
| C4 | 100nF | Power | B3 | B3 |
| C5 | 4.7nF | Power | C3 | C3 |
| C6 | 47pF | Power | C4 | C4 |
| C7 | 100nF | Power | A3 | A3 |
| C8 | 22uF | Power | E3 | E3 |
| C9 | 22uF | Power | E3 | E3 |
| C10 | 22uF | Power | E4 | E4 |
| C11 | 22uF | Power | E4 | E4 |
| C12 | 2.2uF | Power | B5 | B5 |
| C13 | 100nF | Power | B6 | B6 |
| C14 | 4.7nF | Power | C6 | C6 |
| C15 | 47pF | Power | C6 | C6 |
| C16 | 100nF | Power | B5 | B5 |
| C17 | 22uF | Power | D5 | D5 |
| C18 | 22uF | Power | D6 | D6 |
| C19 | 22uF | Power | D6 | D6 |
| C20 | 100nF | Power | E5 | E5 |
| C21 | 100nF | Power | E5 | E5 |
| C22 | 1uF | Power | A3 | A3 |
| C23 | 10uF | Power | E4 | E4 |
| C24 | 100nF | Pi | M6 | M6 |
| C25 | 100nF | Power | I6 | I6 |
| C26 | 10uF | Pi | M7 | M7 |
| C27 | 470uF | Pi | O5 | O5 |
| C28 | 220uF | Pi | O6 | O6 |
| C29 | 10uF | Pi | N7 | N7 |
| C30 | 100nF | Pi | L1 | L1 |
| C31 | 100nF | Pi | K1 | K1 |
| C32 | 100nF | Pi | K2 | K2 |
| C33 | 100nF | Pi | K1 | K1 |
| C34 | 100nF | Pi | K3 | K3 |
| C35 | 100nF | Pi | M7 | M7 |
| C36 | 4.7nF | USB hub | I2 | I2 |
| C37 | 100nF | USB hub | H2 | H2 |
| C38 | 1uF | USB hub | H3 | H3 |
| C39 | 100nF | USB hub | G3 | G3 |
| C40 | 1uF | USB hub | G2 | G2 |
| C41 | 100nF | USB hub | G2 | G2 |
| C42 | 4.7uF | USB hub | F2 | F2 |
| C43 | 4.7uF | USB hub | G4 | G4 |
| C44 | 100nF | USB hub | G3 | G3 |
| C45 | 100nF | USB hub | G3 | G3 |
| C46 | 100uF | Power | A7 | D1 |
| C47 | 100nF | USB hub | G3 | G3 |
| C48 | 100nF | USB hub | G3 | G3 |
| C49 | 100nF | USB hub | F2 | F2 |
| C50 | 100nF | USB hub | F1 | F1 |
| C51 | 100nF | USB hub | F1 | F1 |
| C52 | 100nF | ATtiny | O2 | O2 |
| C53 | 1uF | ATtiny | J3 | J3 |
| C54 | 100nF | ATtiny | J2 | J2 |
| C55 | 22uF | ATtiny | K2 | K2 |
| C56 | 4.7nF, not fitted | Console ports | N14 | N14 |
| C57 | 33pF | FT1 | B10 | B10 |
| C58 | 33pF | FT1 | B9 | B9 |
| C59 | 100nF | FT1 | C8 | C8 |
| C60 | 100nF | FT1 | C8 | C8 |
| C61 | 4.7uF | FT1 | C11 | C11 |
| C62 | 15pF | USB hub | G1 | G1 |
| C63 | 15pF | USB hub | G1 | G1 |
| C64 | 100nF | FT1 | C10 | C10 |
| C65 | 100nF | FT1 | C10 | C10 |
| C66 | 100nF | FT1 | C10 | C10 |
| C67 | 100nF | FT1 | C8 | C8 |
| C68 | 100nF | FT1 | C9 | C9 |
| C69 | 100nF | FT1 | C9 | C9 |
| C70 | 100nF | FT1 | D8 | D8 |
| C71 | 10uF | FT1 | D9 | D9 |
| C72 | 100nF | FT1 | C9 | C9 |
| C73 | 1uF | FT1 | B10 | B10 |
| C74 | 100nF | FT1 | B9 | B9 |
| C75 | 1uF | FT1 | B9 | B9 |
| C76 | 100nF | FT1 | B13 | B13 |
| C77 | 100nF | FT1 | D13 | D13 |
| C78 | 100nF | FT1 | C12 | C12 |
| C79 | 100nF | FT1 | C13 | C13 |
| C80 | 100nF | FT1 | D9 | D9 |
| C81 | 100nF | FT1 | D12 | D12 |
| C82 | 100nF | FT1 | D13 | D13 |
| C83 | 100nF | FT1 | C12 | C12 |
| C84 | 100nF | FT1 | E13 | E13 |
| C85 | 100nF | FT1 | D8 | D8 |
| C86 | 33pF | FT2 | E10 | E10 |
| C87 | 33pF | FT2 | E9 | E9 |
| C88 | 100nF | FT2 | G11 | G11 |
| C89 | 100nF | FT2 | G12 | G12 |
| C90 | 4.7uF | FT2 | F10 | F10 |
| C91 | 100nF | FT2 | E11 | E11 |
| C92 | 100nF | FT2 | E10 | E10 |
| C93 | 100nF | FT2 | E10 | E10 |
| C94 | 100nF | FT2 | F12 | F12 |
| C95 | 100nF | FT2 | F11 | F11 |
| C96 | 100nF | FT2 | F12 | F12 |
| C97 | 100nF | FT2 | F12 | F12 |
| C98 | 10uF | FT2 | F13 | F13 |
| C99 | 100nF | FT2 | F9 | F9 |
| C100 | 1uF | FT2 | F11 | F11 |
| C101 | 100nF | FT2 | F10 | F10 |
| C102 | 1uF | FT2 | F10 | F10 |
| C103 | 100nF | FT2 | E13 | E13 |
| C104 | 100nF | FT2 | G13 | G13 |
| C105 | 100nF | FT2 | E12 | E12 |
| C106 | 100nF | FT2 | F13 | F13 |
| C107 | 100nF | FT2 | G12 | G12 |
| C108 | 100nF | FT2 | G12 | G12 |
| C109 | 100nF | FT2 | H13 | H13 |
| C110 | 100nF | FT2 | F12 | F12 |
| C111 | 100nF | FT2 | G13 | G13 |
| C112 | 100nF | FT2 | G12 | G12 |
| C113 | 33pF | FT3 | H10 | H10 |
| C114 | 33pF | FT3 | H9 | H9 |
| C115 | 100nF | FT3 | I10 | I10 |
| C116 | 100nF | FT3 | I11 | I11 |
| C117 | 4.7uF | FT3 | I10 | I10 |
| C118 | 100nF | FT3 | I10 | I10 |
| C119 | 100nF | FT3 | H10 | H10 |
| C120 | 100nF | FT3 | H11 | H11 |
| C121 | 100nF | FT3 | I11 | I11 |
| C122 | 100nF | FT3 | I11 | I11 |
| C123 | 100nF | FT3 | J11 | J11 |
| C124 | 100nF | FT3 | J11 | J11 |
| C125 | 10uF | FT3 | I11 | I11 |
| C126 | 100nF | FT3 | I9 | I9 |
| C127 | 1uF | FT3 | H10 | H10 |
| C128 | 100nF | FT3 | I9 | I9 |
| C129 | 1uF | FT3 | H9 | H9 |
| C130 | 100nF | FT3 | H12 | H12 |
| C131 | 100nF | FT3 | I13 | I13 |
| C132 | 100nF | FT3 | H12 | H12 |
| C133 | 100nF | FT3 | I13 | I13 |
| C134 | 100nF | FT3 | I11 | I11 |
| C135 | 100nF | FT3 | J12 | J12 |
| C136 | 100nF | FT3 | K13 | K13 |
| C137 | 100nF | FT3 | I12 | I12 |
| C138 | 100nF | FT3 | J13 | J13 |
| C139 | 100nF | FT3 | I11 | I11 |
| C140 | 33pF | FT4 | L9 | L9 |
| C141 | 33pF | FT4 | K10 | K10 |
| C142 | 100nF | FT4 | L12 | L12 |
| C143 | 100nF | FT4 | L12 | L12 |
| C144 | 4.7uF | FT4 | L11 | L11 |
| C145 | 100nF | FT4 | K10 | K10 |
| C146 | 100nF | FT4 | K10 | K10 |
| C147 | 100nF | FT4 | K10 | K10 |
| C148 | 100nF | FT4 | L13 | L13 |
| C149 | 100nF | FT4 | L11 | L11 |
| C150 | 100nF | FT4 | L12 | L12 |
| C151 | 100nF | FT4 | L12 | L12 |
| C152 | 10uF | FT4 | L12 | L12 |
| C153 | 100nF | FT4 | K9 | K9 |
| C154 | 1uF | FT4 | K10 | K10 |
| C155 | 100nF | FT4 | K10 | K10 |
| C156 | 1uF | FT4 | K10 | K10 |
| C157 | 100nF | FT4 | K12 | K12 |
| C158 | 100nF | FT4 | L13 | L13 |
| C159 | 100nF | FT4 | K12 | K12 |
| C160 | 100nF | FT4 | L13 | L13 |
| C161 | 100nF | FT4 | L13 | L13 |
| C162 | 100nF | FT4 | K12 | K12 |
| C163 | 100nF | FT4 | N13 | N13 |
| C164 | 100nF | FT4 | K13 | K13 |
| C165 | 100nF | FT4 | N13 | N13 |
| C166 | 100nF | FT4 | L11 | L11 |
| C174 | 1uF | USB hub | I1 | I1 |
| C175 | 100nF | Power | F7 | F7 |
| C176 | 100nF | ATtiny | – | I4 |

### Test points

| Part | Value | Section | Rev C1 | Rev D |
|---|---|---|---|---|
| TP1 | +24V_RAW | Power | B8 | B7 |
| TP2 | +24V | Power | A6 | A6 |
| TP3 | +5V | Power | E5 | E5 |
| TP4 | +3.3V | Power | E5 | E5 |
| TP5 | +3V3_MCU | Power | E6 | E6 |
| TP6 | GND | Power | A6 | A6 |
| TP7 | PI_5V | Pi | N7 | N7 |
| TP8 | PI3.3 | Pi | M7 | M7 |
| TP9 | PI_SDA | Pi | N7 | N7 |
| TP10 | PI_SCL | Pi | N7 | N7 |
| TP11 | PITXD | Pi | O1 | O1 |
| TP12 | PIRXD | Pi | O5 | O5 |
| TP13 | VBUS_UP | USB hub | H2 | H2 |
| TP14 | HUB_MR_N | USB hub | H3 | H3 |
| TP15 | HUB_SDA | USB hub | H4 | H4 |
| TP16 | HUB_SCL | USB hub | H3 | H3 |
| TP17 | GND | USB hub | F1 | F1 |
| TP18 | PA7 | ATtiny | I4 | I4 |
| TP19 | ALERT | ATtiny | O10 | O10 |
| TP20 | RESET_REQ | ATtiny | O11 | O11 |
| TP21 | FTDI_RST_N | ATtiny | L11 | L11 |
| TP22 | INA_SDA | ATtiny | E6 | E6 |
| TP23 | INA_SCL | ATtiny | E6 | E6 |
| TP24 | GND | Console ports | N12 | N12 |
| TP25 | VCORE | FT1 | C11 | C11 |
| TP26 | VCC3 | FT1 | E9 | E9 |
| TP27 | GND | FT1 | H8 | H8 |
| TP28 | VCORE | FT2 | E10 | E10 |
| TP29 | VCC3 | FT2 | F8 | F8 |
| TP30 | GND | FT2 | H8 | H8 |
| TP31 | VCORE | FT3 | H10 | H10 |
| TP32 | VCC3 | FT3 | J11 | J11 |
| TP33 | GND | FT3 | H8 | H8 |
| TP34 | VCORE | FT4 | K11 | K11 |
| TP35 | VCC3 | FT4 | K12 | K12 |
| TP36 | GND | FT4 | H8 | H8 |
| TP37 | Q1_GATE | Pi | M7 | M7 |
| TP38 | LM_VCAP | Pi | L7 | L7 |
| TP39 | +5V | Pi | M8 | M8 |
| TP40 | GND | Pi | L8 | L8 |

### Mounting holes

| Part | Value | Section | Rev C1 | Rev D |
|---|---|---|---|---|
| H1 | M3 slot | Mounting | A1 | A1 |
| H2 | M3 slot | Mounting | A16 | A16 |
| H3 | M3 slot | Mounting | O16 | O16 |
| H4 | M3 slot | Mounting | O1 | O1 |
| H5 | M2.5 Pi | Mounting | N7 | N7 |
| H6 | M2.5 Pi | Mounting | N1 | N1 |
| H7 | M2.5 Pi | Mounting | I7 | I7 |
| H8 | M2.5 Pi | Mounting | I1 | I1 |
