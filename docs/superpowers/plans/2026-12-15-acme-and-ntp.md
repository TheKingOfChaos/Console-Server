# ACME Certificates and NTP Servers Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Admins request and auto-renew an ACME (Let's Encrypt) certificate by HTTP-01 or DNS-01 (PowerDNS, Cloudflare, acme-dns), and set the Pi's NTP servers, from the Settings page.

**Architecture:** Pure logic (validation, lego command line, fingerprints, scrubbing, NTP drop-in text, timesync parsing) lives in two new web-package modules, `console_web/acme.py` and `console_web/ntp.py`, imported by both the web app and the root helper. The helper gains verbs that store settings, start a root systemd unit, and (inside that unit only) run `lego`, install the certificate, restart console-web and roll back if it does not come up. console-web's port-80 app serves HTTP-01 challenge files; the Settings page polls a status file.

**Tech Stack:** Python 3.13, FastAPI/Jinja2, uvicorn, `lego` 4.9.1 (Debian package), systemd units/timer, systemd-timesyncd, `cryptography` (already on the Pi, 43.0.0), pytest.

**Spec:** `docs/superpowers/specs/2026-12-15-acme-and-ntp-design.md`

## Global Constraints

- Tests: `.venv-web/Scripts/python -m pytest pi/web/tests -q` from the repo root must stay green (currently 621 passed, 10 skipped).
- Every privileged action goes through `/usr/local/sbin/console-web-helper <verb>` (JSON on stdin). The sudoers rule is unchanged.
- `acme-run` must refuse unless it runs inside `console-web-acme.service`.
- Secrets (PowerDNS API key, Cloudflare token, EAB HMAC) are never shown back, logged, written to the audit log, put in status files, or passed on a command line. They reach lego only through its process environment.
- The served `cert.pem`/`key.pem` change only after a fully checked new certificate; a failed request, renewal or restart leaves (or restores) the previous pair.
- File locations and modes:
  - `/etc/console-web/acme.json` (0644, non-secret settings plus `secrets_set` flags and `issued_fingerprint`)
  - `/etc/console-web/acme-secret.json` (0600 root)
  - `/etc/console-web/acme/` (0700 root, lego `--path`; acme-dns storage `acme-dns.json` inside it)
  - `/etc/console-web/cert.acme` (marker, 0644)
  - `/etc/console-web/acme-webroot/` (0755 root; lego writes, consoleweb reads via the group on /etc/console-web)
  - `/var/lib/console-web/acme-status.json` (0644)
  - `/etc/systemd/timesyncd.conf.d/console-web.conf` (0644)
- CA URLs: Let's Encrypt `https://acme-v02.api.letsencrypt.org/directory`; staging `https://acme-staging-v02.api.letsencrypt.org/directory`.
- Names: 1–10, lower-cased, trailing dot removed, each label `[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?`, at least one dot, total ≤ 253; `*.` prefix allowed only with a DNS method; no IP addresses.
- NTP: at most 5 servers, hostname (labels as above, dots allowed) or IPv4/IPv6 address; empty list removes the drop-in.
- Status states: `idle`, `running`, `ok`, `failed`, `action_required`. Status message ≤ 500 characters, secrets replaced by `***`.
- Renewal: `lego renew --days 30`; timer daily with `RandomizedDelaySec=12h`; Status page warns when an ACME certificate has < 14 days left.
- Restart check: after `web-restart`, console-web must be active and serve the new certificate on 127.0.0.1:443 within 30 s, else restore `cert.pem.prev`/`key.pem.prev` and restart again.
- Commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. A name typed as `PI-Console02.Example.DK.` (capitals, trailing dot, spaces around) is accepted and stored as `pi-console02.example.dk` — test in Task 1.
2. Pressing **Request** while a run is still going gives "A certificate request is already running." and starts nothing — test in Task 3.
3. A secret containing a newline, or a 10 kB paste, is refused, and the error never contains the secret — test in Task 1 and Task 3.
4. `GET /.well-known/acme-challenge/../../etc/passwd` (and `%2e%2e` forms) on port 80 returns 404, never a file outside the webroot — test in Task 5.
5. The daily timer when nothing is due leaves `cert.pem` untouched and does **not** restart console-web — test in Task 4.

---

## File Structure

