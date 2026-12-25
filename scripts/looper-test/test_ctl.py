#!/usr/bin/env python3
"""looper_ctl.py (the agent's side of the looper) with a stand-in for pso-looper: commands and settings reach it, a
fresh loop's tempo becomes the board's only when it should, the board tempo is followed with sync on, loops are
saved, listed, loaded and deleted. Run: python3 scripts/looper-test/test_ctl.py"""
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso"))
import looper_ctl  # noqa: E402

root = tempfile.mkdtemp()
said = os.path.join(root, "said.txt")
fake = os.path.join(root, "pso-looper")
open(fake, "w").write("""#!/usr/bin/env python3
import sys, json, os
log = open(%r, "a")
tempo = 0.0
for line in sys.stdin:
    log.write(line); log.flush()
    w = line.split()
    if w[0] == "record" and os.path.exists(%r):
        tempo = 97.5
    if w[0] in ("save", "load"):
        f = line.split(None, 2)[2].strip()
    if w[0] == "save":
        open(f, "wb").write(b"RIFF....WAVE"); print(json.dumps({"saved": True, "file": f}), flush=True)
    if w[0] == "load":
        print(json.dumps({"loaded": True, "file": f}), flush=True)
    print(json.dumps({"tracks": [{"state": "playing", "length": 2.0, "position": 0.5, "layers": 1, "undo": 0,
          "redo": 0, "reverse": 0, "half": 0, "level": 1.0}] * 3, "memory": 0.1, "seconds": 120,
          "found_tempo": tempo}), flush=True)
""" % (said, os.path.join(root, "give-tempo")))
os.chmod(fake, 0o755)
fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


class FakeBoard:
    bpm = 120.0
    def set_tempo(self, b):
        self.bpm = b


board = FakeBoard()
looper_ctl.subprocess_taskset = None
# no taskset in tests: run the stand-in directly
orig = looper_ctl.subprocess.Popen
looper_ctl.subprocess.Popen = lambda args, **k: orig(args[3:] if args[0] == "taskset" else args, **k)
lp = looper_ctl.Looper(board=lambda: board, log=lambda m: None, loops=os.path.join(root, "loops"),
                       path=os.path.join(root, "looper.json"), binary=fake)
r = lp.read()
check("before first use it isn't running, and says how much it can hold", not r["running"] and r["seconds"] >= 60)
lp.action("button", 1)
time.sleep(0.5)
lines = open(said).read().splitlines()
check("first use starts it with the settings, then the command", "button 1" in lines and any(l.startswith("autorec") for l in lines))
check("with sync on, it gets the board tempo", "bpm 120.000" in lines, str(lines[-3:]))
lp.set({"sync": False, "autorec": True, "decay": 0.8, "level": 0.5, "track": 2})
time.sleep(0.5)
lines = open(said).read().splitlines()
check("settings reach it", "autorec 1" in lines and "decay 0.800" in lines and "level 2 0.500" in lines and "bpm 0.000" in lines)
check("settings are kept", json.load(open(os.path.join(root, "looper.json")))["autorec"] is True)
open(os.path.join(root, "give-tempo"), "w").close()
lp.action("record", 0)
time.sleep(0.5)
check("sync off: a fresh loop's tempo becomes the board's", board.bpm == 97.5, str(board.bpm))
board.bpm = 120.0
lp.action("play", 0)
time.sleep(0.4)
check("... only once for that loop", board.bpm == 120.0)
r = lp.save("My riff!", -1)
check("save: a WAV in the loops folder", r["name"] == "My riff" and os.path.isfile(os.path.join(root, "loops", "My riff.wav")))
check("listed", [x["name"] for x in lp.read()["loops"]] == ["My riff"])
check("loaded into a track", lp.load("My riff", 1)["running"])
check("the file can be fetched", lp.file("My riff").endswith("My riff.wav") and lp.file("nope") is None)
lp.delete("My riff")
check("deleted", lp.read()["loops"] == [])
try:
    lp.action("explode")
    check("an unknown command is refused", False)
except ValueError:
    check("an unknown command is refused", True)
lp.proc.stdin.close()
print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
