# Power Switch 16: build and first start

No board has been built yet. The values below are calculated, so be careful and note what you measure.

**Parts 1 to 5 are done with 24 V only.** 230 V comes in part 6, and a qualified electrician must do or check it.

You need a 24 V bench supply with a current limit, a multimeter, a 3.3 V USB serial adapter with a 1 kΩ resistor, and 16 fuses T3.15A H 250 V (5 × 20 mm, ceramic, slow).

Names and places are on the [board map](img/board-map.svg).

## 1. Look and solder

1. Compare the board with [`power-16_placement_check.csv`](../jlcpcb/power-16_placement_check.csv): pin 1, + and cathode of every part with a direction. Look at U1–U7, C3, D34 and D35 first.
2. Check the through-hole parts. JLCPCB fits them if you uploaded the files as they are. If some are missing, solder them in this order:

| | Parts | Watch out for |
|---|---|---|
| 1 | pin headers J1, J2, J5, J6 | |
| 2 | 24 V terminals J3, J4 | wire side to the board edge |
| 3 | relays K1–K16 | they fit only one way. Press them flat to the board. |
| 4 | fuse holders F1–F16 | |
| 5 | current sensors T1, T2 | they fit only one way |
| 6 | output terminals J11–J18 | low level to the board edge |
| 7 | input terminals J7, J8 | wire side to the board edge |

   Leave the fuses out for now.
3. **Look at the joints of J7, J8, T1 and T2, also if JLCPCB made them.** The 2 oz copper takes away heat. Use a large tip if you solder them. The solder must fill the hole: these joints carry up to 16 A.
4. Remove flux and solder balls between the 230 V pins. Look at them with a magnifier.
5. For board 2 to 4: join the [address jumpers](wiring.md#address).

## 2. Measure without power

| Between | You should measure |
|---|---|
| J3 + and J3 − | no short circuit |
| J5 pin 3 (3.3 V) and pin 2 (GND) | no short circuit |
| L and N of J7, then of J8 | no connection |
| L of J7 and L of J8, N of J7 and N of J8 | no connection |
| L or N of J7 and J8, and PE | no connection |
| L, N or PE of J7 and J8, and J3 − | no connection |
| N of J7 and N of each output 1–8 | under 0.5 Ω |
| N of J8 and N of each output 9–16 | under 0.5 Ω |
| PE of J7, PE of J8 and all 16 PE screws of the outputs | under 0.5 Ω |

If one is wrong, find the fault before you go on.

## 3. Start with 24 V

Set the supply to 24 V and a current limit of **0.1 A**. Connect J3.

| You should see | |
|---|---|
| Current | under about 0.03 A |
| J5 pin 3 against pin 2 | 3.2 to 3.4 V |
| Relays and LEDs | all off |
| Turn the 24 V wires round for a moment | no current, nothing warm. Turn them back. |

## 4. Program the ATtiny

It is empty when it is new. Program [`power-switch-16.hex`](../firmware/bin/power-switch-16.hex) through J5, see [Programming](../firmware/README.md#programming).

LED D33 now gives a short flash every second.

## 5. Test every output, still without 230 V

1. Fit the 16 fuses and their covers. Raise the current limit to 0.4 A.
2. Connect [J1 to the console server](wiring.md#console-server-j1-next-board-j2). Switch off both when you do it.
3. On the Pi, `power-switch` must show the board, about 24 V and 0 A on both inputs. `NO_SAVED_STATE` is normal the first time.
4. Turn on output 1: `power-switch on 1`. The relay clicks and LED 1 lights.
5. With the multimeter, from L of the input to L of that output (J7 for 1–8, J8 for 9–16):

| Output | You should measure |
|---|---|
| on | under 0.5 Ω |
| off | no connection |
| on, but another output | no connection |

6. Do this for **all 16**. It also checks the numbers.
7. `power-switch on all`: they come one by one. The supply shows about 0.2 A.
8. Remove the 24 V and connect it again. After 5 seconds the outputs come back one by one.
9. Pull out J1. The outputs stay as they are.

Turn everything off again.

## 6. 230 V: for the electrician

1. Mount the board in its [box](wiring.md#box) and connect it as in [Wiring](wiring.md). Pull at every wire.
2. **Before 230 V**, with nothing connected to the outputs:
   - earth: under 0.5 Ω from PE of each supply cable to the box, to the lid and to PE of each output
   - insulation at 500 V DC, all L and N of the inputs and the outputs joined: against PE, then against J3 −. Over 1 MΩ. Remove J1 and the 24 V supply first.
3. Close the box. Connect 24 V, then input A, then input B. All outputs off: the outputs' L must have no voltage under load. A sensitive meter can show a few volts.
4. Turn on output 1 with a small load, then the others.
5. Load input A with a known load of about 1000 W, spread over four outputs or more, and compare the current with a clamp meter. Do the same for input B.
   The [Power page](../../docs/pi-user-guide.md#power) should show the same within about 0.5 A. That is an estimate, so write down what you find.
6. Let it run for an hour with the load you expect. Switch off both inputs, open the box and feel for hot places, or use a thermal camera while it runs. Look at the relays, the
   fuses and the input terminals first.

## 7. In use

1. Write the names of the devices under **Names and settings** on the Power page.
2. Connect one device at a time, turn it on and off, and check that the right one goes off.
3. **Devices with a large switch-on current:** turn them on and off about 50 times, and check each time that they really go off. The relay is the weak point.
4. After a month, tighten the screws again, with both inputs disconnected.
