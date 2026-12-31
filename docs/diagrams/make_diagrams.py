"""Make the Excalidraw diagrams of all products (<product>/docs/diagrams/*.excalidraw).

    python3 docs/diagrams/make_diagrams.py      # the .excalidraw files
    python3 docs/diagrams/render.py             # the .svg files used in the guides

The files open at https://excalidraw.com or in VS Code with the Excalidraw extension. Running this script again
overwrites them, so edit either here or in Excalidraw, not both. It ends with an error if a layout rule is broken
(see excalidraw.py).
"""
import sys

from excalidraw import (BLUE, CYAN, GRAY, GREEN, ORANGE, RED, VIOLET, YELLOW, ZONE_BLUE, ZONE_GRAY, ZONE_GREEN,
                        ZONE_ORANGE, ZONE_RED, ZONE_YELLOW, Diagram)

CS16, CS48, PWR, PI = "console-server-16", "console-server-48", "power-16", "."
PWR32, CS32 = "power-32", "console-server-32"


def products():
    d = Diagram(PI, "products", "How the products fit together")
    d.zone("z-eq", 40, 80, 320, 620, "Your equipment")
    d.box("eq", 70, 140, 260, 300, "Switches, routers,\nfirewalls, servers\n\nconsole port (RS-232)", GRAY, 16)
    d.box("eqp", 70, 540, 260, 120, "The same equipment\n\n230 V power input", GRAY, 16)
    d.zone("z-b", 520, 80, 400, 380, "Choose one", ZONE_BLUE)
    d.box("cs16", 550, 140, 340, 120, "Console Server 16\n1, 2 or 3 boards,\n16 ports each", BLUE)
    d.box("cs48", 550, 310, 340, 120, "Console Server 48 or 32\n48 or 32 ports on one board", BLUE)
    d.box("ps", 550, 540, 340, 120, "Power Switch (add-on)\n16 or 32 switched\n230 V outputs", ORANGE)
    d.box("pi", 1090, 140, 240, 290, "Raspberry Pi\n\non the board,\ngets 5 V from it\n\nsoftware in pi/", GREEN)
    d.zone("z-net", 1520, 80, 340, 380, "Network")
    for i, (e, t) in enumerate((("br", "Browser\nHTTPS"), ("ssh", "SSH client\none port per console"), ("mon", "Monitoring\nSNMP, LLDP"))):
        d.box(e, 1550, 140 + 105 * i, 280, 80, t, VIOLET, 16)
        d.arrow("pi", "right", e, "left", a_at=180 + 105 * i, b_at=180 + 105 * i, both=True)
    for e, y in (("cs16", 200), ("cs48", 370)):
        d.arrow("eq", "right", e, "left", "RS-232", a_at=y, b_at=y, both=True)
        d.arrow(e, "right", "pi", "left", "USB, I2C", a_at=y, b_at=y, both=True)
    d.arrow("pi", "bottom", "ps", "right", "I2C, through J20 or J21\nof the console server board", via=[(1210, 600)], lseg=1, lside="below")
    d.arrow("ps", "left", "eqp", "right", "230 V", a_at=600, b_at=600)
    d.save()


# ---- Console Server 16 and 48 ----

