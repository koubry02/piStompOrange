#!/usr/bin/env python3
"""tonematch_ctl.py (tone match, the agent's side) with stand-ins for pso-tonematch, pso-demucs, the builder and the
board:
  - listening records the song and the player together, stops the audio engine for the build and starts it again
    (also when something fails), finds the guitars (main first), builds a chain for each (the famous player's rig
    when the artist is known); without the model it works from the mix; not playing along uses the reference guitar;
  - several guitars: each one offered, the player chooses; using one writes a new preset named after the song, never
    over another, tags it and loads it;
  - the phone not playing is said plainly; fine-tuning puts one Tone match EQ before the Out block, the amount
    scales it; saving, resetting, one job at a time.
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
import tonebuild as TB  # noqa: E402

root = tempfile.mkdtemp()
calls, events = [], []
mode = {"bt": True, "demucs_ok": True, "slow": 0.0, "played": True, "parts": 2, "build_fail": False}


def run(args, timeout, nice=False):
    calls.append((args, nice))
    time.sleep(mode["slow"])
    a = args
    if a[1] == "rec" and a[2] == "along":
        if not mode["bt"]:
            return 1, json.dumps({"error": "nothing is playing over Bluetooth"}), ""
        open(a[4], "wb").write(b"RIFF"); open(a[5], "wb").write(b"RIFF")
        return 0, json.dumps({"ok": 1, "seconds": float(a[3]), "dry_peak": 0.3 if mode["played"] else 0.0}), ""
    if a[1] == "rec":
        open(a[4], "wb").write(b"RIFF")
        return 0, json.dumps({"ok": 1}), ""
    if a[0].endswith("pso-demucs"):
        events.append("separate")
        if not mode["demucs_ok"]:
            return 1, "", "out of memory"
        open(os.path.join(a[3], "target_4_guitar.wav"), "wb").write(b"RIFF")
        return 0, "", ""
    if a[1] == "residual":
        open(a[4], "wb").write(b"RIFF")
        return 0, json.dumps({"ok": 1}), ""
    if a[1] == "analyze":
        parts = [{"where": "both sides", "where_id": 2, "from": 0, "to": 10, "share": 0.9, "level": 20, "sounds": "high gain",
                  "presets": [{"name": "Modern Metal", "match": 81, "sounds": "high gain"}, {"name": "Not On Pedal", "match": 70, "sounds": ""}]},
                 {"where": "middle", "where_id": 1, "from": 4, "to": 10, "share": 0.4, "level": 24, "sounds": "crunch, echo about 380 ms",
                  "presets": [{"name": "Lead Delay", "match": 77, "sounds": "crunch, echo"}]}]
        return 0, json.dumps({"stem": len(a) > 4, "parts": parts[:mode["parts"]]}), ""
    if a[1] in ("target", "cut"):
        return 0, json.dumps({"ok": 1}), ""
    if a[1] == "eq":
        return 0, json.dumps({"eq": [0, 1, 2, -3, 4, 6, -2, -6, 3, 0], "gain": "more", "echo": "same", "distance": 4.2}), ""
    return 1, "", "?"


built = []


def builder(source, part, dry, rig):
    built.append((source, part["where"], dry, rig and rig["name"]))
    if mode["build_fail"]:
        raise RuntimeError("no amps")
    chain = [TB.PG.B("amp", "plexi", VOLUME=0.6), TB.PG.B("cab", "irloader", Gain=0, file=TB.PG.IR_FILE)]
    return {"chain": chain, "level": -2.0, "distance": 2.5, "sounds": "GxPlexi, 2x12 cab", "match": 88, "seconds": 9.0}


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
loaded, saved, tagged = [], [], []
presets = [{"i": 0, "title": "Clean Sparkle"}, {"i": 6, "title": "Modern Metal", "tags": ["High gain", "Metal"]},
           {"i": 7, "title": "Lead Delay"}, {"i": 8, "title": "Pink Floyd - Comfortably Numb main"}]
pb = os.path.join(root, "pedalboards"); os.makedirs(pb)


def refresh():
    for d in os.listdir(pb):
        t = d.replace(".pedalboard", "").replace("_", " ")
        if not any(p.get("bundle") == d for p in presets):
            presets.append({"i": 100 + len(presets), "title": t, "bundle": d})


def save(title):
    saved.append(title)
    presets.append({"i": 200 + len(presets), "title": title})


track = {"artist": "Pink Floyd", "title": "Comfortably Numb"}
trials = []
demucs = os.path.join(root, "pso-demucs"); open(demucs, "w").close()
model = os.path.join(root, "model.bin"); open(model, "w").close()
tm = tonematch_ctl.ToneMatch(board=lambda: board, presets=lambda: presets, load=lambda i: loaded.append(i) or True, log=lambda m: None,
                             run=run, save=save, tag=lambda t, tags: tagged.append((t, tags)),
                             audio_off=lambda: events.append("off"), audio_on=lambda: events.append("on"),
                             now_playing=lambda: track, write_dir=pb, refresh=refresh, dir=os.path.join(root, "tm"),
                             binary="/x/pso-tonematch", demucs=demucs, model=model, prints="/x/p.txt", tonemap="/x/map.txt",
                             reference="/x/ref.wav", builder=builder, load_bundle=lambda p: trials.append(p) or True)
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
check("at first: idle, it knows the model is there", r["state"] == "idle" and r["separation"] is True)
tm.listen(10)
r = wait(("ready", "error"))
check("listening: song and guitar recorded together", any(c[0][1:3] == ["rec", "along"] for c in calls))
check("the audio engine stops for the build and starts again after", events[:1] == ["off"] and events[-1] == "on" and "separate" in events
      and events.index("off") < events.index("separate") < events.index("on"), str(events))
check("two guitars found, the main one first", r["state"] == "ready" and [p["where"] for p in r["result"]["parts"]] == ["both sides", "middle"])
check("each one built (from the guitars the model found, the player's take, Gilmour's rig)", len(built) == 2 and built[0][0].endswith("guitars.wav")
      and built[0][2] and built[0][3] == "David Gilmour", str(built[:1]))
check("the parts are named for the player to choose", r["result"]["parts"][0]["name"].startswith("main") and r["result"]["parts"][1]["name"] == "middle guitar")
check("the song and the player are known", r["result"]["track"]["title"] == "Comfortably Numb" and r["result"]["rig"]["name"] == "David Gilmour")
check("presets not on the pedal are left out of the suggestions", [q["name"] for q in r["result"]["parts"][0]["presets"]] == ["Modern Metal"])
# building again from the same recording (a capture was added): no new recording, no separating, the guitars kept
for f in ("song.wav", "stems/guitars.wav"):
    os.makedirs(os.path.dirname(os.path.join(tm.cur, f)), exist_ok=True)
    open(os.path.join(tm.cur, f), "a").close()
check("it offers to build again", r.get("again") is True)
n_rec, n_built = sum(c[0][1:3] == ["rec", "along"] for c in calls), len(built)
del events[:]
tm.rebuild()
r = wait(("ready", "error"))
check("build again: ready, without listening or separating again", r["state"] == "ready" and n_rec == sum(c[0][1:3] == ["rec", "along"] for c in calls)
      and "separate" not in events and events[:1] == ["off"] and events[-1] == "on", str(events))
check("... from the guitars picked out last time, the same player", len(built) == n_built + 2 and built[-1][0].endswith("guitars.wav")
      and built[-1][3] == "David Gilmour", str(built[-1:]))
r = tm.use(1)
check("choosing the second guitar: a new preset, named after the song", r["saved"] == "Pink Floyd - Comfortably Numb 2"
      and os.path.isdir(os.path.join(pb, "Pink_Floyd___Comfortably_Numb_2.pedalboard")), r.get("saved"))
check("... loaded, tagged Tone match and the player", loaded[-1:] and tagged[-1] == ("Pink Floyd - Comfortably Numb 2", ["Tone match", "David Gilmour"]))
r = tm.use(0)
check("choosing the main one: its own preset, never over one that exists", r["saved"] == "Pink Floyd - Comfortably Numb main 2", r.get("saved"))
r = tm.use(0, "  My  Numb ")
check("a name given is used, tidied", r["saved"] == "My Numb")
# without the model, not playing along, one guitar
mode.update(played=False, parts=1)
os.remove(model)
built.clear(); events.clear()
tm.listen(10)
r = wait(("ready", "error"))
check("without the model: from the mix", r["state"] == "ready" and r["result"]["stem"] is False and "separate" not in events)
check("not playing along: the reference guitar stands in", built and built[0][2] is None and r["result"]["played"] is False)
check("one guitar: called the guitar", r["result"]["parts"][0]["name"] == "the guitar")
open(model, "w").close()
mode.update(played=True, parts=2, demucs_ok=False)
tm.listen(10)
r = wait(("ready", "error"))
check("the separation failing: it still builds, from the mix", r["state"] == "ready" and r["result"]["stem"] is False)
mode.update(demucs_ok=True, build_fail=True)
events.clear()
tm.listen(10)
r = wait(("ready", "error"))
check("nothing could be built: said plainly, and the audio comes back", r["state"] == "error" and "build" in r["error"] and events[-1] == "on", r["error"])
mode.update(build_fail=False, bt=False)
events.clear()
tm.listen(10)
r = wait(("ready", "error"))
check("nothing playing over Bluetooth: said plainly, the audio never stopped", r["state"] == "error" and "Bluetooth" in r["error"] and "off" not in events)
mode["bt"] = True
tm.listen(3)
wait(("ready", "error"))
check("too short a listen is made 6 s", any(c[0][1:3] == ["rec", "along"] and c[0][3] == "6.0" for c in calls))
r = tm.try_preset(0, "Modern Metal")
check("trying one of the pedal's presets loads it", loaded[-1:] == [6] and r["loaded"])
tm.tune_to(0, 10)
r = wait(("tuned", "error"))
check("fine-tuning: a Tone match EQ before the Out block, set to the match", r["state"] == "tuned" and board.added[0][1] == "/graph/pso_out_1"
      and board.params[("/graph/Tone_match_EQ", "band1khz")] == 6)
tm.set_amount(50)
check("the amount scales it", board.params[("/graph/Tone_match_EQ", "band1khz")] == 3.0)
r = tm.save("")
check("saving the tuned preset: a new one, tagged", r["saved"] == "Modern Metal match" and tagged[-1][1][:3] == ["Tone match", "High gain", "Metal"])
mode["slow"] = 0.3
tm.listen(10)
time.sleep(0.05)
try:
    tm.listen(10)
    check("one job at a time", False)
except RuntimeError:
    check("one job at a time", True)
wait(("ready", "error"), 10)
mode["slow"] = 0
tm.remove_eq()
check("the EQ comes out", "/graph/Tone_match_EQ" not in board.plugins)
tm.reset()
check("reset: back to idle", tm.read()["state"] == "idle" and tm.read()["result"] is None)
check("... the listens stay kept", len(tm.read()["history"]) >= 2)

# the last listens: kept across a restart, ten of them, any opens again as it was
mode.update(played=True, parts=2)
tm.listen(10)
r = wait(("ready", "error"))
h = r["history"]
check("a listen is kept, the newest first and on show", r["state"] == "ready" and h and h[0]["current"] and h[0]["title"] == "Comfortably Numb"
      and h[0]["guitars"] == 2, str(h[:1]))
tm2 = tonematch_ctl.ToneMatch(presets=lambda: presets, log=lambda m: None, run=run, dir=os.path.join(root, "tm"),
                              binary="/x/pso-tonematch", demucs=demucs, model=model, prints="/x/p.txt", tonemap="/x/map.txt",
                              reference="/x/ref.wav", builder=builder)
r2 = tm2.read()
check("after a restart: the last listen on show, as it was (nothing to listen to again)", r2["state"] == "ready"
      and [p["where"] for p in r2["result"]["parts"]] == [p["where"] for p in r["result"]["parts"]] and r2["listen"] == r["listen"])
first = h[-1]["id"]
for _ in range(11):
    tm.listen(10)
    wait(("ready", "error"))
    time.sleep(0.01)
h = tm.read()["history"]
check("only the last ten are kept", len(h) == 10 and first not in [x["id"] for x in h] and
      len(os.listdir(os.path.join(root, "tm", "listens"))) == 10, "%d kept, %s" % (len(h), [(d, os.listdir(os.path.join(root, "tm", "listens", d))) for d in sorted(os.listdir(os.path.join(root, "tm", "listens")))]))
older = h[4]["id"]
mode.update(parts=1)
r = tm.open(older)
check("an older one opens again: its guitars, Build again offered on its own recording", r["state"] == "ready" and r["listen"] == older
      and len(r["result"]["parts"]) == 2 and [x["current"] for x in r["history"]].index(True) == 4)
try:
    tm.open("19990101-000000")
    check("one that isn't kept: said plainly", False)
except ValueError:
    check("one that isn't kept: said plainly", True)
# trying a built tone without saving it
n_saved = len(saved)
r = tm.try_built(1)
check("Try it: the built tone plays, as a preset outside the list", r["loaded"] and trials and trials[-1].startswith(tm.trial_dir())
      and os.path.isdir(trials[-1]) and r["tried"].endswith("(trying)") and r["trying"] == 1, str(trials[-1:]))
check("... nothing saved, nothing added to the presets", len(saved) == n_saved and not any("trying" in d for d in os.listdir(pb)))
r = tm.try_built(0)
check("... trying another replaces it (one trial folder)", len(os.listdir(tm.trial_dir())) == 1 and r["trying"] == 0)
r = tm.use(0)
check("... Use this saves it for real and the trial is over", r["saved"].startswith("Pink Floyd - Comfortably Numb") and r["trying"] is None)
# a listen that came to nothing isn't kept
n = len(os.listdir(os.path.join(root, "tm", "listens")))
mode["parts"] = 0
tm.listen(10)
r = wait(("ready", "error"))
check("a listen that built nothing: not kept, the others still there", r["state"] == "error"
      and len(os.listdir(os.path.join(root, "tm", "listens"))) == n, str(r["error"]))
print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
