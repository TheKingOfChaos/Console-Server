#!/bin/bash
# Electrical rules check with the cached stock libraries.  usage: tools/erc.sh [report]
T=$(cd "$(dirname "$0")" && pwd); N=console-server-${CONSOLE_PORTS:-48}; cd "$T/../../$N"
C=$("$T/stock.sh"); export KICAD_CONFIG_HOME="$C/cfg"
out=${1:-/tmp/$N-erc.rpt}
kicad-cli sch erc --severity-all -o "$out" $N.kicad_sch 2>/dev/null | grep -i found
grep '^\[' "$out" | sort | uniq -c
