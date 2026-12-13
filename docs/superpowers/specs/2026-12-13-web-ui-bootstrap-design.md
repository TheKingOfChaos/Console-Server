# Web interface restyle (Bootstrap + Material Icons) and LLDP

Short design. It follows on from the Pi web interface design (2026-12-13-pi-web-interface-design.md).

## Intent

The web interface works, but it looks plain. Engineers use it in datacenters and on laptops, often for long stretches in the terminal. The goal is to make it look clean and professional and keep it readable in a dim server room or a bright aisle, without changing what it does.

## Goals

- Restyle every page with Bootstrap 5.3 and Material Icons.
- **Colour mode:**
  - Follow the operating system's dark or light setting by default.
  - A switch in the top bar can override it. The choice is stored in localStorage.
  - The theme is set before the first paint, so dark pages don't flash white.
- **Layout:**
  - A fixed menu on the left with an icon on each item. On small screens it becomes an offcanvas menu behind a button.
  - A top bar with the page title, the theme switch, and a user menu (Account, Log out).
- **Status and housekeeping:** cards for the main readings.
  - Alarms (under-voltage, throttling, out-of-range voltages) show as red badges or alerts.
- **Ports and users:** compact tables (`table-sm`).
  - Ports get a filter box, green "up" and grey "down" badges, and Open and Spy buttons on each row. All 48 ports should fit on a laptop screen.
- **Forms:** settings, LDAP, users and account forms are grouped in cards with proper labels and validation feedback.
  - Dangerous actions (IP change, delete user, regenerate certificate) use red buttons.
- **IP-change countdown:** shown as a progress bar.
- **Terminal page:**
  - The terminal fills the space left over.
  - The toolbar becomes a slim button group showing the port name and whether the session is in Spy mode.
- **Login page:** a centred card.

## Non-goals

- The restyle changes no routes, roles, permissions, CSRF, root helper or behaviour. Only the LLDP section below adds behaviour.
- No new JavaScript framework and no build step.
- No custom per-site theming.

## Anti-goals

- Anything loaded from the internet, such as a CDN or Google Fonts. Console servers often sit on isolated networks.
- A layout that hides ports or needs a lot of scrolling to reach a console.
- Making the terminal smaller or harder to read.

## Constraints

- **Bootstrap:** comes from Debian's `libjs-bootstrap5` (5.3.5). The CSS and the bundle JS are served by the app from /usr/share/javascript/bootstrap5, the same way xterm is served at /xterm.
- **Icons:** come from Debian's `fonts-material-design-icons-iconfont` (6.7.0, classic Material Icons with ligatures). The app serves that font directory and uses `<span class="material-icons">name</span>`.
  - The newer "Material Symbols" set is not packaged, so it is not used.
- **setup.sh:** installs both packages.
- **Existing tests:** template and route tests must keep passing. Tests that check exact HTML may be updated where only the markup changed, not what it means.
- **Inline scripts:** the theme script runs before the first paint. If the app has a CSP or no-inline policy, put it in a small static file loaded in `<head>`.

## Approaches considered

1. **Chosen: Bootstrap 5.3 from Debian + Material Icons from Debian.** Works offline, gets security updates through apt, and has a built-in dark mode (`data-bs-theme`).
2. **A Bootswatch theme.** It is not packaged in Debian, so we would have to keep a copy up to date ourselves. Rejected.
3. **Keep the hand-written CSS and polish it.** It is cheaper, but it doesn't meet "make it look nice" at the same quality. Rejected.

The user asked for Bootstrap and Material Icons. The layout, the colour-mode behaviour and the packaging are Claude's calls, which the user approved through this document.

## LLDP (added at the user's request: "all three", plus SNMP for LibreNMS)

The team runs LibreNMS, which discovers neighbours through LLDP-MIB over SNMP.

