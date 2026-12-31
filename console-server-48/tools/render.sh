#!/bin/bash
# draw the board to a PNG: tools/render.sh out.png [layers]
T=$(cd "$(dirname "$0")" && pwd); N=console-server-${CONSOLE_PORTS:-48}; cd "$T/../../$N"; t=$(mktemp -d); trap 'rm -rf $t' EXIT
kicad-cli pcb export svg --layers "${2:-F.Mask,F.CrtYd,F.SilkS,Edge.Cuts,Dwgs.User}" --mode-single --page-size-mode 2 --exclude-drawing-sheet -o $t/b.svg $N.kicad_pcb >/dev/null 2>&1
rsvg-convert -w 2600 -b white $t/b.svg -o "$1"
