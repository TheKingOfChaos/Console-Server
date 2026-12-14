# ACME certificates and NTP servers from the web interface

Date: 2026-12-15
Status: draft for review

## Intent

Admins of the Pi console server want two things on the Settings page, without
logging in over SSH:

1. **A trusted certificate**: request one from Let's Encrypt (or another ACME
   CA), by the HTTP check or the DNS check, and have it renew on its own, so
   browsers stop warning about the self-signed certificate.
2. **NTP servers**: set which time servers the Pi uses, and see whether the
   clock is in sync. A wrong clock breaks certificate requests, renewals and
   LDAP over TLS.

## Goals

- Request an ACME certificate for one or more names, from the Settings page.
- Check methods: **HTTP-01**, and **DNS-01** with the providers **PowerDNS**
  (HTTP API), **Cloudflare** (API token) and **acme-dns**.
- CA: **Let's Encrypt** (default), **Let's Encrypt staging**, or a **custom
  ACME directory URL**, with optional External Account Binding (key ID + HMAC).
- Automatic renewal, with the expiry date and the last result on the page.
- Set up to 5 NTP servers; see the sync state.

## Non-goals

- The Pi does **not** create or update its own A/AAAA record. The admin adds
  the record and a DHCP reservation (user decision).
- DNS providers other than the three above.
- Time zone settings; the Pi serving NTP to other devices.
- Using the ACME certificate for anything but the web interface (not the
  per-port SSH host key, not LDAP client certificates).

## Anti-goals

- A failed request or renewal must never leave the web interface without a
  working certificate. The current certificate stays until a new one is fully
  in hand.
- DNS API secrets must never be shown back, logged, written to the audit log,
  or passed on a command line (visible in `ps`).
- The web process (user `consoleweb`) must not gain any privilege beyond the
  existing root helper.

## Constraints and what exists today

- console-web serves HTTPS on 443 and a redirect-only app on 80
  (`serve.py`, `redirect_app`). It runs as `consoleweb`; every privileged
  action goes through `sudo -n /usr/local/sbin/console-web-helper <verb>`
  with JSON on stdin (`helper_client.run`, 60 s timeout).
- Certificates live in `/etc/console-web/cert.pem` and `key.pem`. Today the
  page offers "self-signed" (`cert-selfsigned`) and "upload"
  (`cert-install`, which leaves a marker `cert.uploaded`). After a network
  change, `net-confirm` regenerates the self-signed certificate with the new
  IPs **unless** `cert.uploaded` exists. A new certificate takes effect when
  console-web restarts (`web-restart`).
- Secrets today are write-only on the page (LDAP bind password, SNMP
  community) and stored root-only.
- Debian trixie on the Pi: `lego` 4.9.1 is a Debian package and has the
  `pdns`, `cloudflare` and `acmedns` DNS drivers and HTTP webroot mode.
- Time: `systemd-timesyncd` is active, using the Debian pool (fallback
  servers). The Pi's network is NetworkManager, which does not hand DHCP NTP
  servers to timesyncd.
- The Pi is on a private network (10.132.0.0/22). The HTTP check works only
  if Let's Encrypt can reach the Pi on port 80 from the internet under the
  requested name; the page must say so next to the option.

## Approaches considered

| Approach | Trade-off | Decision |
|---|---|---|
| **lego** (Debian package) | Packaged, security updates by apt; has all three DNS drivers; one binary | **Chosen** |
| certbot + plugins | Debian has Cloudflare/RFC 2136 plugins but **no PowerDNS or acme-dns plugin** | Rejected |
| acme.sh | Has every driver but is not packaged; installed from GitHub, not updated by apt | Rejected (user: "keep lego") |

For DNS with PowerDNS, the **HTTP API** was chosen over RFC 2136 dynamic
updates (user decision): it needs no change on the PowerDNS server. Accepted
cost: a PowerDNS API key usually can change every zone.

For the HTTP check, **console-web's own port-80 app serves the challenge**
from a webroot folder that lego writes to. lego's standalone mode would need
port 80, which console-web holds.

## Design

### Certificate settings (Settings page, "Certificate" card)

