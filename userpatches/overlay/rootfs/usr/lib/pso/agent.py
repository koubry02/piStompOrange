#!/usr/bin/env python3
"""piStompOrange agent.

* HTTP API on port 8090 for the Android app (status, presets, models, settings).
* Bluetooth LE: the pedal advertises itself, its Wi-Fi name and live status, and takes
  preset changes and Wi-Fi on/off with Wi-Fi switched off ("stage mode").
* Dropout guard: watches JACK for xruns and feeds the self-tuning buffer (tune.py).
"""
import hmac
import glob
import json
import os
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "/usr/lib/pso")
import tune  # noqa: E402
import leds  # noqa: E402
import midi  # noqa: E402
import emptyboard  # noqa: E402
import looper_ctl  # noqa: E402
import jam_ctl  # noqa: E402
import tonematch_ctl  # noqa: E402
import xruntrace  # noqa: E402

TRACE = xruntrace.Trace()   # what was going on at each dropout
from board import Board, http_json  # noqa: E402

API_PORT = 8090
MODUI = "http://127.0.0.1"
HOME = "/home/pistomp"
DATA = HOME + "/data"
USER_FILES = DATA + "/user-files"
PEDALBOARDS = DATA + "/.pedalboards"
EMPTY = emptyboard.path_in(PEDALBOARDS)   # the Empty preset: always there, never saved over
T3K_DIR = USER_FILES + "/NAM Models/Tone3000"
T3K_IR_DIR = USER_FILES + "/Speaker Cabinets IRs/Tone3000"
CONF = "/etc/pso/pso.conf"
EDITABLE = {"PSO_WIFI_MODE", "PSO_AP_SSID", "PSO_AP_PSK", "PSO_AP_BAND", "PSO_AP_CHANNEL",
            "PSO_CLIENT_SSID", "PSO_CLIENT_PSK", "PSO_CLIENT_SSID_2", "PSO_CLIENT_PSK_2",
            "PSO_CLIENT_SSID_3", "PSO_CLIENT_PSK_3", "PSO_BUFFER", "PSO_AUDIO_DEVICE", "PSO_LEDS", "PSO_COUNTRY"}

SERVICE_UUID = "7a3b0001-5d1e-4c8e-9b3a-2f0c1d5e7a10"
STATUS_UUID = "7a3b0002-5d1e-4c8e-9b3a-2f0c1d5e7a10"
PRESETS_UUID = "7a3b0003-5d1e-4c8e-9b3a-2f0c1d5e7a10"
COMMAND_UUID = "7a3b0004-5d1e-4c8e-9b3a-2f0c1d5e7a10"
WIFI_UUID = "7a3b0005-5d1e-4c8e-9b3a-2f0c1d5e7a10"      # hotspot name and password, paired phones only
BLE_PAIR_SECONDS = 180    # a new phone can pair only this long after the pedal is switched on

XRUN_RE = re.compile(r"xrun|was not finished|Process error", re.I)
GRACE_AFTER_START = 90       # s: start-up and board-load dropouts are expected
GRACE_AFTER_LOAD = 20
FAIL_WINDOW = 15 * 60        # s
FAIL_COUNT = 3               # dropouts in the window -> step to a safer buffer

LOCK = threading.Lock()
BOARD = None
# One preset load at a time, and the stereo fix after it runs under the same lock (Board.busy), so a
# fix meant for one preset never lands in the next. Quick taps: the newest pick wins (LOAD_SEQ).
LOAD_LOCK = threading.RLock()
LOAD_SEQ = [0]
PAIR_UNTIL = 0.0          # Bluetooth pairing window (phone audio), set from the app
BLE_PAIR_UNTIL = 0.0      # pairing window for the app after power-on (needs someone at the pedal)


MIDI_PAIR_UNTIL = 0.0     # while the pedal connects to a Bluetooth MIDI controller that asks to pair


def pairing_open():
    return time.time() < max(PAIR_UNTIL, BLE_PAIR_UNTIL, MIDI_PAIR_UNTIL)
LEDS = None
STATE = {"xruns_total": 0, "xruns_window": [], "cpu": 0.0, "temp": 0.0, "board": "",
         "board_path": "", "want": "", "last_load": 0.0, "presets": [], "ble": False,
         "last_client": 0.0, "ble_client": False}


def log(*a):
    print("pso-agent:", *a, flush=True)


def identity():
    try:
        for line in open("/etc/pso/identity"):
            if line.startswith("PSO_NAME="):
                return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return "piStomp"


def sh(cmd, timeout=10):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


# ------------------------------------------------------------------ mod-ui
def modui_get(path, timeout=5):
    with urllib.request.urlopen(MODUI + path, timeout=timeout) as r:
        return json.loads(r.read().decode() or "null")


def modui_text(path, timeout=5):
    """mod-ui answers some calls with a bare string (/pedalboard/current: the bundle path, not JSON)."""
    with urllib.request.urlopen(MODUI + path, timeout=timeout) as r:
        t = r.read().decode().strip()
    if t.startswith('"'):
        try:
            return json.loads(t)
        except ValueError:
            pass
    return t


def plain_error(e):
    """What the app shows when an action fails: words for the usual cases, not Python's."""
    r = getattr(e, "reason", e)
    if isinstance(r, ConnectionRefusedError):
        return "The pedal's sound engine isn't running. Wait a minute, or restart the pedal."
    if isinstance(r, (TimeoutError, socket.timeout)):
        return "The pedal's sound engine didn't answer in time. Try again."
    return str(e)


def modui_post(path, fields, timeout=30):
    data = urllib.parse.urlencode(fields).encode()
    with urllib.request.urlopen(urllib.request.Request(MODUI + path, data=data), timeout=timeout) as r:
        return json.loads(r.read().decode() or "null")


def is_empty(bundle):
    return os.path.realpath((bundle or "").rstrip("/")) == os.path.realpath(EMPTY)


def refresh_presets():
    """Preset order = our bank (NAM first), then any boards the user made, then Empty (marked `empty`)."""
    try:
        if os.path.isdir(PEDALBOARDS) and emptyboard.ensure(PEDALBOARDS, "pistomp"):
            log("Empty preset written")
    except OSError as e:
        log("Empty preset: %s" % e)
    order = []
    try:
        for bank in json.load(open(DATA + "/banks.json")):
            order += [p["bundle"] for p in bank.get("pedalboards", [])]
    except (OSError, ValueError):
        pass
    try:
        boards = modui_get("/pedalboard/list")
    except Exception:  # noqa: BLE001
        return
    boards = [b for b in boards if b.get("bundle") and not b.get("broken")
              and os.path.basename(b["bundle"].rstrip("/")) != emptyboard.DEFAULT]   # mod-ui's fallback
    rank = {b: i for i, b in enumerate(order)}
    boards.sort(key=lambda b: (is_empty(b["bundle"]), rank.get(b["bundle"], 10_000), b.get("title", "").lower()))
    with LOCK:
        STATE["presets"] = [dict({"i": i, "title": b.get("title") or os.path.basename(b["bundle"]), "bundle": b["bundle"]},
                                 **({"empty": True} if is_empty(b["bundle"]) else {})) for i, b in enumerate(boards)]


def current_board():
    try:
        path = modui_text("/pedalboard/current")
    except Exception:  # noqa: BLE001
        return
    with LOCK:
        played = path if path and STATE["board_path"] and path != STATE["board_path"] else None
        if path and path != STATE["board_path"]:
            STATE["board_path"] = path
            STATE["last_load"] = time.time()
            mark("t_sound")  # first preset playing after boot
        title = next((p["title"] for p in STATE["presets"] if p["bundle"] == path), None)
        STATE["board"] = title or (os.path.basename(path or "").replace(".pedalboard", ""))
    if played:
        count_play(played)


def count_play(path):
    """Most played sorting: one more for a preset each time it starts (not the one at power on)."""
    try:
        with META_LOCK:
            m = read_meta()
            name = os.path.basename(path.rstrip("/"))
            m["plays"][name] = int(m["plays"].get(name, 0)) + 1
            write_meta(m, sync=False)   # a lost count is no loss; no disk flush while playing
    except (OSError, ValueError, TypeError):
        pass


def load_bundle(path):
    """Load a preset folder and wait until mod-ui has it all, holding LOAD_LOCK.
    mod-ui's load only adds: the old preset's effects and cables stay (still playing, under the new
    chain) unless the board is cleared first, as mod-ui's own editor does with /reset before every load."""
    with LOAD_LOCK:
        STATE["last_load"] = time.time()
        gen = BOARD.load_gen if BOARD else 0
        modui_get("/reset", timeout=30)
        res = modui_post("/pedalboard/load_bundle/", {"bundlepath": path, "isDefault": "0"})
        if BOARD:
            BOARD.wait_loaded(gen, 15)
        current_board()
        return res


def load_preset(i, wait=True):
    """wait=False (footswitches): the pick counts now, the load runs on its own thread."""
    with LOCK:
        presets = list(STATE["presets"])
        if not 0 <= i < len(presets):
            return False
        LOAD_SEQ[0] += 1
        seq = LOAD_SEQ[0]
        STATE["want"] = presets[i]["bundle"]
    if not wait:
        threading.Thread(target=_load_picked, args=(seq, presets[i]["bundle"]), daemon=True).start()
        return True
    return _load_picked(seq, presets[i]["bundle"])


def _load_picked(seq, bundle):
    if not LOAD_LOCK.acquire(timeout=60):
        return False
    try:
        if seq != LOAD_SEQ[0]:
            return True                     # a newer pick came in while waiting: that one loads
        res = load_bundle(bundle)
        return bool(res and res.get("ok"))
    finally:
        with LOCK:
            if seq == LOAD_SEQ[0]:
                STATE["want"] = ""
        LOAD_LOCK.release()


def step_preset(delta, wait=True):
    """Next/previous preset: through the setlist in use, else through every preset. Steps on from
    the preset on its way, so three quick presses move three presets."""
    with LOCK:
        presets = list(STATE["presets"])
        path = STATE["want"] or STATE["board_path"]
    if not presets:
        return False
    meta = read_meta()
    order = [p["i"] for p in presets if not p.get("empty")] or [p["i"] for p in presets]
    use = next((s for s in meta["setlists"] if s["name"] == meta.get("active")), None)
    if use:
        by_name = {os.path.basename(p["bundle"]): p["i"] for p in presets}
        in_list = [by_name[b] for b in use["bundles"] if b in by_name]
        if in_list:
            order = in_list
    cur = next((p["i"] for p in presets if p["bundle"] == path), -1)
    pos = order.index(cur) if cur in order else (-1 if delta > 0 else 0)
    return load_preset(order[(pos + delta) % len(order)], wait)


# ------------------------------------------------------------------ preset library
# Tags and setlists live next to the boards, keyed by bundle folder name (stays the same when a
# board is saved again; an imported board gets its own name).
META = DATA + "/pso-presets.json"
META_LOCK = threading.Lock()
TAG_RE = re.compile(r"[^\w &'+-]", re.U)


def read_meta():
    try:
        m = json.load(open(META))
    except (OSError, ValueError):
        m = {}
    tags = m.get("tags") if isinstance(m.get("tags"), dict) else {}
    lists = [s for s in m.get("setlists", []) if isinstance(s, dict) and s.get("name")]
    for s in lists:
        s["bundles"] = [b for b in s.get("bundles", []) if isinstance(b, str)]
    plays = m.get("plays") if isinstance(m.get("plays"), dict) else {}
    order = [b for b in m.get("order", []) if isinstance(b, str)]
    return {"tags": tags, "setlists": lists, "active": m.get("active") or "", "plays": plays, "order": order}


def write_meta(m, sync=True):
    tmp = META + ".part"
    with open(tmp, "w") as f:
        json.dump(m, f, indent=1)
    os.replace(tmp, META)
    if sync:
        os.sync()
    try:
        shutil.chown(META, "pistomp", "pistomp")
    except (OSError, LookupError):
        pass


def clean_tags(tags):
    out = []
    for t in tags or []:
        t = TAG_RE.sub("", str(t)).strip()[:24]
        if t and t.lower() not in [o.lower() for o in out]:
            out.append(t)
    return out[:8]


def preset_meta_action(path, p):
    with META_LOCK:
        m = read_meta()
        if path == "/api/preset/tags":
            name = os.path.basename(p["bundle"].rstrip("/"))
            tags = clean_tags(p.get("tags"))
            if tags:
                m["tags"][name] = tags
            else:
                m["tags"].pop(name, None)
        elif path == "/api/setlist/save":
            name = str(p.get("name") or "").strip()[:40]
            if not name:
                raise ValueError("a setlist needs a name")
            entry = {"name": name, "bundles": [os.path.basename(b.rstrip("/")) for b in p.get("bundles") or []][:200]}
            old = str(p.get("old") or name)
            # a rename onto another list's name must not wipe that list: the moved one gets a number
            others = {s["name"].lower() for s in m["setlists"] if s["name"] != old}
            if name != old and name.lower() in others:
                n = 2
                while ("%s %d" % (name, n)).lower() in others:
                    n += 1
                name = entry["name"] = "%s %d" % (name, n)
            m["setlists"] = [s for s in m["setlists"] if s["name"] not in (old, name)] + [entry]
            if m["active"] == old:
                m["active"] = name
            write_meta(m)
            return {"ok": True, "name": name}
        elif path == "/api/setlist/remove":
            m["setlists"] = [s for s in m["setlists"] if s["name"] != p.get("name")]
            if m["active"] == p.get("name"):
                m["active"] = ""
        elif path == "/api/preset/order":
            m["order"] = [os.path.basename(b.rstrip("/")) for b in p.get("bundles") or [] if isinstance(b, str)][:500]
        elif path == "/api/setlist/use":
            name = str(p.get("name") or "")
            m["active"] = name if any(s["name"] == name for s in m["setlists"]) else ""
        else:
            raise KeyError(path)
        write_meta(m)
    return {"ok": True}


def delete_preset(bundle):
    """A preset off the pedal, with its tags, its place in setlists and in the player's own order. Not the one
    playing (pick another first) and never Empty."""
    bundle = str(bundle or "")
    with LOCK:
        known = [p for p in STATE["presets"] if p["bundle"] == bundle]
        cur = STATE["board_path"]
    if not known:
        raise ValueError("that preset isn't on the pedal any more")
    if is_empty(bundle):
        raise ValueError("Empty is always there, to start from scratch")
    if bundle.rstrip("/") == str(cur).rstrip("/"):
        raise ValueError("it's playing now: pick another preset first")
    modui_get("/pedalboard/remove/?bundlepath=" + urllib.parse.quote(bundle), timeout=15)
    name = os.path.basename(bundle.rstrip("/"))
    with META_LOCK:
        m = read_meta()
        m["tags"].pop(name, None)
        for sl in m["setlists"]:
            sl["bundles"] = [b for b in sl.get("bundles", []) if b != name]
        m["order"] = [b for b in m.get("order", []) if b != name]
        write_meta(m)
    os.sync()
    refresh_presets()
    return {"ok": True, "deleted": known[0].get("title", name)}


def presets_listing():
    m = read_meta()
    with LOCK:
        presets = [dict(p) for p in STATE["presets"]]
        cur = STATE["board_path"]
    for p in presets:
        p["tags"] = m["tags"].get(os.path.basename(p["bundle"]), [])
        p["plays"] = int(m["plays"].get(os.path.basename(p["bundle"]), 0) or 0)
        try:
            p["mtime"] = int(os.stat(p["bundle"] + "/manifest.ttl").st_mtime)
        except OSError:
            p["mtime"] = 0
    return {"current": cur, "presets": presets, "setlists": m["setlists"], "active": m["active"], "order": m["order"]}


def _user_rel(path):
    """A path inside user-files, relative to it (None for anything else)."""
    real = os.path.realpath(path)
    top = os.path.realpath(USER_FILES)
    if real.startswith(top + os.sep) and os.path.isfile(real):
        return os.path.relpath(real, top)
    return None


def _title_of(texts):
    """The preset's name, as mod-ui wrote it in its .ttl (doap:name)."""
    for t in texts:
        m = re.search(r'doap:name\s+"((?:[^"\\]|\\.)*)"', t)
        if m:
            return m.group(1).replace('\\"', '"')
    return ""


def export_presets(bundles):
    """A zip of preset bundles (scenes are inside each one), their tags, and the amp models and
       cabinet files they use. A model the preset points at (even through _current.nam) goes in
       under user-files/ with its real name, so the preset sounds the same on another pedal."""
    import io
    import zipfile
    from urllib.parse import unquote
    m = read_meta()
    with LOCK:
        known = {p["bundle"] for p in STATE["presets"]}
    buf = io.BytesIO()
    names, links, files = [], {}, set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for b in bundles:
            if b not in known or not os.path.isdir(b):
                continue
            name = os.path.basename(b.rstrip("/"))
            names.append(name)
            for root, dirs, fns in os.walk(b):
                for d in list(dirs):            # a linked folder: its files go in as they are
                    if os.path.islink(os.path.join(root, d)):
                        fns.append(d)
                        dirs.remove(d)
                for fn in fns:
                    full = os.path.join(root, fn)
                    arc = os.path.join(name, os.path.relpath(full, b))
                    rel = _user_rel(full) if os.path.islink(full) else None
                    if rel:
                        links[arc] = rel
                        files.add(rel)
                        continue
                    if os.path.isdir(full):
                        for r2, _, f2 in os.walk(full, followlinks=True):
                            for g in f2:
                                z.write(os.path.join(r2, g), os.path.join(arc, os.path.relpath(os.path.join(r2, g), full)))
                        continue
                    if not os.path.isfile(full):
                        continue
                    z.write(full, arc)
                    if fn.endswith(".ttl"):
                        try:
                            text = unquote(open(full, encoding="utf-8", errors="replace").read())
                        except OSError:
                            continue
                        for p in re.findall(re.escape(USER_FILES) + r"/[^\"<>\n]+", text):
                            rel = _user_rel(p)
                            if rel:
                                files.add(rel)
        for rel in sorted(files):
            z.write(os.path.join(USER_FILES, rel), "user-files/" + rel)
        z.writestr("pso-presets.json", json.dumps({
            "tags": {n: m["tags"][n] for n in names if n in m["tags"]}, "links": links, "files": sorted(files)}))
    if not names:
        raise ValueError("no presets to export")
    return buf.getvalue()


