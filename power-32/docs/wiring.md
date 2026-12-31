# Power Switch 32: wiring and box

**DANGER: 230 V.** This page is for the electrician who connects the board. Local rules come before what is written here.

- Switch off **all four** inputs before you open the box. They can be on different phases: up to 400 V between two inputs.
- **An output that is off is not safe to touch.** Only L is switched, by a relay. N is always connected.
- The outputs are for network equipment, up to 300 W each. No motors, heaters or battery chargers.

![Wiring of the board](img/wiring.svg)

## 230 V inputs: J7 to J10

From left to right, seen from above with the inputs towards you: J7 (A), J8 (B), J9 (C), J10 (D), and on each of them **L, N, PE**. It is printed on the board.

| Input | A: J7 | B: J8 | C: J9 | D: J10 |
|---|---|---|---|---|
| Feeds outputs | 1–8 | 9–16 | 17–24 | 25–32 |

| | |
|---|---|
| N | the four N are separate: do not join them |
| Breaker | 16 A for each input |
| Load | 8 × 300 W is 10.4 A per input |
| Wire | 2.5 mm² copper. The terminal takes up to 4 mm². |
| Wire end | insulated fork or ring terminal for M4. The poles are 9.5 mm apart, so try one before you buy many. |
| Screw | M4, 1.2 Nm |

Put the cover back on the terminal. Connect PE of **all four** supply cables, also if some of them come from the same place.

**RCD:** network equipment leaks a little current to earth, often 0.5 to 3 mA each. Eight devices on one 30 mA RCD can be near its limit. The electrician
chooses the RCD, and it helps to have one for each input.

## 230 V outputs: J11 to J26

![Outputs seen from above](img/outputs.svg)

- **L is on the upper level, N on the lower level.** Each terminal has two outputs and two earth screws, one for each device.
- The numbers 1 to 32 are printed behind the terminals. **Seen from the wire side, output 1 is on the right.**
- Each N belongs to the input of its output, see the table above. Do not mix them.
- Connect the lower level first. The upper wires cover its screws.
- Put the printed number on every cable, also on the outside of the box.

| | |
|---|---|
| Wire | up to 1.5 mm² |
| Strip | 4 to 5 mm. No bare wire may be seen outside the terminal. |
| Screw | M2.5, at most 0.4 Nm |
| Fuse | F1 for output 1, and so on: T3.15A **H** 250 V, 5 × 20 mm, ceramic, slow. Only L has a fuse. |

## 24 V: J3

- Left is **+**, right is **−**. The wrong way round does no harm, but nothing works.
- 24 V DC, about 0.4 A with everything on. The supply must be a SELV or PELV type. It can be the same supply as for the console server.
- **J3 feeds both halves.** J4, J33 and J34 are joined with it on the board and stay free.
- Wire up to 2.5 mm², strip 6 to 7 mm, 0.4 Nm.

## Console server: J1

| Pin | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| | GND | 3.3 V | SCL | SDA |

- J20 or J21 **of the console server** → J1 of this board. Pin 1 to pin 1.
- **DANGER: this board has a J20 and a J21 too. They are 230 V outputs.** The I²C cable goes to J1 only.
- **J1 reaches both halves.** J2, J31 and J32 are joined with it on the board and stay free.
- Four wires, under about 1 m in all. The length has not been tested.
- **Keep them away from the 230 V wires**, and fasten them so that a loose wire cannot reach 230 V. The same goes for the 24 V wires.

## Address

Nothing to do for one board: JP3 is joined when it is made.

| Board | JP1 | JP2 | JP3 | JP4 | Outputs 1–16 | Outputs 17–32 |
|---|---|---|---|---|---|---|
| first | open | open | joined | open | 0x34 | 0x35 |
| second | open | **join** | joined | **join** | 0x36 | 0x37 |

- Join a jumper with a drop of solder. Restart the board after a change.
- **Second board:** J2 → its J1 and J4 → its J3. The Pi can have four addresses in all, so two Power Switch 32, or one with up to two Power Switch 16.
- A Power Switch 16 beside it must be 0x36 or 0x37: join its JP2.

## Box

![Board map](img/board-map.svg)

| | |
|---|---|
| Material | metal, closed, connected to earth with its own screw and wire. The lid too. |
| Board | 310 × 155 mm, 1.6 mm thick |
| Under the board | 10 mm standoffs. The pins stick out about 4 mm and carry 230 V. |
| Above the board | the output terminals are 19.2 mm high. At least 10 mm of air to the lid. |
| Inside height | about 41 mm or more |
| Cables | every 230 V cable through a gland with strain relief: 32 outputs and 4 inputs |

The nine M3 screws, in mm from the left and the top edge, with the output terminals at the top:

| Screw | Left | Top |
|---|---|---|
| corners | 5 and 305 | 5 and 150 |
| middle, at the outputs | 150 and 160: one of them is enough | 5 |
| middle, between J8 and J9 | 155 | 145.5 |
| in each half | 77.5 and 232.5 | 133.5 |

- **Screw heads at most 6 mm wide, no larger washers**: at the four holes beside the output terminals L or N copper is close by.
- The two holes in the halves may touch 24 V minus, the lower corners and the one between J8 and J9 touch earth. All of it is fine in an earthed box.
- Do not rely on the screws for earth. Run a wire from PE of each supply cable to the earth screw of the box.
- Put a label on the outside: 230 V, **four** inputs, disconnect all four.

### The 1U rack box Adam Hall 87407V

The board was drawn with this box in mind. **Nobody has tried it.** The listed outside size is 484 × 44.5 × 250 mm. The inside size is not published.

1. **Measure the inside before you order the board**: height, width, and depth with the glands and the bend of the cables.
2. **The lid has ventilation slots above 230 V parts.** Something thin can fall or be pushed in. Fit an insulating sheet for 230 V under them, or use a lid without slots.
3. Fit an insulating sheet under the board too, because the air there is only about 6 mm.
4. 32 glands and 4 input cables are tight in 1U. Draw the back plate before you drill.
5. **Heat:** sheets and closed slots keep the heat in. Do the [one-hour test](build.md#6-230-v-for-the-electrician) with full load before you trust it. How warm it gets is not measured.

The electrician must approve the finished box.

## Before you give it to others

If you sell the board or let others use it, you are its manufacturer. In the EU that means CE marking, with an electrical safety and an EMC test. The board is designed with
[large distances](design.md#distances), but no test house has checked it.
