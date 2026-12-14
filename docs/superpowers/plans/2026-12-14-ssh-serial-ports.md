# Per-port SSH logins and serial1–48 names Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rename the 48 consoles to `serial1`–`serial48` and let web users (local + LDAP) SSH straight onto serial N at TCP port 3000+N, with the browser terminal's roles.

**Architecture:** One name-mapping module replaces every `b<B>p<JJ>` console name; device links in `/dev/rs232` keep their names. An asyncssh server runs in console-web's event loop, authenticates through `auth.authenticate` + `LoginThrottle`, and bridges each session to a `console` client on a pty, like `terminal.py` does for WebSockets. A listener manager opens 3000+N only for ports of connected boards and re-checks every 10 s.

**Tech Stack:** Python 3.13, FastAPI/uvicorn (existing), asyncssh (Debian trixie `python3-asyncssh`), conserver, pytest.

**Spec:** `docs/superpowers/specs/2026-12-14-ssh-serial-ports-design.md`

## Global Constraints

- Console names `serial1`…`serial48`, no leading zeros. Serial N = board `(N-1)//16 + 1`, jack `(N-1)%16 + 1`, device `/dev/rs232/b<board>p<jack:02d>`.
- SSH TCP port = 3000 + N, bound on `0.0.0.0`, only for ports of boards in `identity.boards_present(settings.rs232_dir)`; re-checked every 10 s.
- Host key `/etc/console-web/ssh_host_ed25519_key`, owner consoleweb, mode 0600.
- Auth: password and keyboard-interactive only; through `LoginThrottle` (shared `app.state.throttle`) and `auth.authenticate(app.state.users, app.state.ldap_login, …)`.
- Viewer: `console -s`, every typed byte dropped. Operator/Admin: input passed through, conserver's default escape (`Ctrl-E c`).
- Role re-read every 10 s; user missing, disabled, or role below the login role → session ends.
- No shell/exec other than the console, no SFTP/subsystems, no port/agent/X11 forwarding.
- Shares `app.state.bridges` / `terminal.MAX_BRIDGES` (64).
- Keepalive 30 s, 3 missed → drop.
- Audit: `ssh_login`, `ssh_login_failed` (user, ip, port); `console_open`/`console_close` with `via=ssh`. Never log passwords.
- Banner: `serial5 <label> — Ctrl-E c . to disconnect` (label omitted when empty).
- Repo files under `pi/**` use LF line endings.
- Tests: `.venv-web/Scripts/python -m pytest pi/web/tests -q` from the repo root (Windows; pty tests are Linux-only and skip).

## Review Focus

1. Old `ports.json` with `b1p05` keys after upgrade → labels and baud rates show on `serial5`, not lost (Task 1 test `test_load_maps_old_keys`).
2. Viewer types `Ctrl-E c f` over SSH → nothing reaches conserver (Task 3 test `test_viewer_input_dropped`).
3. Login at a port whose board is not connected → TCP connection refused, not a hang (Task 4 test `test_reconcile_closes_removed_board`).
4. Wrong password five times over SSH → web login for that user is blocked too (Task 3 test `test_ssh_failures_count_for_web_throttle`).
5. `ssh -p 3005 host` without a terminal (e.g. a command) → clear message and exit, no console started (Task 3 test `test_no_pty_refused`).

---

### Task 1: serial1–48 names in the web app and conserver config

**Files:**
- Create: `pi/web/console_web/portnames.py`
- Modify: `pi/web/console_web/ports.py`, `validate.py` (`_PORT`, `port_name`), `render.py` (`_HEAD`, `conserver_cf`), `pi/conserver.cf`
- Test: `pi/web/tests/test_portnames.py` (new); update `test_ports.py`, `test_render.py`, `test_validate.py`, `test_terminal.py`, `test_app.py`, `test_helper.py`, `test_status.py`, `tests/data/console_u.txt` to the new names

**Interfaces:**
- Produces (`portnames.py`):
  - `ALL: list[str]` = `["serial1", …, "serial48"]`
  - `number(name: str) -> int` (ValueError for anything not in ALL)
  - `board(name: str) -> int`, `jack(name: str) -> int`
  - `device(name: str) -> str` → `"b1p05"` for `"serial5"` (the `/dev/rs232` link name)
  - `from_legacy(old: str) -> str | None` → `"serial5"` for `"b1p05"`, None otherwise
- `ports.ALL` stays as a re-export of `portnames.ALL` (callers unchanged).