# ------------------------------------------------------------------ amp captures and cabinet files
# The folders the app manages, the kind of file each holds (what the app shows) and the endings it keeps.
FILE_KINDS = (("NAM Models", "amp", (".nam", ".aidax", ".json")), ("Aida DSP Models", "amp", (".aidax", ".json")),
              ("Speaker Cabinets IRs", "cab", (".wav",)), ("Reverb IRs", "reverb", (".wav",)))


def _sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _file_users():
    """Which presets use which file: {rel path in user-files: [preset titles]}."""
    return {rel: [t for _, t in bs] for rel, bs in _file_bundles().items()}


def _file_bundles():
    """{rel path in user-files: [(bundle, title)]}. A preset uses a file it names in its .ttl, or links to
    (a factory board's default.nam goes through _current.nam to the real one)."""
    from urllib.parse import unquote
    with LOCK:
        presets = [(p["bundle"], p.get("title") or os.path.basename(p["bundle"])) for p in STATE["presets"]]
    users = {}
    for bundle, title in presets:
        found = set()
        for root, dirs, fns in os.walk(bundle):
            for fn in fns + [d for d in dirs if os.path.islink(os.path.join(root, d))]:
                full = os.path.join(root, fn)
                if os.path.islink(full):
                    rel = _user_rel(full)
                    if rel:
                        found.add(rel)
                elif fn.endswith(".ttl"):
                    try:
                        text = unquote(open(full, encoding="utf-8", errors="replace").read())
                    except OSError:
                        continue
                    for path in re.findall(re.escape(USER_FILES) + r"/[^\"<>\n]+", text):
                        rel = _user_rel(path)
                        if rel:
                            found.add(rel)
        for rel in found:
            users.setdefault(rel, []).append((bundle, title))
    return users


def user_files():
    """The amp captures and cabinet files on the pedal, with their size, the presets that use them and which
    one is the default amp (_current.nam)."""
    users = _file_users()
    cur = _user_rel(os.path.join(USER_FILES, "NAM Models", "Tone3000", "_current.nam"))
    out = []
    for top, kind, ends in FILE_KINDS:
        base = os.path.join(USER_FILES, top)
        for root, dirs, fns in os.walk(base):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            for fn in fns:
                full = os.path.join(root, fn)
                if fn.startswith(".") or fn == "_current.nam" or os.path.islink(full) or not fn.lower().endswith(ends):
                    continue
                rel = os.path.relpath(full, USER_FILES)
                try:
                    st = os.stat(full)
                except OSError:
                    continue
                folder = os.path.relpath(root, base)
                out.append({"path": rel, "name": os.path.splitext(fn)[0], "kind": kind, "top": top,
                            "folder": "" if folder == "." else folder, "size": st.st_size, "mtime": int(st.st_mtime),
                            "presets": sorted(users.get(rel, []), key=str.lower), "current": rel == cur})
    out.sort(key=lambda f: (f["kind"], f["path"].lower()))
    return {"files": out}


def _managed(rel):
    """The real path of one of the app's amp or cabinet files, or None (a link, another kind, outside)."""
    full = os.path.realpath(os.path.join(USER_FILES, str(rel)))
    for t, _, ends in FILE_KINDS:
        top = os.path.realpath(os.path.join(USER_FILES, t))
        if (full.startswith(top + os.sep) and os.path.isfile(full) and full.lower().endswith(ends)
                and not os.path.islink(os.path.join(USER_FILES, str(rel)))):
            return full
    return None


def rename_user_file(rel, new_name):
    """Renames a file in its folder and points every preset that uses it at the new name: the paths in its
    .ttl and scene files (as written, plain or %-encoded), its links, and _current.nam. The preset playing is
    loaded again so the editor holds the new path; with unsaved changes it is refused instead."""
    from urllib.parse import quote, unquote
    old = _managed(rel)
    if not old:
        raise ValueError("not one of the pedal's amp or cabinet files")
    ext = os.path.splitext(old)[1]
    base = re.sub(r"[^A-Za-z0-9 ._()+-]", "_", os.path.basename(str(new_name or ""))).strip(" .")
    if base.lower().endswith(ext.lower()):
        base = base[:-len(ext)].rstrip(" .")
    if not base:
        raise ValueError("the new name is empty")
    new = os.path.join(os.path.dirname(old), base[:120] + ext)
    if new == old:
        return {"ok": True, "path": rel, "presets": [], **user_files()}
    if os.path.lexists(new):
        raise ValueError("there's already a file called %s there" % os.path.basename(new))
    top = os.path.realpath(USER_FILES)
    old_rel, new_rel = os.path.relpath(old, top), os.path.relpath(new, top)
    using = _file_bundles().get(old_rel, [])
    cur_link = os.path.join(USER_FILES, "NAM Models", "Tone3000", "_current.nam")
    is_current = os.path.realpath(cur_link) == old
    with LOCK:
        playing = STATE.get("board_path")
    hit_playing = any(b == playing for b, _ in using)
    if hit_playing and getattr(BOARD, "edited", False):
        title = next(t for b, t in using if b == playing)
        raise ValueError("%s is playing with unsaved changes: save it or load it again first" % title)

    os.rename(old, new)
    if is_current:
        tmp = cur_link + ".new"
        if os.path.lexists(tmp):
            os.remove(tmp)
        os.symlink(os.path.relpath(new, os.path.dirname(cur_link)), tmp)
        os.replace(tmp, cur_link)
    real_users = os.path.realpath(USER_FILES)
    token = re.compile("(?:%s|%s)/[^\"<>\n]+" % (re.escape(USER_FILES), re.escape(real_users)))

    def swap(m):
        t = m.group(0)
        if os.path.realpath(unquote(t)) != old:
            return t
        # the same spelling as before: the folder part as written, the new name encoded the way the old one was
        head = t[:len(t) - len(t.rsplit("/", 1)[1])]
        return head + (quote(os.path.basename(new)) if "%" in t else os.path.basename(new))

    for bundle, _ in using:
        for root, dirs, fns in os.walk(bundle):
            for fn in fns + [d for d in dirs if os.path.islink(os.path.join(root, d))]:
                full = os.path.join(root, fn)
                if os.path.islink(full):
                    target = os.readlink(full)
                    # a link straight at the file (a link through _current.nam already follows it)
                    if os.path.realpath(os.path.join(root, target)) == old:
                        fixed = os.path.join(os.path.dirname(target), os.path.basename(new))
                        tmp = full + ".pso-new"
                        os.symlink(fixed, tmp)
                        os.replace(tmp, full)
                elif fn.endswith((".ttl", ".json")):
                    try:
                        text = open(full, encoding="utf-8").read()
                    except (OSError, UnicodeDecodeError):
                        continue
                    out = token.sub(swap, text)
                    if out != text:
                        with open(full + ".pso-new", "w", encoding="utf-8") as f:
                            f.write(out)
                        os.replace(full + ".pso-new", full)
    os.sync()
    # The check: every preset that used the old name uses the new one now.
    now = {b for b, _ in _file_bundles().get(new_rel, [])}
    missed = [t for b, t in using if b not in now]
    if hit_playing or (is_current and playing):
        try:
            load_bundle(playing)
        except Exception as e:  # noqa: BLE001
            log("reload after rename:", e)
    return {"ok": True, "path": new_rel, "presets": sorted((t for _, t in using), key=str.lower), "missed": missed,
            **user_files()}


def remove_user_files(paths):
    """Deletes files from the managed folders. The default amp stays (the factory presets play it): another
    one is made the default first. A folder emptied by it goes too (not the top folders)."""
    cur = _user_rel(os.path.join(USER_FILES, "NAM Models", "Tone3000", "_current.nam"))
    tops = {os.path.realpath(os.path.join(USER_FILES, t)): ends for t, _, ends in FILE_KINDS}
    removed, kept = [], []
    for rel in paths or []:
        full = os.path.realpath(os.path.join(USER_FILES, str(rel)))
        inside = next((t for t in tops if full.startswith(t + os.sep)), None)
        if (not inside or not os.path.isfile(full) or os.path.islink(os.path.join(USER_FILES, str(rel)))
                or not full.lower().endswith(tops[inside])):
            kept.append({"path": rel, "why": "not one of the pedal's amp or cabinet files"})
            continue
        if os.path.relpath(full, os.path.realpath(USER_FILES)) == cur:
            kept.append({"path": rel, "why": "it's the default amp; make another one the default first"})
            continue
        os.remove(full)
        removed.append(rel)
        d = os.path.dirname(full)
        while d not in tops and d.startswith(inside + os.sep):
            try:
                os.rmdir(d)              # only when empty
            except OSError:
                break
            d = os.path.dirname(d)
    os.sync()
    return {"ok": True, "removed": removed, "kept": kept, **user_files()}


IMPORT_ZIP = DATA + "/.pso-import.zip"


def _open_import(data):
    import io
    import zipfile
    try:
        z = zipfile.ZipFile(io.BytesIO(data) if data is not None else IMPORT_ZIP)
    except (zipfile.BadZipFile, OSError):
        raise ValueError("that file isn't a preset zip") from None
    members = [i for i in z.infolist() if not i.is_dir()]
    if sum(i.file_size for i in members) > 600 * 1024 * 1024:
        raise ValueError("that zip is too big")
    meta = {}
    if "pso-presets.json" in z.namelist():
        try:
            meta = json.loads(z.read("pso-presets.json")) or {}
        except ValueError:
            meta = {}
    groups, extra = {}, {}
    for i in members:
        parts = [s for s in i.filename.replace("\\", "/").split("/") if s not in ("", ".")]
        if ".." in parts:
            continue
        if parts and parts[0] == "user-files" and len(parts) > 1:
            extra["/".join(parts[1:])] = i
            continue
        top = next((k for k, s in enumerate(parts[:-1]) if s.endswith(".pedalboard")), None)
        if top is None:
            continue
        groups.setdefault(parts[top], []).append((i, "/".join(parts[top:])))
    if not groups:
        raise ValueError("no presets in that zip")
    return z, meta, groups, extra


def _same_file(path, z, info):
    import hashlib
    if not os.path.isfile(path) or os.path.getsize(path) != info.file_size:
        return False
    h1, h2 = hashlib.sha256(), hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h1.update(chunk)
    with z.open(info) as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h2.update(chunk)
    return h1.digest() == h2.digest()


def _file_states(z, extra):
    """Each model or cabinet file in the zip: new here, the same as the one here, or different."""
    out = {}
    for rel, info in extra.items():
        dest = os.path.join(USER_FILES, rel)
        out[rel] = "new" if not os.path.exists(dest) else ("same" if _same_file(dest, z, info) else "different")
    return out


def _free_name(rel, z, info):
    """'NAM Models/x.nam' taken by another file: 'NAM Models/x (2).nam', or the copy brought in before."""
    stem, ext = os.path.splitext(rel)
    n = 2
    while os.path.exists(os.path.join(USER_FILES, "%s (%d)%s" % (stem, n, ext))):
        if _same_file(os.path.join(USER_FILES, "%s (%d)%s" % (stem, n, ext)), z, info):
            break
        n += 1
    return "%s (%d)%s" % (stem, n, ext)


def import_preview(data):
    """What an import would do, before it does it. The zip is kept until the import (or the next one)."""
    z, meta, groups, extra = _open_import(data)
    with LOCK:
        have = {(p.get("title") or "").strip().lower() for p in STATE["presets"]}
    presets = []
    for name, members in sorted(groups.items()):
        texts = [z.read(i).decode("utf-8", "replace") for i, arc in members
                 if arc.endswith(".ttl") and not arc.endswith("manifest.ttl") and arc.count("/") == 1]
        title = _title_of(texts) or name[:-len(".pedalboard")]
        presets.append({"name": name, "title": title, "clash": title.strip().lower() in have})
    states = _file_states(z, extra)
    if data is not None:
        tmp = IMPORT_ZIP + ".part"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, IMPORT_ZIP)
    return {"presets": presets,
            "files": [{"path": k, "state": v} for k, v in sorted(states.items())]}


def import_presets(data=None, mode="keep"):
    """Each .pedalboard folder in the zip goes to mod-ui's installer (it picks a free name). Models and
       cabinet files go into user-files: one already here with other content keeps its name, the new one
       gets a free name, and the preset is pointed at that. mode, for a preset whose name is taken:
       keep (both), replace (the old one goes), skip. data None: the zip kept by import_preview."""
    import io
    import zipfile
    z, meta, groups, extra = _open_import(data)
    tags = meta.get("tags") if isinstance(meta.get("tags"), dict) else {}
    links = meta.get("links") if isinstance(meta.get("links"), dict) else {}
    with LOCK:
        by_title = {}
        for p in STATE["presets"]:
            by_title.setdefault((p.get("title") or "").strip().lower(), p["bundle"])
        cur = STATE["board_path"]
    titles = {}
    for name, members in groups.items():
        texts = [z.read(i).decode("utf-8", "replace") for i, arc in members
                 if arc.endswith(".ttl") and not arc.endswith("manifest.ttl") and arc.count("/") == 1]
        titles[name] = (_title_of(texts) or name[:-len(".pedalboard")]).strip().lower()
    going = [n for n in groups if not (mode == "skip" and titles[n] in by_title)]
    # model and cabinet files first: a preset must find them when it loads
    where = {}
    for rel, state in (_file_states(z, extra).items() if going else ()):
        dest = rel if state != "different" else _free_name(rel, z, extra[rel])
        where[rel] = dest
        if state != "same" and not os.path.exists(os.path.join(USER_FILES, dest)):
            full = os.path.join(USER_FILES, dest)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with z.open(extra[rel]) as src, open(full + ".part", "wb") as out:
                shutil.copyfileobj(src, out)
            os.replace(full + ".part", full)
            try:
                shutil.chown(full, "pistomp", "pistomp")
            except (OSError, LookupError):
                pass
    added, skipped, replaced = [], 0, 0
    for name, members in sorted(groups.items()):
        old = by_title.get(titles[name])
        if old and mode == "skip":
            skipped += 1
            continue
        if old and mode == "replace" and old != cur and not is_empty(old):
            try:
                modui_get("/pedalboard/remove/?bundlepath=" + urllib.parse.quote(old), timeout=15)
                replaced += 1
            except Exception:  # noqa: BLE001  (keep both, then)
                old = None
        else:
            old = None
        one = io.BytesIO()
        with zipfile.ZipFile(one, "w", zipfile.ZIP_DEFLATED) as out:
            for i, arc in members:
                body = z.read(i)
                if arc.endswith(".ttl"):
                    for rel, dest in where.items():
                        if dest != rel:
                            body = body.replace(("user-files/" + rel).encode(), ("user-files/" + dest).encode())
                            body = body.replace(("user-files/" + urllib.parse.quote(rel)).encode(),
                                                ("user-files/" + urllib.parse.quote(dest)).encode())
                out.writestr(arc, body)
        req = urllib.request.Request(MODUI + "/pedalboard/install/", data=one.getvalue(),
                                     headers={"Content-Type": "application/octet-stream"})
        with urllib.request.urlopen(req, timeout=60) as r:
            res = (json.loads(r.read().decode() or "{}") or {}).get("result") or {}
        if not res.get("ok"):
            raise RuntimeError(res.get("error") or "the pedal could not add %s" % name)
        dest = res.get("bundle") or ""
        added.append(dest)
        # the links the preset had to models (mod-ui saves a model as a link inside the preset)
        for arc, rel in links.items():
            if not isinstance(arc, str) or not arc.startswith(name + "/") or rel not in where:
                continue
            inner = arc[len(name) + 1:]
            if ".." in inner.split("/") or not dest:
                continue
            lp = os.path.join(dest, inner)
            target = os.path.join(USER_FILES, where[rel])
            try:
                os.makedirs(os.path.dirname(lp), exist_ok=True)
                if os.path.lexists(lp):
                    os.remove(lp)
                os.symlink(os.path.relpath(target, os.path.dirname(lp)), lp)
            except OSError:
                pass
        if old:   # the new copy takes the old one's place in setlists, and its tags if it brings none
            with META_LOCK:
                mt = read_meta()
                ob, nb = os.path.basename(old), os.path.basename(dest)
                for s in mt["setlists"]:
                    s["bundles"] = [nb if b == ob else b for b in s["bundles"]]
                if ob in mt["tags"]:
                    mt["tags"].setdefault(nb, mt["tags"].pop(ob))
                if ob in mt["plays"]:
                    mt["plays"][nb] = mt["plays"].pop(ob)
                mt["order"] = [nb if b == ob else b for b in mt["order"]]
                write_meta(mt)
        if tags.get(name):
            preset_meta_action("/api/preset/tags", {"bundle": dest, "tags": tags[name]})
    for _ in range(10):          # mod-ui reads its list again in the background
        refresh_presets()
        with LOCK:
            have = {p["bundle"] for p in STATE["presets"]}
        if all(a in have for a in added):
            break
        time.sleep(0.5)
    if data is None:
        try:
            os.remove(IMPORT_ZIP)
        except OSError:
            pass
    os.sync()
    return {"ok": True, "added": len(added), "skipped": skipped, "replaced": replaced,
            "files": len(where)}


