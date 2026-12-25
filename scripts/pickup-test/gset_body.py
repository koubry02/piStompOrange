#!/usr/bin/env python3
"""Measures an acoustic body from GuitarSet (audio_mono-mic and audio_mono-pickup_mix from zenodo.org/records/3371780,
   unzipped to DIR/mic and DIR/pickup): python3 -I gset_body.py DIR guitarset_body.txt"""
import sys, glob, os, numpy as np, wave
def rd(p):
    w = wave.open(p); n = w.getnframes(); sr = w.getframerate(); ch = w.getnchannels(); sw = w.getsampwidth()
    a = np.frombuffer(w.readframes(n), dtype={2: np.int16, 4: np.int32}[sw]).astype(np.float64)
    return a.reshape(-1, ch).mean(1), sr
B = np.array([50 * 2 ** (i / 6) for i in range(46)])   # 50 Hz .. ~10 kHz
def spec(x, sr):
    n = 8192; w = np.hanning(n); acc = np.zeros(n // 2 + 1)
    for i in range(0, len(x) - n, n // 2):
        acc += np.abs(np.fft.rfft(x[i:i + n] * w)) ** 2
    f = np.fft.rfftfreq(n, 1 / sr)
    return np.array([10 * np.log10(acc[(f >= b / 2 ** (1 / 12)) & (f < b * 2 ** (1 / 12))].mean() + 1e-20) for b in B])
d = sys.argv[1]
rs = []
for m in sorted(glob.glob(d + "/mic/*_mic.wav")):
    p = m.replace("/mic/", "/pickup/").replace("_mic.wav", "_mix.wav")
    if not os.path.exists(p): continue
    a, sr = rd(m); b, _ = rd(p)
    r = spec(a, sr) - spec(b, sr)
    rs.append(r - r[(B > 300) & (B < 1200)].mean())
rs = np.array(rs)
med = np.median(rs, 0); iq = np.percentile(rs, 75, 0) - np.percentile(rs, 25, 0)
print("files", len(rs))
for b, v, q in zip(B, med, iq): print("%7.0f Hz %+6.1f dB  (spread %.1f)" % (b, v, q))
with open(sys.argv[2], "w") as f:
    f.write("# An acoustic guitar's body as a microphone hears it, relative to a magnetic pickup on the same guitar:\n"
            "# median over GuitarSet's 360 takes (each recorded through a Neumann U-87 and a hexaphonic pickup at once;\n"
            "# GuitarSet, Xi et al., ISMIR 2018, CC BY 4.0), in sixths of an octave, 0 dB = 300 Hz to 1.2 kHz.\n"
            "# Made by scripts/pickup-test/gset_body.py; fit_body.py turns it into the Pickup block's Acoustic filters.\n"
            "# Hz  dB  spread(interquartile dB)\n")
    for b, v, q in zip(B, med, iq):
        f.write("%.1f %.2f %.2f\n" % (b, v, q))
