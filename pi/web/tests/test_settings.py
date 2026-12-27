import logging
import time

import pytest
from fastapi.testclient import TestClient

from console_web import helper_client, netconfirm
from console_web.app import create_app
from console_web.users import Role

PW = "correct-horse-battery"
CP = "/org/freedesktop/NetworkManager/Checkpoint/7"
STATUS = {"method": "manual", "address": "10.0.0.5/24", "gateway": "10.0.0.1",
          "dns": ["10.0.0.1"], "mac": "aa:bb", "speed": 1000}


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    return TestClient(app, base_url="https://testserver")


def login(client, name):
    r = client.post("/login", data={"username": name, "password": PW}, follow_redirects=False)
    assert r.status_code == 303


@pytest.fixture
def admin(app, client):
    app.state.users.create("boss", PW, Role.ADMIN)
    login(client, "boss")
    return app.state.sessions.get(client.cookies.get("cw_session")).csrf


@pytest.fixture
def helper_calls(monkeypatch):
    calls = []

    def fake(verb, payload, settings):
        calls.append((verb, payload))
        if verb == "net-status":
            return dict(STATUS)
        if verb == "net-apply":
            return {"checkpoint": CP, "expires": int(time.time()) + 120}
        if verb in ("cert-selfsigned", "cert-install"):
            return {"restart_needed": True}
        if verb == "net-confirm":
            return {"restart_needed": False}
        return {}

    monkeypatch.setattr(helper_client, "run", fake)
    return calls


def post(client, url, csrf, **data):
    return client.post(url, data={"csrf": csrf, **data}, follow_redirects=False)


# ---- PendingChange ----

def test_token_single_use():
    pc = netconfirm.PendingChange()
    t = pc.start(CP, 120)
    assert pc.confirm("nope") is None
    assert pc.confirm(t) == CP
    assert pc.confirm(t) is None and pc.pending() is None


def test_token_expires(monkeypatch):
    pc = netconfirm.PendingChange()
    now = [1000.0]
    monkeypatch.setattr(netconfirm.time, "monotonic", lambda: now[0])
    t = pc.start(CP, 120, "https://x/")
    assert pc.pending()["target_url"] == "https://x/"
    now[0] += 121
    assert pc.confirm(t) is None and pc.pending() is None
    assert pc.start(CP, 60)  # an expired change no longer blocks a new one


def test_restore_after_failed_confirm(monkeypatch):
    pc = netconfirm.PendingChange()
    now = [10.0]
    monkeypatch.setattr(netconfirm.time, "monotonic", lambda: now[0])
    t = pc.start(CP, 100)
    assert pc.confirm(t) == CP and pc.pending() is None
    now[0] += 40
    assert pc.restore(CP) is True
    assert pc.pending()["remaining"] == 60  # same expiry moment, not a fresh window
    assert pc.confirm(t) == CP
    now[0] += 100
    assert pc.restore(CP) is False


def test_only_one_pending():
    pc = netconfirm.PendingChange()
    pc.start(CP, 120)
    with pytest.raises(netconfirm.PendingError):
        pc.start(CP, 120)


# ---- confirm route ----

def test_confirm_needs_no_login(app, client, helper_calls):
    t = app.state.pending.start(CP, 120)
    r = client.get(f"/net/confirm/{t}")
    assert r.status_code == 200 and "Network settings kept." in r.text and "/login" in r.text
    assert ("net-confirm", {"checkpoint": CP}) in helper_calls
    assert client.get(f"/net/confirm/{t}").status_code == 404


def test_wrong_token_404_and_not_logged(app, client, helper_calls, caplog):
    t = app.state.pending.start(CP, 120)
    with caplog.at_level(logging.DEBUG):
        bad = client.get("/net/confirm/WRONGTOKEN123")
        ok = client.get(f"/net/confirm/{t}")
    assert bad.status_code == 404 and "This confirm link is not valid any more." in bad.text
    assert ok.status_code == 200
    # the test client's own httpx logger echoes URLs; check the app's loggers only
    ours = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("console_web"))
    assert "WRONGTOKEN123" not in ours and t not in ours
    assert "net_confirm" in ours


