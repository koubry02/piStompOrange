#!/usr/bin/env python3
"""The agent's preset library without a pedal: tags, setlists (and stepping through one), zip export and
   import (mod-ui's installer faked), Wi-Fi scan parsing.
   python3 scripts/preset-test/test_presets.py
"""
import io
import json
import os
import sys
import tempfile
import types
import zipfile

sys.modules.setdefault("websocket", types.ModuleType("websocket"))   # board.py needs it only on the pedal
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../userpatches/overlay/rootfs/usr/lib/pso"))
import agent  # noqa: E402

REAL_LOAD = agent.load_preset

fails = 0


def check(what, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += 0 if ok else 1


root = tempfile.mkdtemp()
A, B, C = (os.path.join(root, n + ".pedalboard") for n in "ABC")
for b in (A, B, C):
    os.makedirs(b)
    open(os.path.join(b, "manifest.ttl"), "w").write("# board\n")
open(os.path.join(A, "snapshots.json"), "w").write("{}")
agent.META = os.path.join(root, "pso-presets.json")
agent.STATE["presets"] = [{"i": i, "title": os.path.basename(b)[0], "bundle": b} for i, b in enumerate((A, B, C))]
real_refresh = agent.refresh_presets
agent.refresh_presets = lambda: None

agent.preset_meta_action("/api/preset/tags", {"bundle": A, "tags": ["Crunch", "crunch", "Lead!", ""]})
check("tags are cleaned and de-duplicated", agent.read_meta()["tags"] == {"A.pedalboard": ["Crunch", "Lead"]})
agent.preset_meta_action("/api/setlist/save", {"name": "Gig", "bundles": [C, A]})
agent.preset_meta_action("/api/setlist/use", {"name": "Gig"})
listing = agent.presets_listing()
check("listing carries tags, setlists and the one in use",
      listing["presets"][0]["tags"] == ["Crunch", "Lead"] and listing["active"] == "Gig"
      and listing["setlists"] == [{"name": "Gig", "bundles": ["C.pedalboard", "A.pedalboard"]}])

loads = []
agent.load_preset = lambda i, wait=True: loads.append(i) or True
agent.STATE["board_path"] = C
agent.step_preset(1)
agent.STATE["board_path"] = A
agent.step_preset(1)
agent.STATE["board_path"] = B          # not in the setlist: Next starts it
agent.step_preset(1)
check("next goes through the setlist in its order (C, A, C, then C from outside it)", loads == [0, 2, 2])
agent.preset_meta_action("/api/setlist/save", {"name": "Friday", "old": "Gig", "bundles": [B]})
check("renaming the setlist in use keeps it in use", agent.read_meta()["active"] == "Friday")
agent.preset_meta_action("/api/setlist/remove", {"name": "Friday"})
check("deleting it stops using it", agent.read_meta()["active"] == "" and agent.read_meta()["setlists"] == [])

data = agent.export_presets([A, B, "/etc"])
names = sorted(zipfile.ZipFile(io.BytesIO(data)).namelist())
check("export has both bundles with their scenes, and tags; nothing outside the presets",
      names == ["A.pedalboard/manifest.ttl", "A.pedalboard/snapshots.json", "B.pedalboard/manifest.ttl", "pso-presets.json"])

sent = []


class Answer:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def read(self):
        return json.dumps({"ok": True, "result": {"ok": True, "bundle": "/x/new%d.pedalboard" % len(sent)}}).encode()


def install(req, timeout=0):
    sent.append(sorted(zipfile.ZipFile(io.BytesIO(req.data)).namelist()))
    return Answer()


agent.urllib.request.urlopen = install
bad = io.BytesIO()
with zipfile.ZipFile(bad, "w") as z:
    z.writestr("../evil.pedalboard/manifest.ttl", "x")
    z.writestr("Ok.pedalboard/manifest.ttl", "x")
res = agent.import_presets(data)
check("import sends one zip per preset to mod-ui", res["added"] == 2 and sent[0] == ["A.pedalboard/manifest.ttl", "A.pedalboard/snapshots.json"])
check("imported presets keep their tags", agent.read_meta()["tags"].get("new1.pedalboard") == ["Crunch", "Lead"])
sent.clear()
agent.import_presets(bad.getvalue())
check("paths that climb out of the zip are skipped", sent == [["Ok.pedalboard/manifest.ttl"]])
try:
    agent.import_presets(b"not a zip")
    check("a file that isn't a zip is refused", False)
except ValueError:
    check("a file that isn't a zip is refused", True)

# models and cabinet files travel with the preset
uf = os.path.join(root, "user-files")
agent.USER_FILES = uf
agent.IMPORT_ZIP = os.path.join(root, ".pso-import.zip")
os.makedirs(os.path.join(uf, "NAM Models/Tone3000"))
os.makedirs(os.path.join(uf, "Speaker Cabinets IRs"))
open(os.path.join(uf, "NAM Models/Tone3000/Plexi.nam"), "w").write("plexi")
os.symlink("Plexi.nam", os.path.join(uf, "NAM Models/Tone3000/_current.nam"))
open(os.path.join(uf, "Speaker Cabinets IRs/4x12.wav"), "w").write("cab")
os.makedirs(os.path.join(B, "effect-1"))
os.symlink("../../user-files/NAM Models/Tone3000/_current.nam", os.path.join(B, "effect-1/default.nam"))
open(os.path.join(B, "B.ttl"), "w").write('<> doap:name "Bee" .\n')
open(os.path.join(B, "effect-1/effect.ttl"), "w").write(
    '<x> <ir> "%s/Speaker%%20Cabinets%%20IRs/4x12.wav" .\n' % uf.replace(" ", "%20"))
data = agent.export_presets([B])
zb = zipfile.ZipFile(io.BytesIO(data))
pm = json.loads(zb.read("pso-presets.json"))
check("export takes the model a preset points at (its real name, not _current) and the cabinet in its .ttl",
      "user-files/NAM Models/Tone3000/Plexi.nam" in zb.namelist()
      and "user-files/Speaker Cabinets IRs/4x12.wav" in zb.namelist()
      and pm["links"] == {"B.pedalboard/effect-1/default.nam": "NAM Models/Tone3000/Plexi.nam"}
      and "B.pedalboard/effect-1/default.nam" not in zb.namelist())
# the same pedal, the model changed under the same name since: the incoming one is kept beside it
open(os.path.join(uf, "NAM Models/Tone3000/Plexi.nam"), "w").write("plexi v2")
agent.STATE["presets"] = [{"i": 0, "title": "Bee", "bundle": B}]
agent.STATE["board_path"] = ""
pv = agent.import_preview(data)
check("preview: the preset's name, that it clashes, and each file new, same or different",
      pv["presets"] == [{"name": "B.pedalboard", "title": "Bee", "clash": True}]
      and {f["path"]: f["state"] for f in pv["files"]} == {"NAM Models/Tone3000/Plexi.nam": "different",
                                                         "Speaker Cabinets IRs/4x12.wav": "same"}
      and os.path.exists(agent.IMPORT_ZIP))
sent.clear()
res = agent.import_presets(None, "skip")
check("skip leaves a clashing preset alone", res["added"] == 0 and res["skipped"] == 1 and sent == [])
removed = []
agent.modui_get = lambda path, timeout=5: removed.append(path) or True
dest = os.path.join(root, "new.pedalboard")
os.makedirs(dest)


class Got(Answer):
    def read(self):
        return json.dumps({"ok": True, "result": {"ok": True, "bundle": dest}}).encode()


bodies = []


def install2(req, timeout=0):
    bodies.append(zipfile.ZipFile(io.BytesIO(req.data)))
    return Got()


agent.urllib.request.urlopen = install2
agent.preset_meta_action("/api/setlist/save", {"name": "Set", "bundles": [B]})
agent.import_presets(data, "replace")
renamed = os.path.join(uf, "NAM Models/Tone3000/Plexi (2).nam")
link = os.path.join(dest, "effect-1/default.nam")
check("replace takes the old preset out first and gives its place in setlists to the new one",
      any("pedalboard/remove" in r for r in removed)
      and agent.read_meta()["setlists"][-1]["bundles"] == ["new.pedalboard"])
check("a different model with a taken name comes in under a free name, and the preset points at it",
      open(renamed).read() == "plexi" and open(os.path.join(uf, "NAM Models/Tone3000/Plexi.nam")).read() == "plexi v2"
      and os.path.islink(link) and os.path.realpath(link) == os.path.realpath(renamed))
check("the same cabinet file is not copied again, and the .ttl still names it",
      sorted(os.listdir(os.path.join(uf, "Speaker Cabinets IRs"))) == ["4x12.wav"]
      and b"4x12.wav" in bodies[0].read("B.pedalboard/effect-1/effect.ttl"))

# most played and your own order
agent.STATE["presets"] = [{"i": 0, "title": "A", "bundle": A}, {"i": 1, "title": "C", "bundle": C}]
agent.modui_text = lambda path, timeout=5: C
agent.STATE["board_path"] = A
agent.current_board()
agent.modui_text = lambda path, timeout=5: A
agent.current_board()
agent.current_board()
agent.preset_meta_action("/api/preset/order", {"bundles": [C, A]})
lst = agent.presets_listing()
check("each start of a preset counts once; your own order is kept",
      [p["plays"] for p in lst["presets"]] == [1, 1] and lst["order"] == ["C.pedalboard", "A.pedalboard"])

out = {"nmcli": "Home\\:Net:82:WPA2:5180 MHz\nOpen:40::2412 MHz\nHome\\:Net:30:WPA2:2437 MHz\n:20:WPA2:2412 MHz\npiStomp-AB12:99:WPA2:5180 MHz"}
agent.sh = lambda cmd, timeout=10: out.get(cmd[0], "")
agent.tune.read_conf = lambda: {}
agent.socket.gethostname = lambda: "piStomp-AB12"
check("Wi-Fi scan: escaped names, strongest first, hidden and own hotspot left out",
      agent.wifi_scan()["networks"] == [{"ssid": "Home:Net", "signal": 82, "secure": True, "band": "5 GHz"},
                                        {"ssid": "Open", "signal": 40, "secure": False, "band": "2.4 GHz"}])
out = {"iw": "BSS aa(on wlan0)\n\tfreq: 2412\n\tsignal: -55.00 dBm\n\tSSID: Cafe\n\tRSN:\t * Version: 1"}
check("Wi-Fi scan falls back to the driver while the hotspot owns the radio",
      agent.wifi_scan()["networks"] == [{"ssid": "Cafe", "signal": 90, "secure": True, "band": "2.4 GHz"}])

# home networks: three remembered, newest first, a known one keeps its password, names only back
agent.CONF = os.path.join(root, "pso.conf")
open(agent.CONF, "w").write("PSO_WIFI_MODE=ap\n")
import importlib.util  # noqa: E402
spec = importlib.util.spec_from_file_location("tune_fresh", os.path.join(os.path.dirname(agent.__file__), "tune.py"))
tune_fresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tune_fresh)
agent.tune.read_conf = lambda: tune_fresh.read_conf(agent.CONF)
agent.set_wifi = lambda mode: True
agent.JOIN_FILE = os.path.join(root, "join")
for n, k in (("Home", "homepass1"), ("Room", "roompass1"), ("Phone", ""), ("Home", "")):
    res = agent.home_network_set("add", n, k, join=False)
