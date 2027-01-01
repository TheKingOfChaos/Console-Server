"""Power page: Power Switch 16 boards through power-switch (power-16/tools/pwr.py)."""
import importlib.util
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from console_web import power
from console_web.app import create_app
from console_web.users import Role

PW = "correct-horse-battery"
WEB = Path(__file__).resolve().parents[1]
PWR = next((p for p in (WEB / "tools/pwr.py", WEB.parents[1] / "power-16/tools/pwr.py") if p.is_file()), None)


def board(n=1, **kw):
    return {"board": n, "on": [], "wanted": [], "cycling": [], "status": [], "delay_s": 1.0, "restore": "last",
            "boot_s": 5, "limit_a": 14.0, **kw}


def runner(*boards, rc=0, out="ok", exc=None):
    calls = []

    def run(cmd, **kw):
        calls.append(cmd[1:])
        if exc:
            raise exc
        if cmd[1:] == ["--json"]:
            return SimpleNamespace(returncode=0 if boards else 1, stdout=json.dumps(boards), stderr="")
        return SimpleNamespace(returncode=rc, stdout=out, stderr="")
    run.calls = calls
    return run


# ---- the module
def test_seen_board_that_goes_silent_is_an_error(settings):
    assert power.read_boards(settings, runner()) == {"boards": [], "error": None}
    assert [b["board"] for b in power.read_boards(settings, runner(board(1), board(2)))["boards"]] == [1, 2]
    got = power.read_boards(settings, runner(board(1)))["boards"]
    assert "error" not in got[0] and got[1]["board"] == 2 and got[1]["error"] == "not answering"
    power.forget(settings, 2)
    assert len(power.read_boards(settings, runner(board(1)))["boards"]) == 1


@pytest.mark.parametrize("exc", [subprocess.TimeoutExpired("x", 8), FileNotFoundError("x")])
def test_no_tool_or_timeout(settings, exc):
    assert power.read_boards(settings, runner(exc=exc))["error"]
    power.save_names(settings, 1, ["sw"] + [""] * 15)
    got = power.read_boards(settings, runner(exc=exc))
    assert got["error"] is None and got["boards"][0]["error"] and got["boards"][0]["names"][0] == "sw"


@pytest.mark.parametrize("out", ["", "x", "{}", "[1]", '[{"board": 9}]', "null"])
def test_odd_answers(settings, out):
    def run(cmd, **kw):
        return SimpleNamespace(returncode=0, stdout=out, stderr="")
    assert power.read_boards(settings, run)["boards"] == []


def test_names_kept_and_bad_file_never_overwritten(settings):
    power.save_names(settings, 2, ["core-sw"] + [""] * 15)
    power.read_boards(settings, runner(board(1), board(2)))
    assert power.load(settings)[2][0] == "core-sw" and power.load(settings)[1] == [""] * 16
    settings.power_json.write_text("{broken")
    with pytest.raises(power.PowerError):
        power.save_names(settings, 1, [""] * 16)
    power.read_boards(settings, runner(board(1)))
    assert settings.power_json.read_text() == "{broken"
    settings.power_json.write_text(json.dumps({"1": ["<b>", 5, "ok"], "7": ["x"], "2": "x"}))
    assert power.load(settings) == {1: ["", "", "ok"] + [""] * 13}


def test_alerts_default_off_and_old_file(settings):
    settings.power_json.write_text(json.dumps({"1": ["core-sw"] + [""] * 15}))
    assert power.load_alerts(settings) == {1: [False] * 16}
    assert power.load(settings)[1][0] == "core-sw"


def test_alerts_saved_kept_and_forgotten(settings):
    power.save_names(settings, 1, ["core-sw"] + [""] * 15, [True] + [False] * 15)
    power.save_names(settings, 1, ["core-sw2"] + [""] * 15)          # names only: the ticks stay
    assert power.load_alerts(settings)[1][0] is True and power.load(settings)[1][0] == "core-sw2"
    power.forget(settings, 1)
    assert power.load_alerts(settings) == {}


def test_alerts_move_with_names_between_16_and_32(settings):
    power.save_names(settings, 1, [""] * 16, [False] * 15 + [True])
    power.save_names(settings, 2, [""] * 16, [True] + [False] * 15)
    power._remember(settings, {1: 32})
    assert power.load_alerts(settings)[1] == [False] * 15 + [True, True] + [False] * 15 and 2 not in power.load_alerts(settings)
    power._remember(settings, {1: 16, 2: 16})
    assert power.load_alerts(settings)[2][0] is True


