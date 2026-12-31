# Power Switch 32: build and first start

No board has been built yet. The values below are calculated, so be careful and note what you measure.

**Parts 1 to 5 are done with 24 V only.** 230 V comes in part 6, and a qualified electrician must do or check it.

You need a 24 V bench supply with a current limit, a multimeter, a 3.3 V USB serial adapter with a 1 kΩ resistor, and 32 fuses T3.15A H 250 V (5 × 20 mm, ceramic, slow).

Names and places are on the [board map](img/board-map.svg). Circuit 1 is the left half (outputs 1–16), circuit 2 the right half (outputs 17–32).

## 1. Look and solder

1. Compare the board with [`power-32_placement_check.csv`](../jlcpcb/power-32_placement_check.csv): pin 1, + and cathode of every part with a direction. Look at U1–U7, U11–U17, C3, C23, D34, D35, D37 and D38 first.
2. Check the through-hole parts. JLCPCB fits them if you uploaded the files as they are. If some are missing, solder them in this order:

| | Parts | Watch out for |
|---|---|---|
| 1 | pin headers J1, J2, J5, J6, J31, J32, J35, J36 | |
| 2 | 24 V terminals J3, J4, J33, J34 | wire side to the board edge |
| 3 | relays K1–K32 | they fit only one way. Press them flat to the board. |
| 4 | fuse holders F1–F32 | |
| 5 | current sensors T1–T4 | they fit only one way |
| 6 | output terminals J11–J26 | low level to the board edge |
| 7 | input terminals J7–J10 | wire side to the board edge |

   Leave the fuses out for now.
3. **Look at the joints of J7–J10 and T1–T4, also if JLCPCB made them.** The 2 oz copper takes away heat. Use a large tip if you solder them. The solder must fill the hole: these joints carry up to 16 A.
4. Remove flux and solder balls between the 230 V pins. **Look also along the edge below J8 and J9**: the I²C and 24 V tracks pass there. Use a magnifier.
5. Only for a second board: join the [address jumpers](wiring.md#address).

## 2. Measure without power

| Between | You should measure |
|---|---|
| J3 + and J3 − | no short circuit |
| J5 pin 3 (3.3 V) and pin 2 (GND), then the same on J35 | no short circuit |
| L and N of each input J7, J8, J9, J10 | no connection |
| L of one input and L of any other, N of one input and N of any other | no connection |
| L or N of each input, and PE | no connection |
| L, N or PE of each input, and J3 − | no connection |
| L, N or PE of each input, and each pin of J1 | no connection |
| N of each input and N of its 8 outputs (table below) | under 0.5 Ω |
| PE of all four inputs and all 32 PE screws of the outputs | under 0.5 Ω |
| J1 and J31, pin 1 to pin 1, 2 to 2, 3 to 3, 4 to 4 | under 2 Ω |
| J3 + and J33 +, J3 − and J33 − | under 0.5 Ω |

| Input | J7 (A) | J8 (B) | J9 (C) | J10 (D) |
|---|---|---|---|---|
| Outputs | 1–8 | 9–16 | 17–24 | 25–32 |

If one is wrong, find the fault before you go on.

## 3. Start with 24 V

Set the supply to 24 V and a current limit of **0.2 A**. Connect J3. It feeds both circuits.

| You should see | |
|---|---|
| Current | under about 0.06 A |
| J5 pin 3 against pin 2, then J35 pin 3 against pin 2 | 3.2 to 3.4 V |
| Relays and LEDs | all off |
| Turn the 24 V wires round for a moment | no current, nothing warm. Turn them back. |

## 4. Program both ATtinys

They are empty when they are new, and both get the **same** file: [`power-switch-32.hex`](../../power-16/firmware/bin/power-switch-32.hex). See [Programming](../../power-16/firmware/README.md#programming).

**Not `power-switch-16.hex`:** it switches the outputs just as well, but the Pi then shows two boards with 16 outputs each.

1. Circuit 1: through **J5**. LED D33 then gives a short flash every second.
2. Circuit 2: through **J35**. LED D36 does the same.

The address comes from the jumpers on the board, not from the file.

## 5. Test every output, still without 230 V

1. Fit the 32 fuses and their covers. Raise the current limit to 0.6 A.
2. Connect [J1 to the console server](wiring.md#console-server-j1). Switch off both when you do it.
3. On the Pi, `power-switch` must show **one** board, `board 1 (Power Switch 32) at 0x34 and 0x35`, with about 24 V and 0 A on all four inputs. `NO_SAVED_STATE` is normal the first time.
4. Turn on output 1: `power-switch on 1`. The relay clicks and LED 1 lights.
5. With the multimeter, from L of its input to L of that output:

| Output | You should measure |
|---|---|
| on | under 0.5 Ω |
| off | no connection |
| on, but another output | no connection |

6. Do this for all 32. **`power-switch on 17` must switch output 17**, not output 1.
7. `power-switch on all`: they come one by one in each half. The supply shows about 0.4 A.
8. Remove the 24 V and connect it again. Outputs 1–16 start to come back after 5 seconds, 17–32 after 21 seconds.
9. Pull out J1. The outputs stay as they are.

Turn everything off again.

## 6. 230 V: for the electrician

1. Mount the board in its [box](wiring.md#box) and connect it as in [Wiring](wiring.md). Pull at every wire.
2. **Before 230 V**, with nothing connected to the outputs:
   - earth: under 0.5 Ω from PE of each supply cable to the box, to the lid and to PE of each output
   - insulation at 500 V DC, all L and N of the inputs and the outputs joined: against PE, then against J3 −, then against J1 pin 1. Over 1 MΩ. Remove the cable from J1 and the 24 V supply first.
3. Close the box. Connect 24 V, then the inputs A, B, C and D one at a time. All outputs off: the outputs' L must have no voltage under load. A sensitive meter can show a few volts.
4. Turn on output 1 with a small load, then the others.
5. Load input A with a known load of about 1000 W, spread over four outputs or more, and compare the current with a clamp meter. Do the same for B, C and D.
   The [Power page](../../docs/pi-user-guide.md#power) should show the same within about 0.5 A. That is an estimate, so write down what you find.
6. Let it run for an hour with the load you expect on **all four inputs**. Switch off all four, open the box and feel for hot places, or use a thermal camera while it runs. Look at the relays, the
   fuses and the input terminals first. A 1U box has little air, so this test matters more than for Power Switch 16.

## 7. In use

1. Write the names of the devices under **Names and settings** on the Power page.
2. Connect one device at a time, turn it on and off, and check that the right one goes off.
3. **Devices with a large switch-on current:** turn them on and off about 50 times, and check each time that they really go off. The relay is the weak point.
4. After a month, tighten the screws again, with all four inputs disconnected.