- [ ] **Step 1: Write failing tests** in `test_portnames.py`:
  `number("serial17") == 17`, `board("serial17") == 2`, `jack("serial17") == 1`, `device("serial48") == "b3p16"`, `from_legacy("b2p01") == "serial17"`, `from_legacy("b4p01") is None`, `number("serial05")` and `number("serial49")` raise ValueError.
  In `test_ports.py`: `test_load_maps_old_keys` — ports.json `{"b1p05": {"label": "core-sw", "baud": 115200}}` → `load_port_settings(...)["serial5"] == {"label": "core-sw", "baud": 115200}`; `test_new_key_wins_over_old` — both `b1p05` and `serial5` present → serial5's values.
  In `test_render.py`: rendered cf contains `console serial5 { include rs232; device /dev/rs232/b1p05; }` and the comment line `# Board 1, jack P05` before it; `console b1p` does not appear.
  In `test_validate.py`: `port_name("serial1")` and `"serial48"` pass; `"b1p01"`, `"serial0"`, `"serial49"`, `"serial05"` raise with message `Port must be serial1 to serial48`.
- [ ] **Step 2: Run** `.venv-web/Scripts/python -m pytest pi/web/tests -q` → the new tests FAIL.
- [ ] **Step 3: Implement** `portnames.py`; switch `ports.py` (`_NAMES`, `load_port_settings` legacy mapping with new-key precedence, `parse_console_u`, `port_table` board via `portnames.board`), `validate.port_name` (regex `serial([1-9]|[1-3][0-9]|4[0-8])`), `render.conserver_cf` (loop over `portnames.ALL`, comment `# Board B, jack PJJ` then optional `# <label>`, device via `portnames.device`), `_HEAD` text (`one console per RS-232 jack, serial1-serial48 (board 1 = serial1-16, see 99-console-server.rules)`, example `console serial3 { baud 115200; }`). Regenerate `pi/conserver.cf` with `render.conserver_cf({})` so the shipped file equals the rendered default. Update the remaining tests and `console_u.txt` fixture to `serialN`.
- [ ] **Step 4: Run the full suite** → all PASS.
- [ ] **Step 5: Commit** `feat(web): consoles are named serial1-serial48`.

### Task 2: Upgrade existing installs (helper verb + setup.sh)

**Files:**
- Modify: `pi/web/helper/console-web-helper` (new verb), `pi/setup.sh` (conserver section)
- Test: `pi/web/tests/test_helper.py`

**Interfaces:**
- Consumes: `portnames.from_legacy`, `ports.load_port_settings`, `render.conserver_cf`.
- Produces: helper verb `conserver-migrate` (no payload keys) → `{"ports": <int>, "logs": <renamed count>}`.

- [ ] **Step 1: Write failing tests** (helper tests use the temp root as today):
  `test_conserver_migrate_rewrites_keys_and_cf` — ports.json `{"b1p05": {"label": "sw", "baud": 9600}}` → after the verb ports.json has key `serial5` and no `b1p05`; `etc/conserver/conserver.cf` contains `console serial5`; `systemctl restart conserver-server` was run.
  `test_conserver_migrate_renames_logs` — `var/log/conserver/b2p01.log` and `b2p01.log.1` become `serial17.log` and `serial17.log.1`; an existing `serial17.log` is never overwritten (the old file is left in place).
  `test_conserver_migrate_is_idempotent` — running twice gives the same files and `logs == 0` the second time.
- [ ] **Step 2: Run** → FAIL (unknown verb).
- [ ] **Step 3: Implement** `verb_conserver_migrate`: read with `load_port_settings(settings, strict=True)`, keep only entries that differ from defaults, write ports.json + conserver.cf (same modes as `conserver-apply`), rename `b<B>p<JJ>.log*` files via `from_legacy`, then `systemctl restart conserver-server` (restart, not reload: console names change). In `setup.sh`, inside the web-managed branch: `if grep -q '^console b[1-3]p' /etc/conserver/conserver.cf; then echo '{}' | /usr/local/sbin/console-web-helper conserver-migrate; fi` — placed after the helper is installed (move the check below the helper install, or run it at the end of the web section).
- [ ] **Step 4: Run the full suite** → PASS.
- [ ] **Step 5: Commit** `feat(pi): migrate conserver names, port settings and logs to serialN`.

### Task 3: SSH session server

**Files:**
- Create: `pi/web/console_web/sshserver.py`
- Modify: `pi/web/console_web/terminal.py` (`client_argv` gains `escape: bool = True`), `pi/web/requirements-dev.txt` (`asyncssh==2.19.0`, or the version `apt-cache policy python3-asyncssh` shows on the Pi), `pi/web/console_web/config.py` (`ssh_host_key` property → `etc_dir / "ssh_host_ed25519_key"`)
- Test: `pi/web/tests/test_sshserver.py`