def preset_volume(db):
    """One level for the whole preset: every output pair's Out block, then the preset is saved."""
    db = max(-30.0, min(12.0, float(db)))
    outs = [j for j in BOARD.hw_outs() if Board._jack_no(j) % 2 == 1] or ["/graph/playback_1"]
    for j in outs:
        BOARD.set_io(j, {"level": db})
    time.sleep(0.3)
    current_board()
    with LOCK:
        title = STATE["board"]
    modui_post("/pedalboard/save", {"title": title or "Preset", "asNew": "0"})
    os.sync()
    return {"ok": True, "level": db}


def wifi_scan():
    """Networks the pedal can hear, strongest first, for picking home Wi-Fi in the app."""
    nets = {}
    out = sh(["nmcli", "-t", "-e", "yes", "-f", "SSID,SIGNAL,SECURITY,FREQ", "device", "wifi", "list", "--rescan", "yes"], timeout=20)
    for line in out.splitlines():
        parts = re.split(r"(?<!\\):", line)
        if len(parts) < 4:
            continue
        ssid = parts[0].replace("\\:", ":").replace("\\\\", "\\")
        if not ssid:
            continue
        sig = int(parts[1]) if parts[1].isdigit() else 0
        band = "5 GHz" if parts[3].strip().startswith("5") else "2.4 GHz"
        if ssid not in nets or sig > nets[ssid]["signal"]:
            nets[ssid] = {"ssid": ssid, "signal": sig, "secure": parts[2] not in ("", "--"), "band": band}
    if not nets:
        # The hotspot owns the radio: NetworkManager doesn't scan it, the driver may still (ap-force).
        cur = None
        for line in sh(["iw", "dev", "wlan0", "scan", "ap-force"], timeout=20).splitlines():
            line = line.strip()
            if line.startswith("BSS "):
                cur = {"ssid": "", "signal": 0, "secure": False, "band": "2.4 GHz"}
            elif cur is None:
                continue
            elif line.startswith("freq:"):
                cur["band"] = "5 GHz" if line.split()[1].startswith("5") else "2.4 GHz"
            elif line.startswith("signal:"):
                try:   # dBm to a rough 0-100 like nmcli
                    cur["signal"] = int(max(0, min(100, 2 * (float(line.split()[1]) + 100))))
                except ValueError:
                    pass
            elif line.startswith("RSN:") or line.startswith("WPA:"):
                cur["secure"] = True
            elif line.startswith("SSID:"):
                cur["ssid"] = line[5:].strip()
                if cur["ssid"] and (cur["ssid"] not in nets or cur["signal"] > nets[cur["ssid"]]["signal"]):
                    nets[cur["ssid"]] = cur
    own = (tune.read_conf().get("PSO_AP_SSID") or socket.gethostname())
    return {"networks": sorted((n for n in nets.values() if n["ssid"] != own), key=lambda n: -n["signal"])[:30]}


# ------------------------------------------------------------------ status
def read_temp():
    best = 0.0
    for z in os.listdir("/sys/class/thermal") if os.path.isdir("/sys/class/thermal") else []:
        try:
            best = max(best, int(open("/sys/class/thermal/%s/temp" % z).read()) / 1000.0)
        except (OSError, ValueError):
            pass
    return round(best, 1)


def wifi_info():
    mode, ssid, ip = "off", "", ""
    if sh(["systemctl", "is-active", "pso-hotspot.service"]).strip() == "active":
        mode = "hotspot"
        try:
            for line in open("/run/pso/hostapd.conf"):
                if line.startswith("ssid2="):
                    ssid = bytes.fromhex(line[6:].strip()).decode("utf-8", "replace")
        except (OSError, ValueError):
            pass
    out = sh(["nmcli", "-t", "-f", "NAME,DEVICE", "connection", "show", "--active"])
    for line in out.splitlines():
        name, _, dev = line.partition(":")
        if dev == "wlan0" and mode == "off":
            mode = "client"
            ssid = sh(["nmcli", "-g", "802-11-wireless.ssid", "connection", "show", name])
    # wlan0 first, then the cable (end0 on the Zero 3) or anything else with an address.
    addrs = {}
    for line in sh(["ip", "-4", "-o", "addr", "show"]).splitlines():
        m = re.match(r"\d+:\s+(\S+)\s+inet (\d+\.\d+\.\d+\.\d+)", line)
        if m and m.group(1) != "lo":
            addrs.setdefault(m.group(1), m.group(2))
    ip = addrs.get("wlan0") or next(iter(addrs.values()), "")
    return mode, ssid, ip


def hotspot_band():
    """ "5 GHz" or "2.4 GHz": what pso-hotspot really started (5 GHz falls back to 2.4 GHz)."""
    try:
        return open("/run/pso/hotspot-band").read().strip()
    except OSError:
        return ""


def audio_backend():
    info = {}
    try:
        for line in open("/run/pistomp/jack-backend"):
            k, _, v = line.strip().partition("=")
            info[k] = v
    except OSError:
        pass
    return info


def interface_ok(ab=None):
    """Audio runs on the interface and the interface is still plugged in (pulled out, JACK may not notice
    until pso-audio-restart moves it to the stand-in, a few seconds later)."""
    ab = audio_backend() if ab is None else ab
    card = ab.get("CARD_ID", "")
    return ab.get("BACKEND", "alsa") == "alsa" and bool(card) and os.path.exists("/proc/asound/" + card)


def status():
    st = tune.load()
    p, n = tune.LADDER[st["rung"]]
    fixed = tune.fixed_buffer(tune.read_conf())
    if fixed:
        p, n = fixed
    mode, ssid, ip = wifi_info()
    ab = audio_backend()
    now = time.time()
    with LOCK:
        recent = len([t for t in STATE["xruns_window"] if now - t < FAIL_WINDOW])
        s = {
            "name": identity(), "version": open("/etc/pso/version").read().strip()
            if os.path.exists("/etc/pso/version") else "dev",
            "variant": tune.variant(), "kernel": os.uname().release,
            "wifi": mode, "ssid": ssid, "ip": ip, "band": hotspot_band() if mode == "hotspot" else "",
            "period": p, "nperiods": n, "latency_ms": tune.latency_ms(p, n),
            "auto": fixed is None, "pending": st.get("pending"),
            "pending_latency_ms": tune.latency_ms(*tune.LADDER[st["pending"]]) if st.get("pending") is not None else None,
            "xruns": STATE["xruns_total"], "xruns_15m": recent,
            "cpu": STATE["cpu"], "dsp": BOARD.cpu if BOARD and BOARD.connected else None,
            "temp": STATE["temp"],
            "board": STATE["board"], "presets": len(STATE["presets"]),
            "interface": ab.get("CARD_NAME") or ab.get("CARD_ID", ""),
            "interface_ok": interface_ok(ab),
            "ble": STATE["ble"], "join": join_result(),
        }
    return s


def compact_status():
    s = status()
    return {"n": s["name"], "v": s["variant"], "w": s["wifi"], "s": s["ssid"], "ip": s["ip"],
            "l": s["latency_ms"], "b": "%dx%d" % (s["period"], s["nperiods"]), "x": s["xruns_15m"],
            "c": s["cpu"], "t": s["temp"], "pb": s["board"][:24], "i": 1 if s["interface_ok"] else 0,
            "p": s["pending"] is not None, "pw": pairing_open(), "j": s["join"]}


# ------------------------------------------------------------------ guard
def cpu_sampler():
    prev = None
    while True:
        try:
            lines = [l.split() for l in open("/proc/stat") if re.match(r"cpu\d", l)]
            cur = {l[0]: (sum(map(int, l[1:8])), int(l[4]) + int(l[5])) for l in lines}
            if prev:
                loads = []
                for c in ("cpu1", "cpu2", "cpu3"):
                    if c in cur and c in prev:
                        tot = cur[c][0] - prev[c][0]
                        idle = cur[c][1] - prev[c][1]
                        loads.append(100.0 * (tot - idle) / tot if tot else 0.0)
                with LOCK:
                    STATE["cpu"] = round(max(loads) if loads else 0.0, 1)
                    STATE["temp"] = read_temp()
            prev = cur
        except OSError:
            pass
        try:
            TRACE.sample()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2)


def jack_started_at():
    try:
        return float(open("/run/pso-jack-start").read().strip())
    except (OSError, ValueError):
        return time.time()


def guard():
    """Follows the jack journal, counts dropouts, decides buffer changes for the next start."""
    proc = subprocess.Popen(["journalctl", "-u", "jack.service", "-f", "-n", "0", "-o", "short-unix"],
                            stdout=subprocess.PIPE, text=True)
    last_event = 0.0
    last_ev = None
    last_tick = time.time()
    tripped = False

    def tick():
        nonlocal last_tick, tripped
        now = time.time()
        dt, last_tick = now - last_tick, now
        if not interface_ok():
            return                  # no interface (or just pulled out): its dropouts say nothing about the buffer
        with LOCK:
            STATE["xruns_window"] = [t for t in STATE["xruns_window"] if now - t < FAIL_WINDOW]
            recent = len(STATE["xruns_window"])
        st = tune.load()
        if tune.fixed_buffer(tune.read_conf()):
            return
        if recent >= FAIL_COUNT and not tripped:
            tripped = True
            st = tune.on_dropouts(st)
            tune.save(st)
            log("dropouts at rung %d -> next start uses %s" % (st["rung"], st["pending"]))
        elif recent == 0 and now - jack_started_at() > GRACE_AFTER_START:
            tripped = False
            had_pending = st.get("pending") is not None
            st = tune.on_clean(st, dt)
            if st.get("pending") is not None and not had_pending:
                log("2 h clean: will try lower latency %s at next start" % (tune.LADDER[st["pending"]],))
            tune.save(st)

    import select
    while True:
        r, _, _ = select.select([proc.stdout], [], [], 30)
        if r:
            line = proc.stdout.readline()
            if not line:
                time.sleep(1)
                continue
            if XRUN_RE.search(line):
                try:
                    ts = float(line.split()[0])
                except (ValueError, IndexError):
                    ts = time.time()
                late = xruntrace.late_client(line)
                if ts - last_event < 1.0:
                    xruntrace.note_late(last_ev, late)   # one dropout prints several lines: the one naming who was late
                    continue
                last_event = ts
                with LOCK:
                    STATE["xruns_total"] += 1
                    in_grace = (ts - jack_started_at() < GRACE_AFTER_START or
                                ts - STATE["last_load"] < GRACE_AFTER_LOAD)
                    if not in_grace:
                        STATE["xruns_window"].append(ts)
                try:
                    pol = "/sys/devices/system/cpu/cpufreq/policy0/"
                    mhz = lambda f: int(open(pol + f).read()) // 1000 if os.path.exists(pol + f) else None
                    ev = TRACE.snapshot(ts, since_start=round(ts - jack_started_at(), 1),
                                        since_load=round(ts - STATE["last_load"], 1) if STATE["last_load"] else None,
                                        preset=STATE["board"], mhz=mhz("scaling_cur_freq"), max_mhz=mhz("cpuinfo_max_freq"),
                                        temp=STATE["temp"], cpu=STATE["cpu"], late=late)
                    last_ev = ev
                    log("dropout:", ev["cause"])
                except Exception as e:  # noqa: BLE001
                    log("dropout trace:", e)
                if LEDS:
                    LEDS.flash()
        if time.time() - last_tick >= 30:
            tick()


def board_poller():
    n = 0
    while True:
        if n % 6 == 0:
            refresh_presets()
        current_board()
        n += 1
        time.sleep(5)


# ------------------------------------------------------------------ actions
def apply_buffer_now():
    """User-initiated: restart audio so a pending buffer change takes effect (~5 s gap)."""
    subprocess.Popen(["/usr/local/sbin/pso-audio-restart"])
    return True


HOME_SLOTS = (("PSO_CLIENT_SSID", "PSO_CLIENT_PSK"), ("PSO_CLIENT_SSID_2", "PSO_CLIENT_PSK_2"),
              ("PSO_CLIENT_SSID_3", "PSO_CLIENT_PSK_3"))
JOIN_FILE = "/run/pso/join"


def home_networks(conf=None):
    """The Wi-Fi networks the pedal joins (home, rehearsal room, phone hotspot), first one tried first."""
    c = conf if conf is not None else tune.read_conf()
    return [(c.get(sk, ""), c.get(pk, "")) for sk, pk in HOME_SLOTS if c.get(sk, "")]


def home_network_set(op, ssid, psk="", join=True):
    """add (it goes first; a known one keeps its password when none is given) or remove.
       At most three. Passwords are never sent back: list shows names only."""
    ssid = str(ssid or "")
    nets = home_networks()
    if op == "add":
        old = dict(nets)
        if not psk and ssid in old:
            psk = old[ssid]
        nets = [(ssid, psk)] + [n for n in nets if n[0] != ssid]
    elif op == "remove":
        nets = [n for n in nets if n[0] != ssid]
    else:
        raise KeyError(op)
    nets = nets[:len(HOME_SLOTS)]
    updates = {}
    for k, (sk, pk) in enumerate(HOME_SLOTS):
        updates[sk], updates[pk] = nets[k] if k < len(nets) else ("", "")
    for k, v in updates.items():
        if any(ord(c) < 32 or ord(c) == 127 for c in v):
            raise ValueError("no line breaks or control characters")
    if op == "add":
        if not ssid or len(ssid.encode()) > 32:
            raise ValueError("a network name has 1 to 32 characters")
        if psk and not (8 <= len(psk) <= 63 and psk.isascii() or re.fullmatch(r"[0-9a-fA-F]{64}", psk)):
            raise ValueError("a Wi-Fi password has 8 to 63 characters")
        if tune.read_conf().get("PSO_WIFI_MODE", "auto") in ("ap", "off"):
            updates["PSO_WIFI_MODE"] = "auto"
    write_conf(updates)
    if join:
        try:
            os.remove(JOIN_FILE)
        except OSError:
            pass
        threading.Timer(1.5, set_wifi, args=("on",)).start()
    return {"ok": True, "networks": [n[0] for n in nets]}


def join_result():
    """How the last try to join a network went, in words: pso-network writes it."""
    try:
        state, ssid, why = (open(JOIN_FILE).read().rstrip("\n").split("\t") + ["", ""])[:3]
    except OSError:
        return ""
    if state == "joined":
        return "Joined %s" % ssid
    w = why.lower()
    if "secrets were required" in w or "802-1x" in w or "psk" in w or "password" in w:
        why = "the password is wrong"
    elif "no network with ssid" in w or "not found" in w or "not in range" in w:
        why = "it isn't in range"
    elif "timeout" in w or "timed out" in w:
        why = "it didn't answer in time"
    else:
        why = "it didn't let the pedal in"
    return "Couldn't join %s: %s" % (ssid, why)


def set_wifi(mode):
    if mode == "off":
        subprocess.Popen(["sh", "-c", "systemctl stop pso-hotspot.service; nmcli radio wifi off"])
    else:
        subprocess.Popen(["systemctl", "restart", "pso-network.service"])
    return True


def read_conf_lines():
    try:
        return open(CONF).read().splitlines()
    except OSError:
        return []


def write_conf(updates):
    """Values go in single quotes: pso.conf is read by root's shell scripts, so nothing in a value
    (a Wi-Fi password with $ or `) may ever run as a command. Callers reject control characters."""
    lines = read_conf_lines()
    seen = set()
    for i, line in enumerate(lines):
        m = re.match(r"""\s*([A-Z_][A-Z0-9_]*)=(?:"[^"]*"|'[^']*'|[^\s#]*)\s*(#.*)?$""", line)
        if m and m.group(1) in updates:
            k = m.group(1)
            comment = "  " + m.group(2) if m.group(2) else ""
            lines[i] = "%s=%s%s" % (k, shlex.quote(updates[k]), comment)
            seen.add(k)
    for k, v in updates.items():
        if k not in seen:
            lines.append("%s=%s" % (k, shlex.quote(v)))
    tmp = CONF + ".tmp"
    with open(tmp, "w") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, CONF)


SECRETS = ("PSO_AP_PSK", "PSO_CLIENT_PSK", "PSO_CLIENT_PSK_2", "PSO_CLIENT_PSK_3")
FACTORY_PSK = "pistompwifi"


def default_psk():
    return tune.read_conf().get("PSO_AP_PSK", "") in ("", FACTORY_PSK)