def test_alerts_only_true_counts_and_boards_show_them(settings):
    settings.power_json.write_text(json.dumps({"1": [""] * 16, "alerts": {"1": ["yes", 1, True], "9": [True]}}))
    assert power.load_alerts(settings) == {1: [False, False, True] + [False] * 13}
    power.save_names(settings, 2, [""] * 16, [True] + [False] * 15)
    got = power.read_boards(settings, runner(board(1)))["boards"]
    assert got[0]["alerts"] == [False, False, True] + [False] * 13 and got[1]["alerts"][0] is True and got[1]["error"]


def test_commands(settings):
    run = runner()
    power.switch(settings, 2, [5], "off", run)
    power.switch(settings, 1, [5], "cycle", run)
    assert run.calls == [["-b", "2", "off", "5"], ["-b", "1", "cycle", "5", "10"]]
    with pytest.raises(power.PowerError, match="did not take"):
        power.switch(settings, 1, [1], "on", runner(rc=1, out="the board did not take the command"))


@pytest.mark.parametrize("args", [("0.1", "last", "5", "14"), ("nan", "last", "5", "14"), ("1", "x", "5", "14"),
                                  ("1", "last", "256", "14"), ("1", "last", "5.5", "14"), ("1", "last", "5", "14.6"),
                                  ("1", "last", "5", ""), ("inf", "last", "5", "14"), ("1", "last", "-1", "14")])
def test_settings_refused(args):
    with pytest.raises(ValueError):
        power.parse_settings(*args)


def test_settings_only_changes_are_sent(settings):
    run = runner(board(1))
    new = power.parse_settings("1,5", "last", "5", "13")
    assert power.apply_settings(settings, 1, new, run) == ["delay=1.5", "limit=13.0"]
    assert run.calls[1:] == [["-b", "1", "set", "delay", "1.5"], ["-b", "1", "set", "limit", "13.0"]]
    with pytest.raises(power.PowerError):
        power.apply_settings(settings, 3, new, run)


# ---- the pages
@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def web(app, monkeypatch):
    """login(role) -> (client, csrf, calls)"""
    def login(role, run=None, search=None):
        run = run or runner(board(1))
        real_read, real_command = power.read_boards, power._command
        monkeypatch.setattr(power, "read_boards", lambda s, r=None: real_read(s, run))
        monkeypatch.setattr(power, "_command", lambda s, b, a, r: real_command(s, b, a, run))
        app.state.power.start = search or (lambda job: None)    # no background search unless the test wants it
        c = TestClient(app, base_url="https://testserver")
        app.state.users.create("u", PW, role)
        c.post("/login", data={"username": "u", "password": PW})
        return c, next(iter(app.state.sessions._s.values())).csrf, run.calls
    return login


def test_needs_login(app):
    c = TestClient(app, base_url="https://testserver")
    assert c.get("/api/power").status_code == 401 and c.post("/api/power/1/1/off").status_code == 401
    assert c.get("/power/1/setup").status_code == 401


@pytest.mark.parametrize("role,switch,setup", [(Role.VIEWER, 403, 403), (Role.OPERATOR, 200, 403), (Role.ADMIN, 200, 200)])
def test_roles(web, role, switch, setup):
    c, csrf, calls = web(role)
    h = {"x-csrf": csrf}
    assert c.get("/power").status_code == 200 and c.get("/api/power").json()["boards"][0]["board"] == 1
    sent = len(calls)
    for path in ("1/3/on", "1/3/off", "1/3/cycle", "1/blink"):
        assert c.post(f"/api/power/{path}", headers=h).status_code == switch
        assert c.post(f"/api/power/{path}").status_code == 403          # no CSRF token
    assert len(calls) - sent == (4 if switch == 200 else 0)
    assert c.get("/power/1/setup").status_code == setup
    assert c.post("/power/1/setup", data={"csrf": csrf}, follow_redirects=False).status_code == (303 if setup == 200 else 403)
    assert c.post("/api/power/1/forget", headers=h).status_code == setup


@pytest.mark.parametrize("path", ["0/1/on", "5/1/on", "1/0/on", "1/17/on", "1/33/on", "2/17/on", "1/1/toggle", "1/all/off", "1/-1/on"])
def test_unknown_targets_send_nothing(web, path):
    c, csrf, calls = web(Role.ADMIN)
    assert c.post(f"/api/power/{path}", headers={"x-csrf": csrf}).status_code in (404, 422)
    assert [a for a in calls if a != ["--json"]] == []


