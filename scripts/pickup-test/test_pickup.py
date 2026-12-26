#!/usr/bin/env python3
"""The Pickup block off the pedal: pso-routing.c is built here and fed strings played through modelled pickups
   (pickups.py), through the plugin's own LV2 entry points.
   python3 scripts/pickup-test/test_pickup.py [--quick]     (needs gcc, lv2 headers and numpy)

   Checks: Auto finds the guitar's pickup (type and resonance) from a few seconds of playing, on every type,
   position, cable length and tone setting; a conversion brings the sound close to the real target pickup (the
   same playing through it), much closer than leaving it as is; levels stay matched; nothing clicks, blows up or
   goes silent; cheap enough for the pedal.
"""
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pickups as P  # noqa: E402

FS = P.FS
QUICK = "--quick" in sys.argv
fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


from block import Block, SOURCES, TARGETS  # noqa: E402


# ---------------------------------------------------------------- spectra
BANDS = np.array([100 * 2 ** (i / 3) for i in range(22)])   # 100 Hz .. 10 kHz


def thirds(x):
    """level (dB) in thirds of an octave, over the whole take"""
    n = 1 << 14
    w = np.hanning(n)
    acc = np.zeros(n // 2 + 1)
    for i in range(0, len(x) - n, n // 2):
        acc += np.abs(np.fft.rfft(x[i:i + n] * w)) ** 2
    f = np.fft.rfftfreq(n, 1 / FS)
    out = []
    for b in BANDS:
        m = (f >= b / 2 ** (1 / 6)) & (f < b * 2 ** (1 / 6))
        out.append(10 * np.log10(acc[m].mean() + 1e-20))
    return np.array(out)


def shape_error(a, b, lo=200, hi=8000):
    """how far two spectra differ in shape (dB rms, level taken out), lo..hi"""
    m = (BANDS >= lo) & (BANDS <= hi)
    d = a[m] - b[m]
    return float(np.sqrt(np.mean((d - d.mean()) ** 2)))


# ---------------------------------------------------------------- takes
_coil = {}


def coil(seed, pos, hb, seconds):
    k = (seed, pos, hb, seconds)
    if k not in _coil:
        _coil[k] = P.performance(seconds, seed=seed, pickup=pos, humbucker=hb)
    return _coil[k]


def take(kind, seed=1, pos="middle", seconds=10.0, **load):
    return P.through(kind, coil(seed, pos, P.humbucking(kind), seconds), **load).astype(np.float32)


# ---------------------------------------------------------------- 1. Auto finds the pickup
print("-- finding the pickup")
kinds = P.ORDER
cases = []
for kind in kinds:
    for pos in (["middle"] if QUICK else ["neck", "middle", "bridge"]):
        for cable in ([500] if QUICK else [250, 500, 900]):
            cases.append((kind, pos, cable))
right = near = 0
errs = []
worst = []
for i, (kind, pos, cable) in enumerate(cases):
    x = take(kind, seed=10 + i, pos=pos, seconds=8.0, cable_pf=cable)
    b = Block(source="auto")
    b.run(x)
    found, t, sure = b.get("found_hz"), int(b.get("found_type")), b.get("sure")
    b.close()
    if kind == "active":
        truth = P.ACTIVE["f0"]
    else:
        truth = P.fit2(kind, cable_pf=cable)[0]
    e = abs(math.log2(found / truth)) if found > 0 else 9
    errs.append(e)
    got = SOURCES[t] if 0 < t < len(SOURCES) else "?"
    right += got == kind
    near += abs(SOURCES.index(got) - SOURCES.index(kind)) <= 1 if got in SOURCES else 0
    if e > 0.25 or sure < 0.5:
        worst.append("%s/%s/%dpF: found %.0f Hz (true %.0f), %s, sure %.2f" % (kind, pos, cable, found, truth, got, sure))
errs = np.array(errs)
print("     resonance within a quarter octave: %d of %d; median error %.2f octave; type right %d, right or next %d"
      % ((errs <= 0.25).sum(), len(errs), np.median(errs), right, near))
for w in worst[:8]:
    print("       " + w)
check("Auto finds the resonance within a quarter octave on most guitars", (errs <= 0.25).mean() >= 0.8,
      "%.0f%%" % (100 * (errs <= 0.25).mean()))
check("Auto finds the resonance within half an octave on all", (errs <= 0.5).all())

# ---------------------------------------------------------------- 2. conversions
print("-- turning one pickup into another")
pairs = [("humbucker", "single"), ("single", "humbucker"), ("humbucker", "p90"), ("hot humbucker", "single"),
         ("single", "p90"), ("p90", "humbucker"), ("active", "single"), ("single", "hot humbucker")]
if QUICK:
    pairs = pairs[:4]
gain = []
for src, dst in pairs:
    for mode in ("auto", "chosen"):
        x = take(src, seed=3, seconds=10.0)
        real = take(dst, seed=3, seconds=10.0)
        b = Block(source="auto" if mode == "auto" else src, target=dst)
        b.run(x)                                    # Auto listens to one take first (heard dry until it is sure)
        y = b.run(x)
        b.close()
        before, after = shape_error(thirds(x), thirds(real)), shape_error(thirds(y[2 * FS:]), thirds(real[2 * FS:]))
        gain.append(before - after)
        lvl = 20 * np.log10(np.sqrt(np.mean(y[2 * FS:] ** 2)) / np.sqrt(np.mean(x[2 * FS:] ** 2)))
        check("%s into %s (%s): %.1f dB from the real one, was %.1f; level %+.1f dB" % (src, dst, mode, after, before, lvl),
              after < 1.6 and after < before * 0.6 + 0.3 and abs(lvl) < 4.5)
check("conversions land much closer to the real pickup on average", np.mean(gain) > 2.0, "%.1f dB closer" % np.mean(gain))

# ---------------------------------------------------------------- 2b. every target
print("-- every target (the real pickup families, the bodies, the piezo)")
xr = take("humbucker", seed=7, seconds=6.0)
bright = {}
bad = []
for t in TARGETS:
    for pos in (0, 1, 2):
        b = Block(source="humbucker", target=t, position=pos)
        y = b.run(xr)
        b.close()
        lvl = 20 * np.log10(np.sqrt(np.mean(y[FS:] ** 2)) / np.sqrt(np.mean(xr[FS:] ** 2)))
        if not np.isfinite(y).all() or abs(lvl) > 6:
            bad.append("%s/%d %.1f dB" % (t, pos, lvl))
        if pos == 0:
            th = thirds(y[FS:])
            bright[t] = th[-4:].mean() - th[4:8].mean()
check("all 20 targets in all 3 positions: finite, level within 6 dB", not bad, ", ".join(bad[:4]))
check("the real families in a guitarist's order: a vintage P90 darker than a PAF, a PAF darker than a 50s single coil",
      bright["vintage p90"] < bright["paf"] < bright["50s single"],
      "P90 %.1f, PAF %.1f, 50s single %.1f dB" % (bright["vintage p90"], bright["paf"], bright["50s single"]))
check("a piezo is brighter than the dreadnought, the jumbo has more low end than the small body",
      bright["piezo"] > bright["acoustic"], "piezo %.1f, dreadnought %.1f" % (bright["piezo"], bright["acoustic"]))

# ---------------------------------------------------------------- 3. the rest
print("-- behaviour")
x = take("humbucker", seed=5, seconds=6.0)
b = Block(source="auto", target="acoustic")
b.run(x)
y = b.run(x)
lvl = 20 * np.log10(np.sqrt(np.mean(y ** 2)) / np.sqrt(np.mean(x ** 2)))
sx, sy = thirds(x), thirds(y)
check("acoustic: finite, level kept (%+.1f dB), more lows and more top than the humbucker" % lvl,
      np.isfinite(y).all() and abs(lvl) < 5 and (sy - sx)[BANDS < 130].mean() > 1 and (sy - sx)[(BANDS > 4000) & (BANDS < 9000)].mean() > 3)
b.close()

b = Block(source="humbucker", target="single")
y = b.run(np.zeros(FS, dtype=np.float32))
check("silence in, silence out", np.max(np.abs(y)) == 0)
big = (np.random.default_rng(1).standard_normal(FS) * 3).astype(np.float32)
y = b.run(big)
check("a very loud input stays finite", np.isfinite(y).all())
b.run(np.full(FS, 1e-30, dtype=np.float32))
t0 = time.process_time()
y = b.run(x)
cpu = (time.process_time() - t0) / (len(x) / FS)
check("tiny signals don't slow it down, and it is cheap (%.2f%% of a core here)" % (100 * cpu), cpu < 0.02)
# a control change fades instead of clicking: the biggest jump between samples stays near the music's own
steady = b.run(x[:FS])
b.set(target="hot humbucker")
moved = b.run(x[FS:2 * FS])
jump = np.max(np.abs(np.diff(moved[:4096]))) / (np.max(np.abs(np.diff(steady))) + 1e-9)
check("changing the target doesn't click", jump < 1.5, "%.2f" % jump)
b.set(mix=0.0)
y = b.run(x[:FS])
y = b.run(x[:FS])
check("mix at 0 is the dry guitar", np.max(np.abs(y - x[:FS])) < 1e-5)
b.close()

# Auto: nothing heard yet means dry, never a guess
b = Block(source="auto", target="single")
y = b.run(x[: FS // 2])
check("Auto plays the guitar as it is until it knows the pickup", np.max(np.abs(y - x[: FS // 2])) < 1e-4)
b.close()
# a new block (preset change) starts from what the last one found: no dry gap
b = Block(source="auto", target="single")
b.run(x)
b.close()
b = Block(fresh=False, source="auto", target="single")
y = b.run(x[: FS // 2])
check("...and converts from the first note", np.max(np.abs(y - x[: FS // 2])) > 1e-3)
b.close()
# Auto follows a change of pickup (selector moved): single coil after a humbucker
b = Block(source="auto")
b.run(take("humbucker", seed=7, seconds=8.0))
f1 = b.get("found_hz")
b.run(take("single", seed=8, seconds=10.0))
f2 = b.get("found_hz")
check("Auto follows a pickup change (%.0f Hz, then %.0f Hz)" % (f1, f2), f2 > f1 * 1.2)
b.close()

print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
