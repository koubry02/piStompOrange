#!/usr/bin/env python3
"""The In block's hum and noise removal, off the pedal: pso-routing.c is built here and fed made-up guitar
   notes with mains hum and hiss, through the plugin's own LV2 entry points.
   python3 scripts/clean-test/test_clean.py        (needs gcc, lv2 headers and numpy)
"""
import ctypes as C
import os
import subprocess
import sys
import tempfile
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso/routing/pso-routing.c")
FS = 48000
fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


class Desc(C.Structure):
    pass


Desc._fields_ = [("URI", C.c_char_p),
                 ("instantiate", C.CFUNCTYPE(C.c_void_p, C.POINTER(Desc), C.c_double, C.c_char_p, C.c_void_p)),
                 ("connect_port", C.CFUNCTYPE(None, C.c_void_p, C.c_uint32, C.c_void_p)),
                 ("activate", C.c_void_p),
                 ("run", C.CFUNCTYPE(None, C.c_void_p, C.c_uint32)),
                 ("deactivate", C.c_void_p),
                 ("cleanup", C.CFUNCTYPE(None, C.c_void_p)),
                 ("extension_data", C.c_void_p)]

so = os.path.join(tempfile.mkdtemp(), "pso-routing.so")
subprocess.run(["gcc", "-O2", "-Wall", "-Werror", "-fPIC", "-shared", "-o", so, SRC, "-lm"], check=True)
lib = C.CDLL(so)
lib.lv2_descriptor.restype = C.POINTER(Desc)
IN = lib.lv2_descriptor(2).contents
assert IN.URI.endswith(b"#in"), IN.URI

PORTS = {"gain": 2, "hum": 3, "noise": 4, "thresh": 5, "depth": 6, "hum_found": 7, "floor": 8, "hum_lines": 9}


class In:
    def __init__(self, fresh=True, **values):
        """fresh: as on a new pedal (else it starts from what the last In learnt, as after a preset change)"""
        if fresh:
            lib.pso_in_forget()
        self.h = IN.instantiate(C.pointer(IN), FS, b"", None)
        self.c = {k: C.c_float(0.0) for k in PORTS}  # master (10) left unconnected: its default
        self.c["thresh"].value, self.c["depth"].value = -70.0, 15.0
        for k, v in values.items():
            self.c[k].value = v
        for k, i in PORTS.items():
            IN.connect_port(self.h, i, C.addressof(self.c[k]))

    def run(self, x, block=128):
        x = np.ascontiguousarray(x, dtype=np.float32)
        y = np.zeros_like(x)
        for i in range(0, len(x), block):
            xi, yi = x[i:i + block], y[i:i + block]
            IN.connect_port(self.h, 0, xi.ctypes.data)
            IN.connect_port(self.h, 1, yi.ctypes.data)
            IN.run(self.h, len(xi))
        return y

    def __getitem__(self, k):
        return self.c[k].value


rng = np.random.default_rng(7)
t = lambda sec: np.arange(int(sec * FS)) / FS
db = lambda v: 20 * np.log10(max(v, 1e-12))
rms = lambda v: float(np.sqrt(np.mean(np.square(v, dtype=np.float64))))


def notes(sec, every=2.0, length=1.5, freqs=(82.41, 110.0, 146.83, 196.0), level=-12.0):
    """Plucked notes: harmonics falling off, the high ones dying away faster, a short fade at each end."""
    out = np.zeros(int(sec * FS))
    for n, start in enumerate(np.arange(0.3, sec - length, every)):
        f0 = freqs[n % len(freqs)]
        tt = t(length)
        v = sum(np.sin(2 * np.pi * f0 * k * tt + k) / k * np.exp(-tt * 2.5 * (1 + k / 6))
                for k in range(1, 40) if f0 * k < 8000)
        v *= np.minimum(1, tt / 0.003) * np.minimum(1, (length - tt) / 0.05) * 10 ** (level / 20) / 1.5
        i = int(start * FS)
        out[i:i + len(v)] += v
    return out


def hum(sec, mains, level=-60.0):
    tt = t(sec)
    return 10 ** (level / 20) * sum(a * np.sin(2 * np.pi * mains * k * tt + k)
                                    for k, a in ((1, 1.0), (2, 0.5), (3, 0.8), (4, 0.2), (5, 0.4), (7, 0.2)))


def hiss(sec, level=-70.0):
    return rng.standard_normal(int(sec * FS)) * 10 ** (level / 20)


