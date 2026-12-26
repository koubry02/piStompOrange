#!/usr/bin/env python3
"""Real guitar parts with reliable beats, from real songs: the Free Music Archive (fma_small, Creative Commons
songs, github.com/mdeff/fma). Each 30 s clip is split by Demucs (htdemucs_6s: guitar, bass, drums, vocals, piano,
other); clips with a clear guitar and clear drums are kept; Beat This! marks the beats and downbeats on the full mix
(drums make that reliable); the guitar part alone, with those beats, is the training take. Nothing generated.

  python3 scripts/band-train/fma_guitar.py FMA_DIR OUT_DIR [--genres Rock,Folk,Pop,Instrumental,International]
         [--shard K/N]    (run N copies, K = 0..N-1, one per core)
Writes OUT_DIR/<track>.npz: guitar (mono float32, 48 kHz), beats, downbeats, genre.
The recordings themselves stay local: their licences (CC, some non-commercial) allow research use, not
redistribution in this repository.
"""
import argparse
import csv
import glob
import os
import subprocess
import sys

import numpy as np


def genres_of(meta_dir):
    """track id -> top genre, for fma_small"""
    out = {}
    with open(os.path.join(meta_dir, "tracks.csv"), newline="") as f:
        r = csv.reader(f)
        h0, h1 = next(r), next(r)
        next(r)
        cols = {(a, b): i for i, (a, b) in enumerate(zip(h0, h1))}
        gi, si = cols[("track", "genre_top")], cols[("set", "subset")]
        for row in r:
            if row[si] == "small":
                out[int(row[0])] = row[gi]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fma"); ap.add_argument("out")
    ap.add_argument("--genres", default="Rock,Folk,Pop,Instrumental,International")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--max", type=int, default=0, help="songs per shard (0: all)")
    ap.add_argument("--seconds", type=float, default=20.0, help="the part of each song split (from its middle)")
    a = ap.parse_args()
    k, n = (int(x) for x in a.shard.split("/"))
    import torch
    torch.set_num_threads(1)
    import torchaudio
    from demucs.pretrained import get_model
    from demucs.apply import apply_model
    from beat_this.inference import Audio2Beats
    model = get_model("htdemucs_6s"); model.eval()
    src = model.sources
    a2b = Audio2Beats(checkpoint_path="final0", device="cpu", dbn=False)
    g = genres_of(os.path.join(a.fma, "fma_metadata"))
    want = set(a.genres.split(","))
    files = sorted(glob.glob(os.path.join(a.fma, "fma_small", "*", "*.mp3")))
    files = [f for f in files if g.get(int(os.path.basename(f)[:-4])) in want][k::n]
    if a.max:
        files = files[: a.max]
    os.makedirs(a.out, exist_ok=True)
    kept = 0
    for i, f in enumerate(files):
        tid = os.path.basename(f)[:-4]
        dst = os.path.join(a.out, tid + ".npz")
        if os.path.exists(dst) or os.path.exists(dst + ".skip"):
            continue
        try:
            raw = subprocess.run(["ffmpeg", "-v", "quiet", "-i", f, "-f", "f32le", "-ac", "2", "-ar", str(model.samplerate), "-"],
                                 capture_output=True, check=True, timeout=120).stdout
            wav = torch.tensor(np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).T.copy())
            sr = model.samplerate
        except Exception:
            open(dst + ".skip", "w").close(); continue
        if wav.shape[1] < sr * 10:
            open(dst + ".skip", "w").close(); continue
        keep = int(a.seconds * sr)
        if wav.shape[1] > keep:
            s0 = (wav.shape[1] - keep) // 2
            wav = wav[:, s0:s0 + keep]
        if sr != model.samplerate:
            wav = torchaudio.functional.resample(wav, sr, model.samplerate)
        if wav.shape[0] == 1:
            wav = wav.repeat(2, 1)
        with torch.no_grad():
            st = apply_model(model, wav[None], shifts=0, split=True, overlap=0.1, progress=False)[0]
        stems = {s: st[j].mean(0).numpy() for j, s in enumerate(src)}
        mix = wav.mean(0).numpy()
        def rms(x):
            return float(np.sqrt(np.mean(x ** 2)) + 1e-9)
        gtr, drm = stems["guitar"], stems["drums"]
        # a clear guitar (a real share of the mix) and drums to mark the beat from
        gr, dr = rms(gtr) / rms(mix), rms(drm) / rms(mix)
        if gr < 0.12 or dr < 0.10:
            with open(dst + ".skip", "w") as fh:
                fh.write("guitar %.3f drums %.3f\n" % (gr, dr))
            continue
        beats, downs = a2b(mix, model.samplerate)
        if len(beats) < 8:
            open(dst + ".skip", "w").close(); continue
        g48 = torchaudio.functional.resample(torch.tensor(gtr)[None], model.samplerate, 48000)[0].numpy().astype(np.float32)
        np.savez_compressed(dst, guitar=g48, beats=np.array(beats), downbeats=np.array(downs), genre=g.get(int(tid), ""))
        kept += 1
        if i % 20 == 0:
            print("shard %d: %d of %d looked at, %d kept" % (k, i + 1, len(files), kept), flush=True)
    print("shard %d done: %d kept" % (k, kept), flush=True)


if __name__ == "__main__":
    main()