def test_confirm_helper_failure_502_then_retry_works(app, client, monkeypatch, helper_calls):
    t = app.state.pending.start(CP, 120)
    real = helper_client.run

    def boom(verb, payload, settings):
        raise helper_client.HelperError("nm failed")

    monkeypatch.setattr(helper_client, "run", boom)
    r = client.get(f"/net/confirm/{t}")
    assert r.status_code == 502 and r.headers["cache-control"] == "no-store"
    monkeypatch.setattr(helper_client, "run", real)
    r = client.get(f"/net/confirm/{t}")
    assert r.status_code == 200 and "Network settings kept." in r.text


def _fail_confirm(app, client, monkeypatch, msg):
    def boom(verb, payload, settings):
        raise helper_client.HelperError(msg)
    monkeypatch.setattr(helper_client, "run", boom)
    t = app.state.pending.start(CP, 120)
    return client.get(f"/net/confirm/{t}")


def test_confirm_failure_still_pending_promises_rollback_and_retry(app, client, monkeypatch, helper_calls):
    r = _fail_confirm(app, client, monkeypatch, "helper could not run: OSError")
    assert r.status_code == 502 and "Open this link again to retry" in r.text
    assert "goes back to the old settings" in r.text


def test_confirm_failure_destroyed_not_saved_says_live_until_reboot(app, client, monkeypatch, helper_calls):
    r = _fail_confirm(app, client, monkeypatch, "state=live: the new settings are live but could not be saved")
    assert r.status_code == 502
    assert "stay active until the Pi restarts" in r.text and "Open this link again to save them" in r.text
    assert "go back to the old settings when the timer" not in r.text


def test_confirm_failure_checkpoint_gone_offers_no_retry(app, client, monkeypatch, helper_calls):
    r = _fail_confirm(app, client, monkeypatch, "state=gone: the checkpoint is gone, the old settings are active")
    assert r.status_code == 502 and "already rolled back" in r.text
    assert "Open this link again" not in r.text and app.state.pending.pending() is None


def test_confirm_cert_error_is_shown_but_settings_kept(app, client, monkeypatch, helper_calls, caplog):
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(helper_client, "run", lambda v, p, s: {"restart_needed": False, "cert_error": "x"})
    t = app.state.pending.start(CP, 120)
    r = client.get(f"/net/confirm/{t}")
    assert r.status_code == 200 and "Network settings kept." in r.text
    assert "certificate could not be renewed" in r.text
    audit_lines = [x.getMessage() for x in caplog.records if "action=net_confirm" in x.getMessage()]
    assert any("cert_error=True" in x for x in audit_lines)


def test_security_headers(app, client):
    t = app.state.pending.start(CP, 120)
    r = client.get(f"/net/confirm/{t}")
    assert r.headers["referrer-policy"] == "no-referrer" and r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["cache-control"] == "no-store"
    assert client.get("/login").headers["referrer-policy"] == "no-referrer"


# ---- network ----

def test_network_dhcp_link_uses_local_name(app, client, admin, helper_calls, settings):
    (settings.root / "etc").mkdir(exist_ok=True)
    (settings.root / "etc/hostname").write_text("pi-console02\n", encoding="utf-8")
    r = post(client, "/settings/network", admin, method="dhcp", rollback="120")
    assert r.status_code == 200
    assert "https://pi-console02.local/net/confirm/" in r.text
    assert "find the address in your DHCP server" in r.text
    verb, payload = [c for c in helper_calls if c[0] == "net-apply"][0]
    assert payload["method"] == "dhcp" and payload["rollback"] == 120


def test_pending_page_serves_remaining_seconds_and_no_store(client, admin, helper_calls):
    r = post(client, "/settings/network", admin, method="dhcp", rollback="90")
    assert r.headers["cache-control"] == "no-store" and r.headers["referrer-policy"] == "no-referrer"
    import re
    m = re.search(r'data-remaining="(\d+)"', r.text)
    assert m and 85 <= int(m.group(1)) <= 90
    assert "data-expires" not in r.text


