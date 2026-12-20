#!/usr/bin/env python3
"""Build-time content tuning for the Orange Pi Zero 3 (4x Cortex-A53).

1. NAM plugin: default Quality 0.25, so NAM A2 captures run as A2-Lite.
2. NAM models: classify by size. A1 "standard" captures are too heavy for this CPU and are
   deleted (about 100 MB): the app's Starter amps and TONE3000 bring A2 captures instead.
3. Ready-to-play "Orange" presets, made from pi-Stomp's NAM board: drive, NAM amp, EQ, cab, reverb
   set for a sound each.
4. Factory NAM boards point at "NAM Models/Tone3000/_current.nam", the amp the app sets.
   Until you pick one from TONE3000, it is a light capture from the bundled collection.
5. One bank with every board, the Orange presets first; Orange Crunch loads at power-on.
"""
import shutil
import argparse
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import emptyboard  # noqa: E402

QUALITY_LITE = 0.25
NAM_URI = "http://github.com/mikeoliphant/neural-amp-modeler-lv2"
AMPISH = re.compile(r"jcm|marshall|plexi|vox|ac15|ac30|fender|twin|deluxe|mesa|recto|5150|evh|"
                    r"soldano|friedman|bogner|orange|dumble|hiwatt|engl|peavey|amp|jtm|super",
                    re.I)


def patch_nam_ttl(lv2_dirs):
    n = 0
    for d in lv2_dirs:
        if not os.path.isdir(d):
            continue
        for root, _, files in os.walk(d):
            for fn in files:
                if not fn.endswith(".ttl"):
                    continue
                p = os.path.join(root, fn)
                try:
                    s = open(p, encoding="utf-8").read()
                except (OSError, UnicodeDecodeError):
                    continue
                if '"quality_scale"' not in s:
                    continue
                i = s.index('"quality_scale"')
                j = s.find("lv2:default", i)
                end = s.find("]", i)
                if j == -1 or (end != -1 and j > end):
                    continue
                k = s.find(";", j)
                s = s[:j] + "lv2:default %.2f " % QUALITY_LITE + s[k:]
                open(p, "w", encoding="utf-8").write(s)
                n += 1
                print("NAM quality default -> %.2f in %s" % (QUALITY_LITE, p))
    if n == 0:
        print("WARNING: no NAM plugin with a quality_scale control found")


