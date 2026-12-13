"""Stand-in for the conserver `console` client in pty bridge tests (Linux only).

Usage: fake_console.py <mode> <port>
  down     print the conserver "console is down" line, then keep running
  echo     print our pid, then echo stdin back as "got:<bytes>"
  stubborn print our pid, ignore SIGTERM and sleep (needs SIGKILL)
  winch    open /dev/tty (needs a controlling tty), print "ctty=ok", then print
           "size=<rows>x<cols>" from stdin on every SIGWINCH
"""
import fcntl
import os
import signal
import struct
import sys
import termios
import time


def main(argv):
    mode, port = argv[1], argv[2]
    out = sys.stdout
    if mode == "stubborn":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    out.write(f"pid={os.getpid()}\r\n")
    if mode == "winch":
        def on_winch(*_):
            rows, cols = struct.unpack("HHHH", fcntl.ioctl(0, termios.TIOCGWINSZ, b"\0" * 8))[:2]
            os.write(1, f"size={rows}x{cols}\r\n".encode())
        signal.signal(signal.SIGWINCH, on_winch)
        os.close(os.open("/dev/tty", os.O_RDWR))
        out.write("ctty=ok\r\n")
    if mode == "down":
        out.write(f"[`{port}' -- console is down]\r\n")
    out.flush()
    if mode == "echo":
        while True:
            data = os.read(0, 1024)
            if not data:
                return 0
            os.write(1, b"got:" + data + b"\r\n")
    while True:
        time.sleep(60)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