| File | Responsibility |
|---|---|
| `pi/web/console_web/acme.py` (new) | ACME settings validation, defaults, fingerprint, lego argv/env builder, lego output paths, scrubbing, acme-dns CNAME lookup, status file read, certificate info |
| `pi/web/console_web/ntp.py` (new) | NTP server validation, drop-in text, parse current servers and `timedatectl timesync-status` |
| `pi/web/console_web/config.py` | New path properties |
| `pi/web/helper/console-web-helper` | Verbs `ntp-apply`, `acme-config`, `acme-request`, `acme-run`; marker changes in `cert-selfsigned`, `cert-install`, `net-confirm` |
| `pi/web/console_web/serve.py` | HTTP-01 challenge files on port 80 |
| `pi/web/console_web/routes_settings.py`, `templates/settings.html`, `static/app.js` | ACME card, Time card, status polling |
| `pi/web/console_web/routes_status.py` / `status.py` | `/api/acme/status`; certificate expiry on the Status page |
| `pi/web/console-web-acme.service`, `pi/web/console-web-acme-renew.timer` (new) | Root unit and daily timer |
| `pi/setup.sh`, `pi/README.md` | Install lego, folders, units; document |

---

### Task 1: `acme.py` and the new paths

**Files:**
- Create: `pi/web/console_web/acme.py`
- Modify: `pi/web/console_web/config.py`
- Test: `pi/web/tests/test_acme.py`

**Interfaces:**
- Produces (config.py `Settings` properties): `acme_json`, `acme_secret`, `acme_dir`, `acme_marker` (= `etc_dir/"cert.acme"`), `acme_webroot` (= `etc_dir/"acme-webroot"`), `acme_status` (= `data_dir/"acme-status.json"`), `ntp_dropin` (= `root/"etc/systemd/timesyncd.conf.d/console-web.conf"`).
- Produces (acme.py):
  - `CA_URLS: dict[str, str]` keys `letsencrypt`, `staging`.
  - `METHODS = ("http", "pdns", "cloudflare", "acmedns")`
  - `SECRET_KEYS = ("pdns_api_key", "cloudflare_token", "eab_hmac")`
  - `DEFAULTS: dict` — `{"names": [], "email": "", "ca": "letsencrypt", "ca_url": "", "eab_kid": "", "method": "http", "pdns_url": "", "pdns_server": "localhost", "acmedns_url": "", "secrets_set": {k: False for k in SECRET_KEYS}, "issued_fingerprint": ""}`
  - `validate_names(lines: list[str], method: str) -> list[str]`
  - `validate_config(raw: dict) -> dict` — keys `names, email, ca, ca_url, eab_kid, method, pdns_url, pdns_server, acmedns_url`; raises `ValueError` with a page-ready message. `pdns_url` required for `pdns`, `acmedns_url` for `acmedns`, `ca_url` (https) for `ca == "custom"`; URLs http(s) only, ≤ 256 chars, no whitespace/control chars.
  - `validate_secret(value: str, what: str) -> str` — ≤ 512 chars, printable ASCII, no whitespace inside; message never includes the value.
  - `load_config(settings) -> dict` — `DEFAULTS` merged with `acme.json`; bad/missing file gives `DEFAULTS`.
  - `ca_url(cfg: dict) -> str` — effective directory URL.
  - `fingerprint(cfg: dict) -> str` — sha256 hex of JSON of `names` (in order), `ca_url(cfg)`, `method`, `email`.
  - `lego_command(cfg: dict, secrets: dict, mode: str, settings, lego="/usr/bin/lego") -> tuple[list[str], dict[str, str]]` — mode `run` or `renew`; argv and extra env.
  - `cert_paths(cfg: dict, settings) -> tuple[Path, Path]` — `acme_dir/"certificates"/<first name, "*" → "_">.crt` and `.key`.
  - `scrub(text: str, secrets: dict) -> str`
  - `acmedns_cnames(settings, names: list[str]) -> list[tuple[str, str]]` — from `acme_dir/"acme-dns.json"` (`{name: {"fulldomain": ...}}`), `("_acme-challenge.<name without *.>", fulldomain)` for names present.
  - `read_status(settings) -> dict` — `{"state": "idle"}` when missing/bad.
  - `cert_info(path: Path) -> dict | None` — `{"names": [...], "issuer": str, "not_after": ISO str, "days_left": int}` via `cryptography.x509`; None if unreadable.