def model_class(path):
    """Returns 'a2', 'standard', 'light' or 'unknown'."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError, UnicodeDecodeError):
        return "unknown"
    cfg = d.get("config") or {}
    if "slimmable" in json.dumps(cfg)[:20000] or str(d.get("version", "")).startswith(("0.6", "0.7", "1.")):
        return "a2"
    arch = (d.get("architecture") or "").lower()
    if arch == "wavenet":
        layers = cfg.get("layers") or []
        ch = max((int(l.get("channels", 0)) for l in layers), default=0)
        return "standard" if ch >= 16 else "light"
    if arch == "lstm":
        return "standard" if int(cfg.get("hidden_size", 0)) > 20 else "light"
    return "unknown"


def sort_models(user_files):
    nam_root = os.path.join(user_files, "NAM Models")
    lights, moved = [], 0
    for root, dirs, files in os.walk(nam_root):
        for fn in files:
            if not fn.lower().endswith(".nam"):
                continue
            p = os.path.join(root, fn)
            if os.path.islink(p):
                continue
            c = model_class(p)
            if c == "standard":
                os.remove(p)
                moved += 1
            elif c in ("light", "a2"):
                lights.append(p)
    # Folders left empty by the deletions go too.
    for root, dirs, files in os.walk(nam_root, topdown=False):
        if root != nam_root and not os.listdir(root):
            os.rmdir(root)
    print("NAM models: %d light/A2 kept, %d A1 standard deleted" % (len(lights), moved))
    return lights


def pick_default(lights):
    if not lights:
        return None
    def score(p):
        n = os.path.basename(p)
        return (0 if AMPISH.search(n) else 1, 0 if re.search(r"lite", n, re.I) else 1, n)
    return sorted(lights, key=score)[0]


def board_title(bundle):
    for fn in os.listdir(bundle):
        if fn.endswith(".ttl") and fn != "manifest.ttl":
            m = re.search(r'doap:name\s+"([^"]*)"', open(os.path.join(bundle, fn), encoding="utf-8").read())
            if m:
                return m.group(1)
    return os.path.basename(bundle).replace(".pedalboard", "")


# Ready-to-play presets. Each starts from pi-Stomp's NAM board (CollisionDrive -> NAM -> Eq10 -> cabsim
# -> a-reverb -> stereo gain) and sets its knobs. Cab models (VeJa cabsim): 0 Hiwatt 4x12, 1 Mesa 4x12 V30,
# 3 Marshall Plexi, 4 Orange 2x12, 6 Bogner 4x12, 7 ENGL 4x12, 8 Fender Princeton 2x12, 9 Friedman 4x12,
# 11 Laney 2x12, 12 Matchless 2x12. EQ bands in dB (31hz ... 16khz).
ORANGE = [
    ("Orange Clean", "Clean amp, a little room.", dict(drive=None, nin=-6, nout=-4, cab=8, rev=(0.22, 0.45),
                                                      eq={"band125hz": -2, "band4khz": 2})),
    ("Orange Glass", "Bright clean with a long plate, for arpeggios.", dict(drive=None, nin=-8, nout=-3, cab=12,
                                                      rev=(0.35, 0.8), eq={"band250hz": -3, "band8khz": 3})),
    ("Orange Edge", "Edge of breakup: dig in and it growls.", dict(drive=(0.15, -6, 0.5), nin=-2, nout=-6, cab=4,
                                                      rev=(0.18, 0.4), eq=None)),
    ("Orange Crunch", "Classic rock crunch.", dict(drive=(0.3, -6, 0.5), nin=0, nout=-7, cab=4, rev=(0.15, 0.4),
                                                      eq={"band500hz": 1, "band2khz": 2})),
    ("Orange Rhythm", "Tight rhythm, gated, no reverb.", dict(drive=(0.45, -8, 0.4), nin=2, nout=-8, cab=7,
                                                      rev=None, eq={"band125hz": 2, "band500hz": -3}, gate=-50)),
    ("Orange Lead", "Singing lead with a mid push and some space.", dict(drive=(0.6, -4, 0.6), nin=3, nout=-8,
                                                      cab=9, rev=(0.25, 0.6), eq={"band1khz": 3, "band250hz": -2})),
    ("Orange High Gain", "Modern high gain, tight lows.", dict(drive=(0.8, -8, 0.5), nin=4, nout=-10, cab=1,
                                                      rev=(0.1, 0.3), eq={"band63hz": -4, "band500hz": -3,
                                                                          "band2khz": 2}, gate=-48)),
    ("Orange Doom", "Low, thick and slow.", dict(drive=(0.9, -6, 0.3), nin=4, nout=-9, cab=6, rev=(0.2, 0.7),
                                                      eq={"band125hz": 4, "band4khz": -4})),
    ("Orange Blues", "Warm blues, rolls back clean with the guitar's volume.", dict(drive=(0.25, -5, 0.4), nin=-1,
                                                      nout=-6, cab=8, rev=(0.2, 0.5), eq={"band250hz": 2,
                                                                                          "band4khz": -2})),
    ("Orange Funk", "Clean, compressed feel, bright.", dict(drive=None, nin=-4, nout=-4, cab=12, rev=None,
                                                      eq={"band125hz": -4, "band2khz": 3, "band4khz": 2})),
    ("Orange Ambient", "Big wash of reverb for swells.", dict(drive=(0.2, -8, 0.6), nin=-4, nout=-6, cab=11,
                                                      rev=(0.6, 0.95), eq={"band125hz": -3, "band8khz": 2})),
    ("Orange Country", "Snappy and twangy.", dict(drive=None, nin=-5, nout=-4, cab=8, rev=(0.15, 0.3),
                                                      eq={"band250hz": -3, "band2khz": 2, "band4khz": 3})),
    ("Orange Plexi", "Cranked Plexi into a 4x12.", dict(drive=(0.4, -6, 0.6), nin=3, nout=-8, cab=3,
                                                      rev=(0.12, 0.4), eq={"band1khz": 2})),
    ("Orange Solo Boost", "Lead with a big boost: for the solo.", dict(drive=(0.7, -2, 0.6), nin=4, nout=-7,
                                                      cab=9, rev=(0.3, 0.6), eq={"band1khz": 4, "band8khz": -2})),
]


def set_port(ttl, port, value):
    """Sets <port> ingen:value in a mod-ui pedalboard file; the port must already be there."""
    pat = re.compile(r"(<%s>\s*\n\s*ingen:value\s+)[-+0-9.eE]+" % re.escape(port))
    new, n = pat.subn(lambda m: m.group(1) + "%.6f" % value, ttl)
    if n == 0:
        raise KeyError(port)
    return new


def make_orange_boards(pedalboards):
    """The Orange presets, copied from pi-Stomp's NAM board. Skipped (with a warning) if it isn't there."""
    src = os.path.join(pedalboards, "NAM.pedalboard")
    if not os.path.isfile(os.path.join(src, "NAM.ttl")):
        print("WARNING: no NAM.pedalboard to make the Orange presets from")
        return []
    made = []
    for title, note, p in ORANGE:
        dst = os.path.join(pedalboards, title.replace(" ", "_") + ".pedalboard")
        if os.path.exists(dst):
            shutil.rmtree(dst)
        shutil.copytree(src, dst, symlinks=True)
        for fn in ("snapshots.json", "screenshot.png", "thumbnail.png"):
            if os.path.exists(os.path.join(dst, fn)):
                os.remove(os.path.join(dst, fn))
        t = os.path.join(dst, "NAM.ttl")
        s = open(t, encoding="utf-8").read()
        try:
            s = re.sub(r'doap:name\s+"[^"]*"', 'doap:name "%s"' % title, s, count=1)
            d = p.get("drive")
            s = set_port(s, "CollisionDrive/:bypass", 0 if d else 1)
            if d:
                s = set_port(s, "CollisionDrive/DRIVE", d[0])
                s = set_port(s, "CollisionDrive/LEVEL", d[1])
                s = set_port(s, "CollisionDrive/BRIGHT", d[2])
            s = set_port(s, "CollisionDrive/GATE", p.get("gate", -60))
            s = set_port(s, "neural_amp_modeler_lv2/input_level", p["nin"])
            s = set_port(s, "neural_amp_modeler_lv2/output_level", p["nout"])
            s = set_port(s, "cabsim/Model", p["cab"])
            eq = p.get("eq")
            s = set_port(s, "Eq10/:bypass", 0 if eq else 1)
            for band in ("31hz", "63hz", "125hz", "250hz", "500hz", "1khz", "2khz", "4khz", "8khz", "16khz"):
                s = set_port(s, "Eq10/band" + band, (eq or {}).get("band" + band, 0))
            r = p.get("rev")
            s = set_port(s, "a_reverb/:bypass", 0 if r else 1)
            s = set_port(s, "a_reverb/enable", 1 if r else 0)
            if r:
                s = set_port(s, "a_reverb/blend", r[0])
                s = set_port(s, "a_reverb/roomsz", r[1])
        except KeyError as e:
            print("WARNING: NAM board has no port %s; Orange presets skipped" % e)
            shutil.rmtree(dst)
            for m in made:
                shutil.rmtree(os.path.join(pedalboards, m))
            return []
        open(t, "w", encoding="utf-8").write(s)
        # The notes blocks carry pi-Stomp's upload instructions; here they say what the preset is.
        for eff in os.listdir(dst):
            et = os.path.join(dst, eff, "effect.ttl")
            if os.path.isfile(et):
                e = open(et, encoding="utf-8").read()
                if "notes#notes>" in e and '"""' in e:
                    e = re.sub(r'"""(.|\n)*?"""', lambda m: '"""%s"""' % note, e, count=1)
                    open(et, "w", encoding="utf-8").write(e)
        made.append(os.path.basename(dst))
    print("Orange presets: %d" % len(made))
    return made