def test_audit_and_failure(web, settings, caplog):
    power.save_names(settings, 1, ["", "", "core-sw"] + [""] * 13)
    c, csrf, _ = web(Role.OPERATOR, runner(board(1), rc=1, out="the board did not take the command"))
    with caplog.at_level("INFO", logger="console_web.audit"):
        r = c.post("/api/power/1/3/off", headers={"x-csrf": csrf})
    assert r.status_code == 502 and "did not take" in r.text
    assert all(w in caplog.text for w in ("action=power ", "output=3", "cmd=off", "name=core-sw", "result=failed", "user=u"))


def test_setup_saves(web, settings):
    c, csrf, calls = web(Role.ADMIN)
    form = {"csrf": csrf, "name3": " core-sw ", "delay_s": "2", "restore": "off", "boot_s": "5", "limit_a": "14.0"}
    r = c.post("/power/1/setup", data=form)
    assert "Saved." in r.text and 'value="core-sw"' in r.text
    assert [a for a in calls if a != ["--json"]] == [["-b", "1", "set", "delay", "2.0"], ["-b", "1", "set", "restore", "off"]]
    r = c.post("/power/1/setup", data={**form, "name4": "<script>"})
    assert r.status_code == 400 and "<script>\"" not in r.text and "&lt;script&gt;" in r.text
    r = c.post("/power/1/setup", data={**form, "limit_a": "99"})
    assert r.status_code == 400 and 'value="99"' in r.text and power.load(settings)[1][2] == "core-sw"


def test_setup_saves_alert_ticks(web, settings):
    c, csrf, _ = web(Role.ADMIN)
    form = {"csrf": csrf, "delay_s": "2", "restore": "off", "boot_s": "5", "limit_a": "14.0",
            "alert2": "1", "alert9": "1"}
    assert c.post("/power/1/setup", data=form, follow_redirects=False).status_code == 303
    assert [i + 1 for i, v in enumerate(power.load_alerts(settings)[1]) if v] == [2, 9]
    page = c.get("/power/1/setup").text
    assert 'name="alert2" value="1" checked' in page and 'name="alert3" value="1" checked' not in page


def test_setup_of_silent_board_saves_names_only(web, settings):
    power.save_names(settings, 2, [""] * 16)
    c, csrf, calls = web(Role.ADMIN)
    assert "does not answer" in c.get("/power/2/setup").text
    assert "Saved." in c.post("/power/2/setup", data={"csrf": csrf, "name1": "sw"}).text
    assert power.load(settings)[2][0] == "sw" and all(a == ["--json"] for a in calls)
    assert c.get("/power/4/setup", follow_redirects=False).status_code == 303


# ---- no board: no Power in the web interface
MENU = 'href="/power"'


@pytest.mark.parametrize("run", [runner(), runner(exc=FileNotFoundError("x"))])
def test_hidden_without_a_board(web, run):
    c, _, _ = web(Role.ADMIN, run, search=lambda job: job())
    for path in ("/status", "/ports", "/housekeeping", "/settings", "/users", "/account"):
        r = c.get(path)
        assert r.status_code == 200 and MENU not in r.text, path
    for path in ("/power", "/power/1/setup"):
        r = c.get(path)
        assert r.url.path == "/status" and MENU not in r.text
    assert MENU not in TestClient(c.app, base_url="https://testserver").get("/login").text


def test_shown_when_a_board_is_found(web):
    c, _, _ = web(Role.VIEWER, search=lambda job: job())
    assert MENU in c.get("/status").text


def test_opening_the_page_finds_a_new_board(web):
    c, _, _ = web(Role.VIEWER)          # the background search has not run
    assert MENU not in c.get("/status").text
    r = c.get("/power")
    assert r.url.path == "/power" and MENU in r.text and MENU in c.get("/status").text


def test_silent_board_stays_until_removed(web, settings):
    power.save_names(settings, 1, [""] * 16)
    c, csrf, _ = web(Role.ADMIN, runner(), search=lambda job: job())
    assert MENU in c.get("/status").text and c.get("/power").url.path == "/power"
    assert c.post("/api/power/1/forget", headers={"x-csrf": csrf}).status_code == 200
    assert MENU not in c.get("/status").text and c.get("/power").url.path == "/status"


