"""Console Server 48 and 32: hk-status, the ports list, status, model number and web pages for the single 48-port board."""
import json
import re
from pathlib import Path
from types import SimpleNamespace

import hk_status
import pytest

from console_web import housekeeping, identity, ports, status
from test_hk_boards import Board, Bus, hk, ident  # noqa: F401 - hk is a fixture


class Board48(Board):
    """Firmware 0x01 of console-server-48: the registers of 0x07 plus the model at 0x33, always 0x30."""
    def __init__(self, uid_last=1, fw=1, model=48):
        self.model = model
        super().__init__(uid_last, fw=fw, rev=0x41)
        self.info = 0

    def reg(self, a):
        fw, self.fw = self.fw, 7
        v = fw if a == 1 else self.model if a == 0x33 else self.info if a == 0x21 else 0x81 if a == 0x20 else super().reg(a)
        self.fw = fw
        return v

    def write(self, data):
        fw, self.fw = self.fw, 7
        if not (len(data) == 14 and data[11] == 1):             # it has no board number to set
            super().write(data)
        self.fw = fw


@pytest.fixture
def names48(settings):
    """/dev/rs232 and /dev/rs232-48 as the udev rules make them."""
    def make(jacks=range(1, 49), ports=48):
        for n in jacks:
            for d, name in ((settings.rs232_dir, f"b{(n - 1) // 16 + 1}p{(n - 1) % 16 + 1:02d}"),
                            (settings.rs232_dir.with_name(f"rs232-{ports}"), f"p{n:02d}")):
                d.mkdir(parents=True, exist_ok=True)
                (d / name).write_text("")
        return settings
    return make


@pytest.mark.parametrize("fw", [1, 4, 6, 7, 9])
def test_hk_status_reads_the_48(hk, fw):  # noqa: F811
    b = Board48(fw=fw)
    d = json.loads(hk(Bus(b), "--json", "0x30")[0])
    assert d["model"] == 48 and d["fw"] == fw and d["board"] == 1 and d["hw_rev"] == "A" and d["hub"] == "ok"
    assert d["id"] == ident(b) and d["serial_no"] is None and d["feeds"]["a"] and d["hw_rev_from"] is None
    out = hk(Bus(b), "0x30")[0]
    assert "Console Server 48, Rev A" in out and "board number" not in out and "WARNING" not in out
    b.info = 2
    assert "this firmware is for another board" in hk(Bus(b), "0x30")[0]


@pytest.mark.parametrize("fw", [2, 3, 5, 6, 7])
def test_the_16_port_boards_are_not_taken_for_one(hk, fw):  # noqa: F811
    assert "model" not in json.loads(hk(Bus(Board(1, fw=fw)), "--json", "0x30")[0])
    assert "model" not in json.loads(hk(Bus(Board(1, fw=fw)), "--json", "list")[0])[0]


def test_list_blink_serial_and_no_board_number(hk):  # noqa: F811
    b = Board48()
    bus = Bus(b)
    row, = json.loads(hk(bus, "--json", "list")[0])
    assert row["model"] == 48 and row["id"] == ident(b)
    assert hk(bus, "blink", ident(b))[1] is None and b.blink == 20
    assert "has no board number" in hk(bus, "set-board", ident(b), "2")[1]
    assert "has no board number" in hk(bus, "swap-boards", ident(b), ident(b))[1]
    assert "starts with TKOC-48-" in hk(bus, "set-serial", ident(b), "TKOC-A-0001")[1] and not b.serial
    assert hk(bus, "set-serial", ident(b), "TKOC-48-0300")[1] is None and b.serial == 300
    assert json.loads(hk(bus, "--json", "0x30")[0])["serial_no"] == "TKOC-48-0300"
    assert "starts with TKOC-D-" in hk(Bus(Board(1, fw=7)), "set-serial", ident(b), "TKOC-48-0001")[1]


def test_ports_are_one_board_in_three_cards(names48):
    run = lambda cmd, **kw: SimpleNamespace(returncode=0, stdout=" serial17  up  <none>\n", stderr="")
    rows = ports.port_table(names48(), run=run)
    assert [r["port"] for r in rows] == [f"serial{n}" for n in range(1, 49)]
    assert [r["group"] for r in rows[::16]] == ["Ports P01-P16", "Ports P17-P32", "Ports P33-P48"]
    assert rows[16]["state"] == "up"


