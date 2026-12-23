# Console Server Web Interface Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A multi-user HTTPS web app on the console-server Pi for console ports, Pi status, housekeeping, and hostname / IP / SNMP settings, with local and LDAP (AD + OpenLDAP) logins and three roles.

**Architecture:** FastAPI app (`console_web` package) running as user `consoleweb` under uvicorn; browser terminals bridge a WebSocket to a pty running conserver's `console` client; every privileged change goes through one root helper (`console-web-helper`) called with `sudo -n` and a JSON payload on stdin. Plain HTML/JS frontend, no build step.

**Tech Stack:** Python 3.13, FastAPI 0.115, uvicorn 0.32, websockets 15, ldap3 2.9.1, argon2-cffi 21.1, httpx 0.28 + pytest 8 (tests), SQLite, NetworkManager (nmcli + D-Bus checkpoints via `busctl`), snmpd 5.9, conserver 8.2.7, xterm.js 5.3 from Debian `libjs-xterm`.

**Spec:** `docs/superpowers/specs/2026-12-13-pi-web-interface-design.md`

## Global Constraints

- Runtime dependencies only from Debian trixie apt: `python3-fastapi python3-uvicorn python3-websockets python3-jinja2 python3-ldap3 python3-argon2 python3-python-multipart snmpd libjs-xterm avahi-daemon openssl`. No pip on the Pi. Dev/test on the PC may use a venv with the same versions (`pi/web/requirements-dev.txt`).
- Pages and scripts load nothing from the internet. xterm.js is served from `/usr/share/javascript/xterm/` (Debian `libjs-xterm`), not vendored (change from spec: same effect, apt-managed).
- Paths: code `/opt/console-web`, data `/var/lib/console-web` (0700 consoleweb), config `/etc/console-web/`. Every path comes from `Settings` (Task 1) and honours `CONSOLE_WEB_ROOT` (a prefix, for tests).
- Roles: `Viewer < Operator < Admin`, enforced server-side on every route and WebSocket.
- Session cookie `cw_session`: `HttpOnly; Secure; SameSite=Strict`, 8 h idle timeout.
- Local accounts are checked before LDAP and always work; the last enabled local Admin cannot be disabled or demoted.
- Secrets: `ldap.secret` `root:consoleweb 0640`; `users.db` owned by consoleweb 0600; snmpd conf root 0600. Secrets are never returned to the browser and never written to logs.
- Console client for the web: `console -e 'M-~M-}' -l <username> [-s] <port>`. Escape bytes `\xfe\xfd` are stripped from browser input. Toolbar only: no `^Ec` commands from the keyboard.
- IP change: NM checkpoint rollback, default 120 s, allowed 60–600 s; single-use confirm token; DHCP confirm link uses `https://<hostname>.local/`.
- Audit log: `logging.getLogger("console_web.audit")` to the journal (identifier `console-web`); never log passwords, tokens or communities.
- Ports: `b1p01`…`b3p16`; baud default 9600; allowed bauds 1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200, 230400.
- LDAP network timeout 5 s per server.
- Tests run on the PC: `py -m pytest pi/web/tests -q` (from repo root, after `py -m pip install -r pi/web/requirements-dev.txt` in a venv).

## Review Focus

1. **Port on an unchained board** (`b2p05` down): the terminal shows conserver's `console is down` text and stays usable; it must not hang blank or crash the bridge. → Task 9 test `test_bridge_passes_down_message`.
2. **Browser tab closed or network dropped mid-session:** the `console` child is killed within 5 s; no orphan clients pile up in `console -u`. → Task 9 test `test_bridge_kills_child_on_disconnect`.
3. **LDAP server unreachable at login:** a local user still logs in at once, and an LDAP user gets "directory not reachable" within 5 s per server, not a 30 s hang. → Task 4 test `test_unreachable_server_times_out_fast`; Task 3 test `test_local_login_skips_ldap`.
4. **Quotes, newlines, braces or non-ASCII in labels, hostname, SNMP fields:** rejected with a message, never written into conserver.cf, snmpd conf or /etc/hosts. → Task 5 test `test_rejects_injection` (parametrised).
5. **A board stops answering on I²C mid-refresh:** its card shows "not answering"; the other boards and the page keep working. → Task 8 test `test_board_error_isolated`.

---

### Task 1: Package skeleton, settings, base page, `hk_status --json`

