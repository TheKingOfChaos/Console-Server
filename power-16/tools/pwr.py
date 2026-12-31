#!/usr/bin/env python3
"""Power Switch 16 and Power Switch 32 from the Raspberry Pi.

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

A Power Switch 32 is one board with outputs 1 to 32. It uses two addresses, so it is board 1 (0x34 and 0x35) or
board 3 (0x36 and 0x37). Its outputs 17 to 32 are at the second address. Settings and blink go to both.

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
PAIRS = (0x34, 0x36)                 # first address of a Power Switch 32
SECOND = {'LIMIT_A': 'LIMIT_C', 'LIMIT_B': 'LIMIT_D'}   # inputs A and B of the second address are C and D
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
        raise OSError(f'{addr:#x} is not a power board')
    return r


def decode(r, addr):
    u = lambda i: r[i] | r[i + 1] << 8
    outs = lambda m: [k + 1 for k in range(16) if m >> k & 1]
    return {'board': r[2] + 1, 'model': 32 if r[0x1E] == 32 else 16, 'addr': f'{addr:#x}', 'fw': r[1], 'status': [s for i, s in enumerate(STATUS) if r[3] >> i & 1],
            'wanted': outs(u(4)), 'on': outs(u(6)), 'cycling': outs(u(8)), 'input_a_ma': u(0x0A), 'input_b_ma': u(0x0C), 'v24_mv': u(0x0E),
            'uptime_s': u(0x10) | u(0x12) << 16, 'commands': r[0x14], 'last_result': r[0x15], 'reset_cause': r[0x16], 'driver_errors': r[0x17],
            'delay_s': r[0x18] / 10, 'restore': RESTORE[r[0x19]] if r[0x19] < 3 else None, 'boot_s': r[0x1A], 'limit_a': r[0x1B] / 10, 'vdd_mv': u(0x1C),
            'rise_ma': [None if v == 0xFF else v * 10 for v in r[0x20:0x30]], 'uid': bytes(r[0x30:0x3A]).hex()}


def merge(first, lo, hi):
    """The two halves of a Power Switch 32 as one board. One of them is None when it does not answer: its outputs are in "missing"."""
    half = [d for d in (lo, hi) if d]
    outs = lambda key: (lo[key] if lo else []) + [n + 16 for n in (hi[key] if hi else [])]
    same = ('delay_s', 'restore', 'boot_s', 'limit_a')
    return {'board': first - 0x33, 'model': 32, 'addr': f'{first:#x}', 'fw': half[0]['fw'],
            'status': list(dict.fromkeys((lo['status'] if lo else []) + [SECOND.get(s, s) for s in (hi['status'] if hi else [])])),
            'wanted': outs('wanted'), 'on': outs('on'), 'cycling': outs('cycling'),
            'input_a_ma': lo and lo['input_a_ma'], 'input_b_ma': lo and lo['input_b_ma'], 'input_c_ma': hi and hi['input_a_ma'], 'input_d_ma': hi and hi['input_b_ma'],
            'v24_mv': min(d['v24_mv'] for d in half), 'uptime_s': min(d['uptime_s'] for d in half), **{k: half[0][k] for k in same},
            'rise_ma': (lo['rise_ma'] if lo else [None] * 16) + (hi['rise_ma'] if hi else [None] * 16),
            'missing': ([] if lo else list(range(1, 17))) + ([] if hi else list(range(17, 33))),
            'differs': [k for k in same if half[0][k] != half[-1][k]], 'halves': half}


def look(addr):
    try:
        return decode(read(addr), addr)
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return None


def pair(first):
    """What is at these two addresses: a list with one Power Switch 32, or with up to two Power Switch 16."""
    lo, hi = look(first), look(first + 1)
    if any(d and d['model'] == 32 for d in (lo, hi)):
        return [merge(first, lo, hi)]
    return [d for d in (lo, hi) if d]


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
    big = d['model'] == 32
    second = f" and {int(d['addr'], 16) + 1:#x}" if big else ''
    print(f"board {d['board']}{' (Power Switch 32)' if big else ''} at {d['addr']}{second}, firmware {d['fw']:#04x}, up {d['uptime_s']} s, 24 V supply {d['v24_mv'] / 1000:.1f} V"
          + (', ' + ', '.join(d['status']) if d['status'] else ''))
    amps = '   '.join(f"input {c} " + ('no answer' if d[f'input_{c.lower()}_ma'] is None else f"{d[f'input_{c.lower()}_ma'] / 1000:.2f} A") for c in ('ABCD' if big else 'AB'))
    if d.get('missing'):
        print(f"  OUTPUTS {d['missing'][0]} TO {d['missing'][-1]} DO NOT ANSWER. They may still be on.")
    if d.get('differs'):
        print('  the two halves have different settings: ' + ', '.join(d['differs']) + '. Shown: outputs 1 to 16. Set them again.')
    print(f"  {amps}   delay {d['delay_s']} s, after a power cut: {d['restore']}, limit {d['limit_a']} A")
    for k in range(1, d['model'] + 1):
        s = 'no answer' if k in d.get('missing', ()) else 'ON' if k in d['on'] else 'power cycle' if k in d['cycling'] else 'waiting' if k in d['wanted'] else 'off'
        rise = d['rise_ma'][k - 1]
        print(f'  {k:2}  {s:12}' + (f'added {rise / 1000:.2f} A when it came on' if s == 'ON' and rise is not None else ''))


def outputs(words, n=16):
    if words == ['all']:
        return (1 << n) - 1
    m = 0
    for w in words:
        if not w.isdigit() or not 1 <= int(w) <= n:
            raise SystemExit(f'not an output: {w} (1 to {n})')
        m |= 1 << int(w) - 1
    if not m:
        raise SystemExit('which outputs?')
    return m


def parse(a, addr, n=16, half=0):
    """The command for this address. None: it has none of the outputs (only on a Power Switch 32, where half is 0 or 1)."""
    op, rest = a[0], a[1:]

    def here(words):
        return outputs(words, n) >> 16 * half & 0xFFFF
    if op in ('on', 'off'):
        m = here(rest)
        return frame(addr, op, m) if m else None
    if op == 'cycle':
        s = int(rest[1]) if len(rest) > 1 else 10
        if not 2 <= s <= 255:
            raise SystemExit('2 to 255 seconds')
        m = here(rest[:1])
        return frame(addr, op, m, s) if m else None
    if op == 'blink':
        return frame(addr, op, 0, 20)
    if op == 'set' and len(rest) == 2 and rest[0] in SETTINGS:
        i, k = SETTINGS[rest[0]]
        v = RESTORE.index(rest[1]) if rest[0] == 'restore' and rest[1] in RESTORE else round(float(rest[1]) * k)
        if not 0 <= v <= 255:
            raise SystemExit('value out of range')
        return frame(addr, op, i | v << 8)
    raise SystemExit(__doc__)


def command(a, board):
    """Do it on this board, and return the result as text: ok, or what went wrong."""
    addr = 0x33 + board
    first = addr - (board - 1) % 2
    here = pair(first)
    if not here:
        raise OSError(f'board {board} does not answer')
    if here[0]['model'] != 32:
        return send(addr, parse(a, addr))
    if addr != first:
        raise SystemExit(f'board {board} is outputs 17 to 32 of the Power Switch 32 that is board {board - 1}: use -b {board - 1}')
    res = []
    for half, f in enumerate([parse(a, first + h, 32, h) for h in (0, 1)]):
        if f:
            try:
                res.append((half, send(first + half, f)))
            except (OSError, ValueError, subprocess.TimeoutExpired):      # the other half must still get its command
                res.append((half, 'no answer'))
    if all(r == 'ok' for _, r in res):
        return 'ok'
    return '; '.join(f'outputs {16 * h + 1} to {16 * h + 16}: {r}' for h, r in res)


def main(a):
    js = '--json' in a
    a = [x for x in a if x != '--json']
    board = None
    if '-b' in a:
        i = a.index('-b')
        board = int(a[i + 1]) if i + 1 < len(a) and a[i + 1] in ('1', '2', '3', '4') else sys.exit('-b 1, 2, 3 or 4')
        del a[i:i + 2]
    if a:
        res = command(a, board or 1)
        print(res)
        return res != 'ok'
    found = []
    for first in PAIRS:
        if not board or board - 1 in (first - 0x34, first - 0x33):
            here = pair(first)
            found += [d for d in here if not board or d['board'] == board or d['model'] == 32]
    if js:
        print(json.dumps(found))
    else:
        for d in found:
            show(d)
    if not found:
        print(f'board {board} does not answer' if board else 'no power board answers on I2C bus 1', file=sys.stderr)
    return not found


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        sys.exit(f'error: {e}')