- [ ] **Step 1: Verify lego 4.9.1's real interface on the Pi before writing the builder**

Run on the Pi (read-only, does not install): `apt-get download lego && dpkg-deb -x lego_*.deb /tmp/lego && /tmp/lego/usr/bin/lego --help; /tmp/lego/usr/bin/lego dnshelp -c pdns; ... -c cloudflare; ... -c acme-dns; /tmp/lego/usr/bin/lego run --help`, then remove `/tmp/lego*`.
Record in the task report: global flags (`--path`, `--email`, `--domains`, `--server`, `--accept-tos`, `--eab`, `--kid`, `--hmac`, `--http`, `--http.webroot`, `--dns`), whether `--hmac` has an env var (`LEGO_EAB_HMAC`), the env var names for PowerDNS (`PDNS_API_URL`, `PDNS_API_KEY`, server name variable if any), Cloudflare (`CLOUDFLARE_DNS_API_TOKEN` / `CF_DNS_API_TOKEN`), acme-dns (`ACME_DNS_API_BASE`, `ACME_DNS_STORAGE_PATH`), and `renew --days`. Where this plan's names differ, use lego's and note it. If `--hmac` has no env var, pass `--hmac` on the command line (the process is root-only and short-lived) and say so in the report.

- [ ] **Step 2: Write the failing tests** in `pi/web/tests/test_acme.py`

```python
from console_web import acme

def test_names_normalised():
    assert acme.validate_names([" PI-Console02.Example.DK. ", ""], "http") == ["pi-console02.example.dk"]

def test_names_rejected():
    for bad in (["console"], ["10.0.0.1"], ["a..b.dk"], ["-a.dk"], ["x" * 64 + ".dk"], [f"h{i}.dk" for i in range(11)], []):
        with pytest.raises(ValueError):
            acme.validate_names(bad, "pdns")

def test_wildcard_only_with_dns():
    assert acme.validate_names(["*.example.dk"], "cloudflare") == ["*.example.dk"]
    with pytest.raises(ValueError, match="DNS"):
        acme.validate_names(["*.example.dk"], "http")

def test_config_requires_provider_fields():
    base = {"names": ["a.example.dk"], "email": "ops@example.dk", "ca": "letsencrypt", "method": "pdns"}
    with pytest.raises(ValueError):
        acme.validate_config(base)                       # no pdns_url
    cfg = acme.validate_config({**base, "pdns_url": "https://dns.example.dk:8081"})
    assert cfg["pdns_server"] == "localhost"
    with pytest.raises(ValueError):
        acme.validate_config({**base, "method": "http", "ca": "custom", "ca_url": "http://ca.example.dk"})
    with pytest.raises(ValueError):
        acme.validate_config({**base, "email": "not-an-email", "pdns_url": "https://d.dk"})

def test_secret_rejected_without_echo():
    for bad in ("a\nb", "x" * 10_000, "has space", "æøå"):
        with pytest.raises(ValueError) as e:
            acme.validate_secret(bad, "API key")
        assert bad not in str(e.value)

def test_fingerprint_changes_with_names_ca_method_email_only():
    cfg = {**acme.DEFAULTS, "names": ["a.example.dk"], "email": "o@example.dk"}
    fp = acme.fingerprint(cfg)
    assert acme.fingerprint({**cfg, "pdns_url": "https://x.dk"}) == fp
    for change in ({"names": ["b.example.dk"]}, {"ca": "staging"}, {"method": "pdns"}, {"email": "p@example.dk"}):
        assert acme.fingerprint({**cfg, **change}) != fp

def test_lego_command_pdns_keeps_secret_out_of_argv(settings):
    cfg = {**acme.DEFAULTS, "names": ["a.example.dk", "b.example.dk"], "email": "o@example.dk",
           "method": "pdns", "pdns_url": "https://dns.example.dk:8081"}
    argv, env = acme.lego_command(cfg, {"pdns_api_key": "S3cretKey"}, "run", settings)
    assert "S3cretKey" not in " ".join(argv)
    assert env["PDNS_API_KEY"] == "S3cretKey" and env["PDNS_API_URL"] == "https://dns.example.dk:8081"
    assert argv[-1] == "run" and "--accept-tos" in argv and argv.count("--domains") == 2
    assert argv[argv.index("--server") + 1] == acme.CA_URLS["letsencrypt"]
    assert argv[argv.index("--path") + 1] == str(settings.acme_dir)

def test_lego_command_http_and_renew(settings):
    cfg = {**acme.DEFAULTS, "names": ["a.example.dk"], "email": "o@example.dk"}
    argv, env = acme.lego_command(cfg, {}, "renew", settings)
    assert argv[argv.index("--http.webroot") + 1] == str(settings.acme_webroot)
    assert argv[-3:] == ["renew", "--days", "30"]

def test_scrub():
    assert acme.scrub("bad key S3cretKey\nmore", {"pdns_api_key": "S3cretKey"}) == "bad key ***\nmore"
    assert len(acme.scrub("x" * 2000, {})) == 500

def test_cert_paths_wildcard(settings):
    cfg = {**acme.DEFAULTS, "names": ["*.example.dk"]}
    crt, key = acme.cert_paths(cfg, settings)
    assert crt.name == "_.example.dk.crt" and key.name == "_.example.dk.key"

def test_acmedns_cnames(settings):
    settings.acme_dir.mkdir(parents=True)
    (settings.acme_dir / "acme-dns.json").write_text('{"a.example.dk": {"fulldomain": "abc.auth.example.org"}}')
    assert acme.acmedns_cnames(settings, ["a.example.dk", "b.example.dk"]) == \
        [("_acme-challenge.a.example.dk", "abc.auth.example.org")]

def test_load_config_and_status_defaults(settings):
    assert acme.load_config(settings) == acme.DEFAULTS
    assert acme.read_status(settings) == {"state": "idle"}
```

