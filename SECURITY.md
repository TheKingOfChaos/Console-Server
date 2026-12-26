# Security

## Supported versions

Only the newest version on the `main` branch gets fixes. [Update](docs/pi-install.md#update) before you report something, if you can.

## Report a problem

**Do not write the details in a public issue.** Open an [issue](https://github.com/TheKingOfChaos/Console-Server/issues) that says only that you have found a
security problem and want a private way to send it. Leave out what the problem is.

When you have a private way, send:

- which board and which part: web page, SSH, root helper, firmware
- what somebody needs to use it (network access, a login, physical access) and what they gain
- the steps to repeat it

Never send passwords, keys, port logs or backups.

## What protects it

| | |
|---|---|
| Web page | HTTPS only. Port 80 only sends the browser to HTTPS and answers certificate checks. |
| Login | Argon2 password hashes. Five wrong tries lock the name for 15 minutes, twenty lock the address. The same for SSH. |
| Session | ends after 8 hours without activity, and after 24 hours in any case |
| Roles | Viewer, Operator and Admin, checked again for each request and every 10 seconds in an open console |
| Root | the web program has none. One small helper runs as root and checks every value again. |
| conserver | listens only on the Pi itself |
| Audit log | logins and changes, with the user's name |

More: [How the software works](docs/pi-architecture.md).

## Known limits

These are choices, not faults:

- **A console port is deep access.** Whoever types in one can often reset the device behind it. Use a management network.
- **Everyone with a shell on the Pi can open every port**, without the roles of the web page. Keep port 22 for a few people.
- **Port logs hold what the devices print**, sometimes passwords. They are not encrypted.
- **Physical access is full access.** Somebody at the board can take the memory card or program the ATtiny.
- **The I²C cable has no password.** Whoever can connect to it can switch the outputs of a Power Switch 16. Its check value is against noise, not against people.
- **SNMP v2c is not encrypted.** Use v3.
- The certificate made at the installation is self-signed. [Use your own](docs/pi-admin-guide.md#certificate) to get rid of the browser's warning.