def _console_board(folder, title, jack, level, chip, hub, sensors, mcu, supply, extra):
    d = Diagram(folder, "system-overview", title)
    big = folder == CS16
    d.zone("z-eq", 40, 80, 230, 210, "Equipment")
    d.box("eq", 65, 150, 180, 90, "Console ports\nof your devices", GRAY, 16)
    d.zone("z-b", 420, 80, 940, 960 if big else 760, "Board 1 (of 1, 2 or 3)" if big else title.split(":")[0], ZONE_BLUE)
    for e, x, t, c in (("j", 450, jack, GRAY), ("lv", 680, level, CYAN), ("ch", 910, chip, CYAN), ("hub", 1140, hub, CYAN)):
        d.box(e, x, 150, 180, 90, t, c, 16)
    d.arrow("eq", "right", "j", "left", "RS-232", both=True)
    for a, b in (("j", "lv"), ("lv", "ch"), ("ch", "hub")):
        d.arrow(a, "right", b, "left", both=True)
    d.box("mcu", 910, 340, 410, 130, mcu, YELLOW, 16)
    d.arrow("mcu", "top", "ch", "bottom", "reset", a_at=1000, b_at=1000)
    d.arrow("mcu", "top", "hub", "bottom", "reset,\nsettings", a_at=1230, b_at=1230)
    d.box("sen", 450, 360, 300, 90, sensors, ORANGE, 16)
    d.arrow("sen", "right", "mcu", "left", "voltage,\ncurrent", a_at=405, b_at=405)
    d.zone("z-p", 40, 520, 230, 210, "Supply", ZONE_RED)
    d.box("ps", 65, 590, 180, 90, supply, RED, 16)
    for e, x, y, t in (("in", 450, 590, "Input\nfuse, reverse\nprotection"), ("b5", 680, 590, "5 V converter\n5 A"),
                       ("q1", 910, 590, "Q1: switch\nto the Pi"), ("b3", 680, 720, "3.3 V converter\n3.5 A")):
        d.box(e, x, y, 180, 90, t, RED, 16)
    d.box("sec", 910, 720, 410, 90, "3.3 V sections, each with a jumper:\n" + extra, RED, 16)
    d.arrow("ps", "right", "in", "left", "24 V DC")
    d.arrow("in", "right", "b5", "left")
    d.arrow("b5", "right", "q1", "left")
    d.arrow("in", "bottom", "b3", "left", via=[(590, 765)], a_at=590)
    d.arrow("b3", "right", "sec", "left")
    d.box("pi", 1540, 150, 220, 530, "Raspberry Pi\n\nconserver:\nopens and logs\nall ports\n\nweb page and\nSSH\n\nhk-status:\nreads the board", GREEN)
    d.arrow("hub", "right", "pi", "left", "USB", a_at=195, b_at=195, both=True)
    d.arrow("mcu", "right", "pi", "left", "I2C, alert,\nreset", a_at=405, b_at=405, both=True)
    d.arrow("q1", "right", "pi", "left", "5 V", a_at=635, b_at=635, lpos=0.85)
    d.zone("z-net", 1910, 80, 330, 600, "Network")
    for i, (e, t) in enumerate((("br", "Browser\nHTTPS, port 443"), ("ssh", f"SSH client\nport 3001 to {3032 if folder == CS32 else 3048}"), ("adm", "Admin shell\nSSH, port 22"),
                                ("mon", "SNMP manager\nand LLDP switch"))):
        d.box(e, 1940, 150 + 130 * i, 270, 80, t, VIOLET, 16)
        d.arrow("pi", "right", e, "left", a_at=190 + 130 * i, b_at=190 + 130 * i, both=True)
    if big:
        d.box("ch2", 450, 870, 300, 110, "Chain connectors\nJ3/J4: 24 V\nJ8/J9: I2C, alert, reset", GRAY, 16)
        d.arrow("in", "bottom", "ch2", "top", "24 V", a_at=500, b_at=500, lpos=0.7, lside="left")
        d.box("b2", 450, 1100, 870, 90, "Boards 2 and 3: the same board without a Pi.\nThey plug into the board to their left.", BLUE, 16)
        d.arrow("ch2", "bottom", "b2", "top", a_at=600, b_at=600, both=True)
        d.arrow("b2", "right", "pi", "bottom", "one USB cable\nfrom each board", via=[(1650, 1145)], lseg=1, both=True)
    d.save()


def overview16():
    _console_board(CS16, "Console Server 16: system overview", "J5: 16 jacks\nRJ45", "8 x MAX3232E\nRS-232 to logic", "4 x FT4232H\n4 ports each",
                   "USB2514B\nUSB hub", "Current sensors\n5 V, 3.3 V and\n24 V (not on Rev B)", "ATtiny3216 (housekeeping)\nmeasures 10 times a second, resets the\n"
                   "USB chips, holds the board number\n0x30, 0x31 or 0x32", "24 V DC\n1 supply, or 2\non Rev D", "hub, FT1, FT2, FT3, FT4")


def overview48(folder=CS48, n=48):
    _console_board(folder, f"Console Server {n}: system overview", f"{'J51 to J53' if n == 48 else 'J51 and J52'}\n{n} jacks, RJ45", f"{n // 2} x MAX3232E\nRS-232 to logic", f"{n // 8} x CH348L\n8 ports each",
                   f"USB2517I hub\n+ {'1 USB-C socket' if n == 48 else '2 USB-C sockets'}\nfor your devices", "Current sensors\n5 V, 3.3 V and 24 V", "ATtiny3216 (housekeeping)\nmeasures 10 times a second, resets the\n"
                   "USB chips, writes the hub settings\nalways 0x30", "24 V DC\n1 or 2 supplies", f"hub, port groups C1 to C{n // 8}")


def _console_path(folder, title, rows):
    d = Diagram(folder, "console-path", title)
    d.note(40, 65, "The same port on its way from the device to the user.")
    x = 40
    prev = None
    for i, (eid, zone, text, bg, label) in enumerate(rows):
        col, row = i % 4, i // 4
        bx, by = 40 + col * 370, 120 + row * 230
        d.box(eid, bx, by, 270, 130, text, bg, 16)
        if prev:
            if col:
                d.arrow(prev, "right", eid, "left", label, both=True)
            else:
                d.arrow(prev, "bottom", eid, "top", label, via=[(1285, by - 50), (175, by - 50)], both=True, lseg=1)
        prev = eid
    d.save()


def path16():
    _console_path(CS16, "Console Server 16: from the jack to the user", [
        ("dev", 0, "Device\nconsole port\n9600 baud, 8N1", GRAY, None),
        ("jack", 0, "Jack P05 on board 2\npin 3 data in\npin 6 data out\npins 4, 5 GND", GRAY, "RS-232"),
        ("max", 0, "MAX3232E\nRS-232 to 3.3 V", CYAN, "RS-232"),
        ("ft", 0, "FT2 (FT4232H)\nchannel A\nP05 to P08", CYAN, "3.3 V"),
        ("hub", 0, "USB hub\nserial number HUB2,\nwritten by the ATtiny", CYAN, "USB, on the board"),
        ("udev", 0, "Name on the Pi\n/dev/rs232/b2p05\nfrom HUB2, hub port 2,\nchannel A", GREEN, "USB cable"),
        ("cons", 0, "conserver\nserial21\nlogs everything", GREEN, None),
        ("user", 0, "Web page: serial21\nSSH: port 3021", VIOLET, None)])


