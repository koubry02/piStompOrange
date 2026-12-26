#!/usr/bin/env python3
"""Chooses the decoder's settings (decode.P) on GuitarSet players the model never heard (trained with
--hold-players), so the final test sets stay unseen in every way.
   python3 tune.py MODEL.pt GUITARSET_DIR --players 0,1,2
Prints the score of each setting tried (tempo Acc1/Acc2 at the tempo the band settles on, beat F-measure) and the best."""
import argparse
import itertools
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


# the band style a player would pick for each GuitarSet style, and that style's tempo (jam/styles.txt)
STYLE_BPM = {"BN": 130.0, "Funk": 100.0, "Jazz": 140.0, "Rock": 112.0, "SS": 72.0}


def evaluate(acts, p):
    def one(ax):
        (a, tl, ons), it = ax
        q = dict(p)
        if q["prior_bpm"] == 0:                    # 0: the style's own tempo
            q["prior_bpm"] = STYLE_BPM.get(it["genre"], 110.0)
        st, b0, beats, bpm = decode.run(a, tl, ons, q)
        beats = [b + p["lead"] for b in beats]
        ref = [b for b in it["beats"] if st is not None and b >= st]
        a1, a2 = score.acc(b0, it["bpm"])            # the tempo as the band comes in
        return a1, a2, score.f_measure(beats, ref), st if st is not None else np.nan
    with ThreadPoolExecutor(4) as ex:
        r = np.array(list(ex.map(one, acts)), dtype=float)
    return r[:, 0].mean(), r[:, 1].mean(), r[:, 2].mean(), np.nanmedian(r[:, 3])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model"); ap.add_argument("gset"); ap.add_argument("--players", default="0,1,2")
    a = ap.parse_args()
    import torch
    torch.set_num_threads(2)
    net = T.model_def()(); net.load_state_dict(torch.load(a.model)); net.eval()
    players = ["%02d_" % int(p) for p in a.players.split(",")]
    items = [it for it in data.guitarset(a.gset) if any(it["name"].startswith("gset " + p) for p in players)]
    acts = []
    for it in items:
        F = T.feats_of(data.read_wav(it["wav"]))
        act, tl = T.activations(net, F, True)
        acts.append(((act, tl, decode.onsets(F)), it))
    print("%d takes of players %s" % (len(acts), a.players), flush=True)
    best = None
    import json
    grid = json.loads(os.environ["GRID"]) if os.environ.get("GRID") else dict(
        w_net=[0.0, 0.5], head=[0.25, 0.5, 1.0], prior=[0.5, 1.0, 2.0], prior_bpm=[0.0, 110.0], prior_oct=[0.5], phase=["net", "ons"])
    for vals in itertools.product(*grid.values()):
        p = dict(decode.P); p.update(zip(grid.keys(), vals))
        a1, a2, f, st = evaluate(acts, p)
        print("%-72s Acc1 %5.1f%%  Acc2 %5.1f%%  F %.3f  in %.1f s" % (" ".join("%s=%s" % kv for kv in zip(grid.keys(), vals)),
              100 * a1, 100 * a2, f, st), flush=True)
        if best is None or a1 + 0.5 * f > best[0]:
            best = (a1 + 0.5 * f, p, a1, a2, f)
    print("BEST", best[1], "Acc1 %.1f%% Acc2 %.1f%% F %.3f" % (100 * best[2], 100 * best[3], best[4]))


if __name__ == "__main__":
    main()