def check_config(updates):
    """Settings from the app, checked before they reach pso.conf. Returns (clean updates, error)."""
    out = {}
    for k, v in updates.items():
        if k not in EDITABLE:
            continue
        v = str(v)
        if k in SECRETS and v == "":
            continue                                  # an empty password field means "keep it"
        if any(ord(c) < 32 or ord(c) == 127 for c in v):
            return None, "no line breaks or control characters"
        if k == "PSO_AP_PSK" and not (8 <= len(v) <= 63 and v.isascii()):
            return None, "the hotspot password needs 8 to 63 letters, digits or symbols"
        if k.startswith("PSO_CLIENT_PSK") and not (8 <= len(v) <= 63 and v.isascii() or re.fullmatch(r"[0-9a-fA-F]{64}", v)):
            return None, "a Wi-Fi password has 8 to 63 characters"
        if k == "PSO_COUNTRY" and not re.fullmatch(r"([A-Z]{2})?", v):
            return None, "the Wi-Fi country is two capital letters, such as NL or US"
        if k == "PSO_AP_BAND" and v not in ("a", "bg"):
            return None, "the hotspot band is a (5 GHz) or bg (2.4 GHz)"
        if k == "PSO_AP_CHANNEL" and not re.fullmatch(r"[0-9]{1,3}", v):
            return None, "the hotspot channel is a number"
        if (k == "PSO_AP_SSID" or k.startswith("PSO_CLIENT_SSID")) and len(v.encode()) > 32:
            return None, "a network name has 32 characters at most"
        out[k] = v
    return out, None


def safe_name(name):
    name = os.path.basename(name or "model.nam")
    name = re.sub(r"[^A-Za-z0-9 ._()+-]", "_", name).strip() or "model.nam"
    # .aidax / .json: AIDA-X (RTNeural) models, which the NAM block plays too.
    return name if name.lower().endswith((".nam", ".wav", ".aidax", ".json")) else name + ".nam"


def set_current_model(path):
    cur = os.path.join(T3K_DIR, "_current.nam")
    tmp = cur + ".new"
    if os.path.lexists(tmp):
        os.remove(tmp)
    os.symlink(os.path.relpath(path, T3K_DIR), tmp)
    os.replace(tmp, cur)
    # Reload the board if it uses the default amp, so the new amp is heard now.
    with LOCK:
        path_now = STATE["board_path"]
    if path_now and os.path.isdir(path_now):
        for root, _, files in os.walk(path_now):
            if "default.nam" in files:
                load_bundle(path_now)
                break


def command(cmd):
    """Shared by HTTP and Bluetooth."""
    cmd = (cmd or "").strip()
    log("command", cmd)
    if cmd.startswith("load:"):
        return load_preset(int(cmd[5:]))
    if cmd == "next":
        return step_preset(1)
    if cmd == "prev":
        return step_preset(-1)
    if cmd.startswith("snap:"):
        return bool(modui_get("/snapshot/load?id=%d" % int(cmd[5:]), timeout=15))
    if cmd == "wifi:off":
        return set_wifi("off")
    if cmd in ("wifi:on", "wifi:restart"):
        return set_wifi("on")
    if cmd == "apply":
        return apply_buffer_now()
    if cmd == "btpair":
        return btaudio_pair()["ok"]
    if cmd == "tune:reset":
        tune.save({**tune.load(), "rung": tune.default_rung(), "pending": None, "floor": 0, "clean_s": 0.0})
        return apply_buffer_now()
    return False


# ------------------------------------------------------------------ MIDI controllers
def midi_stomp(target):
    """An effect on or off from a foot switch: a block (its id) or the first block of a kind (drive,
       modulation, delay, reverb...) in whatever preset is playing."""
    snap = BOARD.snapshot()
    blocks = snap.get("blocks") or []
    b = next((x for x in blocks if x["id"] == target), None) or next((x for x in blocks if x["category"] == target), None)
    if b:
        BOARD.set_param(b["id"], ":bypass", 0.0 if b["bypassed"] else 1.0)


def midi_scene_step(d):
    lst = modui_get("/snapshot/list") or {}
    ids = sorted(int(k) for k in lst)
    if not ids:
        return
    try:
        cur = modui_get("/snapshot/name?id=current")
        cur = cur.get("name") if isinstance(cur, dict) else cur
    except Exception:  # noqa: BLE001
        cur = None
    at = next((i for i in ids if lst[str(i)] == cur), ids[0] if d > 0 else ids[-1])
    modui_get("/snapshot/load?id=%d" % ids[(ids.index(at) + d) % len(ids)], timeout=15)


def midi_pairing(seconds):
    global MIDI_PAIR_UNTIL
    MIDI_PAIR_UNTIL = time.time() + seconds
    sh(["bluetoothctl", "pairable", "on"])


MIDI = midi.Midi(DATA + "/pso-midi.json", {
    "step": lambda d: step_preset(d, wait=False),
    "load": lambda i: load_preset(int(i), wait=False),
    "scene": lambda i: modui_get("/snapshot/load?id=%d" % int(i), timeout=15),
    "scene_step": lambda d: midi_scene_step(d),
    "stomp": lambda t: midi_stomp(t),
    "tempo": lambda bpm: BOARD.set_tempo(bpm),
    "knob": lambda inst, sym, v: BOARD.set_param(inst, sym, v),
    "looper": lambda cmd, track: LOOPER.action(cmd, track),
    "jam": lambda cmd: JAM.action(cmd),
    "allow_pairing": lambda s: midi_pairing(s),
}, log)


def midi_action(path, p):
    if path == "/api/midi/learn":
        return MIDI.learn(p.get("seconds", 20))
    if path == "/api/midi/learn/stop":
        return MIDI.stop_learning()
    if path == "/api/midi/mappings":
        return MIDI.set_mappings(p.get("mappings") or [], replace_keys=bool(p.get("merge")))
    if path == "/api/midi/scan":
        return MIDI.scan(int(p.get("seconds", 10)))
    if path == "/api/midi/connect":
        return MIDI.connect(p.get("address", ""), p.get("name", ""))
    if path == "/api/midi/forget":
        return MIDI.forget(p.get("address", ""))
    raise KeyError(path)


def _jack_ports():
    """JACK's port names, or None when JACK can't be asked (then nothing is concluded from it)."""
    env = dict(os.environ, JACK_PROMISCUOUS_SERVER="jack", JACK_NO_START_SERVER="1")
    try:
        r = subprocess.run(["jack_lsp"], capture_output=True, text=True, timeout=5, env=env)
    except Exception:  # noqa: BLE001
        return None
    return r.stdout if r.returncode == 0 and r.stdout.strip() else None


# The Bluetooth player's JACK client: "pso-bt" (named in pso_bt), or what the ALSA JACK plugin calls it otherwise
# (newer: the program's name, "bluealsa-aplay.P.<pid>.0"; older: "alsa-jack.jackP.<pid>.0").
BT_PORT = r"^(pso-bt|bluealsa-aplay|alsa-jack)[^:\n]*:"


def _bt_wiring():
    """The Bluetooth player's JACK ports and what they feed: {port: [destinations]}; None when JACK can't be asked."""
    env = dict(os.environ, JACK_PROMISCUOUS_SERVER="jack", JACK_NO_START_SERVER="1")
    try:
        r = subprocess.run(["jack_lsp", "-c"], capture_output=True, text=True, timeout=5, env=env)
    except Exception:  # noqa: BLE001
        return None
    if r.returncode != 0:
        return None
    out, cur = {}, None
    for line in r.stdout.splitlines():
        if not line.startswith((" ", "\t")):
            cur = line.strip() if re.match(BT_PORT, line) and ":out" in line else None
            if cur:
                out[cur] = []
        elif cur:
            out[cur].append(line.strip())
    return out


def _bt_rewire(wiring):
    """Player ports that feed nothing go to the outputs (as the ALSA device would have done)."""
    env = dict(os.environ, JACK_PROMISCUOUS_SERVER="jack", JACK_NO_START_SERVER="1")
    for i, port in enumerate(sorted(wiring)):
        if not wiring[port]:
            subprocess.run(["jack_connect", port, "system:playback_%d" % (1 + i % 2)], capture_output=True, timeout=5, env=env)


def _classic_links():
    """Addresses connected over classic Bluetooth (BR/EDR), the kind music needs; None if btmgmt can't tell.
    A phone connected over BLE for the app alone is not in it."""
    out = sh(["btmgmt", "con"], timeout=4)
    if not out:
        return None
    return {m.group(1).upper() for m in re.finditer(r"([0-9A-Fa-f:]{17})\s+type\s+BR/EDR", out)}


def btaudio_problem(c, connected, pcms, running):
    """Why there is no sound, in words, or "" when nothing looks wrong."""
    if c.get("PSO_BT_AUDIO", "on") == "off":
        return ""
    # "activating" is a restart on its way (JACK restarts take Bluetooth audio with them): not a problem yet.
    if sh(["systemctl", "is-active", "pso-bluealsa.service"]) in ("failed", "inactive"):
        return "The pedal's Bluetooth audio receiver isn't running."
    if sh(["systemctl", "is-active", "pso-btsink.service"]) in ("failed", "inactive"):
        return "The pedal isn't passing Bluetooth audio to its outputs (its player isn't running)."
    # A phone on classic Bluetooth that can send music, with no music link: it connected for calls or nothing.
    # A phone on BLE for the app alone, or a foot controller, doesn't count; once music is linked a PCM exists,
    # playing or not.
    classic = _classic_links() if connected and not pcms else None
    senders = [n for a, n in connected.items() if classic and a.upper() in classic
               and "Audio Source" in sh(["bluetoothctl", "info", a], timeout=4)]
    if senders:
        names = ", ".join(sorted(senders))
        return ("%s is connected, but not as a speaker. On it, open Bluetooth settings, tap %s and turn on Media audio, "
                "or pick %s as the sound output." % (names, identity(), identity()))
    ports = _jack_ports() if running else None
    if ports is not None and not re.search(BT_PORT, ports, re.M):
        log_ = sh(["journalctl", "-u", "pso-btsink.service", "--since", "-2min", "--no-pager", "-o", "cat"], timeout=6)
        if re.search(r"(?i)couldn't open|cannot open|open pcm|invalid argument|no such device", log_ or ""):
            return "The pedal's Bluetooth player can't open its sound device. Restart Bluetooth audio; if it stays, restart audio."
        return "Music comes in over Bluetooth but doesn't reach the pedal's outputs."
    if running:
        wiring = _bt_wiring()
        if wiring and all(not v for v in wiring.values()):
            _bt_rewire(wiring)            # put it right, and say so only if it stays that way
            wiring = _bt_wiring()
            if wiring and all(not v for v in wiring.values()):
                return "Music reaches the pedal but isn't wired to its outputs."
        try:
            if int(float(c.get("PSO_BT_VOLUME", "70"))) == 0:
                return "Play along volume is at 0."
        except ValueError:
            pass
    return ""


# The "why no sound" check runs several Bluetooth tools; it runs off the request so the page never waits on it.
BT_PROBLEM = {"text": "", "at": 0.0, "busy": False}


def _bt_problem_refresh(c, connected, pcms, running):
    try:
        BT_PROBLEM["text"] = btaudio_problem(c, connected, pcms, running)
        BT_PROBLEM["at"] = time.time()
    except Exception as e:  # noqa: BLE001
        log("btaudio problem check: %s" % e)
    finally:
        BT_PROBLEM["busy"] = False


def btaudio_status(check=False, wait=False):
    """[check]: also report `problem` (several processes and a JACK client): only the Play along page asks.
    The answer carries the latest finished check and starts the next one in the background; [wait] runs it
    first (after a restart, where the fresh answer matters). Bluetooth tools get short timeouts: a stuck
    bluetoothctl must not leave the page waiting."""
    c = tune.read_conf()
    dev, codec, running = "", "", False
    connected = {}
    for line in sh(["bluetoothctl", "devices", "Connected"], timeout=4).splitlines():
        parts = line.split(" ", 2)
        if len(parts) == 3 and parts[0] == "Device":
            connected[parts[1]] = parts[2]
    # Only a device with an audio stream is playing: a phone connected for the app alone (BLE) is not.
    # With more than one linked, the one whose music runs.
    pcms = [x for x in sh(["bluealsa-cli", "list-pcms"], timeout=4).split() if "a2dp" in x]
    for pcm in pcms:
        info = sh(["bluealsa-cli", "info", pcm], timeout=4)
        run = bool(re.search(r"Running:\s*true", info))
        if dev and not run:
            continue
        m = re.search(r"Selected codec:\s*(\S+)", info)
        codec = m.group(1) if m else ""
        running = run
        m = re.search(r"dev_([0-9A-F_]{17})", pcm)
        addr = m.group(1).replace("_", ":") if m else ""
        dev = connected.get(addr) or ""
        if not dev or re.fullmatch(r"(?:[0-9A-Fa-f]{2}[-:]){5}[0-9A-Fa-f]{2}", dev):
            dev = "Your phone"                       # it hasn't told its name (BlueZ then gives its address)
        if run:
            break
    devices = []
    for line in sh(["bluetoothctl", "devices", "Paired"], timeout=4).splitlines():
        parts = line.split(" ", 2)
        if len(parts) == 3 and parts[0] == "Device":
            devices.append({"address": parts[1], "name": parts[2], "connected": parts[1] in connected})

    def num(k, d):
        try:
            return int(float(c.get(k, d) or d))
        except ValueError:
            return int(d)
    out = {"enabled": c.get("PSO_BT_AUDIO", "on") != "off", "mode": c.get("PSO_BT_MODE", "balanced"),
           "volume": num("PSO_BT_VOLUME", "70"), "pan": num("PSO_BT_PAN", "0"),
           "device": dev, "codec": codec, "playing": running, "pairing": time.time() < PAIR_UNTIL, "devices": devices}
    if check:
        if wait:
            BT_PROBLEM["busy"] = True
            _bt_problem_refresh(c, connected, pcms, running)
        elif not BT_PROBLEM["busy"] and time.time() - BT_PROBLEM["at"] > 2:
            BT_PROBLEM["busy"] = True
            threading.Thread(target=_bt_problem_refresh, args=(c, connected, pcms, running), daemon=True).start()
        out["problem"] = BT_PROBLEM["text"]
    return out


def btaudio_restart():
    """Both Bluetooth audio services again, and the level once the player is back."""
    try:
        subprocess.run(["systemctl", "restart", "pso-bluealsa.service", "pso-btsink.service"], timeout=15)
    except subprocess.TimeoutExpired:
        pass
    return btaudio_status(check=True, wait=True)


def btaudio_forget(address):
    if not re.fullmatch(r"[0-9A-Fa-f:]{17}", address or ""):
        raise ValueError("bad address")
    sh(["bluetoothctl", "disconnect", address])
    sh(["bluetoothctl", "remove", address])
    return btaudio_status()


def btaudio_set(p):
    before = tune.read_conf()
    upd = {}
    if "enabled" in p:
        upd["PSO_BT_AUDIO"] = "on" if str(p["enabled"]).lower() in ("1", "true", "on") else "off"
    if p.get("mode") in ("low", "balanced", "quality"):
        upd["PSO_BT_MODE"] = p["mode"]
    if "volume" in p:
        upd["PSO_BT_VOLUME"] = str(max(0, min(100, int(float(p["volume"])))))
    if "pan" in p:
        upd["PSO_BT_PAN"] = str(max(-100, min(100, int(float(p["pan"])))))
    write_conf(upd)
    if any(upd.get(k) is not None and upd.get(k) != before.get(k) for k in ("PSO_BT_AUDIO", "PSO_BT_MODE")):
        subprocess.Popen(["systemctl", "restart", "pso-bluealsa.service", "pso-btsink.service"])
    else:
        subprocess.Popen(["/usr/local/sbin/pso-btsink-level"])
    return btaudio_status()


def btaudio_pair(seconds=120):
    global PAIR_UNTIL
    PAIR_UNTIL = time.time() + seconds
    sh(["bluetoothctl", "pairable", "on"])
    sh(["bluetoothctl", "discoverable", "on"])

    def close():
        if time.time() >= PAIR_UNTIL - 1:
            sh(["bluetoothctl", "discoverable", "off"])
    threading.Timer(seconds, close).start()
    return {"ok": True, "seconds": seconds}