def band(x, f, width=1.0):
    """Energy (dB) within width Hz of f, from one long FFT."""
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
    freqs = np.fft.rfftfreq(len(x), 1 / FS)
    return 10 * np.log10(spec[(freqs > f - width) & (freqs < f + width)].sum() + 1e-30)


# Off: the trim alone, sample for sample as before
x = notes(4) + hum(4, 50) + hiss(4)
y = In(gain=0.0).run(x)
check("everything off: the signal goes through untouched", np.max(np.abs(y - x.astype(np.float32))) < 1e-7)
y = In(gain=6.0).run(x)
check("trim still works", abs(db(rms(y[FS:])) - db(rms(x[FS:])) - 6.0) < 0.05)

# Hum, Auto, 50 Hz and 60 Hz mains, with notes played over it
for mains in (50, 60):
    sec = 24
    n, h = notes(sec), hum(sec, mains)
    p = In(hum=1.0)
    y = p.run(n + h + hiss(sec))
    check("Auto finds %d Hz hum" % mains, p["hum_found"] == mains, "found %s" % p["hum_found"])
    check("... and learns the six harmonics that carry it (of twenty)", p["hum_lines"] == 6, "%d" % p["hum_lines"])
    tail = slice(12 * FS, sec * FS)
    yh = In(hum=float(2 if mains == 50 else 3)).run(h)[tail]   # the hum alone through the same notches
    cut = [band(h[tail], mains * k) - band(yh, mains * k) for k in (1, 2, 3, 5)]
    check("%d Hz hum and its harmonics are cut 25 dB or more" % mains, min(cut) >= 25, "cut %s dB" % [round(c) for c in cut])
    lost = [band(n[tail], f, 3) - band(In(hum=float(2 if mains == 50 else 3)).run(n)[tail], f, 3) for f in (82.41, 110.0, 146.83, 196.0)]
    check("the notes keep their tone at %d Hz mains (E2, A2, D3, G3 within 1.5 dB)" % mains, max(lost) < 1.5,
          "lost %s dB" % [round(v, 2) for v in lost])

# The mains drifts (50.2 Hz, 59.8 Hz) and a single coil buzzes: odd harmonics to the 19th, past 1 kHz
def buzz(sec, f0, level=-60.0):
    tt = t(sec)
    return 10 ** (level / 20) * sum(np.sin(2 * np.pi * f0 * k * tt + k) / k for k in (1, 2, 3, 5, 7, 9, 11, 13, 15, 17, 19))


for f0, mains in ((50.2, 50), (59.8, 60)):
    b = buzz(20, f0)
    for mode, name in ((1.0, "Auto"), (2.0 if mains == 50 else 3.0, "Manual")):
        p = In(hum=mode)
        y = p.run(b + hiss(20, -90))
        tail = slice(14 * FS, 20 * FS)
        cut = [band(b[tail], f0 * k, 1.5) - band(y[tail], f0 * k, 1.5) for k in (1, 3, 5, 9, 13, 19)]
        check("%s: buzz on %.1f Hz mains (drifted), cut 20 dB or more up to the 19th harmonic (%d Hz)"
              % (name, f0, f0 * 19), min(cut) >= 20 and (mode != 1.0 or p["hum_found"] == mains),
              "cut %s dB, found %s" % ([round(c) for c in cut], p["hum_found"]))

# A preset change makes a new In: it starts from what the last one learnt
In(hum=1.0, noise=1.0).run(hum(12, 50) + hiss(12, -70))
p = In(fresh=False, hum=1.0, noise=1.0)
h1, s1 = hum(1.5, 50), hiss(1.5, -70)
y = p.run(h1 + s1)
first = slice(int(0.3 * FS), int(1.5 * FS))
yh = In(fresh=False, hum=1.0).run(h1)[first]
check("after a preset change Auto knows the hum at once", p["hum_found"] == 50 and
      band(h1[first], 50, 2) - band(yh, 50, 2) >= 20, "found %s" % p["hum_found"])
cut = db(rms(s1[first])) - db(rms(y[first] - yh))
check("... and the hiss goes down in the first second", cut >= 10, "%.1f dB" % cut)