Also a `test_cert_info` that generates a self-signed cert with `cryptography` (SAN `a.example.dk`, 20 days) and asserts `names == ["a.example.dk"]` and `days_left in (19, 20)`.

- [ ] **Step 3: Run to verify they fail** — `.venv-web/Scripts/python -m pytest pi/web/tests/test_acme.py -q` → errors importing `acme`.
- [ ] **Step 4: Implement `config.py` properties and `acme.py`** per the Interfaces block. Email: `^[^@\s]{1,64}@[^@\s]{1,253}\.[^@\s]+$`. `lego_command` puts `--path`, `--email`, `--accept-tos`, `--server`, each `--domains`, EAB flags when `eab_kid` is set, method flags (`--http --http.webroot <webroot>` or `--dns pdns|cloudflare|acme-dns`), then `run` or `renew --days 30`. Env for `acmedns` includes `ACME_DNS_STORAGE_PATH=<acme_dir>/acme-dns.json`.
- [ ] **Step 5: Run the tests** → pass; full suite green.
- [ ] **Step 6: Commit** — `feat(web): ACME settings, lego command line and certificate info`

---

### Task 2: NTP servers end to end

**Files:**
- Create: `pi/web/console_web/ntp.py`
- Modify: `pi/web/helper/console-web-helper` (verb `ntp-apply`), `pi/web/console_web/routes_settings.py`, `pi/web/console_web/templates/settings.html`
- Test: `pi/web/tests/test_ntp.py`, `pi/web/tests/test_helper.py`, `pi/web/tests/test_settings.py`

**Interfaces:**
- Consumes: `Settings.ntp_dropin` (Task 1).
- Produces (ntp.py):
  - `validate_servers(lines: list[str]) -> list[str]` — blank lines dropped, hostnames lower-cased.
  - `dropin_text(servers: list[str]) -> str` — exactly `"# Written by console-web. Edit on the Settings page.\n[Time]\nNTP=" + " ".join(servers) + "\n"`.
  - `current_servers(settings) -> list[str]` — parsed from the drop-in's `NTP=` line; `[]` if absent.
  - `parse_timesync(text: str) -> dict` — from `timedatectl timesync-status`: `{"server": "155.4.55.243 (2.debian.pool.ntp.org)", "offset": "+880us", "stratum": "2"}`; missing fields omitted.
  - `status(run=subprocess.run) -> dict` — `{"synced": bool|None, **parse_timesync(...)}`, from `timedatectl show -p NTPSynchronized --value` and `timedatectl timesync-status` (5 s timeout each; errors give `{"synced": None}`).
