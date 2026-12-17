#!/usr/bin/env python3
"""Build-time content tuning for the Orange Pi Zero 3 (4x Cortex-A53).

1. NAM plugin: default Quality 0.25, so NAM A2 captures run as A2-Lite.
2. NAM models: classify by size. A1 "standard" captures are too heavy for this CPU;
   they move to a separate folder so nobody loads one by accident.
3. Factory NAM boards point at "NAM Models/Tone3000/_current.nam", the amp the app sets.
   Until you pick one from TONE3000, it is a light capture from the bundled collection.
4. One bank with every board, NAM first; the NAM board loads at power-on.
"""
import argparse
import json
import os
import re
import urllib.parse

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
    heavy = os.path.join(nam_root, "A1 Standard - too heavy for this board")
    lights, moved = [], 0
    for root, dirs, files in os.walk(nam_root):
        if root.startswith(heavy):
            continue
        for fn in files:
            if not fn.lower().endswith(".nam"):
                continue
            p = os.path.join(root, fn)
            if os.path.islink(p):
                continue
            c = model_class(p)
            if c == "standard":
                os.makedirs(heavy, exist_ok=True)
                os.replace(p, os.path.join(heavy, fn))
                moved += 1
            elif c in ("light", "a2"):
                lights.append(p)
    print("NAM models: %d light/A2 kept, %d standard moved aside" % (len(lights), moved))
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
    point_boards_at_current(pedalboards)

    boards = [b for b in sorted(os.listdir(pedalboards)) if b.endswith(".pedalboard") and b != "default.pedalboard"]
    boards.sort(key=lambda b: (0 if b.startswith("NAM") else 1, b.lower()))
    bank = {"title": "piStompOrange", "pedalboards": [
        {"bundle": os.path.join(pedalboards, b), "title": board_title(os.path.join(pedalboards, b))} for b in boards]}
    json.dump([bank], open(os.path.join(data, "banks.json"), "w"), indent=2)
    first = os.path.join(pedalboards, boards[0]) if boards else ""
    json.dump({"bank": -2, "pedalboard": first, "supportsDividers": True}, open(os.path.join(data, "last.json"), "w"))
    print("Bank with %d boards; power-on board: %s" % (len(boards), os.path.basename(first)))


if __name__ == "__main__":
    main()