class Tuner:
    """Runs pso-tuner only while the app's tuner is open (stops 10 s after the last poll)."""
    NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

    def __init__(self):
        self.proc = None
        self.last = {"hz": 0.0, "db": -120.0, "conf": 0.0}
        self.polled = 0.0
        self.ref = 440.0
        self.mute = False

    def start(self, ref=None, mute=None):
        if ref:
            self.ref = max(415.0, min(466.0, float(ref)))
        if mute is not None:
            self.mute = str(mute).lower() in ("1", "true", "on")
        self.polled = time.time()
        if not (self.proc and self.proc.poll() is None):
            env = dict(os.environ, JACK_PROMISCUOUS_SERVER="jack", JACK_NO_START_SERVER="1")
            self.proc = subprocess.Popen(["taskset", "-c", "1-3", "nice", "-n", "10", "/usr/local/bin/pso-tuner"],
                                         stdout=subprocess.PIPE, text=True, env=env)
            threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
            threading.Thread(target=self._watchdog, daemon=True).start()
        self.set_mute(self.mute)

    def _read(self, proc):
        for line in proc.stdout:
            try:
                self.last = json.loads(line)
            except ValueError:
                pass

    def _watchdog(self):
        while self.proc and self.proc.poll() is None:
            time.sleep(2)
            if time.time() - self.polled > 10:
                self.stop()
        # the tuner ended (closed, crashed, never started): the sound always comes back
        if BOARD is not None and BOARD.tuner_mute:
            try:
                BOARD.set_tuner_mute(False)
            except Exception as e:  # noqa: BLE001
                log("tuner unmute: %s" % e)

    def set_mute(self, on):
        """Silent while tuning: every output muted until the tuner closes (or the app stops asking, 10 s)."""
        self.mute = bool(on)
        if BOARD is not None:
            try:
                BOARD.set_tuner_mute(self.mute and self.proc is not None and self.proc.poll() is None)
            except Exception as e:  # noqa: BLE001
                log("tuner mute: %s" % e)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        self.proc = None
        if BOARD is not None and BOARD.tuner_mute:
            try:
                BOARD.set_tuner_mute(False)     # the sound comes back with the tuner closed
            except Exception as e:  # noqa: BLE001
                log("tuner unmute: %s" % e)

    def read(self):
        self.polled = time.time()
        d = dict(self.last)
        hz = float(d.get("hz") or 0)
        active = bool(self.proc and self.proc.poll() is None)
        out = {"active": active, "hz": round(hz, 2), "db": d.get("db", -120.0), "ref": self.ref, "note": "", "octave": 0, "cents": 0.0,
               "mute": self.mute}
        if hz > 20 and float(d.get("conf", 0)) > 0.6:
            import math
            n = 12 * math.log2(hz / self.ref) + 69
            k = int(round(n))
            out.update(note=self.NOTES[k % 12], octave=k // 12 - 1, cents=round((n - k) * 100, 1))
        return out


TUNER = Tuner()


class Meter:
    """Signal levels from pso-meter, running only while the app reads them (stops 10 s after the last read).
    Each read gives the highest peak since the previous read, so nothing between two polls is missed,
    plus the highest peak and any clipping since the last reset (for setting the interface gain)."""

    def __init__(self):
        self.proc = None
        self.polled = 0.0
        self.lock = threading.Lock()
        self.peak = {"in": [], "out": []}
        self.hold = {"in": [], "out": []}
        self.clip = {"in": [], "out": []}

    def start(self):
        self.polled = time.time()
        if self.proc and self.proc.poll() is None:
            return
        env = dict(os.environ, JACK_PROMISCUOUS_SERVER="jack", JACK_NO_START_SERVER="1")
        self.proc = subprocess.Popen(["taskset", "-c", "1-3", "nice", "-n", "10", "/usr/local/bin/pso-meter"],
                                     stdout=subprocess.PIPE, text=True, env=env)
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
        threading.Thread(target=self._watchdog, daemon=True).start()

    def _read(self, proc):
        for line in proc.stdout:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            with self.lock:
                for side in ("in", "out"):
                    lv, cl = d.get(side) or [], d.get(side + "clip") or []
                    for store, fill in ((self.peak, -90.0), (self.hold, -90.0), (self.clip, False)):
                        if len(store[side]) != len(lv):
                            store[side] = [fill] * len(lv)
                    for i, db in enumerate(lv):
                        self.peak[side][i] = max(self.peak[side][i], db)
                        self.hold[side][i] = max(self.hold[side][i], db)
                        if i < len(cl) and cl[i]:
                            self.clip[side][i] = True

    def _watchdog(self):
        while self.proc and self.proc.poll() is None:
            time.sleep(2)
            if time.time() - self.polled > 10:
                self.stop()

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        self.proc = None

    def reset(self):
        with self.lock:
            for side in ("in", "out"):
                self.hold[side] = [-90.0] * len(self.hold[side])
                self.clip[side] = [False] * len(self.clip[side])

    def read(self):
        self.start()
        with self.lock:
            out = {"active": bool(self.proc and self.proc.poll() is None)}
            for side, label in (("in", "In"), ("out", "Out")):
                out[side] = [{"name": "%s %d" % (label, i + 1), "db": round(db, 1), "hold": round(self.hold[side][i], 1),
                              "clip": self.clip[side][i]} for i, db in enumerate(self.peak[side])]
                self.peak[side] = [-90.0] * len(self.peak[side])
        return out


METER = Meter()


class Metronome:
    """pso-click runs only while the metronome is on; it follows the board tempo (tap tempo included)."""
    PATH = "/var/lib/pso/metronome.json"

    def __init__(self):
        self.proc = None
        self.lock = threading.Lock()
        self.cfg = {"on": False, "volume": 50, "beats": 4, "accent": True, "sound": "click"}
        try:
            with open(self.PATH) as f:
                self.cfg.update({k: v for k, v in json.load(f).items() if k in self.cfg and k != "on"})
        except (OSError, ValueError):
            pass
        self.sent_bpm = None
        threading.Thread(target=self._follow, daemon=True).start()

    def _say(self, line):
        try:
            self.proc.stdin.write(line + "\n")
            self.proc.stdin.flush()
        except (OSError, AttributeError, ValueError):
            pass

    def _push(self):
        c = self.cfg
        self._say("vol %.3f" % (max(0, min(100, int(c["volume"]))) / 100.0) ** 2)
        self._say("beats %d" % int(c["beats"]))
        self._say("accent %d" % (1 if c["accent"] else 0))
        self._say("sound %s" % c["sound"])
        self.sent_bpm = None

    def _follow(self):
        while True:
            time.sleep(0.2)
            with self.lock:
                if self.proc and self.proc.poll() is None and BOARD is not None and BOARD.bpm != self.sent_bpm:
                    self.sent_bpm = BOARD.bpm
                    self._say("bpm %.2f" % BOARD.bpm)

    def set(self, p):
        with self.lock:
            for k in ("volume", "beats"):
                if k in p:
                    self.cfg[k] = int(float(p[k]))
            if "accent" in p:
                self.cfg["accent"] = str(p["accent"]).lower() in ("1", "true", "on")
            if p.get("sound") in ("click", "beep", "stick"):
                self.cfg["sound"] = p["sound"]
            if "on" in p:
                self.cfg["on"] = str(p["on"]).lower() in ("1", "true", "on")
            running = self.proc and self.proc.poll() is None
            if self.cfg["on"] and not running:
                env = dict(os.environ, JACK_PROMISCUOUS_SERVER="jack", JACK_NO_START_SERVER="1")
                self.proc = subprocess.Popen(["taskset", "-c", "1-3", "/usr/local/bin/pso-click"],
                                             stdin=subprocess.PIPE, text=True, env=env)
            elif not self.cfg["on"] and running:
                self.proc.stdin.close()
                self.proc.terminate()
                self.proc = None
            if self.proc:
                self._push()
            try:
                os.makedirs(os.path.dirname(self.PATH), exist_ok=True)
                with open(self.PATH, "w") as f:
                    json.dump({k: v for k, v in self.cfg.items() if k != "on"}, f)
            except OSError:
                pass
        return self.read()

    def read(self):
        return {**self.cfg, "on": bool(self.proc and self.proc.poll() is None), "bpm": BOARD.bpm if BOARD else 120.0}


METRONOME = Metronome()
LOOPER = looper_ctl.Looper(board=lambda: BOARD, log=lambda m: log(m))
JAM = jam_ctl.Jam(board=lambda: BOARD, log=lambda m: log(m))


def _tonematch_save(title):
    r = board_action("/api/preset/save", {"title": title, "asNew": "1"}, {})
    if not r.get("ok"):
        raise RuntimeError("the pedal couldn't save the preset")
    refresh_presets()


def _tonematch_tag(title, tags):
    for _ in range(20):                     # the new preset shows up in the list once mod-ui has written it
        p = next((p for p in STATE["presets"] if p.get("title") == title), None)
        if p:
            preset_meta_action("/api/preset/tags", {"bundle": p["bundle"], "tags": tags})
            return
        time.sleep(0.25)
        refresh_presets()


def now_playing():
    """What the phone plays over Bluetooth (AVRCP: BlueZ's MediaPlayer1), for tone match: {artist, title}."""
    tree = sh(["busctl", "--list", "tree", "org.bluez"], timeout=5) or ""
    for path in re.findall(r"(/org/bluez/hci\d+/dev_[0-9A-F_]+/player\d+)", tree):
        out = sh(["busctl", "--json=short", "get-property", "org.bluez", path, "org.bluez.MediaPlayer1", "Track"], timeout=5)
        try:
            data = json.loads(out)["data"]
        except (ValueError, KeyError, TypeError):
            continue
        get = lambda k: (data.get(k) or {}).get("data", "") if isinstance(data.get(k), dict) else ""
        if get("Title") or get("Artist"):
            return {"artist": get("Artist"), "title": get("Title"), "album": get("Album")}
    return {}


def _audio_off():
    """Tone match takes the whole board while it builds: the audio engine stops (mod-ui, mod-host, jack)."""
    sh(["/usr/local/sbin/pso-audio-restart", "stop"], timeout=60)


def _audio_on():
    sh(["/usr/local/sbin/pso-audio-restart", "start"], timeout=120)   # times each step for the Latency page
    for _ in range(120):                    # back when mod-ui answers again
        if BOARD and BOARD.connected:
            break
        time.sleep(0.5)
    refresh_presets()


TONEMATCH = tonematch_ctl.ToneMatch(board=lambda: BOARD, presets=lambda: list(STATE["presets"]),
                                    load=lambda i: load_preset(int(i)), log=lambda m: log(m),
                                    save=_tonematch_save, tag=_tonematch_tag, audio_off=_audio_off, audio_on=_audio_on,
                                    now_playing=now_playing, write_dir=PEDALBOARDS, refresh=refresh_presets,
                                    load_bundle=lambda path: bool((load_bundle(path) or {}).get("ok")))


def tonematch_route(path, p):
    a = p.get("action", "")
    if a == "listen":
        return TONEMATCH.listen(p.get("seconds", 7.8), str(p.get("separate", True)).lower() not in ("0", "false"))
    if a == "use":
        return TONEMATCH.use(p.get("part", 0), p.get("name", ""))
    if a == "try":
        return TONEMATCH.try_preset(p.get("part", 0), p.get("preset", ""))
    if a == "tune":
        return TONEMATCH.tune_to(p.get("part"), p.get("seconds", 10))
    if a == "amount":
        return TONEMATCH.set_amount(p.get("value", 100))
    if a == "remove_eq":
        return TONEMATCH.remove_eq()
    if a == "save":
        return TONEMATCH.save(p.get("name", ""))
    if a == "reset":
        return TONEMATCH.reset()
    if a == "again":
        return TONEMATCH.rebuild()
    if a == "try_built":
        return TONEMATCH.try_built(p.get("part", 0))
    if a == "open":
        return TONEMATCH.open(p.get("id", ""))
    raise ValueError("unknown tone match request")


def jam_route(path, p):
    if path == "/api/jam":
        if p.get("action"):
            return JAM.action(p["action"])
        return JAM.set(p)
    raise ValueError("unknown jam request")


def looper_route(path, p):
    if path == "/api/looper":
        if p.get("action"):
            return LOOPER.action(p["action"], p.get("track", 0))
        return LOOPER.set(p)
    if path == "/api/looper/save":
        return LOOPER.save(p.get("name"), int(p.get("track", -1)))
    if path == "/api/looper/load":
        return LOOPER.load(p.get("name"), int(p.get("track", 0)))
    if path == "/api/looper/delete":
        return LOOPER.delete(p.get("name"))
    raise ValueError("unknown looper request")


def board_action(path, body, q):
    p = {**q, **body}
    if path == "/api/board/tempo":
        BOARD.set_tempo(float(p["bpm"]))
        return {"ok": True, "bpm": BOARD.bpm}
    if path == "/api/board/param":
        BOARD.set_param(p["id"], p["symbol"], float(p["value"]))
        return {"ok": True}
    if path == "/api/board/bypass":
        BOARD.set_param(p["id"], ":bypass", 1.0 if str(p.get("on")).lower() in ("1", "true") else 0.0)
        return {"ok": True}
    if path == "/api/board/file":
        BOARD.set_file(p["id"], p["uri"], p["path"])
        return {"ok": True}
    if path == "/api/board/add":
        role = p.get("role") or None
        if p.get("before"):
            return {"ok": True, "id": BOARD.add_before(p["uri"], p["before"], role=role)}
        return {"ok": True, "id": BOARD.add_after(p["uri"], p.get("after") or "input", p.get("lane"), role=role)}
    if path == "/api/board/split":
        return {"ok": True, "id": BOARD.split(p["id"], int(p.get("lanes", 2)))}
    if path == "/api/board/addlane":
        return {"ok": True, "lane": BOARD.add_lane(p["id"])}
    if path == "/api/board/removelane":
        BOARD.remove_lane(p["id"], int(p["lane"]))
        return {"ok": True}
    if path == "/api/board/tolane":
        BOARD.to_lane(p["id"], p["split"], int(p["lane"]))
        return {"ok": True}
    if path == "/api/board/newlane":
        return {"ok": True, "id": BOARD.new_lane(p["uri"], p.get("inputs") or ["/graph/capture_1"], p.get("outputs") or ["/graph/playback_1", "/graph/playback_2"])}
    if path == "/api/board/emptylane":
        BOARD.empty_lane(p.get("inputs") or [], p.get("outputs") or [], bool(p.get("remove")))
        return {"ok": True}
    if path == "/api/board/input":
        BOARD.set_input(p["id"], p.get("inputs") or [])
        return {"ok": True}
    if path == "/api/board/output":
        BOARD.set_output(p["id"], p.get("outputs") or [])
        return {"ok": True}
    if path == "/api/board/moveby":
        return {"ok": True, "moved": BOARD.move_by(p["id"], int(p.get("steps", 0)))}
    if path == "/api/board/replace":
        return {"ok": True, "id": BOARD.replace(p["id"], p["uri"], role=p.get("role") or None)}
    if path == "/api/board/remove":
        BOARD.remove(p["id"])
        return {"ok": True}
    if path == "/api/board/move":
        BOARD.move(p["id"], int(p.get("dir", 1)))
        return {"ok": True}
    if path == "/api/board/io":
        return {"ok": True, **BOARD.set_io(p["jack"], p)}
    if path == "/api/master":
        m = BOARD.set_master(p.get("in"), p.get("out"))
        write_conf({"PSO_MASTER_IN": "%g" % m["in"], "PSO_MASTER_OUT": "%g" % m["out"]})
        return {"ok": True, **m}
    if path == "/api/scene/load":
        return {"ok": bool(modui_get("/snapshot/load?id=%d" % int(p["i"]), timeout=15))}
    if path == "/api/scene/save":
        return {"ok": bool(modui_post("/snapshot/save", {}))}
    if path == "/api/scene/saveas":
        return {"ok": True, "res": modui_get("/snapshot/saveas?title=" + urllib.parse.quote(p.get("title", "Scene")))}
    if path == "/api/scene/rename":
        return {"ok": True, "res": modui_get("/snapshot/rename?id=%d&title=%s" % (int(p["i"]), urllib.parse.quote(p.get("title", ""))))}
    if path == "/api/scene/remove":
        ok = modui_get("/snapshot/remove?id=%d" % int(p["i"]))
        if ok is False:
            raise RuntimeError("a preset keeps at least one scene")
        return {"ok": True}
    if path == "/api/preset/save":
        title = p.get("title") or STATE["board"] or "Preset"
        as_new = str(p.get("asNew")) in ("1", "true")
        if is_empty(STATE["board_path"]):
            # Empty stays empty: what was built on it becomes a new preset.
            as_new = True
            if title.strip().lower() == emptyboard.TITLE.lower():
                title = "New preset"
        if str(STATE["board_path"]).startswith(TONEMATCH.trial_dir()):
            # a tone match being tried lives outside the presets: saving it makes a real one
            as_new = True
            title = title.replace(tonematch_ctl.TRIAL_TITLE, "").strip() or "Tone match"
        res = modui_post("/pedalboard/save", {"title": title, "asNew": "1" if as_new else "0"})
        os.sync()   # on disk before someone pulls the plug
        threading.Thread(target=refresh_presets, daemon=True).start()
        return {"ok": bool(res and (res.get("ok") if isinstance(res, dict) else res)), "res": res}
    raise KeyError(path)


# ------------------------------------------------------------------ HTTP API
class ToneMap:
    """Tone match's map: what is in use, and a newer one published for this software (pso-tonemap). The pedal checks
    and downloads only when the app asks: nothing runs by itself."""
    TOOL = "/usr/local/sbin/pso-tonemap"

    def __init__(self):
        self.lock = threading.Lock()
        self.busy = False
        self.note = ""
        self.last = None
        self.at = 0.0

    def read(self, fresh=False):
        with self.lock:
            if self.last is not None and not fresh and time.time() - self.at < 60:
                return {**self.last, "busy": self.busy, "note": self.note}
        try:
            r = subprocess.run([self.TOOL, "check"], capture_output=True, text=True, timeout=25)
            st = json.loads(r.stdout.strip().splitlines()[-1])
        except (OSError, ValueError, IndexError, subprocess.TimeoutExpired) as e:
            st = {"points": 0, "using": "built-in", "newer": False, "error": "check failed (%s)" % e}
        with self.lock:
            self.last, self.at = st, time.time()
            return {**st, "busy": self.busy, "note": self.note}

    def get(self):
        with self.lock:
            if self.busy:
                return {"ok": True, "busy": True}
            self.busy, self.note = True, "Downloading"

        def work():
            try:
                r = subprocess.run(["nice", "-n", "19", self.TOOL, "get"], capture_output=True, text=True, timeout=600)
                out = (r.stdout.strip().splitlines() or [""])[-1].replace("pso-tonemap: ", "")
                note = out[:1].upper() + out[1:] if out else ("Done" if r.returncode == 0 else "Failed")
            except (OSError, subprocess.TimeoutExpired) as e:
                note = "Failed (%s)" % e
            with self.lock:
                self.busy, self.note, self.last = False, note, None
        threading.Thread(target=work, daemon=True).start()
        return {"ok": True, "busy": True}


TONEMAP = ToneMap()


class Api(BaseHTTPRequestHandler):
    server_version = "pso-agent"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _query(self):
        return dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))

    def _seen(self):
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            STATE["last_client"] = time.time()

    def _hotspot(self):
        return on_hotspot(self.client_address[0], self.connection.getsockname()[0])

    def _allowed(self):
        """Loopback, a phone on the pedal's hotspot, or the pedal's key."""
        return (self.client_address[0] in ("127.0.0.1", "::1") or self._hotspot()
                or token_ok(self.headers.get("Authorization")))

    def _refuse(self):
        return self._send(401, {"error": "This phone doesn't have the pedal's key yet. Connect once through "
                                         "the pedal's own Wi-Fi, or pair over Bluetooth."})

    def do_GET(self):
        self._seen()
        path = urllib.parse.urlparse(self.path).path
        try:
            if path == "/api/ping":
                # "The agent answers": what an update's trial start waits for (pso-sysupdate, pso-update)
                return self._send(200, {"ok": True, "version": read_version()})
            if path == "/api/status":
                return self._send(200, status())
            if path == "/api/token":
                # Only handed out on the hotspot (the Wi-Fi password is the gate there).
                if not self._hotspot():
                    return self._send(403, {"error": "Join the pedal's own Wi-Fi to get its key"})
                return self._send(200, {"token": api_token()})
            if not self._allowed():
                return self._refuse()
            if path == "/api/presets":
                return self._send(200, presets_listing())
            if path == "/api/preset/export":
                q = self._query()
                with LOCK:
                    every = [p["bundle"] for p in STATE["presets"]]
                pick = every if q.get("all") == "1" else [b for b in q.get("bundles", "").split("|") if b]
                data = export_presets(pick)
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return None
            if path == "/api/snapshots" or path == "/api/scenes":
                lst = modui_get("/snapshot/list") or {}
                try:
                    cur = modui_get("/snapshot/name?id=current")
                except Exception:  # noqa: BLE001
                    cur = None
                return self._send(200, {"scenes": [{"i": int(k), "name": v} for k, v in sorted(lst.items(), key=lambda kv: int(kv[0]))],
                                        "current": cur.get("name") if isinstance(cur, dict) else cur})
            if path == "/api/btaudio":
                return self._send(200, btaudio_status(check=self._query().get("check") == "1"))
            if path == "/api/wifi/scan":
                return self._send(200, wifi_scan())
            if path == "/api/midi":
                return self._send(200, MIDI.status())
            if path == "/api/wifi/home":
                return self._send(200, {"networks": [n[0] for n in home_networks()], "join": join_result()})
            if path == "/api/tuner":
                return self._send(200, TUNER.read())
            if path == "/api/levels":
                return self._send(200, METER.read())
            if path == "/api/metronome":
                return self._send(200, METRONOME.read())
            if path == "/api/looper":
                return self._send(200, LOOPER.read())
            if path == "/api/jam":
                return self._send(200, JAM.read())
            if path == "/api/tonematch":
                return self._send(200, TONEMATCH.read())
            if path == "/api/tonemap":
                return self._send(200, TONEMAP.read(fresh="fresh" in self._query()))
            if path == "/api/looper/file":
                f = LOOPER.file(self._query().get("name"))
                if not f:
                    return self._send(404, {"error": "no such loop"})
                with open(f, "rb") as fh:
                    data = fh.read()
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Content-Disposition", 'attachment; filename="%s"' % os.path.basename(f))
                self.end_headers()
                self.wfile.write(data)
                return None
            if path == "/api/board":
                snap = BOARD.snapshot()
                with LOCK:
                    snap["title"] = STATE["board"]
                    snap["bundle"] = STATE["board_path"]
                return self._send(200, snap)
            if path == "/api/block":
                return self._send(200, BOARD.block(self._query()["id"]))
            if path == "/api/plugins":
                return self._send(200, BOARD.list_plugins())
            if path == "/api/userfiles":
                return self._send(200, user_files())
            if path == "/api/files":
                return self._send(200, http_json("/files/list?types=" + urllib.parse.quote(self._query().get("types", "nammodel,cabsim"))))
            if path == "/api/boot":
                return self._send(200, boot_info())
            if path == "/api/diag":
                return self._send(200, diag())
            if path == "/api/logs":
                # the log report as a text file, every personal detail taken out (logreport.py); the app shares it
                body = log_report().encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if path == "/api/update":
                return self._send(200, update_status())
            if path == "/api/system":
                return self._send(200, system_status())
            if path == "/api/dev":
                return self._send(200, dev_status())
            if path == "/api/tune":
                return self._send(200, tune.load())
            if path == "/api/config":
                c = tune.read_conf()
                # Passwords never leave the pedal over the network; the app keeps its own copy.
                return self._send(200, {**{k: ("" if k in SECRETS else v) for k, v in c.items() if k in EDITABLE},
                                        "PSO_AP_PSK_DEFAULT": "1" if default_psk() else ""})
            if path == "/api/models":
                items = []
                for root, _, files in os.walk(USER_FILES + "/NAM Models"):
                    for fn in files:
                        if fn.lower().endswith(".nam") and fn != "_current.nam":
                            items.append(os.path.relpath(os.path.join(root, fn), USER_FILES + "/NAM Models"))
                cur = os.path.realpath(os.path.join(T3K_DIR, "_current.nam"))
                return self._send(200, {"current": os.path.relpath(cur, USER_FILES + "/NAM Models"),
                                        "models": sorted(items)})
            return self._send(404, {"error": "not found"})
        except Exception as e:  # noqa: BLE001
            return self._send(500, {"error": plain_error(e)})

    def do_POST(self):
        self._seen()
        path = urllib.parse.urlparse(self.path).path
        q = self._query()
        try:
            length = max(0, int(self.headers.get("Content-Length") or 0))
        except ValueError:
            return self._send(400, {"error": "Content-Length"})
        try:
            if not self._allowed():
                return self._refuse()
            if path == "/api/web/allow":
                # Opens the MOD editor and file manager to this phone's address until the pedal restarts.
                web_allow(self.client_address[0])
                return self._send(200, {"ok": True})
            if path == "/api/token/new":
                # Signs every other phone out: they need the hotspot or Bluetooth once more.
                t = api_token(new=True)
                web_firewall()
                if not self._hotspot():
                    web_allow(self.client_address[0])
                return self._send(200, {"token": t})
            if path == "/api/command":
                body = self.rfile.read(length).decode() if length else q.get("cmd", "")
                return self._send(200, {"ok": command(body or q.get("cmd", ""))})
            if path == "/api/btaudio":
                body = json.loads(self.rfile.read(length).decode() or "{}") if length else {}
                return self._send(200, btaudio_set({**q, **body}))
            if path == "/api/tuner/start":
                TUNER.start(q.get("ref"), q.get("mute"))
                return self._send(200, TUNER.read())
            if path == "/api/tuner/mute":
                TUNER.set_mute(str(q.get("on", "1")).lower() in ("1", "true", "on"))
                return self._send(200, TUNER.read())
            if path == "/api/levels/reset":
                METER.reset()
                return self._send(200, METER.read())
            if path in ("/api/dev/key", "/api/dev/off"):
                if not dev_allowed(self.client_address[0], self.connection.getsockname()[0]):
                    return self._send(403, {"error": "Join the pedal's own hotspot to turn the terminal on or off"})
                body = json.loads(self.rfile.read(length).decode() or "{}") if length else {}
                return self._send(200, dev_set_key(body.get("key", "") if path == "/api/dev/key" else None))
            if path == "/api/tuner/stop":
                TUNER.stop()
                return self._send(200, {"ok": True})
            if path == "/api/btaudio/pair":
                return self._send(200, btaudio_pair())
            if path == "/api/btaudio/restart":
                return self._send(200, btaudio_restart())
            if path == "/api/btaudio/forget":
                body = json.loads(self.rfile.read(length).decode() or "{}") if length else {}
                return self._send(200, btaudio_forget({**q, **body}.get("address", "")))
            if path == "/api/metronome":
                body = json.loads(self.rfile.read(length).decode() or "{}") if length else {}
                return self._send(200, METRONOME.set({**q, **body}))
            if path == "/api/tonemap/get":
                return self._send(200, TONEMAP.get())
            if path == "/api/tonematch":
                body = json.loads(self.rfile.read(length).decode() or "{}") if length else {}
                try:
                    return self._send(200, tonematch_route(path, {**q, **body}))
                except (ValueError, RuntimeError) as e:
                    return self._send(400, {"error": str(e)})
            if path.startswith("/api/jam"):
                body = json.loads(self.rfile.read(length).decode() or "{}") if length else {}
                try:
                    return self._send(200, jam_route(path, {**q, **body}))
                except (ValueError, RuntimeError) as e:
                    return self._send(400, {"error": str(e)})
            if path.startswith("/api/looper"):
                body = json.loads(self.rfile.read(length).decode() or "{}") if length else {}
                try:
                    return self._send(200, looper_route(path, {**q, **body}))
                except (ValueError, RuntimeError) as e:
                    return self._send(400, {"error": str(e)})
            if path in ("/api/preset/tags", "/api/preset/order", "/api/setlist/save", "/api/setlist/remove", "/api/setlist/use"):
                body = json.loads(self.rfile.read(length).decode() or "{}") if length else {}
                return self._send(200, preset_meta_action(path, {**q, **body}))
            if path.startswith("/api/midi/"):
                body = json.loads(self.rfile.read(length).decode() or "{}") if length else {}
                return self._send(200, midi_action(path, {**q, **body}))
            if path == "/api/wifi/home":
                body = json.loads(self.rfile.read(length).decode() or "{}") if length else {}
                return self._send(200, home_network_set(body.get("op", "add"), body.get("ssid"), body.get("psk", ""),
                                                        join=body.get("join", True) is not False))
            if path == "/api/preset/delete":
                body = json.loads(self.rfile.read(length).decode() or "{}") if length else {}
                try:
                    return self._send(200, delete_preset(body.get("bundle", "")))
                except ValueError as e:
                    return self._send(409, {"error": str(e)})
            if path == "/api/preset/volume":
                body = json.loads(self.rfile.read(length).decode() or "{}") if length else {}
                return self._send(200, preset_volume({**q, **body}.get("db", 0)))
            if path == "/api/preset/import":
                # ?preview=1 with the zip: what it holds and what clashes; the zip is kept.
                # Then no body and ?mode=keep|replace|skip imports the kept zip.
                mode = q.get("mode") if q.get("mode") in ("keep", "replace", "skip") else "keep"
                if length == 0 and not q.get("preview"):
                    return self._send(200, import_presets(None, mode))
                if length <= 0 or length > 400 * 1024 * 1024:
                    return self._send(400, {"error": "bad size"})
                if q.get("preview"):       # straight to disk: models make big zips
                    got = 0
                    with open(IMPORT_ZIP + ".part", "wb") as f:
                        while got < length:
                            chunk = self.rfile.read(min(1 << 20, length - got))
                            if not chunk:
                                break
                            f.write(chunk)
                            got += len(chunk)
                    if got != length:
                        return self._send(400, {"error": "upload cut short"})
                    os.replace(IMPORT_ZIP + ".part", IMPORT_ZIP)
                    return self._send(200, import_preview(None))
                if length > 200 * 1024 * 1024:
                    return self._send(400, {"error": "bad size"})
                data = self.rfile.read(length)
                if len(data) != length:
                    return self._send(400, {"error": "upload cut short"})
                return self._send(200, import_presets(data, mode))
            if path.startswith("/api/board/") or path.startswith("/api/scene/") or path in ("/api/preset/save", "/api/master"):
                body = json.loads(self.rfile.read(length).decode() or "{}") if length else {}
                res = board_action(path, body, q)
                if path in ("/api/scene/save", "/api/scene/saveas", "/api/scene/rename", "/api/scene/remove"):
                    os.sync()
                return self._send(200, res)
            if path == "/api/update":
                # An update tarball from the app (which downloaded it from GitHub). ?sha256=...
                if length <= 0 or length > 100 * 1024 * 1024:
                    return self._send(400, {"error": "bad size"})
                if not re.fullmatch(r"[0-9a-f]{64}", q.get("sha256") or ""):
                    return self._send(400, {"error": "no checksum"})
                os.makedirs(UPDATE_DIR, exist_ok=True)
                dest = os.path.join(UPDATE_DIR, "incoming.tar.gz")
                remaining = length
                with open(dest + ".part", "wb") as f:
                    while remaining > 0:
                        chunk = self.rfile.read(min(65536, remaining))
                        if not chunk:
                            break
                        f.write(chunk)
                        remaining -= len(chunk)
                if remaining:
                    return self._send(400, {"error": "upload cut short"})
                os.replace(dest + ".part", dest)
                sig = q.get("sig") or ""
                if not re.fullmatch(r"[A-Za-z0-9+/=]{0,200}", sig):
                    return self._send(400, {"error": "bad signature"})
                run_update("apply", dest, q["sha256"], *([sig] if sig else []))
                return self._send(202, {"ok": True})
            if path == "/api/update/fetch":
                # The pedal downloads the latest update itself (it needs internet: home Wi-Fi or Ethernet).
                run_update("fetch")
                return self._send(202, {"ok": True})
            if path == "/api/update/rollback":
                run_update("rollback")
                return self._send(202, {"ok": True})
            if path.startswith("/api/system/"):
                code, res = system_action(path[len("/api/system/"):], q, self.client_address[0])
                return self._send(code, res)
            if path == "/api/models":
                # Raw upload from the app (TONE3000 download): .nam captures, or .wav cab IRs. ?name=...&default=1
                if length <= 0 or length > 50 * 1024 * 1024:
                    return self._send(400, {"error": "bad size"})
                is_ir = (q.get("name") or "").lower().endswith(".wav")
                folder = T3K_IR_DIR if is_ir else T3K_DIR
                os.makedirs(folder, exist_ok=True)
                dest = os.path.join(folder, safe_name(q.get("name")))
                tmp = dest + ".part"
                remaining = length
                with open(tmp, "wb") as f:
                    while remaining > 0:
                        chunk = self.rfile.read(min(65536, remaining))
                        if not chunk:
                            break
                        f.write(chunk)
                        remaining -= len(chunk)
                if remaining:
                    os.remove(tmp)
                    return self._send(400, {"error": "upload cut short"})
                os.replace(tmp, dest)
                shutil.chown(dest, "pistomp", "pistomp")
                os.sync()
                if q.get("default") == "1" and not is_ir:
                    set_current_model(dest)
                # What landed on the card, so the phone can check it before it lets go of its copy.
                return self._send(200, {"ok": True, "path": dest, "size": os.path.getsize(dest), "sha256": _sha256(dest)})
            if path == "/api/userfiles/rename":
                body = json.loads(self.rfile.read(length).decode() or "{}") if length else {}
                try:
                    return self._send(200, rename_user_file(body.get("path"), body.get("name")))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            if path == "/api/userfiles/remove":
                body = json.loads(self.rfile.read(length).decode() or "{}") if length else {}
                return self._send(200, remove_user_files(body.get("paths")))
            if path == "/api/models/default":
                p = os.path.realpath(os.path.join(USER_FILES, "NAM Models", q.get("path", "")))
                if not p.startswith(USER_FILES + "/") or not os.path.isfile(p):
                    return self._send(400, {"error": "no such model"})
                set_current_model(p)
                return self._send(200, {"ok": True})
            if path == "/api/config":
                updates, error = check_config(json.loads(self.rfile.read(length).decode() or "{}"))
                if error:
                    return self._send(400, {"error": error})
                write_conf(updates)
                if any(k.startswith("PSO_AP") or k.startswith("PSO_CLIENT") or k == "PSO_WIFI_MODE" for k in updates):
                    threading.Timer(1.5, set_wifi, args=("on",)).start()
                return self._send(200, {"ok": True})
            if path == "/api/power":
                action = q.get("action")
                if action in ("reboot", "poweroff"):
                    threading.Timer(1.0, subprocess.call, args=(["systemctl", action],)).start()
                    return self._send(200, {"ok": True})
                return self._send(400, {"error": "action"})
            return self._send(404, {"error": "not found"})
        except Exception as e:  # noqa: BLE001
            return self._send(500, {"error": plain_error(e)})


