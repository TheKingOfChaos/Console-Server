#!/bin/bash
# Cache the KiCad stock libraries this board uses. In WSL they sit in the Windows install, which is slow to read.
set -e
cd "$(dirname "$0")/../../console-server-${CONSOLE_PORTS:-48}"
W=/usr/share/kicad; [ -d "$W/symbols" ] || W="/mnt/c/Program Files/KiCad/10.0/share/kicad"
C=${KICAD_CACHE:-$HOME/.cache/console-server-48}; mkdir -p "$C/symbols" "$C/footprints" "$C/cfg/10.0"
syms=$(grep -oh '(lib_id "[^":]*' *.kicad_sch | cut -d'"' -f2 | sort -u | grep -v console_server)
fps=$(grep -ohE '\(property "Footprint" "[^":]+:' *.kicad_sch | cut -d'"' -f4 | tr -d : | sort -u | grep -v console_server)
for l in $syms; do [ -f "$C/symbols/$l.kicad_sym" ] || cp "$W/symbols/$l.kicad_sym" "$C/symbols/" & done; wait
for l in $fps; do [ -d "$C/footprints/$l.pretty" ] || cp -r "$W/footprints/$l.pretty" "$C/footprints/" & done; wait
{ echo '(sym_lib_table (version 7)'; for l in $syms; do echo "(lib (name \"$l\")(type \"KiCad\")(uri \"$C/symbols/$l.kicad_sym\")(options \"\")(descr \"\"))"; done; echo ')'; } > "$C/cfg/10.0/sym-lib-table"
{ echo '(fp_lib_table (version 7)'; for l in $fps; do echo "(lib (name \"$l\")(type \"KiCad\")(uri \"$C/footprints/$l.pretty\")(options \"\")(descr \"\"))"; done; echo ')'; } > "$C/cfg/10.0/fp-lib-table"
echo "$C"
