#!/usr/bin/env python3
"""Reference: Beat This! (offline, state of the art on full songs) on the labelled guitar-only takes.
   python3 scripts/band-test/eval_beatthis.py --gset DIR --idmt DIR"""
import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data  # noqa: E402
import score  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gset"); ap.add_argument("--idmt")
    a = ap.parse_args()
    from beat_this.inference import Audio2Beats
    a2b = Audio2Beats(checkpoint_path="final0", device="cpu", dbn=False)
    items = (data.guitarset(a.gset) if a.gset else []) + (data.idmt(a.idmt) if a.idmt else [])
    rows = []
    for it in items:
        x = data.read_wav(it["wav"], fs=22050)
        beats, downs = a2b(x, 22050)
        bpm = 60.0 / np.median(np.diff(beats)) if len(beats) > 2 else 0
        a1, a2 = score.acc(bpm, it["bpm"])
        rows.append((it["name"], it["genre"], a1, a2, score.f_measure(beats, it["beats"])))
    for src in ("gset", "idmt", ""):
        r = [x for x in rows if x[0].startswith(src)]
        print("%-5s n=%d  Acc1 %.1f%%  Acc2 %.1f%%  beat F %.3f" % (src or "all", len(r), 100 * np.mean([x[2] for x in r]),
              100 * np.mean([x[3] for x in r]), np.mean([x[4] for x in r])))


if __name__ == "__main__":
    main()
