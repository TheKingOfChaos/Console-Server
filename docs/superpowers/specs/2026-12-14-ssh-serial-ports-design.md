# Per-port SSH logins and serial1–48 port names — design

## Why

Today a serial port is reached by SSH-ing to the Pi as the Linux user `admin` and running
`console b1p05`. Only one Linux account exists, so web users (local and LDAP) cannot use SSH at
all, and the port names follow the hardware (board, jack) rather than a simple number.

The owner wants:

- one SSH port per serial port: `ssh -p 3005 alice@<pi>` lands straight on serial 5;
- the same users, passwords and roles as the web interface (local users and LDAP);
- only the SSH ports that belong to connected boards listening;
- the ports renamed to `serial1` … `serial48`.

## Goals

- SSH on TCP 3001–3048 maps to serial1–serial48 (port = 3000 + N).
- Login with the web interface's users: local first, then LDAP, exactly as the web login decides.
- Roles as in the browser terminal: Viewer watches (read only), Operator and Admin type.
- A TCP port listens only while its board is connected (b1 → 3001–3016, b2 → 3017–3032,
  b3 → 3033–3048); boards appearing or going away are picked up without a restart.
- Console names `serial1`–`serial48` everywhere a person sees a port: conserver (`console
  serial5`), the web Ports page and terminal, log files.

## Non-goals

- SSH public-key login for web users (may come later).
- Any shell, command execution, SFTP, port or agent forwarding on 3001–3048.
- Changing the normal SSH server on port 22 or the Linux `admin` account.
- Renaming the device links under `/dev/rs232` (`b1p05` stays; board detection and udev rely on it).

## Anti-goals

- A second user database or a second login rule: SSH must not accept anyone the web login
  would refuse, and must apply the same lockout.
- Viewers gaining write access through conserver escape commands (`Ctrl-E c f`).
- Creating Linux accounts for web or LDAP users.

## Approaches considered

1. **SSH listener inside console-web (chosen).** asyncssh (Debian `python3-asyncssh`) runs in
   the web service's event loop next to uvicorn, authenticates through the existing
   `auth.authenticate` and `LoginThrottle`, and runs the same `console` client the browser
   terminal uses. One login rule, one role check, no system accounts.
2. OpenSSH on extra ports with an NSS module and PAM bridge for web/LDAP users: many moving parts
   in the system login, and LDAP users unknown to NSS are awkward. Rejected.
3. A shared Linux account whose forced command asks for the web login: two logins. Rejected.

## Design

### Port names

- `ports.ALL` becomes `serial1` … `serial48`. Serial N is board `(N-1)//16 + 1`, jack
  `(N-1)%16 + 1`, device `/dev/rs232/b<board>p<jack:02d>`.
- One mapping helper (name ↔ number ↔ board/jack ↔ device) used by ports, render, validate,
  terminal and the SSH server.
- `validate.port_name` accepts `serial1`–`serial48` only (no leading zeros).
- `conserver.cf` (both the shipped `pi/conserver.cf` and the rendered one) names consoles
  `serialN` with the matching `/dev/rs232/...` device; the comment shows the board and jack.
- `ports.json`: reading accepts the old `b1p05` keys and maps them to `serial5` (a new key wins if
  both exist); the next save writes only new keys.
- Upgrade in setup.sh: if conserver.cf still has `b1p..` consoles, regenerate it from
  `ports.json` through the helper (so labels and baud rates survive), rename existing
  `/var/log/conserver/b<B>p<JJ>.log*` to `serial<N>.log*`, then restart conserver. An install
  from before the web interface (no `ports.json`) gets the shipped serialN conserver.cf, and
  its logs are renamed the same way just before that file goes in and conserver restarts.
