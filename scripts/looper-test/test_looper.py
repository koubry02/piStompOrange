#!/usr/bin/env python3
"""The looper core (usr/lib/pso/looper/looper.h), off the pedal: record and play back, overdub after overdub with
undo and redo through all of them, auto-record from the first note (with its attack), loops rounded to the beat or
to the first track, three tracks in time, decay, multiply, reverse, half speed, fade out, memory running out, the
tempo worked out from a loop, no clicks anywhere. Run: python3 scripts/looper-test/test_looper.py"""
import ctypes as C
import os
import subprocess
import sys
import tempfile
import time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
so = os.path.join(tempfile.mkdtemp(), "looper.so")
subprocess.run(["gcc", "-O2", "-Wall", "-Werror", "-fPIC", "-shared", "-o", so, os.path.join(HERE, "shim.c"), "-lm"],
               check=True)
lib = C.CDLL(so)
FS, BLOCK = 48000, 128
(BUTTON, RECORD, PLAY, OVERDUB, STOP, UNDO, REDO, CLEAR, MULTIPLY, REVERSE, HALF, FADE, STOP_ALL, PLAY_ALL,
 CLEAR_ALL) = range(1, 16)
EMPTY, ARMED, RECORDING, PLAYING, OVERDUBBING, STOPPED, COUNTING = range(7)
lib.lp_init.argtypes = [C.c_float, C.c_double]
lib.lp_level.argtypes = [C.c_int, C.c_float]
lib.lp_bpm.argtypes = [C.c_float]
lib.lp_decay.argtypes = [C.c_float]
lib.lp_len.restype = lib.lp_pos.restype = C.c_uint
lib.lp_used.restype = C.c_double
lib.lp_tempo.restype = C.c_float
fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


P = C.POINTER(C.c_float)


def run(x, cmds=()):
    """x: (n, 2) input, or seconds of silence; cmds: (track, command) given before the first block."""
    if not isinstance(x, np.ndarray):
        x = np.zeros((int(round(x * FS)), 2), np.float32)
    for k, c in cmds:
        lib.lp_cmd(k, c)
    n = len(x)
    il, ir = np.ascontiguousarray(x[:, 0], np.float32), np.ascontiguousarray(x[:, 1], np.float32)
    ol, orr = np.zeros(n, np.float32), np.zeros(n, np.float32)
    for i in range(0, n, BLOCK):
        m = min(BLOCK, n - i)
        lib.lp_run(il[i:].ctypes.data_as(P), ir[i:].ctypes.data_as(P), ol[i:].ctypes.data_as(P),
                   orr[i:].ctypes.data_as(P), m)
    return np.stack([ol, orr], axis=1)


def cmd(k, c):
    """A command between blocks (it takes effect at the start of the next block)."""
    lib.lp_cmd(k, c)
    run(np.zeros((BLOCK, 2), np.float32))


def tone(sec, f, a=0.3, f2=None):
    t = np.arange(int(round(sec * FS))) / FS
    return np.stack([a * np.sin(2 * np.pi * f * t), a * np.sin(2 * np.pi * (f2 or f * 1.5) * t)], axis=1).astype(np.float32)


rms = lambda v: float(np.sqrt(np.mean(np.square(v, dtype=np.float64)))) if len(v) else 0.0
db = lambda v: 20 * np.log10(max(v, 1e-12))
clicky = lambda y: float(np.max(np.abs(np.diff(y[:, 0])))) if len(y) > 1 else 0.0
assert lib.lp_init(FS, 600 * FS) == 0

print("-- record and play")
cmd(0, BUTTON)
check("first press records", lib.lp_state(0) == RECORDING)
A = tone(2.0, 220)
run(A)
lib.lp_cmd(0, BUTTON)
y = run(5.0)
L = lib.lp_len(0)
check("second press closes the loop and plays it", lib.lp_state(0) == PLAYING and abs(L - 2.0 * FS) <= 2 * BLOCK, "len %d" % L)
check("it plays the same every time round", np.max(np.abs(y[:L] - y[L:2 * L])) < 1e-6)
# what was played, in the loop: line it up and compare away from the faded ends
ref = np.concatenate([np.zeros((BLOCK, 2), np.float32), A])[:L]
k = int(np.argmax(np.correlate(y[:L, 0], ref[:, 0], "full"))) - (L - 1)
mid = slice(int(0.3 * FS), int(1.7 * FS))
check("it is what was played", np.max(np.abs(np.roll(ref, k, axis=0)[mid] - y[mid])) < 1e-5)
check("no click where the loop goes round", clicky(y) < 0.03, "largest step %.4f" % clicky(y))

