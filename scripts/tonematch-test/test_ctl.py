#!/usr/bin/env python3
"""tonematch_ctl.py (the agent's side of tone match) with stand-ins for pso-tonematch, pso-demucs and the board:
listening finds the guitars (with the guitar stem when the model is there, from the mix when it isn't or when it
fails), the phone not playing is said plainly, trying a preset loads it, tuning puts one Tone match EQ before the Out
block with the match, the amount scales it, tuning again reuses the block, the EQ comes out, one job at a time.
Run: python3 scripts/tonematch-test/test_ctl.py"""
import json
import os
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso"))
import tonematch_ctl  # noqa: E402

root = tempfile.mkdtemp()
calls = []
mode = {"bt": True, "demucs_ok": True, "slow": 0.0}


def run(args, timeout, nice=False):
    calls.append((args, nice))
    time.sleep(mode["slow"])
    a = args
    if a[1] == "rec":
        if a[2] == "song" and not mode["bt"]:
            return 1, json.dumps({"error": "nothing is playing over Bluetooth"}), ""
        open(a[4], "wb").write(b"RIFF")
        return 0, json.dumps({"ok": 1, "seconds": float(a[3])}), ""
    if a[0].endswith("pso-demucs"):
        if not mode["demucs_ok"]:
            return 1, "", "out of memory"
        open(os.path.join(a[3], "target_4_guitar.wav"), "wb").write(b"RIFF")
        return 0, "", ""
    if a[1] == "analyze":
        stem = len(a) > 4
        return 0, json.dumps({"stem": stem, "parts": [
            {"where": "both sides", "where_id": 2, "from": 0, "to": 12, "share": 1, "sounds": "high gain",
             "presets": [{"name": "Modern Metal", "match": 81, "sounds": "high gain"}, {"name": "Not On Pedal", "match": 70, "sounds": ""},
                         {"name": "Rock Rhythm", "match": 66, "sounds": "crunch"}]},
            {"where": "middle", "where_id": 1, "from": 3, "to": 12, "share": 0.5, "sounds": "crunch, echo about 380 ms",
             "presets": [{"name": "Lead Delay", "match": 77, "sounds": "crunch, echo"}]}]}), ""
    if a[1] == "eq":
        return 0, json.dumps({"eq": [0, 1, 2, -3, 4, 6, -2, -6, 3, 0], "gain": "more", "echo": "same", "distance": 4.2}), ""
    return 1, "", "?"


class FakeBoard:
    def __init__(self):
        self.lock = threading.Lock()
        self.plugins = {"/graph/amp": {}, "/graph/pso_out_1": {}}
        self.params, self.added, self.removed = {}, [], []

    def add_before(self, uri, before, role=None):
        inst = "/graph/" + role
        self.plugins[inst] = {}
        self.added.append((uri, before, inst))
        return inst

    def set_param(self, inst, sym, v):
        self.params[(inst, sym)] = v

    def remove(self, inst):
        self.plugins.pop(inst, None)
        self.removed.append(inst)


board = FakeBoard()
loaded = []
presets = [{"i": 0, "title": "Clean Sparkle"}, {"i": 6, "title": "Modern Metal", "tags": ["High gain", "Metal"]}, {"i": 7, "title": "Lead Delay"},
           {"i": 5, "title": "Rock Rhythm"}]
demucs = os.path.join(root, "pso-demucs"); open(demucs, "w").close()
model = os.path.join(root, "model.bin"); open(model, "w").close()
saved, tagged = [], []


def save(title):
    saved.append(title)
    presets.append({"i": len(presets) + 10, "title": title})


tm = tonematch_ctl.ToneMatch(board=lambda: board, presets=lambda: presets, load=lambda i: loaded.append(i) or True,
                             save=save, tag=lambda t, tags: tagged.append((t, tags)),
                             log=lambda m: None, run=run, dir=os.path.join(root, "tm"), binary="/x/pso-tonematch",
                             demucs=demucs, model=model, prints="/x/prints.txt")
fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


def wait(states, t=5):
    end = time.time() + t
    while time.time() < end and tm.read()["state"] not in states:
        time.sleep(0.02)
    return tm.read()


r = tm.read()
check("at first: idle, and it knows the model is there", r["state"] == "idle" and r["separation"] is True)
tm.listen(12)
r = wait(("ready", "error"))
check("listening: the guitars found, from the guitar stem", r["state"] == "ready" and r["result"]["stem"] is True and len(r["result"]["parts"]) == 2)
check("the separation ran at low priority (niced, on two cores)", any(c[0][0].endswith("pso-demucs") and c[1] for c in calls))
check("presets that aren't on the pedal are left out", [q["name"] for q in r["result"]["parts"][0]["presets"]] == ["Modern Metal", "Rock Rhythm"])
mode["demucs_ok"] = False
calls.clear()
tm.listen(12)
r = wait(("ready", "error"))
check("the separation failing: it still answers, from the mix", r["state"] == "ready" and r["result"]["stem"] is False)
mode["demucs_ok"] = True
mode["bt"] = False
tm.listen(12)
r = wait(("ready", "error"))
check("nothing playing over Bluetooth: said plainly", r["state"] == "error" and "Bluetooth" in r["error"], r["error"])
mode["bt"] = True
tm.listen(5)
r = wait(("ready", "error"))
check("too short a listen is made 6 s", any(c[0][1] == "rec" and c[0][3] == "6.0" for c in calls))
r = tm.try_preset(0, "Modern Metal")
check("trying a preset loads it", loaded[-1:] == [6] and r["loaded"])
try:
    tm.try_preset(0, "Not On Pedal")
    check("a preset that isn't there is refused", False)
except ValueError:
    check("a preset that isn't there is refused", True)
tm.tune_to(0, 10)
r = wait(("tuned", "error"))
check("tuning: a Tone match EQ before the Out block", r["state"] == "tuned" and board.added == [(tonematch_ctl.EQ_URI, "/graph/pso_out_1", "/graph/Tone_match_EQ")])
check("... set to the match", board.params[("/graph/Tone_match_EQ", "band1khz")] == 6 and board.params[("/graph/Tone_match_EQ", "band4khz")] == -6)
check("... and it says the song has more gain", r["tune"]["gain"] == "more")
tm.set_amount(50)
check("the amount scales the EQ", board.params[("/graph/Tone_match_EQ", "band1khz")] == 3.0 and tm.read()["tune"]["amount"] == 50)
tm.tune_to(1, 10)
r = wait(("tuned", "error"))
check("tuning again (another part) reuses the block", len(board.added) == 1 and r["part"] == 1)
r = tm.save("")
check("saved as a new preset, named after the preset tried", saved[-1] == "Modern Metal match" and r["saved"] == "Modern Metal match")
check("... tagged Tone match, with the tried preset's tags", tagged[-1] == ("Modern Metal match", ["Tone match", "High gain", "Metal"]))
tm.save("")
check("saving again never overwrites: a new name", saved[-1] == "Modern Metal match 2")
tm.save("  Master   of Puppets riff  ")
check("the song's name, tidied, when given", saved[-1] == "Master of Puppets riff")
mode["slow"] = 0.3
tm.listen(12)
time.sleep(0.05)
try:
    tm.listen(12)
    check("one job at a time", False)
except RuntimeError:
    check("one job at a time", True)
wait(("ready", "error"))
mode["slow"] = 0
tm.remove_eq()
check("the EQ comes out", board.removed == ["/graph/Tone_match_EQ"] and "/graph/Tone_match_EQ" not in board.plugins)
tm.reset()
check("reset: back to idle", tm.read()["state"] == "idle" and tm.read()["result"] is None)
os.remove(model)
check("without the model: it says so (and listens from the mix)", tm.read()["separation"] is False)
print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
