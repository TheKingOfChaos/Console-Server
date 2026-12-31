# Raspberry Pi: how the software works

For people who change or debug the software. Installation and use are in the [other guides](README.md).

## Overview

![The software on the Raspberry Pi](diagrams/pi-software.svg)

- **conserver owns the serial ports.** Browser, SSH and shell sessions are all conserver clients. This is why several people can
  share a port, and why the log is complete.
- **console-web is one Python process** (FastAPI on uvicorn, plus asyncssh for the console ports).
- **Only the helper runs as root.** The web process cannot write its own settings.

## Services

| Unit | User | Does |
|---|---|---|
| `conserver-server` | conserver's own | opens and logs the 48 ports |
| `console-web` | `consoleweb` | web interface, terminals, SSH on 3001–3048 |
| `console-hk.timer` → `.service` | `nobody` | logs the board readings every 5 minutes |
| `console-web-acme-renew.timer` → `console-web-acme` | root | daily certificate check, and requests from the web page |
| `console-web-identity` | root | at start: model and description from the boards present |
| `console-web-identity.path` → `-update` | root | the same, when boards appear or disappear |
| `console-snmp` | `consoleweb` | reads the boards, ports and power outputs every minute for SNMP. Runs together with `snmpd` |
| `snmpd`, `lldpd`, `avahi-daemon` | Debian's | monitoring and `<hostname>.local` |

## From USB to a port name

![From the jack to the user](../console-server-16/docs/diagrams/console-path.svg)

- Port names follow the jack, whichever USB socket the cable is in.
- Console Server 48 and 32 have CH348L chips and WCH's driver: `/dev/ttyCH9344USB…` gets the same names, P17 is `b2p01`. See the [Pi README](../pi/README.md#console-server-48-and-32).
- The ATtiny writes the hub's serial number. If a hub has none, the rule uses the FT4232H serial numbers (`HUB2-P1`) instead.
- Jack = 4 × (cluster − 1) + channel + 1, with channel A = 0. Port = 16 × (board − 1) + jack.
- `portnames.py` is the only place that translates between `serialN` and `bXpYY`.

## Logging in

![Logging in](diagrams/login.svg)

- The browser and SSH use the same users, roles and lockout. The code is in `auth.py`, `users.py` and `ldap_auth.py`.
- A local user with the same name wins over the directory.

## Opening a console

```mermaid
sequenceDiagram
    actor U as Browser
    participant W as console-web
    participant P as console client (pty)
    participant C as conserver
    U->>W: WebSocket /ws/port/serial5
    W->>W: Check session, Origin, port and the limit of 64
    W->>P: Start: console -e … -l alice serial5 (-s for Viewers)
    P->>C: Connect to serial5
    par Output
        C-->>P: Data from the device
        P-->>W: Data, collected for at most 20 ms
        W-->>U: Binary frame
    and Input
        U->>W: Keys
        W->>W: Check the role and filter
        W->>P: Write
    and Every 10 s
        W->>W: Is the user still allowed?
    end
    U->>W: Close
    W->>P: SIGTERM, then SIGKILL after 2 s
```

- **conserver's escape is hidden.** The client is started with an escape made of the bytes 0xFE 0xFD, and those bytes are removed
  from what users type. Only the buttons can send a conserver command. Otherwise `Ctrl-E c |` would give a shell.
- SSH works the same way from the check onwards. It translates three key sequences (`Ctrl-E c .`, `f` and `l 1`) and sends
  everything else to the device.
- SSH listeners follow the boards: `ListenerSet` checks `/dev/rs232` every 10 seconds.

## Changing a setting

```mermaid
sequenceDiagram
    participant W as console-web (consoleweb)
    participant S as sudo
    participant H as console-web-helper (root)
    participant D as System
    W->>W: Check role, CSRF token and the values
    W->>S: sudo -n console-web-helper snmp-apply, JSON on stdin
    S->>H: Only this program is allowed
    H->>H: Check every value again
    H->>D: Write the file in one step, restart the service
    H-->>W: Exit code 0 with JSON, or one error line
    W->>W: Write to the audit log
```

| Exit code | Means |
|---|---|
| 0 | done, JSON on stdout |
| 1 | a system command failed. Something may have changed. |
| 2 | bad input, nothing changed |

