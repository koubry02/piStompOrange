#!/usr/bin/env python3
"""Tone match's recorder against a real JACK server, started the way the pedal does: the server runs for every user
(JACK_PROMISCUOUS_SERVER) and the agent has no JACK settings of its own. v0.2.97 and before never got past "the audio
isn't running" there. A stand-in for the Bluetooth player plays a song, another the guitar's input.
Needs jackd and the JACK-Client module; skips without. Run: python3 scripts/tonematch-test/test_jack.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PSO = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso")
sys.path.insert(0, PSO)
import tonematch_ctl  # noqa: E402
try:
    import numpy as np
    if not shutil.which("jackd"):
        raise ImportError("jackd")
except ImportError as e:
    print("SKIPPED (no %s)" % e); sys.exit(0)

PLAYER = """
import jack, numpy as np, time
c = jack.Client("pso-bt.P.1.0"); o = [c.outports.register("out_%d" % i) for i in (0, 1)]; n = [0]
@c.set_process_callback
def p(f):
    t = (np.arange(f) + n[0]) / 48000.0; n[0] += f
    for i, x in enumerate(o): x.get_array()[:] = 0.3 * np.sin(2 * np.pi * (330 + 110 * i) * t)
c.activate(); time.sleep(60)
"""
tmp, fails = tempfile.mkdtemp(), 0
binary = os.path.join(tmp, "pso-tonematch")
subprocess.run(["gcc", "-O2", "-o", binary, os.path.join(PSO, "tonematch/pso-tonematch.c"), "-ljack", "-lm", "-lpthread"], check=True)


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else "")); fails += not ok


for k in list(os.environ):
    if k.startswith("JACK_"):
        del os.environ[k]
code, line, _ = tonematch_ctl.ToneMatch._run([binary, "rec", "me", "1", os.path.join(tmp, "a.wav")], 20)
check("no JACK: it says so", "isn't running" in line, line)
penv = dict(os.environ, JACK_PROMISCUOUS_SERVER="jack", JACK_NO_AUDIO_RESERVATION="1")
jackd = subprocess.Popen(["jackd", "-d", "dummy", "-r", "48000", "-p", "256"], env=penv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(2)
song = subprocess.Popen([sys.executable, "-c", PLAYER], env=penv, stderr=subprocess.DEVNULL)
time.sleep(1.5)
try:
    if jackd.poll() is not None or song.poll() is not None:
        print("SKIPPED (JACK didn't start here)"); sys.exit(0)
    wav, dry = os.path.join(tmp, "song.wav"), os.path.join(tmp, "dry.wav")
    code, line, err = tonematch_ctl.ToneMatch._run([binary, "rec", "along", "2.0", wav, dry], 30)
    check("the pedal's JACK seen from the agent, the song recorded", code == 0 and "error" not in json.loads(line or "{}") and
          os.path.exists(wav) and os.path.exists(dry), line or err)
    raw = np.frombuffer(open(wav, "rb").read()[-200000:], np.uint8) if os.path.exists(wav) else np.zeros(1)
    check("... with sound in it", raw.std() > 1)
finally:
    song.kill(); jackd.terminate()
print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
