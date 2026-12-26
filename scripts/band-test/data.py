"""Labelled guitar recordings for the band tests: GuitarSet (beats, chords, style) and IDMT-SMT-Guitar dataset4
(beats and chords in its chord files). Not part of the repository: point at where they are unpacked."""
import csv
import glob
import json
import os
import wave

import numpy as np


def read_wav(p, fs=48000):
    w = wave.open(p)
    n, sr, ch, sw = w.getnframes(), w.getframerate(), w.getnchannels(), w.getsampwidth()
    raw = w.readframes(n)
    if sw == 3:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        a = (b[:, 0].astype(np.int32) << 8 | b[:, 1].astype(np.int32) << 16 | b[:, 2].astype(np.int32) << 24).astype(np.float64) / 2 ** 31
    else:
        a = np.frombuffer(raw, dtype={2: np.int16, 4: np.int32}[sw]).astype(np.float64) / 2 ** (8 * sw - 1)
    a = a.reshape(-1, ch).mean(1)
    if sr != fs:
        t = np.arange(int(len(a) * fs / sr)) * sr / fs
        a = np.interp(t, np.arange(len(a)), a)
    return a.astype(np.float32)


def guitarset(root, kinds=("comp", "solo")):
    """root has pickup/ (audio_mono-pickup_mix) and ann/ (annotation)"""
    out = []
    for f in sorted(glob.glob(os.path.join(root, "pickup", "*_mix.wav"))):
        base = os.path.basename(f).replace("_mix.wav", "")
        kind = base.rsplit("_", 1)[1]
        if kind not in kinds:
            continue
        j = json.load(open(os.path.join(root, "ann", base + ".jams")))
        beats, downs, chords, bpm = [], [], [], 0
        for a in j["annotations"]:
            if a["namespace"] == "beat_position":
                for d in a["data"]:
                    beats.append(d["time"])
                    if d["value"]["position"] == 1:
                        downs.append(d["time"])
            elif a["namespace"] == "tempo":
                bpm = a["data"][0]["value"]
            elif a["namespace"] == "chord" and not chords:
                chords = [(d["time"], d["duration"], d["value"]) for d in a["data"]]
        style = base.split("_")[1].split("-")[0].rstrip("0123456789")
        out.append(dict(name="gset " + base, wav=f, beats=beats, downbeats=downs, bpm=bpm, chords=chords, genre=style, part=kind))
    return out


def idmt(root, guitars=("Career SG", "Ibanez 2820")):
    """root: IDMT-SMT-GUITAR_V2"""
    out = []
    for g in guitars:
        for f in sorted(glob.glob(os.path.join(root, "dataset4", g, "*", "*", "audio", "*.wav"))):
            ann = f.replace("/audio/", "/annotation/chords/").replace(".wav", ".csv")
            if not os.path.exists(ann):
                continue
            beats, downs, chords = [], [], []
            for row in csv.reader(open(ann)):
                if not row or not row[0].strip():
                    continue
                t = float(row[0]); pos = row[1].split(":")
                if "." not in pos[0] or (beats and t <= beats[-1]):
                    continue                     # the files end with rows that are not beats ("1,1", "8,4", "4,4")
                beats.append(t)
                if pos[0].endswith(".1"):
                    downs.append(t)
                if len(pos) > 1:
                    chords.append((t, pos[1]))
            bpm = int(os.path.basename(f).split("_")[-1].replace("BPM.wav", ""))
            genre = f.split(os.sep)[-3]
            out.append(dict(name="idmt %s %s" % (g.split()[0], os.path.basename(f)), wav=f, beats=beats, downbeats=downs, bpm=bpm,
                            chords=chords, genre=genre, part="comp"))
    return out