- Produces (helper): `verb_ntp_apply({"servers": [...]}) -> {"servers": [...]}` — writes `settings.ntp_dropin` (0644) or removes it when empty, then `systemctl restart systemd-timesyncd`.
- Produces (route): `POST /settings/ntp` (form `servers`, one per line), audit `ntp_saved servers=<n>`; redirect `/settings?ok=Time+servers+saved.`

- [ ] **Step 1: Failing tests**

```python
def test_validate_servers():
    assert ntp.validate_servers([" NTP1.Example.DK ", "", "10.0.0.1", "2001:db8::1"]) == ["ntp1.example.dk", "10.0.0.1", "2001:db8::1"]
    for bad in (["a b"], ["x;rm"], [f"n{i}.dk" for i in range(6)], ["-x.dk"]):
        with pytest.raises(ValueError):
            ntp.validate_servers(bad)

def test_dropin_roundtrip(settings):
    settings.ntp_dropin.parent.mkdir(parents=True)
    settings.ntp_dropin.write_text(ntp.dropin_text(["a.dk", "10.0.0.1"]))
    assert ntp.current_servers(settings) == ["a.dk", "10.0.0.1"]

def test_parse_timesync():
    text = "       Server: 155.4.55.243 (2.debian.pool.ntp.org)\n      Stratum: 2\n       Offset: +880us\n"
    assert ntp.parse_timesync(text) == {"server": "155.4.55.243 (2.debian.pool.ntp.org)", "stratum": "2", "offset": "+880us"}
```

