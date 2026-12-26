#!/usr/bin/env python3
"""The cab IRs the pedal makes itself (cabir.py): each a valid 48 kHz 24-bit WAV peaking at -3 dBFS that ends in
silence; the open-back 1x12 is the bright one (the top end bright songs need that the closed 2x12 doesn't pass) with
less low end. Run: python3 scripts/tonematch-test/test_cabs.py"""
import os
import struct
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso"))
import cabir  # noqa: E402

fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


def band(h, lo, hi):
    H = np.abs(np.fft.rfft(h, 8192)); f = np.fft.rfftfreq(8192, 1 / 48000)
    return 20 * np.log10(np.sqrt(np.mean(H[(f >= lo) & (f < hi)] ** 2)))


d = tempfile.mkdtemp()
resp = {}
for name, stages in cabir.CABS.items():
    p = cabir.write(os.path.join(d, name), stages)
    raw = open(p, "rb").read()
    fmt = struct.unpack("<HHIIHH", raw[20:36])
    n = struct.unpack("<I", raw[40:44])[0] // 3
    x = np.array([int.from_bytes(raw[44 + 3 * i:47 + 3 * i], "little", signed=True) for i in range(n)]) / 8388607.0
    resp[name] = x
    check("%s: a 48 kHz mono 24-bit WAV of 2048 samples" % name, fmt[0] == 1 and fmt[1] == 1 and fmt[2] == 48000 and fmt[5] == 24
          and n == 2048, str(fmt))
    check("%s: peaks at -3 dBFS, ends in silence, every sample a number" % name,
          abs(np.abs(x).max() - 0.708) < 0.002 and np.abs(x[-8:]).max() < 1e-4 and np.isfinite(x).all())
two, one = resp["piStompOrange 2x12.wav"], resp["piStompOrange 1x12 open back.wav"]
mid = lambda h: band(h, 800, 1200)
top = (band(one, 4000, 8000) - mid(one)) - (band(two, 4000, 8000) - mid(two))
low = (band(one, 70, 90) - mid(one)) - (band(two, 70, 90) - mid(two))
check("the open-back 1x12 passes the top the 2x12 doesn't (4 to 8 kHz)", top > 6, "%+.1f dB" % top)
check("... and has less low end (an open back)", low < -4, "%+.1f dB" % low)
print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
