# Web UI Restyle and LLDP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add LLDP to the Pi console server and restyle the web interface with Bootstrap 5.3 and Material Icons. LLDP announces the Pi, shows its switch neighbour, can be configured in Settings and is exposed over SNMP for LibreNMS.

**Architecture:**
- LLDP follows the existing pattern:
  - The web app stores the settings and calls the root helper (`sudo -n console-web-helper <verb>`, JSON on stdin).
  - The helper writes `/etc/lldpd.d/console-web.conf` and manages `lldpd`.
  - Neighbour data is read through a read-only helper verb and cached in the app.
  - snmpd becomes the AgentX master, so lldpd's LLDP-MIB is reachable over SNMP.
- The restyle swaps `base.html`, the templates and `app.css` for Bootstrap markup. Bootstrap and the icons are served from the Debian package directories, the same way `/xterm` is served today.

**Tech Stack:** FastAPI, Jinja2, Bootstrap 5.3.5 (`libjs-bootstrap5`), Material Icons 6.7.0 (`fonts-material-design-icons-iconfont`), lldpd 1.0.18, Net-SNMP AgentX, pytest.

**Spec:** docs/superpowers/specs/2026-12-13-web-ui-bootstrap-design.md. It builds on docs/superpowers/specs/2026-12-13-pi-web-interface-design.md.

## Global Constraints

- **No internet.** Nothing is loaded from the internet: no CDN, no Google Fonts. All assets are served by the Pi.
- **Bootstrap:** from `/usr/share/javascript/bootstrap5` (Debian `libjs-bootstrap5` 5.3.5), mounted at `/bootstrap`.
- **Icons:** from `/usr/share/fonts/...` of Debian `fonts-material-design-icons-iconfont` 6.7.0, mounted at `/icons`.
  - Markup: `<span class="material-icons" aria-hidden="true">name</span>`.
  - Check the real path on the Pi with `dpkg -L fonts-material-design-icons-iconfont`.
- **Restyle scope:** the restyle changes no routes, roles, permissions, CSRF, helper verbs or behaviour.
  - Tests that check exact HTML may be updated only where the markup changed and the meaning did not.
- **Root helper:**
  - The helper stays the only privileged path. New verbs: `lldp-apply` and `lldp-neighbors`. The allowlist stays strict.
  - The sudoers rule is unchanged.
  - The helper writes files only through its existing `write_atomic` (O_NOFOLLOW, fd-based chown/chmod).
- **Secrets:** passwords, tokens and SNMP communities are never written to logs, the journal, the audit log or reports.
- **LLDP:**
  - Interface `eth0` only.
  - Default description `Console server (48 x RS-232)`.
  - Neighbour cache 30 s.
  - Neighbour card visible to Viewer and above. LLDP settings are Admin only.
- **SNMP:** LLDP-MIB `1.0.8802.1.1.2` must answer on the configured v2c community and the v3 user.
- **Colour mode:** follows `prefers-color-scheme` by default. The override is stored in `localStorage` key `cw-theme` with the values `light`, `dark` or `auto`.
  - The theme is applied before the first paint, by a static `/static/theme.js` loaded in `<head>`, not by an inline script.
- **Process:**
  - Tests: `.venv-web/Scripts/python -m pytest pi/web/tests -q` on the PC must pass. On the Pi, install as described in pi/README.md and run the suite there for tasks that touch the helper or setup.
  - Pi sudo: `sed -n 's/^password=//p' Secrets/reabarrypi.md | ssh admin@10.132.0.132 'sudo -S -p "" ...'`. Never print the password.
  - No real IP changes on the Pi.
  - Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **The switch sends no LLDP, or lldpd is stopped.** The status card says "No LLDP neighbour seen" or "LLDP is off". The status API never returns 500.
2. **Odd neighbour data.** Two neighbours (an unmanaged switch passing frames on), a missing port description, or a non-ASCII system name. All neighbours are listed, and the text is escaped by Jinja.
3. **SNMP disabled in the web UI while LLDP is enabled.** lldpd keeps announcing. Turning SNMP back on restores LLDP-MIB with no lldpd restart needed (lldpd re-connects to AgentX on its own).
4. **Dark mode on every page.** No hard-coded light backgrounds remain from the old app.css. The terminal page stays readable in both modes.
5. **Narrow laptop window (1280 × 720) with 48 ports.** The ports table needs no horizontal scrolling. The menu folds into a button below the `lg` breakpoint.

