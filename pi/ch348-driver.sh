#!/bin/sh
# Console Server 48 and 32: install WCH's Linux driver for the CH348L serial chips. It is not part of the Linux kernel.
#   sudo sh ch348-driver.sh        safe to run again; needs internet the first time
# DKMS builds it again for every new kernel. setup.sh runs this when it sees a CH348 (or with --ch348).
set -eu
[ "$(id -u)" = 0 ] || { echo "run as root (sudo)"; exit 1; }
REPO=https://github.com/WCHSoftGroup/ch9344ser_linux
COMMIT=dc1b70ad0920f526874514f7f6957b4805173ee9     # V2.3. The hash is checked, so it is always this code
NAME=ch9344
VERSION=2.3
KERNEL=$(uname -r)
SRC=/usr/src/$NAME-$VERSION

if command -v dkms >/dev/null && dkms status -m $NAME -v $VERSION -k "$KERNEL" 2>/dev/null | grep -q installed; then
    echo "   $NAME $VERSION is installed for $KERNEL"
else
    # Raspberry Pi OS: 6.12.47+rpt-rpi-v8 -> linux-headers-rpi-v8, which follows kernel updates (DKMS needs that)
    case "$KERNEL" in
        *-rpi-*) HEADERS=linux-headers-rpi-${KERNEL##*-rpi-} ;;
        *)       HEADERS=linux-headers-$KERNEL ;;
    esac
    DEBIAN_FRONTEND=noninteractive apt-get install -y -q dkms git "$HEADERS"
    if [ ! -d "/lib/modules/$KERNEL/build" ]; then
        echo "No headers for the running kernel $KERNEL. Update and reboot, then run this again:"
        echo "  sudo apt full-upgrade && sudo reboot"
        exit 1
    fi
    TMP=$(mktemp -d)
    trap 'rm -rf "$TMP"' EXIT
    git -C "$TMP" init -q
    git -C "$TMP" fetch -q --depth 1 $REPO $COMMIT
    git -C "$TMP" checkout -q FETCH_HEAD
    [ "$(git -C "$TMP" rev-parse HEAD)" = $COMMIT ] || { echo "not the expected driver version"; exit 1; }
    if dkms status -m $NAME -v $VERSION 2>/dev/null | grep -q .; then dkms remove -m $NAME -v $VERSION --all; fi
    install -d -m 755 "$SRC"
    install -m 644 "$TMP/driver/Makefile" "$TMP/driver/ch9344.c" "$TMP/driver/ch9344.h" "$SRC/"
    cat > "$SRC/dkms.conf" <<EOF
PACKAGE_NAME="$NAME"
PACKAGE_VERSION="$VERSION"
BUILT_MODULE_NAME[0]="$NAME"
DEST_MODULE_LOCATION[0]="/updates/dkms"
MAKE[0]="make -C /lib/modules/\${kernelver}/build M=\${dkms_tree}/\${PACKAGE_NAME}/\${PACKAGE_VERSION}/build modules"
CLEAN="true"
AUTOINSTALL="yes"
EOF
    dkms add -m $NAME -v $VERSION
    dkms install -m $NAME -v $VERSION -k "$KERNEL"
fi
modprobe $NAME
udevadm settle
echo "   $(ls /dev | grep -c '^ttyCH9344USB') CH348 ports (a Console Server 48 has 48, a 32 has 32)"
