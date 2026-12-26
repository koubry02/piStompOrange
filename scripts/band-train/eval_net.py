#!/usr/bin/env python3
"""The beat network + live decoding on real takes it never trained on (GuitarSet, IDMT): tempo Acc1/Acc2, beat
F-measure of the beats the band plays, when it comes in.
   python3 scripts/band-train/eval_net.py MODEL --gset DIR --idmt DIR"""
import argparse
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "../band-test"))
import data  # noqa: E402
import decode  # noqa: E402
import score  # noqa: E402
import train_beat as T  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model"); ap.add_argument("--gset"); ap.add_argument("--idmt")
    a = ap.parse_args()
    import torch
    torch.set_num_threads(1)
    net = T.model_def()(); net.load_state_dict(torch.load(a.model)); net.eval()
    items = (data.guitarset(a.gset) if a.gset else []) + (data.idmt(a.idmt) if a.idmt else [])
    def one(it):
        F = T.feats_of(data.read_wav(it["wav"]))
        act, tl = T.activations(net, F, True)
        # the network was trained to fire SHIFT frames early: undo that for scoring against the marked beats
        start, bpm0, beats, bpm = decode.run(act, tl, decode.onsets(F))
        beats = [b + decode.P["lead"] for b in beats]
        ref = [b for b in it["beats"] if start is not None and b >= start]
        a1, a2 = score.acc(bpm, it["bpm"])
        return dict(name=it["name"], genre=it["genre"], part=it["part"], a1=a1, a2=a2, f=score.f_measure(beats, ref),
                    start=start if start is not None else np.nan, bpm=bpm, ref=it["bpm"])
    with ThreadPoolExecutor(3) as ex:
        res = list(ex.map(one, items))
    def line(rs, label):
        if rs:
            print("%-14s n=%3d  Acc1 %5.1f%%  Acc2 %5.1f%%  beat F %.3f  comes in after %.1f s" % (label, len(rs),
                  100 * np.mean([r["a1"] for r in rs]), 100 * np.mean([r["a2"] for r in rs]), np.mean([r["f"] for r in rs]),
                  np.nanmedian([r["start"] for r in rs])))
    line(res, "all")
    for k in ("gset", "idmt"):
        line([r for r in res if r["name"].startswith(k)], k)
    for p in ("comp", "solo"):
        line([r for r in res if r["part"] == p], p)
    for g in sorted({r["genre"] for r in res}):
        line([r for r in res if r["genre"] == g], "  " + g)


if __name__ == "__main__":
    main()