c = agent.tune.read_conf()
check("home networks: newest first, at most three, a known one keeps its password, mode leaves hotspot-only",
      res["networks"] == ["Home", "Phone", "Room"] and c["PSO_CLIENT_PSK"] == "homepass1"
      and c["PSO_CLIENT_PSK_3"] == "roompass1" and c["PSO_WIFI_MODE"] == "auto")
agent.home_network_set("remove", "Phone", join=False)
c = agent.tune.read_conf()
check("forgetting one closes the gap", agent.home_networks(c) == [("Home", "homepass1"), ("Room", "roompass1")]
      and c.get("PSO_CLIENT_SSID_3") == "")
try:
    agent.home_network_set("add", "Bad", "short", join=False)
    check("a password under 8 characters is refused", False)
except ValueError:
    check("a password under 8 characters is refused", True)
open(agent.JOIN_FILE, "w").write("failed\tHome\tError: Connection activation failed: Secrets were required, but not provided.\n")
j1 = agent.join_result()
open(agent.JOIN_FILE, "w").write("joined\tHome\t\n")
check("the join result in words", j1 == "Couldn't join Home: the password is wrong" and agent.join_result() == "Joined Home")

# managing amp captures and cabinet files: list with users and the default amp, delete with refusals
uf2 = os.path.join(root, "files2")
agent.USER_FILES = uf2
for d in ("NAM Models/Tone3000", "NAM Models/Mine/Old", "Speaker Cabinets IRs/Tone3000"):
    os.makedirs(os.path.join(uf2, d))
