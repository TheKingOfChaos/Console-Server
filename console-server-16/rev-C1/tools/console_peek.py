"""
Peek at a device's console: open the port, send only Enter (CR) a few times,
and print whatever comes back. Sends no other commands.

  py console_peek.py COM49                 tries 9600 then 115200
  py console_peek.py COM49 --baud 9600
"""
import argparse
import time

import serial


def peek(port, baud, wait):
    with serial.Serial(port, baud, timeout=0) as s:
        s.reset_input_buffer()
        out = b""
        for _ in range(3):
            s.write(b"\r")
            time.sleep(0.4)
            out += s.read(4096)
        end = time.time() + wait
        while time.time() < end:
            out += s.read(4096)
            time.sleep(0.1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port")
    ap.add_argument("--baud", type=int, nargs="*", default=[9600, 115200])
    ap.add_argument("--wait", type=float, default=2.0)
    a = ap.parse_args()
    for b in a.baud:
        data = peek(a.port, b, a.wait)
        printable = sum(32 <= c < 127 or c in (9, 10, 13) for c in data)
        print(f"=== {a.port} @ {b} 8N1: {len(data)} bytes ({printable} printable)")
        print(data.decode("ascii", errors="replace") if data else "(nothing)")
        if data and printable / len(data) > 0.9:
            break


if __name__ == "__main__":
    main()
