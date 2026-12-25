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
        self.number, self.quiet, self.blink, self.busy, self.ptr, self.serial = 0, 0, 0, 0, 0, 0

    @property
    def addr(self):
        return 0x2F + (self.number or self.strap)

    def reg(self, a):
        r = [0] * 0x33
        r[0], r[1], r[2], r[0x19] = 0xC5, self.fw, self.addr - 0x30, self.rev
        r[0x21] = 0x04 if self.rev == 0x43 else 0            # Rev C1's ID resistor
        r[0x24], r[0x25], r[0x26:0x30] = int(bool(self.number)), self.hub, self.uid
        r[0x30:] = self.rev if self.serial else 0, self.serial & 0xFF, self.serial >> 8
        return r[a] if a < (0x33 if self.fw >= 7 else 0x30 if self.fw == 6 else 0x24) else 0xFF

    def write(self, data):
        self.ptr = data[0]
        if self.fw < 6 or data[0] != 0x40 or len(data) != 14 or data[1:11] != self.uid:
            return
        if data[12] ^ data[13] ^ (data[11] if data[11] & 0x80 else 0) != 0xFF:
            return
        if self.busy:                                        # the frame is lost while it writes the hub EEPROM
            self.busy -= 1
        elif data[11] & 0x80:
            if self.fw >= 7 and not self.serial:             # the firmware keeps the first one
                self.serial = (data[11] & 0x7F) << 8 | data[12]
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


# ---- serial number (fw 0x07+): once per board
def test_serial_is_set_once(hk):
    a, b = Board(1, fw=7), Board(2, fw=7, rev=0x43)
    bus = Bus(a, b)                                          # both still are board 1
    out, code = hk(bus, "set-serial", ident(a), "TKOC-D-0001")
    assert code is None and (a.serial, b.serial) == (1, 0) and "TKOC-D-0001" in out
    assert hk(bus, "set-serial", ident(b), "TKOC-C1-9999")[1] is None and b.serial == 9999
    out = hk(bus, "list")[0]
    assert "TKOC-D-0001" in out and "TKOC-C1-9999" in out
    assert "cannot be changed" in hk(bus, "set-serial", ident(a), "TKOC-D-0002")[1] and a.serial == 1
    hk_status.select(a.addr, a.uid, hk_status.SEL_SERIAL, 2)     # past the tool: the board itself refuses
    assert a.serial == 1
    assert hk(bus, "set-board", ident(b), "2")[1] is None and b.serial == 9999
    assert "serial number: TKOC-C1-9999" in hk(bus, "0x31")[0]
    assert '"serial_no": "TKOC-C1-9999"' in hk(bus, "--json", "0x31")[0]


@pytest.mark.parametrize("text", ["0001", "TKOC-D-0000", "TKOC-D-00001", "TKOC-D-1", "TKOC-C1-0001", "tkoc-d-0001",
                                  "TKOC-D-0001\n", "TKOC-D-٠٠٠١"])
def test_bad_serial_is_refused(hk, text):
    a = Board(1, fw=7)
    assert hk(Bus(a), "set-serial", "1", text)[1] and not a.serial


def test_serial_twice_or_old_firmware(hk):
    a, b, c = Board(1, fw=7), Board(2, fw=7), Board(3)
    bus = Bus(a, b, c)
    assert hk(bus, "set-serial", ident(a), "TKOC-D-0300")[1] is None and a.serial == 300
    assert "another board already is" in hk(bus, "set-serial", ident(b), "TKOC-D-0300")[1] and not b.serial
    assert "needs 0x07" in hk(bus, "set-serial", ident(c), "TKOC-D-0301")[1]
    assert "serial number: not set" in hk(Bus(b), "0x30")[0]
    assert "serial number" not in hk(Bus(c), "0x30")[0]


# ---- web: the same simulated boards behind the real routes
def web(monkeypatch, bus):
    """housekeeping.configure() with hk-status run in-process on the simulated bus."""
    import contextlib
    import io

    from console_web import housekeeping
    monkeypatch.setattr(hk_status.time, "sleep", bus.sleep)

    def run(cmd, **kw):
        out, code = io.StringIO(), 0
        with monkeypatch.context() as m, contextlib.redirect_stdout(out):
            m.setattr(subprocess, "run", bus.run)
            m.setattr(sys, "argv", ["hk-status", *cmd[1:]])
            try:
                hk_status.main()
            except SystemExit as e:
                code = 0 if e.code is None else e.code if isinstance(e.code, int) else 1
        return subprocess.CompletedProcess(cmd, code, out.getvalue(), "")
    real = housekeeping.configure
    monkeypatch.setattr(housekeeping, "configure", lambda *a, **k: real(*a, run=run, **k))