for f, body in (("NAM Models/Tone3000/Plexi.nam", "p"), ("NAM Models/Tone3000/JCM.nam", "jcm"), ("NAM Models/Mine/Old/Gone.nam", "g"),
                ("Speaker Cabinets IRs/Tone3000/V30.wav", "ir"), ("NAM Models/Tone3000/notes.txt", "x")):
    open(os.path.join(uf2, f), "w").write(body)
os.symlink("Plexi.nam", os.path.join(uf2, "NAM Models/Tone3000/_current.nam"))
P1, P2 = os.path.join(root, "P1.pedalboard"), os.path.join(root, "P2.pedalboard")
for b in (P1, P2):
    os.makedirs(os.path.join(b, "effect-1"))
os.symlink(os.path.join(uf2, "NAM Models/Tone3000/_current.nam"), os.path.join(P1, "effect-1/default.nam"))
open(os.path.join(P2, "P2.ttl"), "w").write('<x> <m> "%s/NAM%%20Models/Tone3000/JCM.nam" ; <ir> "%s/Speaker Cabinets IRs/Tone3000/V30.wav" .\n'
                                           % (uf2.replace(" ", "%20"), uf2))
agent.STATE["presets"] = [{"i": 0, "title": "Factory", "bundle": P1}, {"i": 1, "title": "Mine", "bundle": P2}]
lst = {f["path"]: f for f in agent.user_files()["files"]}
check("files listed by kind, no _current link and no stray files",
      sorted(lst) == ["NAM Models/Mine/Old/Gone.nam", "NAM Models/Tone3000/JCM.nam", "NAM Models/Tone3000/Plexi.nam",
                      "Speaker Cabinets IRs/Tone3000/V30.wav"] and lst["Speaker Cabinets IRs/Tone3000/V30.wav"]["kind"] == "cab")