def test_found_board_is_shown_when_names_cannot_be_saved(web, settings):
    settings.power_json.write_text("broken")
    c, _, _ = web(Role.VIEWER, search=lambda job: job())
    assert MENU in c.get("/status").text and c.get("/power").url.path == "/power"


def test_search_is_in_the_background_and_not_on_every_page(settings):
    now, jobs = [100.0], []
    f = power.Finder(settings, every=30, clock=lambda: now[0])
    f.start = jobs.append
    assert [f.visible() for _ in range(5)] == [False] * 5 and len(jobs) == 1
    now[0] += 30
    f.visible()
    assert len(jobs) == 2
    power.save_names(settings, 1, [""] * 16)
    now[0] += 30
    assert f.visible() and len(jobs) == 2      # known: no search


# ---- power-switch itself, against a board in Python
@pytest.fixture
def pwr(monkeypatch, tmp_path):
    if PWR is None:
        pytest.skip("pwr.py is not here")
    spec = importlib.util.spec_from_file_location("pwr", PWR)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    (tmp_path / "bus").touch()
    monkeypatch.setattr(m, "BUS", str(tmp_path / "bus"))
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    return m


def fake_bus(pwr, monkeypatch, lose=0, result=1):
    regs, got = [0] * 58, []
    regs[0], regs[0x19] = 0xC6, 1

    def transfer(*a):
        if a[-1] == "r58":
            return list(regs)
        got.append([int(x, 16) for x in a[2:]])
        if len(got) > lose:
            regs[0x14], regs[0x15] = (regs[0x14] + 1) % 256, result
        return []
    monkeypatch.setattr(pwr, "transfer", transfer)
    return got


def test_pwr_check_value(pwr):
    assert pwr.crc8(b"123456789") == 0xF4                # the same value is in the firmware's own test
    f = pwr.frame(0x34, "on", 0x0844)
    assert f[:4] == [1, 0x44, 0x08, 0] and pwr.crc8([0x34] + f) == 0


@pytest.mark.parametrize("lose,result,answer,sent", [(0, 1, "ok", 1), (2, 1, "ok", 3), (9, 1, "the board did not take the command", 3),
                                                     (0, 3, "not accepted", 1), (0, 2, "the board did not take the command", 3)])
def test_pwr_sends_again_until_taken(pwr, monkeypatch, lose, result, answer, sent):
    got = fake_bus(pwr, monkeypatch, lose, result)
    assert pwr.send(0x34, pwr.frame(0x34, "off", 1)) == answer and len(got) == sent


@pytest.mark.parametrize("args", [["on", "0"], ["on", "17"], ["on"], ["off", "x"], ["cycle", "1", "1"], ["set", "delay"], ["jump"]])
def test_pwr_refuses(pwr, args):
    with pytest.raises(SystemExit):
        pwr.parse(args, 0x34)


def test_json_has_what_the_page_reads(pwr):
    d = pwr.decode([0xC6] + [0] * 57, 0x34)
    src = (WEB / "console_web/static/power.js").read_text(encoding="utf-8")
    for key in ("on", "wanted", "cycling", "rise_ma", "input_a_ma", "input_b_ma", "limit_a", "status", "board", "model"):
        assert key in d and f"b.{key}" in src
    big = pwr.merge(0x34, d, d)
    for key in ("input_c_ma", "input_d_ma", "missing", "differs", "status"):
        assert key in big and f"b.{key}" in src
    for word in ("V24_LOW", "DRIVER_FAULT", "LIMIT_A", "LIMIT_B", "WAITING"):
        assert word in pwr.STATUS and word in src
    assert all(word in src for word in pwr.SECOND.values())


# ---- Power Switch 32: two addresses, one board
class Bus:
    """Boards on a made-up bus. Every command that arrives is in .got as (address, operation, outputs, argument)."""

    def __init__(self, pwr, monkeypatch, **models):
        self.regs, self.got, self.silent, self.pwr = {}, [], set(), pwr
        for name, model in models.items():
            addr = int(name[1:], 16)
            r = self.regs[addr] = [0] * 58
            r[0], r[1], r[2], r[0x18:0x1C], r[0x1E] = 0xC6, 1, addr - 0x34, [10, 1, 5, 140], 32 if model == 32 else 0
        monkeypatch.setattr(pwr, "transfer", self.transfer)

    def transfer(self, *a):
        addr = int(a[0].split("@")[1], 16)
        if addr not in self.regs or addr in self.silent:
            raise OSError("no answer")
        r = self.regs[addr]
        if a[-1] == "r58":
            return list(r)
        f = [int(x, 16) for x in a[2:]]
        assert self.pwr.crc8([addr] + f) == 0
        self.got.append((addr, f[0], f[1] | f[2] << 8, f[3]))
        r[0x14], r[0x15] = (r[0x14] + 1) % 256, 1
        return []


