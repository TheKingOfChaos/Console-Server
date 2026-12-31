# Power Switch 32: troubleshooting

**DANGER: 230 V.** Disconnect **all four** inputs before you open the box. Start with `power-switch` on the Pi, or the Power page.

## The board

| You see | Check |
|---|---|
| D33 **and** D36 are dark | 24 V on J3 and its polarity |
| only D33, or only D36, is dark | 3.3 V on J5 pin 3 (left half) or J35 pin 3 (right half). If it is there: is that ATtiny programmed? |
| No 3.3 V in one half | left: F33, D34, U2. Right: F34, D37, U12. The fuses reset themselves when they have cooled down, without 24 V. |
| D33 or D36 flashes fast | 24 V under 14 V, a driver fault, or an input at its limit. `power-switch` says which. |
| The Pi finds neither half | the four wires of J1 and their order, 24 V on J3 |
| Outputs 1 to 16, or 17 to 32, do not answer | the light of the other half. If it flashes normally: [the jumpers](wiring.md#address). JP3 must be joined. Two boards with the same address disturb each other. |
| The Pi shows two boards with 16 outputs | both chips have `power-switch-16.hex`. [Program](build.md#4-program-both-attinys) `power-switch-32.hex`. |
| It comes and goes | the I²C cable: shorter, and away from the 230 V wires |
| All outputs came on again after a power cut | that is the default. Change it under **Names and settings**. |

## One output

The numbers of fuses, relays and LEDs are the printed ones: F20, K20 and D20 belong to output 20.

| You see | Check |
|---|---|
| LED on, relay clicks, no voltage | its fuse |
| The fuse blows again | the device or its cable. Never fit a larger fuse. |
| LED on, no click | the relay, or its solder joints |
| LED stays off | `power-switch`: is the output waiting? Outputs come one by one, and none while the input is at its limit. |
| **LED off, but the device still runs** | the relay contacts have welded together. Disconnect the input. Replace the relay, and do not use that device on this board without a start-current limiter. |
| "no change" beside an output on the Power page | the device uses under about 10 W, is off itself, or the fuse has blown |
| Another device goes off than expected | the cable. [Seen from the wire side, 1 is on the right.](wiring.md#230-v-outputs-j11-to-j26) |

## The inputs

| You see | Check |
|---|---|
| 8 outputs in a row are dead | 1–8: input A, 9–16: B, 17–24: C, 25–32: D. The breaker, then the terminal. |
| The breaker trips when many devices start | make the time between two outputs longer |
| The RCD trips now and then | [too much leakage from many devices](wiring.md#230-v-inputs-j7-to-j10) |
| An input shows red | it is at its limit. Move a device to another input. |
| The current is wrong by more than 0.5 A | compare with a clamp meter at 2 A or more |

## Messages

`power-switch --json` has the messages of each half under `halves`. There, A and B are the two inputs of that half.

| Message | Means |
|---|---|
| `V24_LOW` | the 24 V is under 14 V. The outputs are off until it is back over 20 V. |
| `DRIVER_FAULT` | the check of the relay drivers failed in one half. Its 16 outputs are off until it passes. 1–16: look at U4 to U7. 17–32: U14 to U17. |
| `LIMIT_A` to `LIMIT_D` | that input is at its limit, and something is waiting to turn on |
| `WAITING` | outputs are waiting for their turn |
| `NO_SAVED_STATE` | started without a saved state: new, or just programmed |
