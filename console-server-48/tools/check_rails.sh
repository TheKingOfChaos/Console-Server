#!/bin/bash
# heavy supplies must reach their loads with every trace under the listed widths left out: tools/check_rails.sh [board]
cd "$(dirname "$0")/.."; b=${1:-console-server-48.kicad_pcb}
c() { python3 tools/rail_path.py "$b" "$@" 2>/dev/null; }
c +5V R10.4 Q1.1 & c PI_5V Q1.5 J2.2 & c PI_5V Q1.8 J2.4 & c +24V R68.4 J12.1 & c +24V J12.1 J11.1 & wait
c /Power/24V_BUCK5 J11.2 U8.2 & c /Power/24V_BUCK3 J12.2 U9.2 & c /Power/+5V_BUCK L1.2 R10.1 & c /Power/+3V3_BUCK L2.2 R11.1 & wait
c /Power/24V_REV Q2.3 L3.1 & c /Power/24V_FILT L3.2 R68.1 & c /Power/24V_FUSED F2.2 Q2.2 & c +24V_RAW D17.1 F2.1 & c +24V_RAW D18.1 F2.1 & c /Power/SW5 U8.8 L1.1 & wait
# resistance of the heavy paths and the current in their vias
s() { python3 tools/rail_solve.py "$b" "$@" 2>/dev/null; }
s +5V 5 R10.4 Q1.1,Q1.2,Q1.3 & s PI_5V 5 Q1.5 J2.2,J2.4 & s /Power/24V_REV 1.65 Q2.3 L3.1 & s /Power/24V_FILT 1.65 L3.2 R68.1 & s +24V 1.35 R68.4 J12.1 & s +24V 1.25 J12.1 J11.1 & s /Power/24V_BUCK5 1.25 J11.2 U8.2 & wait
