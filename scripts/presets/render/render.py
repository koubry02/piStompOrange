"""Renders every factory preset through the pedal's own arm64 plugins (under qemu) and measures it: level, peak,
NaN, the tail after the last note, the balance, and every preset loaded in turn in one process (as presets change on
the pedal). Writes one MP3 per preset and report.json. Set up the work folder first with setup.sh.
Usage: python3 render.py <work dir> <out dir>      (ONLY=1,5 renders just those presets)"""
import glob, json, os, re, subprocess, sys
import numpy as np
import rdflib

RT, OUT = sys.argv[1], sys.argv[2]
REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.."))
sys.path.insert(0, REPO + "/scripts/presets")
import make_presets as M  # noqa: E402

FS = 48000
LV2 = os.path.join(RT, ".lv2")
os.makedirs(OUT, exist_ok=True)

# plugin URI -> (bundle dir, binary)
BIN = {}
for man in glob.glob(LV2 + "/*/manifest.ttl"):
    g = rdflib.Graph()
    try:
        g.parse(man, format="turtle", publicID="file://" + os.path.abspath(man))
    except Exception as e:  # noqa: BLE001
        print("manifest", man, e)
        continue
    for s, o in g.subject_objects(rdflib.URIRef("http://lv2plug.in/ns/lv2core#binary")):
        BIN[str(s)] = (os.path.dirname(man), str(o).replace("file://", ""))


# ---------------------------------------------------------------- input
def ks(f0, dur, amp=1.0, bright=0.5, decay=0.996, mute=False, seed=0):
    """Karplus-Strong plucked string."""
    rng = np.random.default_rng(seed)
    N = max(2, int(round(FS / f0)))
    n = int(dur * FS)
    buf = rng.uniform(-1, 1, N)
    k = int(N * 0.15) or 1                      # pick position comb
    buf = buf - np.roll(buf, k) * 0.6
    y = np.zeros(n)
    y[:N] = buf
    d = 0.9 if mute else decay
    for i in range(N, n, N):
        seg = y[i - N:i]
        nxt = d * (bright * seg + (1 - bright) * np.roll(seg, 1))
        m = min(N, n - i)
        y[i:i + m] = nxt[:m]
    env = np.minimum(1, np.arange(n) / 48.0)
    return amp * y * env


def place(track, t, sig):
    i = int(t * FS)
    track[i:i + len(sig)] += sig[:len(track) - i]


NOTE = lambda name: 440 * 2 ** ((name - 69) / 12)  # midi -> Hz


def clean_part(sec=10.0):
    tr = np.zeros(int(sec * FS))
    chords = [[40, 47, 52, 55, 59, 64], [48, 52, 55, 60, 64], [43, 47, 50, 55, 59, 67], [50, 57, 62, 66]]  # Em C G D
    t = 0.0
    for c, ch in enumerate(chords):
        for j, m in enumerate(ch):                 # arpeggio
            place(tr, t + j * 0.18, ks(NOTE(m), 2.2, 0.5, seed=c * 10 + j))
        t += 1.6
    for j, m in enumerate([64, 67, 69, 71, 74, 71, 69]):   # a few single notes
        place(tr, t + j * 0.25, ks(NOTE(m), 0.9 if j < 6 else 2.5, 0.7, bright=0.6, seed=100 + j))
    t += 7 * 0.25 + 0.4
    for j, m in enumerate([40, 47, 52, 56, 59, 64]):        # a strummed E chord left to ring
        place(tr, t + j * 0.012, ks(NOTE(m), sec - t, 0.55, decay=0.998, seed=200 + j))
    return tr


def bass_part(sec=10.0):
    tr = np.zeros(int(sec * FS))
    line = [28, 28, 31, 33, 28, 28, 35, 33, 31, 28, 26, 28]
    for j, m in enumerate(line):
        place(tr, j * 0.42, ks(NOTE(m), 0.6, 0.9, bright=0.3, mute=(j % 2 == 1), seed=300 + j))
    place(tr, len(line) * 0.42, ks(NOTE(28), 4.0, 0.9, bright=0.3, decay=0.998, seed=400))
    return tr


def load_di(path, start, sec):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(FS), "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).astype(np.float64)
    return x[int(start * FS):int((start + sec) * FS)]


def match(x, ref_rms):
    r = np.sqrt(np.mean(x[np.abs(x) > 1e-4] ** 2))
    return x * ref_rms / r


