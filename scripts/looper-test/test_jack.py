#!/usr/bin/env python3
"""pso-looper in a real JACK server (dummy driver), off the pedal: it wires itself to what the preset sends to the
outputs, records and plays it back, and keeps the loop through a preset change (the preset's plugins go and new
ones come). Needs jackd, libjack-dev and the JACK-Client Python module; skips without them.
Run: python3 scripts/looper-test/test_jack.py"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import json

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
server = "pso-test-%d" % os.getpid()
os.environ["JACK_DEFAULT_SERVER"] = server
jackd = subprocess.Popen(["jackd", "-n", server, "-d", "dummy", "-r", "48000", "-p", "128", "-C", "2", "-P", "2"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.5)
fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


class Preset:
    """A stand-in for one of mod-host's plugins: plays a tone into system:playback_1/2."""
    def __init__(self, name, freq):
        self.c = jack.Client(name, servername=server)
        self.o = [self.c.outports.register("out_l"), self.c.outports.register("out_r")]
        self.freq, self.n, self.on = freq, 0, True

        @self.c.set_process_callback
        def process(frames):
            t = (np.arange(frames) + self.n) / 48000.0
            v = (0.3 * np.sin(2 * np.pi * self.freq * t) if self.on else np.zeros(frames)).astype(np.float32)
            for p in self.o:
                p.get_array()[:] = v
            self.n += frames
        self.c.activate()
        self.c.connect(self.o[0], "system:playback_1")
        self.c.connect(self.o[1], "system:playback_2")

    def close(self):
        self.c.deactivate(); self.c.close()


class Ear:
    """Listens to the looper's outputs."""
    def __init__(self):
        self.c = jack.Client("ear", servername=server)
        self.i = [self.c.inports.register("l"), self.c.inports.register("r")]
        self.buf, self.rec = [], False

        @self.c.set_process_callback
        def process(frames):
            if self.rec:
                self.buf.append(self.i[0].get_array().copy())
        self.c.activate()
        self.c.connect("pso-looper:out_l", self.i[0])
        self.c.connect("pso-looper:out_r", self.i[1])

    def listen(self, sec):
        self.buf, self.rec = [], True
        time.sleep(sec)
        self.rec = False
        return np.concatenate(self.buf) if self.buf else np.zeros(0, np.float32)