# Auto notches only the harmonics with hum on them: a note next to an empty one (D4, by 300 Hz) keeps its tone
sec = 24
h = hum(sec, 50)
tail = slice(12 * FS, sec * FS)
for f, what, quiet in ((293.66, "D4 next to an empty harmonic (300 Hz)", -12.0),):
    n1 = notes(sec, freqs=(f,), level=quiet)
    p = In(hum=1.0)
    p.run(h[:12 * FS] + hiss(12, -80))                       # learns the hum first
    auto = band(n1[tail], f, 3) - band(p.run(n1[tail] + h[tail]) - In(hum=2.0).run(h)[tail], f, 3)
    manual = band(n1[tail], f, 3) - band(In(hum=2.0).run(n1)[tail], f, 3)
    check("Auto keeps the tone of %s better than Manual" % what, auto < manual and auto < 0.5,
          "Auto loses %.2f dB, Manual %.2f dB" % (auto, manual))

# No hum at all: Auto doesn't make one up from the notes
p = In(hum=1.0)
p.run(notes(30, every=1.0, freqs=(98.0, 146.83, 196.0, 123.47, 185.0)) + hiss(30))
check("no hum: Auto finds none, even with notes near 100/150/120/180 Hz", p["hum_found"] == 0, "found %s" % p["hum_found"])
# Auto decides in the moments between notes: quiet hum, notes near 120/180 Hz, then non-stop playing
p = In(hum=1.0)
p.run(hum(30, 50, level=-80) + notes(30, every=2.0, freqs=(123.47, 185.0)) + hiss(30, -90))
check("quiet hum (-80 dB) with notes near 120/180 Hz: 50 Hz", p["hum_found"] == 50, "found %s" % p["hum_found"])
p.run(hum(40, 50, level=-80) + notes(40, every=0.5, length=1.0, freqs=(123.47, 185.0, 61.7)) + hiss(40, -90))
check("40 s of non-stop playing doesn't change it", p["hum_found"] == 50, "found %s" % p["hum_found"])

# Noise, Auto: hiss between notes goes down, the notes don't
sec = 30
n, s = notes(sec, every=3.0, length=2.0), hiss(sec, -70)
p = In(noise=1.0, depth=15.0)
y = p.run(n + s)
check("Auto learns the noise floor", abs(p["floor"] - (-70)) < 3, "%.1f dB" % p["floor"])
gaps = [slice(int((0.3 + k * 3 + 2.3) * FS), int((0.3 + k * 3 + 2.9) * FS)) for k in range(4, 9)]
cut = np.mean([db(rms((n + s)[g])) - db(rms(y[g])) for g in gaps])
check("between notes the hiss goes down 10 dB or more", cut >= 10, "%.1f dB" % cut)
hits = [slice(int((0.3 + k * 3) * FS), int((0.3 + k * 3 + 0.3) * FS)) for k in range(4, 9)]
change = max(abs(db(rms((n + s)[g])) - db(rms(y[g]))) for g in hits)
check("the notes themselves are untouched (first 300 ms within 0.3 dB)", change < 0.3, "%.2f dB" % change)
tails = [slice(int((0.3 + k * 3 + 1.4) * FS), int((0.3 + k * 3 + 1.9) * FS)) for k in range(4, 9)]
hi = lambda v: v - np.convolve(v, np.ones(24) / 24, mode="same")          # rough top end
top = np.mean([db(rms(hi((n + s)[g]))) - db(rms(hi(y[g]))) for g in tails])
check("as a note dies away its top end (the hiss) goes down first", top >= 3, "%.1f dB" % top)
k = 6
a = (n + s)[int((0.3 + k * 3) * FS):int((0.3 + k * 3 + 0.05) * FS)]
b = y[int((0.3 + k * 3) * FS):int((0.3 + k * 3 + 0.05) * FS)]
lag = int(np.argmax(np.correlate(b, a, "full"))) - (len(a) - 1)
check("no delay added", lag == 0, "lag %d samples" % lag)
p = In(noise=2.0, thresh=-60.0, depth=0.0)
y0 = p.run(n + s)
check("Manual with depth 0 dB changes nothing", np.max(np.abs(y0 - (n + s).astype(np.float32))) < 1e-6)

# A note stopped short: the hiss after it goes within 30 ms
st = notes(20, every=2.0, length=0.6) + hiss(20, -70)
p = In(noise=1.0)
y = p.run(st)
k = 8
stop = int((0.3 + k * 2 + 0.6) * FS)
after = slice(stop + int(0.04 * FS), stop + int(0.09 * FS))
cut = db(rms(st[after])) - db(rms(y[after]))
check("a note stopped short: the hiss goes down within 40 ms", cut >= 10, "%.1f dB" % cut)
ring = notes(20, every=4.0, length=3.5, level=-20) + hiss(20, -70)        # a note left to ring out
y = In(noise=1.0).run(ring)
k = 3
tail_ = slice(int((0.3 + k * 4 + 1.0) * FS), int((0.3 + k * 4 + 1.6) * FS))
change = abs(db(rms(ring[tail_])) - db(rms(y[tail_])))
check("a note left to ring out isn't choked while it's still over the hiss", change < 1.5, "%.2f dB" % change)