def test_pending_page_progress_bar_is_measured_against_the_whole_window(client, admin, helper_calls,
                                                                       monkeypatch):
    """The bar's full width is the rollback window chosen, not the seconds left at page load:
    time spent applying the change already shows as used."""
    import re
    from console_web import netconfirm
    real = netconfirm.PendingChange.start

    def start_6s_ago(self, checkpoint, rollback_s, target_url="", started=None):
        return real(self, checkpoint, rollback_s, target_url, started=started - 6)
    monkeypatch.setattr(netconfirm.PendingChange, "start", start_6s_ago)
    r = post(client, "/settings/network", admin, method="dhcp", rollback="90")
    secs = int(re.search(r'data-remaining="(\d+)"', r.text).group(1))
    assert 80 <= secs <= 84
    assert 'data-total="90"' in r.text
    bar = re.search(r'<div class="progress cw-countdown[^>]*>', r.text, re.S).group(0)
    assert 'aria-valuemax="90"' in bar and f'aria-valuenow="{secs}"' in bar
    width = float(re.search(r'<div class="progress-bar" style="width: ([\d.]+)%">', r.text).group(1))
    assert abs(width - secs / 90 * 100) < 0.1
    assert f'{secs} s</div>' in r.text


def test_helper_reply_without_checkpoint_is_502(client, admin, monkeypatch, helper_calls):
    monkeypatch.setattr(helper_client, "run", lambda v, p, s: STATUS if v == "net-status" else {})
    r = post(client, "/settings/network", admin, method="dhcp", rollback="120")
    assert r.status_code == 502 and "unexpected reply from the helper" in r.text


def test_manual_note_says_cert_renewed_on_confirm(client, admin, helper_calls):
    r = post(client, "/settings/network", admin, method="manual", address="10.1.2.3/24", rollback="120")
    assert "When you confirm" in r.text and "restarts" in r.text
    assert "until the web service is restarted" not in r.text
    assert ("web-restart", {}) not in helper_calls


def test_network_manual_link_uses_new_address(app, client, admin, helper_calls):
    r = post(client, "/settings/network", admin, method="manual", address="10.1.2.3/24",
             gateway="10.1.2.1", dns=["10.1.2.1", "8.8.8.8"], rollback="90")
    assert r.status_code == 200 and "https://10.1.2.3/net/confirm/" in r.text
    payload = [c for c in helper_calls if c[0] == "net-apply"][0][1]
    assert payload == {"method": "manual", "address": "10.1.2.3/24", "gateway": "10.1.2.1",
                       "dns": ["10.1.2.1", "8.8.8.8"], "rollback": 90}


def test_second_apply_while_pending_is_409(client, admin, helper_calls):
    assert post(client, "/settings/network", admin, method="dhcp", rollback="120").status_code == 200
    r = post(client, "/settings/network", admin, method="dhcp", rollback="120")
    assert r.status_code == 409
    assert len([c for c in helper_calls if c[0] == "net-apply"]) == 1


def test_rollback_out_of_range_rejected(client, admin, helper_calls):
    for v in ("30", "900", "abc"):
        r = post(client, "/settings/network", admin, method="dhcp", rollback=v)
        assert r.status_code == 400
    assert not [c for c in helper_calls if c[0] == "net-apply"]


def test_manual_needs_valid_address(client, admin, helper_calls):
    r = post(client, "/settings/network", admin, method="manual", address="nonsense", rollback="120")
    assert r.status_code == 400
    assert not [c for c in helper_calls if c[0] == "net-apply"]


# ---- page, hostname, snmp, cert ----

def test_snmp_secrets_not_rendered(client, admin, helper_calls, settings):
    (settings.etc_dir / "snmp.json").write_text(
        '{"enabled": true, "v2c_enabled": true, "v3_enabled": true, "sys_name": "c", "location": "L",'
        ' "contact": "ops", "sources": ["10.0.0.0/24"], "v3_user": "mon", "community_set": true,'
        ' "v3_auth_set": true, "v3_priv_set": false}', encoding="utf-8")
    (settings.etc_dir / "snmp.secret").write_text(
        '{"community": "sekrit-community", "v3_auth_pass": "sekrit-auth"}', encoding="utf-8")
    r = client.get("/settings")
    assert r.status_code == 200
    assert "sekrit" not in r.text and "10.0.0.0/24" in r.text and "mon" in r.text
    assert "10.0.0.5/24" in r.text  # live network values


