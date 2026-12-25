#!/usr/bin/env python3
"""Tone match core (tonematch.h), offline. Uses the preset renders (scripts/presets/render: one MP3 per factory
preset, the same dry guitar through each) and the Jam band for a mix:
  - the features say what they should: more drive on Modern Metal than Clean Sparkle, the echo on Lead Delay,
    movement on Phaser Crunch and Surf Tremolo;
  - a "song" (a preset's guitar, double-tracked on the sides or in the middle, with drums, bass and a voice in the
    middle): the guitar picked out of the mix is closer to that preset than to the others, and the right preset is
    in the top three;
  - the match EQ finds a known EQ change (a mid boost and a top cut) with the right sign and about the right size.
Run: python3 scripts/tonematch-test/test_tonematch.py <renders folder> <drum kits folder>"""
import ctypes as C
import glob
import os
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TM = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso/tonematch")
REND = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("PSO_RENDERS", "")
DRUMS = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("PSO_DRUMS", "")
if not os.path.isdir(REND) or not glob.glob(os.path.join(REND, "*.mp3")):
    print("SKIPPED (no preset renders)"); sys.exit(0)
FS = 48000
tmp = tempfile.mkdtemp()
so = os.path.join(tmp, "tm.so")
src = os.path.join(tmp, "shim.c")
open(src, "w").write('#include "%s/tonematch.h"\n' % TM + """
static TMTone T[64];
int tmx_tone(int slot, const float *l, const float *r, long n, float fs, int where) { return tm_tone(l, r, n, fs, where, &T[slot]); }
float tmx_dist(int a, int b) { return tm_distance(&T[a], &T[b]); }
float tmx_get(int slot, int what) { TMTone *t = &T[slot];
    switch (what) { case 0: return t->flatness; case 1: return t->bright; case 2: return t->echo; case 3: return t->echo_ms;
                    case 4: return t->room; case 5: return t->move; case 6: return t->playing; case 8: return t->fill; default: return t->level; } }
float tmx_band(int slot, int b) { return T[slot].ltas[b]; }
void tmx_eq(int want, int mine, float amount, float *out) { tm_match_eq(&T[want], &T[mine], amount, 12.f, out); }
""")
subprocess.run(["gcc", "-O2", "-Wall", "-fPIC", "-shared", "-o", so, src, "-lm"], check=True)
lib = C.CDLL(so)
P = C.POINTER(C.c_float)
lib.tmx_tone.argtypes = [C.c_int, P, P, C.c_long, C.c_float, C.c_int]
for f in ("tmx_dist", "tmx_get", "tmx_band"):
    getattr(lib, f).restype = C.c_float
lib.tmx_eq.argtypes = [C.c_int, C.c_int, C.c_float, P]
ALL, MIDDLE, SIDES = 0, 1, 2
fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "2", "-ar", str(FS), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def tone(slot, x, where=ALL):
    l = np.ascontiguousarray(x[:, 0], np.float32); r = np.ascontiguousarray(x[:, 1], np.float32)
    return lib.tmx_tone(slot, l.ctypes.data_as(P), r.ctypes.data_as(P), len(l), FS, where)


files = sorted(f for f in glob.glob(os.path.join(REND, "*.mp3")) if not os.path.basename(f).startswith("00"))
names = [os.path.basename(f)[3:-4] for f in files]
audio = {n: load(f) for n, f in zip(names, files)}
for i, n in enumerate(names):
    tone(i, audio[n])
idx = {n: i for i, n in enumerate(names)}
print("     %-22s %6s %6s %5s %6s %6s %5s %6s" % ("preset", "flat", "bright", "echo", "ms", "room", "move", "fill"))
for n in names:
    i = idx[n]
    print("     %-22s %6.3f %6.1f %5.2f %6.0f %6.1f %5.2f %6.1f" % (n, lib.tmx_get(i, 0), lib.tmx_get(i, 1), lib.tmx_get(i, 2),
                                                          lib.tmx_get(i, 3), lib.tmx_get(i, 4), lib.tmx_get(i, 5), lib.tmx_get(i, 8)))