**Files:**
- Create: `pi/web/console_web/__init__.py`, `pi/web/console_web/config.py`, `pi/web/console_web/app.py`, `pi/web/console_web/templates/base.html`, `pi/web/console_web/static/app.css`, `pi/web/console_web/static/app.js`, `pi/web/requirements-dev.txt`, `pi/web/tests/conftest.py`, `pi/web/tests/test_app.py`, `pi/web/tests/test_hk_json.py`
- Modify: `tools/hk_status.py` (add `--json`)

**Interfaces:**
- Produces: `config.Settings` (frozen dataclass: `root: Path`, properties `data_dir`, `etc_dir`, `users_db`, `ldap_json`, `ldap_secret`, `ports_json`, `cert_file`, `key_file`, `helper = Path("/usr/local/sbin/console-web-helper")`, `hk_status = Path("/usr/local/bin/hk-status")`); `config.get_settings() -> Settings` (root from env `CONSOLE_WEB_ROOT`, default `/`).
- Produces: `app.create_app(settings: Settings | None = None) -> FastAPI`; templates via `fastapi.templating.Jinja2Templates` (python3-jinja2 comes with fastapi); `/static` mounted from the package; `/xterm` mounted from `/usr/share/javascript/xterm` when present.
- Produces: `tools/hk_status.py --json [addr]` prints one JSON object: `{"addr": "0x30", "board": 1, "fw": 2, "uptime_s": int, "reset_cause": int, "resets": int, "v24": float, "v5": float, "i5_ma": int, "v33": float, "i33_ma": int, "in24": {"v": float, "ma": int, "w": float} | null, "status": [str], "alert_latch": [str], "alert_mask": [str], "status2": [str]}`; on no answer prints `{"addr": "0x31", "error": "<text>"}` and exits 1. Text output unchanged. Function `decode(r: list[int], addr: int) -> dict` is the shared parser.
- `conftest.py` fixture `settings(tmp_path)` sets `CONSOLE_WEB_ROOT` and creates `var/lib/console-web` and `etc/console-web`; fixture `client(settings)` returns `fastapi.testclient.TestClient(create_app(settings), base_url="https://testserver")`.

- [ ] **Step 1:** Write `test_hk_json.py::test_decode_board1` feeding the 32 register bytes for: WHO_AM_I 0xC5, fw 2, board index 0, +24V 23880 mV, +5V 5100 mV / 3418 mA, +3.3V 3348 mV / 1351 mA, U35 absent, alert mask bit V24_LOW, status2 INA24_FAIL; assert `decode(...)` equals the dict with `v24 == 23.88`, `i5_ma == 3418`, `in24 is None`, `alert_mask == ["V24_LOW"]`, `status2 == ["INA24_FAIL"]`. Add `test_json_cli_no_answer` (monkeypatch `subprocess.run` to return code 1) asserting stdout JSON has `"error"` and exit code 1.
- [ ] **Step 2:** Run `py -m pytest pi/web/tests/test_hk_json.py -q` → FAIL (no `decode`).
- [ ] **Step 3:** Refactor `tools/hk_status.py`: `decode()` + `--json`; `xfer` raises `HkError` instead of `sys.exit` inside `--json` mode. Text output byte-identical to today.
- [ ] **Step 4:** Write `test_app.py::test_root_redirects_to_login` (`GET /` → 303 to `/login`) and `test_static_css_served`.
- [ ] **Step 5:** Implement `config.py`, `app.py` (routes added in later tasks), `base.html` (left nav: Status, Ports, Housekeeping, Settings, Users, Account; nav items hidden by role, light/dark via `prefers-color-scheme`).
- [ ] **Step 6:** `py -m pytest pi/web/tests -q` → PASS.
- [ ] **Step 7:** Commit `feat(web): skeleton app and hk_status --json`.

### Task 2: Local users store

**Files:** Create `pi/web/console_web/users.py`, `pi/web/tests/test_users.py`

**Interfaces:**
- Produces: `class Role(IntEnum): VIEWER = 1; OPERATOR = 2; ADMIN = 3` (`Role.parse(str) -> Role`, case-insensitive names).
- Produces: `@dataclass User: username: str; role: Role; source: str  # "local" | "ldap"; enabled: bool; last_login: float | None`.
- Produces: `class UserStore(path: Path)` with `create(username, password, role) -> User`, `verify(username, password) -> User | None` (local, enabled only; rehash if argon2 says so), `get(username) -> User | None`, `list() -> list[User]`, `set_role(username, role)`, `set_enabled(username, enabled)`, `set_password(username, password)`, `record_ldap_login(username, role) -> User`, `delete(username)`. Errors: `UserError(ValueError)`, `LastAdminError(UserError)`.
- Username rule: `^[a-z0-9][a-z0-9._-]{0,31}$` (lowercased on input); password min 10 chars for local users.

