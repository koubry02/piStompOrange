#!/usr/bin/env python3
"""The band's drummer, trained on real drummers: the Groove MIDI Dataset (Magenta, CC BY 4.0: 1,150 performances,
13.6 hours, by ten drummers on an electronic kit, with the tempo and style of each).

What it learns: how a drummer plays a written bar. The input is a bar as the band's style writes it (which drums hit
on which sixteenth), how hard the guitarist is playing (0..1) and the kind of music; the output, for every drum and
sixteenth, whether a hit is there (ghost notes, an extra hi-hat, a kick pushed a sixteenth), how hard, and how far
ahead or behind the grid it lands. Training pairs come from the real bars: the bar played (the target) and a reduced
copy of it as a score (the loud hits, some left out), so the network learns to put back what a drummer adds.

Usage: train_drummer.py <groove dir (with info.csv)> <out drummer.bin> [epochs]
Writes the weights for jam/drummer.h (pso-jam reads /usr/share/pso/jam/drummer.bin) and prints the held-out scores.
Needs numpy and mido.
"""
import csv
import os
import struct
import sys

import numpy as np
import mido

STEPS = 16
# the nine drum classes of the Groove MIDI paper, from General MIDI notes
CLASSES = ("kick", "snare", "hhc", "hho", "tom_low", "tom_mid", "tom_high", "crash", "ride")
PITCH = {36: 0, 35: 0, 38: 1, 40: 1, 37: 1, 39: 1, 42: 2, 22: 2, 44: 2, 46: 3, 26: 3, 43: 4, 58: 4, 41: 4,
         47: 5, 45: 5, 50: 6, 48: 6, 49: 7, 52: 7, 55: 7, 57: 7, 51: 8, 59: 8, 53: 8}
NC = len(CLASSES)
# the kinds of music the network tells apart (the dataset's styles, grouped); pso-jam's styles name one each
GROUPS = ("rock", "funk", "jazz", "latin", "hiphop", "soul", "punk", "country", "pop", "reggae")
GROUP_OF = {"rock": 0, "funk": 1, "jazz": 2, "latin": 3, "afrocuban": 3, "hiphop": 4, "soul": 5, "gospel": 5,
            "neworleans": 5, "blues": 5, "punk": 6, "country": 7, "pop": 8, "dance": 8, "reggae": 9, "afrobeat": 9,
            "highlife": 9, "middleeastern": 3}
NG = len(GROUPS)
NIN, NH, NOUT = NC * STEPS + 1 + NG, 128, 3 * NC * STEPS
MAGIC = b"PSODRUM1"


def bars_of(path, bpm):
    """A performance as bars: hits (velocity 0..1, 0 = none) and offsets (fraction of a sixteenth, -0.5..0.5)."""
    mid = mido.MidiFile(path)
    t, notes = 0.0, []
    for msg in mid:                       # iterating a MidiFile gives times in seconds, tempo changes applied
        t += msg.time
        if msg.type == "note_on" and msg.velocity > 0 and msg.note in PITCH:
            notes.append((t, PITCH[msg.note], msg.velocity / 127.0))
    if not notes:
        return []
    step = 60.0 / bpm / 4
    nbars = int(notes[-1][0] / (step * STEPS)) + 1
    vel = np.zeros((nbars, NC, STEPS), np.float32)
    off = np.zeros((nbars, NC, STEPS), np.float32)
    for tt, c, v in notes:
        k = int(round(tt / step))
        b, s = divmod(k, STEPS)
        if b >= nbars:
            continue
        if v > vel[b, c, s]:
            vel[b, c, s] = v
            off[b, c, s] = (tt - k * step) / step
    keep = vel.reshape(nbars, -1).max(1) > 0
    return [(vel[i], off[i]) for i in range(nbars) if keep[i]]


def score_of(vel, rng):
    """The bar as a style would write it: each drum's louder hits (ghosts gone), a few of them left out."""
    sc = np.zeros_like(vel)
    for c in range(NC):
        v = vel[c]
        if v.max() <= 0:
            continue
        loud = v >= 0.5 * v.max()
        drop = rng.random(STEPS) < (0.12 if c in (0, 1) else 0.25)
        sc[c] = (loud & ~drop).astype(np.float32)
    return sc


def features(score, intensity, group):
    x = np.zeros(NIN, np.float32)
    x[:NC * STEPS] = score.reshape(-1)
    x[NC * STEPS] = intensity
    x[NC * STEPS + 1 + group] = 1.0
    return x


def load(root, rng):
    data = {"train": [], "validation": [], "test": []}
    with open(os.path.join(root, "info.csv")) as f:
        for row in csv.DictReader(f):
            if row["beat_type"] != "beat" or row["time_signature"] != "4-4":
                continue
            g = GROUP_OF.get(row["style"].split("/")[0])
            if g is None:
                continue
            for vel, off in bars_of(os.path.join(root, row["midi_filename"]), float(row["bpm"])):
                hits = vel > 0
                inten = float(vel[hits].mean()) if hits.any() else 0.0
                data[row["split"]].append((vel, off, inten, g))
    return data


def arrays(bars, rng, copies=1):
    X, H, V, O = [], [], [], []
    for _ in range(copies):
        for vel, off, inten, g in bars:
            X.append(features(score_of(vel, rng), inten, g))
            H.append((vel > 0).reshape(-1)); V.append(vel.reshape(-1)); O.append(off.reshape(-1))
    return (np.array(X, np.float32), np.array(H, np.float32), np.array(V, np.float32), np.array(O, np.float32))


