#!/usr/bin/env python3
"""The band's chord network (jam/chordnet.h): a small causal network that hears the chord's notes ("deep chroma",
Korzeniowski and Widmer 2016) from the pedal's log-frequency spectrum (analysis.h, this hop and the two before), in
place of picking spectrum peaks. Its 12 outputs feed the same chord templates and vote as before.

Trained on GuitarSet (CC BY 4.0; the pickup mix, as the pedal hears a guitar), the notes sounding at each hop as the
target (its note annotations, every string), accompaniment and solo takes, with every key shift (the spectrum moved by semitones, the
notes with it). Players are held out for checking. IDMT is never trained on: it stays the unseen test
(scripts/band-test/eval_chords.py).
   python3 chord_train.py prep GUITARSET_DIR OUT.npz        (needs spec_dump: gcc -O2 -o spec_dump spec_dump.c -lm)
   python3 chord_train.py train OUT.npz MODEL.pt [--hold 5] [--epochs 30]
   python3 chord_train.py export MODEL.pt chordnet_model.h
"""
import argparse
import os
import re
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../band-test"))
import data  # noqa: E402

NB, CTX = 72, 3
H = int(os.environ.get("CN_H", "128"))
PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
# the notes of each chord quality (semitones over the root)
QUAL = {"maj": (0, 4, 7), "min": (0, 3, 7), "7": (0, 4, 7, 10), "maj7": (0, 4, 7, 11), "min7": (0, 3, 7, 10),
        "hdim7": (0, 3, 6, 10), "dim": (0, 3, 6), "dim7": (0, 3, 6, 9), "aug": (0, 4, 8), "sus2": (0, 2, 7),
        "sus4": (0, 5, 7), "maj6": (0, 4, 7, 9), "min6": (0, 3, 7, 9), "9": (0, 4, 7, 10, 2), "5": (0, 7), "1": (0,)}


def notes_of(lab):
    """a chord label's pitch classes ('C:maj', 'A:min7', 'D:7/F#'), or None for no chord"""
    m = re.match(r"^([A-G])([#b]*)(?::([^/(]*))?", lab.strip())
    if not m:
        return None
    root = (PC[m.group(1)] + m.group(2).count("#") - m.group(2).count("b")) % 12
    q = (m.group(3) or "maj").strip() or "maj"
    iv = QUAL.get(q)
    if iv is None:
        iv = QUAL["min"] if q.startswith("min") else QUAL["maj"]
    return sorted({(root + i) % 12 for i in iv})


# other guitars from GuitarSet's one: its takes through the pedal's own Pickup block (scripts/pickup-test/block.py)
PICKUPS = ["humbucker", "hot humbucker", "p90", "single", "tele bridge", "paf", "active", "acoustic"]


def spec_of(binary, wav, pickup=None, gain=1.0, noise=0.0, seed=0):
    x = data.read_wav(wav).astype(np.float32)
    if pickup:
        sys.path.insert(0, os.path.join(HERE, "../pickup-test"))
        import block
        b = block.Block(source="single", target=pickup)
        x = b.run(x, block=256)
        b.close()
    x = x * gain
    if noise:
        x = x + np.random.default_rng(seed).normal(0, noise, len(x)).astype(np.float32)
    r = subprocess.run([binary, "48000"], input=x.tobytes(), capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2 + NB)


def performed_chords(jams_path):
    """GuitarSet marks the chords twice: as instructed and as performed (read from what was played). The second."""
    import json
    j = json.load(open(jams_path))
    sets = [[(d["time"], d["duration"], d["value"]) for d in a["data"]] for a in j["annotations"] if a["namespace"] == "chord"]
    return sets[-1] if sets else []


def played_notes(jams_path):
    """every note played, on every string: (start, duration, MIDI pitch)"""
    import json
    j = json.load(open(jams_path))
    return [(d["time"], d["duration"], d["value"]) for a in j["annotations"] if a["namespace"] == "note_midi" for d in a["data"]]


def prep(a):
    """the target: the pitch classes sounding at each hop (GuitarSet's notes on every string), so the network learns
    to hear notes, a third left out stays out (power chords), and the solo takes teach it too"""
    binary = os.path.join(HERE, "spec_dump") if not os.environ.get("SPEC_DUMP") else os.environ["SPEC_DUMP"]
    X, Y, P, R = [], [], [], []
    items = data.guitarset(a.gset, kinds=("comp", "solo"))
    rng = np.random.default_rng(1)
    jobs = [(it, None, 1.0, 0.0) for it in items]
    for v in range(a.pickups):                   # each take again as another guitar, louder or softer, a little hiss
        jobs += [(it, PICKUPS[(k + v * 3) % len(PICKUPS)], float(rng.uniform(0.3, 2.0)), float(rng.choice([0, 1e-4, 5e-4])))
                 for k, it in enumerate(items)]
    for n, (it, pickup, gain, noise) in enumerate(jobs):
        base = os.path.basename(it["wav"]).replace("_mix.wav", "")
        notes = played_notes(os.path.join(a.gset, "ann", base + ".jams"))
        rec = spec_of(binary, it["wav"], pickup, gain, noise, n)
        t = rec[:, 0] - 0.04                           # what the hop mostly holds: its newest part counts most
        y = np.zeros((len(t), 12), np.float32); has = np.zeros(len(t), bool)
        for n0, d, m in notes:
            sel = (t >= n0) & (t < n0 + d)
            y[sel, int(round(m)) % 12] = 1.0
            has |= sel
        X.append(rec[:, 2:]); Y.append(y); P.append(np.full(len(t), int(base[:2]))); R.append(rec[:, 1] * has)
        if n % 40 == 0:
            print("%d/%d %s %s" % (n, len(jobs), base, pickup or ""), flush=True)
    # keep each take's frames together (the context reads the hops before), with a take id
    take = np.concatenate([np.full(len(x), i) for i, x in enumerate(X)])
    np.savez_compressed(a.out, X=np.concatenate(X), Y=np.concatenate(Y), player=np.concatenate(P), rms=np.concatenate(R), take=take)
    print("frames", len(take))


