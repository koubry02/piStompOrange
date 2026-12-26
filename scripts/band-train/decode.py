#!/usr/bin/env python3
"""From the beat network's outputs to the band's beats, live (only the past is used), as the pedal does it (jam/beat.h
is the same in C).

  listen: each tempo from 40 to 240 bpm scored three ways, summed: the comb (the beat output's autocorrelation at the
          beat, two, three and four beats), the network's own tempo head (its log-likelihoods, averaged over what was
          heard), and a gentle preference for the tempos songs are mostly played at. Once the same tempo has led for
          a second and a half and two of its bars have been heard, the band comes in.
  play:   dynamic programming over the beat output says where the beats are; then each expected beat is pulled
          towards the output's peak around it (the phase quickly, the tempo slowly, within 5 % of the tempo taken)."""
import numpy as np

FPS = 100
NT = 64
TEMPI = 40.0 * (6.0 ** (np.arange(NT) / (NT - 1)))
GRID = 40 * 2 ** np.arange(0, 2.585, 0.004)
# the settings (chosen on GuitarSet players the model never heard: tune.py)
P = dict(head=1.0, prior=0.5, prior_bpm=110.0, prior_oct=1.0, comb_floor=0.02, sure=0.0, lead=0.014)


def autocorr(x, maxlag):
    x = x - x.mean()
    n = len(x)
    f = np.fft.rfft(x, 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[: maxlag + 1]
    return ac / np.arange(n, n - maxlag - 1, -1)


def scores(act, tlog, n, p=P):
    """each tempo in GRID: the summed score over the first n frames"""
    b = act[:n, 0]
    maxlag = min(int(FPS * 60 / 40 * 4), n - 2)
    ac = autocorr(b, maxlag)
    lag = np.arange(len(ac))
    comb = np.zeros(len(GRID))
    for k, w in ((1, 1.0), (2, 0.6), (3, 0.3), (4, 0.4)):
        comb += w * np.interp(k * 60.0 / GRID * FPS, lag, ac, right=0)
    comb = np.maximum(comb / (comb.max() + 1e-12), p["comb_floor"])
    sc = np.log(comb)
    if tlog is not None and p["head"]:
        m = tlog[min(100, n // 2):n].mean(axis=0)
        sc = sc + p["head"] * np.interp(np.log(GRID), np.log(TEMPI), m)
    sc = sc - p["prior"] * 0.5 * (np.log2(GRID / p["prior_bpm"]) / p["prior_oct"]) ** 2
    return sc


def tempo(act, tlog, n, p=P):
    sc = scores(act, tlog, n, p)
    i = int(np.argmax(sc))
    return GRID[i], float(sc[i] - np.median(sc))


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


def run(act, tlog=None, p=P, min_listen=2.0, max_listen=10.0):
    """the band's beats: (time it comes in, tempo taken, beats it plays, final tempo)"""
    n_all = len(act)
    est, since, start = None, 0.0, None
    for n in range(int(min_listen * FPS), min(n_all, int(max_listen * FPS)) + 1, 10):
        bpm, sure = tempo(act, tlog, n, p)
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
        est, _ = tempo(act, tlog, n, p)
        start = n / FPS
    p0 = 60.0 / est
    period = p0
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
            nxt += 0.4 * err
            period = min(max(period + 0.1 * err, p0 / 1.05), p0 * 1.05)
        nxt += period
    return start, est, beats, 60.0 / period
