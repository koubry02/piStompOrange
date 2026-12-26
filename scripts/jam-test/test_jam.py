#!/usr/bin/env python3
"""The jam core (usr/lib/pso/jam), off the pedal: every kit loads, every style has its parts and plays clean in its
kit with its bass; following a strummed guitar, the band starts when it plays (once the tempo is clear), keeps time
with it, the bass plays the guitar's chords, playing harder brings the chorus groove, stopping ends the song.
Writes MP3s to listen to when OUT is set. Run: python3 scripts/jam-test/test_jam.py [kits folder]"""
import ctypes as C
import os
import subprocess
import sys
import tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
JAM = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso/jam")
DRUMS = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("PSO_DRUMS", "/usr/share/pso/drums")
OUT = os.environ.get("OUT")
FS, BLOCK = 48000, 128
if not os.path.isdir(DRUMS):
    print("SKIPPED (no drum kits at %s)" % DRUMS); sys.exit(0)
so = os.path.join(tempfile.mkdtemp(), "jam.so")
subprocess.run(["gcc", "-O2", "-Wall", "-Wno-unused-function", "-fPIC", "-shared", "-o", so,
                os.path.join(HERE, "shim.c"), "-lm"], check=True)
lib = C.CDLL(so)
for fn, res in (("js_style_name", C.c_char_p), ("js_kit_name", C.c_char_p), ("js_bpm_now", C.c_float),
                ("js_style_bpm", C.c_float), ("js_beat", C.c_double), ("js_period", C.c_double),
                ("js_intensity", C.c_float), ("js_bar", C.c_long), ("js_silence", C.c_float), ("js_db_short", C.c_float),
                ("js_db_long", C.c_float)):
    getattr(lib, fn).restype = res
lib.js_init.argtypes = [C.c_float]
lib.js_bpm.argtypes = [C.c_float]
lib.js_levels.argtypes = [C.c_float, C.c_float]
lib.js_load.argtypes = [C.c_char_p, C.c_char_p, C.c_char_p]
START, STOP, FILL, PART_A, PART_B, TOGGLE, STOP_NOW = range(1, 8)
STOPPED, WAITING, INTRO, PLAYING, ENDING = range(5)
fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


P = C.POINTER(C.c_float)


def run(x=None, sec=None, hook=None):
    n = len(x) if x is not None else int(sec * FS)
    l, r = np.zeros(n, np.float32), np.zeros(n, np.float32)
    xin = np.ascontiguousarray(x, np.float32) if x is not None else None
    for i in range(0, n, BLOCK):
        m = min(BLOCK, n - i)
        lib.js_run(xin[i:].ctypes.data_as(P) if xin is not None else None, l[i:].ctypes.data_as(P), r[i:].ctypes.data_as(P), m)
        if hook:
            hook(i)
    return np.stack([l, r], axis=1)


def mp3(name, y):
    if not OUT:
        return
    os.makedirs(OUT, exist_ok=True)
    y = np.asarray(y, np.float32)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ac", "2", "-ar", str(FS), "-i", "-", "-c:a", "libmp3lame",
                    "-b:a", "192k", os.path.join(OUT, name + ".mp3")], input=y.tobytes(), check=True)


db = lambda v: 20 * np.log10(max(float(v), 1e-12))
rms = lambda v: float(np.sqrt(np.mean(np.square(v, dtype=np.float64)))) if len(v) else 0.0

lib.js_init(FS)
ns = lib.js_load(os.path.join(JAM, "kits.txt").encode(), DRUMS.encode(), os.path.join(JAM, "styles.txt").encode())
print("-- kits and styles")
kits = []
for k in range(8):
    nm = lib.js_kit_name(k)
    if not nm:
        break
    kits.append(nm.decode())
check("seven kits", len(kits) == 7, ", ".join(kits))
for k, nm in enumerate(kits):
    check("kit %s: kick, snare and a hi-hat or ride" % nm,
          lib.js_kit_layers(k, 0) > 0 and lib.js_kit_layers(k, 1) > 0 and (lib.js_kit_layers(k, 4) > 0 or lib.js_kit_layers(k, 8) > 0),
          "kick %d snare %d hat %d" % (lib.js_kit_layers(k, 0), lib.js_kit_layers(k, 1), lib.js_kit_layers(k, 4)))
check("twenty styles or more", ns >= 20, "%d" % ns)
names = [lib.js_style_name(i).decode() for i in range(ns)]
for i, nm in enumerate(names):
    check("%s: verse and chorus with bass, an intro, an ending, fills" % nm,
          lib.js_style_has(i, 0) and lib.js_style_has(i, 1) and lib.js_style_has(i, 2) and lib.js_style_has(i, 3)
          and lib.js_style_fills(i) >= 1)

