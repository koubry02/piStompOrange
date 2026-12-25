#!/usr/bin/env python3
"""The Pickup block's finder on real recordings (not simulated guitars).
   python3 scripts/pickup-test/eval_real.py [--egfx DIR] [--idmt DIR]
     --egfx  EGFxSet's Clean.zip unzipped (zenodo.org/records/7044411, CC BY 4.0): a Stratocaster, every note on
             every string, on all five pickup selector positions
     --idmt  IDMT-SMT-Guitar V2 unzipped (zenodo.org/records/7544110, CC BY-NC-ND 4.0, evaluation only): dataset1
             has a Fender Strat on its neck single coil and an Ibanez on its neck and bridge humbuckers and on two
             single coils
   Prints what Auto finds on each; checks the order a guitarist expects (humbuckers darker than single coils, two
   pickups together brighter than one).
"""
import argparse
import glob
import os
import sys
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from block import Block, SOURCES, FS  # noqa: E402


def read(p):
    w = wave.open(p)
    n, sr, ch, sw = w.getnframes(), w.getframerate(), w.getnchannels(), w.getsampwidth()
    raw = w.readframes(n)
    if sw == 3:    # 24-bit: widen to 32
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        a = (b[:, 0].astype(np.int32) << 8 | b[:, 1].astype(np.int32) << 16 | b[:, 2].astype(np.int32) << 24).astype(np.float64)
        sw = 4
    else:
        a = np.frombuffer(raw, dtype={2: np.int16, 4: np.int32}[sw]).astype(np.float64)
    a = a.reshape(-1, ch).mean(1) / (2 ** (8 * sw - 1))
    if sr != FS:   # linear resampling is enough for band levels below 10 kHz at 44.1 kHz
        t = np.arange(int(len(a) * FS / sr)) * sr / FS
        a = np.interp(t, np.arange(len(a)), a)
    return a


def take(files, seconds_each=1.6, total=60.0, seed=1):
    rng = np.random.default_rng(seed)
    files = list(files)
    rng.shuffle(files)
    out = []
    for f in files:
        x = read(f)[: int(seconds_each * FS)]
        out.append(x / (np.max(np.abs(x)) + 1e-9) * rng.uniform(0.15, 0.5))
        if sum(len(o) for o in out) > total * FS:
            break
    return np.concatenate(out).astype(np.float32)


def find(x):
    b = Block(source="auto")
    b.run(x)
    r = b.get("found_hz"), SOURCES[int(b.get("found_type"))], b.get("sure")
    b.close()
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--egfx")
    ap.add_argument("--idmt")
    a = ap.parse_args()
    res = {}
    if a.egfx:
        print("EGFxSet Stratocaster (single coils):")
        for pos in ["Neck", "Middle-Neck", "Middle", "Bridge-Middle", "Bridge"]:
            fs = glob.glob(os.path.join(a.egfx, "Clean", pos, "*.wav"))
            f0, t, s = find(take(fs))
            res["egfx " + pos] = f0
            print("  %-14s %5.0f Hz  %-14s sure %.2f" % (pos, f0, t, s))
    if a.idmt:
        print("IDMT-SMT-Guitar dataset1:")
        for d in sorted(glob.glob(os.path.join(a.idmt, "dataset1", "*"))):
            if "Chords" in d:
                continue
            fs = glob.glob(os.path.join(d, "audio", "*.wav")) + glob.glob(os.path.join(d + " Chords", "audio", "*.wav"))
            f0, t, s = find(take(fs, seconds_each=2.5))
            name = os.path.basename(d)
            res["idmt " + name] = f0
            print("  %-46s %5.0f Hz  %-14s sure %.2f" % (name, f0, t, s))
    bad = 0
    if a.idmt:
        hu = [v for k, v in res.items() if k.endswith(" HU")]
        sc = [v for k, v in res.items() if k.startswith("idmt") and k.endswith(" SC")]
        ok = max(hu) < min(sc)
        print(("ok   " if ok else "FAIL ") + "humbuckers found darker than single coils")
        bad += not ok
    if a.egfx:
        ok = res["egfx Middle-Neck"] > res["egfx Neck"] and res["egfx Bridge-Middle"] > res["egfx Bridge"]
        print(("ok   " if ok else "FAIL ") + "two single coils together found brighter than one")
        bad += not ok
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