---

### Task 0: Leftovers from the previous branch's final review

**Files:** `pi/web/helper/console-web-helper` (`verb_net_confirm`), the confirm failure text in `pi/web/console_web/templates/net_confirm.html` and its route, and `docs/superpowers/specs/2026-12-13-pi-web-interface-design.md` (Safe apply bullet).

- [ ] **Step 1: Write the failing test.**
  - Test name: `test_net_confirm_cert_oserror_after_save_reports_saved`.
  - Setup: `generate_cert` raises `OSError` after the disk profile has been saved.
  - Expected: the helper returns success with `"cert_error": <message>`, the profile is saved, and the change is NOT reported as rolled back.
- [ ] **Step 2: Fix the helper.** In `verb_net_confirm`, catch `(HelperError, OSError)` around `generate_cert`.
- [ ] **Step 3: Fix the confirm failure text.** The page must not claim that the Pi "will go back to the old settings" unless the helper reports that the checkpoint is still pending.
- [ ] **Step 4: Fix the spec.** The Safe apply bullet says that an NM restart comes back on the disk profile. Change it to "a reboot", and add a note that an NM restart inside the window keeps the unconfirmed settings until a reboot.
- [ ] **Step 5: Run the suite and commit.**
  - Run `.venv-web/Scripts/python -m pytest pi/web/tests -q`.
  - Commit message: `fix(web): confirm reports cert errors after save; accurate rollback text`.

### Task 1: LLDP — lldpd, helper verbs, SNMP AgentX, settings and status card

**Files:**
- Modify: `pi/setup.sh`: install `lldpd`; write `/etc/default/lldpd` with `DAEMON_ARGS="-x -I eth0"`; seed `/etc/console-web/lldp.json` if it is missing; restart lldpd.
- Modify: `pi/web/helper/console-web-helper`: add the verbs `lldp-apply` and `lldp-neighbors` and add them to `VERBS`.
- Modify: `pi/web/console_web/config.py`: add `Settings.lldp_json` (`etc_dir / "lldp.json"`) and `Settings.lldp_conf` (`root / "etc/lldpd.d/console-web.conf"`).
- Modify: `pi/web/console_web/render.py`:
  - add `lldpd_conf(cfg: dict) -> str`;
  - `snmpd_conf` gains the AgentX lines.
- Create: `pi/web/console_web/lldp.py`: `parse_neighbors(data: dict) -> list[dict]` and `NeighborCache`.
- Modify: `pi/web/console_web/routes_settings.py`: add `POST /settings/lldp`.
- Modify: `pi/web/console_web/routes_status.py`: `/api/status` gains the key `lldp`.
- Modify: `pi/web/console_web/templates/settings.html`, `status.html` and `static/app.js`: the LLDP form and the neighbour card, in the current plain style (Task 2 restyles them).
- Modify: `pi/README.md`: an LLDP section, including the LibreNMS note.
- Tests:
  - `pi/web/tests/test_lldp.py` (new);
  - `test_render.py`, `test_helper.py`, `test_settings.py` and `test_status.py`;
  - fixture `pi/web/tests/data/lldpcli-neighbors.json` (real output captured from the Pi).

**Interfaces:**
- **`render.lldpd_conf(cfg)`:**
  - Input: `cfg = {"enabled": bool, "description": str}`.
  - Output: these lines, followed by a newline:
    - `# Managed by console-web. Changes are overwritten.`
    - `configure system interface pattern eth0`
    - `configure system description "<description>"`
  - The description goes through `validate.snmp_text`.
- **`render.snmpd_conf`:** always adds these lines, whether SNMP is enabled or not, so lldpd can attach:
  - `master agentx`
  - `agentXSocket unix:/var/agentx/master`
  - `agentXPerms 0660 0550 root _lldpd`
- **Helper verb `lldp-apply`:**
  - Payload: `{"enabled": bool, "description": str}`.
  - Validates the payload, then writes `lldp.json` (root:consoleweb 0640) and `lldp_conf` (root:root 0644).
  - If enabled: `systemctl enable lldpd` and `systemctl restart lldpd`. If not: `systemctl disable --now lldpd`.
  - Returns `{"ok": true}`.
- **Helper verb `lldp-neighbors`:**
  - Payload: `{}`.
  - Runs `lldpcli -f json show neighbors details`. Returns `{"running": bool, "raw": <parsed json>}`, where `running` is false if lldpd is not active.
  - Takes no arguments from the payload.
