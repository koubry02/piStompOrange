#!/usr/bin/env python3
"""Trains the Pickup block's pickup finder: simulated guitars (pickups.py: strings, pick and pickup positions,
   playing styles; coils spread around the measured pickups, cables, tone and volume settings) through the
   block's own feature code (pso-routing.c built here), a small network from those features to the pickup's
   resonance, written to pickup_model.h.

   python3 scripts/pickup-test/train.py [--takes N] [--samples N]       (numpy; a few minutes on 4 cores)
"""
import argparse
import ctypes as C
import math
import multiprocessing as mp
import os
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pickups as P  # noqa: E402

RDIR = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso/routing")
SRC = os.path.join(RDIR, "pso-routing.c")
OUT = os.path.join(RDIR, "pickup_model.h")
FS = P.FS
NB = 13
SECONDS = 6.0


def coil_take(i):
    rng = np.random.default_rng(1000 + i)
    pos = float(rng.uniform(0.035, 0.18))
    hb = bool(rng.random() < 0.5)
    return P.performance(SECONDS, seed=5000 + i, pickup=pos, humbucker=hb).astype(np.float32), hb


def random_pickup(rng):
    """a pickup and its load, spread around the measured ones"""
    if rng.random() < 0.12:
        return dict(active=True, f0=float(rng.uniform(3500, 7500)), q=float(rng.uniform(0.6, 1.3)))
    L = float(np.exp(rng.uniform(math.log(1.8), math.log(12))))
    return dict(active=False, L=L, R=float(L * rng.uniform(1700, 3200)), f_unl=float(rng.uniform(4500, 11000)),
                q_unl=float(rng.uniform(2.0, 5.5)), pot=float(rng.choice([250e3, 500e3])),
                cap=float(rng.choice([22e-9, 47e-9])), cable=float(rng.uniform(120, 1300)),
                tone=float(1.0 if rng.random() < 0.6 else rng.uniform(0.4, 1.0)),
                volume=float(1.0 if rng.random() < 0.8 else rng.uniform(0.7, 1.0)))


def pickup_response(pk, f):
    if pk["active"]:
        return P.resonance(pk["f0"], pk["q"], f)
    P.TYPES["_t"] = dict(L=pk["L"], R=pk["R"], f_unl=pk["f_unl"], q_unl=pk["q_unl"], pot=pk["pot"], cap=pk["cap"])
    return P.response("_t", f, cable_pf=pk["cable"], tone=pk["tone"], volume=pk["volume"])


FIT_F = np.geomspace(200, 12000, 80)
GRID_F0 = np.geomspace(900, 13000, 300)
GRID_Q = np.linspace(0.45, 4.2, 60)
_M = None


