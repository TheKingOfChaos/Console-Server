"""Is the 24 V input filter (L3, C301, C302) stable with the two converters, and what does plugging in the supply do?

    python3 tools/filter_check.py

1. Middlebrook: the filter's output impedance must stay well below the converters' negative input resistance.
2. Plug-in: a hard 24 / 26 V step through the cable, time stepped, against the surge diode's clamp and the part ratings.
Values: 10 uF 50 V X7R 1210 taken as 5 uF at 24 V bias; C46 100 uF, 0.35 ohm; SRP7028A 10 uH, 60 mohm.
"""
import numpy as np
L3, RL, CL, C46, ESR = 10e-6, 0.06, 5e-6, 100e-6, 0.35
f = np.logspace(2, 6.5, 6000); w = 2j * np.pi * f
par = lambda *z: 1 / sum(1 / k for k in z)


def zout(cable, rs, c46=C46, esr=ESR, nin=2):
    line = par(rs + w * cable, 0.003 + 1 / (w * CL * nin))
    return np.abs(par(line + RL + w * L3, esr + 1 / (w * c46), 0.003 + 1 / (w * 3 * CL)))


print('1. filter output impedance, peak')
for vin in (20, 24, 26):
    p = (5.09 * 5 + 3.3) / 0.9; rin = vin ** 2 / p
    worst = max((zout(c * 1e-6, r).max(), c, r) for c in (0.2, 1, 2, 5, 10) for r in (0.05, 0.2))
    aged = max(zout(c * 1e-6, r, 50e-6, 1.5).max() for c in (0.2, 1, 2, 5, 10) for r in (0.05, 0.2))
    print(f'   {vin} V: {worst[0]:.2f} ohm (cable {worst[1]} uH), C46 worn out {aged:.2f} ohm; converters {rin:.1f} ohm; margin {20 * np.log10(rin / worst[0]):.0f} / {20 * np.log10(rin / aged):.0f} dB')


def plug(v, cable, rs, nin=2, l3=L3, dt=2e-9, T=4e-4):
    """source - cable - [C line, TVS] - L3 - [C46, 3 ceramics]; ideal contact, diodes D17/Q2 block reverse current"""
    i = il = vc = vo = v46 = 0.0; pk = [0, 0, 0]; i2t = 0
    for _ in range(int(T / dt)):
        itvs = max(0, (vc - 28.9) / 1.4)                    # SMAJ26A: 28.9 V breakdown, 42.1 V at 9.5 A
        i = max(0, i + dt * (v - 0.6 - vc - rs * i) / cable)
        if nin: vc += dt * (i - il - itvs) / (CL * nin)
        else: vc = vo
        il = il + dt * (vc - vo - RL * il) / l3 if nin else i - itvs
        i46 = (vo - v46) / ESR; vo += dt * (il - i46) / (3 * CL); v46 += dt * i46 / C46
        pk = [max(pk[0], vc), max(pk[1], vo), max(pk[2], i)]; i2t += i * i * dt
    return pk + [i2t]


print('2. plug-in: peak V at the line capacitors (50 V parts), at the converters (60 V; LM317 43 V), peak A, I2t (F2 opens at 0.506)')
for v in (24, 26):
    for cable, rs in ((0.6e-6, 0.08), (2e-6, 0.1), (5e-6, 0.15)):
        a = plug(v, cable, rs)
        print(f'   {v} V, cable {cable * 1e6:.1f} uH: {a[0]:.1f} V, {a[1]:.1f} V, {a[2]:.0f} A, {a[3]:.3f} A2s')
