#!/usr/bin/env python3
"""The tone map checked: the one in the image (usr/lib/pso/tonematch/tonemap.txt) and, with TONEMAP=<file>, a
published one (the CI map from the "tonemap" release). Every point a chain that parses, with an amp, drive and cab
the pedal has (presetgen/plugins.json, the built-in IRs), knobs in 0..1, a tone of the same length as every other
and only numbers; the count in the header right; and pso-tonematch's nearest finds a point itself first (distance
0), in order. Offline: nothing downloaded. Run: python3 scripts/tonematch-test/test_tonemap.py"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PSO = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso")
fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


plugins = json.load(open(os.path.join(PSO, "presetgen/plugins.json")))
sys.path.insert(0, PSO)
import cabir  # noqa: E402
IRS = set(cabir.CABS) | {"1960 4x12 SM57.wav", "1960 4x12 SM57 cap.wav", "1960 4x12 U87.wav", "1960 4x12 C414.wav",
                         "1960 4x12 R121.wav"}

binary = os.path.join(tempfile.mkdtemp(), "pso-tonematch")
built = subprocess.run(["gcc", "-O2", "-Wall", "-Wno-unused-function", "-o", binary, os.path.join(PSO, "tonematch/pso-tonematch.c"),
                        "-ljack", "-lm"], capture_output=True).returncode == 0
if not built:
    print("(pso-tonematch not built here: no libjack-dev; nearest not checked)")

maps = [("the image's map", os.path.join(PSO, "tonematch/tonemap.txt"))]
if os.environ.get("TONEMAP"):
    maps.append(("the published map", os.environ["TONEMAP"]))

for name, path in maps:
    lines = open(path).read().splitlines()
    header = [l for l in lines if l.startswith("#")]
    pts = [l for l in lines if l and not l.startswith("#")]
    m = re.search(r"(\d+) points", " ".join(header))
    check("%s: the header's count (%s) is the number of points" % (name, m.group(1) if m else "?"),
          m is not None and int(m.group(1)) == len(pts), "%d points" % len(pts))
    bad, lens, amps, cabs = [], set(), set(), set()
    for i, l in enumerate(pts):
        try:
            chain, tone = l.split(" | ", 1)
            st = json.loads(chain)
            nums = [float(x) for x in tone.split()]
        except ValueError as e:
            bad.append("line %d: %s" % (i, e)); continue
        lens.add(len(nums))
        if not all(math.isfinite(v) for v in nums):
            bad.append("line %d: a tone that isn't a number" % i)
        amp = st.get("amp", "")
        amps.add(amp)
        if not (amp in plugins or str(amp).startswith("nam:")):
            bad.append("line %d: amp the pedal doesn't have: %s" % (i, amp))
        if st.get("drive") and st["drive"] not in plugins:
            bad.append("line %d: drive the pedal doesn't have: %s" % (i, st["drive"]))
        cab = st.get("cab")
        if cab not in (None, "own"):
            cabs.add(os.path.basename(cab))
            if os.path.basename(cab) not in IRS:
                bad.append("line %d: a cab IR the pedal doesn't make: %s" % (i, cab))
        knobs = [st.get("gain")] + list((st.get("tone") or {}).values()) + [st.get("drive_gain")]
        if any(k is not None and not (0.0 <= float(k) <= 1.0) for k in knobs):
            bad.append("line %d: a knob outside 0..1" % i)
        if len(bad) > 20:
            break
    check("%s: every point a chain the pedal can build, knobs in range, only numbers" % name, not bad, "; ".join(bad[:4]))
    check("%s: every tone the same length" % name, len(lens) == 1, str(sorted(lens)))
    refs = [l for l in header if l.startswith("#ref ")]
    if refs:
        rl = {len(r.split(" | ", 1)[1].split()) for r in refs}
        check("%s: the reference guitars' tones are that length too" % name, rl == lens, "%s %s" % (sorted(rl), sorted(lens)))
    print("     %d points, %d amps, cabs: %s" % (len(pts), len(amps), ", ".join(sorted(cabs))))
    if built and pts:
        k = pts[len(pts) // 2]
        tgt = os.path.join(tempfile.mkdtemp(), "target.txt")
        open(tgt, "w").write("me | " + k.split(" | ", 1)[1] + "\n")
        r = subprocess.run([binary, "nearest", tgt, path, "8"], capture_output=True, text=True, timeout=120)
        hits = [json.loads(x) for x in r.stdout.splitlines() if x.startswith("{")]
        ds = [h.get("d", 1e9) for h in hits]
        check("%s: nearest finds the point itself first, then the rest in order" % name,
              len(hits) == 8 and ds[0] < 0.01 and ds == sorted(ds) and json.dumps(hits[0]["chain"], sort_keys=True) ==
              json.dumps(json.loads(k.split(" | ", 1)[0]), sort_keys=True), str(ds[:3]))
print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
