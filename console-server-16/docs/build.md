# Build and first start

This takes a Rev C1 or Rev D board from the parcel to working console ports. Order files and wiring are in the
[Rev C1](rev-c1.md) and [Rev D](rev-d.md) guides.

```mermaid
flowchart LR
    A[1 Solder] --> B[2 Board number:<br>nothing to do yet] --> C[3 Start one section<br>at a time] --> D[4 Program<br>the ATtiny]
    D --> E[5 Check the<br>USB chips] --> F[6 Fit the Pi] --> G[7 Test every port] --> H[8 Chain<br>the boards]
```

You need a 24 V bench supply with a current limit, a multimeter, a PC with USB, and an RJ45 loopback plug (pin 3 wired to
pin 6).

## 1. Solder

- If JLCPCB placed everything, only the 7 jumper caps are left. **Do not fit them yet.**
- If JLCPCB placed the SMD parts, solder the parts in `usb-console-server_hand_solder.csv`. Start with the low ones and do the
  RJ45 block J5 last.
- J10, J3 and J4 carry the current of the whole chain. Fill those holes completely with solder.

## 2. Set the board number

Nothing to solder or remove. Every new board is board 1, and you give boards 2 and 3 their number later with a command from the
Pi. See [Chain the boards](#8-chain-the-boards).

## 3. Start one section at a time

Begin with **no Pi and all seven jumpers off**. Set the bench supply to 24 V with a low current limit, and raise the limit as
you switch on more. Switch off before you fit a jumper.

| Step | Fit | You should see |
|---|---|---|
| a | nothing | LEDs 24V and MCU on, nothing else. TP5 is 3.28 V. |
| b | nothing, supply **reversed** | no LEDs, no voltage on TP2, nothing warm. Then turn it back. |
| c | J11 | LED 5V. TP3 is 5.09 V. |
| d | J12 | LED 3V3. TP4 is 3.33 V. |
| e | J13 | the hub LED. The hub draws about 50–100 mA. `lsusb` shows no hub until the ATtiny is programmed. |
| f | J14, then J15, J16, J17 | the LED under each jumper. Each section draws about 70–150 mA. |

If a step fails, take that jumper off again. The fault is in that section.

On **Rev D**, do step a with supply A and again with supply B. LED A or B must match.

## 4. Program the ATtiny

A new ATtiny is empty. Use firmware 0x07 or later: [Firmware guide](firmware.md#program-it). Afterwards the MCU LED gives a short flash
every second.

## 5. Give the USB chips their names

The ATtiny does this by itself. One second after the hub gets power (J13), it looks at the hub's memory chip (U20). If that is
empty, the ATtiny writes the settings and the board number into it and restarts the hub.

Check it with J1 connected to a Linux PC or a Pi, and all jumpers fitted:

```
$ lsusb -v -d 0424:2514 | grep -E "iManufacturer|iProduct|iSerial"
  iManufacturer           1 TKOC Computer And Design
  iProduct                2 USB Console Server
  iSerial                 3 HUB1
$ lsusb -d 0403:6011 | wc -l
4
```

The FT4232H chips need no programming. The Pi finds the right jack from the hub's number and the hub port.

### Optional: serial numbers in the FT4232H chips

Do this if you also use the board with a Windows PC. The serial numbers then show which chip a COM port belongs to, for example in
[`pi/tools/loopback_test.py`](../../pi/tools/loopback_test.py). The Pi only uses them if the hub has no board number.

| | FT1 (J14) | FT2 (J15) | FT3 (J16) | FT4 (J17) |
|---|---|---|---|---|
| Board 1 | `HUB1-P1` | `HUB1-P2` | `HUB1-P3` | `HUB1-P4` |
| Board 2 | `HUB2-P1` | `HUB2-P2` | `HUB2-P3` | `HUB2-P4` |
| Board 3 | `HUB3-P1` | `HUB3-P2` | `HUB3-P3` | `HUB3-P4` |

1. Set the board number first. `hk-status set-board` does not change these serial numbers.
2. Switch off, and fit only the jumper of the chip you want to program (J14–J17). J11, J12 and J13 stay fitted.
3. Connect J1 to the Windows PC, switch on, and start FTDI's FT_PROG.
4. Change only the serial number, and program the chip. Leave the vendor ID at 0403 and the ports as normal serial ports.
5. Repeat for the other three chips, then fit all four jumpers again.

### Optional: program the hub memory yourself

For example before soldering U20. The files are in
[`firmware/hub-eeprom/`](../firmware/hub-eeprom/).

## 6. Fit the Pi

1. Switch off the 24 V.
2. Fit four M2.5 × 11 mm standoffs in H5–H8.
3. Put the Pi **face down**, with its GPIO header in J2 and its USB and network plugs over the top edge. Check that no pin
   is outside the socket.
4. Connect J1 to a USB port of the Pi.
5. Switch on. LED PI5V lights and the Pi starts.
6. Measure TP39 against TP7: under 50 mV.
7. [Install the software](../../docs/pi-install.md), then run `hk-status`.

Do not connect a separate power supply to the Pi. The board powers it.

### Give the board its serial number

Write the four digits in the white box under the logo, then save the same number in the board. **It can be saved only once:** see
[Serial number](hardware.md#serial-number).

## 7. Test every port

Plug the loopback plug into a jack and open that port (`console serial1`). What you type must come back. Without the plug,
nothing comes back.

- Do all 16 jacks, and **start with one in the upper and one in the lower row**. This shows whether the rows are numbered as you
  expect.
- On a Windows PC, [`pi/tools/loopback_test.py`](../../pi/tools/loopback_test.py) tests all ports at once:
  `py loopback_test.py --watch`.

## 8. Chain the boards

Bring up each board alone first. Then follow [Chaining boards](hardware.md#chaining-boards) and give the boards their numbers, on the
[Housekeeping page](../../docs/pi-admin-guide.md#board-numbers-and-serial-numbers) or from the shell:

```
$ hk-status list
board  id    address  revision  firmware  serial number  number from  USB hub memory
1      3fa2  0x30     D         0x07      TKOC-D-0001    straps       ok
1      b71c  0x30     D         0x07      -              straps       ok

2 boards are board 1. Give one another number, for example: hk-status set-board b71c 2
$ hk-status blink b71c
$ hk-status set-board b71c 2
```

`blink` makes the MCU LED of that board flash fast for 20 seconds, so you can see which one it is. With three boards, do the same
for board 3. The ids in your list are different.

Then check that:

- `hk-status`, `hk-status 0x31` and `hk-status 0x32` each answer with their own board number
- `ls /dev/rs232 | wc -l` gives 16 for each board
- the web interface's Status page shows `4 of 4 ports` for each USB board
