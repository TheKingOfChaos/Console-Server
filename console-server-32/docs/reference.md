# Console Server 32: reference

How the board behaves in detail. Daily use is in the [user manual](user-manual.md), connectors and jumpers in the [hardware reference](hardware.md), and why it is made
this way in the [design notes](design.md).

## From a jack to a user

![From the jack to the user](diagrams/console-path.svg)

- Jack P*n* is serial*n* and SSH port 3000 + *n*.
- On the Pi the ports have the same names as two 16-port boards: P17 is `/dev/rs232/b2p01`. `/dev/rs232-32/p17` is the same port.
- Which chip and channel a jack uses is in the [port map](design.md#port-map).
- 1200 to 230400 baud on the web page, always 8N1, no flow control. The chip cannot do 7 data bits.

## Power

![Power](diagrams/power-tree.svg)

| | |
|---|---|
| Input | 20 to 26 V DC. Below 20 V is reported as low, above 28 V as high. Above 26 V the surge diode can start to conduct. |
| Use | about 1.3 A at 24 V with a Pi at full load, plus the fans (calculated) |
| Fans | three connectors, 24 V, always on, at most 0.5 A together |
| USB sockets | J26 and J27: 5 V, 0.5 A each, from the same 5 A as the Pi. [More](hardware.md#usb-sockets) |
| Two supplies | the one with the higher voltage carries the load. If it fails, the other takes over without a break. |
| ATtiny | has its own 3.3 V from the 24 V, without a jumper. So it can report that the others are missing. |

## Measuring and warning

![What the ATtiny does](diagrams/firmware-flow.svg)

| | |
|---|---|
| Measures | every 0.1 s |
| 24 V | OK from 20 to 28 V |
| 5 V | OK from 4.75 to 5.35 V |
| 3.3 V | OK from 3.14 to 3.47 V |
| Lost 24 V supply | reported after 0.5 s, only if that supply has been on before |
| Alert | pulls the ALERT line low and flashes the LED fast. As delivered only for 24 V low. Stays until it is cleared. |
| Log on the Pi | every 5 minutes: `journalctl -t console-hk` |

## Reset

- The Pi can ask over I²C or with GPIO17. The hub and all four serial chips are held in reset for 20 ms. The ports come back after a few seconds.
- What a device sends in between is lost.
- What is plugged into J26 and J27 is disconnected too, and comes back with the ports.
- **Watchdog:** if the firmware stops for about a second, the ATtiny restarts. The ports are not reset by that.

## Which board is it?

| | |
|---|---|
| I²C address | always 0x30. There is no board number. |
| Register 0x33 | 32. `hk-status` and the web page see from this that it is this board. |
| Check at the start | the firmware looks at two pins, ID0 and ID1. On another board it only measures. It does not write the hub memory or a serial number there. The two pins are joined on this board, and separate on Console Server 48. So the firmware knows which of the two it is on. |
| Serial number | `TKOC-32-0001` to `TKOC-32-9999`, can be [saved only once](hardware.md#serial-number) |

The hub memory works as on the [16-port board](../../console-server-16/docs/reference.md#the-hubs-memory). The registers are in the
[firmware README](../../console-server-48/firmware/housekeeping/README.md).
