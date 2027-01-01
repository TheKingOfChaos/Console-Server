# Power outputs in LibreNMS Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show the state of every power output in LibreNMS, with an "Alert when off" tick box per output that alerts only on faults, and keep boards out of SNMP that have not answered since the start.

**Architecture:** The flag is stored with the output names in `power.json` (`power.py`) and set on the Power setup page. `console-snmp.service` (`snmp_data.py`) gets a `Memory` of what it saw across readings. It uses that memory for the present/seen rule of power boards and for the 2-reading fault rule, and writes a new `csOutputTable` (group 5 of TKOC-CONSOLE-SERVER-MIB). LibreNMS gets one state sensor per row and an alert rule on `offAlert`.

**Tech Stack:** Python 3 (FastAPI, Jinja2, pytest), net-snmp `pass_persist`, LibreNMS YAML definitions, LibreNMS API (`alert_rules.py`).

**Spec:** `docs/superpowers/specs/2027-01-01-librenms-power-outputs-design.md`

## Global Constraints

- MIB numbering: only add at the end, never move or remove. The new table is group 5: `csOutputTable` is `...63050.100.5.1`, columns `5.1.1.1` to `5.1.1.5`. Regenerate the MIB with `pi/snmp/gen_mib.py`.
- `csOutputState` enum is exactly `{"on": 1, "off": 2, "offAlert": 3}`, fixed for good.
- `csOutputIndex` = `board * 100 + output`.
- `offAlert` = ticked, and in `wanted`, not in `on`, not in `cycling`, for **2 readings in a row**.
- LibreNMS states: `on` generic 0, `off` generic 0, `offAlert` generic 2. No generic 1.
- Alert rule name: `"Console Server: power output off"`, severity `critical`, `_state("csOutputState", "3")`.
- The Power page's own behaviour does not change (it keeps remembered boards). Only SNMP changes.
- An old `power.json` without alert flags means "no output alerts".
- `CLAUDE.md`: docs and `CHANGELOG.md` are updated in the same commit as the change they describe.
- Tests run on Linux (they use `fcntl` and `time.clock_gettime`). On this Windows PC use WSL Ubuntu (Task 0).

## Review Focus

1. **Upgrading with an old `power.json`** (names only): no output is ticked and nothing alerts. Test in Task 2.
2. **A board seen as two 16s that turns out to be one 32, and back:** the ticks move with the names, as the names do today. Test in Task 2.
3. **A power cycle on a ticked output, caught by two readings in a row:** it stays `off`, with no alert. Test in Task 3.
4. **A fault that clears after one reading, then comes back:** the 2-reading count starts again and doesn't alert early. Test in Task 3.
5. **Forget on a board that answered since the start but is silent now:** it leaves SNMP at once, with its outputs. Test in Task 3.

---

### Task 0: Linux test environment (WSL)

**Files:** none in the repository.

- [ ] **Step 1: Create a venv in WSL with the test packages**

Run in PowerShell:
`wsl -d Ubuntu -- bash -lc 'python3 -m venv ~/.venvs/console-server && ~/.venvs/console-server/bin/pip install -q -r /mnt/c/Users/kenneth/Sourcecode/Eletronik/Console-Server/pi/web/requirements-dev.txt pyyaml cryptography'`
Expected: no error. If `python3 -m venv` fails, the user must run `sudo apt install python3-venv` in Ubuntu first: ask them, do not use sudo yourself.

- [ ] **Step 2: Run the baseline**

Define `T` for every later step:
`wsl -d Ubuntu -- bash -lc 'cd /mnt/c/Users/kenneth/Sourcecode/Eletronik/Console-Server && ~/.venvs/console-server/bin/python -m pytest -q -p no:cacheprovider pi/web/tests librenms/test'`
Expected: everything passes. `test_real_snmpd_gives_every_value` is skipped without snmpd. Write down any failure that is there before the change and do not fix it here.

---

### Task 1: The `csOutputs` group in the MIB

**Files:**
- Modify: `pi/web/console_web/snmp_objects.py` (append to `GROUPS`)
- Regenerate: `pi/snmp/TKOC-CONSOLE-SERVER-MIB.txt`
- Test: `pi/web/tests/test_snmp_data.py`

**Interfaces:**
- Produces: `OIDS["csOutputIndex" | "csOutputBoard" | "csOutputNumber" | "csOutputName" | "csOutputState"]`. `csOutputState.syntax == {"on": 1, "off": 2, "offAlert": 3}`.

