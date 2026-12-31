# Console Server 32: build and first start

No board has been built yet. The voltages and currents below are calculated or taken from the 16-port boards, so be careful and note what you measure.

You need a 24 V bench supply with a current limit, a multimeter, a 3.3 V USB serial adapter with a 1 kΩ resistor (for the ATtiny), a Raspberry Pi 4 or 5, and an RJ45
loopback plug (pin 3 wired to pin 6).

Names and places are on the [board map](hardware.md#board-map) and the [LED and test point map](hardware.md#leds).

## 1. Look and solder

1. Compare the board with [`console-server-32_placement_check.csv`](../jlcpcb/console-server-32_placement_check.csv): pin 1, + and cathode of every part with a direction. Look
   at U8, U9, U40, U43, U46, U47, U48, Q2 and J22 first.
2. Solder the parts in [`console-server-32_hand_solder.csv`](../jlcpcb/console-server-32_hand_solder.csv). Start with the low ones and do the two RJ45 blocks last.
3. **Do not fit the 7 jumper caps yet.**
4. Measure the resistance to GND at TP2, TP3, TP4 and TP39. None may be a short circuit.

## 2. Start one section at a time

Begin with **no Pi and all seven jumpers off**. Set the bench supply to 24 V and a current limit of 0.1 A. Raise the limit when you switch on more. Switch off before you fit a
jumper. Jumpers go on pins **1–2**.

| Step | Fit | You should see |
|---|---|---|
| a | nothing, supply on A | LEDs 24V, MCU (D8) and A OK. TP5 is 3.28 V. |
| b | nothing, supply on B | the same, with B OK instead of A OK |
| c | nothing, supply **reversed** on A | no LEDs, no voltage on TP2, nothing warm. Turn it back. |
| d | J11 | LED 5V. TP3 is 5.09 V. |
| e | J12 | LED 3V3. TP4 is 3.33 V. |
| f | J13 | LED HUB |
| g | J31, then J32, J33, J34 | the PWR LED of that group. Each group draws less than about 100 mA at 3.3 V. |

If a step fails, take that jumper off again. The fault is in that section.

## 3. Program the ATtiny

It is empty when it is new. Program [`housekeeping-48-32.hex`](../../console-server-48/firmware/housekeeping/bin/housekeeping-48-32.hex) through J7, see
[Firmware](../../console-server-48/firmware/housekeeping/README.md#program-it). The same file is for Console Server 48: it finds out which board it is on. Do **not** use the firmware of the 16-port boards.

LED D12 now gives a short flash every second. One second after the hub has power, the ATtiny writes the settings into the hub's empty memory and restarts the hub. The hub
does not work properly before that.

## 4. Fit the Pi

1. Switch off the 24 V.
2. Fit four M2.5 × 11 mm standoffs in H5–H8.
3. Put the Pi **face down**, its GPIO header in J2 and its USB and network plugs over the top edge. Check that no pin is outside the socket.
4. Connect J1 to a USB port of the Pi with a USB-C cable.
5. Raise the current limit to 2.5 A and switch on. LED PI 5V lights and the Pi starts.
6. Measure TP39 against TP7: under 50 mV. TP3 against TP39: under 40 mV.

Do not connect a power supply to the Pi. The board powers it.

## 5. Install the software

Follow the [Pi installation](../../docs/pi-install.md). With the board connected, `setup.sh` also builds the driver for the serial chips. Restart the Pi, then check:

```
lsusb -d 0424:2517                   # one line: the hub
lsusb -d 1a86:55d9 | wc -l           # 4
ls /dev/rs232-32 | wc -l             # 32
hk-status                            # says: hardware: Console Server 32, Rev A
```

The four USB LEDs are on. The Status page shows `4 of 4` serial chips.

## 6. Test every port

Plug the loopback plug into a jack and open that port (`console serial1`). What you type must come back, and nothing without the plug. Do all 32, and start with one in the upper
and one in the lower row.

This also checks the port names. If an answer comes on another number, stop and compare with the [port map](design.md#port-map).

## 7. Test the rest

- **Two supplies:** with the Pi running, switch off A, then B. The Pi must not restart, and `hk-status` must show the right supply as off.
- **Heat:** let it run for an hour under load. D1, D29 and U8 are the warmest: calculated for Console Server 48: 50 to 60 °C above the air, without a fan.
- **Fans:** connect them and check the 24 V current in `hk-status`.
- **After a restart and after pulling the USB cable out and in**, all 32 ports must come back with the same names.
- **USB sockets J26 and J27:** in each one, first measure that there is no 5 V while it is empty. Then plug in a memory stick, both ways round: `lsusb` must list it.
- Write and save the [serial number](hardware.md#serial-number).
