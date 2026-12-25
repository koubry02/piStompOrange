#!/usr/bin/env python3
"""Fits the Pickup block's Acoustic filters to the measured acoustic body (guitarset_body.txt): a high-pass, a
   cascade of peaking filters and a high shelf, written to pickup_body.h.
   python3 scripts/pickup-test/fit_body.py
"""
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso/routing/pickup_body.h")
FS = 48000.0
NPEAK = 10


def rbj(kind, f, q, db):
    A = 10 ** (db / 40)
    w = 2 * math.pi * f / FS
    c, s = math.cos(w), math.sin(w)
    al = s / (2 * q)
    if kind == "peak":
        b = [1 + al * A, -2 * c, 1 - al * A]
        a = [1 + al / A, -2 * c, 1 - al / A]
    elif kind == "hshelf":
        r = 2 * math.sqrt(A) * al
        b = [A * ((A + 1) + (A - 1) * c + r), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - r)]
        a = [(A + 1) - (A - 1) * c + r, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - r]
    else:  # high-pass
        b = [(1 + c) / 2, -(1 + c), (1 + c) / 2]
        a = [1 + al, -2 * c, 1 - al]
    return np.array(b) / a[0], np.array(a) / a[0]


def mag_db(sec, f):
    b, a = sec
    z = np.exp(-1j * 2 * np.pi * f / FS)
    return 20 * np.log10(np.abs((b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z)))


def response(p, f):
    hp_f, sh_f, sh_db = p[0], p[1], p[2]
    r = mag_db(rbj("hp", hp_f, 0.7, 0), f) + mag_db(rbj("hshelf", sh_f, 0.7, sh_db), f)
    for i in range(NPEAK):
        pf, pq, pg = p[3 + 3 * i: 6 + 3 * i]
        r = r + mag_db(rbj("peak", pf, pq, pg), f)
    return r


def main():
    d = np.loadtxt(os.path.join(HERE, "guitarset_body.txt"))
    f, target, spread = d[:, 0], d[:, 1], d[:, 2]
    m = (f >= 63) & (f <= 9500)
    f, target, spread = f[m], target[m], spread[m]
    target = np.minimum(target, 9.0)             # the top: brighter than any pickup, short of harsh
    w = 1 / (1 + spread / 4)                     # trust the bands the takes agree on
    rng = np.random.default_rng(3)
    # start: peaks where the curve stands out
    peaks = [(105, 4, 12), (200, 4, 12), (1100, 4, 5), (1800, 4, 4), (2300, 4, 4), (640, 3, -5), (4000, 2, 3),
             (160, 3, 3), (320, 3, 2), (900, 3, -1)]
    p = np.array([80, 4500, 8] + [v for pk in peaks for v in pk], dtype=float)

    def err(p):
        r = response(p, f)
        e = r - target
        return float(np.sqrt(np.sum(w * (e - np.sum(w * e) / np.sum(w)) ** 2) / np.sum(w)))

    lo = np.array([40, 2000, 0] + [60, 0.7, -12] * NPEAK, dtype=float)
    hi = np.array([110, 8000, 12] + [9000, 12, 16] * NPEAK, dtype=float)
    best = err(p)
    step = (hi - lo) * 0.05
    for it in range(30000):
        i = rng.integers(len(p))
        q = p.copy()
        if i >= 3 and (i - 3) % 3 == 0:
            q[i] *= math.exp(rng.normal(0, 0.06))
        else:
            q[i] += rng.normal(0, step[i])
        q = np.clip(q, lo, hi)
        e = err(q)
        if e < best:
            p, best = q, e
        if it % 10000 == 9999:
            step *= 0.5
    r = response(p, f)
    off = np.sum(w * (r - target)) / np.sum(w)
    print("fit within %.2f dB rms (weighted), 63 Hz to 9.5 kHz" % best)
    for ff, t, rr in zip(f[::3], target[::3], (r - off)[::3]):
        print("  %6.0f Hz  measured %+5.1f  filters %+5.1f" % (ff, t, rr))
    with open(OUT, "w") as o:
        o.write("/* The Pickup block's Acoustic body, fitted by scripts/pickup-test/fit_body.py to an acoustic guitar as a\n"
                " * microphone hears it (median of GuitarSet's 360 takes, mic against pickup); within %.1f dB. */\n" % best)
        o.write("#define PK_BODY_HP %.2f\n#define PK_BODY_SHELF_F %.1f\n#define PK_BODY_SHELF_DB %.2f\n" % (p[0], p[1], p[2]))
        o.write("#define PK_BODY %d\n" % NPEAK)
        o.write("static const double PK_BODY_F[PK_BODY] = { %s };\n" % ", ".join("%.1f" % p[3 + 3 * i] for i in range(NPEAK)))
        o.write("static const double PK_BODY_Q[PK_BODY] = { %s };\n" % ", ".join("%.3f" % p[4 + 3 * i] for i in range(NPEAK)))
        o.write("static const double PK_BODY_DB[PK_BODY] = { %s };\n" % ", ".join("%.2f" % p[5 + 3 * i] for i in range(NPEAK)))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