- [ ] **Step 1: Write the failing test.** At the end of `test_numbers_never_change` add:

```python
    assert (num["csOutputIndex"], num["csOutputBoard"], num["csOutputNumber"], num["csOutputName"], num["csOutputState"]) == \
        ("5.1.1.1", "5.1.1.2", "5.1.1.3", "5.1.1.4", "5.1.1.5")
    assert snmp_objects.OIDS["csOutputState"][1].syntax == {"on": 1, "off": 2, "offAlert": 3}
```

- [ ] **Step 2: Run it.** `T -k numbers_never_change`. Expected: FAIL with `KeyError: 'csOutputIndex'`.

- [ ] **Step 3: Append `Group("csOutputs", (), Table("csOutputTable", "csOutputEntry", ...))` after `csPower`** with the columns, types and texts of the spec's table:
  - `csOutputIndex` `"Integer32 (1..432)"`: "board * 100 + output, e.g. 107 = board 1, output 7."
  - `csOutputBoard` `"Integer32 (1..4)"`
  - `csOutputNumber` `"Integer32 (1..32)"`
  - `csOutputName` `TEXT`
  - `csOutputState` `{"on": 1, "off": 2, "offAlert": 3}`: "offAlert: Alert when off is ticked, and the board has wanted the output on without power, outside a power cycle, for two readings in a row. off: also switched off on purpose."

  Then run `python3 pi/snmp/gen_mib.py` (in WSL, with the venv python) so the MIB file is regenerated.

- [ ] **Step 4: Run.** `T -k "numbers_never_change or mib_file_is_up_to_date"`. Expected: PASS.

- [ ] **Step 5: Commit** (`snmp_objects.py`, the MIB, the test): `feat(snmp): csOutputTable in TKOC-CONSOLE-SERVER-MIB`

---

### Task 2: "Alert when off" stored with the names

**Files:**
- Modify: `pi/web/console_web/power.py` (`load`, `_save`, `save_names`, `forget`, `_fit`, `_remember`, `read_boards`)
- Test: `pi/web/tests/test_power.py`

**Interfaces:**
- Produces:
  - `power.load_alerts(settings) -> dict[int, list[bool]]`: one bool per output, the same length as that board's names. A board with names but no flags gives all `False`.
  - `power.save_names(settings, board: int, names: list, alerts: list[bool] | None = None) -> None`. `None` keeps the stored flags.
  - `power.forget(settings, board)` also removes the flags.
  - Each entry of `read_boards(...)["boards"]` gets `"alerts": list[bool]`, as long as its `"names"`, also for silent remembered boards.
- File format (decided): `power.json` keeps `{"1": [names...], ...}` and gets a top-level `"alerts": {"1": [false, true, ...]}`. `load()` already ignores keys that are not board numbers, so older code still reads the file.

- [ ] **Step 1: Write the failing tests**

```python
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
```

In `test_setup_saves`, or where `read_boards` is tested, assert `read_boards(...)["boards"][0]["alerts"] == [False] * 16` for a fresh board.

- [ ] **Step 2: Run.** `T -k alerts`. Expected: FAIL with `AttributeError: module 'console_web.power' has no attribute 'load_alerts'`.

- [ ] **Step 3: Implement.** Make `_fit` work on any per-output list with a fill value (`""` for names, `False` for flags), and apply it to the flags wherever it is applied to the names (`_remember`, `read_boards`). `_save(settings, names, alerts)` writes both under `_file_lock`, as today. Flags that are not bools read as `False`.

- [ ] **Step 4: Run.** `T -k "power"`. Expected: PASS, with the existing power tests unchanged.

- [ ] **Step 5: Commit** (`power.py`, `test_power.py`): `feat(power): keep an "alert when off" flag per output with the names`

---

### Task 3: Outputs in SNMP, and only boards seen since the start

**Files:**
- Modify: `pi/web/console_web/snmp_data.py` (`Memory`, `collect`, `_power`, `main`)
- Modify: `pi/web/tests/fake_pi.py` (`FakePi.collect`, `FakePi.write` take `memory=None`)
- Test: `pi/web/tests/test_snmp_data.py`

**Interfaces:**
- Consumes: `read_boards` entries with `"alerts"` (Task 2), and the `OIDS` of Task 1.
- Produces:

