# Power Switch 16: reference

How the board behaves in detail. Daily use is in the [user manual](user-manual.md), registers in the [firmware README](../firmware/README.md#registers).

## One output

![One output, from the breaker to the device](diagrams/output-path.svg)

- Only L is switched and has a fuse. N and PE go straight through.
- The current is measured for each input, not for each output: about 0 to 23 A.
- The board does not turn anything off because of too much current. The breaker and the fuses do that.

## Turning on

![When does an output turn on?](diagrams/turn-on.svg)

| Rule | As delivered | Can be set |
|---|---|---|
| Time between two outputs | 1.0 s | 0.2 to 10 s |
| Limit for each input. At or above it, nothing more turns on there. | 14.0 A | 1.0 to 14.5 A |
| 24 V needed to turn on | 20 V | no |
| 24 V under which everything goes off | 14 V | no |

- The lowest number comes first. If one input is at its limit, outputs on the other can still turn on.
- Turning off is at once.
- One board does not know what another is doing. If you turn on outputs on two boards yourself, two can start at the same time.

## Restart an output

- Off for 2 to 255 seconds, then on by the rules above. The Power page uses 10 seconds.
- The board counts the time itself. It also works when the Pi or the network goes off with it.
- An output that is off is not turned on by a restart.

## After a power cut

![A power cut, and what comes back](diagrams/power-cut.svg)

| Setting | As delivered | Can be |
|---|---|---|
| What comes back | what was on | nothing, what was on, all |
| Wait first | 5 s | 0 to 255 s |

- Board 2 waits 16 s more than board 1, board 3 32 s and board 4 48 s, so they do not start together.
- The state is saved 2 seconds after the last change. A change less than 2 seconds before the power cut is lost.
- It is saved in 32 places in turn, each with a check value. If the power goes while it saves, the one before is used.
- If only the 230 V goes, the relays stay as they are. Then all devices on that input start together when it comes back.

## A command

![From the button to the relay](diagrams/command.svg)

- A command has a check value that also covers the address of the board. Noise on the cable, or a command for another board, switches nothing.
- The web page shows the new state within 5 seconds.
- On, off and restart from the web page are in the [audit log](../../docs/pi-admin-guide.md#logs), with the name of the user. Commands from the shell are not.

## When something fails

| What | Then |
|---|---|
| The Pi, the network or the I²C cable | the outputs stay as they are. A restart that has begun finishes. |
| The firmware stops for about a second | the watchdog restarts it. The outputs go off, then come back as after a power cut. |
| The relay drivers answer wrong three times in a row | everything goes off. They are tested again every second. |
| A relay welds together | **the board cannot see it.** The output stays on. |
| The 24 V goes | everything goes off |

## Address

0x34 for board 1 to 0x37 for board 4, set with [JP1 and JP2](wiring.md#address). 100 kHz.
