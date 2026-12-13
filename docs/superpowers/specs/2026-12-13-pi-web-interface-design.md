# Console Server web interface: design

Date: 2026-12-13. Status: reviewed, awaiting owner approval.

## Intent

The console server (a Raspberry Pi on up to three 16-port RS-232 boards) is today managed only over SSH:
conserver for the ports, `hk-status` for the housekeeping MCU, and hand edits for network settings
(see `pi/README.md`). The owner wants a web interface so that people can:

1. set the **hostname**, **IP address** and **SNMP** information;
2. **use the console ports** from the browser;
3. see the **status of the Pi** and the **housekeeping** readings;

with **several users**, three roles, and logins against **Active Directory and OpenLDAP** as well as local accounts.

## Goals

- One web app on the Pi, HTTPS, covering the four areas above.
- Browser terminal for any of the 48 ports (`b1p01`…`b3p16`), shared with SSH users through conserver.
- Multi-user, three roles (below), local accounts plus optional LDAP (AD and OpenLDAP, both supported).
- Changing the IP from the web cannot lock you out.
- Installed by `pi/setup.sh`, all dependencies from Debian apt (no pip, no internet needed at runtime).

## Non-goals

- Per-port permissions (roles apply to all ports; the owner confirmed roles are enough).
- Kerberos / single sign-on, SAML, OIDC. LDAP bind with username and password only.
- Wi-Fi configuration, IPv6 configuration beyond what the Pi does by default, VLANs, bonding.
- Managing several console servers from one page.
- Firmware updates (ATtiny, hub EEPROM, FTDI EEPROM) from the web.
- Replacing SSH access: `console b1p05` over SSH keeps working exactly as now.

## Anti-goals (failure even if it "works")

- A typo in the IP or a dead LDAP server locks everyone out.
- The web app going down stops conserver or its port logging.
- A Viewer can type on a console port.
- Pages or the terminal need internet (CDN scripts, web fonts): the box sits in a cabinet network.
- Secrets (LDAP bind password, SNMP community, user hashes) readable by any account other than root and the
  `consoleweb` service account, or sent to the browser.

## Constraints and facts

- Pi 4 (Pi 5 must also work), Raspberry Pi OS / Debian 13 trixie, Python 3.13, 4 GB RAM.
- NetworkManager is active; eth0 is `Wired connection 1`, currently DHCP (10.132.0.132/22).
- conserver 8.2.7 on port 3109, localhost only, localhost trusted (no conserver password); 48 consoles,
  config from `pi/conserver.cf`. Ports on unchained boards show `down`.
- Housekeeping: `/usr/local/bin/hk-status [0x30|0x31|0x32] [reset|reset-hub|reset-ftdi|clear-alert]`
  (from `tools/hk_status.py`), I²C bus 1; a timer also polls every 5 min.
- Available in apt (trixie): python3-fastapi 0.115, python3-uvicorn 0.32, python3-websockets 15,
  python3-ldap3 2.9, python3-argon2, snmpd 5.9.4.
- The Pi currently reports under-voltage (`throttled=0x50005`, hardware issue on Rev B board 1): the status
  page should show it clearly, not hide it.

## Approaches considered

| | Approach | Trade-off |
|---|---|---|
| **A (chosen)** | Custom Python web app (FastAPI) on the Pi, browser terminal via xterm.js bridged to conserver's own client | All our code to maintain, but screens and roles fit exactly |
| B | Cockpit plus custom pages for ports, housekeeping, SNMP | Less networking code (Cockpit has IP rollback, AD join via SSSD), but only "admin or not": Viewer/Operator would be bolted on, AD join is heavy, two UI styles |
| C | Webmin | Dated, same role problem as B |

The owner picked A.

## Decided by the owner

- Custom web app (approach A).
- Multi-user with three roles across all ports: **Viewer**, **Operator**, **Admin**.
- LDAP must support both **Active Directory** and **OpenLDAP**.
- Settings to manage: hostname, IP address, SNMP information.
- Browser terminal: toolbar buttons only, no conserver `Ctrl-E c` key commands.

## Design

### Roles

| Role | Can |
|---|---|
| Viewer | see status, housekeeping, port list; open a port **read-only** (watch output) |
| Operator | Viewer + type on ports, send break, take write access |
| Admin | Operator + hostname, IP, SNMP, users, LDAP settings, port labels/baud, MCU resets |

Roles are enforced on the server for every HTTP route and WebSocket, not only hidden in the UI.

### Architecture

- Service `console-web` (systemd), FastAPI under uvicorn, runs as an unprivileged system user
  `consoleweb` (groups `dialout`, `i2c`). Listens HTTPS on 443 (via `AmbientCapabilities=CAP_NET_BIND_SERVICE`),
  plain 80 only redirects to 443.
