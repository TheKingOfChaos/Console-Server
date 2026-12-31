#!/bin/sh
# Console Server: set up the Raspberry Pi (Raspberry Pi OS / Debian 13). Safe to run again.
#   git archive HEAD pi power-16/tools/pwr.py | ssh admin@<pi> 'rm -rf console-setup && mkdir console-setup && tar -x -C console-setup'
#   ssh -t admin@<pi> sudo sh console-setup/pi/setup.sh
# --no-admin: do not create the first Admin when there is none (the Ansible role does that itself).
# Console Server 48 and 32: it also builds the CH348 driver when it sees such a chip; add --ch348 to force that.
# power-16/tools/pwr.py (the Power page, for Power Switch 16) is found the same way; without it that page finds no boards.
# hk_status.py is in tools/ here; next to this script or one folder up works too.
set -eu
[ "$(id -u)" = 0 ] || { echo "run as root (sudo)"; exit 1; }
HERE=$(cd "$(dirname "$0")" && pwd)
HK=$HERE/tools/hk_status.py; [ -f "$HK" ] || HK=$HERE/hk_status.py; [ -f "$HK" ] || HK=$HERE/../hk_status.py
PWR=$HERE/pwr.py; [ -f "$PWR" ] || PWR=$HERE/../pwr.py; [ -f "$PWR" ] || PWR=$HERE/../power-16/tools/pwr.py
USER_NAME=${SUDO_USER:-admin}
FORCE_CH348= NO_ADMIN=
for a in "$@"; do
    case $a in
        --ch348) FORCE_CH348=1 ;;
        --no-admin) NO_ADMIN=1 ;;
        *) echo "unknown option: $a"; exit 1 ;;
    esac
done
WEB=$HERE/web
OPT=/opt/console-web
ETC=/etc/console-web
VAR=/var/lib/console-web
# What is installed, if the sender told us (the Ansible role). Gone until this script has finished.
rm -f $OPT/source-id

echo "== packages"
DEBIAN_FRONTEND=noninteractive apt-get install -y -q \
    conserver-server conserver-client i2c-tools git tio picocom screen python3-serial \
    python3-fastapi python3-uvicorn python3-websockets python3-jinja2 python3-ldap3 \
    python3-argon2 python3-python-multipart snmpd libjs-xterm avahi-daemon openssl lldpd \
    libjs-bootstrap5 fonts-material-design-icons-iconfont python3-asyncssh openssh-client lego

echo "== boot config (UPDI on uart5, software I2C for the ATtiny, Wi-Fi off)"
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
# No Wi-Fi on a wired console server: one radio less to secure.
grep -q '^dtoverlay=disable-wifi' $CFG || echo 'dtoverlay=disable-wifi' >> $CFG

echo "== udev names /dev/rs232/bXpYY"
install -m 644 "$HERE/99-console-server.rules" /etc/udev/rules.d/
udevadm control --reload
udevadm trigger --subsystem-match=tty --action=add
udevadm settle