# Noise, Manual
p = In(noise=2.0, thresh=-60.0, depth=20.0)
y = p.run(n + s)
cut = np.mean([db(rms((n + s)[g])) - db(rms(y[g])) for g in gaps])
check("Manual at -60 dB: hiss at -70 goes down 15 dB or more", cut >= 15, "%.1f dB" % cut)
p = In(noise=2.0, thresh=-90.0, depth=20.0)
y = p.run(n + s)
cut = np.mean([db(rms((n + s)[g])) - db(rms(y[g])) for g in gaps])
check("Manual below the hiss leaves it alone", cut < 1, "%.1f dB" % cut)

# Soft playing for a long time isn't taken for noise
soft = notes(40, every=0.5, length=0.6, level=-40) + hiss(40, -70)
p = In(noise=1.0)
y = p.run(soft)
change = abs(db(rms(soft[30 * FS:])) - db(rms(y[30 * FS:])))
check("40 s of soft playing (-40 dB) stays as it is", change < 1, "%.2f dB, floor %.1f" % (change, p["floor"]))

# Master input, and a host that only knows the older ports (mod-host still running the old description)
x = notes(2).astype(np.float32)
p = In(gain=6.0); p.c["master"] = C.c_float(-10.0); IN.connect_port(p.h, 10, C.addressof(p.c["master"]))
y = p.run(x)
check("the master input adds to the trim", abs(db(rms(y[FS:])) - db(rms(x[FS:])) + 4.0) < 0.05,
      "%.2f dB" % (db(rms(y[FS:])) - db(rms(x[FS:]))))
h = IN.instantiate(C.pointer(IN), FS, b"", None)
g = C.c_float(6.0); IN.connect_port(h, 2, C.addressof(g))          # only in, out and the trim connected
y = np.zeros_like(x); IN.run(h, 64)                                  # audio not connected yet: does nothing
for i in range(0, len(x), 128):
    xi, yi = x[i:i + 128], y[i:i + 128]
    IN.connect_port(h, 0, xi.ctypes.data); IN.connect_port(h, 1, yi.ctypes.data); IN.run(h, len(xi))
check("ports the host never connected read as their defaults (In)", abs(db(rms(y[FS:])) - db(rms(x[FS:])) - 6.0) < 0.05)

# The pickup built into the input (routing/pickup.h): off is the input as before; on converts (here a humbucker made a
# single coil: brighter); switching it is a short fade, never a click
PU = {"pickup": 11, "pu_source": 12, "pu_target": 13, "pu_position": 14, "pu_tone": 15, "pu_found_hz": 16, "pu_found_type": 17,
      "pu_sure": 18}
def in_pickup(x, on, flip_at=None, **kw):
    p = In()
    c = {k: C.c_float(0.0) for k in PU}
    c["pu_tone"].value = 1.0; c["pu_source"].value = 4.0; c["pickup"].value = 1.0 if on else 0.0
    for k, v in kw.items():
        c[k].value = v
    for k, i in PU.items():
        IN.connect_port(p.h, i, C.addressof(c[k]))
    if flip_at is None:
        return p.run(x), c
    a = p.run(x[:flip_at]); c["pickup"].value = 1.0 - c["pickup"].value
    return np.concatenate([a, p.run(x[flip_at:])]), c
x = notes(4).astype(np.float32) + (0.02 * rng.standard_normal(4 * FS)).astype(np.float32)
y_plain = In().run(x)
y_off, _ = in_pickup(x, False)
check("pickup off: the input exactly as before", np.array_equal(y_off, y_plain))
y_on, _ = in_pickup(x, True, pu_target=0.0)
top = lambda v: band(v[FS:], 5000, 2.0)
check("pickup on (humbucker into single coil): brighter, level kept", db(top(y_on)) > db(top(y_off)) + 1.5 and
      abs(db(rms(y_on[FS:])) - db(rms(y_off[FS:]))) < 3, "top %+.1f dB" % (db(top(y_on)) - db(top(y_off))))
