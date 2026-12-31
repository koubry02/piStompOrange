#!/usr/bin/env python3
"""How often the looper ends a loop on the right bar (loopend.h), on real playing: GuitarSet's accompaniment takes (180,
six players), cut to 1, 2, 4 and 8 bars at the marked bar lines, the last sound ringing out, with the button pressed
  late      0.3 to 2.5 s after the music (a phone), up to 0.8 s of silence before the first note
  prompt    on the bar line, give or take 50 ms (a foot)
  closing   after a last strike on the next one
Right: within 2 % of the length played. Usage: eval_end.py <GuitarSet dir (pickup/, ann/)> [--players 4,5]"""
import argparse
import ctypes as C
import os
import subprocess
import sys
import tempfile
from multiprocessing import Pool

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../band-test"))
import data  # noqa: E402

FS = 48000


def library(path):
    lib = C.CDLL(path)
    lib.lp_end.argtypes = [C.POINTER(C.c_float), C.c_uint, C.c_float, C.c_double, C.c_int, C.c_int, C.c_double, C.POINTER(C.c_double)]
    return lib


def strikes(x):
    """note starts, in samples (rise of the level over 10 ms)"""
    hop = 240
    m = len(x) // hop
    r = np.sqrt((np.diff(x[:m * hop], prepend=0).reshape(m, hop) ** 2).mean(1))
    e = np.log(r / (np.sort(r)[-m // 50:].mean() + 1e-9) + 0.03)
    f = np.maximum(0, e - np.concatenate([[e[0]] * 2, e[:-2]]))
    th = 0.22 * np.sort(f)[-max(1, m // 200):].mean()
    return np.array([i * hop for i in range(1, m - 1) if f[i] > th and f[i] >= f[i - 1] and f[i] > f[i + 1]])


def ring(y, nt, rng):
    """the last sound's own partials, dying away for nt samples"""
    n = 8192
    g = y[-n:] if len(y) >= n else np.pad(y, (n - len(y), 0))
    w = np.hanning(n)
    X = np.fft.rfft(g * w)
    m = np.abs(X)
    pk = np.nonzero((m[1:-1] > m[:-2]) & (m[1:-1] >= m[2:]))[0] + 1
    t, r, d = np.arange(nt) / FS, np.zeros(nt), rng.uniform(0.15, 0.8)
    for q in pk[np.argsort(-m[pk])[:40]]:
        fr = q * FS / n
        r += 2 * m[q] / w.sum() * np.cos(2 * np.pi * fr * (t + n / 2 / FS) + np.angle(X[q])) * np.exp(-t * (1 + fr / 2500) / d)
    r *= min(1, np.sqrt((y[-1200:] ** 2).mean()) / (np.sqrt((r[:1200] ** 2).mean()) + 1e-9))
    q = min(960, nt)
    return np.concatenate([y[:-q], y[-q:] * np.linspace(1, 0, q) + r[:q] * np.linspace(0, 1, q), r[q:]])


def takes(it, rng):
    x, db = data.read_wav(it["wav"]), it["downbeats"]
    on = strikes(x)

    def edge(t):
        c = on[(on > (t - 0.13) * FS) & (on < (t + 0.07) * FS)]
        return (max(0, int(c[0] - 0.012 * FS)) if len(c) else max(0, int((t - 0.02) * FS))), len(c) > 0
    for bars in (1, 2, 4, 8):
        c = [i for i in range(len(db) - bars) if edge(db[i])[1]]
        for i in ((c[0], c[len(c) // 2]) if len(c) > 1 else c):
            a0, (b0, struck) = edge(db[i])[0], edge(db[i + bars])
            for mode in ("late", "prompt", "closing"):
                if mode == "closing" and not struck:
                    continue
                y = x[a0:b0 + (int(0.15 * FS) if mode == "closing" else 0)].astype(np.float64)
                tail = {"late": rng.uniform(0.3, 2.5), "prompt": max(0, 0.02 + rng.normal(0, 0.05)), "closing": rng.uniform(0.1, 1.2)}[mode]
                if tail > 0.001:
                    y = ring(y, int(tail * FS), rng)
                lead = rng.uniform(0, 0.8) if mode == "late" else 0
                y = np.concatenate([np.zeros(int(lead * FS)), y]) + rng.normal(0, 2e-4, len(y) + int(lead * FS))
                yield mode, bars, db[i + bars] - db[i], int(lead * FS), y.astype(np.float32)


def job(a):
    i, it, so = a
    lib, out = library(so), []
    for mode, bars, T, lead, y in takes(it, np.random.default_rng(i)):
        st = np.repeat(y[:, None], 2, 1).ravel().copy()
        bpm, r = 240.0 * bars / T, (C.c_double * 4)()
        row = [mode, bars]
        for beat, nb, hint in ((0, 0, 0), (0, bars, 0), (0, 0, bpm), (60 / bpm * FS, 0, 0)):
            ok = lib.lp_end(st.ctypes.data_as(C.POINTER(C.c_float)), len(y), FS, beat, 0, nb, hint, r)
            row.append(bool(ok) and abs(r[1] / FS / T - 1) < 0.02)
        out.append(row)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("gset"); ap.add_argument("--players", default="4,5")
    a = ap.parse_args()
    so = os.path.join(tempfile.mkdtemp(), "looper.so")
    subprocess.run(["gcc", "-O2", "-fPIC", "-shared", "-o", so, os.path.join(HERE, "shim.c"), "-lm"], check=True)
    pl = [int(v) for v in a.players.split(",")]
    its = [it for it in data.guitarset(a.gset, ("comp",)) if int(it["name"].split()[1][:2]) in pl]
    with Pool() as p:
        R = sum(p.imap(job, [(i, it, so) for i, it in enumerate(its)]), [])
    names = ("from the playing", "bars set", "near the preset's tempo", "a beat heard")
    print("%d takes, players %s" % (len(R), a.players))
    for j, nm in enumerate(names):
        print("%-24s %5.1f %%  |  %s  |  %s" % (nm, 100 * np.mean([r[2 + j] for r in R]),
              "  ".join("%s %.0f" % (m, 100 * np.mean([r[2 + j] for r in R if r[0] == m])) for m in ("late", "prompt", "closing")),
              "  ".join("%d bars %.0f" % (b, 100 * np.mean([r[2 + j] for r in R if r[1] == b])) for b in (1, 2, 4, 8))))


if __name__ == "__main__":
    main()