def path48(folder=CS48, n=48):
    _console_path(folder, f"Console Server {n}: from the jack to the user", [
        ("dev", 0, "Device\nconsole port\n8 data bits, 1200 baud\nor faster", GRAY, None),
        ("jack", 0, "Jack P17\npin 3 data in\npin 6 data out\npins 4, 5 GND", GRAY, "RS-232"),
        ("max", 0, "MAX3232E\nRS-232 to 3.3 V", CYAN, "RS-232"),
        ("ft", 0, "CH348L U3, UART 5\nP17 to P24", CYAN, "3.3 V"),
        ("hub", 0, "USB2517I hub\nport 2", CYAN, "USB, on the board"),
        ("udev", 0, f"Name on the Pi\n/dev/rs232-{n}/p17 and\n/dev/rs232/b2p01\n(WCH driver)", GREEN, "USB cable"),
        ("cons", 0, "conserver\nserial17\nlogs everything", GREEN, None),
        ("user", 0, "Web page: serial17\nSSH: port 3017", VIOLET, None)])


def _power_tree(folder, title, trunk, rows, chain=None):
    d = Diagram(folder, "power-tree", title)
    x, prev = 40, None
    for eid, text, label in trunk:
        last = eid == trunk[-1][0]
        d.box(eid, x, 120, 210, 590 if last else 110, text, RED, 16)
        if prev:
            d.arrow(prev, "right", eid, "left", label, a_at=175, b_at=175)
        prev, x = eid, x + 280
    for r, row in enumerate(rows):
        y, a, bx = 120 + 160 * r, prev, x + 40
        for c, (text, bg) in enumerate(row):
            eid = "r%dc%d" % (r, c)
            d.box(eid, bx, y, 210, 110, text, bg, 16)
            d.arrow(a, "right", eid, "left", a_at=y + 55, b_at=y + 55)
            a, bx = eid, bx + 280
    if chain:
        d.box("chain", 320, 440, 210, 110, chain, GRAY, 16)
        d.arrow(trunk[1][0], "bottom", "chain", "top", "24 V, before F2")
    d.save()


def power16():
    _power_tree(CS16, "Console Server 16: power", [
        ("in", "J10: 24 V DC\nRev C1: one supply\nRev D: two supplies", None), ("fd", "Rev D only\nF3, F4: 5 A each\none diode each", None),
        ("f2", "F2: 2 A\nQ2: protects against\na reversed supply", None), ("s", "24 V of\nthis board\n\nsensor U35\n(not on Rev B)\n\nlow: under 20 V\nhigh: over 28 V", None)], [
        [("J11: jumper", YELLOW), ("5 V converter U8\nsensor U23\n4.75 to 5.35 V", RED), ("Q1: ideal diode\nto the Pi", RED), ("Raspberry Pi\n5 V, up to 5 A", GREEN)],
        [("J12: jumper", YELLOW), ("3.3 V converter U9\nsensor U24\n3.14 to 3.47 V", RED), ("J13 to J17:\none jumper for\neach section", YELLOW), ("USB hub\nFT1, FT2, FT3, FT4", CYAN)],
        [("LM317, no jumper\n3.28 V", RED), ("ATtiny3216\nand the sensors", YELLOW)],
        [("J23: fan, 24 V\nalways on", GRAY)]], "J3: next board\n(chain)")


def power48(folder=CS48, n=48):
    _power_tree(folder, f"Console Server {n}: power", [
        ("in", "J10: 24 V DC\none or two supplies", None), ("fd", "F3, F4: 5 A each\none diode each", None),
        ("f2", "F2: 3 A\nQ2: reversed supply\nL3: noise filter", None), ("s", "24 V of\nthe board\n\nsensor U49\n\nlow: under 20 V\nhigh: over 28 V", None)], [
        [("J11: jumper", YELLOW), ("5 V converter U8\nsensor U47\n4.75 to 5.35 V", RED), ("Q1: ideal diode\nto the Pi", RED), (f"Raspberry Pi and\n{'socket J26' if n == 48 else 'sockets J26, J27'}\n5 V, 5 A together", GREEN)],
        [("J12: jumper", YELLOW), ("3.3 V converter U9\nsensor U48\n3.14 to 3.47 V", RED), (f"J13, J31 to J{30 + n // 8}:\none jumper for\neach section", YELLOW), (f"USB hub\nport groups C1 to C{n // 8}", CYAN)],
        [("LM317, no jumper\n3.28 V", RED), ("ATtiny3216\nand the sensors", YELLOW)],
        [("J23, J24, J25: fans\n24 V, 0.5 A in all", GRAY)]])