The card gains a third choice next to "self-signed" and "upload":
**ACME (Let's Encrypt)**. Its fields:

| Field | Notes |
|---|---|
| Names | 1–10 DNS names, one per line, e.g. `pi-console02.example.dk`. Validated as hostnames with at least one dot; no IPs; wildcards (`*.example.dk`) only with a DNS method. |
| Email | Required; for the CA account (expiry notices). |
| CA | Let's Encrypt / Let's Encrypt staging / custom URL (https only). Custom shows EAB key ID + EAB HMAC (optional, HMAC write-only). |
| Method | HTTP / DNS: PowerDNS / DNS: Cloudflare / DNS: acme-dns |
| PowerDNS | API URL (http or https), server ID (default `localhost`), API key (write-only) |
| Cloudflare | API token (write-only), with a hint: Zone → DNS → Edit, limited to the zone |
| acme-dns | acme-dns server URL |

Secrets *(builder-check call)* are stored per provider and kept when the
method changes (switching back needs no retyping). The page shows "stored"
or "not set" for each, never the value; an empty field keeps the stored
value, and a **Clear** tick box removes it.

Buttons: **Save**, **Save and request certificate**. Changing names, CA or
method does not touch the served certificate until a request succeeds.

The card shows: current certificate kind (self-signed / uploaded / ACME),
subject names, issuer, expiry date, and for ACME the last request/renewal
time and result (OK, or the CA's/lego's error text, trimmed and with secrets
removed).

### Running lego

A request can take minutes (DNS propagation), longer than the helper's 60 s
limit and an HTTP request. So:

- Helper verb **`acme-config`** validates and stores the settings and
  secrets (Save). A secret left empty keeps the stored one.
- Helper verb **`acme-request`** takes no settings; it starts
  the systemd unit **`console-web-acme.service`** (oneshot, root) with
  `systemctl start --no-block` and returns at once.
- The unit runs the helper's **`acme-run`** mode, which builds the lego
  command, runs it, and on success installs the certificate.
- The page shows "Requesting…" and polls a status file
  (`/var/lib/console-web/acme-status.json`, readable by `consoleweb`:
  state `idle|running|ok|failed|action_required`, started/finished times,
  message, and for `action_required` the CNAME name and target).
- Only one run at a time (the unit is the lock; `acme-request` refuses while
  it is active).
- *(Builder-check call)* `acme-run` is **not** reachable through sudo: the
  helper refuses it unless it runs inside `console-web-acme.service`
  (checked by `INVOCATION_ID` and the unit name from
  `/proc/self/cgroup`). The web user can only start the unit.

**Issue or renew** *(builder-check call)*: `acme-run` stores a fingerprint
(names, CA URL, method, account email) of the settings the current ACME
certificate was issued with. When **Request** is pressed and the
fingerprint differs, or there is no ACME certificate yet, it runs
`lego run` (new certificate). When it matches, it runs `lego renew --days
30`, so repeated presses don't hit Let's Encrypt's duplicate-certificate
limit. The page has a **Force new certificate** tick box for `lego run`
anyway. The timer always uses the same rule, so changed settings take
effect at the next timer run even without pressing Request.

lego state lives in `/etc/console-web/acme/` (root, 0700): account key,
issued certificates, acme-dns registration. Secrets (DNS API key/token, EAB
HMAC) live in `/etc/console-web/acme-secret.json` (root, 0600), and reach
lego **only through environment variables** of the lego process, never its
command line. Non-secret settings in `/etc/console-web/acme.json` (0644).

lego is called with `--path /etc/console-web/acme`, `--email`, `--accept-tos`,
one `--domains` per name, `--server` for the CA, `--eab --kid --hmac` when set
(HMAC through the environment if lego 4.9.1 supports `LEGO_EAB_HMAC`,
otherwise see *Left to the builder*), and either `--http --http.webroot
/var/lib/console-web/acme-webroot` or `--dns pdns|cloudflare|acme-dns`.
Key type: lego's default (EC P-256).

On success `acme-run` checks that the new certificate and key match (as
`cert-install` does) and that the certificate's names are exactly the
requested ones *(builder-check call)*, keeps the previous `cert.pem` and
`key.pem` as `cert.pem.prev` and `key.pem.prev`, writes them to `cert.pem`/`key.pem` with the same
modes, writes the marker **`cert.acme`** (and removes `cert.uploaded`), and
runs `web-restart`. If console-web is not active and listening on 443
within 30 s after the restart, it restores the `.prev` files, restarts again
and reports `failed` *(builder-check call)*. On failure nothing in
`cert.pem`/`key.pem` changes.

**When ACME is "active"** *(builder-check call)*: exactly when the marker
`cert.acme` exists, i.e. after the first successful issue. Saving the
settings alone does not change the served certificate or turn renewal on.
The timer and the Status page's 14-day warning both key on `cert.acme`.

Choosing self-signed or upload afterwards removes `cert.acme` and turns
renewal off (ACME settings are kept, so it can be turned on again).

`net-confirm`'s automatic self-signed regeneration must skip when
`cert.acme` exists, the same as for `cert.uploaded`.

### HTTP-01 challenge on port 80

`redirect_app` answers `GET /.well-known/acme-challenge/<token>` from
`/var/lib/console-web/acme-webroot/.well-known/acme-challenge/<token>`
(token: `[A-Za-z0-9_-]{1,128}`, no other paths, plain text, no redirect, any
Host header). Every other request keeps today's behaviour. The folder is
written by lego (root) and readable by `consoleweb`.

### acme-dns first run

With acme-dns, lego registers an account on the first run and fails with the
CNAME the admin must create (`_acme-challenge.<name>` →
`<id>.<acme-dns domain>`). *(Builder-check call)* `acme-run` takes the
CNAME from the acme-dns registration that lego stores in
`/etc/console-web/acme/` (its JSON: `fulldomain` per name), not from lego's
text output, and sets state `action_required`. The page shows this as an
instruction, not an error: "Add this CNAME in your DNS, then press Request again." The
registration is kept in `/etc/console-web/acme/` so later runs reuse it.

### Renewal

`console-web-acme-renew.timer` runs daily at a random time
(`RandomizedDelaySec`), starting `console-web-acme.service` in renew mode
when ACME is the active kind. lego `renew --days 30`; when lego renewed,
install and restart as above. When nothing was due, only the status's
"last checked" time changes; the web service is not restarted. A failed
renewal leaves the certificate in place, writes the status and an audit
line; the Status page shows a warning when an ACME certificate has fewer
than 14 days left.

### NTP (Settings page, "Time" card)

- Up to 5 servers, hostname or IPv4/IPv6 address, one per line. Empty means
  the Debian default (the drop-in file is removed).
- Helper verb **`ntp-apply`** writes
  `/etc/systemd/timesyncd.conf.d/console-web.conf` (`[Time]` / `NTP=a b c`),
  then restarts `systemd-timesyncd`.
- The card shows, from `timedatectl show` / `show-timesync` (read via a
  read-only helper verb **`ntp-status`**, or directly if readable without
  root): synced yes/no, server in use, offset, last sync.
- The Status page gets a "Clock" line, red when not synced.

### lego output *(builder-check call)*

lego's full output goes to the journal of `console-web-acme.service`. The
status message is its last error line, cut to 500 characters, with every
stored secret value (and the PowerDNS API key, Cloudflare token, EAB HMAC)
replaced by `***` before it is written to the status file, the audit log or
the journal.

### Audit

New events: `acme_settings_saved`, `acme_requested`, `acme_issued`,
`acme_renewed`, `acme_failed` (with the trimmed error), `ntp_saved`.
Never the secrets.

### Setup

`setup.sh` installs `lego`, creates the folders above with their owners and
modes, installs `console-web-acme.service` and the renew timer (enabled; it
does nothing unless ACME is active).

## Left to the builder

- The Pi's apt reports `lego` candidate **4.9.1-2** (checked on the Pi on
  2026-12-15); build against that version.
- Exact lego 4.9.1 flags and environment variable names for each driver,
  checked against the installed version (`lego dnshelp -c pdns` etc.).
- How to pass the EAB HMAC without a command-line argument if lego 4.9.1
  only takes `--hmac`: e.g. a wrapper that runs lego with the value from a
  file descriptor, or accept it on the command line of a root-only process
  and document the exposure. Pick one and say which.
- Layout of the new card fields, following the existing Settings cards.
- Status polling interval and the page's wording.
- Tests: helper verbs with a fake lego, the port-80 challenge route, the
  settings validation, the NTP drop-in writer.
