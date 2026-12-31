"""Read the housekeeping MCU (ATtiny3216) registers over I2C from the Raspberry Pi.

  python3 pi/tools/hk_status.py            # board 1 (0x30)
  python3 pi/tools/hk_status.py 0x31       # board 2
  python3 pi/tools/hk_status.py --json     # one JSON object instead of text (for the web UI)
  python3 pi/tools/hk_status.py 0x30 reset # reset the hub and all FT4232H on that board

Board numbers (firmware 0x06+), also while two new boards share a number:

  hk-status list                        # every board, with the id of its ATtiny
  hk-status blink 3fa2                  # flash the MCU LED of that board for 20 s
  hk-status set-board 3fa2 2            # make it board 2 (or "hk-status set-board 1 2" by number)
  hk-status swap-boards 1 2
  hk-status set-board 3fa2 auto         # forget the number, use the ID straps again

On a Console Server 48 or 32 (one board, always 0x30) set-board and swap-boards do not apply.

Serial number (firmware 0x07+), the one written on the board. It can be set only once, and never changed:

  hk-status set-serial 3fa2 TKOC-D-0001     # Console Server 48 or 32: TKOC-48-0001, TKOC-32-0001

  hk-status --json list                 # these five also answer in JSON (for the web UI)

Uses only i2ctransfer from i2c-tools (no Python packages). Register map: console-server-16/firmware/housekeeping/README.md.
"""
import contextlib
import fcntl
import hashlib
import io
import json
import re
import subprocess
import sys
import time

ST = ['V24_LOW', 'V24_HIGH', 'V5_BAD', 'V33_BAD', 'INA5_FAIL', 'INA33_FAIL', 'RESET_REQ', 'ALERT']
ST2 = ['INA24_FAIL', 'PWR_IMPLAUSIBLE', 'FEED_LOST']
CMDS = {'reset': 0x01, 'reset-hub': 0x02, 'reset-ftdi': 0x03, 'reset-uart': 0x03, 'clear-alert': 0x10, 'write-hub': 0x20}
HUB = ['not checked (no power on the hub, J13?)', 'ok', 'foreign (not written by this firmware)', 'error']
HUB_CODES = ('unchecked', 'ok', 'foreign', 'error')
ADDRS = (0x30, 0x31, 0x32, 0x33)
REG_UID, REG_SERIAL, REG_MODEL, REG_SELECT = 0x26, 0x30, 0x33, 0x40
SEL_BOARD, SEL_BLINK, SEL_QUIET, SEL_SERIAL = 1, 2, 3, 0x80


class HkError(Exception):
    pass


def model(r):
    """48 or 32 on a Console Server 48 or 32, None on the 16-port boards: their registers end before REG_MODEL and read 0xFF."""
    return r[REG_MODEL] if len(r) > REG_MODEL and r[REG_MODEL] in (32, 48) else None


def level(r):
    """The 16-port firmware version with the same registers. The 48- and 32-port firmware counts from 0x01 but
    has everything of 0x07."""
    return max(r[1], 0x07) if model(r) else r[1]


def xfer(addr, *msgs):
    out = subprocess.run(['/usr/sbin/i2ctransfer', '-y', '1', *msgs], capture_output=True, text=True)
    if out.returncode:
        raise HkError(f'no answer from 0x{addr:02x}: {out.stderr.strip()}')
    return [int(x, 16) for x in out.stdout.split()]


@contextlib.contextmanager
def bus_lock():
    """One hk-status at a time: scan() silences boards for a moment, which must not look like a dead board to
    the web page or the 5-minute log. Without the device there is nothing to lock (tests)."""
    try:
        f = open('/dev/i2c-1', 'rb+', buffering=0)
    except OSError:
        yield
        return
    with f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def read_regs(addr):
    with bus_lock():
        return _read_regs(addr)


def _read_regs(addr):
    r = xfer(addr, f'w1@0x{addr:02x}', '0x00', f'r32')
    if r[0] != 0xC5:
        raise HkError(f'0x{addr:02x} answers but WHO_AM_I is 0x{r[0]:02x}, not 0xC5')
    m = xfer(addr, f'w1@0x{addr:02x}', hex(REG_MODEL), 'r1')
    if m[0] in (32, 48):                                     # Console Server 48 or 32, any firmware
        return r + xfer(addr, f'w1@0x{addr:02x}', '0x20', 'r19') + m
    if r[1] >= 0x04:                                         # fw 0x04+: 4 more registers
        r += xfer(addr, f'w1@0x{addr:02x}', '0x20',
                  'r19' if r[1] >= 0x07 else 'r16' if r[1] >= 0x06 else 'r4')
    return r


