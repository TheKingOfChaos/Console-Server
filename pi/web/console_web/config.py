import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    root: Path = Path("/")
    helper: Path = Path("/usr/local/sbin/console-web-helper")
    hk_status: Path = Path("/usr/local/bin/hk-status")
    power_switch: Path = Path("/usr/local/bin/power-switch")

    @property
    def data_dir(self) -> Path:
        return self.root / "var/lib/console-web"

    @property
    def etc_dir(self) -> Path:
        return self.root / "etc/console-web"

    @property
    def users_db(self) -> Path:
        return self.data_dir / "users.db"

    @property
    def power_json(self) -> Path:
        return self.data_dir / "power.json"

    @property
    def ldap_json(self) -> Path:
        return self.etc_dir / "ldap.json"

    @property
    def ldap_secret(self) -> Path:
        return self.etc_dir / "ldap.secret"

    @property
    def ports_json(self) -> Path:
        return self.etc_dir / "ports.json"

    @property
    def conserver_log_dir(self) -> Path:
        return self.root / "var/log/conserver"

    @property
    def snmp_secret(self) -> Path:
        return self.etc_dir / "snmp.secret"

    @property
    def snmp_json(self) -> Path:
        return self.etc_dir / "snmp.json"

    @property
    def snmp_conf(self) -> Path:
        return self.root / "etc/snmp/snmpd.conf"

    @property
    def snmp_dropin(self) -> Path:
        return self.root / "etc/snmp/snmpd.conf.d/console-web.conf"

    @property
    def snmp_usm_state(self) -> Path:
        return self.root / "var/lib/snmp/snmpd.conf"

    @property
    def rs232_dir(self) -> Path:
        return self.root / "dev/rs232"

    @property
    def lldp_json(self) -> Path:
        return self.etc_dir / "lldp.json"

    @property
    def lldp_default(self) -> Path:
        return self.root / "etc/default/lldpd"

    @property
    def lldp_conf(self) -> Path:
        return self.root / "etc/lldpd.d/console-web.conf"

    @property
    def ldap_ca(self) -> Path:
        return self.etc_dir / "ldap-ca.pem"

    @property
    def cert_file(self) -> Path:
        return self.etc_dir / "cert.pem"

    @property
    def key_file(self) -> Path:
        return self.etc_dir / "key.pem"

    @property
    def ssh_host_key(self) -> Path:
        return self.etc_dir / "ssh_host_ed25519_key"

    @property
    def acme_json(self) -> Path:
        return self.etc_dir / "acme.json"

    @property
    def acme_secret(self) -> Path:
        return self.etc_dir / "acme-secret.json"

    @property
    def acme_dir(self) -> Path:
        return self.etc_dir / "acme"

    @property
    def acme_marker(self) -> Path:
        return self.etc_dir / "cert.acme"

    @property
    def acme_webroot(self) -> Path:
        return self.etc_dir / "acme-webroot"

    @property
    def acme_request(self) -> Path:
        return self.data_dir / "acme-request.json"

    @property
    def acme_status(self) -> Path:
        return self.data_dir / "acme-status.json"

    @property
    def ntp_dropin(self) -> Path:
        return self.root / "etc/systemd/timesyncd.conf.d/console-web.conf"


def get_settings() -> Settings:
    return Settings(root=Path(os.environ.get("CONSOLE_WEB_ROOT", "/")))