- [ ] **Step 1:** Tests: `test_create_and_verify`, `test_wrong_password_none`, `test_disabled_user_cannot_verify`, `test_last_admin_protected` (disable/demote/delete the only enabled local admin → `LastAdminError`; works once a second local admin exists), `test_ldap_user_has_no_password` (`verify` on an ldap-source user → None), `test_db_file_mode_0600` (skip on Windows).
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement with `sqlite3` (one table `users(username PK, hash, role, source, enabled, last_login)`) and `argon2.PasswordHasher()`.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat(web): local user store`.

### Task 3: Sessions, login, throttling, role guards, Account page

**Files:** Create `pi/web/console_web/auth.py`, `pi/web/console_web/audit.py`, `pi/web/console_web/templates/login.html`, `pi/web/console_web/templates/account.html`, `pi/web/tests/test_auth.py`; Modify `app.py`.

**Interfaces:**
- Consumes: `UserStore`, `Role`, `User` (Task 2); `ldap_login` is injected later (Task 4) through `app.state.ldap_login`, default `None` (= LDAP off).
- Produces: `SessionManager(idle_seconds=28800)`: `create(user: User) -> str` (`secrets.token_urlsafe(32)`), `get(token) -> Session | None` (refreshes idle timer), `drop(token)`, `drop_user(username)`. `Session` has `user: User`, `csrf: str`.
- Produces: `LoginThrottle`: `blocked(username, ip) -> bool`, `failed(username, ip)`, `succeeded(username, ip)`. Limits: 5 failures per username or 20 per IP within 15 min → blocked for the rest of that window.
- Produces: `authenticate(store, ldap_login, username, password) -> User | None` (local user exists → local result only, LDAP not consulted; else LDAP if configured).
- Produces FastAPI dependencies: `current_user(request) -> User` (401/redirect to `/login` for pages), `require(role: Role)` → dependency returning `User` or 403. For WebSockets: `ws_user(websocket) -> User | None` checking cookie **and** `Origin` equals the request host.
- Produces: `audit.event(action: str, user: str | None, **fields)`.
- State-changing form posts carry the session's `csrf` token (hidden field / `X-CSRF` header) and are rejected without it.
- Routes: `GET/POST /login`, `POST /logout`, `GET /account`, `POST /account/password` (local users only).

- [ ] **Step 1:** Tests: `test_login_sets_secure_cookie` (cookie flags HttpOnly, Secure, SameSite=Strict), `test_bad_password_401_and_audited` (caplog has `login_failed`, no password text), `test_throttle_blocks_sixth_try`, `test_local_login_skips_ldap` (ldap stub that raises if called; local login succeeds), `test_viewer_gets_403_on_admin_route`, `test_post_without_csrf_rejected`, `test_idle_timeout` (monkeypatch time), `test_ws_rejects_foreign_origin`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement. Sessions kept in memory (restart logs everyone out; accepted).
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat(web): login, sessions, roles`.

### Task 4: LDAP (Active Directory and OpenLDAP)

**Files:** Create `pi/web/console_web/ldap_auth.py`, `pi/web/tests/test_ldap.py`

**Interfaces:**
- Produces: `@dataclass LdapConfig: enabled: bool = False; uris: list[str]; security: Literal["ldaps","starttls"] = "ldaps"; verify_cert: bool = True; ca_file: str | None; bind_dn: str; base_dn: str; profile: Literal["ad","openldap"]; user_attr: str  # default "sAMAccountName" (ad) / "uid" (openldap); group_mode: Literal["memberof","groupofnames","posixgroup"] = "memberof"; group_viewer: str; group_operator: str; group_admin: str`.
- Produces: `load_config(settings) -> LdapConfig`, `save_config(settings, cfg)` (JSON at `settings.ldap_json`; the secret is written only by the helper verb `ldap-secret`, Task 5), `read_secret(settings) -> str`.
- Produces: `@dataclass LdapResult: ok: bool; role: Role | None; groups: list[str]; error: str | None`.
- Produces: `ldap_login(cfg, secret, username, password, *, connect=None) -> LdapResult` — `connect(uri, user, password) -> ldap3.Connection` is injectable for tests (default builds `ldap3.Server(uri, connect_timeout=5, get_info=NONE, tls=...)` and `ServerPool(..., FIRST, active=1)`).
  - Flow: service bind → search `(&(objectClass=user|person)(<user_attr>=<escaped username>))` under `base_dn` → bind as found DN with the user's password (empty password = reject) → groups.
  - AD: role group check with `(memberOf:1.2.840.113556.1.4.1941:=<group DN>)` on the user DN, one query per role group.
  - OpenLDAP: `memberof` reads the user's `memberOf`; `groupofnames` searches `(&(objectClass=groupOfNames)(member=<user DN>))`; `posixgroup` searches `(&(objectClass=posixGroup)(memberUid=<uid>))`.
  - Highest matching role wins; none → `ok=False, error="not in any console-server group"`.
  - Usernames and DNs are escaped with `ldap3.utils.conv.escape_filter_chars`.
