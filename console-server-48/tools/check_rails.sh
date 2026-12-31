#!/bin/bash
# heavy supplies must reach their loads with every trace under the listed widths left out: tools/check_rails.sh [board]
T=$(cd "$(dirname "$0")" && pwd); N=console-server-${CONSOLE_PORTS:-48}; cd "$T/../../$N"; b=${1:-$N.kicad_pcb}
# fill the pours once, in a copy with the project's rules, instead of in every solver
t=$(mktemp -d); trap 'rm -rf $t' EXIT; cp "${b%.kicad_pcb}.kicad_pro" $t/filled.kicad_pro || exit 1
python3 -c "import pcbnew, sys; b = pcbnew.LoadBoard(sys.argv[1]); pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(sys.argv[2], b)" "$b" $t/filled.kicad_pcb 2>/dev/null || exit 1
b=$t/filled.kicad_pcb; export POURS_FILLED=1
c() { python3 "$T/rail_path.py" "$b" "$@" 2>/dev/null; }
c +5V R10.4 Q1.1 & c PI_5V Q1.5 J2.2 & c PI_5V Q1.8 J2.4 & c PI_5V Q1.5 U50.1 & c +24V R68.4 J12.1 & c +24V J12.1 J11.1 &
c /Power/24V_BUCK5 J11.2 U8.2 & c /Power/24V_BUCK3 J12.2 U9.2 & c /Power/+5V_BUCK L1.2 R10.1 & c /Power/+3V3_BUCK L2.2 R11.1 &
c /Power/24V_REV Q2.3 L3.1 & c /Power/24V_FILT L3.2 R68.1 & c /Power/24V_FUSED F2.2 Q2.2 & c +24V_RAW D17.1 F2.1 & c +24V_RAW D18.1 F2.1 & c /Power/SW5 U8.8 L1.1 & wait
# resistance of the heavy paths and the current in their vias
[ "$N" = console-server-32 ] && c PI_5V Q1.5 U52.1
s() { python3 "$T/rail_solve.py" "$b" "$@" 2>/dev/null; }
s +5V 5 R10.4 Q1.1,Q1.2,Q1.3 & s PI_5V 5 Q1.5 J2.2,J2.4 & s /Power/24V_REV 2.1 Q2.3 L3.1 & s /Power/24V_FILT 2.1 L3.2 R68.1 & s +24V 2.1 R68.4 J12.1 & s +24V 2.0 J12.1 J11.1 & s /Power/24V_BUCK5 1.5 J11.2 U8.2 & s /Power/24V_FUSED 2.1 F2.2 Q2.2 & s +24V 0.5 J11.1 J23.2 & wait
