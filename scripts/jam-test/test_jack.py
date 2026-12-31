#!/usr/bin/env python3
"""pso-jam in a real JACK server (dummy driver): it lists its styles, kits and basses, plays a style when started,
changes style and kit while playing (the kit loaded off the audio thread), and with "start when I play" it waits,
then starts on a strummed guitar and follows its chords. Needs jackd, libjack-dev, JACK-Client and the drum kits.
Run: python3 scripts/jam-test/test_jack.py [kits folder]"""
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
HERE = os.path.dirname(os.path.abspath(__file__))
JAM = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso/jam")
DRUMS = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("PSO_DRUMS", "/usr/share/pso/drums")
if not shutil.which("jackd") or not os.path.isdir(DRUMS):
    print("SKIPPED (no jackd or no drum kits)"); sys.exit(0)
tmp = tempfile.mkdtemp()
binary = os.path.join(tmp, "pso-jam")
subprocess.run(["gcc", "-O2", "-Wall", "-Wno-unused-function", "-o", binary, os.path.join(JAM, "pso-jam.c"), "-ljack", "-lm"], check=True)
server = "pso-jam-test-%d" % os.getpid()
os.environ["JACK_DEFAULT_SERVER"] = server
os.environ["JACK_NO_AUDIO_RESERVATION"] = "1"
jackd = subprocess.Popen(["jackd", "-n", server, "-d", "dummy", "-r", "48000", "-p", "256", "-C", "2", "-P", "2"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.5)
fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


FS = 48000
NOTE = lambda m: 440 * 2 ** ((m - 69) / 12)


def strums(bpm, prog, bars):
    beat = 60.0 / bpm
    x = np.zeros(int(bars * 4 * beat * FS) + FS, np.float32)
    voic = {"A": [45, 52, 57, 61, 64], "D": [50, 57, 62, 66], "E": [40, 47, 52, 56, 59, 64], "G": [43, 47, 50, 55, 59, 67]}
    for b in range(bars):
        for e in range(8):
            n = int((beat * 0.5 + 0.3) * FS)
            t = np.arange(n) / FS
            v = sum(np.sin(2 * np.pi * NOTE(m) * k * t) / k ** 1.2 * np.exp(-t * (1.5 + k)) for m in voic[prog[b % len(prog)]] for k in range(1, 7))
            v *= (0.3 if e % 2 == 0 else 0.15) / 5
            i0 = int((b * 4 + e * 0.5) * beat * FS)
            x[i0:i0 + n] += v[:len(x) - i0]
    return x


class Guitar:
    """Plays a strummed guitar into pso-jam's input (as the interface's input would)."""
    def __init__(self, x):
        self.c = jack.Client("gtr", servername=server)
        self.o = self.c.outports.register("out")
        self.x, self.i, self.on = x, 0, False

        @self.c.set_process_callback
        def process(frames):
            a = self.o.get_array()
            if self.on and self.i < len(self.x):
                seg = self.x[self.i:self.i + frames]
                a[:len(seg)] = seg; a[len(seg):] = 0
                self.i += frames
            else:
                a[:] = 0
        self.c.activate()


class Ear:
    def __init__(self):
        self.c = jack.Client("ear", servername=server)
        self.i = [self.c.inports.register("l"), self.c.inports.register("r")]
        self.buf, self.rec = [], False

        @self.c.set_process_callback
        def process(frames):
            if self.rec:
                self.buf.append(self.i[0].get_array().copy())
        self.c.activate()

    def listen(self, sec):
        self.buf, self.rec = [], True
        time.sleep(sec)
        self.rec = False
        return np.concatenate(self.buf) if self.buf else np.zeros(0, np.float32)


rms = lambda v: float(np.sqrt(np.mean(np.square(v, dtype=np.float64)))) if len(v) else 0.0
db = lambda v: 20 * np.log10(max(v, 1e-12))
try:
    gtr = Guitar(strums(100, ["A", "D", "E", "A"], 24))
    jam = subprocess.Popen([binary, os.path.join(JAM, "kits.txt"), DRUMS, os.path.join(JAM, "styles.txt"), "gtr:out"],
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1,
                           env=dict(os.environ, JACK_DEFAULT_SERVER=server))
    lines = []
    threading.Thread(target=lambda: [lines.append(l) for l in jam.stdout], daemon=True).start()
    time.sleep(3.0)
    cat = next((json.loads(l) for l in lines if l.startswith('{"styles"')), None)
    check("it lists its styles, kits and basses", cat and len(cat["styles"]) >= 20 and len(cat["kits"]) == 7 and len(cat["basses"]) == 5)
    ear = Ear()
    ear.c.connect("pso-jam:out_l", ear.i[0]); ear.c.connect("pso-jam:out_r", ear.i[1])
    say = lambda s: (jam.stdin.write(s + "\n"), jam.stdin.flush())
    last = lambda: json.loads(next(l for l in reversed(lines) if l.startswith('{"state"')))
    check("quiet while stopped", db(rms(ear.listen(0.5))) < -90)
    say("follow 0 0 0 0"); say("countin 0"); say("start")
    y = ear.listen(3.0)
    check("start: the band plays", db(rms(y)) > -30 and last()["state"] == "playing", "%.1f dB" % db(rms(y)))
    say("chorus")
    time.sleep(5.5)
    check("chorus: after a fill, the chorus groove", last()["part"] == "chorus")
    pl = last()["planned"]
    check("every verse and chorus bar planned in time, off the audio thread (drummer and bass player)",
          pl[1] >= 3 and pl[0] >= pl[1] - 1, "%d of %d" % tuple(pl))
    say("style %d" % [s["name"] for s in cat["styles"]].index("Funk"))
    time.sleep(1.0)
    y = ear.listen(2.0)
    check("a style with another kit, while playing: it changes and keeps playing", last()["style"] == [s["name"] for s in cat["styles"]].index("Funk")
          and db(rms(y)) > -30 and np.isfinite(y).all())
    say("kit 5")
    time.sleep(1.5)
    y = ear.listen(2.0)
    check("a kit change while playing (loaded off the audio thread)", last()["kit"] == 5 and db(rms(y)) > -30)
    # garbage from a confused agent: NaN, infinities, huge numbers, out-of-range indexes, nonsense, an overlong line
    for line in ("levels nan nan", "levels inf 1", "style nan", "style -1", "style 99999", "kit inf", "kit 2147483648",
                 "bpm nan", "bpm 1e30", "follow nan 1 1 1", "ending 7", "bass -3", "zzz", "", "x" * 5000):
        say(line)
    time.sleep(1.0)
    y = ear.listen(1.5)
    st = last()
    check("garbage commands: still playing, same style and kit, every sample a number",
          jam.poll() is None and st["state"] == "playing" and st["kit"] == 5 and np.isfinite(y).all() and db(rms(y)) > -30
          and 40 <= st["bpm"] <= 240, "%.1f dB, %s bpm, %s, kit %s, alive %s" % (db(rms(y)), st["bpm"], st["state"], st["kit"], jam.poll() is None))
    say("stop")
    t0 = time.time()
    while time.time() - t0 < 12 and last()["state"] != "stopped":
        time.sleep(0.1)
    took = time.time() - t0
    time.sleep(3.0)                                    # the last crash rings out
    q = db(rms(ear.listen(0.5)))
    check("stop: the ending at the next bar, then quiet", last()["state"] == "stopped" and took < 6 and q < -60, "%.1f s, then %.0f dB" % (took, q))
    # start when I play
    say("style 0"); say("follow 1 1 0 1"); say("arm")
    time.sleep(0.5)
    check("armed: it waits for the guitar", last()["state"] == "waiting")
    gtr.on = True
    t0 = time.time()
    while time.time() - t0 < 10 and last()["state"] != "playing":
        time.sleep(0.1)
    check("it starts when the guitar's tempo is clear", last()["state"] == "playing", "after %.1f s" % (time.time() - t0))
    time.sleep(6.0)
    st = last()
    check("at the guitar's tempo (100 bpm)", abs(st["bpm"] - 100) < 2, "%.1f" % st["bpm"])
    chords = set()
    for _ in range(40):
        chords.add(last()["chord"]); time.sleep(0.25)
    check("following the chords (A D E)", {"A", "D", "E"} <= chords, str(chords))
    gtr.on = False
    # an audio restart: JACK goes and comes back; the band joins the new server, kit still loaded, wired as before
    say("stopnow")
    gtr.c.deactivate(); gtr.c.close(); ear.c.deactivate(); ear.c.close()
    jackd.terminate(); jackd.wait(5)
    time.sleep(1.0)
    jackd = subprocess.Popen(["jackd", "-n", server, "-d", "dummy", "-r", "48000", "-p", "256", "-C", "2", "-P", "2"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(4.0)
    check("after JACK restarts, the band is still there", jam.poll() is None)
    ear = Ear()
    t0 = time.time()
    while time.time() - t0 < 6:
        try:
            ear.c.connect("pso-jam:out_l", ear.i[0]); break
        except Exception:  # noqa: BLE001
            time.sleep(0.3)
    conns = [p.name for p in ear.c.get_all_connections("system:playback_1")]
    say("follow 0 0 0 0"); say("countin 0"); say("start")
    y = ear.listen(2.5)
    check("... joined the new server, wired to the outputs, and plays", "pso-jam:out_l" in conns and db(rms(y)) > -30,
          "%s, %.1f dB" % (conns, db(rms(y))))
    # it also listens to the looper (a loop playing on its own keeps the song going)
    lp = jack.Client("pso-looper", servername=server)
    lp.outports.register("out_l"); lp.activate()
    time.sleep(0.8)
    check("it listens to the looper too", "pso-jam:in" in [p.name for p in lp.get_all_connections("pso-looper:out_l")])
    lp.deactivate(); lp.close()
    jam.stdin.close(); jam.wait(5)
    check("it quits when the agent goes", jam.returncode == 0)
finally:
    try:
        jam.kill()
    except Exception:  # noqa: BLE001
        pass
    try:
        jackd.terminate(); jackd.wait(5)
    except Exception:  # noqa: BLE001
        pass
print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