def init(rng):
    def lin(a, b):
        return (rng.standard_normal((a, b)) * np.sqrt(2.0 / a)).astype(np.float32), np.zeros(b, np.float32)
    W1, b1 = lin(NIN, NH); W2, b2 = lin(NH, NH); W3, b3 = lin(NH, NOUT)
    return [W1, b1, W2, b2, W3, b3]


def forward(P, X):
    W1, b1, W2, b2, W3, b3 = P
    z1 = X @ W1 + b1; a1 = np.maximum(z1, 0)
    z2 = a1 @ W2 + b2; a2 = np.maximum(z2, 0)
    out = a2 @ W3 + b3
    n = NC * STEPS
    return (z1, a1, z2, a2), out[:, :n], 1 / (1 + np.exp(-out[:, n:2 * n])), 0.5 * np.tanh(out[:, 2 * n:])


def step(P, X, H, V, O, m, v, t, lr=2e-3):
    (z1, a1, z2, a2), logit, vel, off = forward(P, X)
    n, B = NC * STEPS, len(X)
    p = 1 / (1 + np.exp(-logit))
    w_pos = 3.0                                       # hits are rare next to rests: count them more
    d_logit = (p - H) * np.where(H > 0, w_pos, 1.0) / B
    d_vel = 2 * (vel - V) * H * vel * (1 - vel) * 4.0 / B
    d_off = 2 * (off - O) * H * (0.5 - 2 * off * off) * 4.0 / B     # off = 0.5 tanh(u): d off/du = 0.5 - 2 off^2
    d_out = np.concatenate([d_logit, d_vel, d_off], 1).astype(np.float32)
    W1, b1, W2, b2, W3, b3 = P
    g3 = a2.T @ d_out; gb3 = d_out.sum(0)
    d2 = (d_out @ W3.T) * (z2 > 0)
    g2 = a1.T @ d2; gb2 = d2.sum(0)
    d1 = (d2 @ W2.T) * (z1 > 0)
    g1 = X.T @ d1; gb1 = d1.sum(0)
    grads = [g1, gb1, g2, gb2, g3, gb3]
    for i, g in enumerate(grads):                     # Adam
        m[i] = 0.9 * m[i] + 0.1 * g
        v[i] = 0.999 * v[i] + 0.001 * g * g
        mh, vh = m[i] / (1 - 0.9 ** t), v[i] / (1 - 0.999 ** t)
        P[i] -= (lr * mh / (np.sqrt(vh) + 1e-8)).astype(np.float32)


def scores(P, X, H, V, O):
    _, logit, vel, off = forward(P, X)
    pred = logit > 0
    tp = (pred & (H > 0)).sum(); fp = (pred & (H == 0)).sum(); fn = (~pred & (H > 0)).sum()
    f1 = 2 * tp / max(1, 2 * tp + fp + fn)
    both = pred & (H > 0)
    return f1, float(np.abs(vel - V)[both].mean()), float(np.abs(off - O)[both].mean())


def baseline(X, H, V, O):
    """The score played as written: what the band did before (no ghosts back, even velocities, on the grid)."""
    pred = X[:, :NC * STEPS] > 0
    tp = (pred & (H > 0)).sum(); fp = (pred & (H == 0)).sum(); fn = (~pred & (H > 0)).sum()
    both = pred & (H > 0)
    return 2 * tp / max(1, 2 * tp + fp + fn), float(np.abs(0.75 - V)[both].mean()), float(np.abs(O)[both].mean())


def save(P, path):
    with open(path, "wb") as f:
        f.write(MAGIC)
        f.write(struct.pack("<5i", NIN, NH, NOUT, NC, STEPS))
        for a in P:
            f.write(np.ascontiguousarray(a, np.float32).tobytes())


def main():
    root, out = sys.argv[1], sys.argv[2]
    epochs = int(sys.argv[3]) if len(sys.argv) > 3 else 30
    rng = np.random.default_rng(7)
    data = load(root, rng)
    print("bars: train %d, validation %d, test %d" % tuple(len(data[k]) for k in ("train", "validation", "test")))
    Xv, Hv, Vv, Ov = arrays(data["validation"], np.random.default_rng(1))
    Xt, Ht, Vt, Ot = arrays(data["test"], np.random.default_rng(2))
    P = init(rng)
    m = [np.zeros_like(a) for a in P]; v = [np.zeros_like(a) for a in P]
    t, best, best_P = 0, -1.0, None
    for ep in range(epochs):
        X, H, V, O = arrays(data["train"], rng)           # a fresh reduced score each epoch: more variety
        order = rng.permutation(len(X))
        for i in range(0, len(X), 128):
            idx = order[i:i + 128]
            t += 1
            step(P, X[idx], H[idx], V[idx], O[idx], m, v, t, lr=2e-3 if ep < epochs * 0.7 else 5e-4)
        f1, ev, eo = scores(P, Xv, Hv, Vv, Ov)
        print("epoch %2d: validation hits F1 %.3f, velocity off by %.3f, timing off by %.3f of a sixteenth" % (ep + 1, f1, ev, eo),
              flush=True)
        if f1 - ev > best:
            best, best_P = f1 - ev, [a.copy() for a in P]
    P = best_P
    f1, ev, eo = scores(P, Xt, Ht, Vt, Ot)
    b1, bv, bo = baseline(Xt, Ht, Vt, Ot)
    print("held-out drummers' bars: hits F1 %.3f (as written %.3f), velocity off by %.3f (as written %.3f), "
          "timing off by %.3f of a sixteenth (on the grid %.3f)" % (f1, b1, ev, bv, eo, bo))
    save(P, out)
    print("wrote %s (%d weights)" % (out, sum(a.size for a in P)))


if __name__ == "__main__":
    main()
