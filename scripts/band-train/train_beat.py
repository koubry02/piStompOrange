#!/usr/bin/env python3
"""Trains the band's beat network on real guitar playing only:
  fma:  guitar parts split out of real songs (fma_guitar.py), with the beats Beat This! marked on the full songs;
  gset: GuitarSet (CC BY 4.0), real players with marked beats.
IDMT-SMT-Guitar is never trained on (its licence, and it is the unseen test). The model chosen is the one best on
held-out FMA songs: the test sets play no part in choosing it.

The network: causal dilated convolutions (a TCN) over what jam/beat.h computes every 10 ms (48 log bands and the
onset strength), two outputs per frame: beat and downbeat. Trained to fire a little early (labels 40 ms ahead), so
the band can play on the beat despite the pedal's delay. About 60k parameters: plain C on the pedal (jam/beatnet.h).
Augmented as it trains: tempo (the frames stretched 0.8 to 1.25 times), pitch (the bands moved a whole tone up or
down), tone (a tilt across the bands), loudness, and quiet hiss.

  python3 train_beat.py prep fma FMAGTR_DIR DATADIR           features and labels of the FMA guitar parts
  python3 train_beat.py prep gset GUITARSET_DIR DATADIR       ... of GuitarSet
  python3 train_beat.py train DATADIR MODEL [--sources fma,gset] [--epochs N] [--hold-players 0,1,2]
  python3 train_beat.py export MODEL beatnet_model.h          the weights for jam/beatnet.h
Tools: BAND_TOOLS names the folder with band_dump (gcc -O2 -I<that folder> band_dump.c -lm; the folder needs a
beatnet_model.h, any will do: features don't depend on it).
"""
import argparse
import glob
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
S = os.environ.get("BAND_TOOLS", os.path.join(HERE, "build"))
FPS = 100
SHIFT = 4          # frames: the labels lead the music by 40 ms
NIN = 49
NT = 64            # tempo classes: 40 to 240 bpm, log-spaced (about 2.9 % apart)
TEMPI = 40.0 * (6.0 ** (np.arange(NT) / (NT - 1)))


def feats_of(x):
    r = subprocess.run([os.path.join(S, "band_dump"), "48000"], input=np.asarray(x, np.float32).tobytes(),
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype=np.float32).reshape(-1, NIN)


def labels(n, beats, downs):
    y = np.zeros((n, 2), np.float32)
    for col, bs in ((0, beats), (1, downs)):
        for b in bs:
            i = int(round(b * FPS)) - SHIFT
            for j, w in ((i, 1.0), (i - 1, 0.5), (i + 1, 0.5)):
                if 0 <= j < n:
                    y[j, col] = max(y[j, col], w)
    return y


def prep(kind, src, d):
    os.makedirs(d, exist_ok=True)
    if kind == "fma":
        files = sorted(glob.glob(os.path.join(src, "*.npz")))
        def one(f):
            z = np.load(f)
            F = feats_of(z["guitar"])
            return F, labels(len(F), z["beats"], z["downbeats"]), "fma " + os.path.basename(f)[:-4], str(z["genre"])
        items = files
    else:
        sys.path.insert(0, os.path.join(HERE, "../band-test"))
        import data
        items = data.guitarset(src)
        def one(it):
            F = feats_of(data.read_wav(it["wav"]))
            return F, labels(len(F), it["beats"], it["downbeats"]), it["name"], it["genre"]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(one, items))
    res = [r for r in res if len(r[0]) > 300]
    out = os.path.join(d, kind + ".npz")
    np.savez(out, X=np.array([r[0].astype(np.float16) for r in res], dtype=object),
             Y=np.array([r[1] for r in res], dtype=object), N=np.array([r[2] for r in res]),
             G=np.array([r[3] for r in res]))
    print("%s: %d takes, %.1f hours" % (out, len(res), sum(len(r[0]) for r in res) / FPS / 3600))


def model_def():
    import torch.nn as nn

    class TCN(nn.Module):
        def __init__(self, ch=40, k=5, dil=(1, 2, 4, 8, 16, 32, 64)):
            super().__init__()
            self.inp = nn.Conv1d(NIN, ch, 1)
            self.layers = nn.ModuleList([nn.Conv1d(ch, ch, k, dilation=d) for d in dil])
            self.pads = [(k - 1) * d for d in dil]
            self.out = nn.Conv1d(ch, 2, 1)
            self.tempo = nn.Conv1d(ch, NT, 1)              # per frame: how likely each tempo is (logits)
            self.drop = nn.Dropout(0.1)

        def forward(self, x, with_tempo=False):    # x: batch, NIN, frames
            h = self.inp(x)
            for conv, p in zip(self.layers, self.pads):
                y = conv(nn.functional.pad(h, (p, 0)))      # causal: pad on the left only
                h = h + self.drop(nn.functional.elu(y))
            return (self.out(h), self.tempo(h)) if with_tempo else self.out(h)
    return TCN


def normalise(F):
    F = F.astype(np.float32).copy()
    F[:, :48] = F[:, :48] / 3.0
    F[:, 48] = np.log1p(np.maximum(F[:, 48], 0))
    return F


