#!/usr/bin/env python3
"""Electric guitar pickups as circuits, and strings played through them: the ground truth the Pickup block
   (userpatches/overlay/rootfs/usr/lib/pso/routing/pickup.h) is designed from and tested against.

   Pickup types: medians of the UIUC Physics 406 pickup measurements (338 real pickups: inductance at 1 kHz,
   DC resistance, the unloaded resonance and its Q, which gives the coil's self-capacitance and its eddy-current
   loss), with the vintage single coil from Planet Z's measurements (1.8 to 2.5 H).
   Load: volume and tone pots (full up), tone capacitor, cable, amp input.

   python3 scripts/pickup-test/pickups.py      prints each type's loaded resonance (the table in pickup.h)
"""
import math

import numpy as np

FS = 48000

# name: inductance H, DC resistance ohm, unloaded resonance Hz, unloaded Q, pots ohm, tone cap F
TYPES = {
    "single":     dict(L=2.4, R=6000, f_unl=9500, q_unl=4.5, pot=250e3, cap=47e-9),
    "hot single": dict(L=3.4, R=7100, f_unl=7400, q_unl=4.0, pot=250e3, cap=47e-9),
    "p90":        dict(L=7.9, R=8100, f_unl=5400, q_unl=2.8, pot=500e3, cap=22e-9),
    "humbucker":  dict(L=4.8, R=8000, f_unl=6600, q_unl=3.4, pot=500e3, cap=22e-9),
    "hot humbucker": dict(L=10.1, R=16000, f_unl=5600, q_unl=2.9, pot=500e3, cap=22e-9),
}
ORDER = ["single", "hot single", "p90", "humbucker", "hot humbucker", "active"]
# an active pickup (EMG style): a low-impedance coil and a preamp, a broad gentle peak, little load effect
ACTIVE = dict(f0=5200.0, q=0.9)


def response(kind, f, cable_pf=500.0, rin=1e6, tone=1.0, volume=1.0):
    """complex response of a pickup with its load at frequencies f (Hz)"""
    f = np.asarray(f, dtype=float)
    s = 2j * np.pi * f
    if kind == "active":
        w0 = 2 * np.pi * ACTIVE["f0"]
        return 1 / (s * s / w0 ** 2 + s / (w0 * ACTIVE["q"]) + 1)
    p = kind if isinstance(kind, dict) else TYPES[kind]
    L, R = p["L"], p["R"]
    cs = 1 / ((2 * np.pi * p["f_unl"]) ** 2 * L)            # self-capacitance from the unloaded resonance
    rp = p["q_unl"] * math.sqrt(L / cs)                     # eddy-current loss as a parallel resistance
    zs = R + s * L
    vol = p["pot"]
    rtone = p["pot"] * tone + 1.0                           # tone at 10: the whole pot in series with the cap
    y = s * cs + 1 / rp + s * cable_pf * 1e-12 + 1 / rin + 1 / (rtone + 1 / (s * p["cap"]))
    if volume >= 0.999:
        y = y + 1 / vol
        return (1 / y) / (zs + 1 / y)
    # volume turned down: a divider with the pot's top part in series
    rtop, rbot = vol * (1 - volume), vol * volume
    yl = s * cable_pf * 1e-12 + 1 / rin
    zbot = 1 / (1 / rbot + yl)
    ycoil = s * cs + 1 / rp + 1 / (rtone + 1 / (s * p["cap"])) + 1 / (rtop + zbot)
    vnode = (1 / ycoil) / (zs + 1 / ycoil)
    return vnode * zbot / (rtop + zbot)


def resonance(f0, q, f):
    s = 2j * np.pi * np.asarray(f, dtype=float)
    w0 = 2 * np.pi * f0
    return 1 / (s * s / w0 ** 2 + s / (w0 * q) + 1)


def fit2(kind, **load):
    """the second-order resonance (f0, Q) closest to a pickup's loaded response, 200 Hz to 12 kHz"""
    f = np.geomspace(200, 12000, 120)
    h = 20 * np.log10(np.abs(response(kind, f, **load)))
    best = None
    for f0 in np.geomspace(1000, 12000, 400):
        for q in np.linspace(0.5, 4.0, 71):
            m = 20 * np.log10(np.abs(resonance(f0, q, f)))
            d = h - m
            e = np.mean((d - d.mean()) ** 2)
            if best is None or e < best[0]:
                best = (e, f0, q)
    return best[1], best[2], math.sqrt(best[0])


# ---------------------------------------------------------------- strings
SCALE = 0.648  # metres
OPEN = [82.41, 110.0, 146.83, 196.0, 246.94, 329.63]
POS = {"neck": 0.155, "middle": 0.098, "bridge": 0.042}     # distance from the bridge / scale (Strat-like)
COIL_GAP = 0.018 / SCALE                                    # a humbucker's two coils