try:
    preset = Preset("effect_1", 440)
    env = dict(os.environ, JACK_DEFAULT_SERVER=server)
    lp = subprocess.Popen([binary, "30"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env, bufsize=1)
    import threading
    status = []
    threading.Thread(target=lambda: [status.append(l) for l in lp.stdout], daemon=True).start()
    time.sleep(1.0)
    watch = jack.Client("watch", servername=server)
    conns = [p.name for p in watch.get_all_connections("pso-looper:in_l")]
    check("the looper takes what the preset plays", "effect_1:out_l" in conns, str(conns))
    outs = [p.name for p in watch.get_all_connections("pso-looper:out_l")]
    check("and plays into the outputs", "system:playback_1" in outs, str(outs))
    # a monitor client between mod-host and the outputs (MOD's mod-monitor) is the preset too; the band is not
    mon, band = Preset("mod-monitor", 500), Preset("pso-jam", 300)
    time.sleep(0.8)
    conns = [p.name for p in watch.get_all_connections("pso-looper:in_l")]
    check("it takes a monitor client's output too (mod-monitor)", "mod-monitor:out_l" in conns, str(conns))
    check("... but never the band's", "pso-jam:out_l" not in conns, str(conns))
    mon.close(); band.close()
    time.sleep(0.5)
    ear = Ear()

    def say(line):
        lp.stdin.write(line + "\n"); lp.stdin.flush()

    # several lines at once (the agent sends its settings together): every one counts, none waits for the next
    lp.stdin.write("level 1 0.5\nlevel 2 0.25\ndecay 0.9\n"); lp.stdin.flush()
    time.sleep(0.4)
    st = json.loads(next(l for l in reversed(status) if l.startswith('{"tracks"')))
    check("commands sent together all count", st["tracks"][1]["level"] == 0.5 and st["tracks"][2]["level"] == 0.25 and st["decay"] == 0.9,
          "%s %s %s" % (st["tracks"][1]["level"], st["tracks"][2]["level"], st["decay"]))
    say("record 0")
    time.sleep(2.0)
    say("record 0")
    preset.on = False                          # stop playing: only the loop is heard now
    y = ear.listen(1.5)
    level = 20 * np.log10(np.sqrt(np.mean(y.astype(np.float64) ** 2)) + 1e-12) if len(y) else -240
    check("recorded and playing back", level > -15, "%.1f dB" % level)
    spec = np.abs(np.fft.rfft(y[:32768] * np.hanning(min(len(y), 32768))))
    f = np.fft.rfftfreq(min(len(y), 32768), 1 / 48000)[np.argmax(spec)] if len(y) else 0
    check("... what the preset played (440 Hz)", abs(f - 440) < 5, "%.1f Hz" % f)
    # garbage from a confused agent: NaN, infinities, huge numbers, nonsense words, an empty line, an overlong line
    for line in ("level 1 nan", "level 0 inf", "decay nan", "bpm nan", "bpm 0.0001", "bpm -inf", "threshold nan",
                 "beats 999999999999", "record 99999", "record -5", "zzz", "", "level", "x" * 5000, "save", "load 0"):
        say(line)
    time.sleep(0.6)
    st_line = next(l for l in reversed(status) if l.startswith('{"tracks"'))
    st = json.loads(st_line)
    y = ear.listen(1.0)
    level2 = 20 * np.log10(np.sqrt(np.mean(y.astype(np.float64) ** 2)) + 1e-12) if len(y) else -240
    check("garbage commands: still running, the loop still plays, the status still reads",
          lp.poll() is None and level2 > -15 and "nan" not in st_line and "inf" not in st_line, "%.1f dB" % level2)
    # a preset change: the plugin goes, another comes
    preset.close()
    preset = Preset("effect_7", 660)
    preset.on = False
    time.sleep(0.8)
    conns = [p.name for p in watch.get_all_connections("pso-looper:in_l")]
    check("after a preset change it takes the new preset", conns == ["effect_7:out_l"], str(conns))
    y = ear.listen(1.0)
    level2 = 20 * np.log10(np.sqrt(np.mean(y.astype(np.float64) ** 2)) + 1e-12) if len(y) else -240
    check("the loop played on through the preset change", abs(level2 - level) < 1.5, "%.1f dB" % level2)
    # overdub the new preset
    preset.on = True
    say("overdub 0")
    time.sleep(2.2)
    say("play 0")
    preset.on = False
    time.sleep(2.5)
    y = ear.listen(2.0)
    spec = np.abs(np.fft.rfft(y[:65536] * np.hanning(min(len(y), 65536))))
    fr = np.fft.rfftfreq(min(len(y), 65536), 1 / 48000)
    has = lambda hz: spec[(fr > hz - 5) & (fr < hz + 5)].max() > 0.1 * spec.max()
    check("an overdub with the new preset is heard with the old loop", has(440) and has(660))
    say("save -1 %s" % os.path.join(tmp, "loop.wav"))
    time.sleep(1.0)
    check("save writes a WAV", os.path.getsize(os.path.join(tmp, "loop.wav")) > 48000 * 8)
    say("clearall")
    time.sleep(0.3)
    say("load 1 %s" % os.path.join(tmp, "loop.wav"))
    time.sleep(1.0)
    say("play 1")
    y = ear.listen(1.0)
    level3 = 20 * np.log10(np.sqrt(np.mean(y.astype(np.float64) ** 2)) + 1e-12) if len(y) else -240
    check("a saved loop loads into a track and plays", level3 > -20, "%.1f dB" % level3)
    # an audio restart (a new buffer size, a new interface): JACK goes and comes back; the loop is still there
    for c in (ear.c, watch):
        try:
            c.deactivate(); c.close()
        except Exception:  # noqa: BLE001
            pass
    try:
        preset.close()
    except Exception:  # noqa: BLE001
        pass
    jackd.terminate(); jackd.wait(5)
    time.sleep(1.0)
    jackd = subprocess.Popen(["jackd", "-n", server, "-d", "dummy", "-r", "48000", "-p", "256", "-C", "2", "-P", "2"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(3.5)
    check("after JACK restarts, the looper is still running", lp.poll() is None)
    ear = None
    for _ in range(20):
        try:
            ear = Ear(); break
        except Exception:  # noqa: BLE001
            time.sleep(0.3)
    y = ear.listen(1.0) if ear else np.zeros(0, np.float32)
    level4 = 20 * np.log10(np.sqrt(np.mean(y.astype(np.float64) ** 2)) + 1e-12) if len(y) else -240
    check("... back on the new server, and the loop plays on", level4 > -20, "%.1f dB" % level4)
    lp.stdin.close()
    lp.wait(5)
    check("it quits when the agent goes", lp.returncode == 0)
finally:
    for p in ("lp",):
        try:
            globals()[p].kill()
        except Exception:  # noqa: BLE001
            pass
    try:
        jackd.terminate(); jackd.wait(5)
    except Exception:  # noqa: BLE001
        pass
print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