check("the default amp is marked and used through the factory link; .ttl paths count, encoded or not",
      lst["NAM Models/Tone3000/Plexi.nam"]["current"] and lst["NAM Models/Tone3000/Plexi.nam"]["presets"] == ["Factory"]
      and lst["NAM Models/Tone3000/JCM.nam"]["presets"] == ["Mine"] and lst["Speaker Cabinets IRs/Tone3000/V30.wav"]["presets"] == ["Mine"]
      and lst["NAM Models/Mine/Old/Gone.nam"]["folder"] == "Mine/Old" and lst["NAM Models/Mine/Old/Gone.nam"]["size"] == 1)
r = agent.remove_user_files(["NAM Models/Tone3000/Plexi.nam", "NAM Models/Mine/Old/Gone.nam", "../../etc/passwd",
                             "NAM Models/Tone3000/_current.nam", "NAM Models/Tone3000/notes.txt"])
check("delete: the default amp, a link, other files and anything outside are refused",
      r["removed"] == ["NAM Models/Mine/Old/Gone.nam"] and [k["path"] for k in r["kept"]] == [
          "NAM Models/Tone3000/Plexi.nam", "../../etc/passwd", "NAM Models/Tone3000/_current.nam", "NAM Models/Tone3000/notes.txt"]
      and os.path.exists(os.path.join(uf2, "NAM Models/Tone3000/Plexi.nam")) and os.path.exists(os.path.join(uf2, "NAM Models/Tone3000/notes.txt")))
check("an emptied folder goes, the top one stays",
      not os.path.exists(os.path.join(uf2, "NAM Models/Mine")) and os.path.isdir(os.path.join(uf2, "NAM Models")))
check("what is left is listed back", sorted(f["path"] for f in r["files"]) ==
      sorted(f["path"] for f in agent.user_files()["files"]))

# rename: the file, and every preset that uses it (.ttl paths as written, links, _current.nam), checked after
reloads = []
agent.modui_post = lambda path, fields, timeout=30: reloads.append(fields.get("bundlepath"))
P3 = os.path.join(root, "P3.pedalboard")
os.makedirs(os.path.join(P3, "effect-2"))
os.symlink(os.path.join(uf2, "Speaker Cabinets IRs/Tone3000/V30.wav"), os.path.join(P3, "effect-2/ir.wav"))
open(os.path.join(P3, "snapshots.json"), "w").write(json.dumps({"x": uf2 + "/Speaker Cabinets IRs/Tone3000/V30.wav"}))
agent.STATE["presets"].append({"i": 2, "title": "Cab test", "bundle": P3})
agent.STATE["board_path"] = P2
agent.BOARD = types.SimpleNamespace(edited=True, load_gen=0, wait_loaded=lambda gen, timeout: True)
agent.modui_text = lambda path: agent.STATE["board_path"]
try:
    agent.rename_user_file("NAM Models/Tone3000/JCM.nam", "JCM 800 Lead")
    check("a file in the playing preset with unsaved changes isn't renamed", False)