- Privileged changes go through one root helper, `/usr/local/sbin/console-web-helper`, allowed by a single
  sudoers line for `consoleweb`. The helper takes a fixed verb and validated arguments
  (`set-hostname`, `net-apply`, `net-confirm`, `snmp-apply`, `conserver-apply`, `cert-install`) and refuses anything else.
  The web process never runs a shell string.
- Frontend: plain HTML/CSS/JS served by the app, no build step, no external URLs. xterm.js (and its fit addon)
  vendored into the repo (MIT licence file kept alongside).
- Code lives in `pi/web/` in this repo; `pi/setup.sh` installs it to `/opt/console-web`, data in
  `/var/lib/console-web` (mode 0700, owner consoleweb), config in `/etc/console-web/` (root-owned secrets
  readable by consoleweb only where needed).
- **Secrets (builder-check call):** the web process does LDAP itself, so `consoleweb` may read the LDAP bind
  password (`/etc/console-web/ldap.secret`, `root:consoleweb 0640`) and owns `users.db`. No other account,
  including `admin` without sudo, can read either. SNMP secrets are written only by the helper and are not
  readable by `consoleweb` (`/etc/snmp/snmpd.conf.d/console-web.conf`, root 0600).

### Login and users

- Login form, server-side sessions (random token in an `HttpOnly; Secure; SameSite=Strict` cookie),
  8 h idle timeout. WebSockets check the session and the `Origin` header.
- Failed-login throttling per username and per source IP.
- **Local users** in SQLite (`/var/lib/console-web/users.db`), argon2 hashes, role per user. Admins add,
  disable, reset passwords and change roles. Every user can change their own password.
- The first Admin is created by `setup.sh` (it asks for a password, or prints a random one once).
- **Local accounts are checked first and always work**, so the local admin gets in when LDAP is down.
  The app refuses to disable or demote the last enabled local Admin.
- **LDAP (optional, off by default)**, configured by an Admin on the web page:
  - server URI(s) with failover, `ldaps://` or StartTLS, optional CA certificate upload, "verify
    certificate" on by default;
  - a service bind DN and password (stored in `/etc/console-web/ldap.secret`, `root:consoleweb 0640`, never
    shown again);
  - base DN, and a **profile**: Active Directory (user attribute `sAMAccountName` or UPN, groups via
    `memberOf` with nested-group match `1.2.840.113556.1.4.1941`) or OpenLDAP (user attribute `uid`, groups
    by `memberOf` overlay or by searching `groupOfNames`/`posixGroup` membership);
  - three group DNs mapped to Viewer / Operator / Admin; a user in several gets the highest; in none:
    refused. Role is looked up at every login.
  - a "Test" button that binds, finds a given user and shows the groups and resulting role.
  - LDAP users appear in the user list after first login (read-only, for audit).
- Audit log to the journal (`journalctl -t console-web`): logins and failures, settings changes with old/new
  values (no secrets), console sessions opened/closed with user and port, resets.

### Console ports

- **Ports page:** table of all 48 ports from `console -u` (port, label, baud, up/down, who is connected),
  refreshed every few seconds. Down boards are collapsed by default.