# ---- board numbers. Two boards with the same number answer together; I2C arbitration then lets one of them
# through undamaged, so its serial number can be read. SELECT frames carry that serial number and only the
# board it belongs to obeys.
def board_id(uid):
    return hashlib.sha1(bytes(uid)).hexdigest()[:4]


def select(addr, uid, action, value):
    check = value ^ 0xFF ^ (action if action & SEL_SERIAL else 0)
    frame = [REG_SELECT, *uid, action, value, check]
    xfer(addr, f'w{len(frame)}@0x{addr:02x}', *(f'0x{b:02x}' for b in frame))


def scan():
    with bus_lock():
        return _scan()


def _scan():
    """Every board on the bus: [{addr, fw, uid, id, set, hub, rev, serial}]. Boards found are kept quiet for a moment, so
    that a second one at the same address shows. Firmware before 0x06 has no serial number (uid None)."""
    found = []
    for addr in ADDRS:
        for _ in range(3 * len(ADDRS)):
            try:                                             # one transfer: all bytes from the same board
                r = xfer(addr, f'w1@0x{addr:02x}', '0x00', 'r52')
            except HkError:
                break
            if r[0] != 0xC5:
                break
            uid = r[REG_UID:REG_UID + 10] if level(r) >= 0x06 else None
            if uid and any(b['uid'] == uid for b in found):  # it was busy and is not quiet yet
                select(addr, uid, SEL_QUIET, 100)
                time.sleep(0.1)
                continue
            found.append({'addr': addr, 'fw': r[1], 'model': model(r), 'uid': uid, 'id': board_id(uid) if uid else '-',
                          'set': bool(uid and r[0x24]), 'hub': HUB_CODES[min(r[0x25], 3)] if uid else None,
                          'rev': hw_rev(r), 'serial': serial_no(r)})
            if not uid:
                break
            select(addr, uid, SEL_QUIET, 100)                # 1 s
            time.sleep(0.05)
    time.sleep(1.1)                                          # until all of them answer again
    return found


def pick(boards, name):
    """The board called name: an id from `list`, or a board number if only one board has it."""
    hits = [b for b in boards if b['id'] == name.lower()]
    if not hits and name in ('1', '2', '3', '4'):
        hits = [b for b in boards if b['addr'] == 0x2F + int(name)]
        if len(hits) > 1:
            raise HkError(f'{len(hits)} boards are board {name}: use the id ({", ".join(b["id"] for b in hits)}). '
                          'Not sure which is which? hk-status blink <id>')
    if not hits:
        raise HkError(f'no board {name}: see hk-status list')
    if len(hits) > 1:
        raise HkError(f'two boards have the id {name}: change the number of one while the other is switched off')
    if not hits[0]['uid']:
        raise HkError(f'board {name} has firmware 0x{hits[0]["fw"]:02x}: this needs 0x06 or later')
    return hits[0]


def numbered(b):
    if b['model']:
        raise HkError(f'board {b["id"]} is a Console Server {b["model"]}: it has no board number')
    return b


def set_board(b, number):
    """number 1..3, or 0 for the ID straps. Returns the address it answers on afterwards."""
    select(b['addr'], b['uid'], SEL_BOARD, number)
    time.sleep(0.4)
    new = next((x for x in scan() if x['uid'] == b['uid']), None)
    if not new or new['set'] != bool(number) or (number and new['addr'] != 0x2F + number):
        raise HkError(f'board {b["id"]} did not take the number. Try again.')
    return new['addr']


def wait_hub(addr):
    """The board checks and, if needed, rewrites the hub's memory about a second later."""
    for _ in range(10):
        time.sleep(0.5)
        try:
            r = read_regs(addr)
        except HkError:
            continue
        if r[0x25]:
            return r[0x25]
    return 0


def report_hub(addr):
    h = wait_hub(addr)
    h = min(h, 3)
    print(f'  USB hub memory: {HUB[h]}')
    if h == 2:
        print(f'  The USB port names still follow the old contents. To replace them: hk-status 0x{addr:02x} write-hub')
    return {'board': addr - 0x2F, 'hub': HUB_CODES[h]}


