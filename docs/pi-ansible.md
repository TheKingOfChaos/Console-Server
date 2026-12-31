# Raspberry Pi: set up with Ansible

Install and set up one or many console servers from files on your PC: software, users with their SSH keys, port names and settings.

![What Ansible does](diagrams/ansible.svg)

- [Start](#start) · [Users](#users) · [Settings](#settings) · [Passwords](#passwords) · [Daily use](#daily-use) ·
  [What it does not do](#what-it-does-not-do) · [If it stops](#if-it-stops)

**Only what differs is changed**, and only what is in your files. A setting you leave out stays as it is on the Pi. The web page works as
before, but a change made there is changed back at the next run if the same setting is in your files.

## Start

You need a PC with Linux, macOS or WSL, `git` and Ansible (ansible-core 2.16 or newer), and SSH access to the Pi with a user that may use
`sudo`. The Pi needs the same as for [the normal installation](pi-install.md).

1. In the folder `ansible/` of this repository, copy the examples:

   ```
   cd ansible
   cp -r example/inventory.yml example/group_vars example/host_vars .
   ```

   Git ignores these copies, so your names and addresses do not end up in this public repository. Keep them safe yourself.
2. Put your console servers in `inventory.yml`.
3. Already have a console server? Read its settings into a file, as a start. In that case remove the example `host_vars/con-1.yml` first:

   ```
   ansible-playbook export.yml -K --limit con-1
   ```

4. Change `group_vars/console_servers.yml` (all console servers) and `host_vars/<name>.yml` (only one).
   The examples take passwords from a [vault file](#passwords): make it now. Public keys go in the folder `keys/`.
5. See what would happen, then do it. `-K` asks for the `sudo` password on the Pi:

   ```
   ansible-playbook site.yml -K --check
   ansible-playbook site.yml -K
   ```

6. Restart the Pi if you are told to. This is needed after the first installation.

> **Installing or updating closes all open console sessions.** It happens when the software in your copy of the repository is not the same as on
> the Pi. With `-t settings` the software is left alone.

## Users

```yaml
console_server_users:
  - name: admin
    role: admin
    password: "{{ vault_admin_password }}"
  - name: kim
    role: operator
    ssh_keys:
      - "{{ lookup('ansible.builtin.file', 'keys/kim.pub') }}"
  - name: old-colleague
    state: absent
```

| Setting | Meaning |
|---|---|
| `name` | lower-case letters, digits and `. _ -` |
| `role` | `viewer`, `operator` or `admin`. A new user without a role is a viewer. |
| `password` | at least 10 characters. Used when the user is new. |
| `update_password` | `on_create` (normal), or `always`: also change the password of a user that exists |
| `ssh_keys` | **all** the public keys of the user. Keys that are not in the list are removed. Leave it out to leave the keys alone. |
| `enabled` | `true` or `false` |
| `state` | `present` (normal) or `absent`: delete the user |

- A user that is not in the list stays as it is. To remove somebody, use `state: absent`.
- `console_server_extra_users` has the same form and is added to the list. Use it for users of one site.
- A viewer or operator with only SSH keys needs no password. They can use the [console ports over SSH](pi-user-guide.md#ssh-key), but not the
  web page.
- At least one enabled local Admin must be left, or nothing is changed.
- LDAP users are not in the list: their role comes from the directory.
- With `update_password: always`, a changed password logs the user out of the web page.
- **A new Pi:** with an Admin with a password in the list, no other first user is made. Without one, the user `admin` is made and its password is
  shown once.

## Settings

| Variable | Example |
|---|---|
| `console_server_hostname` | `con-1` |
| `console_server_ports` | `{serial1: {label: Core switch, baud: 9600}}` |
| `console_server_ntp` | `[192.0.2.1, ntp.example.com]`. An empty list means the default servers. |
| `console_server_lldp` | `{enabled: true}` |
| `console_server_snmp` | see below |
| `console_server_ldap` | see below |

**SNMP:** `enabled`, `v2c_enabled`, `community`, `sources` (list of networks, needed for v2c), `v3_enabled`, `v3_user`, `v3_auth_pass`,
`v3_priv_pass`, `sys_name`, `location`, `contact`, `sys_descr`.

**LDAP:** `enabled`, `uris` (list), `security` (`ldaps` or `starttls`), `verify_cert`, `bind_dn`, `secret`, `base_dn`, `profile` (`ad` or
`openldap`), `user_attr`, `group_mode` (`memberof`, `groupofnames` or `posixgroup`), `group_viewer`, `group_operator`, `group_admin`, `ca_pem`
(the text of the CA certificate; empty text removes it).

A new hostname makes a new self-signed certificate and restarts the web page, which closes open console sessions there and over SSH. Your
own or an ACME certificate is not touched.

**The software:**

| Variable | Normal | Meaning |
|---|---|---|
| `console_server_install` | `true` | install or update the software |
| `console_server_version` | `HEAD` | branch, tag or commit of your copy of the repository. Changes that are not committed are not sent. |
| `console_server_ch348` | `false` | always build the driver for Console Server 48 and 32. Otherwise only when the board is connected. |
| `console_server_reboot` | `false` | restart the Pi by itself when the boot settings changed |

## Passwords

Keep passwords in a file encrypted with Ansible Vault:

```
mv group_vars/console_servers.yml group_vars/main.yml
mkdir group_vars/console_servers && mv group_vars/main.yml group_vars/console_servers/
ansible-vault create group_vars/console_servers/vault.yml
```

Write `vault_admin_password: …` and the others in it, and add `--ask-vault-pass` to each `ansible-playbook` command.

The role does not show the passwords from your files, also not with `-vvv`. A change is shown as `snmp: community`, without the value.

## Daily use

| I want to… | Do |
|---|---|
| add a user, or change a port name | change the file, then `ansible-playbook site.yml -K -t settings` |
| see if somebody changed something by hand | `ansible-playbook site.yml -K -t settings --check` |
| update the software | `git pull`, then `ansible-playbook site.yml -K` |
| do only one console server | add `--limit con-1` |
| see on the Pi what was changed | `journalctl -t console-web-admin` |

Without Ansible, the same works on the Pi itself:

```
sudo console-web-admin export > settings.json
sudo console-web-admin apply --check < settings.json
sudo console-web-admin apply < settings.json
```

## What it does not do

- **It never writes the firmware of a board.**
- **Network address:** use **Settings → Network**. That page goes back to the old address if you cannot reach the new one.
- **Certificates** (your own or ACME): use **Settings → Certificate**.
- **Power Switch 16 and 32:** names and settings of the outputs are on the **Power** page.

## If it stops

All values are checked before the first change. With a mistake in one of them, nothing is changed.

| Message | Do |
|---|---|
| `… is undefined` | a variable is missing, often one from the vault file |
| `must be text (put it in quotes)` | put quotes around a password or name that has only digits |
| `this would leave no enabled local Admin` | add an Admin to the list, with a password if new |
| `this is a user from LDAP, not a local user` | choose another name, or delete the LDAP user on the Users page first |
| `The settings could not be sent` | wrong vault password, or the software on the Pi is too old: run without `-t settings` |
| `The settings are compared after the software is installed` | normal with `--check` when an update is waiting. Add `-t settings` to compare now. |
| `setup.sh failed` | the end of its output is shown. Run the playbook again when it is fixed. |
