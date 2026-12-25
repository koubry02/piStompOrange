#!/usr/bin/env python3
"""Tone match on real songs, with their own stems as the answer key (MUSDB18 7 s excerpts, CC BY 4.0: zenodo record
3270814, MUSDB18-7-STEMS.zip; the "other" stem of a rock song is mostly its guitars).
For each song:
  1. separation: the guitars demucs.cpp picks out of the mix (the mix less its drums, bass, vocals and piano), read as a
     tone, against the tone of the real
     guitars ("other" stem); the same for the mix without the model (place and harmonic-percussive);
  2. building: a chain built from the separated guitar (the player: a reference dry guitar), rendered, and scored
     against the real guitars, next to the closest factory preset's fingerprint. The built one should be closer.
Run: python3 scripts/tonematch-test/test_songs.py <musdb7 folder> <demucs.cpp.main> <ggml model> <render work dir>
     <renders folder> <user-files with IRs>      (MAP=tonemap.txt to seed the builder)"""
import glob
import json
import os
import subprocess
import sys
import tempfile
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PSO = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso")
sys.path.insert(0, PSO)
import tonebuild as T  # noqa: E402

MUS, DEMUCS, MODEL, RT, REND, UF = sys.argv[1:7]
SONGS = ["Hollow Ground - Left Blind", "Dark Ride - Burning Bridges", "Johnny Lokke - Promises & Lies", "ANiMAL - Rockshow",
         "Music Delta - 80s Rock", "Music Delta - Grunge", "Music Delta - Britpop", "Music Delta - Country1"]
FS = 48000
tmp = tempfile.mkdtemp()
host = os.path.join(tmp, "host.sh")
open(host, "w").write('#!/bin/sh\nLD_LIBRARY_PATH= exec qemu-aarch64-static -L "%s/sysroot" "%s/tools/host" "$@"\n' % (RT, RT))
os.chmod(host, 0o755)
tm = os.path.join(tmp, "pso-tonematch")
subprocess.run(["gcc", "-O2", "-Wall", "-Wno-unused-function", "-o", tm, os.path.join(PSO, "tonematch/pso-tonematch.c"), "-ljack", "-lm"], check=True)


def ffm(args, **k):
    return subprocess.run(["ffmpeg", "-v", "error", "-y"] + args, capture_output=True, **k)


def target(wav, where, out):
    r = subprocess.run([tm, "target", wav, str(where), "0", "0", out], capture_output=True, text=True)
    return r.returncode == 0


def dist(t1, t2):
    """Distance between two target files (one as a one-line map, the other as the target)."""
    line = open(t2).read().split("|", 1)[1].strip()
    m = os.path.join(tmp, "m.txt")
    open(m, "w").write('{"x":1} | ' + line + "\n")
    r = subprocess.run([tm, "nearest", t1, m, "1"], capture_output=True, text=True)
    return json.loads(r.stdout.splitlines()[0])["d"]


fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