def _firmware(folder, title, start, hub):
    d = Diagram(folder, "firmware-flow", title)
    d.steps(300, 90, 440, [
        ("start", "Start\nclock 10 MHz, watchdog about 1 s", 70, BLUE), ("who", start, 110, BLUE),
        ("req", "Reset or command\nfrom the Pi?", 130, YELLOW, "no"), ("meas", "Every 100 ms: measure\n24 V, 5 V, 3.3 V, currents,\nand which 24 V supply is on", 100, BLUE),
        ("bad", "Outside the limits?", 130, YELLOW, "no"), ("hub", "Hub has had power for 1 s\nand is not checked yet?", 150, YELLOW, "no"),
        ("copy", "LED, and a new copy of all registers.\nThe Pi always reads a finished copy.", 80, BLUE)])
    x = 920
    d.side("req", "do", x, 400, 110, "Reset hub and serial chips (20 ms),\nclear the alert, write the hub memory,\nstore a number, flash the LED", GREEN, "yes")
    d.side("bad", "al", x, 400, 130, "Set the status bit. If the alert mask\nhas it (as delivered only: 24 V low),\npull ALERT low and flash the LED fast\nuntil someone clears it", RED, "yes")
    d.side("hub", "hw", x, 400, 130, hub, GREEN, "yes")
    x0, y0, x1, y1 = d.shapes["copy"]
    r = d.shapes["req"]
    d.arrow("copy", "left", "req", "left", "again,\nall the time", via=[(180, (y0 + y1) / 2), (180, (r[1] + r[3]) / 2)], lside="left", lseg=1)
    d.save()


def firmware16():
    _firmware(CS16, "Console Server 16: what the ATtiny does", "Which board am I?\nrevision: the mark in memory, or the\nresistor on PA7 (B, C1 or D)\nnumber: from memory, or R42 and R45",
              "Read the hub memory. Empty, or ours with\nanother board number: write it with the\nhub in reset, then restart the hub.\nForeign contents are left alone.")


def firmware48(folder=CS48, n=48):
    _firmware(folder, f"Console Server {n}: what the ATtiny does", "Is this a Console Server 48 or 32?\n(ID0 and ID1 are both high)\nIf not: measure only, never write the\nhub memory or a serial number",
              "Read the hub memory. Empty, or an older\none of ours: write it with the hub in\nreset, then restart the hub.\nForeign contents are left alone.")


def console32():
    for f in (overview48, path48, power48, firmware48):
        f(CS32, 32)


def board_number():
    d = Diagram(CS16, "board-number", "Console Server 16: giving a board its number")
    d.note(40, 65, "Every new board starts as board 1. This also works while several boards have the same number.")
    pos = [("ask", 40, 120, "hk-status list, or\nFind boards on the web page", VIOLET), ("uid", 440, 120, "All boards at 0x30 send their id\nat once. Where they differ, the\none that sends a 0 goes on.", YELLOW),
           ("q", 840, 120, "The Pi has one whole id.\nIt asks that board to be silent\nfor a moment, and reads the next.", GREEN),
           ("bl", 1240, 120, "You see all the ids.\nBlink shows which\nboard is which.", VIOLET),
           ("set", 1240, 330, "You choose the number:\nhk-status set-board b71c 2", VIOLET), ("mem", 840, 330, "Only the board with that id obeys.\nIt stores the number where a\nfirmware update does not erase it.", YELLOW),
           ("hub", 440, 330, "New I2C address 0x31.\nThe hub memory gets HUB2 and\nthe hub restarts.", YELLOW), ("name", 40, 330, "A few seconds later its ports\nare serial17 to serial32", GREEN)]
    for i, (e, x, y, s, c) in enumerate(pos):
        d.box(e, x, y, 330, 110, s, c, 16)
        if i:
            a = pos[i - 1][0]
            sides = ("right", "left") if i < 4 else ("bottom", "top") if i == 4 else ("left", "right")
            d.arrow(a, sides[0], e, sides[1])
    for i, (c, s) in enumerate(((VIOLET, "you"), (GREEN, "the Pi"), (YELLOW, "the ATtiny on the board"))):
        d.swatch(40 + 180 * i, 480, c, s)
    d.save()


# ---- Power Switch 16 ----

def overview_pwr():
    d = Diagram(PWR, "system-overview", "Power Switch 16: system overview")
    d.zone("z-m", 40, 80, 1330, 400, "230 V side", ZONE_RED)
    for i, (n, j, t, o, r) in enumerate((("A", "J7", "T1", "1 to 8", "J11 to J14"), ("B", "J8", "T2", "9 to 16", "J15 to J18"))):
        y = 140 + 160 * i
        for e, x, s, c in (("br", 70, "Supply %s, 230 V\nown 16 A breaker" % n, RED), ("j", 340, "%s: input %s\nL, N, PE" % (j, n), GRAY), ("t", 610, "%s: current\nsensor" % t, ORANGE),
                           ("k", 880, "Outputs %s\nrelay, then fuse\n3.15 A for each" % o, ORANGE), ("o", 1150, "%s\nL switched,\nN always on" % r, GRAY)):
            d.box(e + n, x, y, 190, 100, s, c, 16)
        for a, b in (("br", "j"), ("j", "t"), ("t", "k"), ("k", "o")):
            d.arrow(a + n, "right", b + n, "left")
    d.box("dev", 1480, 140, 220, 260, "Your devices\n\nnetwork equipment,\nup to 300 W each", GRAY, 16)
    for y in (190, 350):
        d.arrow("oA" if y == 190 else "oB", "right", "dev", "left", a_at=y, b_at=y)
    d.zone("z-c", 310, 570, 1060, 380, "Control side", ZONE_BLUE)
    d.note(40, 970, "The two sides are at least 8 mm apart,\n5 mm at the pins of the sensors.")
    d.box("mcu", 610, 660, 190, 110, "ATtiny3216\n0x34 to 0x37", YELLOW, 16)
    d.box("drv", 880, 660, 190, 110, "Relay drivers\n2 x 74HC595D\n2 x ULN2803A", CYAN, 16)
    d.box("iso", 340, 660, 190, 110, "ISO1540\nseparates the\ntwo grounds", CYAN, 16)
    d.box("j3", 610, 830, 190, 90, "J3: 24 V in\nJ4: next board", GRAY, 16)
    d.box("j2", 340, 830, 190, 90, "J1: I2C in\nJ2: next board", GRAY, 16)
    d.arrow("tB", "bottom", "mcu", "top", "current\nA and B")
    d.arrow("drv", "top", "kB", "bottom", "24 V coils")
    d.arrow("mcu", "right", "drv", "left", both=True)
    d.arrow("iso", "right", "mcu", "left", both=True)
    d.arrow("j2", "top", "iso", "bottom", both=True)
    d.arrow("j3", "top", "mcu", "bottom")
    d.box("cs", 40, 830, 190, 90, "Console server\nJ20 or J21", GREEN, 16)
    d.arrow("cs", "right", "j2", "left", both=True)
    d.box("psu", 610, 1010, 190, 80, "24 V DC, 0.2 A\n(SELV or PELV)", RED, 16)
    d.arrow("psu", "top", "j3", "bottom")
    d.save()


