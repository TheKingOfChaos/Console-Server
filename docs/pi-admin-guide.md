# Raspberry Pi: administrator guide

- [First hour](#first-hour) · [Users](#users-and-roles) · [Ports](#ports) · [Network](#network) · [Certificate](#certificate) ·
  [Monitoring](#monitoring) · [Boards](#boards) · [Logs](#logs) · [Backup](#backup-and-restore) · [Security](#security)

## First hour

All of this except the network and the certificate can also be done [with Ansible](pi-ansible.md).

1. Log in as `admin` with the password from the installation, and change it under **Account**.
2. **Users:** make an account for each person. Keep one extra local Admin for emergencies.
3. **Settings → Hostname:** give the console server a name.
4. **Settings → Network:** set a fixed address if you need one.
5. **Settings → Time:** set your NTP servers. Logs and certificates depend on the right time.
6. **Settings → Certificate:** renew the self-signed one so it carries the new name, or install a real one.
7. **Ports:** name the ports in use and set their speed.
8. Make a [backup](#backup-and-restore).

![Settings page](img/web-settings.png)

## Users and roles

![Users page](img/web-users.png)

| Role | Can |
|---|---|
| viewer | see status and ports, watch consoles |
| operator | also type in consoles, send breaks and download logs |
| admin | everything |

- User names are lower-case letters, digits and `. _ -`, up to 32 characters. Passwords have at least 10 characters.
- A lower role applies from the next keystroke, also in open sessions.
- The last local Admin that is enabled cannot be deleted, disabled or given a lower role.
- Five wrong passwords for a name, or 20 from one address, lock it out for 15 minutes. This counts web and SSH together.
- Local users can add [SSH keys](pi-user-guide.md#ssh-key) for the console ports. With **SSH keys** beside a user you can do it for them.
- **A new password does not remove a user's keys.** If somebody else may have used the account, remove the keys too. Disabling the user
  stops everything, also open consoles.
- A key still works while the name is locked out after wrong passwords.

**Locked out?** Log in to the Pi itself (SSH port 22) and run:

```
sudo console-web-admin reset-password admin
sudo console-web-admin create-admin <name>
```

Both print a new random password.

### Company login (LDAP or Active Directory)

![LDAP page](img/web-ldap.png)

Under **Settings → LDAP login settings**. Members of the Viewer, Operator and Admin groups get that role, and the highest one wins.
Everyone else is refused.

- Use `ldaps://` or StartTLS, and upload the directory's CA certificate.
- The bind account only needs to read.
- Press **Test** with a user name before you enable it.
- Local users are checked first and always work, also when the directory is down.

Example values for both kinds of directory: [`pi/README.md`](../pi/README.md#web-interface).

![Logging in](diagrams/login.svg)

## Ports

On the **Ports** page, press the settings button beside a port.

- **Label:** up to 32 letters, digits, spaces and `. _ / -`.
- **Baud:** 1200 to 230400. The format is always 8N1 without flow control.

Saving reloads conserver. Sessions on other ports stay open.

**Do not edit `/etc/conserver/conserver.cf` by hand.** The next save on this page overwrites it.

## Network

A wrong address could lock you out, so the change is undone by itself unless you confirm it:

```mermaid
sequenceDiagram
    actor You
    participant Web as Web interface
    participant NM as NetworkManager
    You->>Web: New address, Apply with automatic rollback
    Web->>NM: Remember the old settings, start the timer
    Web->>NM: Use the new address (not saved yet)
    Web-->>You: Confirm link to the new address
    alt You open the link in time (120 s)
        You->>Web: Open the link on the new address
        Web->>NM: Stop the timer and save
        Web-->>You: Confirmed
    else The link does not open
        Note over NM: Time is up
        NM->>NM: Back to the old address
    end
```

- You can set the time from 60 to 600 seconds. Use more if you also have to change the switch port.
- With DHCP the link uses the name, `https://<hostname>.local/`.
- If the Pi restarts before you confirm, it also comes back on the old address.

**These ports must be open from your users to the console server:**

| Port | Use |
|---|---|
| TCP 443 | web interface |
| TCP 80 | sends the browser to 443, and Let's Encrypt with the HTTP method |
| TCP 3001–3048 | console ports over SSH (only for connected boards) |
| TCP 22 | the Pi itself, for administrators only |
| UDP 161 | SNMP, if enabled |

## Certificate

| Kind | Choose it when |
|---|---|
| Self-signed | it is a small or closed network. Browsers warn. |
| Upload | your company issues certificates. Paste the certificate and its unencrypted key as PEM. |
| ACME (Let's Encrypt) | you want it renewed by itself. |

For ACME, start with **Let's Encrypt staging**. When that ends in OK, change to Let's Encrypt and press
**Save and request certificate** again.

| Method | Needs |
|---|---|
| HTTP-01 | port 80 reachable from the internet under every name |
| PowerDNS | API address, API key and server name |
| Cloudflare | an API token with Zone / DNS / Edit |
| acme-dns | the server's address, and a CNAME record that the page shows you |

```mermaid
flowchart TD
    A[Request, or the daily check] --> B[lego asks the CA]
    B -- failed --> F[Old certificate stays.<br>The reason is shown under Last result]
    B -- nothing to renew --> K[Done]
    B -- new certificate --> C[Install it and restart the web interface]
    C --> D{Does the web interface<br>answer with it?}
    D -- yes --> K
    D -- no --> R[Put the old certificate back] --> F
```

If your own DNS has a different version of the zone than the internet, fill in **DNS resolvers**, for example `1.1.1.1 8.8.8.8`.

## Monitoring

| What | Where |
|---|---|
| SNMP v2c or v3 | Settings → SNMP. v2c needs a list of allowed networks. Use v3 if you can: it is encrypted. |
| LLDP | Settings → LLDP. The switch sees the console server as a neighbour, and the Status page shows the switch. |
| Board voltages | Housekeeping page, `hk-status`, SNMP, and the log every 5 minutes |

The device presents itself as `TKOC Computer And Design CON0148 console server`. The model follows the number of ports: CON0116, CON0132 or
CON0148 for one, two or three 16-port boards. A Console Server 32 is CON0132, and a Console Server 48 is CON0148. You can write your own text under **Device description**.

**LibreNMS** shows voltages, lost 24 V supplies, console ports and the Power Switch 16 or 32, and sends alerts: see [LibreNMS](librenms.md). It finds the switch
neighbour when both SNMP and LLDP are on.

For another SNMP system, use the MIB file [TKOC-CONSOLE-SERVER-MIB.txt](../pi/snmp/TKOC-CONSOLE-SERVER-MIB.txt). The readings are up to a minute old.
The console server sends no SNMP traps.

## Boards

![Housekeeping page](img/web-housekeeping.png)

| Button | Does |
|---|---|
| Reset board | restarts the USB hub and all four FT4232H. **All 16 ports of the board drop for a few seconds.** |
| Reset hub, Reset FTDI | restarts only that part. The ports drop too. |
| Clear alert | clears a stored alert, and accepts that a 24 V supply is gone |

The meaning of each word is in [Troubleshooting](../console-server-16/docs/troubleshooting.md#messages-from-the-board).

**Console Server 48 and 32:** it is one board, so a reset drops **all ports**. The third button is called **Reset serial chips**.
The page of a [Console Server 48](img/web-housekeeping-48.png) and of a [Console Server 32](img/web-housekeeping-32.png).

### Board numbers and serial numbers

Console Server 48 and 32 have no board number, only a [serial number](../console-server-48/docs/hardware.md#serial-number).

![Board numbers](img/web-board-numbers.png)

Every new board is board 1. Give boards 2 and 3 their number at the bottom of the Housekeeping page. The boards need firmware 0x06
or later.

1. Press **Find boards**. Boards with the same number are marked **same number**.
2. Press **Blink**: the MCU LED of that board flashes fast for 20 seconds.
3. Choose the new number and press **Change**. If another board has that number, the two exchange numbers.

The console ports of the board drop for a few seconds and get the names of the new number: board 2 is serial17 to serial32. **Labels
and speeds stay with the port names**, so check them on the Ports page afterwards.

**Serial number:** type the four digits that are written on the board and press **Save**. This works only once for each board. The
number cannot be changed or removed afterwards, also not by an Admin. It needs firmware 0x07 or later.

If the USB hub memory is **programmed another way**, the port names do not follow the number. `hk-status 0x30 write-hub` replaces
the contents of that memory (0x30 is board 1, 0x31 board 2, 0x32 board 3). There is no way back to the old contents.

### From the shell

```
hk-status                    # board 1
hk-status 0x31               # board 2
hk-status 0x30 reset         # also: reset-hub, reset-ftdi, clear-alert
hk-status list               # all boards
hk-status set-board b71c 2   # change a board number, see the hardware reference
hk-status set-serial b71c TKOC-D-0002   # only once for each board
```

## Power Switch 16 and 32

**Power Switch 32** is one board with 32 names, and its settings go to both halves. A second one is board 3. [More](../power-32/docs/reference.md#on-the-pi-and-in-librenms)

The Power page finds the boards by itself. **Power** is in the menu only when a board has been found. A new board can take half a minute
to show; opening `https://<console-server>/power` finds it at once. Press **Names and settings** on a board to write what is connected to each output, and to
choose:

| Setting | Default |
|---|---|
| After a power cut | turn on what was on |
| Wait after a power cut | 5 seconds |
| Time between two outputs | 1 second |
| Limit for each input | 14.0 A. At or above this, no more outputs turn on. Nothing is turned off. |

- The names and the **Alert on fault** tick boxes are saved on the Pi (`/var/lib/console-web/power.json`), the settings in the board. A tick box is off by default. When it is ticked, LibreNMS alerts if the board wants that output on but it has no power. Switching an output off never alerts.
- A board that stops answering stays on the page as an error. **Its outputs may still be on.** Press **Remove** if you took it away. After
  the last one, **Power** leaves the menu. Removing a board also takes it out of SNMP and LibreNMS at once. In LibreNMS a silent
  board shows as not answering only until the Pi restarts (see [LibreNMS](librenms.md)).
- Every on, off and restart is in the [audit log](#logs) with the user's name.
- From the shell (not in the log): `power-switch`, `power-switch on 3`, `power-switch -b 2 off 5`, `power-switch cycle 5 10`.

## Logs

| What | Command or file |
|---|---|
| Logins and changes in the web interface, power outputs switched there | `journalctl -t console-web` |
| Readings for SNMP | `journalctl -u console-snmp` |
| Changes from the command line or Ansible | `journalctl -t console-web-admin` |
| Board readings and warnings | `journalctl -t console-hk` |
| Only the warnings | `journalctl -t console-hk -p warning` |
| Certificate requests | `journalctl -u console-web-acme` |
| Everything a port has sent | `/var/log/conserver/serial5.log` |

Port logs can hold passwords and configurations. Operators, Admins and everyone in the Pi's `adm` group can read them.

## Backup and restore

Copy these folders:

| Path | Holds |
|---|---|
| `/etc/console-web/` | port names, certificate and key, SSH key, SNMP, LDAP, LLDP and ACME settings |
| `/var/lib/console-web/` | the web users |
| `/var/log/conserver/` | the port logs, if you want to keep them |

```
sudo systemctl stop console-web
sudo tar -czpf /root/console-backup.tgz /etc/console-web /var/lib/console-web
sudo systemctl start console-web
```

**The file contains passwords and private keys.** Store it encrypted and off the Pi.

To move to a new card: run the [installation](pi-install.md), stop `console-web`, unpack the file with
`sudo tar -xzpf console-backup.tgz -C /`, run the installation script again and restart the Pi. Then:

1. Save one port on the Ports page. This writes the port names and speeds back to conserver.
2. Save the SNMP and LLDP settings once.
3. Set the hostname, the network address and the NTP servers again. They are not in the backup.

`sudo console-web-admin export` shows the settings and users as text, without passwords. That is good to compare with, but it is not a backup.

Try a restore on a spare card once, before you need it.

## Security

- Put the console server on a management network. Whoever reaches a console can often reset the device behind it.
- Give each person their own account, so the log shows who did what.
- Everyone with a shell on the Pi can open every console, without the web interface's roles. Keep port 22 for a few people.
- Log out of devices when you are done. The next person on the port continues in your session.
- Update the Pi: `sudo apt update && sudo apt full-upgrade`.
