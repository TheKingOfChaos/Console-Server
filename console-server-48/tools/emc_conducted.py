"""Noise the two converters send back into the 24 V cable (differential mode), against CISPR 32 class B.

    python3 tools/emc_conducted.py

Input circuit: LISN 50 ohm || 50 uH per line, cable side of F3/F4, [filter], C46 (100 uF electrolytic), J11/J12 copper, the
converters' own ceramics. Trapezoid input currents at full load, harmonics as peak values. An estimate: parts from their data
sheets' typical values, no common mode, no cable resonance. The limits are for AC mains ports; the board's own port is 24 V DC.
"""
import numpy as np
f0 = 400e3; n = np.arange(1, 76); f = f0 * n; w = 2j * np.pi * f
def cap(c, esr, esl): return 1 / (w * c) + esr + w * esl
def par(*z): return 1 / sum(1 / k for k in z)
def harm(ipk, d, tr=15e-9):                        # rms of each harmonic of a trapezoid
    return np.abs(2 * ipk * d * np.sinc(n * d) * np.sinc(n * f0 * tr)) / np.sqrt(2)
limit = np.where(f < 500e3, 56 - 10 * np.log10(f / 150e3) / np.log10(500 / 150), np.where(f < 5e6, 56, 60))    # quasi-peak
LISN = par(50 + 0 * w, w * 50e-6) * 2               # plus and minus line in series
BULK = cap(100e-6, 0.35, 12e-9)                     # C46
def level(i5, i3, filt=None, extra=0, bulk=BULK, c5=2 * 1.6e-6, c3=1.6e-6):
    """filt = (inductor H, its parallel C, input ceramic F after bias, damping (C, ESR) or None); extra = more ceramic at U8"""
    loc5 = cap(c5 + extra, 3e-3, 1.0e-9); loc3 = cap(c3, 5e-3, 1.5e-9); t5 = 0.011 + w * 15e-9; t3 = 0.004 + w * 8e-9; feed = 0.012 + w * 30e-9
    out = 0
    for amps, d, own, wire, other in ((i5, 5.6 / 24, loc5, t5, t3 + loc3), (i3, 3.9 / 24, loc3, t3, t5 + loc5)):
        if filt:
            L, cp, ci, damp = filt
            zl = par(w * L + 0.03, cap(cp, 1, 1e-9)); ci_ = cap(ci, 3e-3, 1e-9)
            front = par(ci_, cap(*damp, 10e-9)) if damp else ci_
            to = zl + par(front, feed + LISN); share = par(front, feed + LISN) / to
        else:
            to = feed + LISN; share = LISN / to
        node = par(bulk, other, to); v = harm(amps, d) * own / (own + wire + node) * node * share
        if filt: v = v * LISN / (feed + LISN)
        out = out + np.abs(v) ** 2
    return 20 * np.log10(np.sqrt(out) / 2 / 1e-6)      # half on each line
def show(name, **k):
    r = []
    for i5, i3 in ((5, 1), (1.5, 0.7)):
        v = level(i5, i3, **k); m = limit - v; a = m.argmin()
        r.append(f'{v[0]:5.0f} dBuV at 0.4 MHz, worst margin {m[a]:6.1f} dB at {f[a] / 1e6:4.1f} MHz')
    print(f'{name:58} full load {r[0]} | Pi at 1.5 A {r[1]}')
if __name__ == '__main__':
    show('as designed')
    for L in (4.7e-6, 10e-6, 22e-6):
        show(f'filter {L * 1e6:.1f} uH + 2x 4.7 uF at the input', filt=(L, 8e-12, 6e-6, None))
    show('filter 10 uH + 2x 4.7 uF, 2x 4.7 uF more at U8', filt=(10e-6, 8e-12, 6e-6, None), extra=6e-6)
    show('filter 22 uH + 2x 4.7 uF, 2x 4.7 uF more at U8', filt=(22e-6, 12e-12, 6e-6, None), extra=6e-6)
    show('filter 10 uH + 4x 4.7 uF, 4x 4.7 uF more at U8', filt=(10e-6, 8e-12, 12e-6, None), extra=12e-6)
    show('CHOSEN: L3 10 uH, 2x 10 uF line side, 10 uF at U8 (2) and U9', filt=(10e-6, 12e-12, 10e-6, None), c5=10e-6, c3=5e-6)
    show('  the same, capacitors 40 % lower', filt=(8e-6, 12e-12, 6e-6, None), c5=6e-6, c3=3e-6)
