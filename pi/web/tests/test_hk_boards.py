"""Board numbers over a simulated I2C bus: boards sharing an address answer together, and arbitration (a low
bit wins) lets one of them through, as on the real open-drain bus."""
import subprocess
import sys

import hk_status
import pytest


class Board:
    def __init__(self, uid_last, strap=1, fw=6, hub=1, rev=0x44):
        self.uid = [9, 8, 7, 6, 5, 4, 3, 2, 1, uid_last]
        self.strap, self.fw, self.hub, self.rev = strap, fw, hub, rev
        self.number, self.quiet, self.blink, self.busy, self.ptr = 0, 0, 0, 0, 0

    @property
    def addr(self):
        return 0x2F + (self.number or self.strap)

    def reg(self, a):
        r = [0] * 0x30
        r[0], r[1], r[2], r[0x19] = 0xC5, self.fw, self.addr - 0x30, self.rev
        r[0x24], r[0x25], r[0x26:0x30] = int(bool(self.number)), self.hub, self.uid
        return r[a] if a < (0x30 if self.fw >= 6 else 0x24) else 0xFF

    def write(self, data):
        self.ptr = data[0]
        if self.fw < 6 or data[0] != 0x40 or len(data) != 14 or data[1:11] != self.uid or data[12] ^ data[13] != 0xFF:
            return
        if self.busy:                                        # the frame is lost while it writes the hub EEPROM
            self.busy -= 1
        elif data[11] == 1:
            self.number = data[12]
        elif data[11] == 2:
            self.blink = data[12]
        elif data[11] == 3:
            self.quiet = data[12] / 100


class Bus:
    def __init__(self, *boards):
        self.boards = boards

    def sleep(self, s):
        for b in self.boards:
            b.quiet = max(0, b.quiet - s)

    def run(self, cmd, **kw):
        assert cmd[:3] == ["/usr/sbin/i2ctransfer", "-y", "1"]
        n, addr = cmd[3][1:].split("@")
        here = [b for b in self.boards if b.addr == int(addr, 0) and not b.quiet]
        if not here:
            return subprocess.CompletedProcess(cmd, 1, "", "Error: Sending messages failed")
        data = [int(x, 16) for x in cmd[4:4 + int(n)]]
        assert len(data) == int(n)
        for b in here:
            b.write(data)
        out = []
        if len(cmd) > 4 + int(n):
            for i in range(int(cmd[4 + int(n)][1:])):
                low = min(b.reg(b.ptr + i) for b in here)     # the first differing bit is won by the 0
                here = [b for b in here if b.reg(b.ptr + i) == low]
                out.append(hex(low))
        return subprocess.CompletedProcess(cmd, 0, " ".join(out), "")


@pytest.fixture
def hk(monkeypatch, capsys):
    def go(bus, *args):
        monkeypatch.setattr(subprocess, "run", bus.run)
        monkeypatch.setattr(hk_status.time, "sleep", bus.sleep)
        monkeypatch.setattr(sys, "argv", ["hk-status", *args])
        code = None
        try:
            hk_status.main()
        except SystemExit as e:
            code = e.code
        return capsys.readouterr().out, code
    return go


def ident(b):
    return hk_status.board_id(b.uid)


def test_two_new_boards_share_a_number_and_are_told_apart(hk):
    a, b = Board(1), Board(2)
    bus = Bus(a, b)
    out, code = hk(bus, "list")
    assert code is None and ident(a) in out and ident(b) in out and "2 boards are board 1" in out
    assert not a.quiet and not b.quiet                       # everybody answers again
    out, code = hk(bus, "set-board", ident(b), "2")
    assert code is None and (a.addr, b.addr) == (0x30, 0x31) and "USB hub memory: ok" in out


def test_three_new_boards(hk):
    a, b, c = Board(1), Board(2), Board(3)
    bus = Bus(a, b, c)
    for x, n in ((c, "3"), (b, "2"), (a, "1")):
        assert hk(bus, "set-board", ident(x), n)[1] is None
    assert [x.addr for x in (a, b, c)] == [0x30, 0x31, 0x32]
    assert hk(bus, "list")[0].count(" set ") == 3


def test_number_that_two_boards_have_is_refused(hk):
    a, b = Board(1), Board(2)
    out, code = hk(Bus(a, b), "set-board", "1", "2")
    assert "2 boards are board 1" in code and a.number == b.number == 0


def test_taken_number_is_refused_and_swap_works(hk):
    a, b = Board(1), Board(2, strap=2)
    bus = Bus(a, b)
    out, code = hk(bus, "set-board", "1", "2")
    assert "already is a board 2" in code and a.number == 0
    assert hk(bus, "swap-boards", "1", "2")[1] is None
    assert (a.addr, b.addr) == (0x31, 0x30)


def test_auto_goes_back_to_the_straps(hk):
    a = Board(1, strap=2)
    a.number = 3
    out, code = hk(Bus(a), "set-board", "3", "auto")
    assert code is None and a.addr == 0x31 and a.number == 0


def test_blink_only_the_chosen_one(hk):
    a, b = Board(1), Board(2)
    assert hk(Bus(a, b), "blink", ident(b))[1] is None
    assert (a.blink, b.blink) == (0, 20)


def test_busy_board_does_not_hide_the_other(hk):
    a, b = Board(1), Board(2)
    a.busy = 2
    out, _ = hk(Bus(a, b), "list")
    assert ident(a) in out and ident(b) in out


def test_old_firmware_is_listed_but_not_changed(hk):
    a = Board(1, fw=5)
    bus = Bus(a)
    assert "0x05" in hk(bus, "list")[0]
    assert "needs 0x06" in hk(bus, "set-board", "1", "2")[1]


@pytest.mark.parametrize("args", [("set-board", "1", "4"), ("set-board", "1"), ("set-board", "9", "1"), ("blink",),
                                  ("swap-boards", "1", "1")])
def test_bad_arguments(hk, args):
    a = Board(1)
    assert hk(Bus(a), *args)[1] and a.number == 0


def test_no_board(hk):
    assert hk(Bus(), "list")[1] == "no board answers"


def test_foreign_hub_memory_is_reported(hk):
    out, code = hk(Bus(Board(1, hub=2)), "set-board", "1", "2")
    assert code is None and "foreign" in out and "0x31 write-hub" in out


def test_status_and_json(hk):
    a = Board(1)
    a.number = 2
    bus = Bus(a)
    assert f"board number: set (id {ident(a)})   USB hub memory: ok" in hk(bus, "0x31")[0]
    out = hk(bus, "--json", "0x31")[0]
    assert '"hub": "ok"' in out and '"board_set": true' in out and '"board": 2' in out