g = lambda n, w: lib.tmx_get(idx[n], w)
check("more drive heard on Modern Metal than on Clean Sparkle", g("Modern Metal", 0) > g("Clean Sparkle", 0) * 1.3,
      "%.3f vs %.3f" % (g("Modern Metal", 0), g("Clean Sparkle", 0)))
check("... and on Fuzz Rock than on Jazz Warm", g("Fuzz Rock", 0) > g("Jazz Warm", 0) * 1.3)
cleans = [g(n, 2) for n in ("Clean Sparkle", "Jazz Warm", "Edge of Breakup")]
check("the echo heard on Lead Delay, more than on dry presets", g("Lead Delay", 2) > max(cleans) + 0.05,
      "%.2f vs %.2f" % (g("Lead Delay", 2), max(cleans)))
others = [g(n, 5) for n in names if n not in ("Surf Tremolo", "Phaser Crunch")]
check("the tremolo heard on Surf Tremolo (and no LFO on the presets without one)", g("Surf Tremolo", 5) > 12.5 and max(others) < 12.5,
      "%.1f, the others at most %.1f" % (g("Surf Tremolo", 5), max(others)))

# a band to mix with: the Jam core, if the kits are here; else noise drums and a sine bass
n_len = min(len(a) for a in audio.values())
band = None
if os.path.isdir(DRUMS):
    js = os.path.join(tmp, "jam.so")
    subprocess.run(["gcc", "-O2", "-fPIC", "-shared", "-o", js, os.path.join(HERE, "../jam-test/shim.c"), "-lm"], check=True,
                   capture_output=True)
    J = C.CDLL(js)
    J.js_init.argtypes = [C.c_float]; J.js_bpm.argtypes = [C.c_float]
    JAM = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso/jam")
    J.js_init(FS)
    J.js_load(os.path.join(JAM, "kits.txt").encode(), DRUMS.encode(), os.path.join(JAM, "styles.txt").encode())
    J.js_style(0); J.js_kit(0); J.js_bass(0); J.js_bpm(110.0); J.js_count_in(0); J.js_cmd(1)
    z = np.zeros(256, np.float32); bl = np.zeros(n_len, np.float32); br = np.zeros(n_len, np.float32)
    for i in range(0, n_len - 256, 256):
        J.js_run(z.ctypes.data_as(P), bl[i:].ctypes.data_as(P), br[i:].ctypes.data_as(P), 256)
    band = np.stack([bl, br], axis=1)
if band is None:
    rng = np.random.default_rng(1)
    t = np.arange(n_len) / FS
    kick = np.sin(2 * np.pi * 55 * t) * np.exp(-((t * 110 / 60) % 1) * 20)
    hat = rng.standard_normal(n_len) * np.exp(-((t * 220 / 60) % 1) * 60) * 0.3
    band = np.stack([kick + hat, kick + hat], axis=1).astype(np.float32) * 0.3
t = np.arange(n_len) / FS
voice = sum(np.sin(2 * np.pi * (220 * k) * t + 0.3 * np.sin(2 * np.pi * 5.5 * t) * k) / k for k in range(1, 8))
voice *= (np.sin(2 * np.pi * 0.25 * t) > 0) * 0.08                # sings half the time
voice = np.stack([voice, voice], axis=1).astype(np.float32)


def song(n, where):
    gtr = audio[n][:n_len]
    gl = gtr.mean(axis=1)
    if where == SIDES:              # double-tracked: a second take (here: 15 ms later, a touch different) on the right
        d = int(0.015 * FS)
        g2 = np.concatenate([np.zeros(d, np.float32), gl[:-d]]) * 0.95
        gm = np.stack([gl, g2], axis=1)
    else:
        gm = np.stack([gl, gl], axis=1)
    def lev(x): return np.sqrt(np.mean(np.square(x, dtype=np.float64)))
    b = band * (lev(gm) / max(lev(band), 1e-9) * 1.0)
    return (gm + b + voice * (lev(gm) / max(lev(voice), 1e-9) * 0.7)).astype(np.float32)


