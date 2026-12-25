"""
Console Server bring-up: RJ45 loopback test for the FT4232H ports.

Loopback plug: RJ45 pin 3 (RXD) to pin 6 (TXD).

Finds every FTDI COM port (VID 0403), sends a unique tag on each one at the
same time, then reads them all back. For each port it reports:
  LOOP OK     - it received its own tag (loopback plug is in this port)
  no echo     - nothing came back (no plug, or a broken port)
  CROSS <-    - it received ANOTHER port's tag (TX/RX wired to the wrong jack)
  garbage     - bytes came back but no valid tag (baud/level/noise problem)

Usage (Windows, needs Python 3 and pyserial: py -m pip install pyserial):
  py loopback_test.py            one pass over all FTDI ports
  py loopback_test.py --watch    repeat every second; move the plug around
  py loopback_test.py --baud 115200
  py loopback_test.py --ports COM5 COM6
"""

import argparse
import sys
import time

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    sys.exit("pyserial is missing. Install it with:  py -m pip install pyserial")

FTDI_VID = 0x0403


def ftdi_names_from_registry():
    """COM port -> full FTDI serial incl. channel (e.g. HUB1-P1A). pyserial cuts serials at '-'."""
    names = {}
    try:
        import winreg
    except ImportError:
        return names
    base = r"SYSTEM\CurrentControlSet\Enum\FTDIBUS"
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base)
    except OSError:
        return names
    i = 0
    while True:
        try:
            dev = winreg.EnumKey(root, i)  # VID_0403+PID_6011+HUB1-P1A
        except OSError:
            break
        i += 1
        serial_ch = dev.split("+", 2)[-1]
        try:
            k = winreg.OpenKey(root, dev + r"\0000\Device Parameters")
            port, _ = winreg.QueryValueEx(k, "PortName")
            names[port.upper()] = serial_ch
        except OSError:
            pass
    return names


def find_ports(only=None):
    ports = []
    reg = ftdi_names_from_registry()
    for p in list_ports.comports():
        if only:
            if p.device.upper() not in only:
                continue
        elif p.vid != FTDI_VID:
            continue
        if p.device.upper() in reg:
            p.serial_number = reg[p.device.upper()]
        ports.append(p)

    def sort_key(p):
        # FT4232H serials end in A/B/C/D per channel: sort by chip, then channel
        return (p.serial_number or "", p.device)

    return sorted(ports, key=sort_key)


def run_pass(ports, baud, timeout):
    handles = {}
    results = {}
    for p in ports:
        try:
            s = serial.Serial(p.device, baud, timeout=0, write_timeout=1)
            s.reset_input_buffer()
            handles[p.device] = s
        except serial.SerialException as e:
            results[p.device] = f"OPEN FAILED ({e.__class__.__name__}: in use?)"

    tags = {dev: f"<{dev}#{int(time.time() * 1000) % 100000}>".encode() for dev in handles}

    for dev, s in handles.items():
        try:
            s.write(tags[dev])
        except serial.SerialException as e:
            results[dev] = f"WRITE FAILED ({e})"

    time.sleep(timeout)

    for dev, s in handles.items():
        if dev in results:
            s.close()
            continue
        data = s.read(4096)
        s.close()
        if not data:
            results[dev] = "no echo"
        elif tags[dev] in data:
            results[dev] = "LOOP OK"
        else:
            others = [d for d, t in tags.items() if d != dev and t in data]
            if others:
                results[dev] = f"CROSS <- receives {', '.join(others)}'s TX  (wiring swap!)"
            else:
                results[dev] = f"garbage ({len(data)} bytes: {data[:24]!r})"
    return results


def print_table(ports, results):
    print(f"{'COM':<8}{'Serial/ch':<14}{'Description':<28}Result")
    print("-" * 78)
    for p in ports:
        r = results.get(p.device, "?")
        mark = ">>" if r == "LOOP OK" else "  "
        print(f"{p.device:<8}{(p.serial_number or '-'):<14}{(p.description or '')[:26]:<28}{mark} {r}")
    ok = [p.device for p in ports if results.get(p.device) == "LOOP OK"]
    print(f"\n{len(ports)} FTDI ports found, loopback seen on: {', '.join(ok) if ok else 'none'}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--baud", type=int, default=9600)
    ap.add_argument("--timeout", type=float, default=0.3, help="seconds to wait for echoes")
    ap.add_argument("--watch", action="store_true", help="repeat every second (Ctrl+C to stop)")
    ap.add_argument("--ports", nargs="+", help="test only these COM ports (any VID)")
    args = ap.parse_args()

    only = {x.upper() for x in args.ports} if args.ports else None
    ports = find_ports(only)
    if not ports:
        sys.exit("No FTDI COM ports found. Is the board plugged in and the FTDI VCP driver installed?")

    try:
        while True:
            results = run_pass(ports, args.baud, args.timeout)
            if args.watch:
                print("\033[2J\033[H", end="")  # clear screen
                print(time.strftime("%H:%M:%S"), f"@ {args.baud} baud  (Ctrl+C to stop)\n")
            print_table(ports, results)
            if not args.watch:
                break
            time.sleep(1)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
