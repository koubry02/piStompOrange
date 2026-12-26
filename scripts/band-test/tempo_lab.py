#!/usr/bin/env python3
"""Tempo lab: tries tempo decisions on the note-start features of labelled guitar takes (dumped by odf_dump),
and scores them honestly: the half/double decision is learned only from other people's takes, and tested on
players, datasets and genres it never saw (leave one out).
   python3 scripts/band-test/tempo_lab.py feat.pkl [--at SECONDS]"""
import argparse
import pickle
import sys

import numpy as np

FPS = 100.0
GRID = 40 * 2 ** (np.arange(0, 2.6, 0.005))           # 40 to about 242 bpm, 0.5 % steps


def autocorr(x, maxlag):
    x = x - x.mean()
    n = len(x)
    f = np.fft.rfft(x, 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[: maxlag + 1]
    return ac / (np.arange(n, n - maxlag - 1, -1))


def comb(ac, bpm, ks=(1, 2, 3, 4), ws=(1, 0.5, 0.33, 0.25)):
    out = np.zeros(len(bpm))
    for k, w in zip(ks, ws):
        lag = k * 60.0 / bpm * FPS
        out += w * np.interp(lag, np.arange(len(ac)), ac, right=0)
    return out


def grid_contrast(o, bpm, sub=2):
    """how much stronger the note starts on the beat grid (best phase) are than half (or a third) a beat later"""
    p = 60.0 / bpm * FPS
    best = (0, 0)
    for ph in np.linspace(0, p, 16, endpoint=False):
        idx = np.arange(ph, len(o) - 2, p)
        if len(idx) < 2:
            continue
        on = np.array([o[max(0, int(i) - 1): int(i) + 2].max() for i in idx]).mean()
        off = np.array([o[max(0, int(i + p / sub) - 1): int(i + p / sub) + 2].max() for i in idx if i + p / sub < len(o) - 2]).mean()
        if on > best[0]:
            best = (on, off)
    return best[0] / (best[1] + 1e-6)


def features(feat, bpm_cands, at):
    n = min(len(feat), int(at * FPS))
    o, lo, hi, chg, rms = (feat[:n, i] for i in range(5))
    maxlag = int(FPS * 60 / 40 * 4)
    ac = autocorr(o, min(maxlag, n - 2))
    sc = comb(ac, GRID)
    acl = autocorr(lo, min(maxlag, n - 2))
    acc = autocorr(chg, min(maxlag, n - 2))
    smax = sc.max() + 1e-9
    onset_rate = (np.diff((o > 1.5 * o.std()).astype(int)) == 1).sum() / (n / FPS)
    rows = []
    for c in bpm_cands:
        p = 60.0 / c * FPS
        s = np.interp(c, GRID, sc) / smax
        sl = np.interp(p, np.arange(len(acl)), acl, right=0) / (acl[0] + 1e-9)
        sbar = np.interp(4 * p, np.arange(len(acc)), acc, right=0) / (acc[0] + 1e-9)
        s2bar = np.interp(2 * p, np.arange(len(acc)), acc, right=0) / (acc[0] + 1e-9)
        rows.append([s, np.log2(c / 110.0), np.log2(c / 110.0) ** 2, np.log(grid_contrast(o, c)), np.log(grid_contrast(lo, c)),
                     np.log(grid_contrast(o, c, 3)), sl, sbar, s2bar, np.log((onset_rate + 0.1) / (c / 60.0))])
    return np.array(rows), sc


def candidates(sc):
    """the comb's peaks, and the octave family of the best (half, double, two thirds, three halves)"""
    pk = [i for i in range(1, len(sc) - 1) if sc[i] >= sc[i - 1] and sc[i] >= sc[i + 1] and sc[i] > 0]
    pk = sorted(pk, key=lambda i: -sc[i])[:3]
    out = []
    for i in pk:
        for m in (1, 0.5, 2, 2 / 3, 1.5, 1 / 3, 3):
            c = GRID[i] * m
            if 45 <= c <= 240 and all(abs(np.log2(c / d)) > 0.03 for d in out):
                out.append(c)
    return out


def groups(items):
    g = {}
    for it in items:
        if it["name"].startswith("gset"):
            g.setdefault("player", []).append("gset" + it["name"].split()[1][:2])
        else:
            g.setdefault("player", []).append(it["name"].split()[1])            # IDMT: the guitar
        g.setdefault("dataset", []).append(it["name"][:4])
        g.setdefault("genre", []).append(it["genre"].lower()[:4])
    return {k: np.array(v) for k, v in g.items()}


class Ranker:
    """logistic regression on candidate features: the most likely candidate wins (numpy only, L2)"""
    def __init__(self, l2=1.0):
        self.l2 = l2

    def fit(self, X, y, iters=3000, lr=0.1):
        self.mu, self.sd = X.mean(0), X.std(0) + 1e-6
        Z = (X - self.mu) / self.sd
        w = np.zeros(Z.shape[1]); b = 0.0
        for _ in range(iters):
            p = 1 / (1 + np.exp(-(Z @ w + b)))
            g = Z.T @ (p - y) / len(y) + self.l2 * w / len(y)
            w -= lr * g; b -= lr * (p - y).mean()
        self.w, self.b = w, b
        return self

    def score(self, X):
        return ((X - self.mu) / self.sd) @ self.w + self.b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pkl")
    ap.add_argument("--at", type=float, default=0, help="decide after this many seconds (0: the whole take)")
    a = ap.parse_args()
    items = pickle.load(open(a.pkl, "rb"))
    data = []
    for it in items:
        at = a.at or len(it["feat"]) / FPS
        _, sc = features(it["feat"], [100], at)
        cands = candidates(sc)
        X, _ = features(it["feat"], cands, at)
        y = np.array([abs(c - it["bpm"]) <= 0.04 * it["bpm"] for c in cands], float)
        data.append((X, y, cands))
    reach = np.mean([d[1].max() for d in data])
    print("the right tempo is among the candidates on %.1f%% of takes" % (100 * reach))
    # no model: the comb with a tempo preference (as the first try did)
    pick = [d[2][int(np.argmax(d[0][:, 0] * (0.35 + np.exp(-0.5 * (d[0][:, 1] / 0.6) ** 2))))] for d in data]
    print("comb + preference: Acc1 %.1f%%" % (100 * np.mean([abs(p - it["bpm"]) <= 0.04 * it["bpm"] for p, it in zip(pick, items)])))
    G = groups(items)
    for gname in ("dataset", "player", "genre"):
        g = G[gname]
        ok = np.zeros(len(items), bool)
        for held in np.unique(g):
            tr = [i for i in range(len(items)) if g[i] != held]
            te = [i for i in range(len(items)) if g[i] == held]
            Xtr = np.concatenate([data[i][0] for i in tr]); ytr = np.concatenate([data[i][1] for i in tr])
            m = Ranker(l2=5.0).fit(Xtr, ytr)
            for i in te:
                ok[i] = data[i][1][int(np.argmax(m.score(data[i][0])))] > 0
        per = {h: ok[g == h].mean() for h in np.unique(g)}
        print("learned, leave one %-8s out: Acc1 %.1f%%   worst held-out %s %.1f%%" %
              (gname, 100 * ok.mean(), min(per, key=per.get), 100 * min(per.values())))
    m = Ranker(l2=5.0).fit(np.concatenate([d[0] for d in data]), np.concatenate([d[1] for d in data]))
    names = ["comb", "log2 tempo", "log2^2", "beat/off contrast", "bass contrast", "beat/third contrast", "bass period",
             "chord change at bar", "chord change at 2 beats", "note starts per beat"]
    print("weights:", ", ".join("%s %+.2f" % (n, w) for n, w in zip(names, m.w)))


if __name__ == "__main__":
    main()