def test_snmp_post_sends_secrets_only_to_helper(client, admin, helper_calls, caplog):
    with caplog.at_level(logging.DEBUG):
        r = post(client, "/settings/snmp", admin, enabled="1", v2c_enabled="1", community="topsecret-comm",
                 sources="10.0.0.0/24\n192.168.0.1", v3_user="", v3_auth_pass="", v3_priv_pass="")
    assert r.status_code == 303
    payload = [c for c in helper_calls if c[0] == "snmp-apply"][0][1]
    assert payload["community"] == "topsecret-comm" and payload["sources"] == ["10.0.0.0/24", "192.168.0.1"]
    assert payload["enabled"] is True and payload["v3_enabled"] is False
    assert "topsecret-comm" not in caplog.text
    assert "topsecret-comm" not in client.get("/settings").text


def test_hostname_change(client, admin, helper_calls):
    r = post(client, "/settings/hostname", admin, hostname="Pi-Console03")
    assert r.status_code == 303
    assert ("set-hostname", {"hostname": "pi-console03"}) in helper_calls
    r = post(client, "/settings/hostname", admin, hostname="bad name")
    assert r.status_code == 400


RESTARTING = "The web service restarts now"


def test_cert_selfsigned_restarts_service(client, admin, helper_calls):
    r = post(client, "/settings/cert/selfsigned", admin)
    assert r.status_code == 200
    assert RESTARTING in r.text and 'http-equiv="refresh"' in r.text
    assert "sudo systemctl restart" not in r.text
    # scheduled after the response, and after the certificate was written
    verbs = [v for v, _ in helper_calls]
    assert ("web-restart", {}) in helper_calls and verbs.index("web-restart") > verbs.index("cert-selfsigned")


def test_cert_upload_limits_and_restart(client, admin, helper_calls):
    r = post(client, "/settings/cert/upload", admin, cert_pem="x" * (64 * 1024 + 1), key_pem="k")
    assert r.status_code == 400
    assert ("web-restart", {}) not in helper_calls
    r = post(client, "/settings/cert/upload", admin, cert_pem="CERT", key_pem="KEY")
    assert r.status_code == 200 and RESTARTING in r.text and "sudo systemctl restart" not in r.text
    assert ("cert-install", {"cert_pem": "CERT", "key_pem": "KEY"}) in helper_calls
    assert ("web-restart", {}) in helper_calls


def test_cert_failure_does_not_restart(client, admin, monkeypatch, helper_calls):
    def fake(verb, payload, settings):
        helper_calls.append((verb, payload))
        if verb == "net-status":
            return dict(STATUS)
        raise helper_client.HelperError("bad cert")
    monkeypatch.setattr(helper_client, "run", fake)
    r = post(client, "/settings/cert/upload", admin, cert_pem="CERT", key_pem="KEY")
    assert r.status_code == 400 and RESTARTING not in r.text
    assert "web-restart" not in [v for v, _ in helper_calls]


def test_restart_failure_does_not_break_page(client, admin, monkeypatch, helper_calls):
    real = helper_client.run

    def fake(verb, payload, settings):
        if verb == "web-restart":
            raise helper_client.HelperError("systemd-run failed")
        return real(verb, payload, settings)
    monkeypatch.setattr(helper_client, "run", fake)
    r = post(client, "/settings/cert/selfsigned", admin)
    assert r.status_code == 200


def test_confirm_with_new_cert_restarts_service(app, client, monkeypatch, helper_calls):
    real = helper_client.run
    monkeypatch.setattr(helper_client, "run", lambda v, p, s: {"restart_needed": True}
                        if v == "net-confirm" else real(v, p, s))
    t = app.state.pending.start(CP, 120)
    r = client.get(f"/net/confirm/{t}")
    assert r.status_code == 200 and "Network settings kept." in r.text
    assert RESTARTING in r.text and 'http-equiv="refresh"' in r.text
    assert ("web-restart", {}) in helper_calls


def test_confirm_without_new_cert_does_not_restart(app, client, helper_calls):
    t = app.state.pending.start(CP, 120)
    r = client.get(f"/net/confirm/{t}")
    assert r.status_code == 200 and RESTARTING not in r.text
    assert ("web-restart", {}) not in helper_calls