class QuietServer(ThreadingHTTPServer):
    """A phone that walks off mid-answer (Wi-Fi drop, app closed) is normal: no traceback in the journal for it."""
    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def diag():
    """What's wrong, in one place: failed services, CPU speed, temperature, dropouts, sound cards, recent problems."""
    def read(p):
        try:
            return open(p).read().strip()
        except OSError:
            return ""
    cpu = []
    for pol in sorted(glob.glob("/sys/devices/system/cpu/cpufreq/policy*")):
        cur, mx, top = (read(os.path.join(pol, f)) for f in ("scaling_cur_freq", "scaling_max_freq", "cpuinfo_max_freq"))
        cpu.append({"policy": os.path.basename(pol), "governor": read(os.path.join(pol, "scaling_governor")),
                    "mhz": int(cur or 0) // 1000, "max_mhz": int(mx or 0) // 1000, "top_mhz": int(top or 0) // 1000,
                    "capped": bool(mx and top and int(mx) < int(top))})
    temps = [int(t) / 1000 for t in (read(z) for z in glob.glob("/sys/class/thermal/thermal_zone*/temp")) if t.lstrip("-").isdigit()]
    journal = sh(["journalctl", "-b", "--no-pager", "-o", "short-monotonic", "-n", "100",
                  "-u", "jack", "-u", "mod-host", "-u", "mod-ui", "-u", "pso-*"], timeout=10)
    return {
        "failed": sh(["systemctl", "--failed", "--plain", "--no-legend"]).splitlines(),
        "cpu": cpu,
        "temp_c": max(temps) if temps else None,
        "xruns": sh(["sh", "-c", "journalctl -b -u jack --no-pager -o cat | grep -ci xrun"], timeout=10) or "0",
        "cards": read("/proc/asound/cards"),
        "problems": sh(["journalctl", "-b", "-p", "warning", "--no-pager", "-o", "short-monotonic", "-n", "40"], timeout=10).splitlines(),
        "journal": journal.splitlines(),
        "dropouts": TRACE.events[-10:],
    }


