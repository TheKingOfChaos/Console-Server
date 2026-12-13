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
- It runs on eth0 only. The USB serial adapters never take part.

**Show the neighbour:**
- A "Network neighbour" card on the Status page, visible to every role.
- It shows the switch name, the switch port (ID and description), the management IP, the VLAN if one is sent, and the age of the data.
- If no neighbour is seen, the card says "No LLDP neighbour seen".
- The data comes from `lldpcli -f json show neighbors details`, run by a new read-only root-helper verb `lldp-neighbors`. The result is cached for 30 s, so status polling does not run sudo on every poll.

**Settings (Admin):**
- An LLDP section with an Enabled switch and a System description text field.
  - The default description is "Console server (48 x RS-232)".
  - The description uses the same safe-text validation as the SNMP fields.
- Saving goes through a new helper verb `lldp-apply`. It writes `/etc/console-web/lldp.json` and `/etc/lldpd.d/console-web.conf`, then enables and restarts `lldpd`, or disables and stops it.
- Each change is written to the audit log.

**SNMP for LibreNMS:**
- lldpd runs with its AgentX subagent (`-x`).
- The generated snmpd.conf gets `master agentx` and an AgentX socket that the `_lldpd` user can reach.
- LLDP-MIB (1.0.8802.1.1.2) then answers on the existing SNMP community and v3 user, and LibreNMS discovers the neighbour.
- If SNMP is disabled in the web interface, lldpd keeps running and announcing; only the MIB is unreachable.

**Hostname:** a hostname change is picked up by lldpd. The hostname flow restarts lldpd when LLDP is enabled.

## Left to the builder

- Which icon goes on which item.
- Exact spacing.
- Card groupings within each page.
- How app.css shrinks to the few rules Bootstrap does not cover.
