#!/usr/bin/env python3
"""Checks the factory presets (usr/lib/pso/presets) without a pedal: up to date with make_presets.py, every value in
its port's range, every jack and cable where it belongs, the order of the effects, what may follow a NAM block, and
the files each preset loads. Run: python3 scripts/presets/test_factory.py"""
import filecmp
import json
import os
import re
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_presets as M  # noqa: E402

fails = 0


def check(what, ok, detail=""):
    global fails
    if not ok:
        fails += 1
        print("FAIL " + what + (" (%s)" % detail if detail else ""))
    return ok


# 1. The committed presets are what make_presets.py writes.
tmp = tempfile.mkdtemp()
meta = M.write(tmp)


def same(a, b):
    d = filecmp.dircmp(a, b)
    return not (d.left_only or d.right_only or d.diff_files or d.funny_files) and all(
        same(os.path.join(a, s), os.path.join(b, s)) for s in d.common_dirs)


check("the presets in the overlay are up to date (run scripts/presets/make_presets.py)", same(tmp, M.OUT))

# 2. The set.
titles = [p[0] for p in M.PRESETS]
check("20 presets", len(M.PRESETS) == 20, len(M.PRESETS))
check("no two with the same name", len(set(titles)) == len(titles))
check("the power-on preset is one of them", M.POWER_ON in titles)
for title, tags, note, bpm, inn, chain in M.PRESETS:
    check("%s: tags and a line saying what it is" % title, tags and note and len(note) < 120)
    check("%s: no AI tells in the words" % title, "·" not in note and "—" not in note)
alltags = {t for p in M.PRESETS for t in p[1]}
for need in ("Clean", "Crunch", "Lead", "High gain", "Ambient", "Bass", "NAM", "Lanes", "Fuzz", "Modulation"):
    check("some preset is tagged %s" % need, need in alltags)

