#!/usr/bin/env python3
"""From the beat network's outputs to the band's beats, live (only the past is used), as the pedal does it (jam/beat.h
is the same in C).

  listen: each tempo from 40 to 240 bpm scored three ways, summed: the comb (the note onsets' autocorrelation at one,
          two, three and four beats; the beat output's can join), the network's own tempo head (its log-likelihoods,
          averaged over what was heard), and a preference for the chosen style's own tempo. Once the same tempo has led for
          a second and a half and two of its bars have been heard, the band comes in.
  play:   dynamic programming over the beat output says where the beats are; then each expected beat is pulled
          towards the output's peak around it (the phase quickly, the tempo slowly, within 5 % of the tempo taken)."""
import numpy as np

FPS = 100
NT = 64
TEMPI = 40.0 * (6.0 ** (np.arange(NT) / (NT - 1)))
GRID = 40 * 2 ** np.arange(0, 2.585, 0.004)
# the settings (chosen on GuitarSet players the model never heard: tune.py)
P = dict(w_ons=1.0, w_net=0.0, head=0.5, prior=1.0, prior_bpm=110.0, prior_oct=0.5, comb_floor=0.02, sure=0.0,
         lead=-0.015, phase="ons")


def autocorr(x, maxlag):
    x = x - x.mean()
    n = len(x)
    f = np.fft.rfft(x, 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[: maxlag + 1]
    return ac / np.arange(n, n - maxlag - 1, -1)


def comb(x, n):
    """the comb over the first n frames of x: its autocorrelation at one to four beats, for each tempo in GRID, as
    log of its share of the best"""
    maxlag = min(int(FPS * 60 / 40 * 4), n - 2)
    ac = autocorr(x[:n], maxlag)
    lag = np.arange(len(ac))
    c = np.zeros(len(GRID))
    for k, w in ((1, 1.0), (2, 0.6), (3, 0.3), (4, 0.4)):
        c += w * np.interp(k * 60.0 / GRID * FPS, lag, ac, right=0)
    return c


def scores(act, tlog, ons, n, p=P):
    """each tempo in GRID: the summed score over the first n frames"""
    sc = np.zeros(len(GRID))
    for w, x in ((p["w_ons"], ons), (p["w_net"], act[:, 0])):
        if w and x is not None:
            c = comb(x, n)
            sc += w * np.log(np.maximum(c / (c.max() + 1e-12), p["comb_floor"]))
    if tlog is not None and p["head"]:
        m = tlog[min(100, n // 2):n].mean(axis=0)
        sc = sc + p["head"] * np.interp(np.log(GRID), np.log(TEMPI), m)
    sc = sc - p["prior"] * 0.5 * (np.log2(GRID / p["prior_bpm"]) / p["prior_oct"]) ** 2
    return sc


def tempo(act, tlog, ons, n, p=P):
    sc = scores(act, tlog, ons, n, p)
    i = int(np.argmax(sc))
    return GRID[i], float(sc[i] - np.median(sc))


def onsets(F):
    """the onset signal the comb reads, from the features (jam/beat.h: log1p of the onset strength)"""
    return np.log1p(np.maximum(F[:, 48], 0)).astype(np.float64)


def last_beat(act, n, bpm, alpha=60.0):
    """dynamic programming over the beat output (Ellis): the last beat in the first n frames"""
    per = 60.0 / bpm * FPS
    o = act[:n, 0]
    C = np.zeros(n)
    for i in range(n):
        lo, hi = max(0, int(i - 2 * per)), int(i - per / 2)
        best = 0.0
        if hi >= lo:
            j = np.arange(lo, hi + 1)
            best = max(0.0, (C[j] - alpha * np.log((i - j) / per) ** 2).max())
        C[i] = o[i] + best
    k0 = max(0, n - int(per))
    return (int(np.argmax(C[k0:])) + k0) / FPS


def run(act, tlog=None, ons=None, p=P, min_listen=2.0, max_listen=10.0):
    """the band's beats: (time it comes in, tempo taken, beats it plays, final tempo)"""
    n_all = len(act)
    est, since, start = None, 0.0, None
    for n in range(int(min_listen * FPS), min(n_all, int(max_listen * FPS)) + 1, 10):
        bpm, sure = tempo(act, tlog, ons, n, p)
        t = n / FPS
        if est is None or abs(np.log2(bpm / est)) > 0.03:
            est, since = bpm, t
        if t - since >= 1.5 and t >= 2 * 4 * 60.0 / est and sure > p["sure"]:
            start = t
            break
    if start is None:
        n = min(n_all, int(max_listen * FPS))
        if n < int(min_listen * FPS):
            return None, 0, [], 0
        est, _ = tempo(act, tlog, ons, n, p)
        start = n / FPS
    p0 = 60.0 / est
    period = p0
    if p.get("phase") == "ons" and ons is not None:
        act = np.stack([ons / (ons.max() + 1e-9), np.zeros_like(ons)], 1)
    nxt = last_beat(act, int(start * FPS), est)
    while nxt < start:
        nxt += period
    beats = []
    while nxt < n_all / FPS:
        beats.append(nxt)
        c, w = int(nxt * FPS), int(0.2 * period * FPS)
        seg = act[max(0, c - w): c + w + 1, 0]
        if len(seg) and seg.max() > 0.3:
            err = (np.argmax(seg) + max(0, c - w) - c) / FPS
            nxt += 0.2 * err                                   # steady, as jam/beat.h (BT_PHASE_GAIN, BT_PERIOD_GAIN,
            period = min(max(period + 0.02 * err, p0 / 1.03), p0 * 1.03)   # BT_RANGE; its 2 s re-check is not here)
        nxt += period
    return start, est, beats, 60.0 / period