def test_a_dead_chip_keeps_its_ports_listed(names48):
    s = names48(range(17, 25))
    assert identity.boards_present(s.rs232_dir) == {1, 2, 3} and len(ports.port_table(s)) == 48
    assert identity.model(identity.board_count(s.rs232_dir)) == "CON0148"


def test_16_port_rows_have_no_group(settings):
    settings.rs232_dir.mkdir(parents=True)
    (settings.rs232_dir / "b1p01").write_text("")
    assert not identity.single_board(settings.rs232_dir) and "group" not in ports.port_table(settings)[0]


def test_status_counts_chips():
    def collect(jacks, ports=48):
        dirs = {f"/dev/rs232-{ports}": [f"p{n:02d}" for n in jacks], "/dev/rs232": [f"b1p{n:02d}" for n in jacks if n < 17]}
        return status.collect(listdir=lambda p: dirs[str(p)])
    d = collect(range(1, 49))
    assert d["usb"] == {"boards": {}, "chips": {"found": 6, "of": 6}} and d["model"] == "CON0148"
    d = collect(range(1, 9))
    assert d["usb"]["chips"] == {"found": 1, "of": 6} and d["model"] == "CON0148"
    d = collect(range(1, 33), 32)
    assert d["usb"] == {"boards": {}, "chips": {"found": 4, "of": 4}} and d["model"] == "CON0132"
    d = collect(range(9, 17), 32)
    assert d["usb"]["chips"] == {"found": 1, "of": 4} and d["model"] == "CON0132"
    assert status.usb_chips([]) is None


def test_web_page_api_accepts_the_serial_number():
    from console_web.routes_hk import SerialNo
    pattern = SerialNo.__metadata__[0].metadata[0].pattern
    assert re.search(pattern, "TKOC-48-0001") and re.search(pattern, "TKOC-32-0001") and re.search(pattern, "TKOC-C1-0001")
    assert not re.search(pattern, "TKOC-49-0001") and not re.search(pattern, "TKOC-481-0001")
    assert "reset-ftdi" in housekeeping.COMMANDS


def test_settings_page_says_one_board():
    t = Path(ports.__file__).with_name("templates") / "settings.html"
    assert "one {{ single_board }}-port board" in t.read_text(encoding="utf-8")


# ---- Console Server 32: the same board without ports 33-48
def test_hk_status_reads_the_32(hk):  # noqa: F811
    b = Board48(model=32)
    assert json.loads(hk(Bus(b), "--json", "0x30")[0])["model"] == 32
    out = hk(Bus(b), "0x30")[0]
    assert "Console Server 32, Rev A" in out and "board number" not in out and "WARNING" not in out
    bus = Bus(b)
    assert json.loads(hk(bus, "--json", "list")[0])[0]["model"] == 32 and "32 A" in hk(bus, "list")[0]
    assert "starts with TKOC-32-" in hk(bus, "set-serial", ident(b), "TKOC-48-0001")[1] and not b.serial
    assert hk(bus, "set-serial", ident(b), "TKOC-32-0007")[1] is None and b.serial == 7
    assert json.loads(hk(bus, "--json", "0x30")[0])["serial_no"] == "TKOC-32-0007"
    assert "has no board number" in hk(bus, "set-board", ident(b), "2")[1]


@pytest.mark.parametrize("jacks", [range(1, 33), range(25, 33)])       # all four chips, and only the last one
def test_the_32_is_one_board_in_two_cards(names48, jacks):
    s = names48(jacks, 32)
    assert identity.single_board(s.rs232_dir) == 32 and identity.boards_present(s.rs232_dir) == {1, 2}
    assert identity.model(identity.board_count(s.rs232_dir)) == "CON0132"
    rows = ports.port_table(s)
    assert [r["port"] for r in rows] == [f"serial{n}" for n in range(1, 33)]
    assert [r["group"] for r in rows[::16]] == ["Ports P01-P16", "Ports P17-P32"]


def test_snmp_names_the_32(names48):
    from console_web import snmp_data
    a = snmp_data.Answers()
    d = {"board": 1, "status": [], "status2": [], "hw_rev": "A", "fw": 1, "uptime_s": 1, "v24": 24.0, "v5": 5.0,
         "i5_ma": 1, "v33": 3.3, "i33_ma": 1}
    snmp_data._board(a, d, identity.single_board(names48(range(1, 33), 32).rs232_dir))
    assert "Console Server 32, board 1" in str(vars(a))
