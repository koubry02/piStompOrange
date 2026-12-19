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
agent.load_preset = lambda i: loads.append(i) or True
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

print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