def output_path():
    d = Diagram(PWR, "output-path", "Power Switch 16: one output, from the breaker to the device")
    d.note(40, 65, "Output 1. The others are the same: outputs 1 to 8 on input A, 9 to 16 on input B.")
    d.zone("z-b", 300, 110, 1130, 500, "Power Switch 16, in a closed metal box", ZONE_BLUE)
    y = {"L": 170, "N": 330, "PE": 480}
    d.box("sup", 40, 150, 190, 420, "230 V supply\n\n16 A breaker\nRCD chosen by\nthe electrician", RED, 16)
    d.box("dev", 1500, 150, 190, 420, "Device\n\nup to 300 W\n(1.3 A)", GRAY, 16)
    for e, x, w, s, c in (("j7", 330, 170, "J7: L", GRAY), ("t1", 570, 170, "T1 measures\nthe current of\noutputs 1 to 8", ORANGE), ("k1", 810, 170, "Relay K1\nopens and\ncloses L", ORANGE),
                          ("f1", 1030, 150, "Fuse F1\nT3.15A H", YELLOW), ("o", 1240, 160, "J11, upper\nlevel: L", GRAY)):
        d.box(e, x, y["L"], w, 100, s, c, 16)
    prev = "sup"
    for e in ("j7", "t1", "k1", "f1", "o", "dev"):
        d.arrow(prev, "right", e, "left", a_at=220, b_at=220)
        prev = e
    d.box("n", 330, y["N"], 1070, 80, "N: straight through, never switched. J11, lower level.\nN of outputs 1 to 8 and N of 9 to 16 are separate.", GRAY, 16)
    d.box("pe", 330, y["PE"], 1070, 80, "PE: straight through. The box itself is earthed with its own wire.", GREEN, 16)
    for e, yy in (("n", 370), ("pe", 520)):
        d.arrow("sup", "right", e, "left", a_at=yy, b_at=yy)
        d.arrow(e, "right", "dev", "left", a_at=yy, b_at=yy)
    d.note(40, 640, "An output that is off is NOT safe to touch: only L is switched, and N stays connected.")
    d.save()


def turn_on():
    d = Diagram(PWR, "turn-on", "Power Switch 16: when does an output turn on?")
    d.steps(40, 90, 420, [
        ("want", "Someone wants outputs on (web page,\npower-switch, or after a power cut)", 80, VIOLET), ("drv", "Relay drivers\ntested and OK?", 130, YELLOW, "yes"),
        ("v", "24 V at least 20 V?", 130, YELLOW, "yes"), ("t", "Delay since the last one\nover? (1.0 s)", 150, YELLOW, "yes"), ("lim", "Its input under the limit?\n(14.0 A)", 150, YELLOW, "yes"),
        ("on", "Turn on the next output,\nlowest number first", 80, GREEN), ("rise", "After the delay: note how much the\ncurrent of the input rose", 80, BLUE)])
    x = 640
    d.side("drv", "w1", x, 420, 90, "Everything stays off.\nTested again every second.", RED, "no")
    d.side("v", "w2", x, 420, 110, "Wait. Under 14 V everything is turned off,\nand comes back one by one\nwhen it is over 20 V again.", RED, "no")
    d.side("t", "w3", x, 420, 70, "Wait", GRAY, "no")
    d.side("lim", "w4", x, 420, 110, "This output waits, the LED flashes fast.\nWhat is on stays on. Outputs on the\nother input can still turn on.", RED, "no")
    d.note(640, 1120, "Turning off is at once and needs none of this.\nThe delay and the limit can be changed on the Power page.")
    d.save()


