#!/usr/bin/env python3
"""jam_ctl.py (the agent's side of Jam) with a stand-in for pso-jam: it starts on first use and gets the settings,
one footswitch starts, waits for the player, ends and stops at the right times, the tempo goes the right way between
the band and the board (the board's tempo drives the band; a band following the player sets the board's), a style
brings its tempo, kit and bass, settings survive a restart, it starts again when it died, and with no drum kits it
says so. Run: python3 scripts/jam-test/test_ctl.py"""
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso"))
import jam_ctl  # noqa: E402

root = tempfile.mkdtemp()
said = os.path.join(root, "said.txt")
fake = os.path.join(root, "pso-jam")
os.makedirs(os.path.join(root, "drums"))
open(fake, "w").write("""#!/usr/bin/env python3
import sys, json
log = open(%r, "a")
st = {"state": "stopped", "part": "verse", "bar": 0, "beat": 1, "bpm": 100.0, "chord": "", "key": "", "intensity": 0.5,
      "soloing": 0, "cycle": 0, "style": 0, "kit": 0, "bass": 0, "locked": 0, "heard": 0}
print(json.dumps({"styles": [{"name": "Rock", "bpm": 112, "kit": 0, "bass": 0, "beats": 4, "fills": 4},
                             {"name": "Funk", "bpm": 100, "kit": 0, "bass": 2, "beats": 4, "fills": 3}],
                  "kits": ["Studio Rock", "808"], "basses": ["Fingered", "Picked", "Slap", "Upright", "Synth"]}), flush=True)
follow = 0
for line in sys.stdin:
    log.write(line); log.flush()
    w = line.split()
    if w[0] == "start": st["state"] = "playing"
    if w[0] == "arm": st["state"] = "waiting"
    if w[0] in ("stop", "stopnow"): st["state"] = "stopped"
    if w[0] == "bpm": st["bpm"] = float(w[1])
    if w[0] == "style": st["style"] = int(w[1])
    if w[0] == "follow": follow = int(w[1])
    if w[0] == "heard":                       # the test: the player is heard at this tempo
        st.update(state="playing", locked=1, bpm=float(w[1]))
    if w[0] == "die": sys.exit(3)
    print(json.dumps(st), flush=True)
""" % said)
os.chmod(fake, 0o755)
fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


class FakeBoard:
    bpm = 120.0
    sets = []

    def set_tempo(self, b):
        self.bpm = b
        self.sets.append(b)


board = FakeBoard()
orig = jam_ctl.subprocess.Popen
jam_ctl.subprocess.Popen = lambda args, **k: orig(args[3:] if args[0] == "taskset" else args, **k)
lines = lambda: open(said).read().splitlines() if os.path.exists(said) else []
mk = lambda drums=os.path.join(root, "drums"): jam_ctl.Jam(board=lambda: board, log=lambda m: None, path=os.path.join(root, "jam.json"),
                                                            binary=fake, jam_dir=root, drums=drums)
jm = mk()
r = jm.read()
check("before first use it isn't running, and says stopped", not r["running"] and r["state"] == "stopped")
r = jm.action("startstop")
time.sleep(0.3)
r = jm.read()
check("one switch: it starts the band (at the board's tempo)", r["state"] == "playing" and "start" in lines() and any(l.startswith("bpm 120") for l in lines()))
check("it got the settings first", any(l.startswith("follow ") for l in lines()) and any(l.startswith("levels ") for l in lines()))
check("it knows the styles, kits and basses", len(r["styles"]) == 2 and r["kits"] == ["Studio Rock", "808"] and len(r["basses"]) == 5)
jm.action("startstop")
time.sleep(0.2)
check("the same switch again: the band ends (at the end of the bar)", lines()[-1] == "stop")
board.bpm = 90.0
time.sleep(0.6)
check("the board's tempo drives the band", any(l.startswith("bpm 90") for l in lines()))
jm.set({"style": 1})
time.sleep(0.2)
check("a style brings its tempo to the board", board.bpm == 100.0)
check("... and its own kit and bass (the picks cleared)", jm.cfg["kit"] == -1 and jm.cfg["bass"] == -1 and "style 1" in lines())
jm.set({"kit": 1})
time.sleep(0.2)
check("a kit picked stays picked", jm.cfg["kit"] == 1 and "kit 1" in lines())
# following the player
jm.set({"follow_tempo": True})
jm.action("startstop")
time.sleep(0.2)
check("following you, the switch makes it wait for you", jm.read()["state"] == "waiting" and lines()[-1] == "arm")
jm.action("startstop")
time.sleep(0.2)
check("... and while it waits, the switch stops it at once", lines()[-1] == "stopnow")
board.sets.clear()
jm._say("heard 87.0")
time.sleep(3.0)
check("the band at the player's tempo sets the board's (delays and the looper follow)", board.bpm == 87.0 and board.sets[-1:] == [87.0])
n = len(board.sets)
time.sleep(1.5)
check("... once, not again and again", len(board.sets) == n)
check("... and the board's tempo isn't sent back to the band", not any(l.startswith("bpm 87") for l in lines()))
jm.set({"drums": 9, "bass_level": -1})
check("levels stay in range", jm.cfg["drums"] == 1.5 and jm.cfg["bass_level"] == 0.0)
# it died (a crash, or the audio restart left it behind): the next press starts it again
jm._say("die")
time.sleep(0.4)
check("it died: shown as not running", not jm.read()["running"])
jm.action("start")
time.sleep(0.3)
check("the next press starts it again, with the settings", jm.read()["running"] and jm.read()["state"] == "playing")
jm.proc.stdin.close()
# settings survive
jm2 = mk()
check("settings come back after a restart", jm2.cfg["style"] == 1 and jm2.cfg["kit"] == 1 and jm2.cfg["follow_tempo"] is True)
try:
    jm2.action("dance")
    check("an unknown command is refused", False)
except ValueError:
    check("an unknown command is refused", True)
jm3 = mk(drums=os.path.join(root, "nope"))
try:
    jm3.action("start")
    check("no drum kits: it says so", False)
except RuntimeError as e:
    check("no drum kits: it says so", "drum kits" in str(e), str(e))
check("... and the app is told", jm3.read()["available"] is False)
print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