- Produces: `test_lookup(cfg, secret, username) -> LdapResult` (no user password; for the Admin "Test" button: finds user, lists groups, resulting role).
- Task 3 wiring: `app.state.ldap_login = lambda u, p: ldap_login(load_config(s), read_secret(s), u, p)` when `enabled`; LDAP successes call `UserStore.record_ldap_login`.

- [ ] **Step 1:** Tests using `ldap3` `MOCK_SYNC` strategy with entries for an AD tree and an OpenLDAP tree: `test_ad_nested_group_gives_operator` (mock the extensible match by stubbing the per-group search), `test_openldap_groupofnames_admin`, `test_openldap_posixgroup_viewer`, `test_highest_role_wins`, `test_no_group_refused`, `test_wrong_password_refused`, `test_empty_password_refused`, `test_filter_injection_escaped` (username `*)(uid=*` finds nothing), `test_unreachable_server_times_out_fast` (connect stub raises `LDAPSocketOpenError` → `ok=False`, `error` mentions "not reachable", elapsed < 1 s in test).
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat(web): LDAP login for AD and OpenLDAP`.

### Task 5: Validation, config rendering, root helper

**Files:** Create `pi/web/console_web/validate.py`, `pi/web/console_web/render.py`, `pi/web/console_web/helper_client.py`, `pi/web/helper/console-web-helper` (Python, `#!/usr/bin/python3`), `pi/web/tests/test_validate.py`, `pi/web/tests/test_render.py`, `pi/web/tests/test_helper.py`

