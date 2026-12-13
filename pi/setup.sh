#!/bin/sh
# Console Server: set up the Raspberry Pi (Raspberry Pi OS / Debian 13). Safe to run again.
#   scp -r pi tools/hk_status.py admin@<pi>:console-setup/  &&  ssh -t admin@<pi> sudo sh console-setup/pi/setup.sh
# Expects tools/hk_status.py next to this folder (../hk_status.py) or in this folder.
set -eu
[ "$(id -u)" = 0 ] || { echo "run as root (sudo)"; exit 1; }
HERE=$(cd "$(dirname "$0")" && pwd)
HK=$HERE/hk_status.py; [ -f "$HK" ] || HK=$HERE/../hk_status.py
USER_NAME=${SUDO_USER:-admin}

echo "== packages"
DEBIAN_FRONTEND=noninteractive apt-get install -y -q \
    conserver-server conserver-client i2c-tools git tio picocom screen python3-serial

echo "== boot config (UPDI on uart5, software I2C for the ATtiny)"
CFG=/boot/firmware/config.txt
grep -q '^enable_uart=1' $CFG || echo 'enable_uart=1' >> $CFG
case "$(tr -d '\0' < /proc/device-tree/model)" in
    *"Pi 5"*) OVL='dtoverlay=uart4-pi5' ;;
    *)        OVL='dtoverlay=uart5' ;;
esac
grep -q "^$OVL" $CFG || echo "$OVL" >> $CFG
# Pi 4 I2C controller breaks on the ATtiny's clock stretch (REV-C-NOTES.md); Pi 5 is fine either way.
grep -q '^dtoverlay=i2c-gpio,bus=1' $CFG || \
    echo 'dtoverlay=i2c-gpio,bus=1,i2c_gpio_sda=2,i2c_gpio_scl=3,i2c_gpio_delay_us=2' >> $CFG

echo "== udev names /dev/rs232/bXpYY"
install -m 644 "$HERE/99-console-server.rules" /etc/udev/rules.d/
udevadm control --reload
udevadm trigger --subsystem-match=tty --action=add
udevadm settle

echo "== conserver"
[ -f /etc/conserver/conserver.cf.dist ] || cp /etc/conserver/conserver.cf /etc/conserver/conserver.cf.dist
install -m 644 "$HERE/conserver.cf" /etc/conserver/conserver.cf
systemctl enable conserver-server
systemctl restart conserver-server

echo "== housekeeping logger"
{ echo '#!/usr/bin/python3'; tr -d '\r' < "$HK"; } > /usr/local/bin/hk-status
chmod 755 /usr/local/bin/hk-status
install -m 755 "$HERE/console-hk-log" /usr/local/bin/
install -m 644 "$HERE/console-hk.service" "$HERE/console-hk.timer" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now console-hk.timer

echo "== pymcuprog on PATH"
VENV=/home/$USER_NAME/updi-venv
if [ -x "$VENV/bin/pymcuprog" ]; then
    ln -sf "$VENV/bin/pymcuprog" /usr/local/bin/pymcuprog
else
    sudo -u "$USER_NAME" python3 -m venv "$VENV"
    sudo -u "$USER_NAME" "$VENV/bin/pip" install -q pymcuprog
    ln -sf "$VENV/bin/pymcuprog" /usr/local/bin/pymcuprog
fi

echo "== groups for $USER_NAME"
usermod -aG dialout,i2c "$USER_NAME"

echo
echo "Done. Ports: $(ls /dev/rs232 2>/dev/null | wc -l) under /dev/rs232. Try:  console -u   then   console b1p01"
echo "A reboot is needed only if config.txt changed."
