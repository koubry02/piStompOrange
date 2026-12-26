"""The built-in cab IRs, made from filters (no recording), so the image ships IRs it is free to ship. 48 kHz, mono,
24-bit, 2048 samples (43 ms).

"piStompOrange 2x12": a 2x12 with greenback-style speakers, close-miked. Low end rolls off below about 90 Hz
(12 dB/oct) with the cab's thump at 110 Hz, a dip at 400 Hz, the speaker's presence around 2.5 kHz, and a steep
roll-off above 5 kHz (the cone), as a close mic hears it.

"piStompOrange 1x12 open back": a Fender-style open-back 1x12 (an American alnico-style speaker). Less low end (an
open back cancels it below about 110 Hz), a wider scoop at 500 to 700 Hz, a sparkly presence at 3.5 kHz, and the top
kept to 8 kHz before the cone rolls off: the bright, clean cab the closed 2x12 and 4x12 can't be (tone match's build
for bright songs, 80s and clean pop and funk, needs the top end they don't pass).
Pure Python: the image has no numpy.
"""
import math
import os
import struct

RATE = 48000
LENGTH = 2048


def biquad(kind, f, q=0.707, gain_db=0.0, fs=RATE):
    w = 2 * math.pi * f / fs
    c, s = math.cos(w), math.sin(w)
    al = s / (2 * q)
    a = 10 ** (gain_db / 40)
    if kind == "hp":
        b = [(1 + c) / 2, -(1 + c), (1 + c) / 2]; d = [1 + al, -2 * c, 1 - al]
    elif kind == "lp":
        b = [(1 - c) / 2, 1 - c, (1 - c) / 2]; d = [1 + al, -2 * c, 1 - al]
    else:  # peak
        b = [1 + al * a, -2 * c, 1 - al * a]; d = [1 + al / a, -2 * c, 1 - al / a]
    return [x / d[0] for x in b], [x / d[0] for x in d]


OPEN_1X12 = [
    biquad("hp", 110, 0.75),
    biquad("hp", 70, 0.6),
    biquad("peak", 600, 0.7, -3.5),
    biquad("peak", 1800, 1.5, 1.5),
    biquad("peak", 3500, 1.3, 4.5),
    biquad("lp", 8200, 0.8),
    biquad("lp", 9500, 0.6),
    biquad("lp", 12000, 0.7),
]

STAGES = [
    biquad("hp", 90, 0.8),
    biquad("peak", 110, 1.2, 4.0),
    biquad("peak", 400, 1.0, -4.0),
    biquad("peak", 2500, 1.4, 3.5),
    biquad("lp", 5200, 0.9),
    biquad("lp", 5200, 0.6),
    biquad("lp", 7500, 0.7),
]


CABS = {"piStompOrange 2x12.wav": STAGES, "piStompOrange 1x12 open back.wav": OPEN_1X12}


def response(stages=None):
    x = [1.0] + [0.0] * (LENGTH - 1)
    for b, a in (stages or STAGES):
        y, z1, z2 = [], 0.0, 0.0
        for v in x:
            o = b[0] * v + z1
            z1 = b[1] * v - a[1] * o + z2
            z2 = b[2] * v - a[2] * o
            y.append(o)
        x = y
    # fade the last 25 % so the end never clicks, then peak at -3 dBFS
    n0 = int(LENGTH * 0.75)
    for i in range(n0, LENGTH):
        x[i] *= 0.5 * (1 + math.cos(math.pi * (i - n0) / (LENGTH - n0)))
    peak = max(abs(v) for v in x) or 1.0
    return [v / peak * 0.708 for v in x]


def write(path, stages=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = b"".join(struct.pack("<i", int(round(v * 8388607)))[:3] for v in response(stages))
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVE")
        f.write(b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, RATE, RATE * 3, 3, 24))
        f.write(b"data" + struct.pack("<I", len(data)) + data)
    return path