| Area | Helper commands |
|---|---|
| Name and network | `set-hostname`, `net-apply`, `net-confirm`, `net-status`, `ntp-apply` |
| Ports | `conserver-apply`, `conserver-migrate` |
| Certificate | `cert-selfsigned`, `cert-install`, `acme-config`, `acme-request`, `acme-run`, `web-restart` |
| Login | `ldap-config` |
| Monitoring | `snmp-apply`, `lldp-apply`, `lldp-neighbors`, `identity-refresh` |

## Files

| Path | Written by | Holds |
|---|---|---|
| `/opt/console-web/` | `setup.sh` | the program, read-only for the service |
| `/usr/local/bin/console-snmp-pass` | `setup.sh` | answers `snmpd` from the last readings in `/run/console-snmp/` |
| `/usr/local/sbin/console-web-helper`, `console-web-admin` | `setup.sh` | root helper, tool for the shell and Ansible |
| `/etc/console-web/ports.json` | helper | port names and speeds |
| `/etc/console-web/snmp.json`, `lldp.json`, `ldap.json`, `acme.json` | helper | settings without secrets |
| `/etc/console-web/snmp.secret`, `ldap.secret`, `acme-secret.json` | helper | the secrets |
| `/etc/console-web/cert.pem`, `key.pem` | helper | the certificate in use |
| `/etc/console-web/ssh_host_ed25519_key` | `setup.sh` | host key of the console ports |
| `/etc/conserver/conserver.cf` | helper | made from `ports.json` |
| `/var/lib/console-web/users.db` | console-web | users, passwords as Argon2 hashes, public SSH keys (SQLite) |
| `/var/log/conserver/serialN.log` | conserver | port logs |

Sessions and lockouts are only in memory. A restart of `console-web` logs everyone out.

## Source code

Everything is in [`pi/web/console_web/`](../pi/web/console_web/):

| File | Does |
|---|---|
| `serve.py` | starts HTTPS, the port 80 redirect and SSH |
| `app.py` | builds the app: login, account, page frame |
| `auth.py`, `users.py`, `ldap_auth.py` | sessions, roles, lockout, users, directory |
| `bodylimit.py` | refuses requests over 256 KB before anything reads them |
| `routes_*.py` | the pages and their `/api/…` data |
| `sshkeys.py` | which public keys are accepted |
| `terminal.py`, `sshserver.py` | consoles in the browser and over SSH |
| `ports.py`, `portnames.py`, `identity.py` | port list, names, model |
| `power.py` | Power Switch 16 and 32 boards, through `power-switch` |
| `status.py`, `housekeeping.py`, `lldp.py`, `ntp.py` | read the system and the boards |
| `acme.py`, `render.py`, `validate.py` | certificate settings, config files, input checks |
| `helper_client.py`, [`../helper/console-web-helper`](../pi/web/helper/console-web-helper) | both ends of the root helper |
| `cli.py` | behind `console-web-admin` |
| `snmp_objects.py`, `snmp_data.py` | the list of SNMP values, and the program that reads them. `pi/snmp/gen_mib.py` makes the MIB file from the list. Only add new values: LibreNMS keeps its history by the numbers |
| `manage.py` | `console-web-admin apply` and `export`: compares settings and users with what is wanted, and changes only the difference. Used by the [Ansible role](pi-ansible.md) |
| `templates/`, `static/` | HTML, CSS and JavaScript, without a build step |

| Address | Role | Gives |
|---|---|---|
| `/api/status` | viewer | Status page data |
| `/api/ports` | viewer | port list |
| `/api/housekeeping` | viewer | board readings |
| `/api/housekeeping/{address}/{command}` (POST) | admin | reset or clear alert |
| `/api/housekeeping/boards/…` (POST) | admin | find boards, blink, set or exchange board numbers |
| `/api/power` | viewer | power boards and their outputs |
| `/api/power/{board}/{output}/{on, off or cycle}` (POST) | operator | switch one output |
| `/api/power/{board}/blink` (POST) | operator | flash the LED |
| `/api/power/{board}/forget` (POST) | admin | remove a silent board from the page |
| `/api/acme/status` | admin | state of a certificate request |
| `/ws/port/{port}` | viewer | WebSocket console |

These are for the web pages. They need a login session, and there are no API keys.

## Tests

On a PC with Linux:

```
cd pi/web
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

The tests use a temporary folder instead of `/` (`CONSOLE_WEB_ROOT`), so they need no Pi, no boards and no root.

The firmware logic has its own test: `make -C console-server-16/firmware/housekeeping test`.
