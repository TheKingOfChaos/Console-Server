#!/bin/bash
# Run a tool of the 48-port board for this one:  tools/run.sh design.py   tools/run.sh drc.sh
export CONSOLE_PORTS=32; t="$(dirname "$0")/../../console-server-48/tools/$1"; shift
case $t in *.py) exec python3 "$t" "$@";; *) exec bash "$t" "$@";; esac
