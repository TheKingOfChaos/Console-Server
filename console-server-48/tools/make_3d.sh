#!/bin/bash
# 3D files and pictures of the board: tools/make_3d.sh   -> 3d/   (about a minute; tools/pi5_3d.py adds the Pi)
set -e; T=$(cd "$(dirname "$0")" && pwd); N=console-server-${CONSOLE_PORTS:-48}; cd "$T/../../$N"; mkdir -p 3d
C=$("$T/stock.sh"); export KICAD_CONFIG_HOME="$C/cfg"
W=/usr/share/kicad/3dmodels; [ -d "$W" ] || W="/mnt/c/Program Files/KiCad/10.0/share/kicad/3dmodels"
H=1400 Z=2.2; [ "$N" = console-server-32 ] && H=1700 Z=1.8      # the 32 fills more of the picture
P=$N.kicad_pcb; t=$(mktemp -d); trap 'rm -rf $t' EXIT
export KICAD10_3DMODEL_DIR=$C/3dmodels           # a copy of the stock models used: the Windows disk is slow to read
grep -o '(model "${KICAD10_3DMODEL_DIR}/[^"]*' $P | sed 's/.*DIR}.//' | sort -u | while read -r f; do
  mkdir -p "$C/3dmodels/$(dirname "$f")"; [ -f "$C/3dmodels/$f" ] || cp "$W/$f" "$C/3dmodels/$f"; done
r() { kicad-cli pcb render --quality high --use-board-stackup-colors --background opaque -w 3200 "${@:2}" -o 3d/$N-$1.png $P >/dev/null 2>&1 || echo "render $1 failed"; }
( kicad-cli pcb export step --subst-models --include-silkscreen --no-dnp -f -o $t/$N.step $P >$t/step.log 2>&1 || cat $t/step.log
  python3 -c "import sys, zipfile; zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED, compresslevel=9).write(sys.argv[2], sys.argv[3])" 3d/$N.step.zip $t/$N.step $N.step ) &
( kicad-cli pcb export glb --subst-models --include-silkscreen --include-soldermask --include-pads --no-dnp -f -o 3d/$N.glb $P >$t/glb.log 2>&1 || cat $t/glb.log ) &
( r top --side top --height $H --zoom $Z; r bottom --side bottom --height $H --zoom $Z; r iso --side top --perspective --rotate "-45,0,25" --height 1500 --zoom 1.15; r bottom-iso --side bottom --perspective --rotate "-45,0,25" --height 1500 --zoom 1.15 ) &
wait; grep -il "warn\|not found\|missing\|could not" $t/*.log && cat $t/*.log; ls -l 3d
