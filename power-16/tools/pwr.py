#!/usr/bin/env python3
"""Power Switch 16 from the Raspberry Pi.

On a console server it is installed as power-switch, and the web interface has a Power page.

  pwr.py                         status of every board that answers (0x34-0x37)
  pwr.py on 3 7 12               turn outputs on, one by one
  pwr.py off 3        /  off all
  pwr.py cycle 5 [seconds]       off, wait (default 10 s), on again
  pwr.py set delay 1.0           seconds between two outputs (0.2 to 10)
  pwr.py set restore last|off|all    what to do after a power cut
  pwr.py set boot 5              seconds to wait after power-up (0 to 255)
  pwr.py set limit 14.0          A: at or above this nothing more is turned on at that input (1 to 14.5)
  pwr.py blink                   flash the LED of the board
  -b 2                           for board 2 (0x35), 3 or 4; default is board 1
  --json                         status as JSON

Uses only i2ctransfer from i2c-tools. Registers: firmware/README.md.
"""
import fcntl
import json
import subprocess
import sys
import time

BUS = '/dev/i2c-1'
OPS = {'on': 1, 'off': 2, 'cycle': 3, 'set': 4, 'blink': 5}
SETTINGS = {'delay': (0, 10), 'restore': (1, 1), 'boot': (2, 1), 'limit': (3, 10)}
RESTORE = ('off', 'last', 'all')
STATUS = ('V24_LOW', 'DRIVER_FAULT', 'LIMIT_A', 'LIMIT_B', 'WAITING', 'NO_SAVED_STATE')
RESULT = {1: 'ok', 2: 'check value wrong', 3: 'not accepted'}


def crc8(data):
    c = 0
    for v in data:
        c ^= v
        for _ in range(8):
            c = ((c << 1) ^ 0x07 if c & 0x80 else c << 1) & 0xFF
    return c


def frame(addr, op, mask=0, arg=0):
    f = [OPS[op], mask & 0xFF, mask >> 8, arg]
    return f + [crc8([addr] + f)]


def transfer(*args):
    r = subprocess.run(['i2ctransfer', '-y', '1', *map(str, args)], capture_output=True, text=True, timeout=5)
    if r.returncode:
        raise OSError(r.stderr.strip() or 'no answer')
    return [int(x, 16) for x in r.stdout.split()]


def read(addr):
    r = transfer(f'w1@{addr:#x}', '0x00', 'r58')
    if r[0] != 0xC6:
        raise OSError(f'{addr:#x} is not a Power Switch 16')
    return r


def decode(r, addr):
    u = lambda i: r[i] | r[i + 1] << 8
    outs = lambda m: [k + 1 for k in range(16) if m >> k & 1]
    return {'board': r[2] + 1, 'addr': f'{addr:#x}', 'fw': r[1], 'status': [s for i, s in enumerate(STATUS) if r[3] >> i & 1],
            'wanted': outs(u(4)), 'on': outs(u(6)), 'cycling': outs(u(8)), 'input_a_ma': u(0x0A), 'input_b_ma': u(0x0C), 'v24_mv': u(0x0E),
            'uptime_s': u(0x10) | u(0x12) << 16, 'commands': r[0x14], 'last_result': r[0x15], 'reset_cause': r[0x16], 'driver_errors': r[0x17],
            'delay_s': r[0x18] / 10, 'restore': RESTORE[r[0x19]] if r[0x19] < 3 else None, 'boot_s': r[0x1A], 'limit_a': r[0x1B] / 10, 'vdd_mv': u(0x1C),
            'rise_ma': [None if v == 0xFF else v * 10 for v in r[0x20:0x30]], 'uid': bytes(r[0x30:0x3A]).hex()}


def send(addr, f):
    """Send, then make sure that this board took it. A command that got lost is sent again; doing it twice does no harm.
    One sender at a time, also between this command line and the web page: the lock goes when the file is closed."""
    with open(BUS) as bus:
        fcntl.flock(bus, fcntl.LOCK_EX)
        return send_locked(addr, f)


def send_locked(addr, f):
    for _ in range(3):
        n = read(addr)[0x14]
        try:
            transfer(f'w6@{addr:#x}', '0x40', *(f'{v:#04x}' for v in f))
        except OSError:
            pass
        time.sleep(.05)
        r = read(addr)
        if r[0x14] != n and r[0x15] != 2:
            return RESULT.get(r[0x15], '?')
    return 'the board did not take the command'


def show(d):
    print(f"board {d['board']} at {d['addr']}, firmware {d['fw']:#04x}, up {d['uptime_s']} s, 24 V supply {d['v24_mv'] / 1000:.1f} V"
          + (', ' + ', '.join(d['status']) if d['status'] else ''))
    print(f"  input A {d['input_a_ma'] / 1000:.2f} A   input B {d['input_b_ma'] / 1000:.2f} A   delay {d['delay_s']} s, after a power cut: {d['restore']}, limit {d['limit_a']} A")
    for k in range(1, 17):
        s = 'ON' if k in d['on'] else 'power cycle' if k in d['cycling'] else 'waiting' if k in d['wanted'] else 'off'
        rise = d['rise_ma'][k - 1]
        print(f'  {k:2}  {s:12}' + (f'added {rise / 1000:.2f} A when it came on' if s == 'ON' and rise is not None else ''))


def outputs(words):
    if words == ['all']:
        return 0xFFFF
    m = 0
    for w in words:
        if not w.isdigit() or not 1 <= int(w) <= 16:
            raise SystemExit(f'not an output: {w} (1 to 16)')
        m |= 1 << int(w) - 1
    if not m:
        raise SystemExit('which outputs?')
    return m


def parse(a, addr):
    op, rest = a[0], a[1:]
    if op in ('on', 'off'):
        return frame(addr, op, outputs(rest))
    if op == 'cycle':
        s = int(rest[1]) if len(rest) > 1 else 10
        if not 2 <= s <= 255:
            raise SystemExit('2 to 255 seconds')
        return frame(addr, op, outputs(rest[:1]), s)
    if op == 'blink':
        return frame(addr, op, 0, 20)
    if op == 'set' and len(rest) == 2 and rest[0] in SETTINGS:
        i, k = SETTINGS[rest[0]]
        v = RESTORE.index(rest[1]) if rest[0] == 'restore' and rest[1] in RESTORE else round(float(rest[1]) * k)
        if not 0 <= v <= 255:
            raise SystemExit('value out of range')
        return frame(addr, op, i | v << 8)
    raise SystemExit(__doc__)


def main(a):
    js = '--json' in a
    a = [x for x in a if x != '--json']
    board = None
    if '-b' in a:
        i = a.index('-b')
        board = int(a[i + 1]) if i + 1 < len(a) and a[i + 1] in ('1', '2', '3', '4') else sys.exit('-b 1, 2, 3 or 4')
        del a[i:i + 2]
    if a:
        addr = 0x33 + (board or 1)
        res = send(addr, parse(a, addr))
        print(res)
        return res != 'ok'
    found = []
    for addr in ([0x33 + board] if board else range(0x34, 0x38)):
        try:
            found.append(decode(read(addr), addr))
        except OSError as e:
            if board:
                print(e, file=sys.stderr)
    if js:
        print(json.dumps(found))
    else:
        for d in found:
            show(d)
    if not found:
        print('no Power Switch 16 answers on I2C bus 1', file=sys.stderr)
    return not found


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        sys.exit(f'error: {e}')
