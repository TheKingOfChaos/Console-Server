# Power Switch 32: reference

The Pi shows one board with outputs 1 to 32. Inside there are two halves, and each works exactly like one [Power Switch 16](../../power-16/docs/reference.md). That page has the rules for
turning on, restart, limits, commands and faults. **This page has only what is different.**

![System overview](diagrams/system-overview.svg)

## Two halves

| | Circuit 1 | Circuit 2 |
|---|---|---|
| Printed outputs | 1–16 | 17–32 |
| Address | 0x34 | 0x35 |
| 230 V inputs | A (J7), B (J8) | C (J9), D (J10) |
| Status light | D33 | D36 |
| Controller, programmed through | U3, J5 | U13, J35 |
| 24 V fuse, resets itself | F33 | F34 |

## What the halves share

| | |
|---|---|
| I²C, 24 V, GND and PE | joined on the board |
| Everything else | separate. If one controller or its 24 V fuse fails, the other half goes on. |

- **The halves do not know what the other is doing.** If you turn on many outputs in both, two can start at the same time. They are on different inputs, so each input still gets one at a time.
- The delay, the limit and what comes back after a power cut are saved in each half. The Pi always sets both. If they differ, for example after one chip was programmed again, the Power page says so: save the settings once more.

## After a power cut

![A power cut, and what comes back](../../power-16/docs/diagrams/power-cut.svg)

| | Starts after | Outputs that were on are back after, at most |
|---|---|---|
| Outputs 1–16 | 5 s | about 20 s |
| Outputs 17–32 | 21 s | about 36 s |

With the delivered settings: 5 seconds wait, 1 second between two outputs. The right half waits 16 times that delay more, so a longer delay also makes it start later. Longer if an input is at its limit.

## On the Pi and in LibreNMS

| | |
|---|---|
| Board number | 1. A second Power Switch 32 is **board 3**, because each one uses two addresses: `power-switch -b 3 on 20` |
| `power-switch -b 2` | refused, so that nobody switches the wrong output |
| How the Pi knows | the firmware `power-switch-32.hex` says so in [register 0x1E](../../power-16/firmware/README.md#registers) |
| One half silent | the other half can still be switched. A command for both says which half did not get it. Settings are not changed until both answer. |
| SNMP | one row, with the current of inputs A to D. One silent half is `problem`. |
| Seen before as two boards | the names of board 2 become the names of outputs 17 to 32 |

Tested against a simulated board only.