def point_boards_at_current(pedalboards):
    """Every NAM instance in the factory boards loads Tone3000/_current.nam."""
    target = "../../../user-files/NAM Models/Tone3000/_current.nam"
    count = 0
    for b in sorted(os.listdir(pedalboards)):
        bundle = os.path.join(pedalboards, b)
        if not b.endswith(".pedalboard") or not os.path.isdir(bundle):
            continue
        for eff in os.listdir(bundle):
            ed = os.path.join(bundle, eff)
            et = os.path.join(ed, "effect.ttl")
            if not os.path.isfile(et):
                continue
            s = open(et, encoding="utf-8").read()
            if NAM_URI not in s or "#model>" not in s:
                continue
            for fn in os.listdir(ed):
                if fn.lower().endswith(".nam"):
                    os.remove(os.path.join(ed, fn))
            os.symlink(target, os.path.join(ed, "default.nam"))
            s = re.sub(r"(neural-amp-modeler-lv2#model>\s*)<[^>]*>", r"\1<default.nam>", s)
            open(et, "w", encoding="utf-8").write(s)
            count += 1
        # Saved quality values in board files: Lite as well.
        for fn in os.listdir(bundle):
            if fn.endswith(".ttl"):
                p = os.path.join(bundle, fn)
                s = open(p, encoding="utf-8").read()
                s2 = re.sub(r"(<[^>]*quality_scale>\s*ingen:value\s+)[0-9.]+", r"\g<1>%.6f" % QUALITY_LITE, s)
                if s2 != s:
                    open(p, "w", encoding="utf-8").write(s2)
    print("NAM instances pointed at _current.nam: %d" % count)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--home", default="/home/pistomp")
    a = ap.parse_args()
    data = os.path.join(a.home, "data")
    pedalboards = os.path.join(data, ".pedalboards")
    user_files = os.path.join(data, "user-files")

    patch_nam_ttl([os.path.join(a.home, ".lv2"), "/usr/lib/lv2"])
    lights = sort_models(user_files)
    t3k = os.path.join(user_files, "NAM Models", "Tone3000")
    os.makedirs(t3k, exist_ok=True)
    default = pick_default(lights)
    cur = os.path.join(t3k, "_current.nam")
    if default:
        if os.path.lexists(cur):
            os.remove(cur)
        os.symlink(os.path.relpath(default, t3k), cur)
        print("Default amp until you pick one on TONE3000: %s" % os.path.basename(default))
    orange = make_orange_boards(pedalboards)
    point_boards_at_current(pedalboards)
    emptyboard.ensure(pedalboards)   # to start from scratch; listed last, never saved over


    boards = [b for b in sorted(os.listdir(pedalboards))
              if b.endswith(".pedalboard") and b not in ("default.pedalboard", emptyboard.NAME)]
    # Orange presets first, in the order above, then pi-Stomp's NAM board and the rest.
    boards.sort(key=lambda b: (orange.index(b) if b in orange else len(orange) + (0 if b.startswith("NAM") else 1),
                               b.lower()))
    bank = {"title": "piStompOrange", "pedalboards": [
        {"bundle": os.path.join(pedalboards, b), "title": board_title(os.path.join(pedalboards, b))} for b in boards]}
    json.dump([bank], open(os.path.join(data, "banks.json"), "w"), indent=2)
    first = os.path.join(pedalboards, "Orange_Crunch.pedalboard" if "Orange_Crunch.pedalboard" in boards
                         else boards[0]) if boards else ""
    json.dump({"bank": -2, "pedalboard": first, "supportsDividers": True}, open(os.path.join(data, "last.json"), "w"))
    print("Bank with %d boards; power-on board: %s" % (len(boards), os.path.basename(first)))


if __name__ == "__main__":
    main()