@pytest.fixture
def ps32(pwr, monkeypatch):
    return Bus(pwr, monkeypatch, x34=32, x35=32)


def test_ps32_is_one_board(pwr, ps32, capsys):
    ps32.regs[0x34][3], ps32.regs[0x35][3] = 0b100, 0b1100
    ps32.regs[0x34][6], ps32.regs[0x35][7] = 0x01, 0x80             # outputs 1 and 32 are on
    ps32.regs[0x35][0x0A:0x0E] = [0xE8, 3, 0xD0, 7]
    assert not pwr.main(["--json"])
    (d,) = json.loads(capsys.readouterr().out)
    assert (d["board"], d["model"], d["on"], d["missing"], d["differs"]) == (1, 32, [1, 32], [], [])
    assert (d["input_c_ma"], d["input_d_ma"], len(d["rise_ma"])) == (1000, 2000, 32)
    assert d["status"] == ["LIMIT_A", "LIMIT_C", "LIMIT_D"]
    assert not pwr.main([])
    text = capsys.readouterr().out
    assert "Power Switch 32" in text and "0x34 and 0x35" in text and "\n  32  ON" in text and "input D 2.00 A" in text


@pytest.mark.parametrize("words,sent", [
    (["on", "16"], [(0x34, 1, 0x8000, 0)]), (["on", "17"], [(0x35, 1, 1, 0)]), (["off", "32"], [(0x35, 2, 0x8000, 0)]),
    (["off", "1", "18"], [(0x34, 2, 1, 0), (0x35, 2, 2, 0)]), (["on", "all"], [(0x34, 1, 0xFFFF, 0), (0x35, 1, 0xFFFF, 0)]),
    (["cycle", "20", "15"], [(0x35, 3, 8, 15)]), (["set", "limit", "12"], [(0x34, 4, 0x7803, 0), (0x35, 4, 0x7803, 0)]),
    (["blink"], [(0x34, 5, 0, 20), (0x35, 5, 0, 20)])])
def test_ps32_commands_go_to_the_right_half(pwr, ps32, words, sent):
    assert pwr.main(words) is False and ps32.got == sent


@pytest.mark.parametrize("words", [["on", "33"], ["on", "0"], ["-b", "2", "off", "3"], ["-b", "2", "on", "17"], ["cycle", "17", "1"]])
def test_ps32_refuses_and_sends_nothing(pwr, ps32, words):
    with pytest.raises(SystemExit):
        pwr.main(words)
    assert ps32.got == []


@pytest.mark.parametrize("silent,missing,ok,bad", [(0x34, (1, 16), "20", "3"), (0x35, (17, 32), "3", "20")])
def test_ps32_with_a_silent_half(pwr, ps32, capsys, silent, missing, ok, bad):
    ps32.silent.add(silent)
    pwr.main(["--json"])
    (d,) = json.loads(capsys.readouterr().out)
    assert d["board"] == 1 and (d["missing"][0], d["missing"][-1]) == missing
    pwr.main([])
    assert f"OUTPUTS {missing[0]} TO {missing[1]} DO NOT ANSWER" in capsys.readouterr().out
    assert not pwr.main(["off", ok]) and len(ps32.got) == 1
    assert pwr.main(["off", bad]) and "no answer" in capsys.readouterr().out
    assert pwr.main(["off", "all"]) and len(ps32.got) == 2           # the half that answers does get it
    assert f"outputs {missing[0]} to {missing[1]}: no answer" in capsys.readouterr().out
    ps32.silent.update((0x34, 0x35))
    with pytest.raises(OSError, match="does not answer"):
        pwr.main(["off", "20"])


def test_ps32_different_settings_are_reported(pwr, ps32, capsys):
    ps32.regs[0x35][0x1B] = 100
    pwr.main(["--json"])
    assert json.loads(capsys.readouterr().out)[0]["differs"] == ["limit_a"]