@pytest.fixture
def site(settings):
    from fastapi.testclient import TestClient

    from console_web.app import create_app
    app = create_app(settings)
    client = TestClient(app, base_url="https://testserver")

    def login(role):
        app.state.users.create("u", "correct-horse-battery", role)
        client.post("/login", data={"username": "u", "password": "correct-horse-battery"})
        csrf = next(iter(app.state.sessions._s.values())).csrf
        return lambda path, **h: client.post("/api/housekeeping/boards/" + path, headers=h or {"x-csrf": csrf})
    login.client = client
    return login


def test_web_numbers_two_new_boards(site, monkeypatch, caplog):
    from console_web.users import Role
    a, b = Board(1), Board(2)
    web(monkeypatch, Bus(a, b))
    post = site(Role.ADMIN)
    got = post("scan").json()
    assert [(x["board"], x["id"], x["hub"]) for x in got] == [(1, ident(a), "ok"), (1, ident(b), "ok")]
    assert post(f"{ident(b)}/blink").status_code == 200 and (a.blink, b.blink) == (0, 20)
    with caplog.at_level("INFO", logger="console_web.audit"):
        r = post(f"{ident(b)}/number/2")
    assert r.json() == {"boards": [{"id": ident(b), "board": 2, "hub": "ok"}]}
    assert (a.addr, b.addr) == (0x30, 0x31)
    assert "action=hk_board" in caplog.text and "cmd=set-board" in caplog.text and "result=ok" in caplog.text
    assert post(f"{ident(a)}/number/2").status_code == 502           # taken: only swap does that
    assert post(f"{ident(a)}/swap/{ident(b)}").status_code == 200
    assert (a.addr, b.addr) == (0x31, 0x30)
    r = post("0000/blink")
    assert r.status_code == 502 and "no board 0000" in r.text


def test_web_serial(site, monkeypatch, caplog):
    from console_web.users import Role
    a = Board(1, fw=7)
    web(monkeypatch, Bus(a))
    post = site(Role.ADMIN)
    assert post("scan").json()[0]["serial_no"] is None
    with caplog.at_level("INFO", logger="console_web.audit"):
        assert post(f"{ident(a)}/serial/TKOC-D-0042").json()["serial_no"] == "TKOC-D-0042"
    assert a.serial == 42 and "cmd=set-serial" in caplog.text and "TKOC-D-0042" in caplog.text
    r = post(f"{ident(a)}/serial/TKOC-D-0043")
    assert r.status_code == 502 and "cannot be changed" in r.text and a.serial == 42


def test_web_numbers_need_admin_and_csrf(site, monkeypatch):
    from console_web.users import Role
    a = Board(1)
    web(monkeypatch, Bus(a))
    post = site(Role.OPERATOR)
    for path in ("scan", f"{ident(a)}/blink", f"{ident(a)}/number/2", f"{ident(a)}/swap/{ident(a)}",
                 f"{ident(a)}/serial/TKOC-D-0001"):
        assert post(path).status_code == 403
    assert "Board numbers" not in site.client.get("/housekeeping").text
    assert a.number == 0 and a.blink == 0


def test_web_numbers_bad_requests(site, monkeypatch):
    from console_web import housekeeping
    from console_web.users import Role
    calls = []
    monkeypatch.setattr(housekeeping, "configure", lambda *a, **k: calls.append(a))
    post = site(Role.ADMIN)
    assert "Board numbers" in site.client.get("/housekeeping").text
    assert post("scan", x="no-csrf").status_code == 403
    for path in ("zzzz/number/2", "--json/number/2", "3fa2/number/4", "3fa2/number/auto", "3fa2/swap/1", "3FA2/blink",
                 "3fa2/serial/0001", "3fa2/serial/TKOC-D-00011", "3fa2/serial/--json"):
        assert post(path).status_code == 422, path
    assert not calls


def test_configure_errors():
    from console_web import housekeeping as h

    def gives(rc, out):
        return lambda cmd, **kw: subprocess.CompletedProcess(cmd, rc, out, "")

    def late(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 40)
    for run, text in ((gives(1, ""), "valid reply"), (gives(1, '{"error": "no board"}'), "no board"),
                      (gives(1, "[]"), "failed"), (late, "in time")):
        with pytest.raises(h.HkCommandError, match=text):
            h.configure("list", run=run)
    with h._config_lock, pytest.raises(h.HkCommandError, match="still running"):
        h.configure("list", run=gives(0, "[]"))
    assert h.configure("list", run=gives(0, "[]")) == []     # the lock is free again after every error
