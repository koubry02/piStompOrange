#!/usr/bin/env python3
"""The shared beat (beatclock.h) in a real JACK server: with the metronome on, the looper waits for its one, records the
number of bars set to the sample and stops by itself; the band comes in on the metronome's one and stays with it.
Needs jackd and the JACK-Client module. Run: python3 scripts/looper-test/test_clock.py <kits>"""
import json, os, shutil, struct, subprocess, sys, tempfile, threading, time  # noqa: E401
if not shutil.which("jackd"):
    print("SKIPPED (no jackd)"); sys.exit(0)
L = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../userpatches/overlay/rootfs/usr/lib/pso")
tmp, name, fails = tempfile.mkdtemp(), "pso-clk-%d" % os.getpid(), 0
env = dict(os.environ, JACK_DEFAULT_SERVER=name, JACK_NO_AUDIO_RESERVATION="1", PSO_CLOCK=os.path.join(tmp, "clock"))
for out, src in (("click", "pso-click.c"), ("looper", "looper/pso-looper.c"), ("jam", "jam/pso-jam.c")):
    subprocess.run(["gcc", "-O2", "-o", os.path.join(tmp, out), os.path.join(L, src), "-ljack", "-lm", "-lpthread"], check=True)


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + " (%s)" % (detail,)); fails += not ok


def start(*a):
    p = subprocess.Popen(a, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env, bufsize=1)
    p.lines = []
    threading.Thread(target=lambda: [p.lines.append(x) for x in p.stdout], daemon=True).start()
    return p


def slot(k):
    """one (frames), period (frames) of a slot: 0 loop, 1 band, 2 click"""
    d = open(env["PSO_CLOCK"], "rb").read()
    n = len(d) // 3
    _, one, per = struct.unpack_from("<IId", d, k * n)
    return one, per


jackd = subprocess.Popen(["jackd", "-n", name, "-d", "dummy", "-r", "48000", "-p", "128"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.5)
ps = []
try:
    click = start(os.path.join(tmp, "click")); ps.append(click)
    click.stdin.write("bpm 120\nbeats 4\n"); time.sleep(1)
    lp = start(os.path.join(tmp, "looper"), "20"); ps.append(lp); time.sleep(1)
    lp.stdin.write("bars 1\nrecord 0\n"); time.sleep(4.5)
    t = json.loads(lp.lines[-1])
    check("the looper hears the metronome, records one bar from its one and stops by itself",
          t["clock"] == "click" and t["tracks"][0]["state"] == "playing" and t["tracks"][0]["length"] == 2.0, t["tracks"][0])
    lp.stdin.write("clearall\n"); time.sleep(0.3)
    if len(sys.argv) > 1:
        jam = start(os.path.join(tmp, "jam"), L + "/jam/kits.txt", sys.argv[1], L + "/jam/styles.txt"); ps.append(jam); time.sleep(4)
        jam.stdin.write("follow 0 0 0 0\ncountin 1\nstart\n"); time.sleep(4)
        for _ in range(3):
            (a, p), (b, q) = slot(2), slot(1)
            off = (b - a) % 96000
            off = min(off, 96000 - off)
            check("the band is on the metronome's one", p == q == 24000 and off <= 3, "%d samples off, %.0f %.0f" % (off, p, q)); time.sleep(0.7)
finally:
    for p in ps:
        p.stdin.close()
    time.sleep(0.3); jackd.kill()
print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