def test_boards_of_16_are_as_before(pwr, monkeypatch, capsys):
    bus = Bus(pwr, monkeypatch, x34=16, x35=16, x36=32, x37=32)
    pwr.main(["--json"])
    assert [(d["board"], d["model"]) for d in json.loads(capsys.readouterr().out)] == [(1, 16), (2, 16), (3, 32)]
    assert not pwr.main(["-b", "2", "on", "3"]) and not pwr.main(["on", "all"]) and not pwr.main(["-b", "3", "on", "17"])
    assert bus.got == [(0x35, 1, 4, 0), (0x34, 1, 0xFFFF, 0), (0x37, 1, 1, 0)]
    for words in (["on", "17"], ["-b", "4", "on", "1"]):
        with pytest.raises(SystemExit):
            pwr.main(words)
    capsys.readouterr()
    pwr.main(["--json", "-b", "2"])
    assert [d["board"] for d in json.loads(capsys.readouterr().out)] == [2]


def big(n=1, **kw):
    return board(n, model=32, missing=[], differs=[], **kw)


def test_names_when_two_boards_become_one(settings):
    power.save_names(settings, 1, ["first"] + [""] * 15)
    power.save_names(settings, 2, ["seventeen"] + [""] * 15)
    (b,) = power.read_boards(settings, runner(big()))["boards"]
    assert b["model"] == 32 and len(b["names"]) == 32 and (b["names"][0], b["names"][16]) == ("first", "seventeen")
    assert list(power.load(settings)) == [1]
    (b,) = power.read_boards(settings, runner())["boards"]                     # silent: still one board of 32
    assert b["error"] and b["model"] == 32 and b["names"][16] == "seventeen"
    got = power.read_boards(settings, runner(board(1), board(2)))["boards"]     # and back again
    assert [(x["model"], x["names"][0]) for x in got] == [(16, "first"), (16, "seventeen")]


def test_ps32_is_shown_when_names_cannot_be_saved(settings):
    settings.power_json.write_text("broken")
    (b,) = power.read_boards(settings, runner(big()))["boards"]
    assert b["names"] == [""] * 32 and settings.power_json.read_text() == "broken"
    assert power.size(settings, 1, runner(big())) == 32 and power.size(settings, 2, runner(big())) == 0


def test_ps32_settings(settings):
    new = power.parse_settings("1", "last", "5", "14")
    run = runner({**big(), "differs": ["limit_a"]})
    assert power.apply_settings(settings, 1, new, run) == ["limit=14.0"]        # the same number, but not in both halves
    run = runner({**big(), "missing": list(range(17, 33))})
    with pytest.raises(power.PowerError, match="outputs 17 to 32 do not answer"):
        power.apply_settings(settings, 1, power.parse_settings("2", "last", "5", "14"), run)
    assert run.calls == [["--json"]]


def test_ps32_pages(web, settings):
    c, csrf, calls = web(Role.ADMIN, runner(big()))
    h = {"x-csrf": csrf}
    assert c.post("/api/power/1/32/off", headers=h).status_code == 200 and calls[-1] == ["-b", "1", "off", "32"]
    assert c.post("/api/power/2/1/off", headers=h).status_code == 404
    assert c.post("/api/power/1/33/off", headers=h).status_code == 422
    page = c.get("/power/1/setup").text
    assert 'name="name32"' in page and "Input D" in page
    form = {"csrf": csrf, "name3": "low", "name32": "high", "delay_s": "1.0", "restore": "last", "boot_s": "5", "limit_a": "14.0"}
    assert "Saved." in c.post("/power/1/setup", data=form).text
    names = power.load(settings)[1]
    assert len(names) == 32 and (names[2], names[31]) == ("low", "high")
    assert 'name="name17"' not in web_page_16(settings)


def web_page_16(settings):
    """the page of a board of 16 has no more fields than before"""
    from jinja2 import Environment, FileSystemLoader
    src = (WEB / "console_web/templates/power_setup.html").read_text(encoding="utf-8").replace('{% extends "base.html" %}', "")
    env = Environment(loader=FileSystemLoader(str(WEB / "console_web/templates")), autoescape=True)
    return env.from_string(src).render(board=1, csrf="x", form={"names": [""] * 16, "alerts": [False] * 16, "silent": True})


def test_ps32_half_silent_saves_names_only(web, settings):
    c, csrf, calls = web(Role.ADMIN, runner({**big(), "missing": list(range(1, 17))}))
    page = c.get("/power/1/setup").text
    assert "Outputs 1 to 16 do not answer" in page and 'name="limit_a"' not in page
    assert "Saved." in c.post("/power/1/setup", data={"csrf": csrf, "name20": "sw"}).text
    assert power.load(settings)[1][19] == "sw" and all(a == ["--json"] for a in calls)