- **Terminal:** clicking a port opens it in a new browser tab with xterm.js. The server bridges a WebSocket to
  a pty running conserver's client as the web user: `console -l <username> [-s] <port>`.
  - Viewer: `-s` (spy) **and** the server discards any input from the browser.
  - Operator/Admin: normal attach; toolbar buttons for **Break**, **Take write access**, **Disconnect**,
    **Download log** (the conserver log file for that port).
  - **Toolbar only (owner's decision):** conserver's `Ctrl-E c` escape commands do not work from the browser.
    The client is started with an escape sequence the browser cannot produce (or escapes disabled), so every
    key the user types goes to the device, Ctrl-E included. The toolbar buttons send the needed escape
    sequences from the server side. Reason: the client runs on the Pi, and `^Ec |` would give an Operator a
    shell as `consoleweb`; `^Ec d` would take a port down for everyone. Tests must show `Ctrl-E c |` typed in
    the browser reaches the device as plain bytes.
  - Window resize passed to the pty. Closing the tab ends the client.
- Several people (web and SSH) can be on one port at once; conserver handles who writes.
- **Port settings (Admin):** label (what is plugged in, e.g. "core-sw1") and baud rate per port. Saved in
  `/etc/console-web/ports.json`; the helper regenerates `/etc/conserver/conserver.cf` from it and reloads
  conserver (SIGHUP, sessions stay up). Labels are shown on the port page and in the terminal tab title.
  `pi/setup.sh` must not overwrite these afterwards (it only seeds the file when missing).

### Settings (Admin)

- **Hostname:** validated (RFC 1123 label), applied with `hostnamectl`, `/etc/hosts` `127.0.1.1` line updated.
  Also used as SNMP sysName.
- **IP address:** DHCP or static (address/prefix, gateway, up to 3 DNS servers) on `Wired connection 1`
  via NetworkManager.
  - **Safe apply:** the helper takes an NM checkpoint with a rollback timeout (D-Bus `CheckpointCreate`,
    the mechanism Cockpit uses), then applies the change in memory only (`nmcli con mod --temporary`). No
    confirm in time: NM rolls back on its own, even if the web app has died. A reboot before the
    confirm comes back on the profile on disk, which still holds the last confirmed settings. An NM restart
    inside the window keeps the unconfirmed settings until a reboot. Timeout 120 s by
    default, adjustable on the form from 60 s to 10 min.
  - **Confirm (builder-check call):** the page shows a countdown and a
    **confirm link** to the new address carrying a random single-use token, valid only for this change and only
    until the timeout. Opening it at the new address confirms the change (keeps it, destroys the checkpoint)
    without logging in again; it then offers the login page. The token is not logged. Only the confirm writes
    the settings to the profile on disk. It then regenerates the self-signed certificate with the new address
    (skipped when an uploaded certificate is in use) and restarts the web service so the new certificate is
    served.
  - **Static to DHCP:** the new address is not known in advance, so the link uses `https://<hostname>.local/`
    (avahi-daemon, present on Raspberry Pi OS; setup.sh ensures it runs). The page says so and tells the admin
    to find the address from the DHCP server if `.local` does not resolve on their network; without a confirm
    the box goes back to the old settings.
  - The page shows the current live values (address, gateway, DNS, MAC, link speed) next to the form.
- **SNMP:** installs/uses `snmpd`. Fields: sysLocation, sysContact, sysName (default = hostname),
  enable/disable, **v2c read-only community** and allowed source network(s), optional **SNMPv3 user**
  (SHA/AES, authPriv). Written by the helper to `/etc/snmp/snmpd.conf.d/console-web.conf`; agent listens on
  UDP 161 on all addresses; read-only. Community and v3 passwords are never sent back to the browser.
- **HTTPS certificate:** self-signed certificate made at install (CN and SAN = hostname and IP); an Admin can
  upload a certificate + key (PEM). Regenerating the self-signed certificate after a hostname change is a button.
  After an upload or a regenerate the web service restarts itself (helper `web-restart`) and the page reloads.

### Status page

- Pi: model, hostname, OS and kernel, uptime, load, CPU temperature, CPU frequency, memory, disk,
  **power/throttle flags decoded** from `vcgencmd get_throttled` (now vs since boot, under-voltage shown in
  red), network (address, link, MAC), time and NTP sync.
- Services: conserver, snmpd, console-web, console-hk timer (active/failed).
- USB: number of FT4232H found and the boards they belong to (from the `HUB<b>-P<n>` serials).
- Refreshed every 5 s on the open page.

### Housekeeping page

- One card per board that answers (0x30–0x32): firmware, uptime, reset cause, +24V, +5V (V/mA), +3.3V (V/mA),
  24 V input (V/mA/W) when U35 is fitted, status / alert latch / status2 flags in words.
- Refreshed every 5 s. `tools/hk_status.py` gains a `--json` option so the app reads values, not text
  (the text output stays as is for SSH users and the timer).
- Admin buttons with a confirm step: reset hub + FTDI, reset hub, reset FTDI, clear alert. A reset drops every
  port on that board for a moment; the confirm says so.
- Small history graph of the last 24 h is **out of scope for v1** (the journal keeps the 5-min readings).

### Look

- Simple, dense, works on a laptop and a phone. Left navigation: Status, Ports, Housekeeping, Settings
  (Admin), Users (Admin), Account. Light and dark theme from the browser preference.

## Testing

- Unit tests (pytest) for: role checks on every route, local auth and lockout rules, LDAP profile logic
  (group mapping, nested AD groups) against a mocked ldap3 connection, input validation for hostname / IP /
  SNMP / port settings, helper argument validation, conserver.cf generation.
- On the Pi: login as each role, Viewer input is ignored, terminal works alongside an SSH user on the same
  port, IP change rollback (apply wrong gateway, do not confirm, box comes back), SNMP walk from a PC.
- LDAP against a real AD and a real OpenLDAP: the owner has both; test accounts in each role group are needed.

## Left to the builder

- Module layout inside `pi/web/`, session store details, exact page layout and styling.
- pty bridging details (asyncio, buffer sizes), keep-alive pings.
- Whether `ports.json` or SQLite holds port labels (must survive reinstall either way).
- How `hk-status --json` shapes its output.
