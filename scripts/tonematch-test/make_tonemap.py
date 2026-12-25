#!/usr/bin/env python3
"""The tone map for tone match: the favourite amps, drives and cabs at many settings, each rendered from a reference
dry guitar through the pedal's own plugins and stored as its tone, with the chain that made it. On the pedal, a
song's guitar finds its nearest points in a millisecond (pso-tonematch nearest); a few renders on the player's own
guitar then refine them (tonebuild.py).
Points: for every amp and cab (its own cab too, when it has one), a Latin hypercube over all its knobs at once (gain,
bass, mid, treble, presence, tone); for every drive in front of every amp, the same with the drive's gain; all of it
for each reference guitar (single coils, humbuckers), each point marked with its reference.
Run (with the render harness, scripts/presets/render/setup.sh):
  python3 scripts/tonematch-test/make_tonemap.py <render work dir> <dry guitars, by commas> <user-files with IRs>
  (PER=60: samples per amp and cab)
Writes userpatches/overlay/rootfs/usr/lib/pso/tonematch/tonemap.txt (CI: .github/workflows/tonemap.yml publishes it). On an arm64 machine, set HOST=<native host>."""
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

RT, DRY, UF = sys.argv[1], sys.argv[2], sys.argv[3]
OUT = os.path.join(PSO, "tonematch/tonemap.txt")
FS = 48000
tmp = tempfile.mkdtemp()
host = os.environ.get("HOST")
if not host:
    host = os.path.join(tmp, "host.sh")
    open(host, "w").write('#!/bin/sh\nLD_LIBRARY_PATH= exec qemu-aarch64-static -L "%s/sysroot" "%s/tools/host" "$@"\n' % (RT, RT))
    os.chmod(host, 0o755)
tm = os.path.join(tmp, "pso-tonematch")
subprocess.run(["gcc", "-O2", "-Wall", "-Wno-unused-function", "-o", tm, os.path.join(PSO, "tonematch/pso-tonematch.c"), "-ljack", "-lm"], check=True)
REFS = DRY.split(",")                      # several reference guitars: one map, each point marked with its reference
PER = int(os.environ.get("PER", "60"))    # samples per amp and cab (no drive); a third of that per amp, drive and cab
rng = __import__("random").Random(7)


def lhs(n, dims):
    """n points in [0, 1]^dims, one in each of n slices of every dimension (Latin hypercube): every knob's whole
    range covered evenly, every combination of knobs mixed, with far fewer points than a grid."""
    cols = []
    for _ in range(dims):
        c = [(k + rng.random()) / n for k in range(n)]
        rng.shuffle(c)
        cols.append(c)
    return [[cols[d][k] for d in range(dims)] for k in range(n)]


def reference(path, k):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(FS), "-"], capture_output=True, check=True).stdout
    dry = np.frombuffer(raw, np.float32)
    # the loudest 4 s (playing, not silence), at the level a guitar reaches the amp (-18 dBFS RMS)
    n = int(T.SECONDS * FS)
    best, be = 0, -1.0
    for o in range(0, max(1, len(dry) - n), FS // 4):
        e = float(np.mean(dry[o:o + n].astype(np.float64) ** 2))
        if e > be:
            be, best = e, o
    ref = dry[best:best + n]
    ref = (ref * (10 ** (-18 / 20) / (np.sqrt(np.mean(ref.astype(np.float64) ** 2)) + 1e-12))).astype(np.float32)
    f = os.path.join(tmp, "dry%d.f32" % k)
    ref.tofile(f)
    return f


open(os.path.join(tmp, "t.txt"), "w").write("t | " + " ".join(["0"] * 30) + "\n")
cat = T.Catalog(lv2_dirs=tuple(os.environ.get("LV2_DIRS", os.path.join(RT, ".lv2")).split(":")), user_files=UF)
print("amps %d, drives %d, IRs %d" % (len(cat.amps), len(cat.drives), len(cat.irs)))
default_ir = next((i for i in cat.irs if "2x12" in i), cat.irs[0])
states = []
for a in cat.amps:
    roles = [r for r in ("gain", "bass", "mid", "treble", "presence", "tone") if r in T.knob_roles(a)]
    cabs = list(cat.irs) + (["own"] if a in cat.cab_amps else [])
    for c in cabs:
        for x in lhs(PER, len(roles)):
            v = dict(zip(roles, x))
            states.append({"amp": a, "gain": round(v.pop("gain", 0.5), 3), "cab": c, "tone": {k: round(t, 3) for k, t in v.items()}})
    for d in cat.drives:
        for c in cabs[:2]:
            for x in lhs(max(4, PER // 3), len(roles) + 1):
                v = dict(zip(roles + ["dgain"], x))
                dg = v.pop("dgain")
                states.append({"amp": a, "gain": round(v.pop("gain", 0.5), 3), "cab": c, "drive": d, "dgain": round(dg, 3),
                               "tone": {k: round(t, 3) for k, t in v.items()}})
print("%d points per reference, %d references" % (len(states), len(REFS)))
t0 = time.time()
lines, heads = [], []
for k, path in enumerate(REFS):
    dry = reference(path, k)
    b = T.Builder(os.path.join(tmp, "t.txt"), dry, catalog=cat, host=host, tm=tm, workers=os.cpu_count(), log=print)
    # the reference's own tone (dry), so the pedal can tell which reference sounds most like the player's guitar
    mono = np.fromfile(dry, np.float32)
    np.stack([mono, mono], axis=1).astype(np.float32).tofile(os.path.join(tmp, "st.f32"))
    r = subprocess.run([tm, "tones", "%.3f" % T.SECONDS, os.path.join(tmp, "st.f32")], capture_output=True, text=True)
    ref_tone = r.stdout.split("|", 1)[1].strip() if "|" in r.stdout else ""
    for i in range(0, len(states), 256):
        batch = states[i:i + 256]
        for st, tone in zip(batch, b.tones([b.chain(s) for s in batch])):
            if tone:
                lines.append(json.dumps(dict(st, ref=k), separators=(",", ":")) + " | " + tone)
        print("  ref %d: %d of %d, %.0f s" % (k, min(i + 256, len(states)), len(states), time.time() - t0), flush=True)
    heads.append("#ref %d %s | %s" % (k, os.path.basename(path).replace(" ", "_"), ref_tone))
b.close()
with open(OUT, "w") as f:
    f.write("# Tone map (scripts/tonematch-test/make_tonemap.py): a chain as JSON | its tone (as pso-tonematch fingerprint)\n")
    f.write("# %d points, %s\n" % (len(lines), time.strftime("%Y-%m-%d")))
    f.write("\n".join(heads) + "\n")
    f.write("\n".join(lines) + "\n")
print("%d points in %s" % (len(lines), OUT))
