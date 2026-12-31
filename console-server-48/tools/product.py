"""Which board the tools work on: Console Server 48, or with CONSOLE_PORTS=32 in the environment the 32-port one in ../console-server-32."""
import os

PORTS = int(os.environ.get('CONSOLE_PORTS', '48'))
assert PORTS in (32, 48), 'CONSOLE_PORTS must be 32 or 48'
BLOCKS, CLUSTERS = PORTS // 16, PORTS // 8                   # RJ45 blocks of 16, serial chips of 8
W, H = {32: 265.0, 48: 390.0}[PORTS], 155.0
NAME = f'console-server-{PORTS}'
ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), NAME)
PCB = os.path.join(ROOT, NAME + '.kicad_pcb')