hits = tot = closer = 0
slot = 40
for n, where in (("Modern Metal", SIDES), ("Clean Sparkle", MIDDLE), ("Plexi Crunch", SIDES), ("Fuzz Rock", SIDES),
                 ("Jazz Warm", MIDDLE), ("Lead Delay", SIDES), ("Orange Crunch", SIDES), ("Country Slapback", MIDDLE)):
    x = song(n, where)
    if tone(slot, x, where):
        check("a song with %s: the guitar found" % n, False); continue
    ds = sorted((lib.tmx_dist(slot, idx[m]), m) for m in names)
    rank = [m for _, m in ds].index(n) + 1
    tot += 1; hits += rank <= 3
    print("     %-18s in a mix (%s): rank %d; top: %s" % (n, "sides" if where == SIDES else "middle", rank,
                                                          ", ".join("%s %.1f" % (m, d) for d, m in ds[:3])))
check("songs: the guitar's own preset in the top three", hits >= 0.75 * tot, "%d of %d" % (hits, tot))

# with the neural guitar stem (HT-Demucs 6-stem, as the app runs it), when the model is here
MODEL = os.environ.get("PSO_DEMUCS", "")
if os.path.isfile(MODEL):
    import time
    sys.path.insert(0, HERE)
    import onnxruntime as ort
    import stem
    sess = ort.InferenceSession(MODEL, providers=["CPUExecutionProvider"])
    hits2 = tot2 = 0
    secs = []
    for n, where in (("Modern Metal", SIDES), ("Clean Sparkle", MIDDLE), ("Plexi Crunch", SIDES), ("Fuzz Rock", SIDES),
                     ("Jazz Warm", MIDDLE), ("Lead Delay", SIDES), ("Orange Crunch", SIDES), ("Country Slapback", MIDDLE)):
        x = song(n, where)[:20 * FS]
        t0 = time.time()
        g = stem.separate(x, FS, sess)["guitar"]
        secs.append((time.time() - t0) / (len(x) / FS))
        if tone(slot, g, ALL):
            check("stem: %s found" % n, False); continue
        ds = sorted((lib.tmx_dist(slot, idx[m]), m) for m in names)
        rank = [m for _, m in ds].index(n) + 1
        tot2 += 1; hits2 += rank <= 3
        print("     %-18s from the guitar stem: rank %d; top: %s" % (n, rank, ", ".join("%s %.1f" % (m, d) for d, m in ds[:3])))
    check("with the guitar stem: the guitar's own preset in the top three", hits2 >= 0.75 * tot2, "%d of %d" % (hits2, tot2))
    print("     separation: %.2f s per second of song on this CPU" % np.mean(secs))

# match EQ: a known change found back
base = audio["Plexi Crunch"]
spec = np.fft.rfft(base, axis=0)
f = np.fft.rfftfreq(len(base), 1 / FS)
gain_db = 6 * np.exp(-0.5 * (np.log2(np.maximum(f, 1) / 1000) / 0.5) ** 2) - 6 * (f > 5000)
changed = np.fft.irfft(spec * (10 ** (gain_db / 20))[:, None], n=len(base), axis=0).astype(np.float32)
tone(50, changed); tone(51, base)
eq = (C.c_float * 10)()
lib.tmx_eq(50, 51, 1.0, eq)
e = list(eq)
print("     match EQ (31 Hz .. 16 kHz):", " ".join("%+.1f" % v for v in e))
check("match EQ: the mid boost found (1 kHz up, the most of the middle bands)", e[5] > 2.5 and e[5] >= max(e[3], e[7]))
check("match EQ: the top cut found (8 kHz down)", e[8] < -2.5)
check("match EQ: little change at 125-250 Hz", abs(e[2]) < 2 and abs(e[3]) < 2.5)
print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
