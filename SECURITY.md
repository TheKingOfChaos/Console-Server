# Security

## Supported versions

Only the newest version on the `main` branch gets fixes. [Update](docs/pi-install.md#update) before you report something, if you can.

## Report a problem

**Do not open a public issue for a security problem.** Use the
[private report form](https://github.com/TheKingOfChaos/Console-Server/security/advisories/new) on GitHub. You need a GitHub account. Only the maintainers and you
can see the report.

Write:

- which board and which part: web page, SSH, root helper, firmware
- what somebody needs to use it (network access, a login, physical access) and what they gain
- the steps to repeat it

Never send passwords, keys, port logs or backups.

## What protects it

| | |
|---|---|
| Web page | HTTPS only. Port 80 only sends the browser to HTTPS and answers certificate checks. |
| Login | Argon2 password hashes. Five wrong tries lock the name for 15 minutes, twenty lock the address. The same for SSH. |
| SSH keys | public keys only, for local users on the console ports. Adding your own needs your password. |
| Session | ends after 8 hours without activity, and after 24 hours in any case |
| Roles | Viewer, Operator and Admin, checked again for each request and every 10 seconds in an open console |
| Root | the web program has none. One small helper runs as root and checks every value again. |
| Ansible | passwords are sent over SSH, and are not shown or logged by the role. Keep yours in an Ansible Vault file. |
| conserver | listens only on the Pi itself |
| Audit log | logins and changes, with the user's name |

More: [How the software works](docs/pi-architecture.md).

## Known limits

These are choices, not faults:

- **A console port is deep access.** Whoever types in one can often reset the device behind it. Use a management network.
- **Everyone with a shell on the Pi can open every port**, without the roles of the web page. Keep port 22 for a few people.
- **Port logs hold what the devices print**, sometimes passwords. They are not encrypted.
- **Physical access is full access.** Somebody at the board can take the memory card or program the ATtiny.
- **The I²C cable has no password.** Whoever can connect to it can switch the outputs of a Power Switch 16 or 32. Its check value is against noise, not against people.
- **SNMP v2c is not encrypted.** Use v3. SNMP also shows the names of the console ports and how many use them. Nothing can be changed over SNMP.
- The certificate made at the installation is self-signed. [Use your own](docs/pi-admin-guide.md#certificate) to get rid of the browser's warning.
