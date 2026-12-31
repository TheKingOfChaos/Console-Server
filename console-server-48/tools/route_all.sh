#!/bin/bash
# Route the board again from the placement (about 12 minutes). OVERWRITES the board's copper; commit or copy it first.
set -e; cd "$(dirname "$0")/.."; mkdir -p route
python3 tools/build_pcb.py                 # placement
python3 tools/revd_copper.py               # Rev D's copper: power, Pi, housekeeping MCU; supply areas
python3 tools/power_paths.py              # wide copper for 5 V, the Pi's 5 V, 24 V and 3.3 V
python3 tools/input_filter.py            # 24 V input filter: L3, C301, C302 and their copper
python3 tools/fan_headers.py             # fan headers J24, J25
python3 tools/d1_copper.py               # D29 in parallel with D1, ground copper and vias that cool them
python3 tools/fan_feed.py               # F2 3 A: wider 24 V tracks to Q2 and to the fans
python3 tools/rear_input.py              # the 24 V input to the rear edge, with its fuses, diodes and filter; J24 and J25 beside it
python3 tools/usb_pairs.py                 # the seven USB pairs
cp console-server-48.kicad_pcb route/pre.kicad_pcb; cp console-server-48.kicad_pro route/pre.kicad_pro
adom-aiflow-routing route route/pre.kicad_pcb -o route/routed.kicad_pcb --spec aiflow/spec.json --wall-limit 600
cp console-server-48.kicad_dru route/routed.kicad_dru
python3 tools/finish_copper.py route/routed.kicad_pcb console-server-48.kicad_pcb   # ground pours, stitching
python3 tools/silkscreen.py console-server-48.kicad_pcb console-server-48.kicad_pcb   # print on both faces
tools/drc.sh console-server-48.kicad_pcb; python3 tools/open_nets.py; python3 tools/pairs.py; python3 tools/screw_check.py
tools/check_rails.sh
