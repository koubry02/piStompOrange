#!/usr/bin/env python3
"""From the beat network's outputs to the band's beats, live (only the past is used), as the pedal will do it:

  listen: the beat output's autocorrelation over what has been heard, read as a comb at each tempo (40 to 240 bpm);
          the downbeat output's autocorrelation says how many beats make a bar, which settles half and double time;
          once the same tempo has held for about a second and a half and two of its bars have been heard, the band
          comes in on the next beat;
  play:   dynamic programming over the beat output finds where the beats are; each expected beat is then pulled
          towards the beat output's peak around it (the phase quickly, the tempo slowly, within 5 % of the taken).

Used by eval_net.py; jam/beat.h does the same in C."""
import numpy as np

FPS = 100
GRID = 40 * 2 ** np.arange(0, 2.6, 0.004)


def autocorr(x, maxlag):
    x = x - x.mean()
    n = len(x)
    f = np.fft.rfft(x, 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[: maxlag + 1]
    return ac / np.arange(n, n - maxlag - 1, -1)


def tempo(act, n):
    """the best tempo over the first n frames of the beat (act[:,0]) and downbeat (act[:,1]) outputs, and how sure"""
    b = act[:n, 0]
    maxlag = min(int(FPS * 60 / 40 * 4), n - 2)
    ac = autocorr(b, maxlag)
    lag = np.arange(len(ac))
    sc = np.zeros(len(GRID))
    for k, w in ((1, 1.0), (2, 0.6), (3, 0.3), (4, 0.4)):
        sc += w * np.interp(k * 60.0 / GRID * FPS, lag, ac, right=0)
    # bars from the downbeat output: a tempo whose 3- or 4-beat bar the downbeats repeat at gains
    d = act[:n, 1]
    if d.max() > 0.1:
        acd = autocorr(d, maxlag)
        bar = np.maximum(np.interp(4 * 60.0 / GRID * FPS, lag, acd, right=0), np.interp(3 * 60.0 / GRID * FPS, lag, acd, right=0))
        sc = sc + 0.5 * np.maximum(bar, 0) * (sc.max() / (acd[0] + 1e-9))
    i = int(np.argmax(sc))
    srt = np.sort(sc)
    sure = sc[i] / (np.median(srt) + 1e-9)
    return GRID[i], sure


def last_beat(act, n, bpm, alpha=60.0):
    """dynamic programming over the beat output (Ellis): the last beat in the first n frames"""
    p = 60.0 / bpm * FPS
    o = act[:n, 0]
    C = np.zeros(n)
    for i in range(n):
        lo, hi = max(0, int(i - 2 * p)), int(i - p / 2)
        best = 0.0
        if hi > lo:
            j = np.arange(lo, hi + 1)
            v = C[j] - alpha * np.log((i - j) / p) ** 2
            best = v.max()
        C[i] = o[i] + max(best, 0)
    k = int(np.argmax(C[max(0, n - int(p)):])) + max(0, n - int(p))
    return k / FPS


def run(act, min_listen=2.0, max_listen=10.0):
    """the band's beats: (time it comes in, tempo taken, beats it plays, final tempo)"""
    n_all = len(act)
    est, since, start = None, 0.0, None
    for n in range(int(min_listen * FPS), min(n_all, int(max_listen * FPS)) + 1, 10):
        bpm, sure = tempo(act, n)
        t = n / FPS
        if est is None or abs(np.log2(bpm / est)) > 0.03:
            est, since = bpm, t
        bar = 4 * 60.0 / est
        if t - since >= 1.5 and t >= 2 * bar and sure > 2.0:
            start = t
            break
    if start is None:
        n = min(n_all, int(max_listen * FPS))
        if n < int(min_listen * FPS):
            return None, 0, [], 0
        est, _ = tempo(act, n)
        start = n / FPS
    p0 = 60.0 / est
    period = p0
    nxt = last_beat(act, int(start * FPS), est)
    while nxt < start:
        nxt += period
    beats = []
    win = 0.2
    while nxt < n_all / FPS:
        beats.append(nxt)
        # once the frames around this beat are heard, pull the next one towards the output's peak
        c, w = int(nxt * FPS), int(win * period * FPS)
        seg = act[max(0, c - w): c + w + 1, 0]
        if len(seg) and seg.max() > 0.3:
            err = (np.argmax(seg) + max(0, c - w) - c) / FPS
            nxt += 0.4 * err
            period += 0.1 * err
            period = min(max(period, p0 / 1.05), p0 * 1.05)
        nxt += period
    return start, est, beats, 60.0 / period
