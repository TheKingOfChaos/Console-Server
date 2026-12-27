"""The role with the real ansible-playbook, on this machine: setup.sh and the system commands are fakes, the settings go
through the real console-web-admin code and root helper. Needs ansible-core and the packages of pi/web.

    python3 -m pytest ansible/tests
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ANSIBLE = Path(__file__).resolve().parents[1]
WEB = ANSIBLE.parent / "pi" / "web"
PLAYBOOK = os.environ.get("ANSIBLE_PLAYBOOK") or shutil.which("ansible-playbook")
pytestmark = pytest.mark.skipif(not PLAYBOOK, reason="ansible-playbook is not installed")
PW, COMMUNITY = "correct-horse-1", "first-comm1"
KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIIGOVbGCYwPCd+wR0LR7wx4C6DNZ9y3OBNAVpiPYDuvN kim@pc"


def script(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


class Pi:
    def __init__(self, tmp):
        self.tmp, self.root, self.opt = tmp, tmp / "root", tmp / "opt"
        for d in ("etc/console-web", "var/lib/console-web"):
            (self.root / d).mkdir(parents=True)
        self.opt.mkdir()
        (self.root / "etc/hostname").write_text("old\n")
        (tmp / "config.txt").write_text("a\n")
        fake = tmp / "bin"
        script(fake / "sudo", f'#!/bin/sh\nshift 2\nPYTHONPATH="{WEB}" exec "{sys.executable}" "{WEB}/helper/console-web-helper" "$@"\n')
        for name in ("systemctl", "systemd-run", "nmcli"):
            script(fake / name, "#!/bin/sh\nexit 0\n")
        script(fake / "hostnamectl", f'#!/bin/sh\necho "$2" > "{self.root}/etc/hostname"\n')
        self.admin = tmp / "console-web-admin"
        script(self.admin, f'#!/bin/sh\ncd "{WEB}"\nPATH="{fake}:$PATH" CONSOLE_WEB_ROOT="{self.root}" exec "{sys.executable}" -m console_web.cli "$@"\n')
        # a repository with a setup.sh that only notes how it was called
        self.repo = tmp / "repo"
        script(self.repo / "pi/setup.sh", f"""#!/bin/sh
