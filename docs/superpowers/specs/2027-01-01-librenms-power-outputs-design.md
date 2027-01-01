# Power outputs in LibreNMS, with an optional alert per output

## Intent

LibreNMS already knows the console servers (`librenms/`, TKOC-CONSOLE-SERVER-MIB, commit 1009be5). For each
Power Switch 16 or 32 it shows the board's state, 24 V, input currents, current limit and **how many** outputs are
on, but not **which**. The user wants:

1. **The state of each output in LibreNMS**, with the output's name.
2. **An alert per output, off by default, on faults only.** The user picks the outputs that should raise an alert
   when they lose power without anyone asking for it. No output alerts until someone ticks it. Switching an output
   off on purpose, or a power cycle, never alerts.
3. **Only the boards that are present.** A board that answered since the Pi started and then stops answering still
   shows as "not answering" and alerts. After a restart only boards that answer are shown. Today a power board
   stays in SNMP for good once it has been seen, because `power.json` remembers it.

## Goals

- One state sensor per output of every power board that answers. A Power Switch 16 has outputs 1-16, a 32 has 1-32.
- The output's name from the Power setup page is in the sensor's description in LibreNMS.
- An admin ticks **Alert when off** (meaning: alert when it loses power by fault) per output on the Power setup
  page. All boxes are unticked by default, and the setting is kept across restarts.
- An output with the box ticked raises an alert in LibreNMS when it is **off by fault**: the board wants it on, it is
  not on, and it is not in a power cycle. Other outputs never alert, and no output alerts for being switched off.
- Power boards in SNMP follow the rule the console boards already have: present, or answered since the start.

## Non-goals

- No alert when an output turns **on**.
- No alert when an output is switched off on purpose: from the Power page, by the "after a power cut" setting
  (`restore`), or during a power cycle. The user chose faults only.
- No switching of outputs from LibreNMS: SNMP stays read-only.
- No change to what the **Power page** shows. It keeps listing remembered boards with their names, so names are not
  lost while a board is unplugged. Only SNMP, and so LibreNMS, changes.
- No alert choice inside LibreNMS (approach B below).

## Anti-goals (a failure even if it works)

- Any output alerting without someone having ticked it, including right after the update or when a new board is
  plugged in.
- Existing LibreNMS graphs or sensors of a console server renumbered or lost: the MIB numbering rule in
  `snmp_objects.py` must hold (add at the end only).
- A board that breaks just vanishing without an alert while the Pi keeps running.

## Constraints

- The numbering rule of `pi/web/console_web/snmp_objects.py`: only add at the end of a list, never move or remove. A
  new table goes in a **new group** after `csPower`, so it becomes group 5 (`...63050.100.5`). Then run
  `pi/snmp/gen_mib.py` to regenerate `TKOC-CONSOLE-SERVER-MIB.txt`.
- `console-snmp.service` (`snmp_data.py`) already reads every power board once a minute with `power.read_boards`.
  Each answering board gives `on` (outputs with power), `wanted` (outputs asked to be on), `cycling` (outputs off
  for a power cycle), `missing` (outputs of a silent half of a Power Switch 32) and `names`. No new hardware reads
  are needed.
- LibreNMS polls every 5 minutes, so an alert comes a few minutes after a fault starts. That is acceptable.
- `librenms/alert_rules.py --exclude-boards-from-global` removes console servers from LibreNMS's global "State
  Sensor Critical" rule. So the output alert needs **its own rule** in `alert_rules.py`; it must not rely on the
  global one. LibreNMS's global "State Sensor Warning" rule still applies to every device, so no output state may be
  a warning.
- The `CLAUDE.md` documentation rule applies: `pi/README.md`, `docs/pi-*.md` where they describe the Power page,
  `librenms/README.md`, `docs/librenms.md` (the sensor and alert tables), `docs/pi-ansible.md` if it lists the MIB,
  the pictures of the Power setup page, `CHANGELOG.md`, and the LibreNMS diagram if it shows the sensors.

## Approaches considered

- **A. Choose on the console server (picked by the user).** A tick box per output on the Power setup page. The Pi
  reports each output as `on`, `off` or `offAlert`. LibreNMS maps `offAlert` to critical and the others to ok, and a
  rule in `alert_rules.py` alerts on it. The choice lives next to the output's name and survives a rename, and
  LibreNMS needs no per-output setup. The cost is one more column on the setup page, and only an admin can change it.
- **B. Choose in LibreNMS.** The Pi reports plain on/off, and the user edits a LibreNMS rule to list outputs by name
  or number. It needs no Pi UI, but the rule expressions are clumsy, and renaming an output silently breaks them.
  Not picked.
- **C. LibreNMS's per-sensor alert switch.** Off would be critical, and the user turns alerting off per sensor.
  Rejected: LibreNMS turns alerting on for every new sensor, so every off output would alert at first. That breaks
  "off by default".

For missing boards the user picked **"alert, then forget after a restart"** over "just disappear". For what
counts as "off", the user picked **faults only** over "faults and deliberate switching off".

## Design (decided)

### Which boards are in SNMP

- `collect()` already keeps `seen` for console boards: the boards that answered since `console-snmp.service`
  started. Power boards get the same rule, with their own set: a power board is in SNMP if it answers now, or if it
  answered since the start **and** `power.json` still remembers it.