def power_cut():
    d = Diagram(PWR, "power-cut", "Power Switch 16: a power cut, and what comes back")
    d.zone("z-1", 40, 80, 400, 470, "In normal use", ZONE_GREEN)
    d.box("ch", 70, 140, 340, 80, "An output or a setting\nis changed", VIOLET, 16)
    d.box("sv", 70, 290, 340, 100, "2 s later it is saved, each time in\nthe next of 32 places, with a\ncheck value", GREEN, 16)
    d.arrow("ch", "bottom", "sv", "top")
    d.note(75, 425, "A change less than 2 s before\nthe power cut is lost.")
    d.zone("z-2", 560, 80, 900, 470, "When the 24 V comes back", ZONE_YELLOW)
    d.box("rd", 590, 140, 340, 80, "Read the newest saved state\nthat has a correct check value", BLUE, 16)
    d.box("wt", 590, 290, 340, 100, "Wait 5 s. Board 2 waits 16 s more,\nboard 3 another 32 s,\nboard 4 another 48 s", BLUE, 16)
    d.arrow("rd", "bottom", "wt", "top")
    d.box("set", 590, 450, 340, 70, "What does the setting say?", YELLOW, 16)
    d.arrow("wt", "bottom", "set", "top")
    for e, y, s in (("last", 140, "last (as delivered)\nthe outputs that were on"), ("all", 290, "all\nevery output"), ("off", 440, "off\nnothing")):
        d.box(e, 1130, y, 300, 90, s, ORANGE, 16)
        ya = y + 45
        d.arrow("set", "right", e, "left", via=[] if e == "off" else [(1030, 485), (1030, ya)], a_at=485, b_at=ya)
    d.box("one", 1580, 140, 280, 240, "One by one,\n1.0 s apart,\nas long as the input\nis under its limit", GREEN, 16)
    for e, y in (("last", 185), ("all", 335)):
        d.arrow(e, "right", "one", "left", a_at=y, b_at=y)
    d.arrow("sv", "right", "rd", "left", via=[(500, 340), (500, 180)], a_at=340)
    d.save()


def command():
    d = Diagram(PWR, "command", "Power Switch 16: from the button to the relay")
    pos = [("ui", "Power page\nOperator presses On,\nOff or Restart", VIOLET), ("web", "console-web checks\nthe login, the role\nand the output", GREEN), ("tool", "power-switch\nsends 5 bytes with a\ncheck value over I2C", GREEN),
           ("ok", "Length and check value\ncorrect, and meant\nfor this board?", YELLOW), ("set", "Note what is wanted.\nThe result can be read\nback by the Pi.", YELLOW), ("rule", "Turn on by the rules:\none at a time,\nunder the limit", YELLOW),
           ("ch", "Send to the relay drivers\ntwice and compare what\ncomes back", YELLOW), ("rel", "The relay switches.\nThe Power page shows\nit within 5 s.", ORANGE)]
    for i, (e, s, c) in enumerate(pos):
        col = i if i < 4 else 7 - i
        d.box(e, 40 + 380 * col, 100 + (230 if i > 3 else 0), 300, 110, s, c, 16)
        if i:
            a = pos[i - 1][0]
            d.arrow(a, *(("right", e, "left") if i < 4 else ("bottom", e, "top", "yes") if i == 4 else ("left", e, "right")))
    d.note(40, 480, "If a check fails, nothing is switched. If the relay drivers answer wrong three times in a row, all outputs go off\nuntil a new test is OK. "
           "The board knows that a relay was told to switch, not that it did: look at the current.")
    d.save()


# ---- Power Switch 32 ----

def overview_pwr32():
    d = Diagram(PWR32, "system-overview", "Power Switch 32: system overview")
    d.zone("z-m", 40, 80, 1150, 640, "230 V side", ZONE_RED)
    for i, q in enumerate("ABCD"):
        y = 140 + 145 * i
        for e, x, w, s, c in (("br", 70, 200, "Supply %s, 230 V\nown 16 A breaker" % q, RED), ("j", 350, 200, "J%d: input %s\ncurrent sensor T%d" % (7 + i, q, i + 1), GRAY),
                              ("k", 630, 220, "Outputs %d to %d\nrelay, then fuse\n3.15 A for each" % (8 * i + 1, 8 * i + 8), ORANGE), ("o", 930, 220, "J%d to J%d\nL switched,\nN always on" % (11 + 4 * i, 14 + 4 * i), GRAY)):
            d.box(e + q, x, y, w, 100, s, c, 16)
        for a, b in (("br", "j"), ("j", "k"), ("k", "o")):
            d.arrow(a + q, "right", b + q, "left")
    d.box("dev", 1300, 140, 220, 535, "Your devices\n\nnetwork equipment,\nup to 300 W each", GRAY, 16)
    for i, q in enumerate("ABCD"):
        d.arrow("o" + q, "right", "dev", "left", a_at=190 + 145 * i, b_at=190 + 145 * i)
    d.zone("z-c", 320, 800, 870, 330, "Control side, at least 8 mm from 230 V (5 mm at the sensors)", ZONE_BLUE)
    d.box("j1", 350, 860, 200, 100, "J1: I2C\nfor both circuits", GRAY, 16)
    d.box("j3", 350, 1000, 200, 100, "J3: 24 V\nfor both circuits", GRAY, 16)
    d.box("c1", 760, 860, 390, 100, "Circuit 1: switches outputs 1 to 16\naddress 0x34", YELLOW, 16)
    d.box("c2", 760, 1000, 390, 100, "Circuit 2: switches outputs 17 to 32\naddress 0x35", YELLOW, 16)
    d.box("join", 600, 860, 110, 240, "Joined\non the\nboard", GRAY, 16)
    d.arrow("j1", "right", "join", "left", a_at=910, b_at=910, both=True)
    d.arrow("j3", "right", "join", "left", a_at=1050, b_at=1050)
    d.arrow("join", "right", "c1", "left", a_at=910, b_at=910, both=True)
    d.arrow("join", "right", "c2", "left", a_at=1050, b_at=1050, both=True)
    d.box("cs", 70, 860, 200, 100, "Console server\nits J20 or J21", GREEN, 16)
    d.box("psu", 70, 1000, 200, 100, "24 V DC, 0.4 A\n(SELV or PELV)", RED, 16)
    d.arrow("cs", "right", "j1", "left", both=True)
    d.arrow("psu", "right", "j3", "left")
    d.save()