def label(pk):
    """the resonance (f0, Q) closest to this pickup's response"""
    global _M
    if _M is None:
        M = np.array([[20 * np.log10(np.abs(P.resonance(f0, q, FIT_F))) for q in GRID_Q] for f0 in GRID_F0])
        _M = M.reshape(-1, len(FIT_F))
        _M = _M - _M.mean(1, keepdims=True)
    h = 20 * np.log10(np.abs(pickup_response(pk, FIT_F)))
    h = h - h.mean()
    e = ((_M - h) ** 2).mean(1)
    i = int(np.argmin(e))
    return GRID_F0[i // len(GRID_Q)], GRID_Q[i % len(GRID_Q)]


_lib = None


def features(x):
    global _lib
    if _lib is None:
        so = os.path.join(tempfile.mkdtemp(), "r.so")
        subprocess.run(["gcc", "-O2", "-fPIC", "-shared", "-o", so, SRC, "-lm"], check=True)
        _lib = C.CDLL(so)
        _lib.pso_pickup_features.argtypes = [C.POINTER(C.c_float), C.c_uint, C.c_double, C.POINTER(C.c_float)]
    out = (C.c_float * (2 * NB))()
    x = np.ascontiguousarray(x, dtype=np.float32)
    ok = _lib.pso_pickup_features(x.ctypes.data_as(C.POINTER(C.c_float)), len(x), FS, out)
    return np.array(out[:]) if ok else None


_bank = None


def sample(args):
    j, seed = args
    rng = np.random.default_rng(seed)
    x, _hb = _bank[j]
    pk = random_pickup(rng)
    n = 1 << int(math.ceil(math.log2(len(x) + 4096)))
    f = np.fft.rfftfreq(n, 1 / FS)
    y = np.fft.irfft(np.fft.rfft(x, n) * pickup_response(pk, np.maximum(f, 1e-3)), n)[: len(x)]
    y *= rng.uniform(0.05, 0.6) / (np.max(np.abs(y)) + 1e-12)
    y += rng.standard_normal(len(y)) * 10 ** rng.uniform(-5.5, -4)      # hiss
    feat = features(y.astype(np.float32))
    if feat is None:
        return None
    f0, q = label(pk)
    return feat, math.log2(f0 / 3000), math.log(q)


def init(bank):
    global _bank
    _bank = bank


def train(X, Y, Xv, Yv, hid=32, epochs=3000, seed=0):
    rng = np.random.default_rng(seed)
    mu, sd = X.mean(0), X.std(0) + 1e-6
    Xn, Xvn = (X - mu) / sd, (Xv - mu) / sd
    W1 = rng.standard_normal((hid, X.shape[1])) * (1 / math.sqrt(X.shape[1]))
    b1 = np.zeros(hid)
    W2 = rng.standard_normal((2, hid)) * (1 / math.sqrt(hid))
    b2 = Y.mean(0).copy()
    params = [W1, b1, W2, b2]
    m = [np.zeros_like(p) for p in params]
    v = [np.zeros_like(p) for p in params]
    wq = np.array([1.0, 0.3])          # the frequency matters most
    best = (1e9, None)
    lr = 3e-3
    for ep in range(epochs):
        idx = rng.permutation(len(Xn))
        for s in range(0, len(idx), 256):
            b = idx[s:s + 256]
            xb, yb = Xn[b], Y[b]
            h = np.tanh(xb @ W1.T + b1)
            o = h @ W2.T + b2
            g = 2 * (o - yb) * wq / len(b)
            gW2 = g.T @ h
            gb2 = g.sum(0)
            gh = g @ W2 * (1 - h * h)
            gW1 = gh.T @ xb + 1e-4 * W1
            gb1 = gh.sum(0)
            for i, (p, gp) in enumerate(zip(params, [gW1, gb1, gW2, gb2])):
                m[i] = 0.9 * m[i] + 0.1 * gp
                v[i] = 0.999 * v[i] + 0.001 * gp * gp
                p -= lr * (m[i] / (1 - 0.9 ** (ep + 1))) / (np.sqrt(v[i] / (1 - 0.999 ** (ep + 1))) + 1e-8)
        if ep % 50 == 0 or ep == epochs - 1:
            ov = np.tanh(Xvn @ W1.T + b1) @ W2.T + b2
            ev = np.abs(ov[:, 0] - Yv[:, 0])
            score = np.median(ev) + (ev > 0.25).mean()
            if score < best[0]:
                best = (score, [p.copy() for p in params])
            if ep % 500 == 0:
                print("  epoch %4d: validation median %.3f octave, within a quarter %.0f%%" % (ep, np.median(ev), 100 * (ev <= 0.25).mean()), flush=True)
            if ep == epochs // 2:
                lr /= 3
    return mu, sd, best[1]


def write(mu, sd, params, note):
    W1, b1, W2, b2 = params
    fl = lambda a: ", ".join("%.7gf" % x for x in a)  # noqa: E731
    with open(OUT, "w") as f:
        f.write("/* The Pickup block's pickup finder, written by scripts/pickup-test/train.py: %s. */\n" % note)
        f.write("#define PK_HID %d\n" % len(b1))
        f.write("static const float PK_MU[PK_NFEAT] = { %s };\n" % fl(mu))
        f.write("static const float PK_SD[PK_NFEAT] = { %s };\n" % fl(sd))
        f.write("static const float PK_W1[PK_HID][PK_NFEAT] = {\n%s };\n" % ",\n".join("    { %s }" % fl(r) for r in W1))
        f.write("static const float PK_B1[PK_HID] = { %s };\n" % fl(b1))
        f.write("static const float PK_W2[2][PK_HID] = {\n%s };\n" % ",\n".join("    { %s }" % fl(r) for r in W2))
        f.write("static const float PK_B2[2] = { %s };\n" % fl(b2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--takes", type=int, default=240)
    ap.add_argument("--samples", type=int, default=12000)
    ap.add_argument("--cache", default=os.environ.get("PICKUP_CACHE", os.path.join(tempfile.gettempdir(), "pickup-train")))
    a = ap.parse_args()
    os.makedirs(a.cache, exist_ok=True)
    cf = os.path.join(a.cache, "data-%d-%d.npz" % (a.takes, a.samples))
    if os.path.exists(cf):
        d = np.load(cf)
        X, Y, T = d["X"], d["Y"], d["T"]
    else:
        print("simulating %d takes of playing..." % a.takes, flush=True)
        with mp.Pool(4) as pool:
            bank = pool.map(coil_take, range(a.takes))
        print("through %d random pickups..." % a.samples, flush=True)
        jobs = [(i % a.takes, 77 + i) for i in range(a.samples)]
        with mp.Pool(4, initializer=init, initargs=(bank,)) as pool:
            res = pool.map(sample, jobs, chunksize=64)
        keep = [(r, j[0]) for r, j in zip(res, jobs) if r is not None]
        X = np.array([r[0] for r, _ in keep])
        Y = np.array([[r[1], r[2]] for r, _ in keep])
        T = np.array([t for _, t in keep])
        np.savez(cf, X=X, Y=Y, T=T)
    # held out: whole takes the network never saw (other playing, positions)
    val = T % 6 == 0
    print("training on %d, checking on %d (unseen takes)" % ((~val).sum(), val.sum()), flush=True)
    mu, sd, params = train(X[~val], Y[~val], X[val], Y[val])
    W1, b1, W2, b2 = params
    ov = np.tanh(((X[val] - mu) / sd) @ W1.T + b1) @ W2.T + b2
    ev = np.abs(ov[:, 0] - Y[val][:, 0])
    eq = np.abs(np.exp(ov[:, 1]) - np.exp(Y[val][:, 1]))
    note = "%d simulated guitars; unseen ones: median error %.2f octave, %.0f%% within a quarter octave, Q within %.2f" % (
        len(X), np.median(ev), 100 * (ev <= 0.25).mean(), np.median(eq))
    print(note)
    write(mu, sd, params, note)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
