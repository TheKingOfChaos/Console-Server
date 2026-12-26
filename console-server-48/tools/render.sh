#!/bin/bash
# draw the board to a PNG: tools/render.sh out.png [layers]
cd "$(dirname "$0")/.."; t=$(mktemp -d); trap 'rm -rf $t' EXIT
kicad-cli pcb export svg --layers "${2:-F.Mask,F.CrtYd,F.SilkS,Edge.Cuts,Dwgs.User}" --mode-single --page-size-mode 2 --exclude-drawing-sheet -o $t/b.svg console-server-48.kicad_pcb >/dev/null 2>&1
rsvg-convert -w 2600 -b white $t/b.svg -o "$1"
