"""Read the housekeeping MCU (ATtiny3216) registers over I2C from the Raspberry Pi.

  python3 tools/hk_status.py            # board 1 (0x30)
  python3 tools/hk_status.py 0x31       # board 2
  python3 tools/hk_status.py 0x30 reset # reset the hub and all FT4232H on that board

Uses only i2ctransfer from i2c-tools (no Python packages). Register map: firmware/housekeeping/main.c.
"""
import subprocess
import sys

ST = ['V24_LOW', 'V24_HIGH', 'V5_BAD', 'V33_BAD', 'INA5_FAIL', 'INA33_FAIL', 'RESET_REQ', 'ALERT']
ST2 = ['INA24_FAIL', 'PWR_IMPLAUSIBLE']
CMDS = {'reset': 0x01, 'reset-hub': 0x02, 'reset-ftdi': 0x03, 'clear-alert': 0x10}


def xfer(addr, *msgs):
    out = subprocess.run(['/usr/sbin/i2ctransfer', '-y', '1', *msgs], capture_output=True, text=True)
    if out.returncode:
        sys.exit(f'no answer from 0x{addr:02x}: {out.stderr.strip()}')
    return [int(x, 16) for x in out.stdout.split()]


def main():
    addr = int(sys.argv[1], 0) if len(sys.argv) > 1 else 0x30
    if len(sys.argv) > 2:
        xfer(addr, f'w2@0x{addr:02x}', '0x18', hex(CMDS[sys.argv[2]]))
        print(f'0x{addr:02x}: sent {sys.argv[2]}')
        return
    r = xfer(addr, f'w1@0x{addr:02x}', '0x00', f'r32')
    u16 = lambda i: r[i] | r[i + 1] << 8
    s16 = lambda i: u16(i) - 0x10000 if u16(i) & 0x8000 else u16(i)
    flags = lambda v: ' '.join(n for b, n in enumerate(ST) if v >> b & 1) or '-'
    if r[0] != 0xC5:
        sys.exit(f'0x{addr:02x} answers but WHO_AM_I is 0x{r[0]:02x}, not 0xC5')
    print(f'board {r[2] + 1} at 0x{addr:02x}, firmware 0x{r[1]:02x}, up {r[16] | r[17] << 8 | r[18] << 16 | r[19] << 24} s, '
          f'reset cause 0x{r[21]:02x}, {r[20]} hub/FTDI resets')
    print(f'  +24V  {u16(6) / 1000:6.2f} V')
    print(f'  +5V   {u16(8) / 1000:6.3f} V  {s16(10):5d} mA')
    print(f'  +3.3V {u16(12) / 1000:6.3f} V  {s16(14):5d} mA')
    if r[1] >= 0x02:                                         # Rev C: U35 on the 24 V input
        if r[0x17]:
            print(f'  24V in {u16(0x1A) / 1000:6.2f} V  {s16(0x1C):5d} mA  {u16(0x1E) / 100:6.2f} W  (INA2{r[0x17]:02x})')
        else:
            print('  24V in: U35 not found (normal on Rev B)')
    print(f'  status: {flags(r[3])}   alert latch: {flags(r[4])}   alert mask: {flags(r[5])}')
    if r[1] >= 0x02:
        print('  status2: ' + (' '.join(n for b, n in enumerate(ST2) if r[0x16] >> b & 1) or '-'))


if __name__ == '__main__':
    main()
