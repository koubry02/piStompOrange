#!/usr/bin/env python3
"""pso-looper recording before the effects ("source dry") in a real JACK server (dummy driver): it records the guitar
as it comes in, plays the loop into the preset (not straight to the outputs), so a preset change re-amps the loop
live; the band hears the loop, the tuner doesn't; it won't switch while a loop exists, and switches back once
cleared. Needs jackd and the JACK-Client Python module; skips without them.
Run: python3 scripts/looper-test/test_dry.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

try:
    import jack
    import numpy as np
except Exception:  # noqa: BLE001
    print("SKIPPED (no JACK-Client or numpy)"); sys.exit(0)
if not shutil.which("jackd"):
    print("SKIPPED (no jackd)"); sys.exit(0)

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso/looper/pso-looper.c")
tmp = tempfile.mkdtemp()
binary = os.path.join(tmp, "pso-looper")
subprocess.run(["gcc", "-O2", "-Wall", "-Werror", "-o", binary, SRC, "-ljack", "-lm", "-lpthread"], check=True)
os.environ["JACK_NO_AUDIO_RESERVATION"] = "1"
server = "pso-dry-%d" % os.getpid()
os.environ["JACK_DEFAULT_SERVER"] = server
jackd = subprocess.Popen(["jackd", "-n", server, "-d", "dummy", "-r", "48000", "-p", "128", "-C", "2", "-P", "2"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.5)
fails = 0
db = lambda y: 20 * np.log10(np.sqrt(np.mean(np.asarray(y, np.float64) ** 2)) + 1e-12) if len(y) else -240


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


class Guitar:
    """The stand-in for the interface's inputs (gtr:in_1, gtr:in_2): a 330 Hz note while on."""
    def __init__(self):
        self.c = jack.Client("gtr", servername=server)
        self.o = [self.c.outports.register("in_1"), self.c.outports.register("in_2")]
        self.n, self.on = 0, True

        @self.c.set_process_callback
        def process(frames):
            t = (np.arange(frames) + self.n) / 48000.0
            v = (0.3 * np.sin(2 * np.pi * 330 * t) if self.on else np.zeros(frames)).astype(np.float32)
            for p in self.o:
                p.get_array()[:] = v
            self.n += frames
        self.c.activate()


class Fx:
    """The stand-in for the preset: what comes into its input, times its gain, to the outputs."""
    def __init__(self, name):
        self.c = jack.Client(name, servername=server)
        self.i = self.c.inports.register("in")
        self.o = [self.c.outports.register("out_l"), self.c.outports.register("out_r")]
        self.gain = 1.0

        @self.c.set_process_callback
        def process(frames):
            v = self.i.get_array() * self.gain
            for p in self.o:
                p.get_array()[:] = v
        self.c.activate()
        self.c.connect("gtr:in_1", self.i)
        self.c.connect(self.o[0], "system:playback_1")
        self.c.connect(self.o[1], "system:playback_2")

    def close(self):
        self.c.deactivate(); self.c.close()


class Ear:
    """Listens to what reaches the outputs (all of it: the preset and the looper's own outputs, if any)."""
    def __init__(self, src):
        self.c = jack.Client("ear", servername=server)
        self.i = self.c.inports.register("l")
        self.buf, self.rec = [], False

        @self.c.set_process_callback
        def process(frames):
            if self.rec:
                self.buf.append(self.i.get_array().copy())
        self.c.activate()
        self.follow(src)

    def follow(self, src):
        for p in self.c.get_all_connections(self.i):
            self.c.disconnect(p, self.i)
        for s in src:
            self.c.connect(s, self.i)

    def listen(self, sec):
        self.buf, self.rec = [], True
        time.sleep(sec)
        self.rec = False
        return np.concatenate(self.buf) if self.buf else np.zeros(0, np.float32)


lp = None
try:
    gtr = Guitar()
    fx = Fx("effect_1")
    # the band's ear and the tuner listen to the input too
    band = jack.Client("pso-jam", servername=server); band_in = band.inports.register("in"); band.activate()
    band.connect("gtr:in_1", band_in)              # the band listens to the guitar, and to the looper by itself (pso-jam.c)
    tuner = jack.Client("pso-tuner", servername=server); tuner_in = tuner.inports.register("in"); tuner.activate()
    tuner.connect("gtr:in_1", tuner_in)
    env = dict(os.environ, PSO_LOOPER_CAPTURE="gtr:in_")
    lp = subprocess.Popen([binary, "30"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env, bufsize=1)
    status = []
    threading.Thread(target=lambda: [status.append(l) for l in lp.stdout], daemon=True).start()
    say = lambda s: (lp.stdin.write(s + "\n"), lp.stdin.flush())
    last = lambda: json.loads(next(l for l in reversed(status) if l.startswith('{"tracks"')))
    time.sleep(1.0)
    watch = jack.Client("watch", servername=server)
    conns = lambda p: sorted(x.name for x in watch.get_all_connections(p))
    band.connect("pso-looper:out_l", band_in)
    say("source dry")
    time.sleep(0.6)
    check("before the effects: it records the guitar as it comes in", conns("pso-looper:in_l") == ["gtr:in_1"], str(conns("pso-looper:in_l")))
    outs = conns("pso-looper:out_l")
    check("... plays into the preset, not the outputs, the tuner or itself; the band still hears it",
          "effect_1:in" in outs and "pso-jam:in" in outs and "system:playback_1" not in outs and "pso-tuner:in" not in outs, str(outs))
    check("the status says so", last()["dry"] == 1)
    ear = Ear(["effect_1:out_l"])                  # what reaches the outputs: the preset (the looper is not on them)
    say("record 0"); time.sleep(1.5); say("record 0")
    time.sleep(0.3)
    gtr.on = False
    y = ear.listen(1.0)
    check("the loop plays through the preset", db(y) > -20, "%.1f dB" % db(y))
    fx.gain = 0.25
    y2 = ear.listen(1.0)
    check("change the preset's sound: the loop changes with it (re-amped live)", -14 < db(y2) - db(y) < -10,
          "%.1f dB" % (db(y2) - db(y)))
    fx.close()                                    # a preset change: the plugin goes, another comes
    fx = Fx("effect_7"); fx.gain = 2.0
    time.sleep(0.8)
    check("a new preset: the loop goes into it", "effect_7:in" in conns("pso-looper:out_l"), str(conns("pso-looper:out_l")))
    ear.follow(["effect_7:out_l"])
    y3 = ear.listen(1.0)
    check("... and is heard through it", db(y3) - db(y) > 4, "%.1f dB against the first" % (db(y3) - db(y)))
    say("source wet")
    time.sleep(0.5)
    check("no switching while a loop exists (it would be recorded twice)", last()["dry"] == 1 and
          "effect_7:in" in conns("pso-looper:out_l"))
    say("clearall"); time.sleep(0.4); say("source wet"); time.sleep(0.6)
    check("cleared: back to after the effects (the band still listening)", last()["dry"] == 0 and
          conns("pso-looper:out_l") == ["pso-jam:in", "system:playback_1"] and
          "effect_7:out_l" in conns("pso-looper:in_l"), "%s %s" % (conns("pso-looper:out_l"), conns("pso-looper:in_l")))
finally:
    if lp:
        lp.kill()
    jackd.terminate(); jackd.wait(5)
print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