# ---- the software on the Pi ----

def pi_software():
    d = Diagram(PI, "pi-software", "The software on the Raspberry Pi")
    d.zone("z-u", 40, 80, 290, 640, "Users")
    for e, y, s in (("br", 140, "Browser"), ("ssh", 260, "SSH client"), ("adm", 430, "Admin shell"), ("nms", 600, "SNMP manager,\nLLDP switch")):
        d.box(e, 70, y, 230, 80, s, VIOLET, 16)
    d.zone("z-p", 480, 80, 1010, 760, "Raspberry Pi", ZONE_GREEN)
    d.box("web", 510, 140, 330, 200, "console-web\nuser consoleweb\n\nweb page: 443 (80 goes there)\nSSH: 3001 to 3048", GREEN, 16)
    d.arrow("br", "right", "web", "left", "HTTPS", a_at=180, b_at=180, both=True)
    d.arrow("ssh", "right", "web", "left", "SSH", a_at=300, b_at=300, both=True)
    d.box("con", 510, 420, 330, 100, "conserver\nowns the ports, only 127.0.0.1", GREEN, 16)
    d.arrow("adm", "right", "con", "left", "console", a_at=470, b_at=470, both=True)
    d.arrow("web", "bottom", "con", "top", "one console client\nper session", a_at=580, b_at=580, both=True)
    d.box("log", 510, 565, 330, 50, "Port logs in /var/log/conserver", GRAY, 16)
    d.arrow("con", "bottom", "log", "top", a_at=790, b_at=790)
    d.box("hlp", 1100, 430, 350, 80, "console-web-helper\nroot, checks everything again", RED, 16)
    d.arrow("web", "right", "hlp", "top", "settings, through sudo", via=[(1275, 200)], a_at=200, lseg=0)
    d.box("tools", 1100, 270, 130, 80, "hk-status,\npower-switch", CYAN, 14)
    d.arrow("web", "right", "tools", "left", a_at=310, b_at=310)
    d.box("sys", 1100, 600, 350, 80, "snmpd, lldpd, NetworkManager,\ntimesyncd, lego", GRAY, 16)
    d.arrow("hlp", "bottom", "sys", "top", "writes their settings", a_at=1200, b_at=1200)
    d.arrow("hlp", "left", "con", "right", "port settings", a_at=450, b_at=450)
    d.arrow("nms", "right", "sys", "left", a_at=640, b_at=640, both=True)
    d.zone("z-b", 1650, 80, 300, 760, "Boards", ZONE_BLUE)
    d.box("i2c", 1680, 230, 240, 120, "ATtiny chips\n0x30 to 0x32: console\n0x34 to 0x37: power", YELLOW, 16)
    d.arrow("tools", "right", "i2c", "left", "I2C", a_at=310, b_at=310, both=True, lpos=0.8)
    d.box("tty", 1680, 720, 240, 90, "Serial ports\n/dev/rs232/b1p01 ...", CYAN, 16)
    d.arrow("con", "right", "tty", "left", "USB", via=[(970, 500), (970, 765)], a_at=500, b_at=765, both=True, lseg=2, lpos=0.88)
    d.save()


def login():
    d = Diagram(PI, "login", "Logging in: web page and SSH use the same rules")
    d.steps(40, 90, 420, [
        ("in", "User name and password,\nfrom the web page or an SSH client", 80, VIOLET), ("thr", "Too many wrong tries?\n(in 15 minutes: 5 for the\nname, 20 from the address)", 180, YELLOW, "no"),
        ("loc", "A local user?", 130, YELLOW, "yes"), ("pw", "Password correct\nand user enabled?", 150, YELLOW, "yes"), ("ok", "Logged in with a role:\nViewer, Operator or Admin", 80, GREEN)])
    x = 660
    d.side("thr", "blk", x, 420, 90, "Refused before the password is looked at.\nA correct password does not help either.", RED, "yes")
    d.side("loc", "dir", x, 420, 110, "Ask the directory (LDAP), if it is set up.\nThe role comes from the group.\nIn no group: refused.", BLUE, "no")
    d.side("pw", "bad", x, 420, 70, "Refused, and counted", RED, "no")
    d.arrow("dir", "right", "ok", "right", "accepted", via=[(1160, sum(d.shapes["loc"][1::2]) / 2), (1160, sum(d.shapes["ok"][1::2]) / 2)], lseg=1)
    d.arrow("dir", "bottom", "bad", "top", "refused")
    d.note(40, 1000, "Web: the login ends after 8 hours without activity, and after 24 hours in any case. The user and the role are looked up again\n"
           "for every page, and every 10 seconds in an open console. A restart of the program logs everyone out.\n"
           "SSH only: a local user can also log in with an SSH key. Then the client must prove that it has the private key.")
    d.save()