di = load_di(os.path.join(RT, "uf/Audio Recordings/Metal Guitar DI.wav"), 2.0, 10.0)
di_rms = np.sqrt(np.mean(di[np.abs(di) > 1e-4] ** 2))
clean = match(clean_part(), di_rms)
bass = match(bass_part(), di_rms)
TAIL = 3.0
GUITAR = np.concatenate([clean, np.zeros(int(0.5 * FS)), di, np.zeros(int(TAIL * FS))]).astype(np.float32)
BASS = np.concatenate([bass, np.zeros(int(TAIL * FS))]).astype(np.float32)
A_END = len(clean) / FS                    # clean part: 0..A_END, DI: A_END+0.5 ..
B0, B1 = A_END + 0.5, A_END + 0.5 + len(di) / FS


def save_wav(path, x, ch):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ac", str(ch), "-ar", str(FS), "-i", "-",
                    "-c:a", "libmp3lame", "-b:a", "192k", path], input=x.astype(np.float32).tobytes(), check=True)


save_wav(os.path.join(OUT, "00 Input (dry guitar).mp3"), GUITAR, 1)

# ---------------------------------------------------------------- plans
NAM = os.path.join(RT, "nm/Tim R JCM2000 Crunch.nam")
IR = os.path.join(RT, "ir.wav")
sys.path.insert(0, REPO + "/userpatches/overlay/rootfs/usr/lib/pso")
import cabir  # noqa: E402
cabir.write(IR)


def plan(title, chain, inn):
    b, files = M.build(title, chain, inn)
    L = []
    for blk in b.blocks:
        uri = blk["uri"]
        if uri not in BIN:
            raise SystemExit("no binary for %s" % uri)
        bd, so = BIN[uri]
        L.append("P\t%s\t%s\t%s\t%s" % (blk["name"], bd, so, uri))
        for p in M.DB[uri]["ports"]:
            ty = p["types"]
            kind = ("ai" if "InputPort" in ty else "ao") if "AudioPort" in ty else \
                   ("ci" if "InputPort" in ty else "co") if "ControlPort" in ty else \
                   ("atomi" if "InputPort" in ty else "atomo") if "AtomPort" in ty else None
            if kind is None:
                continue
            L.append("T\t%s\t%d\t%s" % (blk["name"], p["index"], kind))
            if kind in ("ci", "co"):
                v = blk["values"].get(p["symbol"], p["default"]) if kind == "ci" else 0
                L.append("V\t%s\t%d\t%s" % (blk["name"], p["index"], float(v if v is not None else 0)))
        for rel, f in files.items():
            if rel.startswith("effect-%d/" % blk["number"]):
                import prepare_content as PC
                where = {"NAM Models/Tone3000/_current.nam": NAM,
                         "Speaker Cabinets IRs/piStompOrange/piStompOrange 2x12.wav": IR}
                where.update({"Speaker Cabinets IRs/piStompOrange/" + k: LV2 + "/veja-1960-cab.lv2/IR/" + v
                              for k, v in PC.IRS_1960.items()})
                path = where[f["target"]]
                L.append("S\t%s\t%s\t%s" % (blk["name"], f["param"], path))
    idx = {}
    for blk in b.blocks:
        for p in M.DB[blk["uri"]]["ports"]:
            idx["%s/%s" % (blk["name"], p["symbol"])] = p["index"]
    for t, h in b.arcs:
        src = ("capture_1", 0) if t == "capture_1" else (t.split("/")[0], idx[t])
        dst = ("playback", int(h[-1]) - 1) if h.startswith("playback") else (h.split("/")[0], idx[h])
        L.append("C\t%s\t%d\t%s\t%d" % (src[0], src[1], dst[0], dst[1]))
    return "\n".join(L) + "\n"