**Announce:**
- Install `lldpd` (Debian 1.0.18). It is enabled by default.
- It announces the hostname and the management IP of eth0, so switches list the console server as a neighbour.
  - The generated lldpd conf pins the management address to eth0 (`configure system ip management pattern eth0`: eth0's first IPv4 and first IPv6), so a wlan0 or USB-Ethernet address is never advertised.
  - It advertises the Station capability only (`configure system capabilities enabled station`).
- It runs on eth0 only. The USB serial adapters never take part.

**Show the neighbour:**
- A "Network neighbour" card on the Status page, visible to every role.
- It shows the switch name, the switch port (ID and description), the management IP, the VLAN if one is sent, and the age of the data.
- If no neighbour is seen, the card says "No LLDP neighbour seen".
- The data comes from `lldpcli -f json show neighbors details`, run by a new read-only root-helper verb `lldp-neighbors`. The result is cached for 30 s, so status polling does not run sudo on every poll.

**Settings (Admin):**
- An LLDP section with an Enabled switch and a System description text field.
  - The description field defaults to empty, which gives the automatic text (see Device identity below).
  - The description uses the same safe-text validation as the SNMP fields.
- Saving goes through a new helper verb `lldp-apply`. It writes `/etc/console-web/lldp.json` and `/etc/lldpd.d/console-web.conf`, then enables and restarts `lldpd`, or disables and stops it.
- Each change is written to the audit log.

**SNMP for LibreNMS:**
- lldpd runs with its AgentX subagent (`-x`) only while SNMP is enabled. The helper renders `/etc/default/lldpd` (`DAEMON_ARGS="-x -I eth0"` or `"-I eth0"`) from the SNMP state whenever snmp-apply, lldp-apply or identity-refresh runs. With snmpd stopped, `-x` would only log a failed AgentX connect every 15 s.
- snmp-apply re-renders the lldpd conf (the description) and `/etc/default/lldpd` (`-x`). It restarts an enabled lldpd only if one of those files changed, so a community or source-network change does not make the switch lose the neighbour. The lldpd step is best-effort: the SNMP change is applied and audited as `snmp_changed`, and an lldpd problem is reported as a separate warning (`lldp_warning`) on the page and in the audit line.
- The generated snmpd.conf gets `master agentx` and an AgentX socket that the `_lldpd` user can reach.
- LLDP-MIB (1.0.8802.1.1.2) then answers on the existing SNMP community and v3 user, and LibreNMS discovers the neighbour.
- If SNMP is disabled in the web interface, lldpd keeps running and announcing (without `-x`); only the MIB is unreachable.

**Device identity (added at the user's request: LibreNMS must not show the device as a Raspberry Pi):**
- **Device description field:** the SNMP settings get an Admin-editable field. It defaults to empty, which gives the automatic description below, and it uses the safe-text validation.
  - The generated snmpd.conf sets `sysDescr` to it.
  - lldpd's system description comes from the same field. There is one field, not two, and the LLDP section shows it read-only with a pointer to SNMP.
- **LLDP hardware details:** lldpd must not send any Raspberry Pi identity in LLDP or LLDP-MED. Check `lldpcli show chassis details` and the inventory TLVs. Override them with `configure inventory ...` (manufacturer empty or neutral, model "Console server"), or stop sending the inventory.
- **Manufacturer and model (user's values):**
  - Manufacturer: `TKOC Computer And Design`.
  - The model follows the number of boards present: 1 board gives `CON0116`, 2 boards give `CON0132`, 3 boards give `CON0148`.
  - The board count is the number of distinct `b<N>` names under `/dev/rs232`. With 0 boards the model is omitted. With more than 3 boards it is `CON0148`.
  - **Automatic description:** when the Device description field is empty (the new default), the description is `TKOC Computer And Design <model> console server`, for example `TKOC Computer And Design CON0148 console server`. A non-empty field overrides it.
  - **LLDP-MED inventory:** manufacturer = `TKOC Computer And Design`, model = `<model>`.
  - **When it is recomputed:** the helper works out the model whenever it writes snmpd.conf or the lldpd conf. A `console-web-identity.service` oneshot runs at boot, after udev settles, and calls the helper verb `identity-refresh` (empty payload only). That verb re-renders both files and restarts snmpd and lldpd only if the text changed. `console-web-identity.path` (PathChanged on `/dev/rs232`) runs it again through `console-web-identity-update.service` (5 s pause, then `udevadm settle`) whenever port names appear or disappear, so a board that enumerates after udev settles at boot, or is added later, is counted without a reboot.
  - The Settings page shows the detected model read-only.
- **sysObjectID:** stays the Net-SNMP Linux OID, so LibreNMS still detects Linux and keeps the CPU, memory, storage and interface graphs. This is a deliberate trade-off.
- **Hostname:** unchanged. Users rename it in Settings.

**Hostname:** a hostname change is picked up by lldpd. The hostname flow restarts lldpd when LLDP is enabled.

## Left to the builder

- Which icon goes on which item.
- Exact spacing.
- Card groupings within each page.
- How app.css shrinks to the few rules Bootstrap does not cover.
