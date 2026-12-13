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