def log_report():
    import logreport
    bt = []
    for line in sh(["bluetoothctl", "devices"], timeout=5).splitlines():
        w = line.split(" ", 2)
        if len(w) == 3 and w[0] == "Device":
            bt.append(w[2].strip())
    extra = {"jack": sh(["sh", "-c", "journalctl -b -u jack --no-pager -o cat | grep -i -c xrun"], timeout=10) + " dropout lines",
             "update": json.dumps(update_status(), default=str)[:4000],
             "dropouts, what was going on at each (the last 40)": xruntrace.text(TRACE.events)}
    return logreport.build(sh, tune.read_conf(), read_version(), diag(), token=api_token(), hostname=socket.gethostname(),
                           bt_names=bt, extra=extra)


def http_server():
    srv = QuietServer(("0.0.0.0", API_PORT), Api)
    srv.daemon_threads = True
    srv.serve_forever()


# ------------------------------------------------------------------ Bluetooth LE
def run_ble():
    import dbus
    import dbus.exceptions
    import dbus.mainloop.glib
    import dbus.service
    from gi.repository import GLib

    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    BLUEZ = "org.bluez"
    GATT_MGR = "org.bluez.GattManager1"
    ADV_MGR = "org.bluez.LEAdvertisingManager1"
    PROPS = "org.freedesktop.DBus.Properties"
    OM = "org.freedesktop.DBus.ObjectManager"

    class InvalidArgs(dbus.exceptions.DBusException):
        _dbus_error_name = "org.freedesktop.DBus.Error.InvalidArgs"

    class Failed(dbus.exceptions.DBusException):
        _dbus_error_name = "org.bluez.Error.Failed"

    def find_adapter():
        objs = dbus.Interface(bus.get_object(BLUEZ, "/"), OM).GetManagedObjects()
        for path, ifaces in objs.items():
            if GATT_MGR in ifaces and ADV_MGR in ifaces:
                return path
        return None

    class Application(dbus.service.Object):
        def __init__(self):
            self.path = "/org/pso"
            self.services = []
            dbus.service.Object.__init__(self, bus, self.path)

        @dbus.service.method(OM, out_signature="a{oa{sa{sv}}}")
        def GetManagedObjects(self):
            resp = {}
            for s in self.services:
                resp[s.get_path()] = s.get_properties()
                for c in s.characteristics:
                    resp[c.get_path()] = c.get_properties()
            return resp

    class Service(dbus.service.Object):
        def __init__(self, index, uuid):
            self.path = "/org/pso/service%d" % index
            self.uuid = uuid
            self.characteristics = []
            dbus.service.Object.__init__(self, bus, self.path)

        def get_path(self):
            return dbus.ObjectPath(self.path)

        def get_properties(self):
            return {"org.bluez.GattService1": {
                "UUID": self.uuid, "Primary": True,
                "Characteristics": dbus.Array([c.get_path() for c in self.characteristics], signature="o")}}

        @dbus.service.method(PROPS, in_signature="s", out_signature="a{sv}")
        def GetAll(self, interface):
            return self.get_properties()["org.bluez.GattService1"]

    class Characteristic(dbus.service.Object):
        def __init__(self, service, index, uuid, flags):
            self.path = service.path + "/char%d" % index
            self.uuid, self.flags, self.service = uuid, flags, service
            self.notifying = False
            dbus.service.Object.__init__(self, bus, self.path)

        def get_path(self):
            return dbus.ObjectPath(self.path)

        def get_properties(self):
            return {"org.bluez.GattCharacteristic1": {
                "Service": self.service.get_path(), "UUID": self.uuid,
                "Flags": dbus.Array(self.flags, signature="s")}}

        @dbus.service.method(PROPS, in_signature="s", out_signature="a{sv}")
        def GetAll(self, interface):
            return self.get_properties()["org.bluez.GattCharacteristic1"]

        @dbus.service.signal(PROPS, signature="sa{sv}as")
        def PropertiesChanged(self, interface, changed, invalidated):
            pass

        def value(self):
            return b""

        @dbus.service.method("org.bluez.GattCharacteristic1", in_signature="a{sv}", out_signature="ay")
        def ReadValue(self, options):
            data = self.value()
            off = int(options.get("offset", 0))
            return dbus.Array(data[off:], signature="y")

        @dbus.service.method("org.bluez.GattCharacteristic1", in_signature="aya{sv}")
        def WriteValue(self, value, options):
            raise Failed("not writable")

        @dbus.service.method("org.bluez.GattCharacteristic1")
        def StartNotify(self):
            self.notifying = True
            STATE["ble_client"] = True

        @dbus.service.method("org.bluez.GattCharacteristic1")
        def StopNotify(self):
            self.notifying = False
            STATE["ble_client"] = False

        def notify(self):
            if self.notifying:
                self.PropertiesChanged("org.bluez.GattCharacteristic1",
                                       {"Value": dbus.Array(self.value(), signature="y")}, [])

    class StatusChar(Characteristic):
        def value(self):
            return json.dumps(compact_status(), separators=(",", ":")).encode()

    class PresetsChar(Characteristic):
        def value(self):
            with LOCK:
                items = [[p["i"], p["title"][:28]] for p in STATE["presets"]]
                cur = next((p["i"] for p in STATE["presets"] if p["bundle"] == STATE["board_path"]), -1)
            return json.dumps({"c": cur, "p": items}, separators=(",", ":")).encode()

    class WifiChar(Characteristic):
        """The hotspot's name and password, so a paired phone can always join (even after a change), and the
        API key, so it can also reach the pedal on other networks."""
        def value(self):
            c = tune.read_conf()
            return json.dumps({"s": c.get("PSO_AP_SSID") or identity(), "p": c.get("PSO_AP_PSK") or FACTORY_PSK,
                               "m": c.get("PSO_WIFI_MODE", "auto"), "k": api_token()}, separators=(",", ":")).encode()

        def WriteValue(self, value, options):
            """A home network from a paired phone, {"s": name, "p": password}: the pedal joins it."""
            try:
                o = json.loads(bytes(value).decode())
                home_network_set("add", o.get("s"), o.get("p") or "")
            except (ValueError, AttributeError, KeyError) as e:
                raise InvalidArgs(str(e) or "bad network") from None

    class CommandChar(Characteristic):
        def WriteValue(self, value, options):
            cmd = bytes(value).decode(errors="ignore")
            # Bluetooth gets preset and Wi-Fi control only; power and settings need Wi-Fi + the app.
            if not re.fullmatch(r"load:\d+|next|prev|snap:\d+|wifi:(on|off|restart)|apply|btpair", cmd.strip()):
                raise InvalidArgs("unknown command")
            threading.Thread(target=command, args=(cmd,), daemon=True).start()

    class Advertisement(dbus.service.Object):
        def __init__(self):
            self.path = "/org/pso/adv0"
            dbus.service.Object.__init__(self, bus, self.path)

        @dbus.service.method(PROPS, in_signature="s", out_signature="a{sv}")
        def GetAll(self, interface):
            return {"Type": "peripheral",
                    "ServiceUUIDs": dbus.Array([SERVICE_UUID], signature="s"),
                    "LocalName": dbus.String(identity()),
                    "Includes": dbus.Array([], signature="s")}

        @dbus.service.method("org.bluez.LEAdvertisement1")
        def Release(self):
            pass

    class Rejected(dbus.exceptions.DBusException):
        _dbus_error_name = "org.bluez.Error.Rejected"

    class PairAgent(dbus.service.Object):
        """Just Works pairing, only inside a window: 3 minutes after power-on (the app) or the one opened
        from the app (phone audio). Outside them the adapter isn't even pairable."""
        def _allow(self, device):
            if pairing_open():
                try:
                    dbus.Interface(bus.get_object(BLUEZ, device), PROPS).Set("org.bluez.Device1", "Trusted", dbus.Boolean(True))
                except dbus.exceptions.DBusException:
                    pass
                return True
            try:
                return bool(dbus.Interface(bus.get_object(BLUEZ, device), PROPS).Get("org.bluez.Device1", "Paired"))
            except dbus.exceptions.DBusException:
                return False

        @dbus.service.method("org.bluez.Agent1")
        def Release(self):
            pass

        @dbus.service.method("org.bluez.Agent1", in_signature="os")
        def AuthorizeService(self, device, uuid):
            if not self._allow(device):
                raise Rejected("not pairing")

        @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="s")
        def RequestPinCode(self, device):
            if not self._allow(device):
                raise Rejected("not pairing")
            return "0000"

        @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="u")
        def RequestPasskey(self, device):
            if not self._allow(device):
                raise Rejected("not pairing")
            return dbus.UInt32(0)

        @dbus.service.method("org.bluez.Agent1", in_signature="ouq")
        def DisplayPasskey(self, device, passkey, entered):
            pass

        @dbus.service.method("org.bluez.Agent1", in_signature="os")
        def DisplayPinCode(self, device, pincode):
            pass

        @dbus.service.method("org.bluez.Agent1", in_signature="ou")
        def RequestConfirmation(self, device, passkey):
            if not self._allow(device):
                raise Rejected("not pairing")

        @dbus.service.method("org.bluez.Agent1", in_signature="o")
        def RequestAuthorization(self, device):
            if not self._allow(device):
                raise Rejected("not pairing")

        @dbus.service.method("org.bluez.Agent1")
        def Cancel(self):
            pass

    loop = GLib.MainLoop()
    adapter = None
    for _ in range(60):  # the UWE5622 Bluetooth firmware can take a while
        try:
            adapter = find_adapter()
        except dbus.exceptions.DBusException:
            adapter = None
        if adapter:
            break
        time.sleep(5)
    if not adapter:
        log("no Bluetooth adapter with LE advertising; continuing without Bluetooth")
        return
    def bluez_owner(name):
        if not name:  # bluetoothd restarted: our advertisement and services are gone with it
            log("bluetoothd went away")
            loop.quit()

    bus.watch_name_owner(BLUEZ, bluez_owner)
    props = dbus.Interface(bus.get_object(BLUEZ, adapter), PROPS)
    try:
        props.Set("org.bluez.Adapter1", "Powered", dbus.Boolean(True))
        props.Set("org.bluez.Adapter1", "Alias", dbus.String(identity()))
    except dbus.exceptions.DBusException as e:
        log("adapter setup:", e)

    try:
        pair_agent = PairAgent(bus, "/org/pso/agent")
        am = dbus.Interface(bus.get_object(BLUEZ, "/org/bluez"), "org.bluez.AgentManager1")
        am.RegisterAgent(pair_agent, "NoInputNoOutput")
        am.RequestDefaultAgent(pair_agent)
    except dbus.exceptions.DBusException as e:
        log("pairing agent:", e)

    app = Application()
    svc = Service(0, SERVICE_UUID)
    st_c = StatusChar(svc, 0, STATUS_UUID, ["read", "notify"])
    pr_c = PresetsChar(svc, 1, PRESETS_UUID, ["read"])
    # Commands and the Wi-Fi password need an encrypted link, which needs a paired phone.
    cm_c = CommandChar(svc, 2, COMMAND_UUID, ["encrypt-write"])
    wf_c = WifiChar(svc, 3, WIFI_UUID, ["encrypt-read", "encrypt-write"])
    svc.characteristics = [st_c, pr_c, cm_c, wf_c]
    app.services = [svc]
    adv = Advertisement()

    def ok(*_):
        global BLE_PAIR_UNTIL
        BLE_PAIR_UNTIL = time.time() + BLE_PAIR_SECONDS
        with LOCK:
            STATE["ble"] = True
            mark("t_ble")
        log("Bluetooth LE ready on", adapter)

    def err(e):
        log("Bluetooth registration failed:", e)
        loop.quit()

    gatt = dbus.Interface(bus.get_object(BLUEZ, adapter), GATT_MGR)
    advm = dbus.Interface(bus.get_object(BLUEZ, adapter), ADV_MGR)
    gatt.RegisterApplication(app.path, {}, reply_handler=ok, error_handler=err)
    advm.RegisterAdvertisement(adv.path, {}, reply_handler=lambda: None, error_handler=err)

    pairable = [None]

    def tick():
        try:
            st_c.notify()
        except Exception as e:  # noqa: BLE001
            log("notify:", e)
        want = pairing_open()
        if want != pairable[0]:
            try:
                props.Set("org.bluez.Adapter1", "PairableTimeout", dbus.UInt32(0))
                props.Set("org.bluez.Adapter1", "Pairable", dbus.Boolean(want))
                pairable[0] = want
            except dbus.exceptions.DBusException as e:
                log("pairable:", e)
        return True

    GLib.timeout_add_seconds(2, tick)
    loop.run()


def uptime():
    try:
        return float(open("/proc/uptime").read().split()[0])
    except (OSError, ValueError, IndexError):
        return 0.0


# ------------------------------------------------------------------ API key
# On the pedal's own hotspot the Wi-Fi password already keeps strangers out. Anywhere else (home Wi-Fi,
# Ethernet, a phone's hotspot) every API call needs the pedal's key. A phone gets the key once: over the
# pedal's hotspot, or over Bluetooth after pairing. The MOD editor (80) and file manager (8081) can't take
# a key, so a firewall lets them answer only the hotspot and phones that have shown the key.
HOTSPOT_IP = "10.42.0.1"
TOKEN_FILE = "/var/lib/pso/api-token"
WEB_PORTS = ("80", "8081")
WEB_MAX = 16
WEB_ALLOWED = []
_TOKEN = None
_TOKEN_LOCK = threading.Lock()


def on_hotspot(addr, local):
    """A phone on the pedal's own hotspot: it came in on 10.42.0.1 from 10.42.0.x."""
    return local == HOTSPOT_IP and addr.startswith("10.42.0.") and addr != HOTSPOT_IP


def api_token(new=False):
    global _TOKEN
    with _TOKEN_LOCK:
        if _TOKEN and not new:
            return _TOKEN
        if not new:
            try:
                with open(TOKEN_FILE) as f:
                    t = f.read().strip()
                if re.fullmatch(r"[0-9a-f]{48}", t):
                    _TOKEN = t
                    return t
            except OSError:
                pass
        t = secrets.token_hex(24)
        os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
        tmp = TOKEN_FILE + ".part"
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(t + "\n")
        os.replace(tmp, TOKEN_FILE)
        _TOKEN = t
        return t


def token_ok(header):
    if not header or not header.startswith("Bearer "):
        return False
    return hmac.compare_digest(header[7:].strip().encode(), api_token().encode())


def ipt(*args):
    try:
        r = subprocess.run(["iptables", "-w", "5"] + list(args), capture_output=True, text=True, timeout=10)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def web_firewall():
    """Editor and file manager: only loopback, the hotspot, and phones that showed the key."""
    ipt("-N", "PSO_WEB")
    ipt("-F", "PSO_WEB")
    for rule in (["-i", "lo", "-j", "ACCEPT"],
                 ["-s", "10.42.0.0/24", "-d", HOTSPOT_IP, "-j", "ACCEPT"],
                 ["-p", "tcp", "-j", "REJECT", "--reject-with", "tcp-reset"]):
        ipt("-A", "PSO_WEB", *rule)
    for port in WEB_PORTS:
        for _ in range(8):  # drop the jump from an earlier start of the agent
            if not ipt("-D", "INPUT", "-p", "tcp", "--dport", port, "-j", "PSO_WEB"):
                break
        if not ipt("-I", "INPUT", "-p", "tcp", "--dport", port, "-j", "PSO_WEB"):
            log("firewall: could not guard port", port)
    del WEB_ALLOWED[:]


def web_allow(addr):
    if addr in WEB_ALLOWED or ":" in addr:
        return
    if len(WEB_ALLOWED) >= WEB_MAX:
        ipt("-D", "PSO_WEB", "-s", WEB_ALLOWED.pop(0), "-j", "ACCEPT")
    if ipt("-I", "PSO_WEB", "1", "-s", addr, "-j", "ACCEPT"):
        WEB_ALLOWED.append(addr)