- The console client's first line, `[Enter `M-~M-}?' for help]`, names the private escape
  nobody types; the browser terminal and SSH sessions hide it (only as the very first output).
- Web: the Ports page, terminal URL (`/ws/port/serial5`, `/terminal/serial5`), logs page and
  JavaScript show `serialN`; the board is still shown/grouped as today.

### SSH server

- Module `sshserver.py`, started from `serve.py` in the same loop as the HTTPS/HTTP servers; if
  it cannot start (no host key, asyncssh missing) the web interface still runs and the failure
  is logged.
- Listens on `0.0.0.0:3000+N` for every port of a connected board
  (`identity.boards_present(settings.rs232_dir)`), re-checked every 10 s: new boards get
  listeners, listeners of removed boards close. Open sessions are not cut when a listener closes.
- Host key `/etc/console-web/ssh_host_ed25519_key` (owner consoleweb, 0600), created by setup.sh
  if missing; setup prints its fingerprint.
- Authentication: password and keyboard-interactive only. Each try goes through
  `LoginThrottle.blocked/failed/succeeded` (shared with the web login, keyed by username and
  client IP) and `auth.authenticate(users, ldap_login, …)`. Disabled users are refused (as the
  store already does). Audit events `ssh_login` / `ssh_login_failed` (user, ip, port), never the
  password.
- Session: exactly one session channel with a PTY; shell or exec requests both start the console
  (any command text is ignored); subsystems (SFTP), port forwarding, agent and X11 forwarding are
  refused.
- The console client: `console -e M-~M-} -l <user> [-s] serialN`, with the browser terminal's
  private escape (0xFE 0xFD), not conserver's normal `Ctrl-E c`. The bytes 0xFE and 0xFD are
  stripped from everything typed, so only the server can send a conserver command. A per-session
  translator turns exactly three typed sequences into the private escape: `Ctrl-E c .`
  (disconnect), `Ctrl-E c f` (write access) and `Ctrl-E c l 1` (break), also when split across
  reads. Operators and Admins get all three; Viewers (`-s`) get only `Ctrl-E c .`. Every other
  sequence (such as `Ctrl-E c |`, which would run a local shell) is sent to the device as plain
  text for Operators and dropped for Viewers, as is everything else a Viewer types. Everyone can
  also leave with the SSH client's own `~.`.
- An SSH break request (OpenSSH `~B`) sends the same serial break as `Ctrl-E c l 1`, for
  Operators and Admins only (role re-read as for typing); Viewers' breaks are ignored.
- Window size changes are passed to the pty.
- Every read of typed input (and every `~B`) re-reads the user, as the browser terminal does per
  frame, and filters with the lower of the current role
  and the role at login, so a demoted Operator can no longer type even before the session ends;
  a missing or disabled user ends the session at once.
- The role is re-read every 10 s like the browser terminal (never above the role at login): a
  deleted or disabled user, or an LDAP user removed from the groups at next login, ends the
  session with a short message. Lowered from Operator to Viewer → session ends (simpler than
  switching to spy mid-session).
- Shares the browser terminal's limit of 64 live console clients (`app.state.bridges`).
- Connections not yet logged in are capped over all ports, like OpenSSH's MaxStartups: 10 in
  total and 4 per client address; more are closed at once. A connection's place is freed when it
  logs in or goes away, and the 30 s login timeout bounds how long it can hold one.
- Banner on connect: `serial5 <label> - Ctrl-E c . to disconnect`, plain ASCII (non-ASCII and
  control characters dropped from the label), so it shows right on any terminal.
- Audit `console_open` / `console_close` with `via=ssh`, as the browser terminal logs them.
- SSH keepalive every 30 s; a dead client is dropped after 3 missed replies.

### Docs

pi/README.md: how to connect (`ssh -p 3005 alice@<pi>`), the port table, Viewer/Operator
behaviour, the host-key fingerprint, the rename (and that `console serial5` replaces
`console b1p05`).

## Left to the builder

- Exact asyncssh class layout and how the PTY bridge is shared with `terminal.PtyBridge`.
- Test structure (fake console, fake clock) following the existing tests.