# Every effect a preset uses is one the app shows first (picks.json).
PICKS = {p["uri"] for p in json.load(open(os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso/picks.json")))["picks"]}
for k, u in M.U.items():
    if k not in ("in", "out", "split", "mixer"):
        check("%s is one of the picked effects" % k, u in PICKS, u)

sys.modules.setdefault("websocket", types.ModuleType("websocket"))
sys.path.insert(0, os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso"))
from board import BROKEN  # noqa: E402

# 3. Each preset, as written.
KIND = {v: k for k, v in M.U.items()}
RANK = {"gate": 0, "comp": 0, "in": -1, "autowah": 1, "oc2": 1, "phaser": 2, "ts9": 2, "klon": 2, "sd1": 2,
        "fuzzface": 2, "muff": 2, "supersonic": 3, "ac30": 3, "plexi": 3, "tinyterror": 3, "darkterror": 3,
        "svt": 3, "nam": 3, "irloader": 4, "eq10": 5, "chorus": 6,
        "tremolo": 6, "bollie": 7, "ddelay": 7, "plate": 8, "room": 8, "die": 8, "mverb": 8, "split": None,
        "mixer": None, "out": 9}
AMPS = {"supersonic", "ac30", "plexi", "tinyterror", "darkterror", "nam"}   # the SVT has its own cab (checked below)
CABS = {"irloader"}
for name in meta["order"]:
    d = os.path.join(M.OUT, name)
    base = name[:-len(".pedalboard")]
    s = open(os.path.join(d, base + ".ttl")).read()
    title = re.search(r'<>\s*\n\s*doap:name "([^"]*)"', s).group(1)
    blocks = dict(re.findall(r"\n<(\w+)>\n    ingen:canvasX[^\n]*\n(?:[^\n]*\n)*?    lv2:prototype <([^>]+)>", s))
    numbers = dict(re.findall(r"\n<(\w+)>\n    ingen:canvasX(?:[^\n]*\n)*?    pedal:instanceNumber (\d+)", s))
    arcs = re.findall(r"ingen:tail <([^>]+)> ;\n    ingen:head <([^>]+)>", s)
    values = {(a, b): float(v) for a, b, v in re.findall(r"\n<(\w+)/([\w:]+)>\n    ingen:value ([-0-9.e]+)", s)}
    kinds = {b: KIND.get(u) for b, u in blocks.items()}
    check("%s: every block is a known plugin" % title, all(kinds.values()), kinds)
    for b, u in blocks.items():
        for p in M.ports(u, "ControlPort", "InputPort"):
            v = values.get((b, p["symbol"]))
            if not check("%s: %s/%s is set" % (title, b, p["symbol"]), v is not None):
                continue
            lo, hi = p["min"], p["max"]
            if lo is not None and hi is not None:
                check("%s: %s/%s = %g within %g..%g" % (title, b, p["symbol"], v, lo, hi), lo - 1e-6 <= v <= hi + 1e-6)
            if "integer" in p["props"] or "enumeration" in p["props"] or "toggled" in p["props"]:
                check("%s: %s/%s is a whole number" % (title, b, p["symbol"]), float(v).is_integer(), v)
            if "enumeration" in p["props"] and p["points"]:
                check("%s: %s/%s is one of its choices" % (title, b, p["symbol"]),
                      v in [float(x["value"]) for x in p["points"]], v)
        spec = next(blk for blk in M.build(title, next(c for t, *_, c in M.PRESETS if t == title), (0, 0))[0].blocks
                    if blk["name"] == b)
        for k in spec["values"]:
            check("%s: %s has a port %s" % (title, b, k), k in [p["symbol"] for p in M.ports(u, "ControlPort", "InputPort")])
    # wiring: every audio input fed once, nothing left hanging, a path from In 1 to both outputs
    feeds = {}
    for a, b in arcs:
        feeds.setdefault(b, []).append(a)
    check("%s: no input fed twice (no stereo summed into mono)" % title, all(len(v) == 1 for v in feeds.values()),
          {k: v for k, v in feeds.items() if len(v) > 1})
    for b, u in blocks.items():
        for p in M.ports(u, "AudioPort", "InputPort"):
            if kinds[b] == "mixer" and p["symbol"][0] in "cd":   # lanes C and D unused
                continue
            check("%s: %s/%s is connected" % (title, b, p["symbol"]), "%s/%s" % (b, p["symbol"]) in feeds)
    succ = {}
    for a, b in arcs:
        succ.setdefault(a.split("/")[0], set()).add(b.split("/")[0])
    seen, todo = set(), ["capture_1"]
    while todo:
        n = todo.pop()
        if n not in seen:
            seen.add(n)
            todo += succ.get(n, [])
    check("%s: In 1 reaches Out 1 and Out 2" % title, {"playback_1", "playback_2"} <= seen)
    check("%s: every block is on the way" % title, set(blocks) <= seen, set(blocks) - seen)
    check("%s: none of the plugins that break on the pedal (board.BROKEN)" % title,
          not set(blocks.values()) & set(BROKEN), set(blocks.values()) & set(BROKEN))
    check("%s: In and Out on the jacks" % title, kinds.get("pso_in_1") == "in" and kinds.get("pso_out_1") == "out")
    check("%s: hum removal on Auto" % title, values.get(("pso_in_1", "hum")) == 1.0)
    # order along every path: dynamics, then drive, amp, cab, EQ, modulation, delay, reverb
    def paths(n, path):
        nxt = sorted(succ.get(n, []))
        if not nxt:
            yield path
        for m in nxt:
            if m not in path:
                yield from paths(m, path + [m])
    for path in paths("capture_1", []):
        ks = [kinds[n] for n in path if n in kinds and RANK.get(kinds[n]) is not None]
        ranks = [RANK[k] for k in ks]
        check("%s: effects in a sensible order (%s)" % (title, " > ".join(ks)), ranks == sorted(ranks))
        for i, k in enumerate(ks):
            if k in AMPS:
                check("%s: the %s goes into a cab" % (title, k), any(x in CABS for x in ks[i + 1:]))
                if k == "nam":
                    after = {x for x in ks[i + 1:] if x not in CABS | {"out"}}
                    check("%s: only the NaN-safe DIE reverb after NAM" % title, after <= {"die"}, after)
    # files: the NAM block and the IR loader have their state and a link
    links = (meta.get("links") or {}).get(name, {})
    for b, k in kinds.items():
        if k in ("nam", "irloader"):
            eff = "effect-%s" % numbers[b]
            st = os.path.join(d, eff, "effect.ttl")
            check("%s: %s has its file in %s" % (title, b, eff), os.path.isfile(st))
            lk = [r for r in links if r.startswith(eff + "/")]
            check("%s: %s links its file from user-files" % (title, b), len(lk) == 1, links)
            if lk and os.path.isfile(st):
                fn = lk[0].split("/", 1)[1]
                check("%s: %s state names the linked file" % (title, b),
                      "<%s>" % fn.replace(" ", "%20") in open(st).read())
                want = "NAM Models/Tone3000/_current.nam" if k == "nam" else "Speaker Cabinets IRs/piStompOrange/"
                check("%s: %s plays %s" % (title, b, want), links[lk[0]].startswith(want), links[lk[0]])
    for b, k in kinds.items():
        if k == "svt":
            check("%s: the SVT plays through its own cab" % title, values.get((b, "CABSWITCH")) == 1.0)
    if any(k == "bollie" for k in kinds.values()):
        check("%s: the tempo delay follows the preset's tempo" % title,
              all(values.get((b, "tempo_mode")) == 0 for b, k in kinds.items() if k == "bollie"))

# 4. The IR the image makes.
sys.path.insert(0, os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso"))
import cabir  # noqa: E402
ir = os.path.join(tmp, "ir.wav")
cabir.write(ir)
raw = open(ir, "rb").read()
check("the cab IR is a 48 kHz mono 24-bit WAV", raw[:4] == b"RIFF" and raw[8:12] == b"WAVE" and
      int.from_bytes(raw[24:28], "little") == 48000 and raw[22] == 1 and raw[34] == 24)
r = cabir.response()
check("the cab IR fades out to silence", max(abs(v) for v in r[-64:]) < 1e-4)

print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
