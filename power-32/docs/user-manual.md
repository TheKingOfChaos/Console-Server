# Power Switch 32: user manual

For the person who uses a Power Switch 32 that is already installed. The installation is in [Wiring and box](wiring.md) and [Build and first start](build.md).

**DANGER: 230 V.** Do not open the box. **An output that is off is not safe to touch.** To work on a device, pull out its plug or disconnect the input.

**No board has been built yet.** This page says how it is meant to work.

## The numbers

Outputs 1 to 32 and inputs A to D have the same numbers and letters on the board, on the Power page and in the shell.

| Input | A | B | C | D |
|---|---|---|---|---|
| Outputs | 1–8 | 9–16 | 17–24 | 25–32 |

Inside, the board has two halves: 1–16 and 17–32. You notice it only when one of them has a fault.

## Turn an output on or off

Open **Power** on the web page of the console server. You need the Operator role.

![Power page](../../docs/img/web-power-32.png)

| Button | Does |
|---|---|
| On | turns it on. Several outputs come on one by one. |
| Off | off at once, until somebody turns it on again |
| Restart | off for 10 seconds, then on again by itself, also if you lose the connection |

**Do not turn off the switch or router that your own connection goes through.** Use Restart for that.

In the shell of the Pi:

```
power-switch                 # what is on, and the current
power-switch on 3 7 20       # outputs 3, 7 and 20
power-switch off 20
power-switch cycle 20 10     # off for 10 seconds, then on
power-switch on all          # all 32
```

## Did it work?

"On" means that the relay was told to turn on. The board cannot see each output, only the current of each input (8 outputs).

| You see | Means |
|---|---|
| a rise, for example +0.35 A | something started on that output |
| "no change" | a very small device, a device that is off, a blown fuse, or nothing connected |
| off, but the device still runs | **the relay has welded together**: disconnect the input and have it [repaired](troubleshooting.md#one-output). |

## The lights on the board

There are two status lights: **D33** for outputs 1–16 and **D36** for outputs 17–32.

| Light | Means |
|---|---|
| one short flash a second | fine |
| fast | the 24 V is low, the relay drivers have a fault, or an input is at its limit |
| very fast | somebody pressed **Find it** on the Power page. Both lights do it. |
| dark | no 24 V, or no firmware |

Each output has its own LED. It is on when the relay is told to be on.

## When there is a warning

| Message | Do |
|---|---|
| an input is at its limit | nothing is turned off, but nothing more turns on there. Turn something off, or move a device to another input. |
| 24 V low | everything is off until the 24 V is back. Then the outputs come back by themselves. |
| driver fault | the 16 outputs of that half are off for safety. Call the person who looks after the board. |
| the board does not answer | its outputs stay as they are. **They may still be on.** Look at the cable to the console server. |
| outputs 1 to 16, or 17 to 32, do not answer | the same for that half. The other half works. The fault is on the board. |
| different settings | an Admin opens **Names and settings** and presses Save. That sets both halves. |

More: [Troubleshooting](troubleshooting.md).

## After a power cut

As delivered, the outputs that were on come back one by one: 1–16 after 5 seconds, 17–32 after 21 seconds. An Admin can choose "stay off" or "all on" under **Names and settings**. [How it works](reference.md#after-a-power-cut).

## Change a fuse

For a person who is allowed to work with 230 V.

1. Disconnect **all four** inputs, and check that there is no voltage.
2. Open the box. F1 belongs to output 1, F2 to output 2, and so on to F32. These are the printed numbers.
3. Fit the same kind only: **T3.15A H 250 V, 5 × 20 mm, ceramic, slow**. Put the cover back.
4. Close the box before you connect the inputs.

If it blows again, the fault is in the device or its cable.

## Update the firmware

For a person who is allowed to work with 230 V, because the box must be open. There are **two** chips to program, see [Build and first start](build.md#4-program-both-attinys). The outputs of a chip go
off, and stay off afterwards. Its settings go back to the defaults.

## Now and then

| When | Do |
|---|---|
| after the first month, then once a year | an electrician tightens the 230 V screws, with all four inputs disconnected |
| once a year | turn off each device that may be turned off, and check that it really goes off |
