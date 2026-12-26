"""The board's 3D model with a Raspberry Pi 5 on it: tools/pi5_3d.py BOARD.step OUT.step [rpi-5b.step]

The Pi sits on the same H5-H8 and J2 positions as on the 16-port boards, so ../console-server-16/rev-D/tools/add_pi5_model.py does the work.
Needs cadquery-ocp 7.9 (see that file); without the third argument it downloads Raspberry Pi Ltd's model.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'console-server-16', 'rev-D', 'tools'))
import add_pi5_model as pi  # noqa: E402

pi.BOARD, pi.OUT = sys.argv[1:3]
pi.OUT_ZIP = pi.OUT + '.zip'
sys.argv = sys.argv[:1] + sys.argv[3:]
pi.main()