print("-- every style, as it is")
for i, nm in enumerate(names if not os.environ.get("FAST") else []):
    lib.js_init(FS)
    lib.js_load(os.path.join(JAM, "kits.txt").encode(), DRUMS.encode(), os.path.join(JAM, "styles.txt").encode())
    lib.js_style(i); lib.js_kit(lib.js_style_kit(i)); lib.js_bass(lib.js_style_bass(i))
    bpm = lib.js_style_bpm(i); lib.js_bpm(bpm)
    lib.js_follow(0, 0, 0, 0); lib.js_count_in(1)
    bar = 60.0 / bpm * 4
    lib.js_cmd(START)
    marks = {}

    def hook(i0, marks=marks):
        t = i0 / FS
        if 4 * bar <= t < 4 * bar + 0.01 and "b" not in marks:
            lib.js_cmd(PART_B); marks["b"] = t
        if 8 * bar <= t < 8 * bar + 0.01 and "a" not in marks:
            lib.js_cmd(PART_A); marks["a"] = t
        if 10 * bar <= t < 10 * bar + 0.01 and "stop" not in marks:
            lib.js_cmd(STOP); marks["stop"] = t
    y = run(sec=13 * bar + 2, hook=hook)
    bad = int((~np.isfinite(y)).sum())
    pk = db(np.abs(np.nan_to_num(y)).max())
    level = db(rms(y[:int(10 * bar * FS)]))
    check("%-14s %3.0f bpm, %s kit, %s bass: clean (peak %.1f dB, level %.1f dB)" % (nm, bpm, kits[lib.js_style_kit(i)],
          ["Fingered", "Picked", "Slap", "Upright", "Synth"][lib.js_style_bass(i)], pk, level),
          bad == 0 and pk <= -1.0 and level > -40 and lib.js_state() == STOPPED)
    mp3("style %02d %s" % (i + 1, nm), y)

print("-- following a guitar")
NOTE = lambda m: 440 * 2 ** ((m - 69) / 12)
CHORDS = {"G": [43, 47, 50, 55, 59, 67], "D": [50, 57, 62, 66], "Em": [40, 47, 52, 55, 59, 64], "C": [48, 52, 55, 60, 64]}
ROOT = {"G": 7, "D": 2, "Em": 4, "C": 0}


def strum(notes, dur, amp, down=True):
    n = int(dur * FS)
    t = np.arange(n) / FS
    out = np.zeros(n)
    for j, m in enumerate(notes if down else notes[::-1]):
        f = NOTE(m)
        d = int(j * 0.008 * FS)
        tt = t[:n - d]
        v = sum(np.sin(2 * np.pi * f * k * tt + k) / k ** 1.2 * np.exp(-tt * (1.5 + 0.8 * k)) for k in range(1, 9) if f * k < 6000)
        out[d:] += v * np.minimum(1, tt / 0.002)
    return out * amp / len(notes)


def song(bpm, prog, bars, loud_from=99, quiet_bars_end=4):
    beat = 60.0 / bpm
    x = np.zeros(int((bars + quiet_bars_end) * 4 * beat * FS) + FS)
    for b in range(bars):
        ch = CHORDS[prog[b % len(prog)]]
        amp = 0.35 if b < loud_from else 0.9
        for e in range(8):                         # eighth-note strums, downbeats louder
            t0 = (b * 4 + e * 0.5) * beat
            a = amp * (1.0 if e % 2 == 0 else 0.55) * (1.15 if e == 0 else 1.0)
            s = strum(ch, beat * 0.5 + 0.3, a, down=e % 2 == 0)
            i0 = int(t0 * FS)
            x[i0:i0 + len(s)] += s[:len(x) - i0]
    return x.astype(np.float32)


bpm = 96
prog = ["G", "D", "Em", "C"]
gtr = song(bpm, prog, 20, loud_from=10, quiet_bars_end=8)
LEAD = float(os.environ.get("LEAD", "0"))            # a moment of silence before the guitar: nothing may depend on it
if LEAD:
    gtr = np.concatenate([np.zeros(int(LEAD * FS), np.float32), gtr])
lib.js_init(FS)
lib.js_load(os.path.join(JAM, "kits.txt").encode(), DRUMS.encode(), os.path.join(JAM, "styles.txt").encode())
rock = names.index("Rock")
lib.js_style(rock); lib.js_kit(0); lib.js_bass(0)
lib.js_follow(1, 1, 1, 1); lib.js_count_in(0); lib.js_bpm(120.0)
lib.js_bass_log(1)
lib.js_arm()
log = []
dbg = []