- **`lldp.parse_neighbors(raw)`:**
  - Returns a list of dicts with the keys `system_name`, `port_id`, `port_descr`, `mgmt_ip`, `vlan`, `age`.
  - Missing fields are `""`.
  - It accepts lldpcli's single-object and list shapes.
- **`lldp.NeighborCache(fetch, ttl=30.0, clock=time.monotonic)`:**
  - `.get() -> dict`, which returns `{"enabled": bool, "running": bool, "neighbors": [...], "error": str|None}`.
  - `fetch` is called at most once per `ttl`.
- **`/api/status`:** gains `"lldp": NeighborCache.get()`.
- **`POST /settings/lldp`:**
  - Admin, CSRF.
  - Form fields `enabled` (checkbox) and `description`.
  - Audit event `lldp_apply`.
  - Invalidates the cache.

- [ ] **Step 1: Capture real data on the Pi**
  1. Install `lldpd` on the Pi by hand.
  2. Run `lldpcli -f json show neighbors details` and save the output as `pi/web/tests/data/lldpcli-neighbors.json`. Remove any value you would not want committed; LLDP data is normally safe.
  3. Also record the output with no neighbours, from `lldpcli -f json show neighbors details` with lldpd just restarted. Save it as `lldpcli-empty.json`.
- [ ] **Step 2: Write failing tests**
  - **`test_lldp.py`:**
    - `test_parse_real_fixture`: system_name and port_id are not empty and match the fixture.
    - `test_parse_empty`: returns `[]`.
    - `test_parse_two_neighbors`: two interfaces in the list shape give 2 entries.
    - `test_parse_missing_fields`: gives `""` and does not raise.
    - `test_cache_ttl`: two `get()` calls within 30 s give 1 fetch. Advancing the clock 31 s gives 2 fetches.
    - `test_cache_helper_error`: `error` is set, `neighbors` is `[]`, and nothing raises.
  - **`test_render.py`:**
    - `test_lldpd_conf`: exact text for `{"enabled": True, "description": "Console server (48 x RS-232)"}`.
    - `test_lldpd_conf_rejects_quote_newline`: raises.
    - `test_snmpd_conf_has_agentx_when_enabled_and_disabled`.
  - **`test_helper.py`:**
    - `test_lldp_apply_writes_files_and_enables`, with systemctl calls faked as in the existing helper tests.
    - `test_lldp_apply_disable_stops`.
    - `test_lldp_apply_rejects_bad_description`.
    - `test_lldp_neighbors_ignores_payload`.
  - **`test_settings.py`:**
    - Admin POST saves and audits.
    - Operator gets 403.
    - Missing CSRF is rejected.
  - **`test_status.py`:** `/api/status` has `lldp`. A helper failure still gives 200.
- [ ] **Step 3: Run the tests and see them fail**
  Run: `.venv-web/Scripts/python -m pytest pi/web/tests -q`
  Expected: the new tests FAIL; everything else passes.
- [ ] **Step 4: Implement the code to the interfaces above**
- [ ] **Step 5: Run the tests and see them pass**
  Run: `.venv-web/Scripts/python -m pytest pi/web/tests -q`
  Expected: all pass.
- [ ] **Step 6: Install on the Pi and verify live**
  - Run setup as in the README. Then on the Pi:
    - `systemctl is-active lldpd` gives `active`.
    - `lldpcli show configuration` shows the description and the eth0 pattern.
    - `lldpcli show neighbors` lists the switch.
    - `snmpwalk -v2c -c <community> localhost 1.0.8802.1.1.2.1.4` returns rows. Temporarily enable SNMP for this, as in Task 11 of the previous plan, read the community without printing it, and disable SNMP again afterwards if it was off.
    - The `/api/status` JSON (logged in) contains the neighbour.
  - Disable LLDP in Settings: `systemctl is-active lldpd` gives `inactive`, and the status card says LLDP is off. Then re-enable it.
  - Record the results in the report.
- [ ] **Step 7: Commit**
  ```bash
  git add pi/setup.sh pi/README.md pi/web
  git commit -m "feat(web): LLDP announce, neighbour card, settings and AgentX for SNMP"
  ```

### Task 2: Bootstrap shell, theme and the everyday pages