print("-- overdubs, undo, redo")
base = run(L / FS)
levels = [db(rms(base))]
for j in range(5):                                  # five overdubs, each a full round
    cmd(0, OVERDUB)
    run(tone(L / FS, 300 + 70 * j, 0.1, 500 + 50 * j))
    cmd(0, PLAY)
    run(L / FS)                                     # it finishes its round
    levels.append(db(rms(run(L / FS))))
check("five overdubs: six layers", lib.lp_layers(0) == 6, "%d" % lib.lp_layers(0))
check("each overdub is heard (louder every time)", all(b > a for a, b in zip(levels, levels[1:])),
      " ".join("%.1f" % v for v in levels))
for j in range(3):
    cmd(0, UNDO)
y = run(L / FS)
check("undo three times: back to three layers", lib.lp_layers(0) == 3 and abs(db(rms(y)) - levels[2]) < 0.2,
      "%.1f vs %.1f dB" % (db(rms(y)), levels[2]))
for j in range(2):
    cmd(0, REDO)
y = run(L / FS)
check("redo twice: five layers", lib.lp_layers(0) == 5 and abs(db(rms(y)) - levels[4]) < 0.2)
for j in range(10):
    cmd(0, UNDO)
y = run(L / FS)
check("undo never takes the first recording", lib.lp_layers(0) == 1 and abs(db(rms(y)) - levels[0]) < 0.2)
cmd(0, OVERDUB)
run(tone(L / FS, 410, 0.1))
cmd(0, PLAY)
run(2 * L / FS)
check("a new overdub after undo replaces the undone ones", lib.lp_layers(0) == 2 and lib.lp_made(0) == 2,
      "%d active of %d" % (lib.lp_layers(0), lib.lp_made(0)))
cmd(0, OVERDUB)
run(tone(0.5, 700, 0.3))
cmd(0, UNDO)
check("undo during an overdub drops it and plays on", lib.lp_state(0) == PLAYING and lib.lp_layers(0) == 2)
two = db(rms(run(L / FS)))
cmd(0, OVERDUB)
run(tone(0.4, 900, 0.2))
cmd(0, PLAY)                                        # stopped part way round
y = run(L / FS)
run(L / FS)
check("an overdub stopped part way round is kept (and only that part)", lib.lp_layers(0) == 3 and
      db(rms(run(L / FS))) > two + 0.05)

print("-- stop, play, fade, clear")
y = run(0.1, [(0, STOP)])
check("stop: quiet within 2 ms", lib.lp_state(0) == STOPPED and rms(y[int(0.01 * FS):]) == 0)
check("... without a click", clicky(y) < 0.03, "%.4f" % clicky(y))
y = run(0.5, [(0, BUTTON)])
check("a press after stop plays from the top", lib.lp_state(0) == PLAYING and lib.lp_pos(0) == int(0.5 * FS) % L)
y = run(5.0, [(0, FADE)])
seg = [db(rms(y[int(s * FS):int((s + 0.5) * FS)])) for s in (0, 1.5, 3.0)]
check("fade out: down over about 4 s, then stopped", seg[0] > seg[1] > seg[2] and lib.lp_state(0) == STOPPED and
      rms(y[int(4.2 * FS):]) == 0, " ".join("%.1f" % v for v in seg))
used = lib.lp_used()
run(0.01, [(0, CLEAR)])
check("clear: empty, quiet, memory back", lib.lp_state(0) == EMPTY and lib.lp_used() == 0 and rms(run(0.3)) == 0,
      "used %d before" % used)

print("-- rounding to the beat and to the first track")
lib.lp_bpm(120.0)
for played, want in ((2.1, 2.0), (2.9, 3.0), (0.6, 2.0), (3.8, 4.0), (6.3, 6.5)):
    cmd(0, RECORD)
    run(tone(played - BLOCK / FS, 220))
    cmd(0, RECORD)
    check("at 120 bpm, %.1f s played makes a %.1f s loop" % (played, want), lib.lp_len(0) == int(want * FS),
          "%.3f s" % (lib.lp_len(0) / FS))
    cmd(0, CLEAR)
lib.lp_bpm(0.0)
cmd(0, RECORD)
run(tone(2.0, 220))
cmd(0, RECORD)
L1 = lib.lp_len(0)
cmd(1, RECORD)
run(tone(3.7, 330))
cmd(1, RECORD)
check("track 2 is a whole multiple of track 1 (3.7 s over a 2 s loop: 4 s)", lib.lp_len(1) == 2 * L1,
      "%d vs %d" % (lib.lp_len(1), L1))
