#!/usr/bin/env python3
"""Audio demos of the band following real guitar takes: the band armed ("start when I play"), the guitar alone in,
the guitar and the band out, as MP3. The band with the beat network (new) and with the analysis's own tempo (old).
   python3 scripts/band-test/demo.py MODEL_DIR DRUMS_DIR TAKES_DIR OUT_DIR
MODEL_DIR holds a beatnet_model.h; TAKES_DIR a manifest.json of {file, genre, bpm}. Prints when the band came in, its
tempo against the marked one."""
import ctypes as C
import json
import os
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import data  # noqa: E402

JAM = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso/jam")
FS, BLOCK = 48000, 128
STYLE_FOR = {"pop": "Pop", "metal": "Metal", "rock_blues": "Rock", "reggae_ska": "Reggae", "country_folk": "Country",
             "BN": "Bossa Nova", "Funk": "Funk", "Jazz": "Jazz Swing", "Rock": "Rock", "SS": "Ballad",
             "classical": "Ballad", "jazz": "Jazz Swing"}


def lib_for(model_dir):
    so = os.path.join(tempfile.mkdtemp(), "jam.so")
    subprocess.run(["gcc", "-O2", "-Wno-unused-function", "-fPIC", "-shared", "-I", model_dir, "-o", so,
                    os.path.join(HERE, "../jam-test/shim.c"), "-lm"], check=True)
    lib = C.CDLL(so)
    lib.js_init2.argtypes = [C.c_float, C.c_int]
    lib.js_load.argtypes = [C.c_char_p, C.c_char_p, C.c_char_p]
    lib.js_bpm.argtypes = [C.c_float]
    lib.js_bpm_now.restype = C.c_float
    lib.js_style_name.restype = C.c_char_p
    lib.js_levels.argtypes = [C.c_float, C.c_float]
    lib.js_bass_kit.argtypes = [C.c_char_p]
    lib.js_drummer_load.argtypes = [C.c_char_p]
    return lib


def band(lib, drums, x, style, old):
    lib.js_init2(FS, 1 if old else 0)
    ns = lib.js_load(os.path.join(JAM, "kits.txt").encode(), drums.encode(), os.path.join(JAM, "styles.txt").encode())
    # the trained drummer, as on the pedal (without it the grooves play as written)
    lib.js_drummer_load(os.path.join(JAM, "drummer.bin").encode())
    fb = os.path.join(drums, "Fashionbass")
    if os.path.isdir(fb) and not os.environ.get("MODELLED_BASS"):
        lib.js_bass_kit(fb.encode())
    names = [lib.js_style_name(i).decode() for i in range(ns)]
    si = names.index(style) if style in names else 0
    lib.js_style(si); lib.js_kit(lib.js_style_kit(si)); lib.js_bass(lib.js_style_bass(si))
    lib.js_bpm(120.0); lib.js_follow(1, 1, 1, 1); lib.js_count_in(0); lib.js_levels(0.65, float(os.environ.get("BASS_LEVEL", "0.6")))
    lib.js_arm()
    P = C.POINTER(C.c_float)
    x = np.ascontiguousarray(np.concatenate([x, np.zeros(FS * 4, np.float32)]), np.float32)
    n = len(x)
    l, r = np.zeros(n, np.float32), np.zeros(n, np.float32)
    came_in, tempo = None, []
    for i in range(0, n, BLOCK):
        m = min(BLOCK, n - i)
        lib.js_run(x[i:].ctypes.data_as(P), l[i:].ctypes.data_as(P), r[i:].ctypes.data_as(P), m)
        if lib.js_state() == 3:
            if came_in is None:
                came_in = i / FS
            tempo.append(lib.js_bpm_now())
    gtr = x / (np.max(np.abs(x)) + 1e-9) * 0.5
    out = np.stack([l + gtr, r + gtr], axis=1)
    out /= max(1.0, np.max(np.abs(out)) / 0.95)
    return out, came_in, float(np.median(tempo[len(tempo) // 2:])) if tempo else 0.0


def main():
    model_dir, drums, takes, out = sys.argv[1:5]
    os.makedirs(out, exist_ok=True)
    lib = lib_for(model_dir)
    for m in json.load(open(os.path.join(takes, "manifest.json"))):
        x = data.read_wav(os.path.join(takes, m["file"]))
        style = STYLE_FOR.get(m["genre"], "Rock")
        for old in (0, 1):
            y, came, bpm = band(lib, drums, x, style, old)
            name = "%s_%s" % (os.path.splitext(m["file"])[0], "old" if old else "new")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ac", "2", "-ar", str(FS), "-i", "-",
                            "-c:a", "libmp3lame", "-b:a", "160k", os.path.join(out, name + ".mp3")],
                           input=y.astype(np.float32).tobytes(), check=True)
            print("%-44s %s  %-10s came in %s  tempo %5.1f (marked %d)" % (m["file"], "old" if old else "new", style,
                  "%.1f s" % came if came is not None else "never", bpm, m["bpm"]), flush=True)


if __name__ == "__main__":
    main()
