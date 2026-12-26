#!/usr/bin/env python3
"""Puts the band's recorded bass in place, from Karoryfer's Fashionbass SFZ (CC0 1.0): the notes the band plays
(sampled every minor third, keys 25 to 57: low D to A, the bass's range in the band), three of the five dynamics
(soft, medium, hard) and two of the three takes of each, written 16-bit mono at their own rate and cut to 3 s (a short
fade at the cut); the palm-muted noise for dead notes. Writes bass.txt, the map pso-jam reads:
   key <keycenter> <lowest key> <highest key>
   note <keycenter> <dynamic 0..2> <take> <file> <cents: how sharp the recording is (bass_tune.txt)>
   mute <file>
Run: install_bass.py <fashionbass_clean.sfz> <dest>      install_bass.py --list <sfz>  (the files it needs)"""
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from install_kits import read_wav, write_wav16  # noqa: E402

DYN = {"p": 0, "mf": 1, "ff": 2}
TAKES = (1, 2)
KEYS = (25, 57)
MUTES = ["noises/noise_mutedpalm_rr%d.wav" % i for i in (1, 2, 3)]


def groups(sfz):
    """(lokey, hikey, keycenter, [samples]) for each <group> of the SFZ"""
    out, cur = [], None
    for line in open(sfz):
        line = line.strip()
        if line.startswith("<group>"):
            cur = [None, None, None, []]; out.append(cur)
        m = re.match(r"(lokey|hikey|pitch_keycenter)=(\d+)", line)
        if m and cur is not None and not cur[3]:
            cur[{"lokey": 0, "hikey": 1, "pitch_keycenter": 2}[m.group(1)]] = int(m.group(2))
        m = re.match(r"sample=(.+\.wav)", line)
        if m and cur is not None:
            cur[3].append(m.group(1).replace("\\", "/"))
    return [g for g in out if g[2] is not None and KEYS[0] <= g[2] <= KEYS[1]]


def wanted(sfz):
    picks = []
    for lo, hi, key, samples in groups(sfz):
        for s in samples:
            m = re.search(r"_(pp|p|mf|f|ff)_rr(\d)\.wav$", s)
            if m and m.group(1) in DYN and int(m.group(2)) in TAKES:
                picks.append((key, lo, hi, DYN[m.group(1)], int(m.group(2)), s))
    return picks


def main():
    if sys.argv[1] == "--list":
        for p in wanted(sys.argv[2]):
            print(p[5])
        for m in MUTES:
            print(m)
        return
    sfz, dest = sys.argv[1], sys.argv[2]
    root = os.path.dirname(sfz)
    os.makedirs(dest, exist_ok=True)
    tune = {}
    for ln in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bass_tune.txt")):
        w = ln.split()
        if len(w) == 2 and not ln.startswith("#"):
            tune[w[0]] = float(w[1])
    lines, keys = [], {}
    for key, lo, hi, dyn, take, s in wanted(sfz):
        rate, ch, x = read_wav(os.path.join(root, s))
        mono = x if ch == 1 else [sum(x[i:i + ch]) / ch for i in range(0, len(x), ch)]
        name = os.path.basename(s)
        write_wav16(os.path.join(dest, name), rate, 1, mono, 3.0)
        keys[key] = (lo, hi)
        lines.append("note %d %d %d %s %.1f" % (key, dyn, take, name, tune.get(name, 0.0)))
    for m in MUTES:
        rate, ch, x = read_wav(os.path.join(root, m))
        mono = x if ch == 1 else [sum(x[i:i + ch]) / ch for i in range(0, len(x), ch)]
        write_wav16(os.path.join(dest, os.path.basename(m)), rate, 1, mono, 1.0)
        lines.append("mute %s" % os.path.basename(m))
    with open(os.path.join(dest, "bass.txt"), "w") as f:
        f.write("# Karoryfer Fashionbass (CC0 1.0), trimmed by install_bass.py\n")
        for k in sorted(keys):
            f.write("key %d %d %d\n" % (k, keys[k][0], keys[k][1]))
        f.write("\n".join(lines) + "\n")
    for lic in ("LICENSE", "readme.txt"):
        shutil.copy(os.path.join(root, lic), os.path.join(dest, lic))
    if len(lines) < 30:
        sys.exit("install_bass: only %d samples found" % len(lines))
    print("bass: %d keys, %d samples" % (len(keys), len(lines)))


if __name__ == "__main__":
    main()