def augment(F, y, rng, seg):
    """one training piece: a random stretch of tempo, pitch, tone and loudness, cut to seg frames; and the stretch"""
    r = float(np.exp(rng.uniform(np.log(0.8), np.log(1.25))))     # > 1: slower (more frames)
    n = int(len(F) * r)
    src = np.arange(n) / r
    i0 = np.minimum(src.astype(int), len(F) - 2); fr = (src - i0)[:, None]
    F = F[i0] * (1 - fr) + F[i0 + 1] * fr
    # labels: move each marked frame to its new place (keeps them sharp)
    Y = np.zeros((n, 2), np.float32)
    for c in range(2):
        for i in np.nonzero(y[:, c] >= 1.0)[0]:
            j = int(round(i * r))
            for k, w in ((j, 1.0), (j - 1, 0.5), (j + 1, 0.5)):
                if 0 <= k < n:
                    Y[k, c] = max(Y[k, c], w)
    if len(F) > seg:
        s = rng.integers(0, len(F) - seg)
        F, Y = F[s:s + seg], Y[s:s + seg]
    else:
        F = np.pad(F, ((0, seg - len(F)), (0, 0))); Y = np.pad(Y, ((0, seg - len(Y)), (0, 0)))
    F = F.copy()
    sh = rng.integers(-1, 2)                         # a whole tone (one band) up or down
    if sh:
        F[:, :48] = np.roll(F[:, :48], sh, axis=1)
        if sh > 0:
            F[:, :sh] = F[:, sh:sh + 1]
        else:
            F[:, 48 + sh:48] = F[:, 47 + sh:48 + sh]
    F[:, :48] += rng.uniform(-0.3, 0.3) + rng.uniform(-0.25, 0.25) * np.linspace(-1, 1, 48)
    F[:, :48] = np.maximum(F[:, :48], rng.uniform(0, 0.15) * rng.random((1, 48)))   # hiss: a noise floor
    return F, Y, r


def take_tempo(y):
    """the tempo of a take from its marked beats (the median beat gap)"""
    b = np.nonzero(y[:, 0] >= 1.0)[0]
    if len(b) < 4:
        return 0.0
    return 60.0 * FPS / float(np.median(np.diff(b)))


def load(d, sources):
    X, Y, N, G = [], [], [], []
    for s in sources:
        z = np.load(os.path.join(d, s + ".npz"), allow_pickle=True)
        X += [normalise(x) for x in z["X"]]; Y += list(z["Y"]); N += list(z["N"]); G += list(z["G"])
    return X, Y, N, G