**Interfaces:**
- Produces `validate.py` (each raises `ValueError` with a user-facing message, returns the cleaned value): `hostname(s) -> str` (RFC 1123 label, 1–63, lowercased), `ipv4_cidr(s) -> IPv4Interface` (prefix 8–30), `ipv4(s) -> IPv4Address`, `dns_list(list[str]) -> list[IPv4Address]` (max 3), `port_name(s) -> str` (`^b[1-3]p(0[1-9]|1[0-6])$`), `baud(int) -> int` (allowed list in Global Constraints), `label(s) -> str` (≤ 32 chars, `^[A-Za-z0-9 ._/-]*$`), `snmp_text(s) -> str` (≤ 64 printable ASCII, no `"` `\` newline), `community(s) -> str` (6–32 `[A-Za-z0-9._-]`), `snmp_v3_user(s)`, `snmp_v3_pass(s)` (≥ 8), `source_net(s) -> IPv4Network`, `rollback_seconds(int) -> int` (60–600).
- Produces `render.py`: `conserver_cf(ports: dict[str, {"label": str, "baud": int}]) -> str` (same structure as `pi/conserver.cf`, plus `# <label>` comment per port and a `baud` override when ≠ 9600); `snmpd_conf(cfg: SnmpConfig) -> str`; `hosts_file(old: str, hostname: str) -> str` (replace or add the `127.0.1.1` line only).
- Produces `SnmpConfig` dataclass (in `render.py`): `enabled, sys_name, location, contact, community, sources: list[str], v3_user, v3_auth_pass, v3_priv_pass` (v3 SHA/AES authPriv, read-only `rouser`; v2c `rocommunity <c> <net>` per source).
- Produces `helper_client.run(verb: str, payload: dict, settings) -> dict`: runs `["sudo", "-n", str(settings.helper), verb]` with JSON stdin, 30 s timeout; non-zero exit → `HelperError(message)` with the helper's stderr line.
- Helper verbs (each re-validates with `validate.py`; imports it from `/opt/console-web`): `set-hostname {hostname}`, `net-apply {method: "dhcp"|"manual", address?, gateway?, dns?, rollback}` → `{checkpoint, token_expires}`, `net-confirm {checkpoint}`, `net-status {}`, `snmp-apply {SnmpConfig fields}`, `conserver-apply {ports}`, `cert-selfsigned {}`, `cert-install {cert_pem, key_pem}`, `ldap-secret {secret}`. Unknown verb or bad payload → exit 2, message on stderr, nothing changed. Each verb is a function `verb_<name>(payload) -> dict` so tests can call it with system calls patched.

- [ ] **Step 1:** `test_validate.py`: good/bad cases per function, and **`test_rejects_injection`** parametrised over `'a"b'`, `"a\nb"`, `"a}b"`, `"a;b"`, `"æøå"`, `"a\\b"` for `label`, `snmp_text`, `hostname`, `community`.
- [ ] **Step 2:** `test_render.py`: `test_conserver_cf_defaults_match_repo` (all ports at 9600, no labels → same console lines as `pi/conserver.cf`), `test_conserver_cf_label_and_baud`, `test_snmpd_conf_v2c_and_v3`, `test_hosts_replaces_only_127_0_1_1`.
- [ ] **Step 3:** `test_helper.py` (import the helper file with `importlib.machinery.SourceFileLoader`): `test_unknown_verb_exit_2`, `test_bad_payload_changes_nothing` (patched `subprocess.run` not called), `test_set_hostname_calls_hostnamectl`, `test_conserver_apply_writes_and_sighups`.
- [ ] **Step 4:** Run → FAIL.
- [ ] **Step 5:** Implement. In the helper, system calls: `hostnamectl set-hostname`, `nmcli con mod "Wired connection 1" ...` + `nmcli con up`, `busctl call org.freedesktop.NetworkManager /org/freedesktop/NetworkManager org.freedesktop.NetworkManager CheckpointCreate aouu 1 <eth0 device path> <rollback> 0` (device path from `GetDeviceByIpIface s eth0`), `CheckpointDestroy o <path>`, `systemctl reload conserver-server`, `systemctl restart snmpd`, `openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -days 3650 -nodes -subj /CN=<host> -addext subjectAltName=DNS:<host>,DNS:<host>.local,IP:<addr>[,IP:<new addr>]`. Files written atomically (temp + rename) with the modes in Global Constraints. `net-apply` regenerates the self-signed cert first (adds the new IP) unless `/etc/console-web/cert.uploaded` exists.
- [ ] **Step 6:** Run → PASS.
- [ ] **Step 7:** Commit `feat(web): validation, config rendering, root helper`.

### Task 6: Users and LDAP admin pages

**Files:** Create `pi/web/console_web/routes_users.py`, `templates/users.html`, `templates/ldap.html`, `pi/web/tests/test_routes_users.py`; Modify `app.py`.

**Interfaces:**
- Consumes: `UserStore` (2), `require(Role.ADMIN)`, `audit.event` (3), `LdapConfig`, `load_config`, `save_config`, `test_lookup` (4), `helper_client.run("ldap-secret", ...)` (5).
- Routes (Admin): `GET /users`; `POST /users` (create local); `POST /users/{name}/role|enable|disable|password|delete`; `GET /settings/ldap`; `POST /settings/ldap` (secret field empty = keep current); `POST /settings/ldap/test {username}` → JSON `LdapResult`. Disabling or demoting a user drops their sessions (`SessionManager.drop_user`).

- [ ] **Step 1:** Tests: `test_admin_creates_operator`, `test_operator_cannot_list_users` (403), `test_last_admin_error_shown` (form shows message, nothing changed), `test_ldap_secret_never_rendered` (page HTML does not contain the secret), `test_ldap_test_button_returns_role` (stub `test_lookup`), `test_disable_drops_sessions`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat(web): user and LDAP administration`.

### Task 7: Status page

**Files:** Create `pi/web/console_web/status.py`, `routes_status.py`, `templates/status.html`, `pi/web/tests/test_status.py`; Modify `app.py`.

**Interfaces:**
- Produces: `decode_throttled(value: int) -> dict` → `{"now": [str], "since_boot": [str]}` using bits 0 under-voltage, 1 arm freq capped, 2 throttled, 3 soft temp limit; 16–19 the same "since boot".
- Produces: `collect(run=subprocess.run, read=Path.read_text) -> dict` with keys `model, hostname, os, kernel, uptime_s, load, cpu_temp_c, cpu_mhz, mem, disk, throttled, net {address, gateway, dns, mac, speed}, ntp_synced, services {conserver-server, snmpd, console-web, console-hk.timer: "active"|...}, usb {boards: {1: 4, 2: 0, 3: 0}}` (FT4232H count per board from `/dev/serial/by-id` names `HUB<b>-P<n>`). Each sub-collector catches its own errors and yields `null` for its key.
- Routes (Viewer+): `GET /status` (page, polls), `GET /api/status` (JSON). Under-voltage "now" or "since boot" rendered in red.

- [ ] **Step 1:** Tests: `test_decode_throttled_0x50005` → now `["under-voltage", "throttled"]`, since_boot `["under-voltage", "throttled"]`; `test_collect_survives_missing_vcgencmd` (run raises FileNotFoundError → `throttled is None`, other keys present); `test_usb_board_counts` (fake by-id listing of 4 HUB1 serials × 4 interfaces → `{1: 4, 2: 0, 3: 0}`); `test_viewer_can_read_status`.
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat(web): status page`.

### Task 8: Housekeeping page

**Files:** Create `pi/web/console_web/housekeeping.py`, `routes_hk.py`, `templates/housekeeping.html`, `pi/web/tests/test_hk.py`; Modify `app.py`.

**Interfaces:**
- Consumes: `hk-status --json` output format (Task 1); `require`, `audit.event` (3).
- Produces: `read_boards(run=subprocess.run) -> list[dict]` — calls `hk-status --json <addr>` for `0x30, 0x31, 0x32`; board 1 error → card with `"error"`; boards 2/3 error → omitted (not chained). Timeout 3 s each.
- Produces: `send_command(addr: str, cmd: Literal["reset","reset-hub","reset-ftdi","clear-alert"], run=...) -> None` (runs `hk-status <addr> <cmd>`; consoleweb is in group i2c, no helper needed).
- Routes: `GET /housekeeping`, `GET /api/housekeeping` (Viewer+), `POST /api/housekeeping/{addr}/{cmd}` (Admin, CSRF, audited). Confirm dialog text: "This drops every console port on board N for a few seconds."

- [ ] **Step 1:** Tests: `test_board_error_isolated` (0x30 ok, 0x31 raises timeout → list has board 1 only; with 0x30 failing → one card with `error`), `test_reset_requires_admin` (Operator → 403), `test_reset_audited`, `test_unknown_cmd_404`.
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat(web): housekeeping page`.

### Task 9: Ports list, port settings, browser terminal

**Files:** Create `pi/web/console_web/ports.py`, `pi/web/console_web/terminal.py`, `routes_ports.py`, `templates/ports.html`, `templates/terminal.html`, `static/terminal.js`, `pi/web/tests/test_ports.py`, `pi/web/tests/test_terminal.py`; Modify `app.py`.

**Interfaces:**
- Consumes: `validate.port_name/baud/label`, `helper_client.run("conserver-apply")` (5); `ws_user`, `require`, `audit.event` (3).
- Produces: `ports.ALL: list[str]` (48 names), `load_port_settings(settings) -> dict[str, {"label": str, "baud": int}]` (from `ports_json`, defaults filled), `parse_console_u(text: str) -> dict[str, {"state": "up"|"down", "users": list[str]}]`, `port_table(settings, run=...) -> list[dict]`.
- Produces: `ESCAPE = b"\xfe\xfd"`; `client_argv(port: str, user: User) -> list[str]` = `["console", "-e", "M-~M-}", "-l", user.username] + (["-s"] if user.role == Role.VIEWER else []) + [port]`; `filter_input(data: bytes, role: Role) -> bytes` (Viewer → `b""`; others → input with every `\xfe` and `\xfd` byte removed); `TOOLBAR = {"break": ESCAPE + b"l1", "write": ESCAPE + b"f", "disconnect": ESCAPE + b"."}`.
- Produces: `class PtyBridge` (asyncio; `pty.openpty` + `asyncio.create_subprocess_exec(*argv, stdin/stdout/stderr=slave)`, env `TERM=xterm-256color`), methods `start()`, `write(bytes)`, `resize(cols, rows)` (`TIOCSWINSZ`), `read() -> bytes`, `close()` (SIGTERM, then SIGKILL after 2 s; always reaps). `close()` runs in a `finally` around the WebSocket loop.
- WebSocket `/ws/port/{port}`: text frames are JSON control messages `{"type":"resize","cols":int,"rows":int}` or `{"type":"tool","name":"break"|"write"|"disconnect"}` (tool ignored for Viewer); binary frames are keyboard input (through `filter_input`). Server → client: binary frames of pty output. Server ping every 20 s; no pong in 10 s → close. Audited: `console_open`, `console_close` with user, port, role, duration.
- Routes: `GET /ports`, `GET /api/ports` (Viewer+); `GET /ports/{port}` terminal page (Viewer+; tab title `<port> <label>`; toolbar hidden for Viewer); `GET /ports/{port}/log` (Operator+, streams `/var/log/conserver/<port>.log`, `Content-Disposition: attachment`); `POST /ports/{port}/settings {label, baud}` (Admin) → saves `ports.json`, calls `conserver-apply`.
- Terminal page loads `/xterm/xterm.js`, `/xterm/xterm.css`, `/xterm/addons/fit/xterm-addon-fit.js`.

- [ ] **Step 1:** `test_ports.py`: `test_parse_console_u` (sample from the Pi: 16 `up`, 32 `down`, one with `admin@localhost` attached), `test_settings_admin_only`, `test_bad_baud_rejected`, `test_label_saved_and_helper_called`, `test_log_download_operator_only`.
- [ ] **Step 2:** `test_terminal.py`: `test_client_argv_viewer_spies`, `test_filter_input_viewer_drops_all`, `test_filter_strips_escape_bytes` (`b"a\xfe\xfdb"` → `b"ab"`), `test_ctrl_e_passes_through` (`b"\x05c|"` unchanged for Operator), `test_bridge_passes_down_message` (bridge on a fake client script printing `[\`b2p05' -- console is down]` then sleeping: WebSocket receives that text), `test_bridge_kills_child_on_disconnect` (close the WebSocket; fake child's pid gone within 5 s). Fake client = a small Python script in `tests/fake_console.py`, swapped in by monkeypatching `client_argv`. Mark pty tests `skipif(sys.platform == "win32")`; they run on the Pi.
- [ ] **Step 3:** FAIL. **Step 4:** Implement. **Step 5:** PASS (on the PC: non-pty tests; on the Pi: `python3 -m pytest /opt/console-web/tests/test_terminal.py`).
- [ ] **Step 6:** Commit `feat(web): ports page and browser terminal`.

### Task 10: Settings — hostname, network with safe apply, SNMP, certificate

**Files:** Create `pi/web/console_web/routes_settings.py`, `pi/web/console_web/netconfirm.py`, `templates/settings.html`, `templates/net_pending.html`, `pi/web/tests/test_settings.py`; Modify `app.py`.

**Interfaces:**
- Consumes: `helper_client.run` verbs `set-hostname`, `net-status`, `net-apply`, `net-confirm`, `snmp-apply`, `cert-selfsigned`, `cert-install` (5); `validate.*`; `SnmpConfig` (5).
- Produces: `class PendingChange` (in `netconfirm.py`): `start(checkpoint: str, rollback_s: int) -> str` (returns token `secrets.token_urlsafe(32)`, stores its SHA-256 only, one pending change at a time), `confirm(token: str) -> str | None` (constant-time compare, single use, refused after expiry; returns checkpoint), `pending() -> dict | None` (`expires`, `target_url`).
- SNMP non-secret settings in `/etc/console-web/snmp.json`; community and v3 passwords only passed to the helper (empty field = keep current; helper keeps them in its own root-only file).
- Routes (Admin unless noted): `GET /settings`; `POST /settings/hostname`; `POST /settings/network {method, address, gateway, dns[], rollback}` → page `net_pending.html` with countdown and link `https://<new address or hostname.local>/net/confirm/<token>`; **`GET /net/confirm/{token}` needs no login** (token is the credential; audited without the token) → calls `net-confirm`, shows "kept" and a link to log in; `POST /settings/snmp`; `POST /settings/cert/selfsigned`; `POST /settings/cert/upload` (multipart PEMs).
- The settings page shows live network values from `net-status` beside the form.

- [ ] **Step 1:** Tests: `test_token_single_use`, `test_token_expires` (monkeypatch time), `test_wrong_token_404_and_not_logged` (caplog contains no token text), `test_confirm_needs_no_login`, `test_network_dhcp_link_uses_local_name` (hostname `pi-console02` → link `https://pi-console02.local/net/confirm/...`), `test_rollback_out_of_range_rejected` (30 and 900), `test_snmp_secrets_not_rendered`, `test_operator_403_on_settings`.
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat(web): hostname, network, SNMP and certificate settings`.

### Task 11: Install on the Pi and verify end to end

**Files:** Create `pi/web/console-web.service`, `pi/web/sudoers-console-web`, `pi/web/console_web/serve.py`, `pi/web/console_web/cli.py`, `pi/web/tests/test_cli.py`; Modify `pi/setup.sh`, `pi/README.md`.

**Interfaces:**
- Consumes everything above.
- `console-web.service`: `User=consoleweb`, `Group=consoleweb`, `SupplementaryGroups=dialout i2c adm` (adm reads conserver logs), `AmbientCapabilities=CAP_NET_BIND_SERVICE`, `ExecStart=/usr/bin/python3 -m console_web.serve`, `WorkingDirectory=/opt/console-web`, `SyslogIdentifier=console-web`, `Restart=on-failure`. **No `ProtectSystem`, `ProtectHome` or `NoNewPrivileges`:** the root helper runs as a child of this service and inherits its mount namespace, so a read-only `/etc` would break every settings change, and `NoNewPrivileges` would stop sudo.
- `console_web/serve.py`: runs uvicorn on 443 with `settings.cert_file/key_file`, plus a minimal :80 app redirecting every request to `https://<host>/` (two `uvicorn.Server`s in one asyncio loop).
- Sudoers (`/etc/sudoers.d/console-web`, 0440, checked with `visudo -cf`): `consoleweb ALL=(root) NOPASSWD: /usr/local/sbin/console-web-helper`.
- `setup.sh` additions (idempotent): apt packages from Global Constraints; `useradd --system --home /var/lib/console-web consoleweb`; copy `pi/web/console_web` to `/opt/console-web/console_web` (root-owned) and `pi/web/tests` to `/opt/console-web/tests`; helper to `/usr/local/sbin/` 0755 root; sudoers; dirs and modes; seed `ports.json` and `snmp.json` only when missing; self-signed cert if none; `systemctl enable --now avahi-daemon console-web`; **first admin**: if `users.db` has no admin, create `admin` with a random 16-char password and print it once (or take `CONSOLE_WEB_ADMIN_PASSWORD` from the environment); `hk-status` installed with `--json` support.
- `pi/README.md`: a "Web interface" section (URL, first login, roles, LDAP setup for AD and OpenLDAP with example group DNs, IP-change confirm flow, how to get back in if locked out: SSH + `sudo console-web-admin reset-password admin`; setup.sh installs `/usr/local/sbin/console-web-admin` as a wrapper for `python3 -m console_web.cli`).

- [ ] **Step 1:** `test_cli.py`: `test_reset_password_prints_new_password` and `test_create_admin` (against a temp `UserStore`). Run → FAIL. Then implement `serve.py` and `cli.py` (`reset-password <user>`, `create-admin <user>`), unit file, sudoers, setup changes, README section.
- [ ] **Step 2:** `py -m pytest pi/web/tests -q` → PASS (all).
- [ ] **Step 3:** Deploy to the Pi as in `pi/README.md` (`scp -r pi tools/hk_status.py admin@10.132.0.132:console-setup/`, then `sudo sh console-setup/pi/setup.sh`, password from the local Secrets file via `sudo -S`). Expected: setup ends with "Done", prints the first admin password, `systemctl is-active console-web` → `active`.
- [ ] **Step 4:** On the Pi: `cd /opt/console-web && python3 -m pytest tests -q` → PASS, including the pty tests.
- [ ] **Step 5:** Manual checks from the PC browser at `https://10.132.0.132/`, each must hold:
  - http:// redirects to https://; login as admin works; Status shows under-voltage in red (`0x50005`).
  - Housekeeping shows board 1 (+5V ≈ 5.10 V); board 2/3 absent.
  - Ports: 16 up, 32 down; open `b1p01` as Operator while `console b1p01` runs over SSH: both see output; `console -u` lists both users. Open `b2p05`: "console is down" shown. Close the tab: the web user leaves `console -u` within 5 s.
  - Create a Viewer: typing does nothing; Settings and Users are 403.
  - Typing `Ctrl-E c .` in the Operator terminal does **not** disconnect (sent to the device); the Disconnect button does.
  - SNMP: set location/contact/community; from the PC `snmpwalk -v2c -c <community> 10.132.0.132 system` shows them.
  - IP: switch to static 10.132.0.132/22 with the current gateway, open the confirm link → kept. Then apply a static with a wrong gateway and do not confirm → after 60 s the Pi answers on its old settings again.
  - LDAP: deferred to the owner's AD and OpenLDAP (needs test accounts); the Test button against each before enabling.
- [ ] **Step 6:** Commit `feat(web): install console-web on the Pi`.
