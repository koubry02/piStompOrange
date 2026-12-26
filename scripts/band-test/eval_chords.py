#!/usr/bin/env python3
"""Scores a band chord reader on labelled guitar recordings: is the chord the band plays the one marked (root, and
root with major or minor), how often it changes against how often the marked chords do (jumpy or not), and how
much of each take it calls a solo (GuitarSet's solo takes against its comp takes).
   python3 scripts/band-test/eval_chords.py <engine> --gset DIR --idmt DIR [--limit N]
The engine reads mono float32 at 48 kHz on stdin and prints "c <t> <root> <qual> <solo>" lines (root -1: none; qual
0 major, 1 minor, 2 power chord, 3 seventh). A power chord counts as right when its root is."""
import argparse
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data  # noqa: E402

PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def parse(lab):
    """a marked chord as (root, minor) or None; 'D#:maj', 'A:min7', 'Bmin/Gb', 'D7/C', 'N'"""
    m = re.match(r"^([A-G])([#b]*)(.*)$", lab.strip())
    if not m:
        return None
    root = (PC[m.group(1)] + m.group(2).count("#") - m.group(2).count("b")) % 12
    q = m.group(3).lstrip(":").split("/")[0]
    minor = q.startswith("min") or q.startswith("m") and not q.startswith("maj") or q.startswith("dim") or q.startswith("hdim")
    return root, bool(minor)


def timeline(item):
    """the marked chord at each time: a list of (start, end, root, minor)"""
    out = []
    ch = item["chords"]
    if ch and len(ch[0]) == 3:                         # GuitarSet: (time, duration, label)
        for t, d, lab in ch:
            p = parse(lab)
            if p:
                out.append((t, t + d, p[0], p[1]))
    else:                                              # IDMT: (time, label), each until the next
        for i, (t, lab) in enumerate(ch):
            p = parse(lab)
            end = ch[i + 1][0] if i + 1 < len(ch) else t + 4.0
            if p:
                out.append((t, end, p[0], p[1]))
    return out


ARGS = []


def run(engine, item):
    x = data.read_wav(item["wav"])
    r = subprocess.run([engine, "48000"] + ARGS, input=x.tobytes(), capture_output=True, timeout=300)
    rows = [ln.split() for ln in r.stdout.decode().splitlines() if ln.startswith("c ")]
    t = np.array([float(w[1]) for w in rows]); root = np.array([int(w[2]) for w in rows])
    qual = np.array([int(w[3]) for w in rows]); solo = np.array([int(w[4]) for w in rows])
    tl = timeline(item)
    ok_r = ok_q = n = 0
    for a, b, rr, mi in tl:
        sel = (t >= a + 0.25) & (t < b)                # a quarter second to hear a change
        for k in np.nonzero(sel)[0]:
            n += 1
            if root[k] == rr:
                ok_r += 1
                if qual[k] == 2 or qual[k] == (1 if mi else 0) or (qual[k] == 3 and not mi):
                    ok_q += 1
    dur = (t[-1] - t[0]) if len(t) > 1 else 1.0
    seq = [(rr, q) for rr, q in zip(root, qual) if rr >= 0]
    changes = sum(1 for i in range(1, len(seq)) if seq[i] != seq[i - 1])
    ref_changes = max(0, len(tl) - 1)
    span = (tl[-1][1] - tl[0][0]) if tl else dur
    return dict(name=item["name"], part=item["part"], genre=item["genre"], n=n, root=ok_r / max(n, 1), qual=ok_q / max(n, 1),
                cpm=changes / dur * 60, ref_cpm=ref_changes / max(span, 1) * 60, solo=float(solo.mean()) if len(solo) else 0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("engine"); ap.add_argument("--gset"); ap.add_argument("--idmt"); ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--args", default="", help="more arguments for the engine, space separated")
    ap.add_argument("--players", default="", help="GuitarSet players only (e.g. 5: the one the chord network never heard)")
    a = ap.parse_args()
    ARGS[:] = a.args.split()
    gs = data.guitarset(a.gset) if a.gset else []
    if a.players:
        gs = [it for it in gs if any(it["name"].startswith("gset %02d_" % int(p)) for p in a.players.split(","))]
    items = gs + (data.idmt(a.idmt) if a.idmt else [])
    if a.limit:
        items = items[:: max(1, len(items) // a.limit)]
    with ThreadPoolExecutor(4) as ex:
        res = [r for r in ex.map(lambda it: run(a.engine, it), items) if r["n"]]

    def line(rs, label):
        if rs:
            print("%-14s n=%3d  root %5.1f%%  root+maj/min %5.1f%%  changes a minute %5.1f (marked %4.1f)  called a solo %5.1f%%" % (
                label, len(rs), 100 * np.mean([r["root"] for r in rs]), 100 * np.mean([r["qual"] for r in rs]),
                np.mean([r["cpm"] for r in rs]), np.mean([r["ref_cpm"] for r in rs]), 100 * np.mean([r["solo"] for r in rs])))
    for src in ("gset", "idmt"):
        line([r for r in res if r["name"].startswith(src)], src)
    for p in ("comp", "solo"):
        line([r for r in res if r["name"].startswith("gset") and r["part"] == p], "gset " + p)
    for g in sorted({r["genre"] for r in res}):
        line([r for r in res if r["genre"] == g], "  " + g)


if __name__ == "__main__":
    main()