run(1.234)
check("... and the two stay in step", lib.lp_pos(1) % L1 == lib.lp_pos(0), "%d %d" % (lib.lp_pos(1), lib.lp_pos(0)))
cmd(2, RECORD)
run(tone(1.2, 440))
cmd(2, RECORD)
check("track 3, shorter than track 1, is rounded up to it", lib.lp_len(2) == L1)
y = run(0.1, [(0, STOP_ALL)])
check("stop all", all(lib.lp_state(k) == STOPPED for k in range(3)))
run(0.01, [(0, PLAY_ALL)])
check("play all: from the top together", all(lib.lp_state(k) == PLAYING for k in range(3)) and
      lib.lp_pos(0) == lib.lp_pos(1) % L1 == lib.lp_pos(2))
run(0.01, [(0, CLEAR_ALL)])
check("clear all frees everything", lib.lp_used() == 0)

print("-- auto-record")
lib.lp_autorec(1)
cmd(0, BUTTON)
check("with auto-record, the press arms it", lib.lp_state(0) == ARMED)
run(1.0)
check("silence: still waiting", lib.lp_state(0) == ARMED)
note = tone(1.5, 196, 0.25)
note[:, :] *= np.exp(-np.arange(len(note)) / FS * 1.5)[:, None]
lead = np.zeros((BLOCK * 3 + 37, 2), np.float32)           # the note starts mid-block
run(np.concatenate([lead, note]))
check("the first note starts the recording", lib.lp_state(0) == RECORDING)
run(0.5)
cmd(0, RECORD)
lib.lp_autorec(0)
y = run(lib.lp_len(0) / FS)
y = run(lib.lp_len(0) / FS)                                 # a second round, from its start
on = int(np.argmax(np.abs(y[:, 0]) > 0.05))
first = int(np.argmax(np.abs(y[:, 0]) > 1e-4))
check("the attack is in the loop (pre-roll before the note)", 0 < first < on and on - first < 2000,
      "first sound at %d, note at %d" % (first, on))
cmd(0, CLEAR)

print("-- decay, multiply, reverse, half speed")
cmd(0, RECORD)
run(tone(1.0, 220))
cmd(0, RECORD)
L = lib.lp_len(0)
start = db(rms(run(L / FS)))
lib.lp_decay(0.5)
cmd(0, OVERDUB)
run(3 * L / FS)                                            # overdub silence for three rounds
cmd(0, PLAY)
run(2 * L / FS)
after = db(rms(run(L / FS)))
check("decay 0.5 over three rounds: about 18 dB down", 14 < start - after < 22, "%.1f dB" % (start - after))
lib.lp_decay(1.0)
cmd(0, CLEAR)
cmd(0, RECORD)
run(tone(1.0, 220))
cmd(0, RECORD)
L = lib.lp_len(0)
cmd(0, MULTIPLY)
check("multiply: twice as long", lib.lp_len(0) == 2 * L)
y = run(4 * L / FS)
check("... the loop repeats in it", np.max(np.abs(y[:L] - y[L:2 * L])) < 1e-6)
cmd(0, OVERDUB)
run(tone(2 * L / FS, 500, 0.1))
cmd(0, PLAY)
run(2 * L / FS)
y = run(2 * L / FS)
check("... an overdub spans the longer loop", np.max(np.abs(y[:L] - y[L:2 * L])) > 0.01)
cmd(0, CLEAR)
ramp = np.linspace(0, 0.5, FS, dtype=np.float32)
cmd(0, RECORD)
run(np.stack([ramp, ramp], axis=1))
cmd(0, RECORD)
L = lib.lp_len(0)
cmd(0, REVERSE)
y = run(L / FS)
d = np.diff(y[int(0.2 * FS):int(0.8 * FS), 0])
check("reverse: the loop backwards", np.mean(d < 0) > 0.95, "%.2f falling" % np.mean(d < 0))
cmd(0, REVERSE)
cmd(0, CLEAR)
cmd(0, RECORD)
run(tone(1.0, 440, 0.3, 440))
cmd(0, RECORD)
cmd(0, HALF)
y = run(2.0)
spec = np.abs(np.fft.rfft(y[:, 0] * np.hanning(len(y))))
f = np.fft.rfftfreq(len(y), 1 / FS)[np.argmax(spec)]
check("half speed: an octave down", abs(f - 220) < 3, "%.1f Hz" % f)
check("... smooth (no zipper)", clicky(y) < 0.05, "%.4f" % clicky(y))
cmd(0, CLEAR_ALL)

