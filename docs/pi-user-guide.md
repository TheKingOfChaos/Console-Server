# Raspberry Pi: user guide

This is for everyone who opens console ports. You need an address, a user name and a password from your administrator.

## Two ways in

| | Browser | SSH |
|---|---|---|
| Address | `https://<console-server>/` | `ssh -p 3005 alice@<console-server>` |
| Best for | finding a port, looking around, reading logs | long sessions, your own terminal program, scripts |
| Password | the same | the same |

The SSH port is **3000 + the port number**. serial5 is 3005, serial21 is 3021.

What you can do depends on your role:

| | Viewer | Operator | Admin |
|---|---|---|---|
| See status, ports and power outputs | ✔ | ✔ | ✔ |
| Watch a console | ✔ | ✔ | ✔ |
| Type in a console, send a break | | ✔ | ✔ |
| Download a port's log | | ✔ | ✔ |
| Turn power outputs on and off | | ✔ | ✔ |
| Name ports, set speed, reset boards | | | ✔ |
| Settings and users | | | ✔ |

## In the browser

![Login page](img/web-login.png)

After five wrong passwords your name is locked for 15 minutes. You are logged out after 8 hours without activity, and after
24 hours in any case.

### Find a port

![Ports page](img/web-ports.png)

- The picture shows three 16-port boards. On Console Server 48 and 32 the cards are called **Ports P01-P16** and so on (pictures: [48](img/web-ports-48.png), [32](img/web-ports-32.png)).
- Type a name, port or user in the box to filter the list.
- **up** means the console server has the port open. It does not mean that a device is connected.
- The number beside a person shows how many are using the port. Hold the mouse over it to see who.
- **Open** opens the console in a new tab. Viewers see **Spy** instead, and can only watch.

### Use the console

![A console in the browser](img/web-terminal.png)

**Press Enter if the screen is empty.** Most devices say nothing until you do.

| Button | Use |
|---|---|
| Break | sends a serial break, for example for password recovery on a router |
| Take write access | several people can watch a port, but only one can type. This makes it you. |
| Disconnect | leaves the port. The device keeps running, and so does its login, so **log out of the device first**. |
| Log | downloads everything the port has sent |

### Status and Housekeeping

![Status page](img/web-status.png)

**Status** shows the Pi, the network, the services and the switch it is connected to. A red bar at the top warns about low
voltage to the Pi.

**Housekeeping** shows the voltages and currents of each board, and the two 24 V supplies on Rev D, Console Server 48 and Console Server 32. Problems are in red.

### Power

Only with the add-on [Power Switch 16](../power-16/README.md) or [Power Switch 32](../power-32/README.md). Without one, **Power** is not in the menu.

Power Switch 32 is one board with outputs 1 to 32 and inputs A to D. If only half of it answers, the page says so, and the other half still works.

![Power page with two Power Switch 16](img/web-power.png)

[The page of a Power Switch 32](img/web-power-32.png).

| Button | Does |
|---|---|
| On | turns the output on. If several are waiting, they come on one by one. |
| Off | cuts the power until somebody turns it on again. **Do not turn off the switch or router that your own connection goes through.** |
| Restart | off for 10 seconds, then on again by itself, also if you lose the connection |

You need the Operator role for the buttons. **+0.35 A** is how much the current of the input rose when that output came on. "No change"
can mean a very small device, a blown fuse, or nothing connected.

"On" means that the relay was told to turn on. The board cannot measure each output.

### Your account

Open the menu with your name at the top right to change your password or log out. The button beside it switches between light and
dark. A password from your company directory is changed there, not here.

### SSH key

With a key you do not type your password on the console ports. It is for local users, not for logins from your company directory.

![SSH keys](img/web-ssh-keys.png)

1. On your own computer, make a key if you have none: `ssh-keygen -t ed25519`. Give it a passphrase.
2. Open **Account → Manage keys** and choose the file that ends in `.pub`, for example `.ssh/id_ed25519.pub` in your home folder.
   You can also paste its text. A public key saved by PuTTYgen works too.
3. Type your current password and press **Add key**.

- **Never upload the file without `.pub`.** That is your private key. The page refuses it.
- You can have 10 keys: Ed25519, ECDSA, RSA from 2048 bits, and security keys (FIDO2).
- Lost a computer? Remove its key here. That stops new logins, but not a console that is already open.
- The web page still asks for your password.

## With SSH

```
ssh -p 3005 alice@<console-server>
```

The first time, your SSH client shows a key. Ask your administrator what it should be, and compare.

| Keys | Do |
|---|---|
| `Ctrl-E` `c` `.` | leave the port |
| `Ctrl-E` `c` `f` | take write access |
| `Ctrl-E` `c` `l` `1` | send a break |
| `Enter` `~` `.` | drop the connection, if nothing else works |

Press them one after the other. Only the first one is held together with Ctrl. Viewers can only use the first and the last.

A shortcut in `~/.ssh/config` on your own computer saves typing. After this, `ssh core-sw1` is enough:

```
Host core-sw1
    HostName console-01.example.com
    Port 3001
    User alice
```

## Good to know

- Every port is logged all the time, also when nobody is connected. **Passwords a device shows on screen end up in the log.**
- Ports start at 9600 baud. If you get odd characters, ask an administrator to change the speed.
- Copying files (`scp`, `sftp`) does not work on the console ports.
- If a port does not respond, see [Troubleshooting](../console-server-16/docs/troubleshooting.md#a-console-port).
