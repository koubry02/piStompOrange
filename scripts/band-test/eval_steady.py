#!/usr/bin/env python3
"""How the band keeps time with a real player (GuitarSet's accompaniment takes, IDMT with --idmt): it listens, comes in,
and plays on; every beat it plays is compared with the marked ones.
  beat F     its beats within 70 ms of the player's (at the marked tempo, or half or double)
  moves      times a minute it changes its tempo or shifts its beat, by enough to feel (0.5 % of tempo, 10 ms)
  wobble     how much its beats' lengths vary, in ms
Usage: eval_steady.py <GuitarSet dir> [--players 00,01] [--shim other/shim.c]"""
import argparse
import ctypes as C
import os
import subprocess
import sys
import tempfile
from multiprocessing import Pool

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import data  # noqa: E402
import score  # noqa: E402

FS, N = 48000, 128
STYLES = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso/jam/styles.txt")


def job(a):
    so, it, st = a
    tmp = os.path.join(tempfile.mkdtemp(), "l.so")            # its own copy: the library keeps one band
    subprocess.run(["cp", so, tmp], check=True)
    lib = C.CDLL(tmp)
    lib.js_init.argtypes = [C.c_float]
    lib.js_beat.restype = C.c_double; lib.js_bpm_now.restype = C.c_float; lib.js_bpm.argtypes = [C.c_float]
    P = C.POINTER(C.c_float)
    x = data.read_wav(it["wav"])
    lib.js_init(FS)
    lib.js_load(b"/dev/null", b"/nonexistent", st.encode())
    lib.js_follow(1, 1, 0, 0); lib.js_count_in(0)
    lib.js_arm()
    l, r = np.zeros(N, np.float32), np.zeros(N, np.float32)
    beats, tempo, was = [], [], None
    for i in range(0, len(x) - N, N):
        lib.js_run(x[i:].ctypes.data_as(P), l.ctypes.data_as(P), r.ctypes.data_as(P), N)
        if lib.js_state() != 3:
            continue
        b = lib.js_beat()
        if was is not None and b >= 0 and np.floor(b) > np.floor(was):
            beats.append((i + N) / FS - (b - np.floor(b)) * 60 / lib.js_bpm_now())
            tempo.append(lib.js_bpm_now())
        was = b
    if len(beats) < 6:
        return None
    b = np.array(beats)
    ref = [t for t in it["beats"] if t >= b[0] - 0.07]
    if len(ref) < 4:
        return None
    ref2 = np.sort(np.concatenate([ref, (np.array(ref[:-1]) + np.array(ref[1:])) / 2]))
    f = max(score.f_measure(beats, ref), score.f_measure(beats, ref2), score.f_measure(beats, ref[::2]), score.f_measure(beats, ref[1::2]))
    d = np.diff(b)
    dd = np.abs(np.diff(d))
    moves = np.sum(np.maximum(dd > 0.010, dd / d[1:] > 0.005)) / ((b[-1] - b[0]) / 60)
    return f, moves, 1000 * np.std(d), it["genre"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("gset"); ap.add_argument("--players", default="00,01,02,03,04,05")
    ap.add_argument("--shim", default=os.path.join(HERE, "../jam-test/shim.c")); ap.add_argument("--define", action="append", default=[])
    a = ap.parse_args()
    so = os.path.join(tempfile.mkdtemp(), "jam.so")
    subprocess.run(["gcc", "-O2", "-fPIC", "-shared", "-o", so, a.shim, "-lm"] + ["-D" + d for d in a.define], check=True, stderr=subprocess.DEVNULL)
    its = [i for i in data.guitarset(a.gset, ("comp",)) if i["name"][5:7] in a.players.split(",")]
    with Pool() as p:
        R = [r for r in p.imap(job, [(so, i, STYLES) for i in its]) if r]
    f, m, w = (np.array([r[k] for r in R]) for k in range(3))
    print("%3d takes: beat F %.3f, %5.1f moves a minute, wobble %.1f ms (median %.1f)" % (len(R), f.mean(), m.mean(), w.mean(), np.median(w)), flush=True)


if __name__ == "__main__":
    main()
