#!/bin/bash
# Electrical rules check with the cached stock libraries.  usage: tools/erc.sh [report]
cd "$(dirname "$0")/.."
C=$(tools/stock.sh); export KICAD_CONFIG_HOME="$C/cfg"
out=${1:-/tmp/power-16-erc.rpt}
kicad-cli sch erc --severity-all -o "$out" power-16.kicad_sch 2>/dev/null | grep -i found
grep '^\[' "$out" | sort | uniq -c
