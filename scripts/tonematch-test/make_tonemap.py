#!/usr/bin/env python3
"""The tone map for tone match: the favourite amps, drives and cabs at many settings, each rendered from a reference
dry guitar through the pedal's own plugins and stored as its tone, with the chain that made it. On the pedal, a
song's guitar finds its nearest points in a millisecond (pso-tonematch nearest); a few renders on the player's own
guitar then refine them (tonebuild.py).
Points: every amp at 7 gains through every cab (and its own cab when it has one); every drive at 2 gains in front of
every amp (middle gain, the 2x12); every amp with its tone knobs low and high.
Run (with the render harness, scripts/presets/render/setup.sh):
  python3 scripts/tonematch-test/make_tonemap.py <render work dir> <dry guitar (any audio file)> <user-files with IRs>
Writes userpatches/overlay/rootfs/usr/lib/pso/tonematch/tonemap.txt. On an arm64 machine, set HOST=<native host>."""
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
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", DRY, "-f", "f32le", "-ac", "1", "-ar", str(FS), "-"], capture_output=True, check=True).stdout
dry = np.frombuffer(raw, np.float32)
# the reference: the loudest 4 s (playing, not silence), at the level a guitar reaches the amp (-18 dBFS RMS)
n = int(T.SECONDS * FS)
e = np.convolve(dry.astype(np.float64) ** 2, np.ones(FS // 2), "valid")
start = int(np.argmax([e[i:i + n - FS // 2].mean() for i in range(0, max(1, len(e) - n), FS // 4)]) * (FS // 4)) if len(dry) > n else 0
ref = dry[start:start + n]
ref = (ref * (10 ** (-18 / 20) / (np.sqrt(np.mean(ref.astype(np.float64) ** 2)) + 1e-12))).astype(np.float32)
ref.tofile(os.path.join(tmp, "dry.f32"))
open(os.path.join(tmp, "t.txt"), "w").write("t | " + " ".join(["0"] * 29) + "\n")
cat = T.Catalog(lv2_dirs=(os.path.join(RT, ".lv2"),), user_files=UF)
b = T.Builder(os.path.join(tmp, "t.txt"), os.path.join(tmp, "dry.f32"), catalog=cat, host=host, tm=tm, workers=os.cpu_count(), log=print)
default_ir = next((i for i in cat.irs if "2x12" in i), cat.irs[0])
states = []
for a in cat.amps:
    cabs = list(cat.irs) + (["own"] if a in cat.cab_amps else [])
    for g in (0.1, 0.25, 0.4, 0.55, 0.7, 0.85, 1.0):
        for c in cabs:
            states.append({"amp": a, "gain": g, "cab": c})
    for r in ("bass", "mid", "treble", "presence", "tone"):
        if r in T.knob_roles(a):
            for v in (0.15, 0.85):
                states.append({"amp": a, "gain": 0.55, "cab": default_ir, "tone": {r: v}})
    for d in cat.drives:
        for g in (0.3, 0.75):
            states.append({"amp": a, "gain": 0.4, "cab": default_ir, "drive": d, "dgain": g})
            # a fuzz or a Big Muff into a clean, loud amp (the Hiwatt way: Gilmour)
            states.append({"amp": a, "gain": 0.12, "cab": default_ir, "drive": d, "dgain": g})
print("%d points" % len(states))
t0 = time.time()
lines = []
for i in range(0, len(states), 64):
    batch = states[i:i + 64]
    for st, tone in zip(batch, b.tones([b.chain(s) for s in batch])):
        if tone:
            lines.append(json.dumps(st, separators=(",", ":")) + " | " + tone)
    print("  %d of %d, %.0f s" % (min(i + 64, len(states)), len(states), time.time() - t0), flush=True)
b.close()
with open(OUT, "w") as f:
    f.write("# Tone map (scripts/tonematch-test/make_tonemap.py): a chain as JSON | its tone (as pso-tonematch fingerprint)\n")
    f.write("# reference: %s, %d points, %s\n" % (os.path.basename(DRY), len(lines), time.strftime("%Y-%m-%d")))
    f.write("\n".join(lines) + "\n")
print("%d points in %s" % (len(lines), OUT))