```python
@dataclass
class Memory:
    power: set[int] = field(default_factory=set)                        # power boards that answered since the start
    faults: dict[tuple[int, int], int] = field(default_factory=dict)    # (board, output) -> readings in a row off by fault
```

  - `collect(settings, seen: set, run=subprocess.run, read=Path.read_text, memory: Memory | None = None) -> Answers`. `None` means a fresh `Memory()`, so existing calls stay valid. `main()` keeps one `Memory` for the life of the service.
  - `FakePi.collect(seen, memory=None)` and `FakePi.write(seen, age=0, memory=None)` pass it through.

Rules (from the spec):

- A `read_boards` entry **without** `"error"`: add it to `memory.power`, then write its `csPowerTable` row, its ENTITY row and its output rows.
- An entry **with** `"error"`: write its `csPowerTable` row (`notAnswering`) and ENTITY row only if `board in memory.power`. Otherwise leave it out. `read_boards` only returns silent boards that `power.json` remembers, so Forget already removes it.
- Output rows: for `o` in `1..model`, skipping `o in d.get("missing", [])`. Write `csOutputBoard=b`, `csOutputNumber=o`, `csOutputName=names[o-1]`, and the state at index `b*100+o`.
- Fault count: `faults[(b,o)] = faults.get(...,0)+1` when `o in wanted and o not in on and o not in cycling`, else delete the key. The state is `on` if `o in on`, `offAlert` if `alerts[o-1]` and the count is >= 2, else `off`. Clear the counts of boards that have no rows this reading.

- [ ] **Step 1: Write the failing tests**

```python
def test_outputs_and_names(pi):
    pi.settings.power_json.write_text(json.dumps({"1": ["core-sw"] + [""] * 15}))
    a = pi.collect(set())
    assert (get(a, "csOutputBoard", 101), get(a, "csOutputNumber", 101), get(a, "csOutputName", 101)) == (1, 1, "core-sw")
    assert get(a, "csOutputState", 101) == "on" and get(a, "csOutputState", 103) == "off"
    assert get(a, "csOutputState", 116) == "off" and get(a, "csOutputState", 117) is None


def test_fault_alerts_only_when_ticked_after_two_readings(pi):
    power.save_names(pi.settings, 1, [""] * 16, [False, True, False] + [False] * 13)
    pi.power[0].update(on=[1], wanted=[1, 2, 3])          # 2 ticked, 3 not: both off by fault
    m = snmp_data.Memory()
    assert get(pi.collect(set(), m), "csOutputState", 102) == "off"
    a = pi.collect(set(), m)
    assert get(a, "csOutputState", 102) == "offAlert" and get(a, "csOutputState", 103) == "off"


def test_fault_count_restarts(pi):                          # Review Focus 4
    power.save_names(pi.settings, 1, [""] * 16, [False, True] + [False] * 14)
    m = snmp_data.Memory()
    pi.power[0].update(on=[1], wanted=[1, 2]); pi.collect(set(), m)
    pi.power[0].update(on=[1, 2], wanted=[1, 2]); pi.collect(set(), m)
    pi.power[0].update(on=[1], wanted=[1, 2])
    assert get(pi.collect(set(), m), "csOutputState", 102) == "off"


def test_cycle_and_deliberate_off_never_alert(pi):         # Review Focus 3
    power.save_names(pi.settings, 1, [""] * 16, [True] * 16)
    pi.power[0].update(on=[1], wanted=[1, 2], cycling=[2])
    m = snmp_data.Memory()
    pi.collect(set(), m)
    a = pi.collect(set(), m)
    assert get(a, "csOutputState", 102) == "off" and get(a, "csOutputState", 105) == "off"   # 5: not wanted


def test_power_boards_only_when_seen_since_start(pi):      # Review Focus 5
    m = snmp_data.Memory()
    pi.collect(set(), m)
    pi.power = []
    a = pi.collect(set(), m)
    assert get(a, "csPowerStatus", 1) == "notAnswering" and get(a, "csOutputState", 101) is None
    assert get(pi.collect(set(), snmp_data.Memory()), "csPowerStatus", 1) is None       # after a restart
    power.forget(pi.settings, 1)
    assert get(pi.collect(set(), m), "csPowerStatus", 1) is None                        # Forget: at once


def test_silent_half_of_a_32_has_no_output_rows(pi):
    pi.power = [{**power_board(1), "model": 32, "on": [1], "wanted": [1], "missing": list(range(17, 33))}]
    a = pi.collect(set())
    assert get(a, "csOutputState", 116) == "off" and get(a, "csOutputState", 117) is None
```