y_fl, _ = in_pickup(x, False, flip_at=2 * FS + 123, pu_target=0.0)
d = np.abs(np.diff(y_fl[2 * FS:2 * FS + 4000])).max()
d0 = np.abs(np.diff(y_plain[2 * FS:2 * FS + 4000])).max()
check("switching it on is a fade, no click", d < 2.5 * d0 + 1e-3, "%.3f against %.3f" % (d, d0))
for tg in range(20):
    y_t, _ = in_pickup(x[:FS], True, pu_target=float(tg))
    if not np.isfinite(y_t).all():
        check("every target finite on the input", False, str(tg)); break
else:
    check("every target finite on the input", True)

OUT = lib.lv2_descriptor(3).contents
assert OUT.URI.endswith(b"#out"), OUT.URI
def out_run(values, connect=range(4, 10)):
    h = OUT.instantiate(C.pointer(OUT), FS, b"", None)
    names = {4: "level", 5: "pan", 6: "mute", 7: "level_l", 8: "level_r", 9: "master"}
    cs = {i: C.c_float(values.get(names[i], 0.0)) for i in names}
    for i in connect:
        OUT.connect_port(h, i, C.addressof(cs[i]))
    a = np.ones(FS, dtype=np.float32); l = np.zeros_like(a); r = np.zeros_like(a)
    for i, buf in enumerate((a, a, l, r)):
        OUT.connect_port(h, i, buf.ctypes.data)
    OUT.run(h, FS)
    return db(float(l[-1])), db(float(r[-1]))
l, r = out_run({"level_r": -12.0})
check("Out: one jack's own level leaves the other alone", abs(l) < 0.01 and abs(r + 12) < 0.01, "%.2f %.2f" % (l, r))
l, r = out_run({"level": -6.0, "level_l": -3.0})
check("Out: the pair's level and a jack's own level add up", abs(l + 9) < 0.01 and abs(r + 6) < 0.01, "%.2f %.2f" % (l, r))
l, r = out_run({"master": -10.0, "level": 2.0})
check("Out: the master output acts on both jacks", abs(l + 8) < 0.01 and abs(r + 8) < 0.01, "%.2f %.2f" % (l, r))
l, r = out_run({"level": -6.0}, connect=range(4, 7))
check("ports the host never connected read as their defaults (Out)", abs(l + 6) < 0.01 and abs(r + 6) < 0.01, "%.2f %.2f" % (l, r))

# Everything on: what it costs
x = (notes(60) + hum(60, 50) + hiss(60)).astype(np.float32)
p = In(hum=1.0, noise=1.0)
t0 = time.perf_counter()
p.run(x, block=4096)
ns = (time.perf_counter() - t0) / len(x) * 1e9
print("     everything on: %.0f ns a sample on this computer (the pedal is slower)" % ns)

# Hostile control values (a corrupt preset, a confused host): NaN, infinities, huge and negative numbers on every
# control of every plugin in the bundle: every output stays a number (one NaN would silence the chain until a restart)
AUDIO = {b"#split": range(10), b"#merge": range(10), b"#in": range(2), b"#out": range(4), b"#pickup": range(2)}
NP = {b"#split": 13, b"#merge": 23, b"#in": 19, b"#out": 10, b"#pickup": 11}
bad_cases = []
for di in range(8):
    dp = lib.lv2_descriptor(di)
    if not dp:
        break
    D = dp.contents
    tag = D.URI[D.URI.index(b"#"):]
    for v in (float("nan"), float("inf"), -float("inf"), 1e30, -1e30, -5.0, 99999.0):
        h = D.instantiate(C.pointer(D), FS, b"", None)
        ctl = [C.c_float(v) for _ in range(NP[tag])]
        bufs = [np.zeros(256, np.float32) for _ in range(NP[tag])]
        for pi in range(NP[tag]):
            D.connect_port(h, pi, bufs[pi].ctypes.data if pi in AUDIO[tag] else C.addressof(ctl[pi]))
        sig = rng.normal(0, 0.3, 256).astype(np.float32)
        for _ in range(40):
            for pi in AUDIO[tag]:
                bufs[pi][:] = sig
            D.run(h, 256)
        if not all(np.isfinite(b).all() for b in bufs):
            bad_cases.append("%s %g" % (tag.decode(), v))
        D.cleanup(h)
check("hostile control values on every plugin: every output stays a number", not bad_cases, ", ".join(bad_cases[:6]))

print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