def cmd_list(args):
    boards = scan()
    if not boards:
        raise HkError('no board answers')
    print('board  id    address  revision  firmware  serial number  number from  USB hub memory')
    for b in boards:
        src = ('set' if b['set'] else 'straps') if b['uid'] else '-'
        print(f'{b["addr"] - 0x2F:<6} {b["id"]:<5} 0x{b["addr"]:02x}     {(str(b["model"]) + " " if b["model"] else "") + (b["rev"] or "?"):<8}  0x{b["fw"]:02x}      {b["serial"] or "-":<13}  {src:<11}  '
              + (HUB[HUB_CODES.index(b['hub'])] if b['hub'] else '-'))
    for a in sorted({b['addr'] for b in boards}):
        same = [b['id'] for b in boards if b['addr'] == a]
        if len(same) > 1:
            print(f'\n{len(same)} boards are board {a - 0x2F}. Give one another number, for example: '
                  f'hk-status set-board {same[-1]} 2')
    return [{'board': b['addr'] - 0x2F, 'addr': f'0x{b["addr"]:02x}', 'id': b['id'] if b['uid'] else None,
             'hw_rev': b['rev'], 'fw': b['fw'], 'serial_no': b['serial'], 'board_set': b['set'], 'hub': b['hub'],
             **({'model': b['model']} if b['model'] else {})} for b in boards]


def cmd_blink(args):
    b = pick(scan(), args[0])
    select(b['addr'], b['uid'], SEL_BLINK, 20)
    print(f'board {b["addr"] - 0x2F} ({b["id"]}): the MCU LED flashes fast for 20 s')
    return {'id': b['id'], 'board': b['addr'] - 0x2F}


def cmd_set_board(args):
    boards = scan()
    b = numbered(pick(boards, args[0]))
    if args[1] not in ('1', '2', '3', 'auto'):
        raise HkError('the board number is 1, 2, 3 or auto')
    n = 0 if args[1] == 'auto' else int(args[1])
    other = [x for x in boards if n and x['addr'] == 0x2F + n and x is not b]
    if other and b['addr'] != other[0]['addr']:
        raise HkError(f'there already is a board {n} ({other[0]["id"]}). To exchange them: '
                      f'hk-status swap-boards {b["id"]} {other[0]["id"]}')
    addr = set_board(b, n)
    print(f'{b["id"]} is now board {addr - 0x2F}, at 0x{addr:02x}')
    return {'boards': [{'id': b['id'], **report_hub(addr)}]}


def cmd_swap_boards(args):
    boards = scan()
    a, b = numbered(pick(boards, args[0])), numbered(pick(boards, args[1]))
    if a['addr'] == b['addr']:
        raise HkError('these two have the same number: use set-board')
    if 0x33 in (a['addr'], b['addr']):
        raise HkError('board 4 is not possible: use set-board')
    na, nb = a['addr'] - 0x2F, b['addr'] - 0x2F
    set_board(a, nb)                                         # both are nb for a moment: the ids keep them apart
    set_board(b, na)
    out = []
    for x, n in ((a, nb), (b, na)):
        print(f'{x["id"]} is now board {n}, at 0x{0x2F + n:02x}')
        out.append({'id': x['id'], **report_hub(0x2F + n)})
    return {'boards': out}


def cmd_set_serial(args):
    m = re.fullmatch(r'TKOC-([A-Z]1?|48|32)-(\d{4})', args[1], re.ASCII)
    if not m or m[2] == '0000':
        raise HkError('give the whole serial number as on the board, for example TKOC-D-0001')
    boards = scan()
    b = pick(boards, args[0])
    if b['fw'] < 0x07 and not b['model']:
        raise HkError(f'board {args[0]} has firmware 0x{b["fw"]:02x}: a serial number needs 0x07 or later')
    if b['serial']:
        raise HkError(f'board {b["id"]} already is {b["serial"]}. A serial number cannot be changed.')
    rev = str(b['model']) if b['model'] else serial_rev(b['rev'])
    if m[1] != rev:
        raise HkError(f'board {b["id"]} is a {"Console Server" if b["model"] else "Rev"} {rev}: its serial number starts with TKOC-{rev}-')
    if any(x['serial'] == args[1] for x in boards):
        raise HkError(f'another board already is {args[1]}')
    n = int(m[2])
    select(b['addr'], b['uid'], SEL_SERIAL | n >> 8, n & 0xFF)
    time.sleep(0.4)
    new = next((x for x in scan() if x['uid'] == b['uid']), None)
    if not new or new['serial'] != args[1]:
        raise HkError(f'board {b["id"]} did not take the serial number' +
                      (f': it says {new["serial"]}' if new and new['serial'] else
                       '. Does its revision mark match the board (hk-status)?'))
    print(f'{b["id"]} is now {args[1]}. This cannot be changed any more.')
    return {'id': b['id'], 'board': new['addr'] - 0x2F, 'serial_no': new['serial']}


