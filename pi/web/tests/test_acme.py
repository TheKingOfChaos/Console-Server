import datetime

import pytest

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


def test_dns_resolvers_normalised():
    assert acme.validate_resolvers([" 1.1.1.1 ", "", "dns.example.dk:5353", "1.1.1.1:53"]) == \
        ["1.1.1.1:53", "dns.example.dk:5353"]
    assert acme.validate_resolvers([]) == []
    for bad in (["1.1.1.1:0"], ["1.1.1.1:70000"], ["a b"], ["-x.dk"], ["1.1.1.1;rm"], ["::1"],
                ["1.1.1.1", "2.2.2.2", "3.3.3.3", "4.4.4.4"], ["1.1.1.1:"]):
        with pytest.raises(ValueError):
            acme.validate_resolvers(bad)


def test_config_keeps_dns_resolvers():
    base = {"names": ["a.example.dk"], "email": "ops@example.dk", "ca": "letsencrypt", "method": "pdns",
            "pdns_url": "https://dns.example.dk:8081"}
    assert acme.validate_config(base)["dns_resolvers"] == []
    assert acme.validate_config({**base, "dns_resolvers": ["9.9.9.9"]})["dns_resolvers"] == ["9.9.9.9:53"]
    with pytest.raises(ValueError, match="resolver"):
        acme.validate_config({**base, "dns_resolvers": ["bad;name"]})


def test_lego_command_dns_resolvers_only_for_dns_methods(settings):
    cfg = {**acme.DEFAULTS, "names": ["a.example.dk"], "email": "o@example.dk", "method": "pdns",
           "pdns_url": "https://dns.example.dk:8081", "dns_resolvers": ["1.1.1.1:53", "8.8.8.8:53"]}
    argv, _ = acme.lego_command(cfg, {"pdns_api_key": "K"}, "run", settings)
    assert [argv[i + 1] for i, a in enumerate(argv) if a == "--dns.resolvers"] == ["1.1.1.1:53", "8.8.8.8:53"]
    assert argv.index("--dns.resolvers") < argv.index("run")          # a global option, before the command
    argv, _ = acme.lego_command({**cfg, "method": "http"}, {}, "run", settings)
    assert "--dns.resolvers" not in argv
    argv, _ = acme.lego_command({**cfg, "dns_resolvers": []}, {"pdns_api_key": "K"}, "run", settings)
    assert "--dns.resolvers" not in argv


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
    assert env["PDNS_SERVER_NAME"] == "localhost"
    assert argv[-1] == "run" and "--accept-tos" in argv and argv.count("--domains") == 2
    assert argv[argv.index("--server") + 1] == acme.CA_URLS["letsencrypt"]
    assert argv[argv.index("--path") + 1] == str(settings.acme_dir)


def test_lego_command_http_and_renew(settings):
    cfg = {**acme.DEFAULTS, "names": ["a.example.dk"], "email": "o@example.dk"}
    argv, env = acme.lego_command(cfg, {}, "renew", settings)
    assert argv[argv.index("--http.webroot") + 1] == str(settings.acme_webroot)
    assert settings.acme_webroot == settings.etc_dir / "acme-webroot"
    assert argv[-4:] == ["renew", "--days", "30", "--no-random-sleep"]


def test_lego_command_eab_and_acmedns(settings):
    cfg = {**acme.DEFAULTS, "names": ["a.example.dk"], "email": "o@example.dk", "eab_kid": "kid1",
           "method": "acmedns", "acmedns_url": "https://auth.example.org"}
    argv, env = acme.lego_command(cfg, {"eab_hmac": "HM4C"}, "run", settings)
    assert "--eab" in argv and argv[argv.index("--kid") + 1] == "kid1"
    assert argv[argv.index("--hmac") + 1] == "HM4C"   # lego has no env var for the EAB MAC key
    assert argv[argv.index("--dns") + 1] == "acme-dns"
    assert env["ACME_DNS_API_BASE"] == "https://auth.example.org"
    assert env["ACME_DNS_STORAGE_PATH"] == str(settings.acme_dir / "acme-dns.json")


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


def test_cert_info(tmp_path):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "a.example.dk")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=20))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("a.example.dk")]), False)
            .sign(key, hashes.SHA256()))
    p = tmp_path / "c.crt"
    p.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    info = acme.cert_info(p)
    assert info["names"] == ["a.example.dk"] and info["days_left"] in (19, 20)
    assert acme.cert_info(tmp_path / "missing") is None


def test_email_required():
    base = {"names": ["a.example.dk"], "ca": "letsencrypt", "method": "http"}
    for bad in ("", "  "):
        with pytest.raises(ValueError):
            acme.validate_config({**base, "email": bad})


def test_eab_kid_only_for_custom_ca():
    base = {"names": ["a.example.dk"], "email": "o@example.dk", "method": "http", "eab_kid": "kid1"}
    assert acme.validate_config({**base, "ca": "letsencrypt"})["eab_kid"] == ""
    assert acme.validate_config({**base, "ca": "custom", "ca_url": "https://ca.example.dk/dir"})["eab_kid"] == "kid1"


def test_lego_command_eab_without_hmac_refused(settings):
    cfg = {**acme.DEFAULTS, "names": ["a.example.dk"], "email": "o@example.dk", "eab_kid": "kid1"}
    with pytest.raises(ValueError, match="EAB HMAC"):
        acme.lego_command(cfg, {}, "run", settings)
