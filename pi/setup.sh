#!/bin/sh
# Console Server: set up the Raspberry Pi (Raspberry Pi OS / Debian 13). Safe to run again.
#   git archive HEAD pi tools/hk_status.py | ssh admin@<pi> 'rm -rf console-setup && mkdir console-setup && tar -x -C console-setup'
#   ssh -t admin@<pi> sudo sh console-setup/pi/setup.sh
# Expects tools/hk_status.py next to this folder (../hk_status.py or ../tools/hk_status.py) or in it.
set -eu
[ "$(id -u)" = 0 ] || { echo "run as root (sudo)"; exit 1; }
HERE=$(cd "$(dirname "$0")" && pwd)
HK=$HERE/hk_status.py; [ -f "$HK" ] || HK=$HERE/../hk_status.py; [ -f "$HK" ] || HK=$HERE/../tools/hk_status.py
USER_NAME=${SUDO_USER:-admin}
WEB=$HERE/web
OPT=/opt/console-web
ETC=/etc/console-web
VAR=/var/lib/console-web

echo "== packages"
DEBIAN_FRONTEND=noninteractive apt-get install -y -q \
    conserver-server conserver-client i2c-tools git tio picocom screen python3-serial \
    python3-fastapi python3-uvicorn python3-websockets python3-jinja2 python3-ldap3 \
    python3-argon2 python3-python-multipart snmpd libjs-xterm avahi-daemon openssl lldpd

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
if [ -e $ETC/ports.json ]; then
    echo "   conserver.cf is managed by the web interface (Ports page); left as is"
else
    install -m 644 "$HERE/conserver.cf" /etc/conserver/conserver.cf
fi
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

echo "== web interface"
id consoleweb >/dev/null 2>&1 || useradd --system --user-group --home-dir $VAR \
    --no-create-home --shell /usr/sbin/nologin consoleweb
usermod -aG dialout,i2c,adm,video consoleweb
# Code: root-owned, read-only for the service (the root helper imports it too).
install -d -o root -g root -m 755 $OPT $OPT/tools
rm -rf $OPT/console_web $OPT/tests
cp -r "$WEB/console_web" "$WEB/tests" $OPT/
install -o root -g root -m 644 "$HK" $OPT/tools/hk_status.py
install -o root -g root -m 644 "$HERE/conserver.cf" $OPT/conserver.cf
chown -R root:root $OPT
chmod -R u=rwX,go=rX $OPT
python3 -m compileall -q $OPT/console_web
install -o root -g root -m 755 "$WEB/helper/console-web-helper" /usr/local/sbin/
install -o root -g root -m 755 "$WEB/console-web-admin" /usr/local/sbin/
SUDOERS=$(mktemp)
install -m 440 "$WEB/sudoers-console-web" "$SUDOERS"
visudo -cqf "$SUDOERS" || { rm -f "$SUDOERS"; echo "sudoers file invalid"; exit 1; }
install -o root -g root -m 440 "$SUDOERS" /etc/sudoers.d/console-web
rm -f "$SUDOERS"
# Config: written only by the root helper; the service can read but not write it.
install -d -o root -g consoleweb -m 750 $ETC
install -d -o consoleweb -g consoleweb -m 700 $VAR
[ -e $ETC/ports.json ] || { printf '{}\n' > $ETC/ports.json.new
    install -o root -g consoleweb -m 640 $ETC/ports.json.new $ETC/ports.json; rm -f $ETC/ports.json.new; }
[ -e $ETC/snmp.json ] || { printf '{"enabled": false, "v2c_enabled": false, "v3_enabled": false}\n' > $ETC/snmp.json.new
    install -o root -g consoleweb -m 640 $ETC/snmp.json.new $ETC/snmp.json; rm -f $ETC/snmp.json.new; }
# LLDP on eth0 with the AgentX subagent (LLDP-MIB through snmpd). The helper writes lldp.json and
# /etc/lldpd.d/console-web.conf and enables+restarts lldpd, or keeps it stopped if LLDP is off.
printf 'DAEMON_ARGS="-x -I eth0"\n' > /etc/default/lldpd
[ -e $ETC/lldp.json ] || printf '{"enabled": true, "description": "Console server (48 x RS-232)"}\n' > $ETC/lldp.json
/usr/local/sbin/console-web-helper lldp-apply < $ETC/lldp.json >/dev/null
# An snmpd.conf written by an older version lacks the AgentX lines: write it again from the stored
# settings (the helper keeps the stored community and v3 passwords).
if grep -qs 'Managed by console-web' /etc/snmp/snmpd.conf && ! grep -qs '^master agentx' /etc/snmp/snmpd.conf; then
    python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(json.dumps({k: d[k] for k in ("enabled", "v2c_enabled", "v3_enabled", "sys_name", "location", "contact", "sources", "v3_user") if k in d}))' \
        $ETC/snmp.json | /usr/local/sbin/console-web-helper snmp-apply >/dev/null \
        || echo "   snmpd.conf not rewritten; save the SNMP settings once in the web interface"
fi
[ -s $ETC/cert.pem ] && [ -s $ETC/key.pem ] || echo '{}' | /usr/local/sbin/console-web-helper cert-selfsigned >/dev/null
install -m 644 "$WEB/console-web.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now avahi-daemon
systemctl enable console-web
systemctl restart console-web
ADMIN_PW=$(/usr/local/sbin/console-web-admin create-admin admin --if-no-admin)

echo
echo "Done. Ports: $(ls /dev/rs232 2>/dev/null | wc -l) under /dev/rs232. Try:  console -u   then   console b1p01"
echo "A reboot is needed only if config.txt changed."
echo "Web interface: https://$(hostname).local/  (or https://<address>/)"
if [ -n "$ADMIN_PW" ]; then
    echo "First login: user admin, password below (shown once; change it under Account)."
    echo "FIRST-ADMIN-PASSWORD: $ADMIN_PW"
fi
