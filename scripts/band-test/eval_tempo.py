#!/usr/bin/env python3
"""Scores a band tempo engine on labelled guitar recordings: tempo Acc1/Acc2, beat F-measure of the beats the band
would play (from when it starts), time until it plays.
   python3 scripts/band-test/eval_tempo.py <engine binary> --gset DIR --idmt DIR [--limit N] [--csv out.csv]
The engine reads mono float32 at 48 kHz on stdin and prints "lock <t> <bpm>" and "beat <t>" lines."""
import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data  # noqa: E402
import score  # noqa: E402


# the band style a player would pick for each genre, and its tempo (jam/styles.txt): --style
STYLE_BPM = {"BN": 130, "Funk": 100, "Jazz": 140, "Rock": 112, "SS": 72,                       # GuitarSet
             "metal": 140, "pop": 104, "reggae_ska": 76, "classical": 72, "country_folk": 118,  # IDMT
             "jazz": 140, "latin": 130, "rock_blues": 112}
STYLE = False


def run(engine, item):
    x = data.read_wav(item["wav"])
    cmd = [engine, "48000"] + (["%g" % STYLE_BPM.get(item["genre"], 110)] if STYLE else [])
    r = subprocess.run(cmd, input=x.tobytes(), capture_output=True, timeout=300)
    lock_t, bpm, beats, lock_bpm = None, 0.0, [], 0.0
    for line in r.stdout.decode().splitlines():
        w = line.split()
        if w[0] == "lock" and lock_t is None:
            lock_t, bpm = float(w[1]), float(w[2])
            lock_bpm = bpm
        elif w[0] == "beat":
            beats.append(float(w[1]))
        elif w[0] == "tempo":
            bpm = float(w[1])                    # the tempo the band settled on (the last one printed)
    ref = [b for b in item["beats"] if lock_t is not None and b >= lock_t]
    f = score.f_measure(beats, ref)
    # the same, allowing the band to play at double or half the marked tempo (the beat level a player may choose)
    ref2 = np.sort(np.concatenate([ref, (np.array(ref[:-1]) + np.array(ref[1:])) / 2])) if len(ref) > 1 else ref
    f_alt = max(f, score.f_measure(beats, ref2), score.f_measure(beats, ref[::2]), score.f_measure(beats, ref[1::2]))
    a1, a2 = score.acc(bpm, item["bpm"])
    l1, _ = score.acc(lock_bpm, item["bpm"]) if lock_t is not None else (False, False)
    return dict(name=item["name"], genre=item["genre"], part=item["part"], ref=item["bpm"], bpm=bpm, a1=a1, a2=a2, l1=l1,
                f=f, f_alt=f_alt, lock=lock_t if lock_t is not None else float("nan"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("engine")
    ap.add_argument("--gset")
    ap.add_argument("--idmt")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--csv")
    ap.add_argument("--style", action="store_true", help="the engine is told the tempo of the style a player would pick")
    ap.add_argument("--kinds", default="comp,solo")
    ap.add_argument("--players", default="", help="GuitarSet players only, e.g. 00,01,02")
    a = ap.parse_args()
    global STYLE
    PL = [p for p in a.players.split(",") if p]
    STYLE = a.style
    items = []
    if a.gset:
        items += [it for it in data.guitarset(a.gset, tuple(a.kinds.split(","))) if not PL or it["name"][5:7] in PL]
    if a.idmt:
        items += data.idmt(a.idmt)
    if a.limit:
        items = items[:: max(1, len(items) // a.limit)][: a.limit]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda it: run(a.engine, it), items))
    def summary(rs, label):
        if not rs:
            return
        a1 = np.mean([r["a1"] for r in rs]); a2 = np.mean([r["a2"] for r in rs])
        f = np.mean([r["f"] for r in rs]); fa = np.mean([r["f_alt"] for r in rs])
        locked = [r["lock"] for r in rs if r["lock"] == r["lock"]]
        l1 = np.mean([r.get("l1", r["a1"]) for r in rs])
        print("%-22s n=%3d  Acc1 %5.1f%% (as it comes in %5.1f%%)  Acc2 %5.1f%%  beat F %.3f (any level %.3f)  plays after %.1f s (median), never %d"
              % (label, len(rs), 100 * a1, 100 * l1, 100 * a2, f, fa, np.median(locked) if locked else float("nan"), len(rs) - len(locked)))
    summary(res, "all")
    for src in ("gset", "idmt"):
        summary([r for r in res if r["name"].startswith(src)], src)
    for p in ("comp", "solo"):
        summary([r for r in res if r["part"] == p], p)
    for g in sorted({r["genre"] for r in res}):
        summary([r for r in res if r["genre"] == g], "  " + g)
    if a.csv:
        import csv
        with open(a.csv, "w") as f:
            w = csv.DictWriter(f, fieldnames=list(res[0].keys())); w.writeheader(); w.writerows(res)


if __name__ == "__main__":
    main()