BOARD_CMDS = {'list': (cmd_list, 0), 'blink': (cmd_blink, 1), 'set-board': (cmd_set_board, 2),
              'swap-boards': (cmd_swap_boards, 2), 'set-serial': (cmd_set_serial, 2)}


def u16(r, i):
    return r[i] | r[i + 1] << 8


def s16(r, i):
    return u16(r, i) - 0x10000 if u16(r, i) & 0x8000 else u16(r, i)


def names(v, table):
    return [n for b, n in enumerate(table) if v >> b & 1]


def hw_rev(r):
    """fw 0x03+: board revision (HW_REV, 0x19), or None when unknown. Firmware 0x03 only knows a marked
    board (USERROW); 0x05 also detects an unmarked B, C1 or D from the resistor on PA7."""
    if level(r) < 0x03 or not 0x41 <= r[0x19] <= 0x5A:
        return None
    return chr(r[0x19]) + ('1' if level(r) >= 0x05 and r[0x19] == 0x43 and r[0x21] & 0x04 else '')


def serial_rev(rev):
    """The revision as it is in a serial number. No plain Rev C was ever built: a board marked C is a C1."""
    return 'C1' if rev == 'C' else rev


def serial_no(r):
    """fw 0x07+: 'TKOC-D-0001', or None when it is not set."""
    if level(r) < 0x07 or not r[REG_SERIAL]:
        return None
    return f'TKOC-{model(r) or serial_rev(chr(r[REG_SERIAL]))}-{u16(r, REG_SERIAL + 1):04d}'


def u35_state(r):
    """fw 0x03+: 'INA237' / 'INA228' when U35 answers, 'missing' when it should but does not,
    'not fitted' when the board has no U35 (the firmware then never probes it)."""
    if r[0x17]:
        return f'INA2{r[0x17]:02x}'
    return 'missing' if r[0x16] & 0x01 else 'not fitted'


def hw_info(r):
    """fw 0x04+: (where the revision comes from, whether the mark disagrees with the hardware)."""
    return (None if model(r) else 'marked' if r[0x21] & 0x01 else 'detected' if hw_rev(r) else None), bool(r[0x21] & 0x02)


def feeds(r):
    """fw 0x04+ on Rev D: the two 24 V supplies on this board's J10; None without a feed monitor.
    Both off is normal on a board that gets its 24 V over the chain."""
    if level(r) < 0x04 or not r[0x20] & 0x80:
        return None
    return {'a': bool(r[0x20] & 0x01), 'b': bool(r[0x20] & 0x02), 'sense_mv': u16(r, 0x22)}


def decode(r, addr):
    """Register bytes (32; more from fw 0x04) -> JSON-ready dict."""
    rev_c = level(r) >= 0x02                                 # fw 0x02+: U35 on the 24 V input
    in24 = None
    if rev_c and r[0x17]:
        in24 = {'v': u16(r, 0x1A) / 1000, 'ma': s16(r, 0x1C), 'w': u16(r, 0x1E) / 100}
    d = {
        'addr': f'0x{addr:02x}',
        'board': r[2] + 1,
        'fw': r[1],
        'uptime_s': r[16] | r[17] << 8 | r[18] << 16 | r[19] << 24,
        'reset_cause': r[21],
        'resets': r[20],
        'v24': u16(r, 6) / 1000,
        'v5': u16(r, 8) / 1000,
        'i5_ma': s16(r, 10),
        'v33': u16(r, 12) / 1000,
        'i33_ma': s16(r, 14),
        'in24': in24,
        'status': names(r[3], ST),
        'alert_latch': names(r[4], ST),
        'alert_mask': names(r[5], ST),
        'status2': names(r[0x16], ST2) if rev_c else [],
    }
    if model(r):
        d['model'] = model(r)
    if level(r) >= 0x03:
        d['hw_rev'] = hw_rev(r)
        d['u35'] = u35_state(r)
    if level(r) >= 0x04:
        d['hw_rev_from'], d['hw_mismatch'] = hw_info(r)
        d['feeds'] = feeds(r)
    if level(r) >= 0x06:
        d['id'] = board_id(r[REG_UID:REG_UID + 10])
        d['board_set'] = bool(r[0x24])
        d['hub'] = HUB_CODES[min(r[0x25], 3)]
    if level(r) >= 0x07:
        d['serial_no'] = serial_no(r)
    return d