except ValueError as e:
    check("a file in the playing preset with unsaved changes isn't renamed", "unsaved" in str(e)
          and os.path.exists(os.path.join(uf2, "NAM Models/Tone3000/JCM.nam")))
agent.BOARD.edited = False
r = agent.rename_user_file("NAM Models/Tone3000/JCM.nam", "JCM 800 Lead.nam")
ttl = open(os.path.join(P2, "P2.ttl")).read()
check("rename: new name with its ending kept once, the preset's encoded path follows, the playing preset reloads",
      r["path"] == "NAM Models/Tone3000/JCM 800 Lead.nam" and r["presets"] == ["Mine"] and r["missed"] == []
      and "NAM%20Models/Tone3000/JCM%20800%20Lead.nam" in ttl and "JCM.nam" not in ttl and reloads == [P2]
      and os.path.exists(os.path.join(uf2, "NAM Models/Tone3000/JCM 800 Lead.nam")))
r = agent.rename_user_file("Speaker Cabinets IRs/Tone3000/V30.wav", "V30 SM57")
link = os.path.join(P3, "effect-2/ir.wav")
check("rename a cabinet: a plain path in another preset, a link and a scene file follow",
      sorted(r["presets"]) == ["Cab test", "Mine"] and r["missed"] == []
      and os.path.realpath(link) == os.path.join(uf2, "Speaker Cabinets IRs/Tone3000/V30 SM57.wav")
      and "V30 SM57.wav" in open(os.path.join(P3, "snapshots.json")).read()
      and "/Speaker Cabinets IRs/Tone3000/V30 SM57.wav" in open(os.path.join(P2, "P2.ttl")).read())
agent.STATE["board_path"] = P1
reloads.clear()
r = agent.rename_user_file("NAM Models/Tone3000/Plexi.nam", "Plexi Crunch")
lst = {f["path"]: f for f in r["files"]}
check("rename the default amp: _current.nam follows, the factory preset still uses it, and it reloads",
      lst["NAM Models/Tone3000/Plexi Crunch.nam"]["current"] and lst["NAM Models/Tone3000/Plexi Crunch.nam"]["presets"] == ["Factory"]
      and os.readlink(os.path.join(uf2, "NAM Models/Tone3000/_current.nam")) == "Plexi Crunch.nam" and reloads == [P1])
for bad, what in ((("NAM Models/Tone3000/Plexi Crunch.nam", "JCM 800 Lead"), "a taken name"), (("NAM Models/Tone3000/Plexi Crunch.nam", " .. "), "an empty name"),
                  (("../../etc/passwd", "x"), "a file outside"), (("NAM Models/Tone3000/_current.nam", "x"), "the default-amp link")):
    try:
        agent.rename_user_file(*bad)
        check("rename refuses " + what, False)
    except ValueError:
        check("rename refuses " + what, True)
r = agent.rename_user_file("NAM Models/Tone3000/Plexi Crunch.nam", "Bad/../../name?")
check("a name with a folder in it stays in its folder", os.path.dirname(r["path"]) == "NAM Models/Tone3000")

# Quick picks: one load at a time and the newest pick wins, so loads never overlap in mod-ui.
import threading  # noqa: E402
import time  # noqa: E402
agent.load_preset = REAL_LOAD
agent.BOARD = None
agent.STATE["presets"] = [{"i": i, "title": os.path.basename(b)[0], "bundle": b} for i, b in enumerate((A, B, C))]
posted, gate, current = [], threading.Event(), [A]
def slow_post(path, fields, timeout=30):
    posted.append(fields.get("bundlepath") or path)
    if path == "/pedalboard/load_bundle/":
        if posted.count(fields["bundlepath"]) == 1 and len([x for x in posted if x != "/reset"]) == 1:
            gate.wait(3)
        current[0] = fields["bundlepath"]
    return {"ok": True}
