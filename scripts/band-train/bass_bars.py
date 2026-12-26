#!/usr/bin/env python3
"""The band's bass player, learned from real bass lines: every 4/4 bar of the bass parts in the Lakh MIDI Dataset's
clean subset (Colin Raffel, CC BY 4.0; colinraffel.com/projects/lmd), on a grid of sixteen steps, as the notes
pso-jam's styles write them: R root, 5 fifth, 8 octave, 3 third, 7 seventh, w a scale step, a a half step (a
passing or leading note), x a dead note, - held, . rest; with how hard each note is played and how far off the grid.
Bars that only a few songs share are dropped (a song's own melody), the rest counted: the library holds how real
bass players play each groove, never a song.
   python3 bass_bars.py extract <clean_midi dir> <out.npz>     every bar of every song (4 processes)
   python3 bass_bars.py library <out.npz> <bass_library.h>     the common patterns, for jam/bassplayer.h"""
import glob
import os
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np

STEPS = 16


def degree(iv):
    iv %= 12
    return {0: "R", 7: "5", 3: "3", 4: "3", 10: "7", 11: "7", 2: "w", 5: "w", 9: "w", 1: "a", 6: "a", 8: "a"}[iv]


def bars_of(path):
    import pretty_midi
    try:
        pm = pretty_midi.PrettyMIDI(path)
    except Exception:
        return []
    ts = pm.time_signature_changes
    if any(t.numerator != 4 or t.denominator != 4 for t in ts):
        return []
    bass = [i for i in pm.instruments if not i.is_drum and 32 <= i.program <= 39 and len(i.notes) > 32]
    if not bass:
        return []
    inst = max(bass, key=lambda i: len(i.notes))
    beats = pm.get_beats()
    downs = pm.get_downbeats()
    if len(beats) < 16 or len(downs) < 4:
        return []
    notes = sorted(inst.notes, key=lambda n: n.start)
    starts = np.array([n.start for n in notes])
    out = []
    for d0, d1 in zip(downs[:-1], downs[1:]):
        bb = beats[(beats >= d0 - 1e-6) & (beats < d1 - 1e-6)]
        if len(bb) != 4:
            continue
        beat_len = np.diff(np.append(bb, d1))
        grid = np.array([bb[s // 4] + (s % 4) / 4.0 * beat_len[s // 4] for s in range(STEPS)])
        step_len = beat_len.mean() / 4.0
        sel = np.nonzero((starts >= d0 - step_len / 2) & (starts < d1 - step_len / 2))[0]
        if len(sel) == 0:
            continue
        # the bar's root: the lowest note starting on the one, else the lowest note sounding most of the bar
        first = [notes[i] for i in sel if abs(notes[i].start - grid[0]) < step_len / 2]
        if first:
            root = min(n.pitch for n in first)
        else:
            dur = Counter()
            for i in sel:
                dur[notes[i].pitch % 12] += notes[i].end - notes[i].start
            pc = dur.most_common(1)[0][0]
            root = min(notes[i].pitch for i in sel if notes[i].pitch % 12 == pc)
        pat = ["."] * STEPS
        vel = [0] * STEPS
        ms = [0] * STEPS
        ok = True
        for i in sel:
            n = notes[i]
            s = int(round((n.start - d0) / step_len))
            s = min(max(s, 0), STEPS - 1)
            if pat[s] not in ".-":
                continue
            off = (n.start - grid[s]) * 1000.0
            if abs(off) > 60:
                ok = False
                break
            dead = n.velocity < 45 and (n.end - n.start) < 0.6 * step_len
            pat[s] = "x" if dead else degree(n.pitch - root)
            if not dead and n.pitch - root == 12:
                pat[s] = "8"
            vel[s] = n.velocity
            ms[s] = int(round(off))
            # held through the following steps
            hold = int(round((n.end - n.start) / step_len))
            for h in range(s + 1, min(STEPS, s + hold)):
                if pat[h] == ".":
                    pat[h] = "-"
        if ok and any(c not in ".-" for c in pat):
            out.append(("".join(pat), vel, ms))
    return out


def extract(src, dst):
    files = sorted(glob.glob(os.path.join(src, "**", "*.mid"), recursive=True))
    pats, vels, mss, song = [], [], [], []
    with ProcessPoolExecutor(4) as ex:
        for k, bars in enumerate(ex.map(bars_of, files, chunksize=16)):
            for p, v, m in bars:
                pats.append(p); vels.append(v); mss.append(m); song.append(k)
    np.savez(dst, pats=np.array(pats), vels=np.array(vels, np.uint8), ms=np.array(mss, np.int8), song=np.array(song))
    print("%d bars from %d songs (of %d files)" % (len(pats), len(set(song)), len(files)))


def library(src, dst, keep=3000, min_songs=8):
    z = np.load(src)
    pats, vels, ms, song = z["pats"], z["vels"], z["ms"], z["song"]
    by = defaultdict(list)
    for i, p in enumerate(pats):
        by[p].append(i)
    rows = []
    for p, idx in by.items():
        songs = len(set(song[idx].tolist()))
        if songs < min_songs:
            continue
        v = vels[idx].astype(float); m = ms[idx].astype(float)
        on = np.array([c not in ".-" for c in p])
        mv = np.where(on, np.median(v, 0), 0)
        mm = np.where(on, np.median(m, 0), 0)
        rows.append((songs, p, mv, mm))
    rows.sort(key=lambda r: -r[0])
    rows = rows[:keep]
    with open(dst, "w") as f:
        f.write("/* The band's bass player's library (scripts/band-train/bass_bars.py, from the Lakh MIDI Dataset's clean\n"
                " * subset, CC BY 4.0): bars real bass players play, each in at least %d songs; never edit by hand.\n"
                " * Per bar: 16 steps (R 5 8 3 7 w a x - .), how many songs play it, each step's strength (0..127) and\n"
                " * timing (ms off the grid). */\n" % min_songs)
        f.write("#define BL_N %d\n" % len(rows))
        f.write("static const char BL_PAT[BL_N][17] = {\n%s\n};\n" % ",\n".join('    "%s"' % r[1] for r in rows))
        f.write("static const unsigned short BL_SONGS[BL_N] = { %s };\n" % ", ".join(str(r[0]) for r in rows))
        f.write("static const unsigned char BL_VEL[BL_N][16] = {\n%s\n};\n" % ",\n".join(
            "    { %s }" % ", ".join(str(int(x)) for x in r[2]) for r in rows))
        f.write("static const signed char BL_MS[BL_N][16] = {\n%s\n};\n" % ",\n".join(
            "    { %s }" % ", ".join(str(int(x)) for x in r[3]) for r in rows))
    print("%d patterns kept (of %d distinct bars); the most common: %s" % (len(rows), len(by), [r[1] for r in rows[:8]]))


if __name__ == "__main__":
    if sys.argv[1] == "extract":
        extract(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "library":
        library(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