def test_operator_403_on_settings(app, client, helper_calls):
    app.state.users.create("olive", PW, Role.OPERATOR)
    login(client, "olive")
    csrf = app.state.sessions.get(client.cookies.get("cw_session")).csrf
    assert client.get("/settings").status_code == 403
    for url, data in (("/settings/hostname", {"hostname": "x"}), ("/settings/network", {"method": "dhcp"}),
                      ("/settings/snmp", {}), ("/settings/cert/selfsigned", {}),
                      ("/settings/cert/upload", {"cert_pem": "C", "key_pem": "K"})):
        assert post(client, url, csrf, **data).status_code == 403
    assert not helper_calls


def test_post_needs_csrf(client, admin, helper_calls):
    r = client.post("/settings/hostname", data={"hostname": "abc"}, follow_redirects=False)
    assert r.status_code == 403
    assert not helper_calls


# ---- LLDP ----

def test_lldp_form_shows_current_values(client, admin, helper_calls, settings):
    r = client.get("/settings")
    assert r.status_code == 200
    assert 'action="/settings/lldp"' in r.text
    assert 'id="lldp-enabled" checked' in r.text
    # one description: the SNMP field (empty = automatic), shown read-only in the LLDP section
    assert 'name="sys_descr" value=""' in r.text
    assert "TKOC Computer And Design console server" in r.text
    assert 'name="description"' not in r.text
    assert "Model: none detected" in r.text
    d = settings.root / "dev/rs232"
    d.mkdir(parents=True)
    for b in (1, 2, 3):
        (d / f"b{b}p01").write_text("", encoding="utf-8")
    r = client.get("/settings")
    assert "Model: CON0148 (3 boards)" in r.text
    assert "TKOC Computer And Design CON0148 console server" in r.text
    settings.lldp_json.write_text('{"enabled": false}', encoding="utf-8")
    settings.snmp_json.write_text('{"enabled": false, "sys_descr": "Rack 7 console"}', encoding="utf-8")
    r = client.get("/settings")
    assert 'id="lldp-enabled" checked' not in r.text
    assert r.text.count("Rack 7 console") == 2 and 'href="#snmp"' in r.text


def test_lldp_post_saves_audits_and_invalidates(app, client, admin, helper_calls, caplog):
    app.state.lldp.invalidate = lambda: helper_calls.append(("invalidate", None))
    with caplog.at_level(logging.INFO, logger="console_web.audit"):
        r = post(client, "/settings/lldp", admin, enabled="1")
    assert r.status_code == 303 and r.headers["location"].startswith("/settings?ok=")
    assert ("lldp-apply", {"enabled": True}) in helper_calls
    assert ("invalidate", None) in helper_calls
    assert "action=lldp_apply" in caplog.text and "enabled=True" in caplog.text
    r = post(client, "/settings/lldp", admin)
    assert ("lldp-apply", {"enabled": False}) in helper_calls


def test_lldp_post_helper_failure(client, admin, monkeypatch, helper_calls, caplog):
    def fake(verb, payload, settings):
        if verb == "net-status":
            return dict(STATUS)
        raise helper_client.HelperError("command failed: systemctl restart")
    monkeypatch.setattr(helper_client, "run", fake)
    with caplog.at_level(logging.INFO, logger="console_web.audit"):
        r = post(client, "/settings/lldp", admin, enabled="1")
    assert r.status_code == 502 and "command failed" in r.text
    assert "action=lldp_apply_failed" in caplog.text


def test_snmp_post_sends_device_description(client, admin, helper_calls):
    r = post(client, "/settings/snmp", admin, sys_descr=" Rack 7 console ")
    assert r.status_code == 303
    payload = [c for c in helper_calls if c[0] == "snmp-apply"][0][1]
    assert payload["sys_descr"] == "Rack 7 console"


def test_snmp_bad_device_description_is_shown_back(client, admin, monkeypatch, helper_calls):
    def fake(verb, payload, settings):
        if verb == "net-status":
            return dict(STATUS)
        raise helper_client.HelperError('Text: up to 64 printable ASCII characters, without " \\ ; { }')
    monkeypatch.setattr(helper_client, "run", fake)
    r = post(client, "/settings/snmp", admin, sys_descr="bad;text")
    assert r.status_code == 400 and 'value="bad;text"' in r.text