# the "player": the reference dry guitar (the renders' input), 4 s of playing
raw = ffm(["-i", os.path.join(REND, "00 Input (dry guitar).mp3"), "-f", "f32le", "-ac", "1", "-ar", str(FS), "-"]).stdout
dry = np.frombuffer(raw, np.float32)[int(12 * FS):int((12 + T.SECONDS) * FS)].copy()
dry.tofile(os.path.join(tmp, "dry.f32"))
cat = T.Catalog(lv2_dirs=(os.path.join(RT, ".lv2"),), user_files=UF)
prints = os.path.join(PSO, "tonematch/fingerprints.txt")
rows = []
for name in SONGS:
    f = glob.glob(os.path.join(MUS, "*", name + ".stem.mp4"))
    if not f:
        print("     (no %s)" % name)
        continue
    d = os.path.join(tmp, name.replace(" ", "_"))
    os.makedirs(d, exist_ok=True)
    mix, gtr = os.path.join(d, "mix.wav"), os.path.join(d, "other.wav")
    ffm(["-i", f[0], "-map", "0:0", "-ar", "44100", "-ac", "2", mix])
    ffm(["-i", f[0], "-map", "0:3", "-ar", "44100", "-ac", "2", gtr])
    t0 = time.time()
    r = subprocess.run([DEMUCS, MODEL, mix, d], capture_output=True, text=True, env=dict(os.environ, OMP_NUM_THREADS=str(os.cpu_count())))
    sep_s = time.time() - t0
    stem = os.path.join(d, "guitars.wav")       # as the pedal does: the mix less drums, bass, vocals and piano
    subprocess.run([tm, "residual", mix, d, stem], capture_output=True)
    t_true, t_stem, t_mix = (os.path.join(d, x) for x in ("true.txt", "stem.txt", "mix.txt"))
    if not (target(gtr, 0, t_true) and target(stem, 0, t_stem)):
        print("     %s: no guitar to read" % name)
        continue
    # without the model: the best of the places (as the pedal does without it)
    best_mix = min((dist(t_true, t_mix) if target(mix, w, t_mix) else 99, w) for w in (1, 2))
    d_stem = dist(t_true, t_stem)
    # the factory presets: the one closest to the real guitars (an oracle: the pedal never hears them alone), and the
    # one the pedal would pick from the separated guitars, scored against the real ones (the fair comparison)
    fp_map = prints.replace("fingerprints.txt", "fp_map.txt")
    with open(fp_map, "w") as fo:
        for l in open(prints):
            if "|" in l and not l.startswith("#"):
                n, v = l.split("|", 1)
                fo.write(json.dumps({"name": n.strip()}) + " | " + v.strip() + "\n")
    r = subprocess.run([tm, "nearest", t_true, fp_map, "1"], capture_output=True, text=True)
    fp = json.loads(r.stdout.splitlines()[0])
    r = subprocess.run([tm, "nearest", t_stem, fp_map, "1"], capture_output=True, text=True)
    pick = json.loads(r.stdout.splitlines()[0])["chain"]["name"]
    one = os.path.join(tmp, "one.txt")
    with open(one, "w") as fo:
        fo.writelines(l for l in open(fp_map) if l.startswith(json.dumps({"name": pick}) + " |"))
    r = subprocess.run([tm, "nearest", t_true, one, "1"], capture_output=True, text=True)
    d_pick = json.loads(r.stdout.splitlines()[0])["d"]
    os.remove(fp_map)
    # building from the separated guitar; the result rendered and scored against the real guitars
    t0 = time.time()
    b = T.Builder(t_stem, os.path.join(tmp, "dry.f32"), catalog=cat, host=host, tm=tm, workers=os.cpu_count(), log=lambda m: None,
                  tonemap=os.environ.get("MAP"))
    res = b.build()
    b.target = t_true
    d_built = b.score([res["chain"]])[0][0]
    b.close()
    rows.append((name, d_stem, best_mix[0], d_pick, d_built, res["rendered"], fp["d"]))
    print("     %-32s sep %.0fs | guitars vs real %.1f, mix %.1f | factory preset picked %.1f (%s), best %.1f (%s) | built %.1f (%d renders, %.0fs): %s" % (
        name, sep_s, d_stem, best_mix[0], d_pick, pick, fp["d"], fp["chain"]["name"], d_built, res["rendered"], time.time() - t0,
        T.describe(res)), flush=True)
if rows:
    a = np.array([r[1:5] for r in rows])
    print("     renders per song: %.0f on average" % np.mean([r[5] for r in rows]))
    check("the guitar stem reads closer to the real guitars than the mix does (on average)", a[:, 0].mean() < a[:, 1].mean(),
          "%.1f vs %.1f" % (a[:, 0].mean(), a[:, 1].mean()))
    check("the built presets sound closer to the real guitars than the factory preset the pedal would pick (on average)",
          a[:, 3].mean() < a[:, 2].mean(), "%.1f vs %.1f" % (a[:, 3].mean(), a[:, 2].mean()))
    check("... in most songs", (a[:, 3] < a[:, 2]).sum() >= 0.6 * len(rows), "%d of %d" % ((a[:, 3] < a[:, 2]).sum(), len(rows)))
    print("     (the factory preset closest to the real guitars, which the pedal can't know: %.1f on average)" % np.mean([r[6] for r in rows]))
print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