agent.modui_post = slow_post
agent.modui_get = lambda path, timeout=5: posted.append(path) or True
agent.modui_text = lambda path: current[0]
picks = [threading.Thread(target=agent.load_preset, args=(i,)) for i in (0, 1, 2)]
for t in picks:
    t.start()
    time.sleep(0.1)
gate.set()
for t in picks:
    t.join(5)
check("each load clears the old preset first (its effects never keep playing)", posted == ["/reset", A, "/reset", C])
posted[:] = [x for x in posted if x != "/reset"]
check("three quick picks: the first, then only the newest", posted == [A, C] and agent.STATE["board_path"] == C
      and agent.STATE["want"] == "")
stepped = []
agent.load_preset = lambda i, wait=True: stepped.append(i) or True
agent.STATE["want"] = A
agent.step_preset(1)
check("next steps on from the preset on its way, not the one still playing", stepped == [1])

# The stereo fix of one preset is never saved into another.
posted.clear()
agent.save_stereo_fix(1)
check("no save while another preset is on its way", posted == [])
agent.STATE["want"] = ""
agent.BOARD = types.SimpleNamespace(fresh=lambda gen: gen == 7)
agent.save_stereo_fix(6)
check("no save once another preset has started loading", posted == [])
agent.save_stereo_fix(7)
check("the fixed preset itself is saved", posted == ["/pedalboard/save"])

# The Empty preset: written when missing or saved over, listed last and marked, stepped past, never saved over.
import emptyboard  # noqa: E402
boards_dir = os.path.join(root, "boards")
os.makedirs(boards_dir)
check("Empty preset written when missing", emptyboard.ensure(boards_dir) and emptyboard.is_clean(emptyboard.path_in(boards_dir)))
check("and left alone when it is fine", not emptyboard.ensure(boards_dir))
ttl = os.path.join(emptyboard.path_in(boards_dir), "Empty.ttl")
open(ttl, "a").write("<gain> a ingen:Block .\n<> ingen:block <gain> .\n")
check("written again after something was saved over it", emptyboard.ensure(boards_dir) and emptyboard.is_clean(emptyboard.path_in(boards_dir)))
E = emptyboard.path_in(boards_dir)
agent.EMPTY = E
agent.STATE["presets"] = [{"i": 0, "title": "A", "bundle": A}, {"i": 1, "title": "B", "bundle": B},
                          {"i": 2, "title": "Empty", "bundle": E, "empty": True}]
agent.preset_meta_action("/api/setlist/use", {"name": ""})
loads.clear()
agent.load_preset = lambda i, wait=True: loads.append(i) or True
agent.STATE["want"] = ""
agent.STATE["board_path"] = B
agent.step_preset(1)
agent.STATE["board_path"] = E
agent.step_preset(1)
check("the footswitches step past Empty (B to A, and from Empty on to A)", loads == [0, 0])
saved = []
agent.modui_post = lambda path, fields, timeout=30: saved.append((path, dict(fields))) or {"ok": True}
REAL_THREAD = threading.Thread
agent.threading.Thread = lambda target=None, daemon=None, args=(): types.SimpleNamespace(start=lambda: None)
agent.STATE["board_path"] = E
agent.board_action("/api/preset/save", {"title": "Empty", "asNew": "0"}, {})
agent.board_action("/api/preset/save", {"title": "Big lead", "asNew": "0"}, {})
check("saving from Empty always makes a new preset (and not one called Empty)",
      saved == [("/pedalboard/save", {"title": "New preset", "asNew": "1"}), ("/pedalboard/save", {"title": "Big lead", "asNew": "1"})])
saved.clear()
agent.STATE["board_path"] = A
agent.board_action("/api/preset/save", {"title": "A", "asNew": "0"}, {})
check("any other preset still saves over itself", saved == [("/pedalboard/save", {"title": "A", "asNew": "0"})])
agent.threading.Thread = REAL_THREAD

# Play along: the page's settings come back at once, even when the "why no sound" check is slow or a
# setting is garbled; the check's answer follows on a later read.
import threading  # noqa: E402
import time  # noqa: E402
gate = threading.Event()
agent.sh = lambda cmd, timeout=10: ""
agent.tune.read_conf = lambda: {"PSO_BT_VOLUME": "loud"}
agent.btaudio_problem = lambda *a: gate.wait(5) and "The pedal's Bluetooth audio receiver isn't running."
t0 = time.time()
st = agent.btaudio_status(check=True)
check("Play along settings answer without waiting for the check", time.time() - t0 < 1 and st["volume"] == 70
      and st["problem"] == "")