db = lambda v: 20 * np.log10(max(float(v), 1e-12))
rms = lambda v: float(np.sqrt(np.mean(np.square(v, dtype=np.float64)))) if len(v) else 0.0
report = []
ONLY = [int(x) for x in os.environ.get("ONLY", "").split(",") if x]
for n, (title, tags, note, bpm, inn, chain) in enumerate(M.PRESETS, 1):
    if ONLY and n not in ONLY:
        continue
    pf = os.path.join(OUT, "plan%02d.txt" % n)
    open(pf, "w").write(plan(title, chain, inn))
    src = BASS if "Bass" in tags else GUITAR
    src.tofile(os.path.join(OUT, "in.f32"))
    r = subprocess.run(["qemu-aarch64-static", "-L", os.path.join(RT, "sysroot"), os.path.join(RT, "tools/host"),
                        os.path.join(OUT, "in.f32"), os.path.join(OUT, "out.f32"), pf], capture_output=True, text=True,
                       env=dict(os.environ, LD_LIBRARY_PATH=""))
    if r.returncode:
        print("FAIL", title, r.stderr[-800:])
        report.append({"n": n, "title": title, "error": r.stderr[-300:]})
        continue
    y = np.fromfile(os.path.join(OUT, "out.f32"), np.float32).reshape(-1, 2).astype(np.float64)
    bad = int(np.count_nonzero(~np.isfinite(y)))
    y = np.nan_to_num(y)
    m = y.mean(axis=1)
    seg = lambda a, b: m[int(a * FS):int(b * FS)]
    if "Bass" in tags:
        play_a, play_b = seg(0, 10), seg(0, 10)
        tail = seg(10, 13)
    else:
        play_a, play_b, tail = seg(0, A_END), seg(B0, B1), seg(B1, B1 + TAIL)
    spec = np.abs(np.fft.rfft(play_b * np.hanning(len(play_b)))) ** 2
    fr = np.fft.rfftfreq(len(play_b), 1 / FS)
    hf = 10 * np.log10(spec[fr > 8000].sum() / spec.sum() + 1e-20)
    t1, t3 = rms(tail[:FS // 2]), rms(tail[-FS // 2:])
    row = {"n": n, "title": title, "nan": bad, "peak": round(db(np.abs(y).max()), 1),
           "clean_rms": round(db(rms(play_a)), 1), "riff_rms": round(db(rms(play_b)), 1),
           "hf_above_8k_db": round(hf, 1), "tail_start": round(db(t1), 1), "tail_end": round(db(t3), 1),
           "lr_db": round(db(rms(y[:, 0])) - db(rms(y[:, 1])), 1),
           "log": [l for l in r.stderr.splitlines() if "restore" in l]}
    report.append(row)
    print(json.dumps(row))
    name = "%02d %s.mp3" % (n, title)
    save_wav(os.path.join(OUT, name), y, 2)
old = {r["n"]: r for r in (json.load(open(os.path.join(OUT, "report.json"))) if ONLY and os.path.exists(os.path.join(OUT, "report.json")) else [])}
old.update({r["n"]: r for r in report})
json.dump([old[k] for k in sorted(old)], open(os.path.join(OUT, "report.json"), "w"), indent=1)
# Preset changes: every preset in turn in one process (the plugins stay loaded, as in mod-host), 4 s each, the
# same preset twice in a row too; each must play as it did on its own: no garbage, no silence.
plans = sorted(glob.glob(os.path.join(OUT, "plan[0-9][0-9].txt")))
if not ONLY and plans:
    seq = plans + plans[::-1]
    GUITAR[int(B0 * FS):int((B0 + 4) * FS)].tofile(os.path.join(OUT, "in.f32"))
    r = subprocess.run(["qemu-aarch64-static", "-L", os.path.join(RT, "sysroot"), os.path.join(RT, "tools/host"),
                        os.path.join(OUT, "in.f32"), os.path.join(OUT, "out.f32")] + seq, capture_output=True, text=True)
    y = np.fromfile(os.path.join(OUT, "out.f32"), np.float32).reshape(-1, 2)
    seg = 4 * FS
    probs = []
    for k, pl in enumerate(seq):
        part = y[k * seg:(k + 1) * seg].astype(np.float64)
        n = int(os.path.basename(pl)[4:6])
        bad = (not np.all(np.isfinite(part))) or np.abs(np.nan_to_num(part)).max() > 4.0 or rms(part) < 1e-5
        if bad:
            probs.append("%d. %s (run %d): peak %.1f dB" % (n, M.PRESETS[n - 1][0], k + 1, db(np.abs(np.nan_to_num(part)).max())))
    print("PRESET CHANGES (%d loads in one process, exit %d): %s" % (len(seq), r.returncode, "; ".join(probs) or "all clean"))
    if r.returncode:
        print(r.stderr[-500:])
for f in glob.glob(os.path.join(OUT, "plan*.txt")) + [os.path.join(OUT, "in.f32"), os.path.join(OUT, "out.f32")]:
    if os.path.exists(f):
        os.remove(f)
