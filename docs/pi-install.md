# Raspberry Pi: installation

One script turns a Raspberry Pi into the console server. You can run it again at any time, for example to update.
For several console servers, or to keep the settings in files, [use Ansible](pi-ansible.md): it runs the same script.

You need:

- a Raspberry Pi 4 or 5. The software has been tested on a Pi 4.
- a microSD card with Raspberry Pi OS based on Debian 13 (trixie), with SSH switched on
- a wired network with internet access during the installation
- this repository on your PC, with `git` and `ssh`

The examples use the user `admin` on the Pi. Put the Pi's address in place of `<pi>`.

## Install

1. From the repository folder on your PC, copy the files to the Pi:

   ```
   git archive HEAD pi power-16/tools/pwr.py | ssh admin@<pi> 'rm -rf console-setup && mkdir console-setup && tar -x -C console-setup'
   ```

2. Run the script:

   ```
   ssh -t admin@<pi> sudo sh console-setup/pi/setup.sh
   ```

3. **Write down the two lines at the end:**

   | Line | Use |
   |---|---|
   | `FIRST-ADMIN-PASSWORD: …` | your first login on the web page. It is shown only once. |
   | `SSH-PORT-KEY: …` | compare it with what your SSH client shows the first time |

4. Restart the Pi after the first installation: `sudo reboot`.

**Console Server 48 and 32:** connect the board and switch it on **before** step 2. The script then also installs the driver for its serial chips. If you connected it later, run
the script again.

`git archive` sends the last **commit**, not files you have changed since.

## What the script does

```mermaid
flowchart TD
    A[Install Debian packages] --> B[Boot settings: UPDI port,<br>I²C, Wi-Fi off]
    B --> C[Port names /dev/rs232/b1p01 …]
    C --> D[conserver: 48 ports with logs]
    D --> E[hk-status and the 5-minute log]
    E --> F[pymcuprog]
    F --> G[Web interface in /opt/console-web,<br>root helper, sudo rule]
    G --> H[SSH key, certificate, LLDP,<br>device identity]
    H --> I[Start the services and<br>create the first admin]
```

- **It turns Wi-Fi off.** To get it back, remove `dtoverlay=disable-wifi` from `/boot/firmware/config.txt` and restart.
- A second run keeps your users, port names, certificate and settings.

## Check it

| Do this | You should get |
|---|---|
| `ls /dev/rs232` | `b1p01` to `b1p16`, and more for each extra board. Console Server 48: all 48, `b1p01` to `b3p16`. Console Server 32: `b1p01` to `b2p16` |
| `console -u` | the ports, `up` for the boards you have |
| `hk-status` | voltages and the board revision |
| open `https://<hostname>.local/` | the login page. The browser warns about the certificate the first time. |
| `ssh -p 3001 admin@<pi>` | jack P01 (of board 1), with the web password |

Then log in as `admin` and set your own password under **Account**. Continue with the
[administrator guide](pi-admin-guide.md#first-hour).

If something is missing, see [Troubleshooting](../console-server-16/docs/troubleshooting.md), or the page for [Console Server 48](../console-server-48/docs/troubleshooting.md) or [32](../console-server-32/docs/troubleshooting.md).

## Update

**Do you use LibreNMS?** [Add the files to LibreNMS](librenms.md#install) before you update a console server that is already in it.

Get the new version on your PC with `git pull`, then do steps 1 and 2 again. Open console sessions in the browser and over SSH are
closed when the web service restarts, and all sessions when conserver restarts. The devices themselves are not affected.

**Console Server 48 and 32:** the driver is built again for every new Linux kernel. If that fails, all ports are gone until it is fixed. Try system updates on a spare Pi first.