# ------------------------------------------------------------------ developer terminal
# The app's root terminal logs in over SSH with a key it makes itself. Only a phone on the pedal's own
# hotspot may hand the pedal that key: someone on a shared Wi-Fi the pedal joined can't.
ROOT_KEYS = "/root/.ssh/authorized_keys"
APP_TAG = "pso-app"
KEY_RE = re.compile(r"^(ssh-rsa|ssh-ed25519|ecdsa-sha2-nistp256) [A-Za-z0-9+/=]{60,8192}$")


def dev_allowed(addr, local):
    return on_hotspot(addr, local) or addr in ("127.0.0.1", "::1")


def dev_keys():
    try:
        with open(ROOT_KEYS) as f:
            return f.read().splitlines()
    except OSError:
        return []


def dev_status():
    return {"on": any(l.endswith(" " + APP_TAG) for l in dev_keys()),
            "ssh": subprocess.run(["systemctl", "is-active", "--quiet", "ssh"]).returncode == 0}


def dev_set_key(key):
    """Put the app's key in root's authorized_keys (replacing an older one of the app's); None takes it out."""
    if key is not None:
        key = " ".join(key.strip().split()[:2])
        if not KEY_RE.match(key):
            raise ValueError("that is not an SSH public key")
    lines = [l for l in dev_keys() if not l.endswith(" " + APP_TAG)]
    if key:
        lines.append(key + " " + APP_TAG)
    os.makedirs("/root/.ssh", mode=0o700, exist_ok=True)
    tmp = ROOT_KEYS + ".part"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write("".join(l + "\n" for l in lines))
    os.replace(tmp, ROOT_KEYS)
    if key:
        subprocess.run(["systemctl", "enable", "--now", "ssh"], check=False, timeout=20)
    return dev_status()


# ------------------------------------------------------------------ boot time
BOOTS = "/var/lib/pso/boots.json"
MARKS = "/run/pso/boot-marks.json"  # survives agent restarts, not reboots


def load_marks():
    try:
        with open(MARKS) as f:
            STATE.update({k: v for k, v in json.load(f).items() if k in ("t_sound", "t_ble")})
    except (OSError, ValueError):
        pass


def mark(name):
    """Remember when something was first ready on this boot (call with LOCK held)."""
    if STATE.get(name) is not None:
        return
    STATE[name] = round(uptime(), 1)
    try:
        os.makedirs(os.path.dirname(MARKS), exist_ok=True)
        with open(MARKS, "w") as f:
            json.dump({k: STATE.get(k) for k in ("t_sound", "t_ble")}, f)
    except OSError:
        pass


STARTED_ID = "39f53479d3a045ac8e11786248231fbf"   # systemd's "Started <unit>" journal message


UPDATE_DIR = "/var/lib/pso/update"


def read_version():
    try:
        return open("/etc/pso/version").read().strip()
    except OSError:
        return "dev"


def update_status():
    """Version, the last update's state (installing, trial, done, failed, rolled_back) and whether "Go back" can."""
    st = {}
    try:
        st = json.load(open(os.path.join(UPDATE_DIR, "state")))
    except (OSError, ValueError):
        pass
    running = sh(["systemctl", "is-active", "pso-update-run.service"]).strip() in ("active", "activating")
    return {"version": open("/etc/pso/version").read().strip() if os.path.exists("/etc/pso/version") else "dev",
            "state": "running" if running else st.get("state", ""), "detail": st.get("detail", ""),
            "at": st.get("at"), "can_go_back": os.path.isdir(os.path.join(UPDATE_DIR, "backup", "files")),
            "previous": st.get("previous", ""),
            # the update's In/Out/Split/Mixer wait (pso-update stages them) for the next audio start
            "restart_audio": os.path.isfile("/var/lib/pso/routing-staged/pso-routing.so"),
            "signed_only": os.path.exists("/etc/pso/update-key.pem")}


SYSUPDATE = "/usr/local/sbin/pso-sysupdate"
SYSUPDATE_STATUS = "/run/pso/sysupdate.json"
BASE_RE = re.compile(r"^https?://[A-Za-z0-9.\-]+(:\d{1,5})?(/[A-Za-z0-9._~/-]*)?$")


_SYS_CACHE = {"at": 0, "out": {}}


def system_status():
    """Full system updates (A/B): the slots, the last update, the one running now (docs/UPDATES.md). The slots
    are read every 15 s at most (the app asks every 2 s while an update runs); the progress always fresh."""
    if time.time() - _SYS_CACHE["at"] > 15:
        try:
            _SYS_CACHE["out"] = json.loads(sh([SYSUPDATE, "status"], timeout=30) or "{}")
        except ValueError:
            _SYS_CACHE["out"] = {"ab": False, "why_not": "the updater didn't answer"}
        _SYS_CACHE["at"] = time.time()
    out = dict(_SYS_CACHE["out"])
    try:
        out["progress"] = json.load(open(SYSUPDATE_STATUS))
    except (OSError, ValueError):
        pass
    running = sh(["systemctl", "is-active", "pso-sysupdate-run.service"]).strip() in ("active", "activating")
    out["running"] = running
    prog = out.get("progress") or {}
    if not running and prog.get("state") in ("checking", "reading", "writing", "verifying", "finishing"):
        prog["state"] = "stopped"          # the updater ended without saying so (stopped, or the pedal restarted)
        out["progress"] = prog
    return out


def system_action(action, q, client):
    """check, install, cancel, go-back, restart. base: where the update's files are (GitHub by default); relay:
    a port on the phone asking, which relays GitHub for a pedal without internet."""
    base = q.get("base") or ""
    if q.get("relay"):
        if not re.fullmatch(r"\d{2,5}", q["relay"]):
            return 400, {"error": "bad relay port"}
        base = "http://%s:%s/r" % (client, q["relay"])
    if base and not BASE_RE.match(base):
        return 400, {"error": "bad update address"}
    extra = ["--base", base] if base else []
    if action == "check":
        quick = ["--quick"] if q.get("quick") else []
        try:
            r = subprocess.run([SYSUPDATE, "check"] + quick + extra, capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired:
            return 502, {"error": "the pedal can't reach the update"}
        try:
            res = json.loads(r.stdout or "{}")
        except ValueError:
            res = {"error": r.stderr.strip()[-300:] or "the updater didn't answer"}
        return (200 if r.returncode == 0 else 502), res
    _SYS_CACHE["at"] = 0
    if action == "install":
        if sh(["systemctl", "is-active", "pso-sysupdate-run.service"]).strip() in ("active", "activating"):
            return 409, {"error": "an update is already running"}
        sh(["systemctl", "reset-failed", "pso-sysupdate-run.service"])
        # Below the audio: an update never takes CPU or the card from the sound.
        subprocess.Popen(["systemd-run", "--quiet", "--unit=pso-sysupdate-run", "--collect", "-p", "Nice=19",
                          "-p", "IOSchedulingClass=idle", "-p", "CPUSchedulingPolicy=batch", SYSUPDATE, "install"] + extra)
        return 202, {"ok": True}
    if action == "cancel":
        sh(["systemctl", "stop", "pso-sysupdate-run.service"])
        try:
            st = json.load(open(SYSUPDATE_STATUS))
            st.update(state="stopped", note="Stopped. The pedal stays on the system it runs.")
            with open(SYSUPDATE_STATUS + ".tmp", "w") as f:
                json.dump(st, f)
            os.replace(SYSUPDATE_STATUS + ".tmp", SYSUPDATE_STATUS)
        except (OSError, ValueError):
            pass
        return 200, {"ok": True}
    if action == "go-back":
        r = subprocess.run([SYSUPDATE, "go-back"], capture_output=True, text=True, timeout=60)
        try:
            res = json.loads(r.stdout or "{}")
        except ValueError:
            res = {}
        return (200, {"ok": True}) if r.returncode == 0 else (409, {"error": res.get("error") or r.stderr.strip()[-300:]})
    if action == "restart":
        threading.Timer(1.0, lambda: subprocess.run(["systemctl", "reboot"], check=False)).start()
        return 202, {"ok": True}
    return 404, {"error": "unknown"}


def run_update(*args):
    """pso-update in its own unit: it restarts this agent, so it can't be a child of it."""
    sh(["systemctl", "reset-failed", "pso-update-run.service"])
    subprocess.Popen(["systemd-run", "--quiet", "--unit=pso-update-run", "--collect",
                      "/usr/local/sbin/pso-update", *args])


def unit_starts(unit):
    """Seconds after the kernel started at which a unit started, each time on this boot (from the journal)."""
    out = []
    for line in sh(["journalctl", "-b", "-o", "json", "--no-pager", "--output-fields=__MONOTONIC_TIMESTAMP",
                    "MESSAGE_ID=" + STARTED_ID, "UNIT=" + unit]).splitlines():
        try:
            out.append(round(int(json.loads(line)["__MONOTONIC_TIMESTAMP"]) / 1e6, 1))
        except (ValueError, KeyError, TypeError):
            pass
    return sorted(out)


def unit_ready_s(unit):
    """Seconds after the kernel started at which a unit first became active on this boot (None if it never did).
    systemd's ActiveEnterTimestamp is the latest start: after an audio restart it said JACK took minutes."""
    starts = unit_starts(unit)
    if starts:
        return starts[0]
    v = sh(["systemctl", "show", "-p", "ActiveEnterTimestampMonotonic", "--value", unit]).strip()
    return round(int(v) / 1e6, 1) if v.isdigit() and int(v) > 0 else None


def boot_info():
    """When each part of the pedal was ready on this boot, the slowest services, and earlier boots."""
    mgr = {}
    for line in sh(["systemctl", "show", "-p", "UserspaceTimestampMonotonic", "-p", "FinishTimestampMonotonic"]).splitlines():
        k, _, v = line.partition("=")
        mgr[k] = round(int(v) / 1e6, 1) if v.isdigit() and int(v) > 0 else None
    with LOCK:
        t_sound, t_ble = STATE.get("t_sound"), STATE.get("t_ble")
    steps = [("Linux started", mgr.get("UserspaceTimestampMonotonic")),
             ("Audio engine", unit_ready_s("jack.service")),
             ("Sound (preset playing)", t_sound),
             ("Wi-Fi", unit_ready_s("pso-network.service")),
             ("Bluetooth", t_ble),
             ("Editor started", unit_ready_s("mod-ui.service")),
             ("Everything started", mgr.get("FinishTimestampMonotonic"))]
    slow = []
    for line in sh(["systemd-analyze", "blame", "--no-pager"]).splitlines()[:8]:
        m = re.match(r"\s*(?:(\d+)min )?([\d.]+)(ms|s) (\S+)", line)
        if m:
            sec = float(m.group(2)) / (1000 if m.group(3) == "ms" else 1) + 60 * int(m.group(1) or 0)
            slow.append({"name": m.group(4), "s": round(sec, 1)})
    info = {"steps": [{"name": n, "s": t} for n, t in steps], "slowest": slow,
            "audio_starts": len(unit_starts("jack.service")),
            "before_linux": "U-Boot, about 2 s, not measured", "history": boot_history()}
    try:                                    # the last audio restart, step by step (pso-audio-restart writes it)
        info["audio_restart"] = json.load(open("/run/pso/audio-restart.json"))
    except (OSError, ValueError):
        pass
    return info


def boot_history():
    try:
        with open(BOOTS) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def boot_recorder():
    """Adds this boot to the history once sound and the app links are up (or after 3 minutes)."""
    try:
        boot_id = open("/proc/sys/kernel/random/boot_id").read().strip()
    except OSError:
        return
    if any(b.get("id") == boot_id for b in boot_history()):
        return
    while True:
        with LOCK:
            done = STATE.get("t_sound") is not None and STATE.get("t_ble") is not None
        if done or uptime() > 180:
            break
        time.sleep(5)
    time.sleep(10)  # let pso-network finish
    steps = {s["name"]: s["s"] for s in boot_info()["steps"]}
    entry = {"id": boot_id, "at": int(time.time() - uptime()), "version": read_text("/etc/pso/version"),
             "sound": steps.get("Sound (preset playing)"), "wifi": steps.get("Wi-Fi"),
             "bluetooth": steps.get("Bluetooth"), "finished": steps.get("Everything started")}
    hist = (boot_history() + [entry])[-10:]
    try:
        os.makedirs(os.path.dirname(BOOTS), exist_ok=True)
        with open(BOOTS + ".tmp", "w") as f:
            json.dump(hist, f)
        os.replace(BOOTS + ".tmp", BOOTS)
    except OSError as e:
        log("boot history:", e)


def read_text(path):
    try:
        return open(path).read().strip()
    except OSError:
        return ""


def led_loop():
    """Board LEDs follow the pedal's state (see leds.py)."""
    global LEDS
    m = tune.read_conf().get("PSO_LED_MAP")  # "dt": the device tree's LED names as they are
    if m:
        os.environ["PSO_LED_MAP"] = m
    LEDS = leds.Leds()
    wifi, wifi_at = "off", 0.0
    while True:
        try:
            now = time.time()
            conf = tune.read_conf()
            if conf.get("PSO_LEDS", "on").lower() == "off":
                LEDS.show(leds.OFF, leds.OFF)
                time.sleep(2)
                continue
            if now - wifi_at > 5:
                wifi, wifi_at = wifi_info()[0], now
            booting = uptime() < 120
            ble = STATE["ble"]
            ready = ble or wifi != "off"
            connected = now - STATE["last_client"] < 8 or STATE["ble_client"]
            ab = audio_backend()
            iface = interface_ok(ab)
            wifi_wanted = conf.get("PSO_WIFI_MODE", "auto") != "off"
            problem = not booting and (not iface or (wifi_wanted and wifi == "off") or not ble)
            LEDS.show(*leds.pattern(booting, ready, connected, pairing_open(), problem))
        except Exception as e:  # noqa: BLE001
            log("leds:", e)
        time.sleep(1)


def save_stereo_fix(gen=None):
    """A board that played an effect on one side only was rewired to both: keep it that way. Runs
    under LOAD_LOCK (Board.busy); saves only while the preset that was fixed is still the one loaded."""
    with LOCK:
        before = STATE["board_path"]
    current_board()
    with LOCK:
        title = STATE["board"]
        same = STATE["board_path"] == before and not STATE["want"]
    if not same or (gen is not None and BOARD and not BOARD.fresh(gen)):
        log("stereo fix not saved: another preset is loading")
        return
    try:
        modui_post("/pedalboard/save", {"title": title or "Preset", "asNew": "0"})
        log("board %s: stereo effects now play on both sides" % title)
    except Exception as e:  # noqa: BLE001
        log("stereo fix not saved:", e)


def builtin_irs():
    """The cab IRs the pedal makes itself (cabir.py): one added by an update (the open-back 1x12) is made on the next
    start, not only on a new image. Never overwrites one that is there."""
    try:
        import cabir
        d = os.path.join(USER_FILES, "Speaker Cabinets IRs", "piStompOrange")
        for name, stages in cabir.CABS.items():
            path = os.path.join(d, name)
            if not os.path.exists(path):
                cabir.write(path + ".part", stages)
                os.replace(path + ".part", path)
                for p in (d, path):
                    try:
                        shutil.chown(p, "pistomp", "pistomp")
                    except (LookupError, OSError):
                        pass
                log("made the cab IR", name)
    except Exception as e:  # noqa: BLE001
        log("cab IRs:", e)


def main():
    global BOARD
    load_marks()
    threading.Thread(target=builtin_irs, daemon=True).start()
    api_token()
    web_firewall()
    BOARD = Board(log)
    c = tune.read_conf()
    for k, key in (("PSO_MASTER_IN", "in"), ("PSO_MASTER_OUT", "out")):
        try:
            BOARD.master[key] = float(c.get(k) or 0)
        except ValueError:
            pass
    BOARD.on_stereo_fixed = save_stereo_fix
    BOARD.busy = LOAD_LOCK
    BOARD.plugin_cache = "/var/lib/pso/plugins.json"
    BOARD.plugin_dirs = [HOME + "/.lv2", "/usr/lib/lv2", "/usr/local/lib/lv2"]
    BOARD.start()
    threading.Thread(target=BOARD.prefetch_plugins, daemon=True).start()
    for target in (http_server, cpu_sampler, guard, board_poller, led_loop, boot_recorder):
        threading.Thread(target=target, daemon=True).start()
    MIDI.start()
    log("API on port %d" % API_PORT)
    try:
        run_ble()  # returns only if Bluetooth is unavailable or fails
    except Exception as e:  # noqa: BLE001
        log("Bluetooth error:", e)
    with LOCK:
        was_up = STATE["ble"]
        STATE["ble"] = False
        STATE["ble_client"] = False
    if was_up or os.path.exists("/sys/class/bluetooth/hci0"):
        # Adapter exists but registration broke: start again shortly (systemd restarts us).
        time.sleep(10)
        os._exit(1)
    # No adapter yet (the UWE5622 attach can take several tries): keep serving the API and
    # start again as soon as one shows up.
    while not os.path.exists("/sys/class/bluetooth/hci0"):
        time.sleep(10)
    log("Bluetooth adapter appeared; restarting")
    time.sleep(5)
    os._exit(1)


if __name__ == "__main__":
    main()