Helper tests: `ntp-apply` with two servers writes the exact drop-in and calls `["systemctl", "restart", "systemd-timesyncd"]`; with `[]` removes the file; with a bad server exits 2 and runs nothing (add to `test_bad_payload_changes_nothing`).
Settings test: posting `servers="a.example.dk\n10.0.0.1"` calls the helper with `{"servers": ["a.example.dk", "10.0.0.1"]}` and redirects 303; the GET page shows a "Time" card with the stored servers and "Synced".

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement** ntp.py, the verb (register in `VERBS`), the route, and a "Time" card on the Settings page (textarea "NTP servers (one per line, at most 5; empty = Debian pool)", then read-only rows Synced / Server / Offset from `ntp.status()`; "Synced: no" in the page's existing danger style).
- [ ] **Step 4: Run the tests** → pass; full suite green.
- [ ] **Step 5: Commit** — `feat(web): set NTP servers from the Settings page`

---

### Task 3: Helper verbs `acme-config` and `acme-request`, certificate markers

**Files:**
- Modify: `pi/web/helper/console-web-helper`
- Test: `pi/web/tests/test_helper.py`

**Interfaces:**
- Consumes: `acme.validate_config`, `acme.validate_secret`, `acme.load_config`, `acme.SECRET_KEYS`, Settings paths (Task 1).
- Produces:
  - `verb_acme_config({"config": {...}, "secrets": {key: str}, "clear": [key, ...]}) -> {"secrets_set": {...}}` — validates everything first (exit 2, nothing written on any error); writes `acme-secret.json` (0600, root) merging: non-empty secret replaces, `clear` removes, empty keeps; writes `acme.json` (0644) = validated config + `secrets_set` + the existing `issued_fingerprint`.
  - `verb_acme_request({"force": bool}) -> {"started": True}` — refuses with `HelperError("A certificate request is already running.")` when `systemctl is-active --quiet console-web-acme.service` succeeds, or `ValueError` when `acme.json` has no names; writes status `{"state": "running", "started": <iso>}`, writes `/var/lib/console-web/acme-request.json` (`{"force": bool}`, 0644, root), and runs `systemctl start --no-block console-web-acme.service`. (One unit for both the button and the timer; the request file tells them apart.)
  - `write_status(settings, **fields)` helper function (atomic, 0644) used here and in Task 4.
  - `cert-selfsigned` and `cert-install` also remove `cert.acme`; `net-confirm` skips self-signed regeneration when `cert.acme` **or** `cert.uploaded` exists.

- [ ] **Step 1: Failing tests** — `acme-config` with a pdns config and `{"pdns_api_key": "K1"}` writes both files with the modes above (POSIX only) and returns `{"secrets_set": {"pdns_api_key": True, "cloudflare_token": False, "eab_hmac": False}}`; a second call with `{"pdns_api_key": ""}` keeps `K1`; `clear: ["pdns_api_key"]` removes it; a bad secret (`"a\nb"`) exits 2, writes nothing, and stderr does not contain it. `acme-request` while `systemctl is-active` returns 0 → exit 1 with "already running", `systemctl start` never called; with no names → exit 2; normal → status file `running`, request file `{"force": false}`, `["systemctl", "start", "--no-block", "console-web-acme.service"]` called. `cert-selfsigned` removes `cert.acme`; `net-confirm` with `cert.acme` present does not call `openssl`.
- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the tests** → pass; full suite green.
- [ ] **Step 5: Commit** — `feat(helper): store ACME settings and start certificate requests`

---

### Task 4: Helper verb `acme-run` (issue, renew, install, roll back)

**Files:**
- Modify: `pi/web/helper/console-web-helper`
- Test: `pi/web/tests/test_helper.py` (new section, fake lego via `mock.patch` of the helper's lego runner)

**Interfaces:**
- Consumes: `acme.lego_command`, `acme.cert_paths`, `acme.fingerprint`, `acme.scrub`, `acme.acmedns_cnames`, `acme.load_config`, `write_status` (Task 3), `verb_web_restart`, `verb_cert_install`'s key/cert match check (factor it into `_cert_matches_key(cert: str, key: str) -> bool`).
- Produces:
  - `verb_acme_run({}) -> dict` — the unit's `ExecStart` is `console-web-helper acme-run` with stdin `{}`. It is a **request** run if `/var/lib/console-web/acme-request.json` exists (read `force`, then delete the file), else a **timer** run.
  - `_in_acme_unit() -> bool` — true only if `INVOCATION_ID` is set and `/proc/self/cgroup` contains `console-web-acme.service`. `acme-run` raises `ValueError("acme-run only runs inside console-web-acme.service")` otherwise.
  - `_run_lego(argv, env) -> subprocess.CompletedProcess` — `subprocess.run` with `env={"PATH": "/usr/bin:/bin", "HOME": "/root", **env}`, 600 s timeout, output captured and also printed to stdout for the journal **after** scrubbing.
  - `_served_cert_pem(port=443, timeout=30) -> str | None` — polls `ssl.get_server_certificate(("127.0.0.1", 443))` until it returns or 30 s pass.

Behaviour (a timer run with no `cert.acme` returns `{"skipped": True}` and touches nothing, not even the status file):
1. Load config + secrets. lego mode = `run` if `force`, or no `cert.acme`, or `fingerprint(cfg) != issued_fingerprint`; else `renew`.
2. Note the SHA-256 of the lego certificate file before (may not exist). Run lego.
3. Failure: if method is `acmedns` and `acmedns_cnames` returns entries for the names, status `action_required` with `cnames` list and message "Add these CNAME records, then press Request again."; otherwise status `failed` with `scrub(last non-empty output line)`; print an audit-style line `action=acme_failed ...`. Exit 1.
4. Success but the certificate file hash is unchanged (renew not due): status `ok`, `checked` time updated, message "Certificate is valid until <date>; nothing to renew." No install, no restart.
5. New certificate: check names equal `cfg["names"]` (SAN set) and `_cert_matches_key`; copy current `cert.pem`/`key.pem` to `.prev`; write new pair (same modes as `cert-install`); write `cert.acme`, remove `cert.uploaded`; set `issued_fingerprint`; call `verb_web_restart({})`; wait 5 s, then `_served_cert_pem()`; if it is not the new certificate → restore `.prev`, `verb_web_restart({})`, status `failed` "console-web did not start with the new certificate; the previous one was restored."; else status `ok` with "Certificate issued/renewed, valid until <date>."

- [ ] **Step 1: Failing tests** (each with `_in_acme_unit` patched True unless stated):
  - outside the unit → exit 2, lego not run;
  - first request (no `cert.acme`) → lego argv ends with `run`; new pair installed with `.prev` kept; `cert.acme` written; `issued_fingerprint` stored; `web-restart` called; status `ok`;
  - **timer, nothing due** (fake lego leaves the cert file unchanged) → `cert.pem` bytes unchanged, `systemd-run` (restart) **not** called, status `ok` with "nothing to renew";
  - timer run (no request file) when `cert.acme` absent → `{"skipped": True}`, lego not run, status file untouched;
  - request run deletes `acme-request.json` and honours `force: true` (lego `run` even when the fingerprint matches);
  - changed names with `cert.acme` present → lego `run`, not `renew`;
  - lego failure with secret in output → status `failed`, message contains `***` and not the secret; `cert.pem` unchanged;
  - acme-dns first run (fake lego fails and writes `acme-dns.json`) → status `action_required` with the CNAME;
  - names mismatch in the new cert → `failed`, nothing installed;
  - restart check fails (`_served_cert_pem` returns the old PEM) → `.prev` restored, second restart called, status `failed`.
- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the tests** → pass; full suite green.
- [ ] **Step 5: Commit** — `feat(helper): run lego, install the certificate and roll back on failure`

---

### Task 5: HTTP-01 challenge on port 80

**Files:**
- Modify: `pi/web/console_web/serve.py`
- Test: `pi/web/tests/test_serve.py`

**Interfaces:**
- Consumes: `Settings.acme_webroot`.
- Produces: `make_redirect_app(webroot: Path)` returning the ASGI app; `redirect_app` stays as today's behaviour for other paths. `make_configs` uses `make_redirect_app(settings.acme_webroot)`.

`GET` or `HEAD` `/.well-known/acme-challenge/<token>` with `token` matching `[A-Za-z0-9_-]{1,128}` (checked on the raw path, before any decoding) → 200 `text/plain` with the file `webroot/.well-known/acme-challenge/<token>` (≤ 4 KiB, regular file, not a symlink), any Host header; a missing file or any other token → 404. Every other path → today's 301/400.

- [ ] **Step 1: Failing tests** — served token returns 200 and the body; missing token 404; `../../etc/passwd`, `%2e%2e%2fx`, `a/b`, a 129-char token, and a symlink token all 404; `/` still 301 to https; a request with no Host header to the challenge path still 200.
- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** → pass; full suite green.
- [ ] **Step 5: Commit** — `feat(web): answer ACME HTTP-01 challenges on port 80`

---

### Task 6: ACME card on the Settings page, status polling, expiry on the Status page

**Files:**
- Modify: `pi/web/console_web/routes_settings.py`, `pi/web/console_web/templates/settings.html`, `pi/web/console_web/static/app.js`, `pi/web/console_web/status.py`, `pi/web/console_web/routes_status.py`
- Test: `pi/web/tests/test_settings.py`, `pi/web/tests/test_status.py`, `pi/web/tests/test_static_js.py` (if it checks app.js)

**Interfaces:**
- Consumes: `acme.load_config`, `acme.read_status`, `acme.cert_info`, `acme.validate_names` (Task 1); helper verbs `acme-config`, `acme-request` (Task 3).
- Produces:
  - `POST /settings/acme` — form fields `names` (textarea), `email`, `ca` (`letsencrypt|staging|custom`), `ca_url`, `eab_kid`, `eab_hmac`, `method`, `pdns_url`, `pdns_server`, `pdns_api_key`, `cloudflare_token`, `acmedns_url`, `clear` (checkboxes, values from `SECRET_KEYS`), `action` (`save|request`), `force` (checkbox). Calls `acme-config`; for `request` then `acme-request` with `{"force": bool}`. Audit `acme_settings_saved` (names, method, ca; `secrets_changed=<list of keys>`), `acme_requested force=...`. Redirect `/settings?ok=...#acme`. Errors re-render with the typed non-secret fields kept and secrets empty.
  - `GET /api/acme/status` (admin only) → `acme.read_status(settings)` plus `"cert": acme.cert_info(settings.cert_file)` and `"kind": "acme"|"uploaded"|"selfsigned"`.
  - Status JSON gains `"cert": {"kind": ..., "not_after": ..., "days_left": ...}`; app.js shows a "Certificate" row in the System card: "<kind>, valid until <date>", `warn` when kind is `acme` and `days_left < 14`, `bad` when `days_left < 0`.

The card (inside the existing Certificate card, as a third section "ACME (Let's Encrypt)"): fields as in the spec's table; method-specific fields shown only for the selected method (small JS, works without JS by showing all); a note under HTTP: "Let's Encrypt must reach this console server on port 80 from the internet under these names."; each secret shows "stored" or "not set" and a "Clear" checkbox; buttons **Save** and **Save and request certificate**, plus **Force new certificate**. Below: current certificate (kind, names, issuer, valid until) and the last result. While the state is `running`, app.js polls `/api/acme/status` every 3 s and updates the result line; on `action_required` it lists each CNAME as `<name> CNAME <target>`.

- [ ] **Step 1: Failing tests** — post `action=save` with a pdns config and key: helper called with `{"config": {...}, "secrets": {"pdns_api_key": "K1", "cloudflare_token": "", "eab_hmac": ""}, "clear": []}`, 303, audit line has no `K1`; `action=request` calls `acme-request` after `acme-config`; a helper `ValueError` message re-renders 400 with names kept and no secret in the HTML; the GET page shows "stored" when `secrets_set.pdns_api_key` is true; `/api/acme/status` as an Operator → 403, as Admin returns `state` and `kind`; status JSON `cert.days_left` from a test cert.
- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** → pass; full suite green.
- [ ] **Step 5: Commit** — `feat(web): ACME certificate settings and status on the web interface`

---

### Task 7: Units, installer, docs, deploy and live check

**Files:**
- Create: `pi/web/console-web-acme.service`, `pi/web/console-web-acme-renew.timer`
- Modify: `pi/setup.sh`, `pi/README.md`
- Test: `pi/web/tests/test_helper.py` (setup block tests, as existing ones run `sh` on setup snippets) or a new unit-file test

**Interfaces:**
- `console-web-acme.service`: `Type=oneshot`, `User=root`, `ExecStart=/usr/local/sbin/console-web-helper acme-run`, `StandardInputText={}`, `TimeoutStartSec=15min`, `PrivateTmp=yes`. The same unit serves the button and the timer (Task 4 tells them apart by the request file).
- Timer: `OnCalendar=daily`, `RandomizedDelaySec=12h`, `Persistent=true`, `Unit=console-web-acme.service`.
- setup.sh: add `lego` to the apt install line; `install -d -m 700 /etc/console-web/acme`; `install -d -m 755 /etc/console-web/acme-webroot` (and remove the old `/var/lib/console-web/acme-webroot`); install both units; `systemctl daemon-reload`; `systemctl enable --now console-web-acme-renew.timer`.
- README: a "Certificates (ACME)" and a "Time (NTP)" section: methods, what each DNS provider needs (PowerDNS API URL/key/server ID; Cloudflare token scope Zone→DNS→Edit; acme-dns CNAME step), HTTP needs port 80 from the internet, staging for tests, renewal timer and `journalctl -u console-web-acme`.

- [ ] **Step 1: Write the units and setup lines; test** that the setup block creates the folders with the modes (existing setup-block test style) and that the unit files contain the `ExecStart` and timer lines above.
- [ ] **Step 2: Full suite green; commit** — `feat(setup): install lego and the ACME renewal timer`
- [ ] **Step 3: Deploy** with the repo's deploy commands (tar to `console-setup`, then `setup.sh` via sudo). Expect `setup=0`.
- [ ] **Step 4: Live checks on the Pi (no real certificate without the user's DNS credentials):**
  - `systemctl list-timers console-web-acme-renew.timer` shows the next run; `systemctl start console-web-acme.service` with no `cert.acme` and no request file → skipped, status file unchanged.
  - `sudo -u consoleweb sudo -n console-web-helper acme-run <<< '{}'` → refused (exit 2).
  - Port 80: write a test token file in the webroot, `curl http://10.132.0.134/.well-known/acme-challenge/<token>` → body; remove it; `curl http://10.132.0.134/` → 301.
  - NTP: set servers to `0.debian.pool.ntp.org` and `1.debian.pool.ntp.org` on the page (or via the helper), `timedatectl timesync-status` shows one of them, Synced yes; then clear back to empty and confirm the drop-in is gone.
  - Settings page: ACME card renders; saving a staging config with a dummy PowerDNS URL and key, then Request, ends in `failed` with a readable error and no key in the status file or `journalctl -u console-web-acme`.
- [ ] **Step 5: Report** what was verified live and what needs the user's DNS credentials (a real staging then production issue with PowerDNS, Cloudflare or acme-dns).
