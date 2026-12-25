import glob, os, subprocess, sys, json
import numpy as np
FS = 48000
A_END, B0, B1 = 10.0, 10.5, 20.5
res = {}
for f in sorted(glob.glob(sys.argv[1] + "/[0-9][0-9] *.mp3")):
    n = int(os.path.basename(f)[:2])
    if n == 0: continue
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-f", "f32le", "-ac", "2", "-"], capture_output=True).stdout
    y = np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)
    bass = "Bass" in f
    play = y[:int(10 * FS)] if bass else np.concatenate([y[:int(A_END * FS)], y[int(B0 * FS):int(B1 * FS)]])
    rms = 10 * np.log10(np.mean(play ** 2) + 1e-20)
    peak = 20 * np.log10(np.abs(y).max() + 1e-12)
    l, r = (10 * np.log10(np.mean(play[:, k] ** 2) + 1e-20) for k in (0, 1))
    res[n] = dict(file=os.path.basename(f), rms=round(rms, 1), peak=round(peak, 1), lr=round(l - r, 1))
    print("%-28s rms %6.1f  peak %5.1f  L-R %5.1f" % (os.path.basename(f), rms, peak, l - r))
json.dump(res, open(sys.argv[1] + "/levels.json", "w"), indent=1)
v = [x["rms"] for x in res.values()]
print("spread %.1f dB (min %.1f max %.1f)" % (max(v) - min(v), min(v), max(v)))