set -eu
rm -f "{self.opt}/source-id"
echo "$@" >> "{tmp}/setup.log"
[ -f "$(dirname "$0")/../power-16/tools/pwr.py" ]
[ ! -e "{tmp}/break" ] || {{ echo "apt is broken" >&2; exit 1; }}
case " $* " in *" --no-admin "*) ;; *) echo "First login: user admin"; echo "FIRST-ADMIN-PASSWORD: $("{self.admin}" create-admin admin)" ;; esac
echo b >> "{tmp}/config.txt"
cp "$(dirname "$0")/source-id" "{self.opt}/source-id"
""")
        (self.repo / "power-16/tools").mkdir(parents=True)
        (self.repo / "power-16/tools/pwr.py").write_text("1\n")
        self.git("init", "-q")
        self.commit()

    def git(self, *a):
        subprocess.run(["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@example.com", *a], check=True,
                       capture_output=True)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "x")

    def setups(self):
        f = self.tmp / "setup.log"
        return f.read_text().splitlines() if f.exists() else []

    def play(self, variables, *args, book="site.yml", vault=None):
        """(return code, number of changed tasks, all output)"""
        inv = self.tmp / "inv"
        (inv / "host_vars").mkdir(parents=True, exist_ok=True)
        (inv / "inventory.yml").write_text(yaml.safe_dump({"console_servers": {"hosts": {"con-1": {
            "ansible_connection": "local", "ansible_python_interpreter": sys.executable}}}}))
        group = inv / "group_vars"
        group.mkdir(exist_ok=True)
        (group / "console_servers.yml").write_text(variables if isinstance(variables, str) else yaml.safe_dump(variables))
        extra = {"ansible_become": False, "console_server_repo": str(self.repo), "console_server_opt": str(self.opt),
                 "console_server_admin_command": str(self.admin), "console_server_apt_update": False,
                 "console_server_boot_config": str(self.tmp / "config.txt")}
        env = {**os.environ, "ANSIBLE_CONFIG": str(ANSIBLE / "ansible.cfg"), "ANSIBLE_HOME": str(self.tmp / "ah"),
               "ANSIBLE_NOCOLOR": "1", "ANSIBLE_INJECT_INVOCATION": "1", "ANSIBLE_LOCAL_TEMP": str(self.tmp / "lt"), "LC_ALL": "C.UTF-8"}
        r = subprocess.run([PLAYBOOK, "-i", inv / "inventory.yml", "-e", json.dumps(extra), *args, ANSIBLE / book],
                           env=env, capture_output=True, text=True, timeout=100)
        out = r.stdout + r.stderr
        changed = [int(line.split("changed=")[1].split()[0]) for line in out.splitlines() if "changed=" in line and "ok=" in line]
        return r.returncode, changed[0] if changed else None, out

    def users(self):
        out = subprocess.run([self.admin, "export"], check=True, capture_output=True, text=True).stdout
        return {u["name"]: u for u in json.loads(out)["users"]}


@pytest.fixture
def pi(tmp_path):
    return Pi(tmp_path)


def wanted():
    return {
        "console_server_hostname": "con-1",
        "console_server_ports": {"serial1": {"label": "Core switch", "baud": 115200}},
        "console_server_users": [{"name": "admin", "role": "admin", "password": PW}],
        "console_server_extra_users": [{"name": "kim", "role": "operator", "ssh_keys": [KEY]}],
        "console_server_snmp": {"enabled": True, "v2c_enabled": True, "community": COMMUNITY, "sources": ["192.0.2.0/24"]},
        "console_server_ntp": ["192.0.2.1"],
        "console_server_lldp": {"enabled": False},
    }


def test_check_install_and_second_run(pi):
    code, changed, out = pi.play(wanted(), "--check")
    assert code == 0 and changed == 1 and "would be installed" in out and pi.setups() == [], out

    code, changed, out = pi.play(wanted(), "-vvv")
    assert code == 0 and changed, out
    assert pi.setups() == ["--no-admin"]                    # the list has its own Admin
    assert "user kim: create as operator" in out and "Reboot the Pi" in out
    assert PW not in out and COMMUNITY not in out           # also with -vvv
    assert set(pi.users()) == {"admin", "kim"} and pi.users()["kim"]["ssh_keys"] == [KEY]

    code, changed, out = pi.play(wanted())
    assert code == 0 and changed == 0 and pi.setups() == ["--no-admin"], out

    v = wanted()
    v["console_server_extra_users"][0]["role"] = "viewer"
    code, changed, out = pi.play(v, "--check")
    assert code == 0 and changed == 1 and "role operator -> viewer" in out and pi.users()["kim"]["role"] == "operator", out


def test_a_new_version_is_installed_and_other_commits_are_not(pi):
    pi.play(wanted())
    (pi.repo / "README.md").write_text("x")
    pi.commit()
    assert pi.play(wanted())[1] == 0
    (pi.repo / "pi/new").write_text("x")
    pi.commit()
    assert pi.play(wanted(), "-t", "settings")[1] == 0      # settings only
    assert len(pi.setups()) == 1
    assert pi.play(wanted())[1] > 0 and len(pi.setups()) == 2


def test_first_password_is_shown_when_no_admin_is_listed(pi):
    code, _, out = pi.play({"console_server_ntp": []})
    assert code == 0 and pi.setups() == [""] and "FIRST-ADMIN-PASSWORD: " in out, out


def test_setup_fails(pi):
    (pi.tmp / "break").write_text("")
    code, _, out = pi.play(wanted())
    assert code == 2 and "apt is broken" in out and pi.users() == {}, out
    assert not (pi.opt / "source-id").exists()
    (pi.tmp / "break").unlink()
    assert pi.play(wanted())[0] == 0 and len(pi.setups()) == 2


def test_a_mistake_is_explained_without_passwords(pi):
    v = wanted()
    v["console_server_ports"]["serial1"]["baud"] = 9601
    code, _, out = pi.play(v, "-vvv")
    assert code == 2 and "Baud rate must be one of" in out and PW not in out and COMMUNITY not in out, out
    assert pi.users() == {}


def test_missing_variable(pi):
    v = wanted()
    v["console_server_users"][0]["password"] = "{{ vault_not_there }}"
    code, _, out = pi.play(v, "-t", "settings")
    assert code == 2 and "vault_not_there" in out and COMMUNITY not in out, out


def test_password_encrypted_with_vault(pi):
    pw = pi.tmp / "vaultpw"
    pw.write_text("v\n")
    enc = subprocess.run([Path(PLAYBOOK).with_name("ansible-vault"), "encrypt_string", "--vault-password-file", pw, PW],
                         check=True, capture_output=True, text=True).stdout
    text = ("console_server_users:\n  - name: admin\n    role: admin\n    password: " + enc.strip().replace("\n", "\n    ") + "\n")
    code, _, out = pi.play(text, "--vault-password-file", str(pw))
    assert code == 0 and PW not in out, out
    check = ("import os, sys; from console_web.users import UserStore; from console_web.config import get_settings; "
             f"sys.exit(not UserStore(get_settings().users_db).verify('admin', '{PW}'))")
    assert subprocess.run([sys.executable, "-c", check], cwd=WEB, env={**os.environ, "CONSOLE_WEB_ROOT": str(pi.root)}).returncode == 0


def test_export_gives_the_same_settings_back(pi):
    pi.play(wanted())
    code, _, out = pi.play({}, book="export.yml")
    f = pi.tmp / "inv/host_vars/con-1.yml"
    assert code == 0, out
    data = yaml.safe_load(f.read_text())
    assert data["console_server_ports"] == wanted()["console_server_ports"]
    assert PW not in f.read_text() and COMMUNITY not in f.read_text()
    code, changed, out = pi.play({})                        # with that file: nothing to change
    assert code == 0 and changed == 0, out
    f.write_text("---\nmine: 1\n")
    pi.play({}, book="export.yml")
    assert "mine" in f.read_text()                          # never overwritten


def test_example_files_are_valid(pi):
    for f in (ANSIBLE / "example").rglob("*.yml"):
        assert yaml.safe_load(f.read_text())