def hook(i0):
    if i0 % (FS // 8) < BLOCK:
        log.append((i0 / FS - LEAD, lib.js_state(), lib.js_bpm_now(), lib.js_chord_root(), lib.js_part(), lib.js_beat()))
        if os.environ.get("DEBUG"):
            dbg.append("%.2f st %d part %d beat %.2f int %.2f short %.1f long %.1f sil %.2f fill %d end %d bar %d" % (
                i0 / FS, lib.js_state(), lib.js_part(), lib.js_beat(), lib.js_intensity(), lib.js_db_short(), lib.js_db_long(),
                lib.js_silence(), lib.js_fill(), lib.js_ending(), lib.js_bar()))
y = run(gtr, hook=hook)
y = y[int(LEAD * FS):]
gtr = gtr[int(LEAD * FS):]
if os.environ.get("DEBUG"):
    open(os.environ["DEBUG"], "w").write("\n".join(dbg))
started = next((t for t, st, *_ in log if st == PLAYING), None)
check("the band waits, then starts when the guitar's tempo is clear", started is not None and started < 6.0, "at %s s" % started)
tempo = [b for t, st, b, *_ in log if st == PLAYING and t > 10]
check("it plays at the guitar's tempo (96 bpm)", tempo and abs(np.median(tempo) - bpm) < 1.5, "%.1f bpm" % (np.median(tempo) if tempo else 0))
# in time: the band's beat lines up with the strums' beats
beat = 60.0 / bpm
errs = []
for t, st, b, root, part, bb in log:
    if st == PLAYING and 8 < t < 40:
        ph = (t / beat) % 1.0                     # the guitar's beat phase at t (strums start at 0)
        band_ph = bb % 1.0
        d = (band_ph - ph + 0.5) % 1.0 - 0.5
        errs.append(d * beat * 1000)
check("in time with the guitar (beat phase within 30 ms)", errs and abs(np.median(errs)) < 30, "median %.0f ms" % (np.median(errs) if errs else 0))
# the chords heard
heard = []
for b in range(2, 18):
    t = (b * 4 + 2.5) * beat
    rs = [root for tt, st, _, root, *_ in log if abs(tt - t) < 0.07]
    if rs:
        heard.append((prog[b % 4], rs[0]))
right = sum(1 for want, got in heard if ROOT[want] == got)
check("the chords followed (G D Em C)", heard and right >= 0.85 * len(heard), "%d of %d" % (right, len(heard)))
# the bass plays them: the bass's pitch class per bar (a low-pass of the mix's left-right common part is mostly bass)
lowband = y[:, 0] + y[:, 1]
fr = np.fft.rfftfreq(int(beat * 4 * FS), 1 / FS)
okb = 0; total = 0
for b in range(6, 18):
    seg = lowband[int((b * 4 + 0.6) * beat * FS):int((b * 4 + 3.6) * beat * FS)]
    spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
    f = np.fft.rfftfreq(len(seg), 1 / FS)
    m = (f > 35) & (f < 110)
    f0 = f[m][np.argmax(spec[m])]
    pc = int(round(12 * np.log2(f0 / 440) + 69)) % 12
    want = ROOT[prog[b % 4]]
    total += 1
    okb += pc in (want, (want + 7) % 12)
check("the bass plays each chord's root (or its fifth)", okb >= 0.8 * total, "%d of %d bars" % (okb, total))
parts = [(t, part) for t, st, b, r, part, bb in log if st == PLAYING]
louder = [p for t, p in parts if 10 * 4 * beat + 6 < t < 20 * 4 * beat]
softer = [p for t, p in parts if t < 9 * 4 * beat]
check("playing harder brings the chorus groove", louder and np.mean(louder) > 0.6 and softer and np.mean(softer) < 0.3,
      "chorus %.0f%% of loud bars, %.0f%% of soft ones" % (100 * np.mean(louder) if louder else 0, 100 * np.mean(softer) if softer else 0))
# into the next chord: once the progression is known, some bars end on a note leading to the next bar's root (a half
# step below or above, or its fifth or a step below), and never most of them
nb = lib.js_bass_log_n()
I = C.c_int; L_ = C.c_long
rows = []
for i in range(nb):
    n_, r_, x_, b_, s_ = I(), I(), I(), L_(), I()
    lib.js_bass_log_get(i, C.byref(n_), C.byref(r_), C.byref(x_), C.byref(b_), C.byref(s_))
    rows.append((n_.value, r_.value, x_.value, b_.value, s_.value))
last_in_bar = {}
for n_, r_, x_, b_, s_ in rows:
    if x_ >= 0 and x_ != r_:
        last_in_bar[b_] = (n_, x_)
leads = sum(1 for n_, x_ in last_in_bar.values() if (n_ - x_) % 12 in (11, 1, 7, 10))
# on time: once the progression is known, the bar's first note already has the bar's chord (as a player who knows
# the song), the same root the bass plays later in the bar
first, later, known = {}, {}, set()
for n_, r_, x_, b_, s_ in rows:
    if x_ >= 0:
        known.add(b_ + 1)
    if s_ == 0:
        first[b_] = r_
    elif s_ >= 8:
        later.setdefault(b_, []).append(r_)
bars_ok = [b for b in first if b in known and b in later]
on_time = sum(1 for b in bars_ok if first[b] == max(set(later[b]), key=later[b].count))
check("the bass changes chord on the bar line, not after it", bars_ok and on_time >= 0.8 * len(bars_ok),
      "%d of %d bars" % (on_time, len(bars_ok)))
check("the bass leads into the next chord on some bars, not most", last_in_bar and 0.2 <= leads / len(last_in_bar) <= 0.85,
      "%d of %d bars before a change" % (leads, len(last_in_bar)))
end_t = 20 * 4 * beat
stopped = next((t for t, st, *_ in log if t > end_t and st == STOPPED), None)
check("when the guitar stops, the band ends the song within four bars", stopped is not None and stopped - end_t < 4 * 4 * beat,
      "%.1f s after" % ((stopped or 0) - end_t))
check("the band's output is clean and under -1 dBFS", np.isfinite(y).all() and np.abs(y).max() <= 0.891, "peak %.3f" % np.abs(y).max())
mix = y + 0.9 * np.stack([gtr, gtr], axis=1)
mp3("follow demo (guitar and band)", mix / max(1.0, np.abs(mix).max() / 0.95))
print("-- the recorded bass (Fashionbass)")
FB = os.path.join(DRUMS, "Fashionbass")
if os.path.isdir(FB):
    lib.js_init(FS)
    lib.js_bass_kit.argtypes = [C.c_char_p]
    lib.js_bass_note.argtypes = [C.c_int, C.c_float, C.c_int]
    check("it loads", lib.js_bass_kit(FB.encode()) == 1)
    cents, levels = [], {}
    for voice in (0, 1):                                   # Fingered, Picked
        lib.js_bass(voice)
        for note in (28, 33, 38, 43, 47, 52):
            for vel in (0.3, 0.95):
                buf = np.zeros(FS, np.float32)
                lib.js_bass_note(note, vel, 0)
                lib.js_bass_render(buf.ctypes.data_as(P), FS)
                lib.js_bass_off()
                tail = np.zeros(FS // 4, np.float32); lib.js_bass_render(tail.ctypes.data_as(P), FS // 4)
                seg = buf[int(0.15 * FS):int(0.95 * FS)].astype(np.float64)   # the sustain (a hard pluck starts sharp, as strings do)
                f = 440 * 2 ** ((note - 69) / 12)
                X = np.abs(np.fft.rfft(seg * np.hanning(len(seg)), 16 * len(seg))); fr = np.fft.rfftfreq(16 * len(seg), 1 / FS)
                sel = (fr > f * 0.94) & (fr < f * 1.06)
                cents.append(abs(1200 * np.log2(fr[sel][np.argmax(X[sel])] / f)))
                levels.setdefault(vel, []).append(rms(buf[:FS // 2]))
    check("every note in tune (within 10 cents)", max(cents) < 10, "worst %.1f cents" % max(cents))
    check("played harder is louder (4 dB or more)", np.mean(levels[0.95]) > 1.58 * np.mean(levels[0.3]),
          "%.1f dB against %.1f dB" % (db(np.mean(levels[0.95])), db(np.mean(levels[0.3]))))
    buf = np.zeros(FS // 2, np.float32); lib.js_bass_note(40, 0.6, 1); lib.js_bass_render(buf.ctypes.data_as(P), FS // 2)
    check("a dead note is a short thud", rms(buf[:FS // 10]) > 1e-3 and rms(buf[FS // 4:]) < 0.1 * rms(buf[:FS // 10]))
else:
    print("skipped (no Fashionbass in %s: jam/fetch_bass.sh puts it there)" % DRUMS)

print("-- a rest is not a stop")
# twelve bars with a bar's break after bar 6 (the player rests a bar, then plays on): the band plays through it;
# then a last chord on the one, left to ring: the band ends within three bars
bpm = 100
beat = 60.0 / bpm
x = song(bpm, prog, 6, quiet_bars_end=1)
x = np.concatenate([x[:int(7 * 4 * beat * FS)], song(bpm, prog, 6, quiet_bars_end=0)[:int(6 * 4 * beat * FS)]])
last = strum(CHORDS["G"], 4 * 4 * beat, 0.6)
x = np.concatenate([x, last, np.zeros(int(6 * 4 * beat * FS))]).astype(np.float32)
lib.js_init(FS)
lib.js_load(os.path.join(JAM, "kits.txt").encode(), DRUMS.encode(), os.path.join(JAM, "styles.txt").encode())
lib.js_style(0); lib.js_kit(lib.js_style_kit(0)); lib.js_bass(lib.js_style_bass(0))
lib.js_follow(1, 1, 0, 1); lib.js_count_in(0); lib.js_bpm(120.0)
lib.js_arm()
rlog = []
def hook5(i0):
    if i0 % (BLOCK * 32) == 0:
        rlog.append((i0 / FS, lib.js_state()))
run(x, hook=hook5)
rest_from, rest_to = 6 * 4 * beat, 7 * 4 * beat
in_rest = [st for t, st in rlog if rest_from + 0.5 < t < rest_to + 0.5]
check("a bar's rest: the band plays on through it", in_rest and all(st == PLAYING for st in in_rest),
      "%d of %d moments playing" % (sum(st == PLAYING for st in in_rest), len(in_rest)))
end_t = 13 * 4 * beat
ending = next((t for t, st in rlog if t > end_t and st == ENDING), None)
stopped = next((t for t, st in rlog if t > end_t and st == STOPPED), None)
check("a last chord on the one, left to ring: the band plays its ending from the second bar line", ending is not None and ending - end_t < 2 * 4 * beat + beat,
      "%.1f s after" % (ending - end_t) if ending else "never")
check("... and has stopped a bar later", stopped is not None and stopped - end_t < 3.5 * 4 * beat,
      "%.1f s after" % (stopped - end_t) if stopped else "never")

print("-- the three endings (End pressed in bar 4)")
for kind, name in ((0, "a fill and the ending"), (1, "one hit"), (2, "fade out")):
    lib.js_init(FS)
    lib.js_load(os.path.join(JAM, "kits.txt").encode(), DRUMS.encode(), os.path.join(JAM, "styles.txt").encode())
    lib.js_style(0); lib.js_kit(lib.js_style_kit(0)); lib.js_bass(lib.js_style_bass(0))
    lib.js_follow(0, 0, 0, 0); lib.js_count_in(0); lib.js_bpm(120.0); lib.js_end_kind(kind)
    lib.js_cmd(START)
    bar = 2.0
    elog = []
    def hook6(i0):
        if i0 == int(3.5 * bar * FS) // BLOCK * BLOCK:
            lib.js_cmd(STOP)
        if i0 % (BLOCK * 32) == 0:
            elog.append((i0 / FS, lib.js_state()))
    y = run(None, sec=13 * bar, hook=hook6)
    stopped = next((t for t, st in elog if st == STOPPED and t > 3.5 * bar), None)
    want = {0: 5 * bar, 1: 4 * bar, 2: 6 * bar}[kind]           # the ending bar, the hit on the one, two bars of fade
    after = y[int((want + 4.0) * FS):int((want + 5.0) * FS)]
    check("%s: done by bar %d" % (name, want / bar + 1), stopped is not None and stopped <= want + 0.1,
          "stopped at %.2f s" % stopped if stopped else "never")
    check("%s: quiet four seconds later" % name, rms(after) < 0.01, "%.1f dB" % db(rms(after)))
    if kind == 2:
        a, b = rms(y[int(4.0 * bar * FS):int(4.5 * bar * FS)]), rms(y[int(5.3 * bar * FS):int(5.8 * bar * FS)])
        check("fade out: the second bar is softer than the first", b < 0.5 * a, "%.1f dB then %.1f dB" % (db(a), db(b)))
    mp3("ending_%d" % kind, y)

print("-- soloing over the changes")
def solo(bpm, bars, seed=5):
    rng = np.random.default_rng(seed)
    beat = 60.0 / bpm
    x = np.zeros(int(bars * 4 * beat * FS) + FS)
    scale = [55, 57, 59, 62, 64, 67, 69, 71, 74, 76, 79]       # G major pentatonic and its sixth
    t = 0.0
    while t < bars * 4 * beat - 0.5:
        m = scale[rng.integers(len(scale))]
        d = beat * (0.5 if rng.random() < 0.7 else 1.0)
        n = int((d + 0.25) * FS)
        tt = np.arange(n) / FS
        f = NOTE(m)
        v = sum(np.sin(2 * np.pi * f * k * tt) / k ** 1.5 * np.exp(-tt * (2 + k)) for k in range(1, 7))
        i0 = int(t * FS)
        x[i0:i0 + n] += 0.5 * v[:len(x) - i0]
        t += d
    return x.astype(np.float32)
bpm = 100
chords = song(bpm, prog, 12, quiet_bars_end=0)
lead = solo(bpm, 8)
beat = 60.0 / bpm
gtr2 = np.concatenate([chords[:int(12 * 4 * beat * FS)], lead]).astype(np.float32)
lib.js_init(FS)
lib.js_load(os.path.join(JAM, "kits.txt").encode(), DRUMS.encode(), os.path.join(JAM, "styles.txt").encode())
lib.js_style(rock); lib.js_kit(0); lib.js_bass(0)
lib.js_follow(1, 1, 0, 0); lib.js_count_in(0); lib.js_bpm(120.0)
lib.js_arm()
slog = []
def hook2(i0):
    if i0 % (FS // 8) < BLOCK:
        slog.append((i0 / FS, lib.js_state(), lib.js_soloing(), lib.js_cycle(), lib.js_band_root(), lib.js_beat()))
y2 = run(gtr2, hook=hook2)
solo_t = 12 * 4 * beat
check("it learns the progression's length (4 bars)", any(c == 4 for t, st, so, c, r, b in slog if t < solo_t + 1))
on = [so for t, st, so, c, r, b in slog if solo_t + 2.5 < t < solo_t + 8 * 4 * beat - 0.5]
check("it hears the solo (single notes)", on and np.mean(on) > 0.8, "%.0f%% of the solo" % (100 * np.mean(on) if on else 0))
# under the solo, the band keeps the changes: the band's chord follows G D Em C on its own bar grid
good = tot = 0
for t, st, so, c, r, b in slog:
    if so and st == PLAYING and b > 0:
        bar_no = int(b // 4)
        if (b % 4) < 0.5 or (b % 4) > 3.5:
            continue
        tot += 1
        # which chord the guitar played at this bar of the band, earlier: same phase in the 4-bar cycle
        want = ROOT[prog[[p for p in range(4) if True][0]]]
        good += r in (ROOT[x] for x in prog)
check("under the solo the bass plays the progression's chords", tot and good == tot)
# and in the right order: the band's chord changes at bar lines and cycles through 4 different roots
seq = []
for t, st, so, c, r, b in slog:
    if so and st == PLAYING and 1.0 < (b % 4) < 3.0:
        bar_no = int(b // 4)
        if not seq or seq[-1][0] != bar_no:
            seq.append((bar_no, r))
roots = [r for _, r in seq]
cyc_ok = len(roots) >= 5 and all(roots[i] == roots[i - 4] for i in range(4, len(roots))) and len(set(roots[:4])) == 4
check("... in order, every bar, round and round", cyc_ok, " ".join(str(r) for r in roots))
mix2 = y2 + 0.9 * np.stack([gtr2, gtr2], axis=1)
mp3("solo demo (chords, then a solo over the changes)", mix2 / max(1.0, np.abs(mix2).max() / 0.95))

print("-- power chords (as the pedal hears them: the dry guitar, before the amp)")
def power(bpm, roots, bars, gain=30.0):
    beat = 60.0 / bpm
    x = np.zeros(int((bars + 3) * 4 * beat * FS))
    for b in range(bars):
        r = roots[b % len(roots)]
        for e in range(8):                                  # palm-muted eighths, the one accented
            n = int(beat * 0.5 * FS)
            tt = np.arange(n) / FS
            v = sum(np.sin(2 * np.pi * NOTE(m) * k * tt + k) / k for m in (r, r + 7, r + 12) for k in range(1, 4))
            v *= np.exp(-tt * (9 if e else 5)) * (1.0 if e == 0 else 0.7)
            i0 = int((b * 4 + e * 0.5) * beat * FS)
            x[i0:i0 + n] += v
    return (0.12 * x).astype(np.float32)                    # the DI: the amp comes later, in the preset
bpm = 132
roots = [40, 45, 50, 48]                                     # E5 A5 D5 C5
pw = power(bpm, roots, 16)
lib.js_init(FS)
lib.js_load(os.path.join(JAM, "kits.txt").encode(), DRUMS.encode(), os.path.join(JAM, "styles.txt").encode())
hr = names.index("Hard Rock")
lib.js_style(hr); lib.js_kit(lib.js_style_kit(hr)); lib.js_bass(lib.js_style_bass(hr))
lib.js_follow(1, 1, 0, 1); lib.js_count_in(0); lib.js_bpm(100.0)
lib.js_arm()
plog = []
def hook3(i0):
    if i0 % (FS // 8) < BLOCK:
        plog.append((i0 / FS, lib.js_state(), lib.js_bpm_now(), lib.js_chord_root(), lib.js_chord_qual(), lib.js_beat()))
y3 = run(pw, hook=hook3)
tp = [b for t, st, b, *_ in plog if st == PLAYING and t > 8]
check("palm-muted power chords: the tempo (132 bpm)", tp and abs(np.median(tp) - bpm) < 2, "%.1f" % (np.median(tp) if tp else 0))
beat = 60.0 / bpm
hits = tot = 0
for b in range(3, 15):
    t = (b * 4 + 2.5) * beat
    rs = [(r, q) for tt, st, _, r, q, _ in plog if abs(tt - t) < 0.07]
    if rs:
        tot += 1
        hits += rs[0][0] == roots[b % 4] % 12
check("... and the roots (E A D C)", tot and hits >= 0.85 * tot, "%d of %d" % (hits, tot))
quals = [q for t, st, b, r, q, _ in plog if st == PLAYING and t > 8]
lib.js_drive.restype = C.c_float
print("     qualities heard:", {q: quals.count(q) for q in set(quals)}, "drive %.3f" % lib.js_drive())
check("... heard as power chords (no third)", quals and np.mean([q == 2 for q in quals]) > 0.6, "%.0f%%" % (100 * np.mean([q == 2 for q in quals]) if quals else 0))
mix3 = y3 + np.stack([pw, pw], axis=1)
mp3("power chords demo (hard rock follows)", mix3 / max(1.0, np.abs(mix3).max() / 0.95))
# pi-Stomp's real metal DI: no answer key, but the band must start, keep a steady tempo and not chase every note
di_path = os.path.join(os.environ.get("PSO_UF", "/home/pistomp/data/user-files"), "Audio Recordings/Metal Guitar DI.wav")
if os.path.exists(di_path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", di_path, "-f", "f32le", "-ac", "1", "-ar", str(FS), "-"], capture_output=True).stdout
    di = np.frombuffer(raw, np.float32)[:40 * FS].copy()
    lib.js_init(FS)
    lib.js_load(os.path.join(JAM, "kits.txt").encode(), DRUMS.encode(), os.path.join(JAM, "styles.txt").encode())
    mt = names.index("Metal")
    lib.js_style(mt); lib.js_kit(lib.js_style_kit(mt)); lib.js_bass(lib.js_style_bass(mt))
    lib.js_follow(1, 1, 0, 0); lib.js_count_in(0)
    lib.js_arm()
    dlog = []
    def hook4(i0):
        if i0 % (FS // 8) < BLOCK:
            dlog.append((i0 / FS, lib.js_state(), lib.js_bpm_now(), lib.js_band_root()))
    y4 = run(di, hook=hook4)
    tp = [b for t, st, b, r in dlog if st == PLAYING and t > 10]
    check("a real metal DI riff: the band starts and holds a steady tempo", tp and np.std(tp) < 2.0,
          "%.1f bpm, spread %.2f" % (np.median(tp) if tp else 0, np.std(tp) if tp else 0))
    rs = [r for t, st, b, r in dlog if st == PLAYING]
    changes = sum(1 for a, b in zip(rs, rs[1:]) if a != b)
    bars = len(rs) / 8.0 / (4 * 60.0 / (np.median(tp) if tp else 120))
    check("... and the bass changes chord at a musical rate (not on every note)", bars and changes / bars < 3, "%.1f changes a bar" % (changes / bars if bars else 0))
    mix4 = y4 + 1.5 * np.stack([di, di], axis=1)
    mp3("metal DI demo (the band on a real riff)", mix4 / max(1.0, np.abs(mix4).max() / 0.95))

print("-- the trained drummer (Groove MIDI Dataset)")
DRUMMER = os.path.join(JAM, "drummer.bin")
KITS, STY = os.path.join(JAM, "kits.txt"), os.path.join(JAM, "styles.txt")
lib.js_drummer_load.argtypes = [C.c_char_p]
lib.js_drummer_us.restype = C.c_double
if not os.path.exists(DRUMMER):
    check("the trained drummer is there (jam/drummer.bin)", False)
else:
    check("the trained drummer loads", lib.js_drummer_load(DRUMMER.encode()) == 0)
    us = lib.js_drummer_us(2000)
    check("a bar takes it a fraction of a millisecond (%.0f us here; the A53 about 10 times more)" % us, us < 100)
    D = (C.c_int(), C.c_float(), C.c_int(), C.c_long(), C.c_int())

    def bars_of(style, on, nbars=24, bpm=None):
        """The band alone for nbars at the style's tempo, following nothing: every hit (drum, strength, ms, bar, step)."""
        lib.js_init(FS); lib.js_load(KITS.encode(), DRUMS.encode(), STY.encode())
        lib.js_drummer_load(DRUMMER.encode()); lib.js_drummer(on)
        lib.js_style(style); lib.js_kit(lib.js_style_kit(style)); lib.js_bass(lib.js_style_bass(style))
        b = bpm or lib.js_style_bpm(style)
        lib.js_bpm(b); lib.js_levels(0.65, 0.6); lib.js_follow(0, 0, 0, 0); lib.js_count_in(0)
        lib.js_log(1); lib.js_cmd(START)
        l, r = np.zeros(BLOCK, np.float32), np.zeros(BLOCK, np.float32)
        P = C.POINTER(C.c_float)
        for _ in range(int(nbars * 4 * 60.0 / b * FS / BLOCK)):
            lib.js_run(None, l.ctypes.data_as(P), r.ctypes.data_as(P), BLOCK)
        hits = []
        for i in range(lib.js_log_n()):
            lib.js_log_get(i, *[C.byref(x) for x in D])
            hits.append((D[0].value, D[1].value, D[2].value * 1000.0 / FS, D[3].value, D[4].value))
        lib.js_log(0)
        return hits

    names_l = [lib.js_style_name(i).decode() for i in range(lib.js_load(KITS.encode(), DRUMS.encode(), STY.encode()))]
    rock, funk = names_l.index("Rock"), names_l.index("Funk")
    for st, nm in ((rock, "Rock"), (funk, "Funk")):
        on, off = bars_of(st, 1), bars_of(st, 0)
        SN, KI, HH = 1, 0, (4, 5, 6, 7)
        bars_on = sorted({h[3] for h in on})
        back = [any(h[0] == SN and h[4] in (4, 12) for h in on if h[3] == b) for b in bars_on[1:-1]]
        check("%s: the backbeat stays (snare on 2 and 4 every bar)" % nm, back and all(back), "%d of %d bars" % (sum(back), len(back)))
        def spread(hits):
            """How much the hat's strength on the same sixteenth changes from bar to bar (a drummer never plays it twice
            the same; the written bar does, give or take a little jitter)."""
            by = {}
            for h in hits:
                if h[0] in HH:
                    by.setdefault(h[4], []).append(h[1])
            return float(np.mean([np.std(v) for v in by.values() if len(v) > 4]))
        def accent(hits):
            """Hi-hat on the beat against the sixteenths between: drummers lean on the beat."""
            on_b = [h[1] for h in hits if h[0] in HH and h[4] % 4 == 0]
            off_b = [h[1] for h in hits if h[0] in HH and h[4] % 2 == 1] or [h[1] for h in hits if h[0] in HH and h[4] % 4 == 2]
            return np.mean(on_b) / max(1e-6, np.mean(off_b)) if on_b and off_b else 1.0
        check("%s: the hi-hat leans on the beat, as drummers play it (%.2f louder; as written %.2f), and varies bar to bar (%.3f, %.3f)"
              % (nm, accent(on), accent(off), spread(on), spread(off)), accent(on) > 1.1 and spread(on) > 0.02)
        ms = [h[2] for h in on]
        check("%s: hits land around the grid, a drummer's few ms either way, never far" % nm,
              np.std(ms) > 2.0 and min(ms) >= 0 and max(ms) <= 40, "spread %.1f ms, %.0f..%.0f" % (np.std(ms), min(ms), max(ms)))
        pats = [frozenset(h[4] for h in on if h[3] == b and h[0] == KI) for b in bars_on[1:-1]]
        same = [len(a & b) / max(1, len(a | b)) for a, b in zip(pats, pats[1:])]
        check("%s: each bar a little different, the groove the same (kick pattern overlap %.2f)" % (nm, np.mean(same)),
              0.6 < np.mean(same) < 1.0 and len(set(pats)) > 1)
        extra_crash = [h for h in on if h[0] in (10, 11) and h[4] != 0]
        check("%s: no crash in the middle of a bar" % nm, not extra_crash, str(extra_crash[:3]))
        if nm == "Funk":
            ghosts = [h for h in on if h[0] == SN and h[1] < 0.45]
            g_off = [h for h in off if h[0] == SN and h[1] < 0.45]
            check("Funk: ghost notes on the snare, as a funk drummer plays", len(ghosts) >= 0.75 * len(bars_on) and len(ghosts) >= 0.8 * len(g_off),
                  "%d in %d bars, as written %d" % (len(ghosts), len(bars_on), len(g_off)))
    w = names_l.index("Waltz") if "Waltz" in names_l else -1
    if w >= 0:
        hw = bars_of(w, 1, 8)
        check("a waltz (3/4) plays as written: the drummer only knows bars of four", all(abs(h[2] - (5 + 0)) < 12 for h in hw))

print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
