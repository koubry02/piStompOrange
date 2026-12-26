#!/usr/bin/env python3
"""Build-time content tuning for the Orange Pi Zero 3 (4x Cortex-A53).

1. NAM plugin: default Quality 0.25, so NAM A2 captures run as A2-Lite.
2. NAM models: classify by size. A1 "standard" captures are too heavy for this CPU and are
   deleted (about 100 MB): the app's Starter amps and TONE3000 bring A2 captures instead.
3. The factory presets (usr/lib/pso/presets, written by scripts/presets/make_presets.py) replace every other
   board; their NAM block plays "NAM Models/Tone3000/_current.nam" (the amp the app sets; until you pick one, a
   light capture from the bundled collection) and their IR loader the built-in cab IR (cabir.py).
4. One bank with the factory presets in order; Orange Crunch loads at power-on.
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
import cabir  # noqa: E402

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


FACTORY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "presets")
# 1960 4x12 IRs from VeJa's British 1960A bundle, for the IR loader (the plugin itself breaks from its second copy
# on): five mics, from bright and close to warm.
IRS_1960 = {"1960 4x12 SM57.wav": "Shure_SM57/Marshall1960A-G12Ms-SM57-CapEdge-0in.wav",
            "1960 4x12 SM57 cap.wav": "Shure_SM57/Marshall1960A-G12Ms-SM57-Cap-1in.wav",
            "1960 4x12 U87.wav": "Neumann_U87/Marshall1960A-G12Ms-U87-CapEdge-1in.wav",
            "1960 4x12 C414.wav": "AKG_C414B_ULS/Marshall1960A-G12Ms-C414-CapEdge-3in.wav",
            "1960 4x12 R121.wav": "Royer_R121/Marshall1960A-G12Ms-R121-Cone-2in.wav"}


def install_factory(pedalboards, user_files, data, src=FACTORY, lv2=None):
    """The factory presets (scripts/presets/make_presets.py) in place of every other preset, the Empty one aside:
    the boards the plugin bundle brings are removed. Each file a preset loads is linked in from user-files (the NAM
    block plays Tone3000/_current.nam, the IR loader the built-in cab IR, made here). Tags go to pso-presets.json."""
    meta = json.load(open(os.path.join(src, "factory.json"), encoding="utf-8"))
    for b in os.listdir(pedalboards):
        if b.endswith(".pedalboard") and b != emptyboard.NAME:
            shutil.rmtree(os.path.join(pedalboards, b), ignore_errors=True)
    emptyboard.write_default(pedalboards)
    irs = os.path.join(user_files, "Speaker Cabinets IRs", "piStompOrange")
    for name, stages in cabir.CABS.items():
        cabir.write(os.path.join(irs, name), stages)
    # the bundle comes as a Debian package (/usr/lib/lv2) or in the plugin tarball (~/.lv2)
    roots = [r for r in (lv2, "/usr/lib/lv2", "/usr/local/lib/lv2") if r]
    for name, rel in IRS_1960.items():
        src_ir = next((os.path.join(r, "veja-1960-cab.lv2", "IR", rel) for r in roots
                       if os.path.isfile(os.path.join(r, "veja-1960-cab.lv2", "IR", rel))), None)
        if src_ir:
            shutil.copyfile(src_ir, os.path.join(irs, name))
        else:
            print("WARNING: %s: not in %s" % (name, ", ".join(roots)), file=sys.stderr)
    for name in meta["order"]:
        dst = os.path.join(pedalboards, name)
        shutil.copytree(os.path.join(src, name), dst)
        for rel, target in (meta.get("links") or {}).get(name, {}).items():
            link = os.path.join(dst, rel)
            if os.path.lexists(link):
                os.remove(link)
            os.symlink(os.path.join("../../../user-files", target), link)
            if not os.path.exists(link):
                print("WARNING: %s: %s is missing" % (name, target))
    mpath = os.path.join(data, "pso-presets.json")
    try:
        m = json.load(open(mpath, encoding="utf-8"))
    except (OSError, ValueError):
        m = {}
    m["tags"] = {**(m.get("tags") or {}), **meta["tags"]}
    json.dump(m, open(mpath, "w", encoding="utf-8"), indent=1)
    print("Factory presets: %d" % len(meta["order"]))
    return meta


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
    meta = install_factory(pedalboards, user_files, data, lv2=os.path.join(a.home, ".lv2"))
    emptyboard.ensure(pedalboards)   # to start from scratch; listed last, never saved over

    boards = [b for b in meta["order"] if os.path.isdir(os.path.join(pedalboards, b))]
    bank = {"title": "piStompOrange", "pedalboards": [
        {"bundle": os.path.join(pedalboards, b), "title": board_title(os.path.join(pedalboards, b))} for b in boards]}
    json.dump([bank], open(os.path.join(data, "banks.json"), "w"), indent=2)
    first = os.path.join(pedalboards, meta["power_on"] if meta["power_on"] in boards else boards[0]) if boards else ""
    json.dump({"bank": -2, "pedalboard": first, "supportsDividers": True}, open(os.path.join(data, "last.json"), "w"))
    print("Bank with %d presets; power-on preset: %s" % (len(boards), os.path.basename(first)))


if __name__ == "__main__":
    main()