def test_lldp_operator_403(app, client, helper_calls):
    app.state.users.create("olive", PW, Role.OPERATOR)
    login(client, "olive")
    csrf = app.state.sessions.get(client.cookies.get("cw_session")).csrf
    assert post(client, "/settings/lldp", csrf, enabled="1").status_code == 403
    assert not helper_calls


def test_lldp_post_needs_csrf(client, admin, helper_calls):
    r = client.post("/settings/lldp", data={"enabled": "1"}, follow_redirects=False)
    assert r.status_code == 403
    assert not helper_calls


def test_network_form_keeps_three_dns_fields(client, admin, helper_calls):
    import re
    page = client.get("/settings").text
    form = re.search(r'<form method="post" action="/settings/network".*?</form>', page, re.S).group(0)
    assert form.count('name="dns"') == 3 and form.count('name="method"') == 2
    assert f'name="csrf" value="{admin}"' in form


LLDP_NOTE = "SNMP settings are applied, but LLDP could not be updated"


def test_snmp_post_lldp_warning_is_saved_audited_and_noted(app, client, admin, monkeypatch, caplog):
    calls = []

    def fake(verb, payload, settings):
        calls.append(verb)
        if verb == "net-status":
            return dict(STATUS)
        return {"enabled": True, "lldp_warning": "lldpd restart failed"}
    monkeypatch.setattr(helper_client, "run", fake)
    with caplog.at_level(logging.INFO, logger="console_web.audit"):
        r = post(client, "/settings/snmp", admin, enabled="1", v2c_enabled="1", community="topsecret-comm",
                 sources="10.0.0.0/24")
    assert r.status_code == 303
    assert "action=snmp_changed" in caplog.text and "snmp_change_failed" not in caplog.text
    assert "lldp_warning=" in caplog.text and "topsecret-comm" not in caplog.text
    page = client.get(r.headers["location"])
    assert page.status_code == 200
    assert "SNMP settings saved." in page.text and LLDP_NOTE in page.text
    assert 'alert-warning' in page.text


def test_snmp_post_without_lldp_warning_has_no_note(client, admin, helper_calls, caplog):
    with caplog.at_level(logging.INFO, logger="console_web.audit"):
        r = post(client, "/settings/snmp", admin, enabled="1", v2c_enabled="1", community="c-comm1",
                 sources="10.0.0.0/24")
    assert r.status_code == 303 and "lldp" not in r.headers["location"]
    assert "lldp_warning" not in caplog.text
    assert LLDP_NOTE not in client.get(r.headers["location"]).text


def test_lldp_note_query_shows_only_fixed_text(client, admin, helper_calls):
    r = client.get("/settings?lldp=<script>alert(1)</script>")
    assert LLDP_NOTE not in r.text and "<script>alert(1)" not in r.text


# ---- NTP ----

def test_ntp_card_shows_servers_and_status(client, admin, helper_calls, settings, monkeypatch):
    from console_web import ntp
    settings.ntp_dropin.parent.mkdir(parents=True)
    settings.ntp_dropin.write_text(ntp.dropin_text(["a.example.dk", "10.0.0.1"]))
    monkeypatch.setattr(ntp, "status", lambda *a, **k: {"synced": True, "server": "10.0.0.1", "offset": "+1ms"})
    r = client.get("/settings")
    assert 'action="/settings/ntp"' in r.text
    assert "Time" in r.text and "a.example.dk\n10.0.0.1" in r.text
    assert "Synced" in r.text and "+1ms" in r.text


def test_ntp_card_unsynced_and_unknown(client, admin, helper_calls, monkeypatch):
    from console_web import ntp
    monkeypatch.setattr(ntp, "status", lambda *a, **k: {"synced": False})
    assert "text-danger" in client.get("/settings").text.split('action="/settings/ntp"')[1]
    monkeypatch.setattr(ntp, "status", lambda *a, **k: {"synced": None})
    assert client.get("/settings").status_code == 200


def test_ntp_post_saves_and_audits(client, admin, helper_calls, caplog):
    with caplog.at_level(logging.INFO):
        r = post(client, "/settings/ntp", admin, servers="a.example.dk\n10.0.0.1")
    assert r.status_code == 303 and r.headers["location"] == "/settings?ok=Time+servers+saved."
    assert ("ntp-apply", {"servers": ["a.example.dk", "10.0.0.1"]}) in helper_calls
    assert "action=ntp_saved" in caplog.text and "servers=2" in caplog.text