def train(d, path, sources, epochs, hold_player=None):
    import torch
    torch.manual_seed(0)
    torch.set_num_threads(int(os.environ.get("THREADS", "4")))
    X, Y, N, G = load(d, sources)
    held = set(hold_player or [])
    keep = [i for i, n in enumerate(N) if not any(n.startswith("gset %02d_" % p) for p in held)]
    rng0 = np.random.default_rng(0)
    fma = [i for i in keep if N[i].startswith("fma")]
    va = sorted(rng0.choice(fma, size=max(8, len(fma) // 10), replace=False).tolist()) if fma else []
    tr = [i for i in keep if i not in set(va)]
    print("%d training takes (%.1f h), %d held-out FMA songs" % (len(tr), sum(len(X[i]) for i in tr) / FPS / 3600, len(va)), flush=True)
    T0 = [take_tempo(y) for y in Y]
    reps = int(os.environ.get("REPS", "3"))          # pieces cut from each take per epoch
    net = model_def()()
    print("parameters:", sum(p.numel() for p in net.parameters()), flush=True)
    opt = torch.optim.Adam(net.parameters(), lr=2e-3)
    steps = epochs * max(1, len(tr) * int(os.environ.get("REPS", "3")) // 32)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=3e-3, total_steps=steps)
    seg = 1000
    def batch(ids, rng):
        xb, yb, tb = [], [], []
        for i in ids:
            F, y, r = augment(X[i], Y[i], rng, seg)
            xb.append(F.T); yb.append(y.T)
            bpm = T0[i] / r
            if bpm > 0:
                d = (np.log(bpm / 40.0) / np.log(6.0) * (NT - 1)) - np.arange(NT)
                t = np.exp(-0.5 * d * d)
            else:
                t = np.zeros(NT)
            tb.append(t / max(t.sum(), 1e-9))
        return (torch.tensor(np.array(xb, np.float32)), torch.tensor(np.array(yb, np.float32)),
                torch.tensor(np.array(tb, np.float32)))
    mp = torch.nn.functional.max_pool1d
    def loss_of(out, yb, tb):
        """shift-tolerant (as Beat This!): a beat counts if the network fires within 30 ms of it, and the frames
        just around a beat are not punished; the first 2 s of a piece carry no loss (the network can't know yet);
        the tempo head: cross-entropy against the take's tempo, from 3 s on"""
        logit, tl = out
        L = logit[:, :, 200:]; Yb = (yb[:, :, 200:] >= 1.0).float()
        near = mp(Yb, 7, 1, 3)
        pos = torch.nn.functional.binary_cross_entropy_with_logits(mp(L, 7, 1, 3), torch.ones_like(L), reduction="none")
        neg = torch.nn.functional.binary_cross_entropy_with_logits(L, torch.zeros_like(L), reduction="none")
        w = torch.tensor([4.0, 8.0])[None, :, None]
        lb = ((pos * Yb * w).sum() + (neg * (1 - near)).sum()) / L.numel()
        lt = -(torch.log_softmax(tl[:, :, 300:], dim=1) * tb[:, :, None]).sum(1).mean()
        return lb + float(os.environ.get("TEMPO_W", "1.0")) * lt
    vrng = np.random.default_rng(2)
    vb = [batch(va[s:s + 32], vrng) for s in range(0, len(va), 32)]
    rng = np.random.default_rng(1)
    best = 1e9; step = 0
    for ep in range(epochs):
        net.train(); tot = 0; nb = 0
        order = rng.permutation(np.repeat(tr, reps))
        for s in range(0, len(order) - 31, 32):
            xb, yb, tb = batch(order[s:s + 32], rng)
            loss = loss_of(net(xb, True), yb, tb)
            opt.zero_grad(); loss.backward(); opt.step()
            if step < steps - 1:
                sched.step(); step += 1
            tot += loss.item(); nb += 1
        net.eval()
        with torch.no_grad():
            vl = np.mean([loss_of(net(x, True), y, t).item() for x, y, t in vb]) if vb else tot / max(nb, 1)
        print("epoch %d: train %.4f  held-out songs %.4f" % (ep, tot / max(nb, 1), vl), flush=True)
        if vl < best:
            best = vl; torch.save(net.state_dict(), path)


def activations(net, F, with_tempo=False):
    import torch
    with torch.no_grad():
        out, tl = net(torch.tensor(normalise(F).T[None]), True)
    a = torch.sigmoid(out[0]).numpy().T                       # frames x 2
    if with_tempo:
        return a, torch.log_softmax(tl[0], dim=0).numpy().T  # frames x NT
    return a


def export(path, out):
    """the trained network as a C header for jam/beatnet.h"""
    import torch
    net = model_def()(); net.load_state_dict(torch.load(path, map_location="cpu")); net.eval()
    W = lambda t: t.detach().numpy().astype(np.float32)  # noqa: E731

    def fl(a):
        a = np.asarray(a)
        if a.ndim == 1:
            return ", ".join("%.8gf" % v for v in a)
        return ", ".join("{ %s }" % fl(x) for x in a)
    ch = net.inp.out_channels
    k = net.layers[0].kernel_size[0]
    dil = [c.dilation[0] for c in net.layers]
    with open(out, "w") as f:
        f.write("/* The band's beat network (scripts/band-train/train_beat.py export): never edit by hand. */\n")
        f.write("#define BN_IN %d\n#define BN_CH %d\n#define BN_K %d\n#define BN_L %d\n#define BN_NT %d\n" % (NIN, ch, k, len(dil), NT))
        f.write("static const int BN_DIL[BN_L] = { %s };\n" % ", ".join(map(str, dil)))
        f.write("static const float BN_INP_W[BN_CH][BN_IN] = { %s };\n" % fl(W(net.inp.weight)[:, :, 0]))
        f.write("static const float BN_INP_B[BN_CH] = { %s };\n" % fl(W(net.inp.bias)))
        w = np.stack([W(c.weight).transpose(0, 2, 1) for c in net.layers])     # layer, out, k, in
        f.write("static const float BN_W[BN_L][BN_CH][BN_K][BN_CH] = { %s };\n" % fl(w))
        f.write("static const float BN_B[BN_L][BN_CH] = { %s };\n" % fl(np.stack([W(c.bias) for c in net.layers])))
        f.write("static const float BN_OUT_W[2][BN_CH] = { %s };\n" % fl(W(net.out.weight)[:, :, 0]))
        f.write("static const float BN_OUT_B[2] = { %s };\n" % fl(W(net.out.bias)))
        f.write("static const float BN_TEMPO_W[BN_NT][BN_CH] = { %s };\n" % fl(W(net.tempo.weight)[:, :, 0]))
        f.write("static const float BN_TEMPO_B[BN_NT] = { %s };\n" % fl(W(net.tempo.bias)))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "prep":
        prep(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == "export":
        export(sys.argv[2], sys.argv[3])
    elif cmd == "train":
        ap = argparse.ArgumentParser()
        ap.add_argument("cmd"); ap.add_argument("data"); ap.add_argument("model")
        ap.add_argument("--sources", default="fma,gset"); ap.add_argument("--epochs", type=int, default=30)
        ap.add_argument("--hold-players", default="", help="GuitarSet players left out, e.g. 0,1,2")
        a = ap.parse_args()
        train(a.data, a.model, a.sources.split(","), a.epochs, [int(p) for p in a.hold_players.split(",") if p])
    else:
        print(__doc__); sys.exit(2)
