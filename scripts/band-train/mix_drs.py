#!/usr/bin/env python3
"""Mixes DrumGizmo's DRSKit (CC BY 4.0: the DrumGizmo team, Lars Muldjord and Bent Bisballe Nyeng, with Jes Eiler of
DRSDrums; the SFZ port by kinwie, github.com/sfzinstruments/DrumGizmo.DRSKit) down to the stereo hits the band plays.
Each hit was recorded on 13 microphones; here they are mixed the way an engineer would start a rock mix: the
overheads wide, the room mics wider and lower, the close mics under them, placed where each drum sits (seen from the
drummer: hi-hat left, floor toms right), the hi-hat and ride close mics low. Twelve hits per drum, softest to
hardest, taken evenly from the kit's 16 to 50; drums cut at 1.5 s, cymbals and open hats at 2.5 s (faded). Written as
16-bit stereo FLAC at 48 kHz with a kits.txt entry. Made once (scripts/band-train/mix_drs.py); the image decodes them.
   python3 mix_drs.py <DRSKit checkout> <dest folder>"""
import os
import re
import subprocess
import sys

import numpy as np

FS = 48000
MICS = ["AmbL", "AmbR", "Hihat", "Kdrum_back", "Kdrum_front", "OHL", "OHR", "Ride", "Snare_bottom", "Snare_top",
        "Tom1", "Tom2", "Tom3"]
# gain and pan (-1 left .. 1 right, from the drummer's seat, as the kit was recorded) of each mic in the mix
MIX = {"OHL": (0.9, -0.8), "OHR": (0.9, 0.8), "AmbL": (0.55, -1.0), "AmbR": (0.55, 1.0),
       "Kdrum_front": (0.7, 0.0), "Kdrum_back": (0.5, 0.0), "Snare_top": (0.8, 0.05), "Snare_bottom": (0.3, 0.05),
       "Tom1": (0.6, -0.15), "Tom2": (0.6, 0.3), "Tom3": (0.6, 0.55), "Hihat": (0.25, -0.5), "Ride": (0.25, 0.6)}
# our drum: (the kit's articulation, seconds kept)
DRUMS = {"kick": ("Kdrum_without_contact", 1.2), "snare": ("Snare", 1.5), "rim": ("Snare_rim", 1.5),
         "stick": ("Snare_rim", 1.0), "hhc": ("Hihat_closed", 1.0), "hhp": ("Hihat_foot", 1.0),
         "hho": ("Hihat_open", 2.5), "hhs": ("Hihat_semi_open", 1.8), "ride": ("Ride_tip", 2.5),
         "bell": ("Ride_tip_bell", 2.5), "crash": ("Crash_left_shank", 2.5), "crash2": ("Crash_right_shank", 2.5),
         "tom1": ("Tom1", 1.5), "tom2": ("Tom2", 1.5), "tom3": ("Tom3", 1.5)}


def load(path):
    r = subprocess.run(["ffmpeg", "-v", "quiet", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(FS), "-"],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32)


def hit(root, art, i, secs):
    n = int(secs * FS)
    out = np.zeros((n, 2))
    for m in MICS:
        x = load(os.path.join(root, "DrumGizmo/DRSKit/Samples", art, "%d-%s-%s.flac" % (i, art, m)))[:n]
        g, p = MIX[m]
        out[:len(x), 0] += g * np.sqrt(0.5 * (1 - p)) * x
        out[:len(x), 1] += g * np.sqrt(0.5 * (1 + p)) * x
    fade = int(0.1 * FS)
    out[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return out


def main():
    root, dest = sys.argv[1], sys.argv[2]
    os.makedirs(dest, exist_ok=True)
    have = {}
    for dp, _, files in os.walk(os.path.join(root, "DrumGizmo/DRSKit/Samples")):
        for f in files:
            m = re.match(r"(\d+)-(.+)-Snare_top\.flac$", f)
            if m:
                have.setdefault(m.group(2), []).append(int(m.group(1)))
    hits = {}
    peak = 0.0
    for drum, (art, secs) in DRUMS.items():
        idx = sorted(have.get(art, []))
        hits[drum] = [(i, hit(root, art, i, secs)) for i in idx]
        peak = max(peak, max(np.abs(h).max() for _, h in hits[drum]))
    g = 0.89 / peak                     # one gain for the whole kit: the drums keep their balance
    lines = []
    for drum, hs in hits.items():
        names = []
        for i, h in hs:
            name = "%s_%02d.flac" % (drum, i)
            pcm = np.clip(np.round(h * g * 32767), -32768, 32767).astype("<i2")
            subprocess.run(["ffmpeg", "-v", "quiet", "-y", "-f", "s16le", "-ac", "2", "-ar", str(FS), "-i", "-",
                            "-compression_level", "8", os.path.join(dest, name)], input=pcm.tobytes(), check=True)
            names.append(name.replace(".flac", ".wav"))
        lines.append("%s %s" % (drum, ", ".join(names)))
    with open(os.path.join(dest, "kit.txt"), "w") as f:
        f.write("kit DRS | DRS | mixed\n" + "\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