**Interfaces:**
- Consumes: `auth.authenticate`, `auth.LoginThrottle`, `terminal.MAX_BRIDGES`, `terminal.PtyBridge` (start/read/write/resize/close), `ports.load_port_settings`, `portnames`, `audit.event`.
- Produces:
  - `terminal.client_argv(port, user, escape=True)`; `escape=False` omits `-e M-~M-}` (SSH uses conserver's default `Ctrl-E c`).
  - `class SshContext` (dataclass): `app` (has `.state.users/.ldap_login/.throttle/.bridges/.settings`), `bridge_factory: Callable[[list[str]], bridge]` (default `terminal.PtyBridge`), `check_every: float = 10.0`.
  - `async def start_listener(ctx: SshContext, serial: int, host_key) -> asyncssh.SSHAcceptor` — one listener for port `3000 + serial`.
  - Constants `BASE_PORT = 3000`, `KEEPALIVE = 30`, `KEEPALIVE_MAX = 3`.

Tests run on Windows: they start `start_listener` on an ephemeral setup (pass `port=0` through an optional `listen_port` kwarg, serial fixed), connect with `asyncssh.connect(..., known_hosts=None)`, and use a fake bridge (records argv and writes, `read()` returns queued bytes, empty bytes = exited). Generate a throwaway key with `asyncssh.generate_private_key("ssh-ed25519")`.

- [ ] **Step 1: Write failing tests:**
  `test_operator_gets_console` — local Operator logs in with password, `term_type="xterm"` → argv `["console", "-l", "alice", "serial5"]`, banner `serial5 core-sw — Ctrl-E c . to disconnect` received first, typed `b"x\x05c."` reaches the bridge unchanged.
  `test_viewer_input_dropped` — Viewer → argv contains `-s`; typed `b"\x05cf"` → bridge writes are empty.
  `test_wrong_password_refused` — `asyncssh.PermissionDenied`; audit `ssh_login_failed` logged without the password text.
  `test_ssh_failures_count_for_web_throttle` — 5 wrong passwords for `alice` → `app.state.throttle.blocked("alice", <any ip>)` is True and a 6th try with the right password is refused.
  `test_kbdint_login` — client with `password=None` answering the keyboard-interactive prompt logs in.
  `test_ldap_user_via_callback` — unknown local name, `ldap_login` stub returns an Operator → session starts.
  `test_no_pty_refused` — `conn.run("ls")` without a pty → exit status 1, stderr says `a terminal is required (ssh -t)`, bridge factory never called.
  `test_sftp_and_forwarding_refused` — `start_sftp_client()` fails; `forward_local_port` fails.
  `test_role_lowered_ends_session` — after login, `users.set_role("alice", VIEWER)`; with `check_every=0.05` the session closes with `[session ended]`.
  `test_disabled_user_ends_session`, `test_bridge_limit` (bridges already at `MAX_BRIDGES` → message `too many sessions`, exit 1).
  `test_resize_passed` — `change_terminal_size(100, 40)` → bridge `resize(100, 40)`.
  `test_audit_open_close_via_ssh` — `console_open` and `console_close` events carry `via=ssh`, `port=serial5`.
- [ ] **Step 2: Run** `.venv-web/Scripts/python -m pytest pi/web/tests/test_sshserver.py -q` → FAIL (module missing). Install asyncssh into `.venv-web` first.
- [ ] **Step 3: Implement** `sshserver.py`. Choices fixed here: an `asyncssh.SSHServer` subclass per connection with `begin_auth → True`, `password_auth_supported → True`, `kbdint_auth_supported → True` with a single `Password:` prompt (no echo), `public_key_auth_supported → False`; password check runs `auth.authenticate` in `asyncio.to_thread`, guarded by `throttle.blocked(username, ip)` first and `failed`/`succeeded` after; the authenticated `User` is kept on the server object. `create_server(..., process_factory=handler, sftp_factory=None, allow_scp=False, agent_forwarding=False, x11_forwarding=False, line_editor=False, encoding=None, keepalive_interval=KEEPALIVE, keepalive_count_max=KEEPALIVE_MAX)`; `connection_requested`/`server_requested` return False. The handler: refuse subsystem, refuse without a terminal, reserve a slot in `app.state.bridges` before any await, write the banner, start the bridge, then pump output→`process.stdout`, input→bridge (via `terminal.filter_input` for Viewer rule, but SSH Operators keep 0xFE/0xFD bytes: use a separate `ssh_input(data, role)` that returns `b""` for Viewer and `data` otherwise), terminal size changes → `bridge.resize`, a watcher re-reading `app.state.users.get(name)` every `check_every`. Any end path closes the bridge (shielded), discards the slot, and writes the `console_close` audit line once.
- [ ] **Step 4: Run** the new tests and the full suite → PASS.
- [ ] **Step 5: Commit** `feat(web): SSH logins straight onto a serial port`.

### Task 4: Listeners follow the connected boards

**Files:**
- Modify: `pi/web/console_web/sshserver.py`
- Test: `pi/web/tests/test_sshserver.py`

**Interfaces:**
- Consumes: `start_listener`, `identity.boards_present`, `portnames`.
- Produces: `class ListenerSet(ctx, host_key, boards=lambda: identity.boards_present(ctx.app.state.settings.rs232_dir), start=start_listener, every=10.0)` with `async reconcile() -> None`, `async run() -> None` (reconcile forever, logging and continuing on errors), `async close() -> None`, and property `open_ports: set[int]` (TCP ports).

- [ ] **Step 1: Write failing tests** (fake `start` returning objects with `close()` / `wait_closed()`):
  `test_reconcile_opens_board_ports` — boards `{1}` → `open_ports == set(range(3001, 3017))`.
  `test_reconcile_adds_new_board` — then `{1, 3}` → adds 3033–3048, keeps 3001–3016 (no restart of those).
  `test_reconcile_closes_removed_board` — then `{1}` → 3033–3048 closed.
  `test_failed_bind_retried` — `start` raises `OSError` for 3005 once → others open, 3005 opens on the next reconcile.
  `test_close_stops_all`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** `ListenerSet`; closing a listener uses `close()` without touching live connections.
- [ ] **Step 4: Run the full suite** → PASS.
- [ ] **Step 5: Commit** `feat(web): SSH ports open only for connected boards`.

### Task 5: Wire into the service, install, document, deploy

**Files:**
- Modify: `pi/web/console_web/serve.py` (`_run`), `pi/setup.sh`, `pi/README.md`, `README.md` (if it lists access methods)
- Test: `pi/web/tests/test_serve.py`

**Interfaces:**
- Consumes: `ListenerSet`, `SshContext`, `Settings.ssh_host_key`.
- Produces: `serve.start_ssh(app, settings) -> ListenerSet | None` — None (and one log line `ssh disabled: <reason>`) when asyncssh is missing or the key cannot be read.

- [ ] **Step 1: Write failing tests:** `test_start_ssh_without_key_returns_none` (missing key file → None, web still starts); `test_start_ssh_with_key` (key written to a temp root → ListenerSet returned, `run` task created).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** `start_ssh` and call it in `_run` after the servers start; on shutdown `await listeners.close()` before returning. SSH problems never stop the web servers. `create_app` must expose the same `app.state` the SSH context needs (users, ldap_login, throttle, bridges, settings) — the HTTPS uvicorn app object is passed in. setup.sh: add `python3-asyncssh` to the apt list; create the key if missing: `[ -e $ETC/ssh_host_ed25519_key ] || ssh-keygen -q -t ed25519 -N '' -C console-web -f $ETC/ssh_host_ed25519_key`, then `chown consoleweb:consoleweb` and `chmod 600` on the private key, and print `ssh-keygen -lf $ETC/ssh_host_ed25519_key.pub` as `SSH-PORT-KEY: <fingerprint>`. README: connecting (`ssh -p 3005 alice@<pi>`), port table (board 1 → 3001–3016, …), roles over SSH, `Ctrl-E c .`, the fingerprint line, and `console serial5` replacing `console b1p05` everywhere in the docs.
- [ ] **Step 4: Run the full suite** → PASS.
- [ ] **Step 5: Commit** `feat(pi): start the per-port SSH server with console-web`.
- [ ] **Step 6: Deploy and check live** (deploy method from the project: tar `pi tools/hk_status.py` to the Pi, run setup.sh with sudo, log to `/root/setup.log`). Then: `console -u` lists `serial1`…; old labels kept; `/var/log/conserver/serial1.log` exists; `ss -ltn` shows 3001–3016 and nothing at 3017+; `ssh -p 3001 <web user>@10.132.0.132` reaches serial1 and `Ctrl-E c .` ends it; a Viewer cannot type; a wrong password is refused; the web Ports page and terminal work with the new names.
