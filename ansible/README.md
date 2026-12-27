# Ansible

Installs and sets up console servers. The guide is [docs/pi-ansible.md](../docs/pi-ansible.md).

| Here | What it is |
|---|---|
| `site.yml` | install, update and set up |
| `export.yml` | read the settings of a console server into a file |
| `example/` | files to copy and change |
| `roles/console_server/` | the role |
| `tests/` | tests with a simulated Pi: `python3 -m pytest ansible/tests` |

Your own `inventory.yml`, `group_vars/`, `host_vars/` and `keys/` are ignored by git.
