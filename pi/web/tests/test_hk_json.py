import json
import subprocess
import sys

import hk_status


def regs():
    r = [0] * 32
    r[0] = 0xC5
    r[1] = 2
    r[2] = 0
    r[3] = 0
    r[4] = 0
    r[5] = 0x01  # V24_LOW
    def put16(i, v):
        r[i], r[i + 1] = v & 0xFF, v >> 8
    put16(6, 23880)
    put16(8, 5100)
    put16(10, 3418)
    put16(12, 3348)
    put16(14, 1351)
    r[16:20] = [(3600 >> (8 * k)) & 0xFF for k in range(4)]
    r[20] = 3
    r[21] = 0x02
    r[0x16] = 0x01  # INA24_FAIL
    r[0x17] = 0     # U35 absent
    return r


def test_decode_board1():
    d = hk_status.decode(regs(), 0x30)
    assert d == {
        "addr": "0x30", "board": 1, "fw": 2, "uptime_s": 3600, "reset_cause": 2,
        "resets": 3, "v24": 23.88, "v5": 5.1, "i5_ma": 3418, "v33": 3.348,
        "i33_ma": 1351, "in24": None, "status": [], "alert_latch": [],
        "alert_mask": ["V24_LOW"], "status2": ["INA24_FAIL"],
    }


def test_decode_u35_present():
    r = regs()
    r[0x17] = 0x40
    r[0x1A], r[0x1B] = 24000 & 0xFF, 24000 >> 8
    r[0x1C], r[0x1D] = 500 & 0xFF, 500 >> 8
    r[0x1E], r[0x1F] = 1200 & 0xFF, 1200 >> 8
    assert hk_status.decode(r, 0x30)["in24"] == {"v": 24.0, "ma": 500, "w": 12.0}


def test_json_cli_no_answer(monkeypatch, capsys):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "nack"))
    monkeypatch.setattr(sys, "argv", ["hk_status.py", "--json", "0x31"])
    try:
        hk_status.main()
        code = 0
    except SystemExit as e:
        code = e.code
    assert code == 1
    out = json.loads(capsys.readouterr().out)
    assert out["addr"] == "0x31" and "error" in out


def fw3(rev=0x42, fitted=False):
    """Firmware 0x03 registers; rev is HW_REV (0x19), fitted says whether U35 answers."""
    r = regs()
    r[1] = 3
    r[0x19] = rev
    r[0x16] = 0
    r[0x17] = 0x37 if fitted else 0
    return r


def test_decode_fw3_rev_b_not_fitted():
    d = hk_status.decode(fw3(), 0x30)
    assert d["hw_rev"] == "B"
    assert d["u35"] == "not fitted"
    assert d["in24"] is None and d["status2"] == []


def test_decode_fw3_fitted_but_failing_is_a_fault():
    r = fw3(rev=0x43)
    r[0x16] = 0x01
    d = hk_status.decode(r, 0x30)
    assert d["hw_rev"] == "C" and d["u35"] == "missing" and d["status2"] == ["INA24_FAIL"]


def test_decode_fw3_fitted_and_answering():
    d = hk_status.decode(fw3(rev=0x43, fitted=True), 0x30)
    assert d["u35"] == "INA237" and d["in24"] is not None


def test_decode_fw3_blank_userrow():
    r = fw3(rev=0)
    r[0x16] = 0x01
    d = hk_status.decode(r, 0x30)
    assert d["hw_rev"] is None and d["u35"] == "missing"


def test_decode_fw2_has_no_rev():
    d = hk_status.decode(regs(), 0x30)
    assert "hw_rev" not in d and "u35" not in d


def test_text_fw3_rev_b(monkeypatch, capsys):
    monkeypatch.setattr(hk_status, "read_regs", lambda addr: fw3())
    monkeypatch.setattr(sys, "argv", ["hk_status.py"])
    hk_status.main()
    out = capsys.readouterr().out
    assert "Rev B" in out and "U35 not fitted" in out and "status2: -" in out


def fw4(rev=0x44, feeds=0xB3, info=0x01, status2=0, sense=1545):
    """Firmware 0x04 registers (36 bytes); feeds is FEEDS (0x20), info is HW_INFO (0x21)."""
    r = fw3(rev=rev, fitted=True)
    r[1] = 4
    r[0x16] = status2
    return r + [feeds, info, sense & 0xFF, sense >> 8]


def test_decode_fw4_rev_d_both_feeds():
    d = hk_status.decode(fw4(), 0x30)
    assert d["hw_rev"] == "D" and d["hw_rev_from"] == "marked" and d["hw_mismatch"] is False
    assert d["feeds"] == {"a": True, "b": True, "sense_mv": 1545} and d["status2"] == []


def test_decode_fw4_feed_b_lost():
    d = hk_status.decode(fw4(feeds=0xB1, status2=0x04, sense=494), 0x30)
    assert d["feeds"]["a"] is True and d["feeds"]["b"] is False and d["status2"] == ["FEED_LOST"]


def test_decode_fw4_older_board_has_no_feeds():
    d = hk_status.decode(fw4(rev=0x43, feeds=0, info=0, sense=0), 0x30)
    assert d["hw_rev"] == "C" and d["hw_rev_from"] == "detected" and d["feeds"] is None


def test_decode_fw4_unknown_and_wrong_mark():
    assert hk_status.decode(fw4(rev=0, feeds=0, info=0), 0x30)["hw_rev_from"] is None
    assert hk_status.decode(fw4(rev=0x43, feeds=0, info=0x03), 0x30)["hw_mismatch"] is True


def test_decode_fw5_rev_c1():
    r = fw4(rev=0x43, feeds=0, info=0x04, sense=0)
    assert hk_status.decode(r, 0x30)["hw_rev"] == "C"        # bit 2 means nothing before fw 0x05
    r[1] = 5
    d = hk_status.decode(r, 0x30)
    assert d["hw_rev"] == "C1" and d["hw_rev_from"] == "detected" and d["feeds"] is None
    r[0x21] = 0x05
    assert hk_status.decode(r, 0x30)["hw_rev_from"] == "marked"
    r[0x19], r[0x21] = 0x42, 0x07                             # a C1 marked as Rev B
    d = hk_status.decode(r, 0x30)
    assert d["hw_rev"] == "B" and d["hw_mismatch"] is True


def test_read_regs_asks_for_the_extra_registers_only_from_fw4(monkeypatch):
    for regs_, calls_wanted in ((fw3(), 2), (fw4(), 3)):
        calls = []

        def xfer(addr, *msgs):
            calls.append(msgs)
            start = int(msgs[1], 16)
            n = int(msgs[2][1:])
            return (regs_[start:] + [0xFF] * n)[:n]           # past the end reads 0xFF: not a Console Server 48
        monkeypatch.setattr(hk_status, "xfer", xfer)
        assert hk_status.read_regs(0x30) == regs_ and len(calls) == calls_wanted


def test_text_fw4(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["hk_status.py"])
    monkeypatch.setattr(hk_status, "read_regs", lambda addr: fw4(feeds=0xB1, info=0, status2=0x04, sense=494))
    hk_status.main()
    out = capsys.readouterr().out
    assert "Rev D (detected, not marked)" in out and "24V feeds: A on  B off" in out and "status2: FEED_LOST" in out
