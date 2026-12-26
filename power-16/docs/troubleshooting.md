# Power Switch 16: troubleshooting

**DANGER: 230 V.** Disconnect **both** inputs before you open the box. Start with `power-switch` on the Pi, or the Power page.

## The board

| You see | Check |
|---|---|
| D33 is dark | 24 V on J3 and its polarity, then 3.3 V on J5 pin 3. If both are there: is the ATtiny programmed? |
| No 3.3 V | F33 (it resets itself when it has cooled down, without 24 V), D34, U2 |
| D33 flashes fast | 24 V under 14 V, a driver fault, or an input at its limit. `power-switch` says which. |
| The Pi does not find the board | the four wires of J1 and their order, [the address](wiring.md#address), 24 V on J3. Two boards with the same address also disturb each other. |
| It comes and goes | the I²C cable: shorter, and away from the 230 V wires |
| All outputs came on again after a power cut | that is the default. Change it under **Names and settings**. |

## One output

| You see | Check |
|---|---|
| LED on, relay clicks, no voltage | its fuse. F1 is output 1. |
| The fuse blows again | the device or its cable. Never fit a larger fuse. |
| LED on, no click | the relay, or its solder joints |
| LED stays off | `power-switch`: is the output waiting? Outputs come one by one, and none while the input is at its limit. |
| **LED off, but the device still runs** | the relay contacts have welded together. Disconnect the input. Replace the relay, and do not use that device on this board without a start-current limiter. |
| "no change" beside an output on the Power page | the device uses under about 10 W, is off itself, or the fuse has blown |
| Another device goes off than expected | output numbers. [Seen from the wire side, 1 is on the right.](wiring.md#230-v-outputs-j11-to-j18) |

## The inputs

| You see | Check |
|---|---|
| 8 outputs in a row are dead | 1–8: input A, 9–16: input B. The breaker, then the terminal. |
| The breaker trips when many devices start | make the time between two outputs longer |
| The RCD trips now and then | [too much leakage from many devices](wiring.md#230-v-inputs-j7-a-and-j8-b) |
| An input shows red | it is at its limit. Move a device to the other input. |
| The current is wrong by more than 0.5 A | compare with a clamp meter at 2 A or more |

## Messages

| Message | Meaning |
|---|---|
| `V24_LOW` | the 24 V supply is under 14 V. All outputs are off until it is back over 20 V. |
| `DRIVER_FAULT` | the check of the relay drivers failed. All outputs are off until it passes. Look at U4 to U7. |
| `LIMIT_A`, `LIMIT_B` | the input is at its limit, and something is waiting to turn on |
| `WAITING` | outputs are waiting for their turn |
| `NO_SAVED_STATE` | started without a saved state: new, or just programmed |
