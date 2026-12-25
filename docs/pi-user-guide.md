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
| See status and ports | ✔ | ✔ | ✔ |
| Watch a console | ✔ | ✔ | ✔ |
| Type in a console, send a break | | ✔ | ✔ |
| Download a port's log | | ✔ | ✔ |
| Name ports, set speed, reset boards | | | ✔ |
| Settings and users | | | ✔ |

## In the browser

![Login page](img/web-login.png)

After five wrong passwords your name is locked for 15 minutes. You are logged out after 8 hours without activity, and after
24 hours in any case.

### Find a port

![Ports page](img/web-ports.png)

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

**Housekeeping** shows the voltages and currents of each board, and on Rev D the two 24 V supplies. Problems are in red.

### Your account

Open the menu with your name at the top right to change your password or log out. The button beside it switches between light and
dark. A password from your company directory is changed there, not here.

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
- Copying files (`scp`, `sftp`) and SSH keys do not work on the console ports.
- If a port does not respond, see [Troubleshooting](troubleshooting.md#a-console-port).