def test_ntp_post_invalid(client, admin, helper_calls):
    r = post(client, "/settings/ntp", admin, servers="bad;name")
    assert r.status_code == 400 and "bad;name" in r.text
    assert not any(v == "ntp-apply" for v, _ in helper_calls)


# ---- ACME ----

ACME_FORM = {"names": " PI.Example.DK. \n\nb.example.dk\n", "email": "o@example.dk", "ca": "letsencrypt",
             "method": "pdns", "pdns_url": "https://dns.example.dk:8081", "pdns_server": "localhost",
             "pdns_api_key": "K1-top-secret"}


def acme_calls(calls):
    return [c for c in calls if c[0].startswith("acme-")]


def test_acme_save_sends_config_and_secret_to_helper_only(client, admin, helper_calls, caplog):
    caplog.set_level(logging.INFO)
    r = post(client, "/settings/acme", admin, action="save", **ACME_FORM)
    assert r.status_code == 303 and r.headers["location"].endswith("#acme")
    assert r.headers["location"].startswith("/settings?ok=")
    assert acme_calls(helper_calls) == [("acme-config", {
        "config": {"names": ["PI.Example.DK.", "b.example.dk"], "email": "o@example.dk", "ca": "letsencrypt",
                   "ca_url": "", "eab_kid": "", "method": "pdns", "pdns_url": "https://dns.example.dk:8081",
                   "pdns_server": "localhost", "acmedns_url": "", "dns_resolvers": []},
        "secrets": {"pdns_api_key": "K1-top-secret", "cloudflare_token": "", "eab_hmac": ""}, "clear": []})]
    assert "acme_settings_saved" in caplog.text and "K1-top-secret" not in caplog.text


def test_acme_request_runs_config_then_request(client, admin, helper_calls, caplog):
    caplog.set_level(logging.INFO)
    r = post(client, "/settings/acme", admin, action="request", force="on", clear=["eab_hmac"], **ACME_FORM)
    assert r.status_code == 303
    calls = acme_calls(helper_calls)
    assert [c[0] for c in calls] == ["acme-config", "acme-request"]
    assert calls[0][1]["clear"] == ["eab_hmac"]
    assert calls[1][1] == {"force": True}
    assert "acme_requested" in caplog.text and "K1-top-secret" not in caplog.text


def test_acme_save_does_not_request(client, admin, helper_calls):
    post(client, "/settings/acme", admin, action="save", **ACME_FORM)
    assert [c[0] for c in acme_calls(helper_calls)] == ["acme-config"]


def test_acme_validation_error_rerenders_400_keeping_names_without_secret(client, admin, monkeypatch, helper_calls):
    def fake(verb, payload, settings):
        if verb == "acme-config":
            raise helper_client.HelperError("'bad_name' is not a valid fully qualified host name.", returncode=2)
        return {}
    monkeypatch.setattr(helper_client, "run", fake)
    r = post(client, "/settings/acme", admin, action="save", **{**ACME_FORM, "names": "bad_name\nb.example.dk"})
    assert r.status_code == 400
    assert "not a valid fully qualified host name" in r.text
    assert "bad_name" in r.text and "b.example.dk" in r.text
    assert "K1-top-secret" not in r.text


def test_acme_already_running_error(client, admin, monkeypatch, helper_calls):
    def fake(verb, payload, settings):
        if verb == "acme-request":
            raise helper_client.HelperError("A certificate request is already running.", returncode=2)
        return {}
    monkeypatch.setattr(helper_client, "run", fake)
    r = post(client, "/settings/acme", admin, action="request", **ACME_FORM)
    assert r.status_code == 400 and "already running" in r.text


def test_acme_save_splits_dns_resolvers(client, admin, helper_calls):
    r = post(client, "/settings/acme", admin, action="save", **ACME_FORM, dns_resolvers=" 1.1.1.1, 8.8.8.8:53\n")
    assert r.status_code == 303
    assert acme_calls(helper_calls)[0][1]["config"]["dns_resolvers"] == ["1.1.1.1", "8.8.8.8:53"]