gate.set()
for _ in range(50):
    if agent.BT_PROBLEM["at"]:
        break
    time.sleep(0.02)
agent.BT_PROBLEM["at"] = 1  # as if the last check were old
check("the check's answer shows on the next read", agent.btaudio_status(check=True)["problem"].startswith("The pedal's"))

# Through the HTTP handler, as the Play along page asks (it got an HTTP 500 once: the route read a query it never parsed).
def get_route(path):
    h = object.__new__(agent.Api)
    h.path, h.client_address, h.headers = path, ("127.0.0.1", 1), {}
    got = []
    h._send = lambda code, obj: got.append((code, obj))
    h.do_GET()
    return got[0]
code, obj = get_route("/api/btaudio?check=1")
check("Play along settings answer through the API (%s %s)" % (code, obj.get("error", "")), code == 200 and "problem" in obj)
code, obj = get_route("/api/btaudio")
check("and without the check", code == 200 and "problem" not in obj)

# mod-ui lists its fallback default.pedalboard as "Default": not a preset of ours
saved_get, saved_presets, saved_ensure = agent.modui_get, list(agent.STATE["presets"]), agent.emptyboard.ensure
agent.emptyboard.ensure = lambda *a: False
agent.modui_get = lambda path, timeout=5: [{"bundle": A, "title": "A"}, {"bundle": root + "/default.pedalboard/", "title": "Default"}]
real_refresh()
check("mod-ui's Default board isn't listed", [p["title"] for p in agent.STATE["presets"]] == ["A"])
agent.modui_get, agent.emptyboard.ensure = saved_get, saved_ensure
agent.STATE["presets"] = saved_presets

print("-- setlist names")
agent.preset_meta_action("/api/setlist/save", {"name": "One", "bundles": [A]})
agent.preset_meta_action("/api/setlist/save", {"name": "Two", "bundles": [B]})
r = agent.preset_meta_action("/api/setlist/save", {"name": "One", "old": "Two", "bundles": [B]})
names = [sl["name"] for sl in agent.read_meta()["setlists"]]
check("renaming a setlist onto another's name keeps both (%s)" % names, "One" in names and r.get("name") == "One 2" and "Two" not in names)
r = agent.preset_meta_action("/api/setlist/save", {"name": "One", "bundles": [A, C]})
check("saving a list under its own name edits it", [sl["bundles"] for sl in agent.read_meta()["setlists"] if sl["name"] == "One"] == [["A.pedalboard", "C.pedalboard"]])

# deleting a preset: its tags, setlist places and order go with it; never the one playing, never Empty
print("-- delete")
saved_get2, saved_refresh2 = agent.modui_get, agent.refresh_presets
gone = []
agent.modui_get = lambda path, timeout=5: gone.append(path) or True
agent.refresh_presets = lambda: None
D = os.path.join(root, "D.pedalboard"); os.makedirs(D, exist_ok=True)
agent.STATE["presets"] = [{"i": 0, "title": "A", "bundle": A}, {"i": 1, "title": "D", "bundle": D}]
agent.STATE["board_path"] = A
agent.preset_meta_action("/api/preset/tags", {"bundle": D, "tags": ["Lead"]})
agent.preset_meta_action("/api/setlist/save", {"name": "Del", "bundles": [D, A]})
agent.preset_meta_action("/api/preset/order", {"bundles": [D, A]})
r = agent.delete_preset(D)
m = agent.read_meta()
check("delete: the preset goes from the pedal", r["ok"] and any("pedalboard/remove" in g and "D.pedalboard" in g for g in gone))
check("... and its tags, its setlist place and its place in the order", "D.pedalboard" not in m["tags"]
      and all("D.pedalboard" not in sl["bundles"] for sl in m["setlists"]) and "D.pedalboard" not in m["order"])
for what, bundle in (("the one playing", A), ("one that isn't there", D + "x")):
    try:
        agent.delete_preset(bundle)
        check("delete refuses %s" % what, False)
    except ValueError as e:
        check("delete refuses %s, in words (%s)" % (what, e), True)
agent.modui_get, agent.refresh_presets = saved_get2, saved_refresh2

print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
