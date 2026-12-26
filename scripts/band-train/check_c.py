#!/usr/bin/env python3
"""The pedal's C path (jam/beat.h + jam/beatnet.h, built into band-test/new_eval.c) against the Python one (the trained
network in torch + decode.py) on the same takes: the network's outputs and the tempo the band takes must agree.
   python3 check_c.py MODEL.pt BENCH_DIR TAKE.wav [TAKE.wav ...]      (BENCH_DIR: where bench.sh built new_eval)"""
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "../band-test"))
import data  # noqa: E402
import decode  # noqa: E402
import train_beat as T  # noqa: E402


def main():
    import torch
    model, bench = sys.argv[1], sys.argv[2]
    net = T.model_def()(); net.load_state_dict(torch.load(model)); net.eval()
    bad = 0
    for w in sys.argv[3:]:
        x = data.read_wav(w)
        F = T.feats_of(x)
        a, tl = T.activations(net, F, True)
        st, b0, _, _ = decode.run(a, tl, decode.onsets(F))
        r = subprocess.run([os.path.join(bench, "new_eval"), "48000"], input=x.tobytes(), capture_output=True, check=True)
        lock = [ln.split() for ln in r.stdout.decode().splitlines() if ln.startswith("lock")]
        c_t, c_bpm = (float(lock[0][1]), float(lock[0][2])) if lock else (None, 0.0)
        ok = c_t is not None and st is not None and abs(np.log2(c_bpm / b0)) < 0.02 and abs(c_t - st) < 0.15
        bad += not ok
        print("%s  python: in %.2f s at %.1f bpm   C: in %s at %.1f bpm  %s" % (os.path.basename(w), st or -1, b0,
              "%.2f s" % c_t if c_t is not None else "never", c_bpm, "ok" if ok else "DIFFERENT"))
    print("ALL AGREE" if not bad else "%d DIFFER" % bad)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
