# Console Server 32: ordering

## Before ordering

1. **Test a CH348 module on the Pi** with the driver ([how](../../pi/README.md#console-server-48-and-32)): all 8 ports, unplug and replug, a reboot, a kernel update.
2. In JLCPCB's placement preview, check the parts in `jlcpcb/console-server-32_placement_check.csv` (see [below](#ordering-from-jlcpcb)).
3. Pi software: port names, `hk-status`, web pages and the driver install are written and pass their tests on a PC. Try them on a Pi with the module.

## Ordering from JLCPCB

The files are in [`jlcpcb/`](../jlcpcb/). The [Rev A release](https://github.com/TheKingOfChaos/Console-Server/releases/tag/console-server-32-rev-A) has them in one zip, also with a set where JLCPCB fits the through-hole parts.

`tools/run.sh jlc_export.py` writes `jlcpcb/` from the board and stops if the files do not match it.

| File | Use |
|---|---|
| `console-server-32_gerbers.zip` | upload as the PCB: 4 layers, 310 × 155 mm, 1.6 mm, impedance control with stackup **JLC04161H-3313**, 1 oz outer copper |
| `console-server-32_bom_jlc.csv` | assembly BOM: 70 lines |
| `console-server-32_cpl_jlc.csv` | placement: 331 parts, all on the top side |
| `console-server-32_placement_check.csv` | not uploaded: where pin 1, + or the cathode must sit in the preview |
| `console-server-32_hand_solder.csv` | not uploaded: 19 through-hole parts and 7 jumper caps a board, to buy and solder yourself |

- **Rotations:** the placement file has JLCPCB's rotations for the common packages, from public tables. They have not been tried in an order. For U8, U9, U40, U43,
  U46, U47, U48, Q2 and J22 the tables disagree or have no entry, so look at those first.
- With `--full` the files let JLCPCB fit the through-hole parts too.
- Stock on 2026-12-31 covers 10 boards. Lowest: RJ45 block C46261623, 43 pieces, 2 a board.
- **U44, the hub's memory, is 24C02/TR** since 2026-12-31 (C316692, 1326 pieces that day). The earlier 24LC02B-I/SN (C1348870) also works, but only 6 were left. Compared by data sheet: pins, size, address,
  page size, write time, voltage and speed fit. It has not been tried.
- Parts for one board cost about 60 USD when you buy for 10 boards. The PCB, the assembly and shipping come on top.