def ansible():
    d = Diagram(PI, "ansible", "Set up console servers with Ansible")
    d.zone("z-pc", 40, 80, 420, 500, "Your PC", ZONE_BLUE)
    d.box("f", 70, 140, 360, 170, "Your files\n\ninventory, users, SSH keys,\nports, settings, vault", VIOLET, 16)
    d.box("r", 70, 390, 360, 150, "This repository\n\nplaybook and role,\nsoftware for the Pi", BLUE, 16)
    d.zone("z-pi", 720, 80, 900, 500, "Each console server (Raspberry Pi)", ZONE_GREEN)
    d.box("a", 750, 140, 380, 170, "console-web-admin apply\n\nchecks all values first,\nthen changes only what differs", GREEN, 16)
    d.box("s", 750, 390, 380, 150, "setup.sh\n\nonly when the software\nis not the same", GREEN, 16)
    d.box("u", 1290, 140, 300, 170, "Users, SSH keys, ports,\nSNMP, LDAP, LLDP, time", YELLOW, 16)
    d.box("w", 1290, 390, 300, 150, "Web page, SSH,\nconserver", YELLOW, 16)
    d.arrow("f", "right", "a", "left", "settings, over SSH")
    d.arrow("r", "right", "s", "left", "software, over SSH")
    d.arrow("a", "right", "u", "left")
    d.arrow("s", "right", "w", "left")
    d.note(40, 620, "With --check nothing is changed: you only see what would be. The firmware of the boards is never touched.")
    d.save()


def librenms():
    d = Diagram(PI, "librenms", "Console servers in LibreNMS")
    d.zone("z-pi", 40, 80, 1000, 500, "Console server (Raspberry Pi)", ZONE_GREEN)
    d.box("b", 70, 140, 380, 170, "Boards, console ports,\nPower Switch 16, Pi\n\nvoltages, supplies, states", YELLOW, 16)
    d.box("c", 640, 140, 370, 170, "console-snmp\n\nreads everything\nonce a minute", GREEN, 16)
    d.box("s", 640, 390, 370, 150, "snmpd\n\nanswers, read only", GREEN, 16)
    d.box("l", 70, 390, 380, 150, "lldpd\n\nswitch and port", GRAY, 16)
    d.zone("z-nms", 1300, 80, 420, 500, "LibreNMS", ZONE_BLUE)
    d.box("a", 1330, 140, 360, 170, "Alert rules\n\nmade by alert_rules.py", VIOLET, 16)
    d.box("n", 1330, 390, 360, 150, "Sensors, graphs, inventory\n\nwith the files in librenms/", BLUE, 16)
    d.arrow("b", "right", "c", "left", "I2C, USB")
    d.arrow("c", "bottom", "s", "top")
    d.arrow("l", "right", "s", "left", "neighbour")
    d.arrow("n", "left", "s", "right", "asks every 5 min")
    d.arrow("n", "top", "a", "bottom")
    d.note(40, 620, "The console server sends nothing by itself: LibreNMS asks. An alert can come up to about 6 minutes after the fault.")
    d.save()


def test_layers():
    d = Diagram(PI, "test-layers", "How it is tested")
    d.zone("z-pc", 40, 80, 1240, 330, "On a PC: no board needed", ZONE_GREEN)
    for i, (e, s) in enumerate((("w", "Pi software\n997 tests: login, roles,\nsettings, SSH, port names,\nSNMP, LibreNMS, Ansible"), ("f", "Firmware logic\nabout 71,500 checks for the\nconsole servers, 205,000\nfor Power Switch 16"),
                                ("k", "Boards in KiCad\nrules and clearances,\nnetlist against the design,\n230 V distances measured"), ("o", "Order files\ncompared with the board\nbefore they are written"))):
        d.box(e, 70 + 300 * i, 150, 270, 160, s, GREEN, 16)
    d.note(70, 345, "Last run: see the table in the testing guide. All passed.")
    d.zone("z-hw", 40, 460, 1240, 300, "On real hardware", ZONE_ORANGE)
    d.box("b", 70, 530, 570, 150, "Console Server 16, Rev B: one board running\nwith a Raspberry Pi 4", GREEN, 16)
    d.box("n", 670, 530, 570, 150, "Not built yet, so not tested:\nConsole Server 16 Rev C1 and Rev D,\nConsole Server 48 and 32,\nPower Switch 16 and 32", RED, 16)
    d.note(70, 705, "The build guides say what to measure on the first board, one section at a time.")
    d.save()


ALL = [products, pi_software, login, ansible, librenms, test_layers, overview16, path16, power16, firmware16, board_number,
       overview48, path48, power48, firmware48, overview_pwr, output_path, turn_on, power_cut, command,
       overview_pwr32, console32]
if __name__ == "__main__":
    for f in ALL:
        f()
    sys.exit("%d layout warnings" % Diagram.warnings if Diagram.warnings else 0)