# Console Server 48 and 32: its serial chips need a driver that is not in the kernel. A failure does not stop the rest.
CH348=
if [ -n "$FORCE_CH348" ] || grep -qsx 55d9 /sys/bus/usb/devices/*/idProduct; then
    echo "== CH348 driver"
    if sh "$HERE/ch348-driver.sh"; then CH348=ok; else CH348=failed; fi
fi

echo "== conserver"
[ -f /etc/conserver/conserver.cf.dist ] || cp /etc/conserver/conserver.cf /etc/conserver/conserver.cf.dist
if [ -e $ETC/ports.json ]; then
    echo "   conserver.cf is managed by the web interface (Ports page); left as is"
else
    # Installed before the web interface, with b1p05 console names: rename their logs to
    # serialN before conserver restarts below with the serialN consoles (web-managed installs
    # get this from conserver-migrate further down).
    if grep -q '^console b[1-3]p' /etc/conserver/conserver.cf; then
        python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1])
from console_web.portnames import rename_legacy_logs
print("   renamed %d log files to serialN" % rename_legacy_logs(sys.argv[2]))' "$WEB" /var/log/conserver
    fi
    install -m 644 "$HERE/conserver.cf" /etc/conserver/conserver.cf
fi
systemctl enable conserver-server
systemctl restart conserver-server

echo "== housekeeping logger"
{ echo '#!/usr/bin/python3'; tr -d '\r' < "$HK"; } > /usr/local/bin/hk-status
chmod 755 /usr/local/bin/hk-status
if [ -f "$PWR" ]; then
    { echo '#!/usr/bin/python3'; tr -d '\r' < "$PWR"; } > /usr/local/bin/power-switch
    chmod 755 /usr/local/bin/power-switch
else
    echo "   power-16/tools/pwr.py is not here: the Power page will not work"
fi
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
[ ! -f "$PWR" ] || install -o root -g root -m 644 "$PWR" $OPT/tools/pwr.py
install -o root -g root -m 644 "$HERE/conserver.cf" $OPT/conserver.cf
chown -R root:root $OPT
chmod -R u=rwX,go=rX $OPT
python3 -m compileall -q $OPT/console_web
install -o root -g root -m 755 "$WEB/helper/console-web-helper" /usr/local/sbin/
install -o root -g root -m 755 "$WEB/console-web-admin" /usr/local/sbin/
# Older installs name consoles b1p05: rewrite ports.json, conserver.cf and the log files as serialN.
# On failure stop here, before console-web is restarted with serialN names while conserver has b1pNN.
# The helper's one-line reason is shown as it is (a bad ports.json, a failed conserver restart, ...).
if [ -e $ETC/ports.json ] && grep -q '^console b[1-3]p' /etc/conserver/conserver.cf; then
    if ! err=$(echo '{}' | /usr/local/sbin/console-web-helper conserver-migrate 2>&1 >/dev/null); then
        echo "conserver-migrate failed: ${err:-no reason given}"
        echo "Fix that and re-run setup. console-web was not restarted."
        exit 1
    fi
fi
SUDOERS=$(mktemp)
install -m 440 "$WEB/sudoers-console-web" "$SUDOERS"
visudo -cqf "$SUDOERS" || { rm -f "$SUDOERS"; echo "sudoers file invalid"; exit 1; }
install -o root -g root -m 440 "$SUDOERS" /etc/sudoers.d/console-web
rm -f "$SUDOERS"
# Config: written only by the root helper; the service can read but not write it.
install -d -o root -g consoleweb -m 750 $ETC
install -d -o consoleweb -g consoleweb -m 700 $VAR
# ACME: lego's account and certificate folder (root only) and the HTTP-01 webroot lego writes and
# console-web serves on port 80. The webroot is root-owned so the service cannot plant files that
# lego or root would act on; consoleweb reaches it through $ETC's group.
install -d -o root -g root -m 700 $ETC/acme
install -d -o root -g root -m 755 $ETC/acme-webroot
rm -rf $VAR/acme-webroot
# Host key of the per-port SSH server (ports 3001-3048): private part readable by consoleweb only.
[ -e $ETC/ssh_host_ed25519_key ] || ssh-keygen -q -t ed25519 -N '' -C console-web -f $ETC/ssh_host_ed25519_key
[ -e $ETC/ssh_host_ed25519_key.pub ] || ssh-keygen -y -f $ETC/ssh_host_ed25519_key > $ETC/ssh_host_ed25519_key.pub
chown consoleweb:consoleweb $ETC/ssh_host_ed25519_key
chmod 600 $ETC/ssh_host_ed25519_key
chown root:root $ETC/ssh_host_ed25519_key.pub
chmod 644 $ETC/ssh_host_ed25519_key.pub
[ -e $ETC/ports.json ] || { printf '{}\n' > $ETC/ports.json.new
    install -o root -g consoleweb -m 640 $ETC/ports.json.new $ETC/ports.json; rm -f $ETC/ports.json.new; }
[ -e $ETC/snmp.json ] || { printf '{"enabled": false, "v2c_enabled": false, "v3_enabled": false}\n' > $ETC/snmp.json.new
    install -o root -g consoleweb -m 640 $ETC/snmp.json.new $ETC/snmp.json; rm -f $ETC/snmp.json.new; }
# LLDP on eth0. The helper writes lldp.json, /etc/lldpd.d/console-web.conf and /etc/default/lldpd
# (-I eth0, plus the AgentX subagent -x only while SNMP is enabled) and enables+restarts lldpd,
# or keeps it stopped if LLDP is off.
LLDP_ON=true
grep -qs '"enabled": *false' $ETC/lldp.json && LLDP_ON=false
printf '{"enabled": %s}\n' $LLDP_ON | /usr/local/sbin/console-web-helper lldp-apply >/dev/null
# Board readings over SNMP (LibreNMS): runs together with snmpd. Installed before identity-refresh, which brings
# an older snmpd.conf up to date and restarts snmpd.
install -m 755 "$HERE/snmp/console-snmp-pass" /usr/local/bin/
install -m 644 "$WEB/console-snmp.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable console-snmp.service
# Device identity (model from the boards present, sysDescr, LLDP description): at every boot, now,
# and again whenever a board's ports appear or disappear under /dev/rs232 (late USB enumeration,
# a board added or removed). This also brings an older snmpd.conf up to date (AgentX lines, sysDescr).
install -m 644 "$WEB/console-web-identity.service" "$WEB/console-web-identity-update.service" \
    "$WEB/console-web-identity.path" /etc/systemd/system/
systemctl daemon-reload
systemctl enable console-web-identity.service
systemctl enable --now console-web-identity.path
/usr/local/sbin/console-web-helper identity-refresh < /dev/null >/dev/null
[ -s $ETC/cert.pem ] && [ -s $ETC/key.pem ] || echo '{}' | /usr/local/sbin/console-web-helper cert-selfsigned >/dev/null
install -m 644 "$WEB/console-web.service" "$WEB/console-web-acme.service" \
    "$WEB/console-web-acme-renew.timer" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now console-web-acme-renew.timer
systemctl enable --now avahi-daemon
systemctl enable console-web
systemctl restart console-web
# the new program, when snmpd was running already
systemctl try-restart console-snmp.service
ADMIN_PW=
[ -n "$NO_ADMIN" ] || ADMIN_PW=$(/usr/local/sbin/console-web-admin create-admin admin --if-no-admin)
[ ! -f "$HERE/source-id" ] || install -o root -g root -m 644 "$HERE/source-id" $OPT/source-id

echo
echo "Done. Ports: $(ls /dev/rs232 2>/dev/null | wc -l) under /dev/rs232. Try:  console -u   then   console serial1"
[ "$CH348" != failed ] || echo "WARNING: the CH348 driver was not installed, so a Console Server 48 or 32 has no ports. See above, then run setup again."
echo "A reboot is needed only if config.txt changed."
echo "SSH-PORT-KEY: $(ssh-keygen -lf $ETC/ssh_host_ed25519_key.pub)"
echo "Web interface: https://$(hostname).local/  (or https://<address>/)"
if [ -n "$ADMIN_PW" ]; then
    echo "First login: user admin, password below (shown once; change it under Account)."
    echo "FIRST-ADMIN-PASSWORD: $ADMIN_PW"
fi
