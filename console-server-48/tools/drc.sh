#!/bin/bash
# board check with refilled pours: tools/drc.sh board.kicad_pcb [report]   (all severities, parity with the schematic)
C=$("$(dirname "$0")/stock.sh"); export KICAD_CONFIG_HOME="$C/cfg"; out=${2:-/tmp/console-server-${CONSOLE_PORTS:-48}-drc.rpt}
kicad-cli pcb drc --refill-zones --schematic-parity --severity-all -o "$out" "$1" 2>/dev/null | grep -i found
grep '^\[' "$out" | cut -c1-75 | sort | uniq -c | sort -rn | head -${3:-25}
