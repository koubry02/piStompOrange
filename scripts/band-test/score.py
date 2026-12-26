"""Beat tracking scores (as in the MIR literature): F-measure with a 70 ms window, tempo Acc1 (within 4 %) and Acc2
(also at half, double, third, triple), and how long until the band plays."""
import numpy as np


def f_measure(est, ref, win=0.07):
    est, ref = np.asarray(est), np.asarray(ref)
    if len(est) == 0 or len(ref) == 0:
        return 0.0
    used = np.zeros(len(ref), bool); hit = 0
    for e in est:
        d = np.abs(ref - e); d[used] = 9
        i = int(np.argmin(d))
        if d[i] <= win:
            used[i] = True; hit += 1
    p, r = hit / len(est), hit / len(ref)
    return 0.0 if hit == 0 else 2 * p * r / (p + r)


def acc(bpm, ref):
    if bpm <= 0:
        return False, False
    a1 = abs(bpm - ref) <= 0.04 * ref
    a2 = any(abs(bpm - ref * k) <= 0.04 * ref * k for k in (1, 0.5, 2, 1 / 3, 3))
    return a1, a2