Change the two existing lines that expect `notAnswering` after `pi.power = []` with a fresh `set()` (`test_pi_and_power` and `test_power_switch_32_is_one_row`) to use one `Memory` across both collects. Add `from console_web import power` to the imports.

- [ ] **Step 2: Run.** `T -k "snmp_data"`. Expected: the new tests FAIL (`TypeError: collect() takes...` / missing `Memory`).

- [ ] **Step 3: Implement** the rules above in `snmp_data.py`, and pass `memory` through in `fake_pi.py`.

- [ ] **Step 4: Run.** `T -k "snmp_data"`. Expected: PASS, with the pass-script walk tests (`test_pass_walks_everything_once_in_order`) still passing, now including the new rows.

- [ ] **Step 5: Commit** (`snmp_data.py`, `fake_pi.py`, `test_snmp_data.py`): `feat(snmp): power outputs, faults after two readings, boards seen since the start`

---

### Task 4: The tick box on the Power setup page

**Files:**
- Modify: `pi/web/console_web/templates/power_setup.html` (a checkbox per output, inside each output's row)
- Modify: `pi/web/console_web/routes_power.py` (`setup_save`, `save`)
- Docs: `pi/README.md` and `docs/pi-admin-guide.md` where they describe the Power setup page, `CHANGELOG.md` (today's date)
- Test: `pi/web/tests/test_power.py`

**Interfaces:**
- Consumes: `power.save_names(settings, board, names, alerts)` and `read_boards` `"alerts"` (Task 2).
- Form field per output: `alert{i}` (`i` = 1..count), value `"1"` when ticked. The form dict gets `"alerts": list[bool]`. A silent board saves names and ticks.
- Audit: `power_setup` gets `alerts="<comma list of ticked outputs>"` (or empty). That's the builder's choice the spec allows, decided here.

- [ ] **Step 1: Write the failing tests**

```python
def test_setup_saves_alert_ticks(web, settings):
    c, csrf = web(Role.ADMIN)          # as in test_setup_saves
    form = {"csrf": csrf, **{f"name{i}": "" for i in range(1, 17)}, "alert2": "1", "alert9": "1", **SETTINGS_FORM}
    assert c.post("/power/1/setup", data=form).status_code == 303
    assert [i + 1 for i, v in enumerate(power.load_alerts(settings)[1]) if v] == [2, 9]
    page = c.get("/power/1/setup").text
    assert 'name="alert2" value="1" checked' in page and 'name="alert3" value="1" checked' not in page
```

Use the same client and settings helpers `test_setup_saves` uses; `SETTINGS_FORM` means its valid `delay_s`/`restore`/`boot_s`/`limit_a` fields.

- [ ] **Step 2: Run.** `T -k alert_ticks`. Expected: FAIL (the ticks are not saved).

- [ ] **Step 3: Implement.** Add a checkbox in each output's `input-group`. Label: **"Alert on fault"**, with `title`/`aria` text "Alert in LibreNMS when this output loses power by fault (not when switched off)". `id="alert{i}"`, and a `<label for>` that screen readers announce with the output number. Below the grid add one `form-text` line: "Alert on fault: LibreNMS alerts when the board wants the output on but it has no power. Switching it off never alerts." Read `alert{i}` in `setup_save` and pass the list to `save_names`.

- [ ] **Step 4: Run.** `T -k power`. Expected: PASS.

- [ ] **Step 5: Docs.** `git grep -n -i "What is connected\|power board.*name\|setup page"` in `pi/README.md` and `docs/pi-*.md`, add one sentence on the tick box where the names are described, and add a `CHANGELOG.md` line. `docs/img/web-power*.png` show the Power page, not the setup page, so they stay.

- [ ] **Step 6: Commit** (template, route, test, docs): `feat(web): "Alert on fault" per power output on the setup page`

---

### Task 5: LibreNMS sensors, alert rule, simulator and docs

**Files:**
- Modify: `librenms/os_discovery/consoleserver.yaml` (a state sensor for `csOutputState`)
- Modify: `librenms/alert_rules.py` (`BOARD_RULES`: a new rule)
- Modify: `librenms/test/simulate.py` (one `Memory`, and a ticked output off by fault)
- Test: `librenms/test/test_librenms.py`
- Docs: `docs/librenms.md` (the sensor table row for Power Switch, the alert table), `librenms/README.md` if it lists sensors, `docs/diagrams/librenms.excalidraw`/`.svg` if they name the sensors, `CHANGELOG.md`

**Interfaces:**
- Consumes: `OIDS["csOutput*"]` (Task 1), `snmp_data.Memory` and `FakePi.write(seen, age, memory)` (Task 3), `power.save_names(..., alerts)` (Task 2).

- [ ] **Step 1: Write the failing test** in `test_librenms.py`:

```python
def test_power_outputs_sensor_and_rule():
    s = next(s for c, s in SENSORS if c == "state" and name(s) == "csOutputState")
    assert s["oid"] == "TKOC-CONSOLE-SERVER-MIB::csOutputTable"
    assert {x["descr"]: x["generic"] for x in s["states"]} == {"on": 0, "off": 0, "offAlert": 2}
    assert "csOutputBoard" in s["group"] and "csOutputName" in s["descr"]
    rule = next(r for r in alert_rules.BOARD_RULES if r["name"] == "Console Server: power output off")
    assert rule["severity"] == "critical" and rule["builder"] == alert_rules._state("csOutputState", "3")
```

The existing `test_sensor_matches_the_mib` checks `num_oid`, `index` and `states` of the new sensor automatically. Check that the `{{ $csOutputBoard }}`/`{{ $csOutputName }}` syntax is what LibreNMS 26 supports for other columns of the same table (see existing definitions in the LibreNMS container: `grep -rl "{{ \$" /opt/librenms/resources/definitions/os_discovery | head`). Use `descr: 'Output {{ $csOutputNumber }} {{ $csOutputName }}'`.

- [ ] **Step 2: Run.** `T -k power_outputs_sensor_and_rule`. Expected: FAIL with `StopIteration`.

- [ ] **Step 3: Implement** the sensor (`value: TKOC-CONSOLE-SERVER-MIB::csOutputState`, `num_oid: '.1.3.6.1.4.1.63050.100.5.1.1.5.{{ $index }}'`, `index: 'csOutputState.{{ $index }}'`, `group: 'Power Switch {{ $csOutputBoard }}'`, states as in Global Constraints). Add the rule after "power input at its limit", with notes: "An output with Alert on fault ticked has no power although the board wants it on: current limit, relay driver, or it never came on." plus the two Power Switch troubleshooting links used by "power board fault". In `simulate.py`, keep one `snmp_data.Memory()` next to `seen` for every `pi.write`, and at start call `power.save_names(pi.settings, 1, ["demo-sw"] + [""] * 15, [False, True] + [False] * 14)` with `pi.power[0]["wanted"]` extended by output 2 (not in `on`), so output 2 is `offAlert` from the second write.

- [ ] **Step 4: Run.** `T` (everything). Expected: PASS.

- [ ] **Step 5: Docs.** In `docs/librenms.md`: add "state of each output, with its name" to the Power Switch row, add the rule to the alert table ("power output off" | critical | "an output ticked *Alert on fault* has no power: current limit, relay driver, or a dead output; see the Power Switch troubleshooting"), and say in the install section that `mibs/consoleserver/` must be replaced after this update. Also say to run `alert_rules.py` again. Run `git grep -n "outputs that are on"` and fix every place that describes the Power Switch sensors. Run `python3 tools/check_links.py`. Add a `CHANGELOG.md` line.

- [ ] **Step 6: Commit** (yaml, alert_rules, simulate, test, docs): `feat(librenms): a state sensor per power output and the "power output off" alert`

---

### Task 6: Try it in the local LibreNMS and on the Pi (with the user)

This task changes live systems, so ask the user before each step.

- [ ] **Step 1:** Mount the console server files into the local `lnms-test` container, as the RF-Power-Monitor files are (`os_detection`, `os_discovery`, MIB to `mibs/consoleserver/TKOC-CONSOLE-SERVER-MIB`, icons, `plugins/ConsoleServer`). Recreate the container and check that `lnms` loads the definitions.
- [ ] **Step 2:** Deploy to the Pi at 10.250.1.190 with `setup.sh`, as before.
- [ ] **Step 3:** Point LibreNMS device 2 at 10.250.1.190 and rediscover it (`lnms device:rediscover` / `./discovery.php -h <id>`). Expected: OS "TKOC Console Server", hardware CON0116, and output sensors if a power board is connected.
- [ ] **Step 4:** Run `librenms/alert_rules.py` against the local LibreNMS (it needs an API token from the user).