- So **Forget** on the Power page takes a board out of SNMP at once, also when it answered since the start
  (builder check; Claude's call). An admin forgetting a board has said it is gone on purpose.
- This applies to the `csPowerTable` rows, the ENTITY-MIB rows of power boards, and the new output rows.
- "Restart" means the service starting again. That happens when the Pi reboots, and also when `setup.sh` runs. This
  is accepted.
- An answering board has all its outputs in the table, except the outputs of a silent half of a Power Switch 32
  (`missing`). Those are left out (builder check; Claude's call): the board is already `problem` and alerts through
  "power board fault", so they must not add one alert per output.
- A "not answering" board keeps its `csPowerTable` row with `csPowerStatus = notAnswering`, which already alerts
  through "power board fault", but it has **no output rows**. Its output sensors in LibreNMS stop updating, and
  LibreNMS removes them at the next discovery.

### The new table: `csOutputTable` (group `csOutputs`, `...63050.100.5`)

One row per output of every answering power board.

| Column | Type | Meaning |
|---|---|---|
| `csOutputIndex` | Integer32 | `board * 100 + output`, e.g. 107 = board 1, output 7; 325 = board 3, output 25 |
| `csOutputBoard` | Integer32 (1..4) | board number, as in `csPowerIndex` |
| `csOutputNumber` | Integer32 (1..32) | output number on that board |
| `csOutputName` | DisplayString | the name from the Power setup page, or empty |
| `csOutputState` | `{on: 1, off: 2, offAlert: 3}` | see below |

A Power Switch 32 is one board (1 or 3), so its outputs are 1-32 under that board number, the same as the Power page.

How `csOutputState` is worked out from the board's data:

- `on`: the output is in `on`.
- `offAlert`: **Alert when off** is ticked, and the output is off by fault: in `wanted`, not in `on`, not in
  `cycling`, **for `max(3, ceil((boot_s + 1 + 64 * delay_s) / 60) + 1)` readings in a row** of console-snmp.service
  (one a minute, kept in the service's memory like `seen`), worked out per board from its own settings. That is longer
  than the board's normal turn-on queue after a power cut: the firmware waits `boot_s` + 1 s, each linked board waits
  for the boards before it (at most 64 outputs, one every `delay_s`), then its own outputs come on one every `delay_s`
  (power-16/firmware/src/power.h). With the default settings (5 s, 1.0 s) it is 3 readings, at least 2 minutes; with
  the maximums (255 s, 10 s) 16 readings. A missing or unreadable `boot_s`/`delay_s` counts as the firmware default.
  The count also keeps out an output that was just switched on. Faults are the current limit reached, a relay driver
  fault, or an output that never comes on. The count starts again when the output comes on, or its half of a Power
  Switch 32 stops answering.
- `off`: everything else, including an unticked output that is off by fault, and any output switched off on purpose.

The enum cannot change later (add-only numbering), so it is fixed now at these three values.

### The setting: "Alert when off"

- On the **Power setup page** (`/power/{board}/setup`, admin only), each output's name field gets a tick box beside
  it. It is saved with the names, by the same Save button.
- It is stored with the names in `power.json` and follows the same rules: it is kept while the board is unplugged,
  moves with the names when a board turns out to be one 32 instead of two 16s (and back), and is removed by
  **Forget**.
- An older `power.json` without it reads as "no output alerts".

### LibreNMS

- `librenms/os_discovery/consoleserver.yaml`: a state sensor per row of `csOutputTable`:
  - `state_name: csOutputState`
  - `descr`: `Output {csOutputNumber}` plus `: {csOutputName}` when the name is not empty
  - `group: 'Power Switch {csOutputBoard}'`, so the outputs sit with their board's other sensors
  - `index: 'csOutputState.{{ $index }}'`
  - states: `on` generic 0 (ok), `off` generic 0 (ok), `offAlert` generic 2 (critical). No state is a warning
    (generic 1), because LibreNMS's global "State Sensor Warning" rule would then alert without anyone ticking.
- `librenms/alert_rules.py`: a new rule **"Console Server: power output off"**, severity critical, built with the
  existing `_state("csOutputState", 3)` pattern (sensor alert on, device up). It is mapped to the Console Server
  group like the others. Its notes say the output lost power by fault (current limit, relay driver, or it never
  came on) and point to the Power Switch troubleshooting guides.
- The MIB file in LibreNMS (`mibs/consoleserver/`) is replaced by the regenerated one.

### Order of rollout

As with 1009be5: update LibreNMS (definitions and MIB) first, then the Pis, then run `alert_rules.py` again.

## Left to the builder

- How the tick box looks on the setup page (checkbox or switch, placement in the 8-per-row grid), as long as it sits
  with its output's name and keyboard and screen reader users can use it.
- The label text of the tick box, as long as it says the alert is for losing power by fault, not for switching off.
- Whether the Power page itself shows a small mark on outputs that alert.
- How the flag is stored inside `power.json` (e.g. a parallel list per board), as long as the rules above hold and
  old files still load.
- The exact `descr` template syntax LibreNMS needs for using other columns of the row. If LibreNMS cannot build the
  name conditionally, `Output {n} {name}` is acceptable.
- Tests: `test_snmp_data.py` (table rows, the present/seen/forgotten rule for power boards, the 2-minute fault rule,
  cycling and deliberate off giving `off`, a silent half left out), the power name and flag storage tests (including
  16/32 moves and Forget), the setup page route, `librenms/test/test_librenms.py` and `simulate.py` (give the
  simulated Power Switch 16 a few outputs on, and one ticked output off by fault).
- Whether the audit line for saving the setup page lists which output alerts were turned on or off.