def main():
    args = sys.argv[1:]
    as_json = '--json' in args
    args = [a for a in args if a != '--json']
    if args and args[0] in BOARD_CMDS:
        fn, n = BOARD_CMDS[args[0]]
        if len(args) != n + 1:
            sys.exit(__doc__)
        try:
            with contextlib.redirect_stdout(io.StringIO()) if as_json else contextlib.nullcontext():
                result = fn(args[1:])
        except HkError as e:
            if as_json:
                print(json.dumps({'error': str(e)}))
                sys.exit(1)
            sys.exit(str(e))
        if as_json:
            print(json.dumps(result))
        return
    addr = int(args[0], 0) if args else 0x30
    if as_json:
        try:
            print(json.dumps(decode(read_regs(addr), addr)))
        except HkError as e:
            print(json.dumps({'addr': f'0x{addr:02x}', 'error': str(e)}))
            sys.exit(1)
        return
    try:
        if len(args) > 1:
            xfer(addr, f'w2@0x{addr:02x}', '0x18', hex(CMDS[args[1]]))
            print(f'0x{addr:02x}: sent {args[1]}')
            if args[1] == 'write-hub':
                time.sleep(1)
                report_hub(addr)
            return
        r = read_regs(addr)
    except HkError as e:
        sys.exit(str(e))
    flags = lambda v: ' '.join(names(v, ST)) or '-'
    print(f'board {r[2] + 1} at 0x{addr:02x}, firmware 0x{r[1]:02x}, up {r[16] | r[17] << 8 | r[18] << 16 | r[19] << 24} s, '
          f'reset cause 0x{r[21]:02x}, {r[20]} hub/{"serial chip" if model(r) else "FTDI"} resets')
    print(f'  +24V  {u16(r, 6) / 1000:6.2f} V')
    print(f'  +5V   {u16(r, 8) / 1000:6.3f} V  {s16(r, 10):5d} mA')
    print(f'  +3.3V {u16(r, 12) / 1000:6.3f} V  {s16(r, 14):5d} mA')
    if level(r) >= 0x03:
        src, wrong = hw_info(r) if level(r) >= 0x04 else (None, False)
        print(f'  hardware: {f"Console Server {model(r)}, " if model(r) else ""}Rev {hw_rev(r) or "? (USERROW not set)"}'
              + (' (detected, not marked)' if src == 'detected' else '')
              + ('' if not wrong else '  WARNING: this firmware is for another board' if model(r) else
                 '  WARNING: the mark does not match the board'))
    if level(r) >= 0x06:
        number = '' if model(r) else f'board number: {"set" if r[0x24] else "from the ID straps"} '
        print(f'  {number}(id {board_id(r[REG_UID:REG_UID + 10])})'
              f'   USB hub memory: {HUB[min(r[0x25], 3)]}')
    if level(r) >= 0x07:
        print(f'  serial number: {serial_no(r) or "not set"}')
    if feeds(r):
        f = feeds(r)
        print(f'  24V feeds: A {"on" if f["a"] else "off"}  B {"on" if f["b"] else "off"}  (sense {f["sense_mv"]} mV)')
    if level(r) >= 0x02:                                     # fw 0x02+: U35 (U49) on the 24 V input
        if r[0x17]:
            print(f'  24V in {u16(r, 0x1A) / 1000:6.2f} V  {s16(r, 0x1C):5d} mA  {u16(r, 0x1E) / 100:6.2f} W  (INA2{r[0x17]:02x})')
        elif level(r) >= 0x03 and not r[0x16] & 0x01:
            print(f'  24V in: {"U49" if model(r) else "U35"} not fitted')
        else:
            print(f'  24V in: {"U49 not found" if model(r) else "U35 not found (normal on an unmarked Rev B)"}')
    print(f'  status: {flags(r[3])}   alert latch: {flags(r[4])}   alert mask: {flags(r[5])}')
    if level(r) >= 0x02:
        print('  status2: ' + (' '.join(names(r[0x16], ST2)) or '-'))


if __name__ == '__main__':
    main()