**Files:**
- Modify: `pi/setup.sh`: install `libjs-bootstrap5` and `fonts-material-design-icons-iconfont`.
- Modify: `pi/web/console_web/app.py`: mount `/bootstrap` and `/icons` only if the directory exists, like `XTERM_DIR`.
- Create: `pi/web/console_web/static/theme.js`: applies `data-bs-theme` from `localStorage["cw-theme"]` or the system preference, and wires the toggle.
- Rewrite: `pi/web/console_web/templates/base.html` with:
  - Bootstrap CSS;
  - `/icons/material-icons.css`, or the CSS the package ships;
  - `theme.js` in `<head>`;
  - the bundle JS at the end of `<body>`;
  - a side menu, which is an `offcanvas-lg`, with an icon on each item;
  - a top bar with the page title block, the theme toggle and a user dropdown (Account, Log out form with CSRF).
- Restyle: `login.html`, `status.html` (cards; red badges for throttled or under-voltage; the LLDP card from Task 1), `housekeeping.html` (cards per board; out-of-range in red), `ports.html` (`table-sm`, filter input, up/down badges, Open/Spy buttons), `terminal.html` (terminal fills the viewport; slim `btn-group` toolbar with the port name and a Spy badge) and `account.html`.
- Modify: `pi/web/console_web/static/app.js`: emit Bootstrap classes in the parts it renders (status polling, the ports filter). Same endpoints.
- Modify: `pi/web/console_web/static/app.css`: shrink it to the rules Bootstrap lacks, such as the terminal height.
- Tests: `test_app.py` (mounts), `test_static_js.py` (esprima parse of `theme.js`), and existing page tests updated only for markup.

**Interfaces:**
- Consumes: the `/api/status` `lldp` key from Task 1.
- Produces:
  - `base.html` blocks `title`, `page_title`, `content` and `scripts`. Task 3 uses them.
  - The CSS helper class `cw-danger-zone` for red action cards.

- [ ] **Step 1: Write failing tests**
  - `test_bootstrap_mounted_when_present`: with a temp dir as `BOOTSTRAP_DIR`, `GET /bootstrap/css/bootstrap.min.css` gives 200.
  - `test_icons_mounted_when_present`: the same check for `/icons`.
  - `test_base_has_no_external_urls`: render each page as Admin and assert that no `http://` or `https://` appears in any `src=` or `href=`.
  - `test_theme_js_parses`: esprima.
  - `test_theme_script_in_head`: `<script src="/static/theme.js">` comes before `</head>`.
- [ ] **Step 2: Run them and see them fail**
- [ ] **Step 3: Implement base.html, the mounts, theme.js and the page restyles**
- [ ] **Step 4: Run the full suite and see it pass**
  Run: `.venv-web/Scripts/python -m pytest pi/web/tests -q`
- [ ] **Step 5: Install on the Pi**
  - Check that `/bootstrap/css/bootstrap.min.css`, the bundle JS and the icon font return 200 over HTTPS.
  - Check that the pages give 200 for each role.
- [ ] **Step 6: Commit**
  `feat(web): Bootstrap shell, colour modes and restyled everyday pages`

### Task 3: Restyle the admin pages and finish

**Files:**
- Restyle: `settings.html` (one card per section: Hostname, Network, SNMP, LLDP, Certificate; red buttons for IP change and regenerate), `ldap.html`, `users.html` (`table-sm`, role badges, delete in a Bootstrap modal confirm), `net_pending.html` (a progress bar counting down from the server's remaining seconds) and `net_confirm.html`.
- Modify: `static/app.js`: the countdown drives `.progress-bar` width and text, and keeps the existing server-remaining logic.
- Modify: `static/app.css`: remove every rule no template uses any more.
- Modify: `pi/README.md`: add a screenshot-free note on the colour-mode toggle.
- Tests: existing settings, users, LDAP and net page tests, updated only for markup. Add `test_no_inline_styles_with_colours`: no template has `style="` with `background` or `color`, so dark mode works.

**Interfaces:**
- Consumes: the `base.html` blocks and `cw-danger-zone` from Task 2.

- [ ] **Step 1: Write the failing test** `test_no_inline_styles_with_colours`.
- [ ] **Step 2: Restyle the pages and update the markup-only test expectations.**
- [ ] **Step 3: Run the full suite**
  Run: `.venv-web/Scripts/python -m pytest pi/web/tests -q`
  Expected: all pass.
- [ ] **Step 4: Install on the Pi.** Check that each admin page gives 200 and that the countdown page renders. Do not change the IP.
- [ ] **Step 5: Commit**
  `feat(web): Bootstrap admin pages and countdown progress bar`
