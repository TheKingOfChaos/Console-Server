# Power Switch 16: wiring and box

**DANGER: 230 V.** This page is for the electrician who connects the board. Local rules come before what is written here.

- Switch off **both** inputs before you open the box. They can be on different phases.
- **An output that is off is not safe to touch.** Only L is switched, by a relay. N is always connected.
- The outputs are for network equipment, up to 300 W each. No motors, heaters or battery chargers.

![Two linked boards](img/wiring.svg)

## 230 V inputs: J7 (A) and J8 (B)

From left to right, seen from above with the inputs towards you: **L, N, PE**. It is printed on the board.

| | |
|---|---|
| Feeds | A: outputs 1–8. B: outputs 9–16. The two N are separate: do not join them. |
| Breaker | 16 A for each input |
| Load | 8 × 300 W is 10.4 A per input |
| Wire | 2.5 mm² copper. The terminal takes up to 4 mm². |
| Wire end | insulated fork or ring terminal for M4. The poles are 9.5 mm apart, so try one before you buy many. |
| Screw | M4, 1.2 Nm |

Put the cover back on the terminal.

**RCD:** network equipment leaks a little current to earth, often 0.5 to 3 mA each. Eight devices on one 30 mA RCD can be near its limit. The electrician
chooses the RCD, and it helps to have one for each input.

## 230 V outputs: J11 to J18

![Outputs seen from above](img/outputs.svg)

- **L is on the upper level, N on the lower level.** Each terminal has two outputs and two earth screws, one for each device.
- The numbers 1 to 16 are printed behind the terminals. **Seen from the wire side, output 1 is on the right.**
- N of outputs 1–8 belongs to input A, N of 9–16 to input B. Do not mix them.
- Connect the lower level first. The upper wires cover its screws.

| | |
|---|---|
| Wire | up to 1.5 mm² |
| Strip | 4 to 5 mm. No bare wire may be seen outside the terminal. |
| Screw | M2.5, at most 0.4 Nm |
| Fuse | F1 for output 1, and so on: T3.15A **H** 250 V, 5 × 20 mm, ceramic, slow. Only L has a fuse. |

## 24 V: J3 in, J4 out

- Left is **+**, right is **−**. The wrong way round does no harm, but nothing works.
- 24 V DC, about 0.2 A for each board with everything on. The supply must be a SELV or PELV type.
- J4 → J3 of the next board. It can be the same supply as for the console server.
- Wire up to 2.5 mm², strip 6 to 7 mm, 0.4 Nm.

## Console server: J1, next board: J2

| Pin | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| | GND | 3.3 V | SCL | SDA |

- J20 or J21 of the console server → J1. J2 → J1 of the next board. Same pin order everywhere: pin 1 to pin 1.
- Four wires, under about 1 m in all. The length has not been tested.
- **Keep them away from the 230 V wires**, and fasten them so that a loose wire cannot reach 230 V. The same goes for the 24 V wires.

## Address

| Board | JP1 | JP2 | Address |
|---|---|---|---|
| 1 | open | open | 0x34 |
| 2 | joined | open | 0x35 |
| 3 | open | joined | 0x36 |
| 4 | joined | joined | 0x37 |

Join a jumper with a drop of solder. Restart the board after a change.

## Box

![Board map](img/board-map.svg)

| | |
|---|---|
| Material | metal, closed, connected to earth with its own screw and wire. The lid too. |
| Board | 155 × 150 mm, 1.6 mm thick |
| Screws | five M3: 5 mm from each edge in the corners, and one in the middle at 77.5 mm from the left and 128.5 mm from the top. Use all five. |
| Screw heads | at most 6 mm wide, **no larger washers**: at the two upper holes L or N copper is close by |
| Under the board | 12 mm standoffs. The pins stick out about 4 mm and carry 230 V. |
| Above the board | the output terminals are 19.2 mm high. At least 10 mm of air to the lid. |
| Inside height | about 45 mm or more |
| Cables | every 230 V cable through a gland with strain relief |

- The two lower holes touch the earth of the board. The middle one may touch 24 V minus. Both are fine in an earthed box.
- Do not rely on the screws for earth. Run a wire from PE of each supply cable to the earth screw of the box.
- Heat: the relays, fuses and copper warm up at high load. How much is not measured. Do not put the box on top of something hot.
- Put a label on the outside: 230 V, two inputs, disconnect both.

## Before you give it to others

If you sell the board or let others use it, you are its manufacturer. In the EU that means CE marking, with an electrical safety and an EMC test. The board is designed with
[large distances](../README.md#distances), but no test house has checked it.