def context(X, take):
    """each frame with the CTX-1 hops before it (from the same take; a take's first hops repeat its first)"""
    out = [X]
    for k in range(1, CTX):
        prev = np.roll(X, k, axis=0)
        first = np.roll(take, k) != take
        idx = np.nonzero(first)[0]
        prev[idx] = X[idx]
        out.append(prev)
    return np.concatenate(out, axis=1)


def shift(Xc, Y, k):
    """everything k semitones up (bins moved, the empty end left silent), and the notes with it"""
    if k == 0:
        return Xc, Y
    Xs = np.zeros_like(Xc)
    for c in range(CTX):
        a = Xc[:, c * NB:(c + 1) * NB]
        if k > 0:
            Xs[:, c * NB + k:(c + 1) * NB] = a[:, :NB - k]
        else:
            Xs[:, c * NB:(c + 1) * NB + k] = a[:, -k:]
    return Xs, np.roll(Y, k, axis=1)


def model_def():
    import torch.nn as nn
    return nn.Sequential(nn.Linear(CTX * NB, H), nn.ReLU(), nn.Linear(H, H), nn.ReLU(), nn.Linear(H, 12))


def train(a):
    import torch
    torch.manual_seed(0); np.random.seed(0)
    d = np.load(a.data)
    X, Y, player, rms, take = d["X"], d["Y"], d["player"], d["rms"], d["take"]
    Xc = context(X, take)
    use = (rms > 3e-3) & (Y.sum(1) > 0)                  # playing, a chord marked
    tr = use & (player != a.hold); va = use & (player == a.hold)
    print("train %d frames, check %d (player %d)" % (tr.sum(), va.sum(), a.hold))
    net = model_def()
    opt = torch.optim.Adam(net.parameters(), lr=1e-3, weight_decay=1e-5)
    lossf = torch.nn.BCEWithLogitsLoss()
    Xt, Yt = Xc[tr], Y[tr]
    Xv, Yv = torch.tensor(Xc[va]), torch.tensor(Y[va])

    def check():
        net.eval()
        with torch.no_grad():
            p = torch.sigmoid(net(Xv)).numpy()
        net.train()
        # does the strongest output name a note of the chord, and are the chord's notes the top ones
        top = np.argsort(-p, axis=1)
        k = Yv.numpy().sum(1).astype(int)
        hit = np.mean([set(top[i, :k[i]]) == set(np.nonzero(Yv.numpy()[i])[0]) for i in range(len(p))])
        return float(lossf(torch.tensor(np.log(p / (1 - p + 1e-7) + 1e-7)), Yv)), hit
    best = None
    for ep in range(a.epochs):
        perm = np.random.permutation(len(Xt))
        tot = 0.0
        for b in range(0, len(perm), 512):
            i = perm[b:b + 512]
            k = np.random.randint(-6, 6)
            xs, ys = shift(Xt[i], Yt[i], k)
            xs = xs * np.random.uniform(0.85, 1.15)       # a little loudness spread
            loss = lossf(net(torch.tensor(xs, dtype=torch.float32)), torch.tensor(ys))
            opt.zero_grad(); loss.backward(); opt.step()
            tot += float(loss) * len(i)
        vl, hit = check()
        print("epoch %2d  train %.4f  check %.4f  chord notes exactly the top ones %.1f%%" % (ep, tot / len(perm), vl, 100 * hit), flush=True)
        if best is None or vl < best[0]:
            best = (vl, {k: v.clone() for k, v in net.state_dict().items()})
    torch.save(best[1], a.model)
    print("kept the best check loss %.4f" % best[0])


def export(a):
    import torch
    sd = torch.load(a.model)
    ws = [sd[k].numpy() for k in sorted(sd) if k.endswith("weight")]
    bs = [sd[k].numpy() for k in sorted(sd) if k.endswith("bias")]
    out = ["/* The chord network's weights (scripts/band-train/chord_train.py export): generated, never edited by hand. */",
           "#ifndef PSO_CHORDNET_MODEL_H", "#define PSO_CHORDNET_MODEL_H",
           "#define CN_IN %d" % ws[0].shape[1], "#define CN_H %d" % ws[0].shape[0], "#define CN_OUT %d" % ws[2].shape[0]]
    for n, (w, b) in enumerate(zip(ws, bs)):
        out.append("static const float CN_W%d[%d] = {%s};" % (n, w.size, ",".join("%.6g" % v for v in w.flatten())))
        out.append("static const float CN_B%d[%d] = {%s};" % (n, b.size, ",".join("%.6g" % v for v in b)))
    out.append("#endif")
    open(a.header, "w").write("\n".join(out) + "\n")
    print("wrote", a.header, sum(w.size + b.size for w, b in zip(ws, bs)), "weights")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prep"); p.add_argument("gset"); p.add_argument("out")
    p.add_argument("--pickups", type=int, default=0, help="each take this many more times, as other guitars")
    t = sub.add_parser("train"); t.add_argument("data"); t.add_argument("model"); t.add_argument("--hold", type=int, default=5)
    t.add_argument("--epochs", type=int, default=30)
    e = sub.add_parser("export"); e.add_argument("model"); e.add_argument("header")
    a = ap.parse_args()
    {"prep": prep, "train": train, "export": export}[a.cmd](a)


if __name__ == "__main__":
    main()
