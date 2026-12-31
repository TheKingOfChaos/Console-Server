# Raspberry Pi software

Guides with pictures: [installation](../docs/pi-install.md), [user guide](../docs/pi-user-guide.md), [administrator guide](../docs/pi-admin-guide.md), [how it works](../docs/pi-architecture.md). This page is the detailed reference.

Sets up the Pi as the console server: conserver on every RS-232 jack, stable port names, and a
housekeeping logger. Tested on a Pi 4 with Raspberry Pi OS (Debian 13 trixie), board 1 Rev B.

## Install

From the repo root on your PC:

```
git archive HEAD pi power-16/tools/pwr.py | ssh admin@<pi> 'rm -rf console-setup && mkdir console-setup && tar -x -C console-setup'
ssh -t admin@<pi> sudo sh console-setup/pi/setup.sh
```

`git archive` sends the committed files with LF line ends (a Windows checkout may have CRLF).
**Console Server 48 and 32** (one board with 48 or 32 ports, CH348L chips): the same two commands. setup.sh then also builds the chips' driver, see
[below](#console-server-48-and-32). Not tried on hardware yet.

The script is safe to run again. Reboot only if it changed `/boot/firmware/config.txt`.
On the first run it prints the web interface's first admin password on a line
`FIRST-ADMIN-PASSWORD: ...` (see [Web interface](#web-interface)).

## What it sets up

| Part | What it does |
|---|---|
| Packages | conserver-server/-client, i2c-tools, git, tio, picocom, screen, python3-serial, python3-asyncssh |
| `config.txt` | `enable_uart=1`, UPDI UART (`uart5` on Pi 4, `uart4-pi5` on Pi 5), software I2C on GPIO2/3 ([Rev C notes](../console-server-16/rev-C1/REV-C-NOTES.md)) |
| `99-console-server.rules` | `/dev/rs232/b<board>p<jack>`, e.g. `b1p01` = board 1 jack P01. Keyed on the serial number of the USB hub (`HUB<board>`, written by housekeeping firmware 0x06), the hub port and the channel, so names follow the jack. Hubs without it: the FT4232H EEPROM serial `HUB<board>-P<cluster>`. Conserver and the web interface name the ports `serial1`…`serial48` (`serial5` = `b1p05`). |
| `conserver.cf` | 48 consoles `serial1`…`serial48`, 9600 8N1, every port logged to `/var/log/conserver/serialN.log`. Ports on boards that are not chained show as `down`; the web Ports page lists only the boards connected (board 1 always). |
| `ch348-driver.sh` | only with a CH348 chip connected (or `setup.sh --ch348`): WCH's driver, built by DKMS |
| `console-hk.timer` | every 5 min logs the MCU readings of boards 1–3 (0x30–0x32) to the journal |
| `hk-status`, `pymcuprog` | on the PATH, in `/usr/local/bin` |
| `console-web.service` | the web interface on https (443), a redirect on http (80) and [per-port SSH](#per-port-ssh) on 3001–3048, user `consoleweb`; code in `/opt/console-web`, config `/etc/console-web`, users `/var/lib/console-web` |
| `ssh_host_ed25519_key` | in `/etc/console-web`, host key of the per-port SSH server; created once, private part readable by `consoleweb` only. setup.sh prints its fingerprint as `SSH-PORT-KEY: ...` on every run |
| `console-web-helper` | `/usr/local/sbin`, the web interface's only root path (sudoers `/etc/sudoers.d/console-web`) |
| `console-web-admin` | `/usr/local/sbin`, reset a web password or create an admin from the shell |
| avahi, snmpd | `<hostname>.local` on the LAN; snmpd stays on Debian's localhost-only default until SNMP is set up in the web interface |
| lldpd | LLDP on eth0 only (`/etc/default/lldpd`: `-I eth0`, plus the AgentX subagent `-x` for LLDP-MIB while SNMP is enabled); see [LLDP](#lldp-and-device-identity) |
| `console-web-identity.service`, `.path` | at boot and on every board change: model from the boards present, SNMP `sysDescr` and LLDP description |

## Using it

SSH into the Pi, then:

```
console -u                 # list ports and who is on them
console serial5            # connect to jack P05 on board 1 (/dev/rs232/b1p05)
console -s serial5         # watch only (spy)
```

Inside a session: `Ctrl-E c .` disconnects, `Ctrl-E c l 1` sends a break, `Ctrl-E c ?` lists the rest.
Several people can be on one port; one has write access at a time (`Ctrl-E c f` takes it).

Other baud rates and port labels: set them on the web interface's Ports page (Admin). It rewrites
`/etc/conserver/conserver.cf` from `/etc/console-web/ports.json` and reloads conserver, e.g.

```
console serial3 { include rs232; device /dev/rs232/b1p03; baud 115200; }
```

Once the web interface is installed, setup.sh no longer copies `pi/conserver.cf` over it, and hand edits
to `/etc/conserver/conserver.cf` are lost at the next save on the Ports page.

Power Switch 16 and 32: `power-switch` (`power-switch -h` lists the commands).

Housekeeping: `hk-status` (board 1), `hk-status 0x31` (board 2), `journalctl -t console-hk` for the history.
Program the ATtiny from the Pi: `pymcuprog -t uart -u /dev/ttyAMA5 -d attiny3216 ping` (Pi 4).

Conserver listens for clients from 127.0.0.1 and trusts them, so the gates are SSH and the web
interface (its own users and roles, below).

## Console Server 48 and 32

One board with 48 ports instead of three with 16 ([its guides](../console-server-48/README.md)). [Console Server 32](../console-server-32/README.md) is the same with 32 ports and four chips.
What differs from the other boards:

- **Driver.** The CH348L's driver is not in the Linux kernel. `ch348-driver.sh` gets
  [WCH's driver](https://github.com/WCHSoftGroup/ch9344ser_linux) V2.3 at one fixed commit and lets DKMS build it, now and for every
  new kernel. It needs internet the first time. If the build fails after a kernel update, all ports of the board are gone until it is fixed:
  check with `dkms status`, and run `sudo sh ch348-driver.sh` again. Try kernel updates on a spare Pi first.
- **Names.** Jacks P01-P48 are `serial1`-`serial48`, SSH ports 3001-3048. Under `/dev/rs232` they have the names of three 16-port boards
  (P17 = `b2p01`), so conserver's settings are the same. `/dev/rs232-48/p17` also exists, and tells the web interface that this is one board.
  On Console Server 32: `serial1`-`serial32`, `b1p01`-`b2p16`, and `/dev/rs232-32/p17`.
- **Web pages.** Ports shows the cards P01-P16, P17-P32 and P33-P48 (not on the 32). Status shows how many of the six (four) serial chips are found.
  Housekeeping shows one board without a board number.
- **`hk-status`** knows the board from register 0x33. There is no `set-board`; the serial number is `TKOC-48-0001` or `TKOC-32-0001`.
- **Limits.** 8 data bits only, 1200 baud or faster. Do not connect 16-port boards to the same Pi: their names would clash.

To test a CH348 module on its own, before there is a board: `sudo sh ch348-driver.sh`. Its ports are `/dev/ttyCH9344USB0` to
`/dev/ttyCH9344USB7` = UART 0 to 7 of the chip. They get no `/dev/rs232` names, since those belong to our board. Join TXD and RXD of a UART and run
`picocom -b 115200 /dev/ttyCH9344USB0`: what you type must come back.

## Per-port SSH

Every serial port of a connected board can be reached straight from an SSH client, without a shell
on the Pi:

```
ssh -p 3005 alice@<pi>     # serial5 = board 1, jack P05
```

| Board | Ports | SSH ports |
|---|---|---|
| 1 | serial1-serial16 | 3001-3016 |
| 2 | serial17-serial32 | 3017-3032 |
| 3 | serial33-serial48 | 3033-3048 |

The SSH port is 3000 + the port number. Only boards that are connected listen; the rest of the
range stays closed (checked every 10 s).

Log in with a web interface user and its password; LDAP users log in with their directory password
(same checks and lockout as the web login). There are no key logins, no forwarding and no SFTP.

| Role | Over SSH |
|---|---|
| Viewer | watch only; keystrokes are ignored except `Ctrl-E c .` (disconnect) |
| Operator, Admin | type into the port |

Operators and Admins get three conserver commands: `Ctrl-E c .` disconnects, `Ctrl-E c f` takes
write access, `Ctrl-E c l 1` sends a break (so does the SSH client's `~B`). Any other `Ctrl-E c ...` command is sent to the device
as plain text. Viewers get only `Ctrl-E c .`; everything else they type is dropped. Anyone can
also end the session with `~.` at the start of a line (the SSH client's own escape). A role
lowered in the web interface applies from the next keystroke; the session itself ends at the
next 10 s check.

At most 10 connections may be waiting to log in at once over all the serial ports, 4 from any one
address, and each gets 30 s to log in; further connections are closed straight away (logged once
as `ssh: too many connections waiting to log in`). Logged-in sessions do not count.

The host key is created by setup.sh in `/etc/console-web/ssh_host_ed25519_key`. setup.sh prints its
fingerprint on every run as `SSH-PORT-KEY: <fingerprint>`; compare it with what your client shows
on the first connection. If the key cannot be read the service logs `ssh disabled: <reason>` and
the web interface runs without SSH.

Admins who log in to the Pi itself (SSH on port 22) use `console serial5` where older notes say
`console b1p05`.

## Web interface

Open `https://<hostname>.local/` or `https://<address>/` (http redirects to https). The certificate
is self-signed at install, so the browser warns once; upload your own under Settings → Certificate.

**First login:** user `admin` with the random password setup.sh printed (`FIRST-ADMIN-PASSWORD: ...`).
Change it under Account after the first login (never pass a password on a command line: sudo logs
it to the journal). Later setup runs leave the users alone.

**Colour mode:** the pages follow the computer's light or dark setting. The button next to the
user menu in the top bar switches to Light, Dark or "Same as system"; the choice is kept per
browser (`localStorage` key `cw-theme`). Everything (Bootstrap, icons) is served by the Pi
itself, so the interface works on a network without internet access.

**Roles** (checked on the server for every page and terminal):

| Role | Can |
|---|---|
| Viewer | Status, Housekeeping, Power, Ports, watch a terminal (read only, `console -s`) |
| Operator | as Viewer, plus type into terminals (break, disconnect), read port logs, and turn outputs on the Power page on, off or restart them |
| Admin | everything: port labels and baud rates, names and settings of the power outputs, Settings (hostname, network, SNMP, LLDP, certificate, LDAP) and Users |

**LDAP** (Settings → LDAP login settings). Local users are always checked first and keep working
when the directory is down. Use `ldaps://` (or StartTLS) and upload the directory's CA certificate.
The bind account only needs read access. Members of the Admin/Operator/Viewer group DN get that
role (highest wins); everyone else is refused. Use **Test** with a username before enabling.

| | Active Directory | OpenLDAP |
|---|---|---|
| Server URI | `ldaps://dc1.corp.example.com` | `ldaps://ldap.example.com` |
| Profile | AD (`sAMAccountName`) | OpenLDAP (`uid`) |
| Bind DN | `CN=svc-console,OU=Service Accounts,DC=corp,DC=example,DC=com` | `cn=console,ou=services,dc=example,dc=com` |
| Base DN | `DC=corp,DC=example,DC=com` | `ou=people,dc=example,dc=com` |
| Group lookup | memberOf | groupOfNames (or posixGroup / memberOf overlay) |
| Admin group | `CN=Console Admins,OU=Groups,DC=corp,DC=example,DC=com` | `cn=console-admins,ou=groups,dc=example,dc=com` |
| Operator group | `CN=Console Operators,OU=Groups,DC=corp,DC=example,DC=com` | `cn=console-operators,ou=groups,dc=example,dc=com` |
| Viewer group | `CN=Console Viewers,OU=Groups,DC=corp,DC=example,DC=com` | `cn=console-viewers,ou=groups,dc=example,dc=com` |

**Changing the IP address** (Settings → Network) is applied with an automatic rollback: the page
shows a confirm link to the new address (`https://<hostname>.local/` for DHCP). Open it within the
rollback time (default 120 s, 60–600) and the change is kept; if you cannot reach the Pi on the new
settings, do nothing and it returns to the old ones by itself.

### LLDP and device identity

lldpd announces the Pi on eth0 (never on the USB serial adapters): hostname, eth0's management
address and the device description, so the switch lists the console server as a neighbour.
Settings → LLDP (Admin) turns it on or off (`/etc/console-web/lldp.json`,
`/etc/lldpd.d/console-web.conf`). A hostname change restarts lldpd so the new name is announced.
setup.sh turns Wi-Fi off at boot (`dtoverlay=disable-wifi`); remove that line from
`/boot/firmware/config.txt` and reboot to get it back. lldpd 1.0.18 lists Bridge, Router, Wlan and
Station as *available* capabilities whatever the hardware; only Station is sent as enabled.

**Device identity.** The model follows the boards present (distinct `b<N>` under `/dev/rs232`):
1 board `CON0116`, 2 `CON0132`, 3 or more `CON0148`, none: no model. A Console Server 32 is `CON0132`, a 48 `CON0148`. The device description is
the Settings → SNMP field *Device description*; left empty it is automatic, e.g.
`TKOC Computer And Design CON0148 console server`. The same text is the SNMP `sysDescr` and the
LLDP system description; the LLDP-MED inventory says manufacturer `TKOC Computer And Design` and
the model, so nothing announces a Raspberry Pi (`sysObjectID` is `1.3.6.1.4.1.63050.100`, by which
[LibreNMS](../docs/librenms.md) knows the device). `console-web-identity.service` recomputes it at boot, after udev,
and restarts snmpd/lldpd only if the text changed. `console-web-identity.path` watches `/dev/rs232`
and refreshes it about 5 s after a board's ports appear or disappear, so a board that enumerates late
or is added later is counted without a reboot.

The Status page's **Network neighbour** card (every role) shows the switch seen on eth0: name, port
ID and description, management address, VLAN and age. It is read with `lldpcli` and cached for 30 s.
On the Pi: `sudo lldpcli show neighbors`, `sudo lldpcli show chassis details`.

**LibreNMS** discovers neighbours through LLDP-MIB (`1.0.8802.1.1.2`) over SNMP. lldpd serves it as an
AgentX subagent of snmpd (`master agentx` and an `/var/agentx/master` socket the `_lldpd` group can
use are always in the generated `snmpd.conf`), so it answers on the same v2c community and v3 user
as the rest of the agent:

```
snmpwalk -v2c -c <community> <pi> 1.0.8802.1.1.2.1.4
```

With SNMP disabled in the web interface, snmpd is stopped and lldpd runs without `-x` (so it does
not log a failed AgentX connect every 15 s): it keeps announcing to the switch, but LibreNMS sees no
LLDP-MIB until SNMP is enabled again. lldpd advertises only the Station capability.
Saving SNMP settings restarts lldpd when the LLDP-related settings change (the device description,
or SNMP on/off, which switches `-x`); the switch then briefly loses the neighbour until lldpd's next
frame. A community or source-network change alone does not restart lldpd. If lldpd cannot be
updated, SNMP is still saved and the page shows a warning.

**Locked out?** SSH in and run

```
sudo console-web-admin reset-password admin      # prints a new random password
sudo console-web-admin create-admin <name>       # if the admin account is gone
```

A reset does not end sessions that are already logged in; `sudo systemctl restart console-web` does.
Logs: `journalctl -t console-web` (logins and admin changes; no passwords, tokens or communities).

### Certificates (ACME)

Settings, **Certificate (ACME)** gets and renews a Let's Encrypt (or other ACME) certificate for the
web interface with `lego`. Pick the method, enter the names, and press **Request**. For a first try
use the **staging** CA: it has no rate limits and its certificates are not trusted by browsers, so
switch to production once staging ends in `issued`.

- **HTTP**: Let's Encrypt must reach port 80 of the Pi from the internet under every name. The Pi
  answers the challenge itself; no credentials are needed.
- **PowerDNS**: the API URL, the API key and the server ID (usually `localhost`).
- **Cloudflare**: an API token with Zone, DNS, Edit permission for the zone.
- **acme-dns**: the acme-dns server URL. Add the CNAME record the page shows, then press **Request**
  again.

**DNS resolvers** (DNS methods, optional): lego asks DNS which zone each name belongs to. If the
local DNS has its own version of the zone (split horizon, e.g. an internal `mgmt.example.dk` under a
public `example.dk`), lego picks the internal zone and the provider answers 404 for it. Enter up to
3 resolvers that see the public view, e.g. `1.1.1.1 8.8.8.8` (port 53 unless `host:port`); the Pi
must be allowed to reach them. Empty uses the system resolvers.

Pointing the name at the Pi (the A record) is your job. A timer (`console-web-acme-renew.timer`)
checks once a day, at a random time within 12 hours, and renews when the certificate is near expiry.
Details and errors: `sudo journalctl -u console-web-acme`; the Settings card shows the last result.
The timer does nothing until a certificate has been issued from the page. The ACME job's audit lines
(issued, renewed) are in `journalctl -t console-web-acme`; the web interface's own audit lines stay
under `-t console-web`.

### Time (NTP)

Settings, **Time** takes up to 5 NTP servers. Empty means the Debian pool. The Status page shows
whether the clock is NTP synced. Certificates and logins depend on a correct clock.
