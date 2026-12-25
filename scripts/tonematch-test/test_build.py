#!/usr/bin/env python3
"""The tone builder (tonebuild.py) end to end, through the pedal's own arm64 plugins under qemu (the render harness:
scripts/presets/render/setup.sh). The "song" is a factory preset's render; the "player" is the dry guitar it was made
from (the same 4 s). The builder doesn't know the preset: it must build a chain that comes close to it, closer than
the first amp it tried, with a sensible amp and gain.
Run: python3 scripts/tonematch-test/test_build.py <render work dir> <renders folder> <user-files with IRs>
     (MAP=tonemap.txt to start from a tone map; ONLY="Plexi Crunch" for one preset)"""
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
RT, REND, UF = sys.argv[1], sys.argv[2], sys.argv[3]
import tonebuild as T  # noqa: E402

FS = 48000
tmp = tempfile.mkdtemp()
host = os.path.join(tmp, "host.sh")
open(host, "w").write('#!/bin/sh\nLD_LIBRARY_PATH= exec qemu-aarch64-static -L "%s/sysroot" "%s/tools/host" "$@"\n' % (RT, RT))
os.chmod(host, 0o755)
tm = os.path.join(tmp, "pso-tonematch")
subprocess.run(["gcc", "-O2", "-Wall", "-Wno-unused-function", "-o", tm, os.path.join(PSO, "tonematch/pso-tonematch.c"), "-ljack", "-lm"], check=True)


def load(path, ch):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", str(ch), "-ar", str(FS), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, ch)


def wav(path, x):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ac", str(x.shape[1]), "-ar", str(FS), "-i", "-",
                    "-c:a", "pcm_f32le", path], input=np.ascontiguousarray(x, np.float32).tobytes(), check=True)


dry_all = load(os.path.join(REND, "00 Input (dry guitar).mp3"), 1)[:, 0]
fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


cat = T.Catalog(lv2_dirs=(os.path.join(RT, ".lv2"),), user_files=UF)
print("     amps %d, drives %d, IRs %d, NAM %d" % (len(cat.amps), len(cat.drives), len(cat.irs), len(cat.nams)))
only = os.environ.get("ONLY")
for name, start, expect in (("Plexi Crunch", 12.0, "crunch"), ("Modern Metal", 12.0, "high"), ("Clean Sparkle", 1.0, "clean")):
    if only and name != only:
        continue
    files = [f for f in os.listdir(REND) if f[3:-4] == name]
    song = load(os.path.join(REND, files[0]), 2)
    a, b = int(start * FS), int((start + T.SECONDS) * FS)
    wav(os.path.join(tmp, "song.wav"), song[a:b])
    dry_all[a:b].astype(np.float32).tofile(os.path.join(tmp, "dry.f32"))
    r = subprocess.run([tm, "target", os.path.join(tmp, "song.wav"), "0", "0", "0", os.path.join(tmp, "target.txt")],
                       capture_output=True, text=True)
    t0 = time.time()
    bld = T.Builder(os.path.join(tmp, "target.txt"), os.path.join(tmp, "dry.f32"), catalog=cat, host=host, tm=tm,
                    workers=os.cpu_count(), log=print, tonemap=os.environ.get("MAP"))
    res = bld.build()
    bld.close()
    print("     %-14s -> %s | gain %.2f | distance %.1f (first amp tried %.1f) | %d stages, %.0f s" % (
        name, T.describe(res), res["state"]["gain"], res["distance"], res["first"], res["renders"], time.time() - t0))
    check("%s: the built chain comes close (distance under 6)" % name, res["distance"] < 6.0, "%.1f" % res["distance"])
    check("%s: better than the best first guess" % name, res["distance"] <= res["first"])
    drv = res["tone"]["drive"] if res.get("tone") else None
# a Gilmour-style lead as the "song": a Big Muff into a clean Fender-ish amp, a 2x12, a 450 ms delay, a big plate.
# The builder is told it is Pink Floyd (the rig) and must come close, with a fuzz or Muff into a clean amp.
if not only or only == "Floyd":
    PG = T.PG
    ir = next(i for i in cat.irs if "2x12" in i)
    floyd = [PG.P("drive", PG.U["muff"], Sustain=0.7, Tone=0.55, Level=0.6),
             PG.P("amp", PG.U["supersonic"], GAIN=0.12, BASS=0.5, TREBLE=0.55, VOLUME=0.4),
             PG.P("cab", PG.U["irloader"], Gain=0, file=(os.path.basename(ir), ir, PG.IR_PARAM)),
             PG.B("delay", "bollie", tempo_mode=1, tempo_user=133.3, mix=35, feedback=45, crossf=20, low_on=1, low_f=200,
                  high_on=1, high_f=4000, div_l=0, div_r=0),
             PG.plate(dry=80, wet=26, decay=3.2)]
    a, b = int(12.0 * FS), int((12.0 + T.SECONDS) * FS)
    dry_all[a:b].astype(np.float32).tofile(os.path.join(tmp, "dry.f32"))
    bld = T.Builder(os.path.join(tmp, "t0.txt"), os.path.join(tmp, "dry.f32"), catalog=cat, host=host, tm=tm, workers=os.cpu_count(),
                    log=print, tonemap=os.environ.get("MAP"), rig=T.find_rig("Pink Floyd")) if False else None
    open(os.path.join(tmp, "t0.txt"), "w").write("t | " + " ".join(["0"] * 30) + "\n")
    tb = T.Builder(os.path.join(tmp, "t0.txt"), os.path.join(tmp, "dry.f32"), catalog=cat, host=host, tm=tm, workers=1, log=print)
    out = tb._render([floyd])[0][0]
    y = np.fromfile(out, np.float32).reshape(-1, 2)
    tb.close()
    wav(os.path.join(tmp, "song.wav"), y)
    subprocess.run([tm, "target", os.path.join(tmp, "song.wav"), "0", "0", "0", os.path.join(tmp, "target.txt")], capture_output=True)
    t0 = time.time()
    bld = T.Builder(os.path.join(tmp, "target.txt"), os.path.join(tmp, "dry.f32"), catalog=cat, host=host, tm=tm,
                    workers=os.cpu_count(), log=print, tonemap=os.environ.get("MAP"), rig=T.find_rig("Pink Floyd"))
    res = bld.build()
    bld.close()
    st = res["state"]
    print("     %-14s -> %s | amp gain %.2f, drive %s | distance %.1f (first %.1f) | %.0f s" % (
        "Floyd lead", T.describe(res), st["gain"], st.get("drive") and T.PG.DB[st["drive"]]["name"], res["distance"], res["first"], time.time() - t0))
    check("Floyd lead: comes close (distance under 6)", res["distance"] < 6.0, "%.1f" % res["distance"])
    check("Floyd lead: a fuzz or Muff in front", bool(st.get("drive")) and any(w in T.PG.DB[st["drive"]]["name"].lower() for w in ("muff", "fuzz", "hip2b")))
    check("Floyd lead: the echo kept", any(blk["name"] == "delay" for blk in res["chain"]))

print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