print("-- memory")
lib.lp_free()
assert lib.lp_init(FS, 10 * FS) == 0
cmd(0, RECORD)
run(tone(12, 220))
check("recording until memory is full: the loop closes and plays", lib.lp_state(0) == PLAYING and lib.lp_len(0) <= 10 * FS)
cmd(0, OVERDUB)
check("an overdub with no memory left: keeps playing", lib.lp_state(0) == PLAYING)
cmd(0, CLEAR_ALL)

print("-- tempo from the loop")
def clicks(bpm, beats, swing=0.0):
    n = int(round(beats * 60 / bpm * FS))
    x = np.zeros((n, 2), np.float32)
    rng = np.random.default_rng(3)
    for b in range(beats * 2):                       # eighth notes, the beat louder
        i = int(b * 30 / bpm * FS + (swing * 30 / bpm * FS if b % 2 else 0))
        hit = rng.standard_normal((int(0.03 * FS), 1)) * np.exp(-np.arange(int(0.03 * FS)) / 300.0)[:, None]
        hit *= 0.4 if b % 2 == 0 else 0.15
        x[i:i + len(hit)] += hit[:n - i].astype(np.float32)
    return x
for bpm, beats in ((100, 8), (128, 16), (75, 4), (140, 8)):
    cmd(0, RECORD)
    run(clicks(bpm, beats)[:-BLOCK])
    cmd(0, RECORD)
    t = lib.lp_tempo(0)
    check("a loop at %d bpm: tempo found" % bpm, abs(t - bpm) < 1.5, "%.1f" % t)
    cmd(0, CLEAR)
cmd(0, RECORD)
run(tone(3.0, 220))
cmd(0, RECORD)
check("a held chord has no beat: no tempo made up", lib.lp_tempo(0) == 0, "%.1f" % lib.lp_tempo(0))
cmd(0, CLEAR)

print("-- count-in")
lib.lp_free()
assert lib.lp_init(FS, 120 * FS) == 0
lib.lp_bpm(120.0)
lib.lp_countin(1)
cmd(0, RECORD)
check("with a tempo and count-in on: the first loop counts a bar in", lib.lp_state(0) == COUNTING)
out = run(np.zeros((int(1.9 * FS), 2), np.float32))
beats = [i * FS // 2 for i in range(4)]
loud = [rms(out[b:b + 600, 0]) for b in beats]
quiet = rms(out[beats[0] + 2000:beats[1] - 200, 0])
check("... a click on each of the four beats, silence between", min(loud) > 0.05 and quiet < 1e-4, "%s / %.5f" % (["%.3f" % v for v in loud], quiet))
check("... the one higher than the others", np.argmax(np.abs(np.fft.rfft(out[0:1400, 0]))) > np.argmax(np.abs(np.fft.rfft(out[beats[1]:beats[1] + 1400, 0]))))
check("... still counting before the bar is up", lib.lp_state(0) == COUNTING)
x = tone(2.2, 330)
run(x)
check("... then it records, from the downbeat", lib.lp_state(0) == RECORDING)
cmd(0, RECORD)
check("a bar after the count, the loop is a bar (2 s at 120 bpm)", lib.lp_state(0) == PLAYING and abs(int(lib.lp_len(0)) - 2 * FS) <= BLOCK * 2,
      "%d" % lib.lp_len(0))
cmd(1, RECORD)
check("a second track doesn't count in (the first loop keeps the time)", lib.lp_state(1) == RECORDING)
cmd(1, STOP); cmd(1, CLEAR); cmd(0, CLEAR)
cmd(0, RECORD); run(0.5); cmd(0, BUTTON)
check("pressing again during the count stops it", lib.lp_state(0) == EMPTY)
lib.lp_bpm(0.0)
cmd(0, RECORD)
check("no tempo: no count-in, it records at once", lib.lp_state(0) == RECORDING)
cmd(0, RECORD); cmd(0, CLEAR)
lib.lp_countin(0)

print("-- cost")
lib.lp_free()
assert lib.lp_init(FS, 600 * FS) == 0
for k in range(3):
    cmd(k, RECORD)
    run(tone(4, 200 + k * 50))
    cmd(k, RECORD)
for j in range(8):
    cmd(0, OVERDUB)
    run(tone(4, 300, 0.05))
    cmd(0, PLAY)
cmd(1, OVERDUB)
x = tone(30, 300)
t0 = time.perf_counter()
run(x)
ns = (time.perf_counter() - t0) / len(x) * 1e9
print("     three tracks, nine layers, overdubbing: %.0f ns a sample here, Python driving it" % ns)
lib.lp_free()
print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