def test_acme_form_shows_dns_resolvers(client, admin, helper_calls, settings):
    settings.acme_json.write_text(
        '{"names": ["a.example.dk"], "email": "o@example.dk", "method": "pdns", '
        '"dns_resolvers": ["1.1.1.1:53", "8.8.8.8:53"]}', encoding="utf-8")
    t = client.get("/settings").text
    assert 'name="dns_resolvers" value="1.1.1.1:53 8.8.8.8:53"' in t


def test_acme_form_shows_stored_flags_and_status(client, admin, helper_calls, settings):
    settings.acme_json.write_text(
        '{"names": ["a.example.dk"], "email": "o@example.dk", "method": "pdns", '
        '"secrets_set": {"pdns_api_key": true}}', encoding="utf-8")
    settings.acme_status.write_text(
        '{"state": "action_required", "message": "Create these records.", '
        '"cnames": [{"name": "_acme-challenge.a.example.dk", "target": "abc.auth.example.org"}]}',
        encoding="utf-8")
    t = client.get("/settings").text
    assert "a.example.dk" in t and "PowerDNS API key: stored" in t
    assert "Cloudflare token: not set" in t
    assert 'data-acme-state="action_required"' in t
    assert "_acme-challenge.a.example.dk CNAME abc.auth.example.org" in t
    assert '<span id="acme-state">Action needed</span>' in t


def test_acme_card_shows_result_time_and_state_words(client, admin, helper_calls, settings):
    settings.acme_status.write_text(
        '{"state": "ok", "finished": "2026-12-15T10:01:02+00:00", "checked": "2026-12-16T03:04:05+00:00", '
        '"message": "fine"}', encoding="utf-8")
    t = client.get("/settings").text
    assert '<span id="acme-state">OK</span>' in t and "(2026-12-16 03:04 UTC)" in t
    settings.acme_status.write_text('{"state": "failed", "finished": "2026-12-15T10:01:02+00:00"}', encoding="utf-8")
    t = client.get("/settings").text
    assert '<span id="acme-state">Failed</span>' in t and "(2026-12-15 10:01 UTC)" in t
    settings.acme_status.unlink()
    assert '<span id="acme-state">No request yet</span>' in client.get("/settings").text


def test_acme_operator_403(app, client, helper_calls):
    app.state.users.create("olive", PW, Role.OPERATOR)
    login(client, "olive")
    csrf = app.state.sessions.get(client.cookies.get("cw_session")).csrf
    assert post(client, "/settings/acme", csrf, action="save", **ACME_FORM).status_code == 403
    assert client.get("/api/acme/status").status_code == 403
    assert not helper_calls


def test_acme_status_api_admin(client, admin, settings):
    settings.acme_status.write_text('{"state": "running"}', encoding="utf-8")
    d = client.get("/api/acme/status").json()
    assert d["state"] == "running" and d["kind"] == "selfsigned" and d["cert"] is None
    settings.acme_marker.write_text("", encoding="utf-8")
    assert client.get("/api/acme/status").json()["kind"] == "acme"
    (settings.etc_dir / "cert.uploaded").write_text("", encoding="utf-8")
    settings.acme_marker.unlink()
    assert client.get("/api/acme/status").json()["kind"] == "uploaded"


def test_acme_helper_failure_is_502_and_keeps_names(client, admin, monkeypatch, helper_calls):
    def fake(verb, payload, settings):
        if verb == "acme-config":
            raise helper_client.HelperError("lego exploded", returncode=1)
        return {}
    monkeypatch.setattr(helper_client, "run", fake)
    r = post(client, "/settings/acme", admin, action="save", **ACME_FORM)
    assert r.status_code == 502 and "lego exploded" in r.text and "PI.Example.DK." in r.text
    assert "K1-top-secret" not in r.text


def test_acme_unrunnable_helper_is_502(client, admin, monkeypatch, helper_calls):
    def fake(verb, payload, settings):
        if verb == "acme-config":
            raise helper_client.HelperError("helper could not run: OSError")
        return {}
    monkeypatch.setattr(helper_client, "run", fake)
    assert post(client, "/settings/acme", admin, action="save", **ACME_FORM).status_code == 502
