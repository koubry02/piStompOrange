#!/usr/bin/env python3
"""Puts the Jam drum kits in place: for each kit in kits.txt, only the samples it uses, copied from the checked-out
kit collections (Hydrogen's bundled kits, drum_sklad) into <dest>/<kit folder>. A sample kits.txt names .wav that
the collection has as .flac is decoded with `flac` (Hydrogen ships some kits that way). Each sample is written as
16-bit PCM (same rate and channels) and cut to what pso-jam keeps of it anyway (cymbals 2.5 s, the rest 1.5 s,
faded out): the kits are a third of their size, the sound the same. Licence files go along.
Run: install_kits.py <kits.txt> <dest> <collection folder>...   (a kit's folder is looked for in each collection)
Exit status 1 when a sample is missing anywhere, so the image build stops instead of shipping a half kit."""
import array
import os
import shutil
import struct
import subprocess
import sys

LICENCES = ("LICENSE", "LICENCE", "COPYING", "README", "README.md", "README.txt", "license.txt", "drumkit.xml")


CYMBALS = ("crash", "crash2", "ride", "bell", "hho")


def read_wav(path):
    """(rate, channels, samples as floats interleaved) of a PCM 16/24/32 or float 32/64 WAV."""
    data = open(path, "rb").read()
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError("not a WAV: %s" % path)
    i, fmt, pcm = 12, None, None
    while i + 8 <= len(data):
        cid, n = data[i:i + 4], struct.unpack("<I", data[i + 4:i + 8])[0]
        body = data[i + 8:i + 8 + n]
        if cid == b"fmt ":
            tag, ch, rate = struct.unpack("<HHI", body[:8])
            bits = struct.unpack("<H", body[14:16])[0]
            if tag == 0xFFFE:
                tag = struct.unpack("<H", body[24:26])[0]
            fmt = (tag, ch, rate, bits)
        elif cid == b"data":
            pcm = body
        i += 8 + n + (n & 1)
    if not fmt or pcm is None:
        raise ValueError("no audio in %s" % path)
    tag, ch, rate, bits = fmt
    if tag == 3 and bits == 32:
        x = array.array("f"); x.frombytes(pcm[:len(pcm) // 4 * 4]); x = list(x)
    elif tag == 3 and bits == 64:
        x = array.array("d"); x.frombytes(pcm[:len(pcm) // 8 * 8]); x = list(x)
    elif tag == 1 and bits == 16:
        x = array.array("h"); x.frombytes(pcm[:len(pcm) // 2 * 2]); x = [v / 32768.0 for v in x]
    elif tag == 1 and bits == 24:
        x = [int.from_bytes(pcm[j:j + 3], "little", signed=True) / 8388608.0 for j in range(0, len(pcm) - 2, 3)]
    elif tag == 1 and bits == 32:
        x = array.array("i"); x.frombytes(pcm[:len(pcm) // 4 * 4]); x = [v / 2147483648.0 for v in x]
    elif tag == 1 and bits == 8:
        x = [(b - 128) / 128.0 for b in pcm]
    else:
        raise ValueError("%s: WAV format %d/%d bits not read" % (path, tag, bits))
    return rate, ch, x


def write_wav16(path, rate, ch, x, max_sec):
    frames = len(x) // ch
    keep = min(frames, int(max_sec * rate))
    fade = min(keep, int(0.03 * rate))
    out = array.array("h", bytes(2 * keep * ch))
    for f in range(keep):
        g = 1.0 if f < keep - fade or keep == frames else (keep - f) / fade
        for c in range(ch):
            v = x[f * ch + c] * g
            out[f * ch + c] = 32767 if v >= 1 else -32768 if v <= -1 else int(round(v * 32767))
    with open(path, "wb") as fh:
        n = len(out) * 2
        fh.write(b"RIFF" + struct.pack("<I", 36 + n) + b"WAVE")
        fh.write(b"fmt " + struct.pack("<IHHIIHH", 16, 1, ch, rate, rate * ch * 2, ch * 2, 16))
        fh.write(b"data" + struct.pack("<I", n) + out.tobytes())


def kits(path):
    out, cur = [], None
    for line in open(path, encoding="utf-8"):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("kit "):
            name, _, rest = line[4:].partition("|")
            folder = rest.split("|")[0]                  # "| mixed" after it: for pso-jam
            cur = {"name": name.strip(), "folder": folder.strip(), "files": []}
            out.append(cur)
        elif cur is not None:
            drum, _, files = line.partition(" ")
            cur["files"] += [(f.strip(), drum) for f in files.split(",") if f.strip()]
    return out


def find(collections, folder, rel):
    for c in collections:
        for cand in (os.path.join(c, folder, rel), os.path.join(c, folder, os.path.splitext(rel)[0] + ".flac")):
            if os.path.isfile(cand):
                return cand
    return None


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        return 2
    kits_txt, dest, collections = sys.argv[1], sys.argv[2], sys.argv[3:]
    missing, total = [], 0
    for k in kits(kits_txt):
        out_dir = os.path.join(dest, k["folder"])
        os.makedirs(out_dir, exist_ok=True)
        for rel, drum in sorted(set(k["files"])):
            src = find(collections, k["folder"], rel)
            if not src:
                missing.append("%s: %s" % (k["name"], rel))
                continue
            dst = os.path.join(out_dir, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if src.endswith(".flac") and not rel.endswith(".flac"):
                subprocess.run(["flac", "-s", "-d", "-f", "-o", dst, src], check=True)
                src = dst
            rate, ch, x = read_wav(src)
            write_wav16(dst, rate, ch, x, 2.5 if drum in CYMBALS else 1.5)
            total += os.path.getsize(dst)
        for c in collections:                        # the kit's own licence and notes
            for f in LICENCES:
                p = os.path.join(c, k["folder"], f)
                if os.path.isfile(p):
                    shutil.copyfile(p, os.path.join(out_dir, f))
        for c in collections:                        # and the collection's
            for f in LICENCES[:4]:
                p = os.path.join(c, f)
                if os.path.isfile(p) and not os.path.exists(os.path.join(dest, os.path.basename(c.rstrip("/")) + "-" + f)):
                    shutil.copyfile(p, os.path.join(dest, os.path.basename(c.rstrip("/")) + "-" + f))
    print("Jam kits: %.1f MB in %s" % (total / 1e6, dest))
    if missing:
        print("MISSING SAMPLES:\n  " + "\n  ".join(missing))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