def note(f0, dur, pick=0.13, pickup=0.098, humbucker=False, rng=None, level=1.0, mute=False, soft=0.0):
    """a plucked string as the pickup's coil sees it (string velocity over the pickup), before the circuit.
       soft: a finger or a worn pick rounds the pluck (the higher harmonics start weaker)"""
    rng = rng or np.random.default_rng()
    n = int(dur * FS)
    t = (np.arange(n) / FS).astype(np.float32)
    B = 0.00008 * rng.uniform(0.5, 2)  # inharmonicity
    k = np.arange(1, 400)
    fk = f0 * k * np.sqrt(1 + B * k * k)
    k, fk = k[fk < 0.45 * FS], fk[fk < 0.45 * FS]
    a = np.sin(k * np.pi * pick) / (k * k) * np.exp(-k * soft)
    if humbucker:
        sense = 0.5 * (np.sin(k * np.pi * (pickup - COIL_GAP / 2)) + np.sin(k * np.pi * (pickup + COIL_GAP / 2)))
    else:
        sense = np.sin(k * np.pi * pickup)
    sense = sense * np.sinc(k * 0.012 / SCALE)              # the coil's own width
    amp = a * sense * k                                     # velocity: k times the displacement
    tau = (0.25 if mute else rng.uniform(1.5, 3.5)) / (1 + 0.0009 * fk ** 1.2 * (4 if mute else 1))
    y = np.zeros(n, dtype=np.float32)
    for i in range(0, len(k), 32):                          # harmonics in groups (memory)
        sl = slice(i, i + 32)
        ph = rng.uniform(0, 2 * np.pi, len(k[sl])).astype(np.float32)
        y += (amp[sl, None].astype(np.float32) * np.exp(-t[None, :] / tau[sl, None].astype(np.float32))
              * np.sin(2 * np.pi * fk[sl, None].astype(np.float32) * t[None, :] + ph[:, None])).sum(0)
    att = np.minimum(1, t / 0.002)
    return level * y * att


def performance(seconds=12.0, seed=1, pickup="middle", humbucker=False):
    """notes, double stops and strummed chords, as one coil sees them (pickup: a name in POS or a fraction)"""
    rng = np.random.default_rng(seed)
    out = np.zeros(int(seconds * FS) + FS)
    t = 0.0
    p = POS[pickup] if isinstance(pickup, str) else float(pickup)
    soft = rng.choice([0.0, 0.004, 0.01, 0.025])
    while t < seconds:
        kind = rng.choice(["note", "chord", "dyad"], p=[0.5, 0.3, 0.2])
        dur = rng.uniform(0.25, 1.6)
        lv = rng.uniform(0.3, 1.0)
        mute = rng.random() < 0.15
        strings = [rng.integers(0, 6)] if kind == "note" else (list(range(rng.integers(0, 2), 6)) if kind == "chord" else [rng.integers(0, 4)] * 1)
        if kind == "dyad":
            strings = [strings[0], strings[0] + 1]
        i0 = int(t * FS)
        for j, s in enumerate(strings):
            fret = rng.integers(0, 13)
            f = OPEN[s] * 2 ** (fret / 12)
            off = int(j * rng.uniform(0.004, 0.015) * FS)   # a strum
            x = note(f, dur + 0.5, pick=rng.uniform(0.08, 0.2), pickup=p, humbucker=humbucker, rng=rng, level=lv, mute=mute,
                     soft=soft)
            a, b = i0 + off, min(len(out), i0 + off + len(x))
            out[a:b] += x[: b - a]
        t += dur
    return out[: int(seconds * FS)]


def through(kind, x, **load):
    """a coil signal through a pickup's circuit (frequency domain, long enough not to wrap)"""
    n = 1 << int(math.ceil(math.log2(len(x) + 4096)))
    X = np.fft.rfft(x, n)
    f = np.fft.rfftfreq(n, 1 / FS)
    H = response(kind, np.maximum(f, 1e-3), **load)
    y = np.fft.irfft(X * H, n)[: len(x)]
    return y / (np.max(np.abs(y)) + 1e-12) * 0.5


def humbucking(kind):
    return kind in ("humbucker", "hot humbucker", "active")


if __name__ == "__main__":
    print("loaded resonance of each type (500 pF cable, 1 MOhm input, volume and tone up):")
    for k in ORDER:
        if k == "active":
            print("  %-14s f0 %5.0f Hz  Q %.2f" % (k, ACTIVE["f0"], ACTIVE["q"]))
            continue
        f0, q, rms = fit2(k)
        print("  %-14s f0 %5.0f Hz  Q %.2f   (second-order fit within %.2f dB)" % (k, f0, q, rms))
    for c in (150, 1000):
        print("cable %d pF:" % c, ", ".join("%s %.0f" % (k, fit2(k, cable_pf=c)[0]) for k in ORDER[:5]))
