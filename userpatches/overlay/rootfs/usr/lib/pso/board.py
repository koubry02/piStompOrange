"""Live model of the current pedalboard, kept in sync with mod-ui over its websocket.

The app edits the board through this module. Every change goes through mod-ui (websocket
param_set / patch_set, HTTP add / remove / connect), so mod-ui, mod-host, a browser on the
classic editor and the app all stay in step, and saving the board works as usual.
"""
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request

import websocket  # python3-websocket

MODUI = "http://127.0.0.1"
WS_URL = "ws://127.0.0.1/websocket"
CAPTURES = ["/graph/capture_1", "/graph/capture_2"]     # at least these; more come from mod-ui (add_hw_port)
PLAYBACKS = ["/graph/playback_1", "/graph/playback_2"]
SPLIT_URI = "https://github.com/koubry02/piStompOrange#split"
MIXER_URI = "https://github.com/koubry02/piStompOrange#merge"
IN_URI = "https://github.com/koubry02/piStompOrange#in"      # one interface input's trim
OUT_URI = "https://github.com/koubry02/piStompOrange#out"    # level, balance, mute of an output pair
IO_URIS = (IN_URI, OUT_URI)
IN_DEFAULTS = {"gain": 0.0, "hum": 0, "noise": 0, "noise_thresh": -70.0, "noise_depth": 15.0}
# the pickup built into the input (routing/pickup.h): on, your pickup (0 Auto), sounds like (0..19), position, tone
IN_PICKUP = {"pickup": 0, "pu_source": 0, "pu_target": 0, "pu_position": 0, "pu_tone": 1.0}
LANES = 4
# A NAM block added for one kind of TONE3000 capture carries its role in its instance name (kept in saved
# presets), so the app knows where an amp, a full rig, a pedal or an outboard capture belongs.
ROLES = {"NAM_amp": ("amp", "NAM amp"), "NAM_amp_cab": ("amp-cab", "NAM amp+cab"),
         "NAM_pedal": ("pedal", "NAM pedal"), "NAM_outboard": ("outboard", "NAM outboard"),
         "Tone_match_EQ": ("eq", "Tone match EQ")}


def role_of(inst):
    """The role a block's instance name gives it, e.g. /graph/NAM_amp_cab_2 -> ("amp-cab", "NAM amp+cab")."""
    base = re.sub(r"_\d+$", "", inst.split("/")[-1])
    return ROLES.get(base, ROLES.get(inst.split("/")[-1], (None, None)))

# What kind of effect a plugin is, for the app's groups. In this order: the picks (picks.json says), whole
# words in the name or URI that leave no doubt (a cab loader, a neural amp), the plugin's own LV2 class as
# mod-ui reports it, then words in the name. Whole words only: "IR" is not in "airwindows", "Amp" not in
# "Sample", "EQ" not in "frequency".
NAME_FIRST = [
    ("utility", r"\brecord|no delay line|compensation delay|\bdither|^amplifier\b|amplitude|trim\b|\bmidi\b|acceleration"),
    ("nam", r"neural|\bnam\b|aida|rt-neural"),
    ("cab", r"\bcab\b|cab\b|cabinet|cabsim|\bir\b|impulse|convol|zeroconvo"),
    ("dynamics", r"noise ?gate|\bgate\b|denois|noise repel|sustainer"),
    ("utility", r"\btuner\b|\btuna\b|looper|loopor|\bmeter\b|switchbox|toggleswitch|\bmixer\b|"
                r"\bgain\b|\bvolume\b|tinygain|\btrim\b|balance|\bvca\b|\bpan\b|panner|x-fade|crossover \d|splitter"),
    ("pitch", r"pitch|harmoni[sz]er|whammy|\bcapo\b|\bdrop\b|octav|\boc-2\b|detune|shifter|autotune"),
    ("eq", r"\bwah\b|wahwah|crybaby|\bgcb"),
    ("modulation", r"tremol|tremel|vibrato|chorus|flanger|phaser|rotary|leslie|whirl"),
    ("delay", r"\becho|delay"),
]
TAG_MAP = [
    ("delay", ("Delay",)),
    ("reverb", ("Reverb",)),
    ("modulation", ("Modulator", "Chorus", "Flanger", "Phaser")),
    ("drive", ("Distortion", "Waveshaper")),
    ("dynamics", ("Compressor", "Expander", "Gate", "Limiter", "Envelope")),
    ("amp", ("Amplifier",)),            # gain stages are caught by name first (Gain, Volume, Trim)
    ("dynamics", ("Dynamics",)),
    ("eq", ("Equaliser", "Parametric", "Multiband", "Filter", "Allpass", "Bandpass", "Comb", "Highpass", "Lowpass")),
    ("pitch", ("Pitch Shifter",)),
    ("amp", ("Simulator",)),
    ("utility", ("Utility", "Mixer", "Analyser", "Converter", "Function", "Spatial", "Spectral", "Generator",
                 "Instrument", "Oscillator", "MIDI")),
]
NAME_LAST = [
    ("reverb", r"reverb|\bverb|verb\b|\bhall\b|\bplate\b|\broom\b|ambien"),
    ("delay", r"delay|\becho|\bdub\b"),
    ("modulation", r"chorus|flang|phas|trem|vibrat|vibe|rotary|leslie|whirl|\bring"),
    ("drive", r"drive|dist|fuzz|muff|boost|screamer|overdr|\bclip|satur|crush|tube"),
    ("dynamics", r"comp|gate|limit|expand|sustain"),
    ("eq", r"\beq\b|equali|filter|\btone\b|\bbass\b|treble"),
    ("amp", r"\bamp\b|amplifier|preamp|\bhead\b"),
]
PICK_CATS = {}     # uri -> kind, from picks.json


def category_of(info):
    uri = info.get("uri", "")
    if uri in PICK_CATS:
        return PICK_CATS[uri]
    words = (info.get("name", "") + " " + uri.rsplit("/", 1)[-1].replace("#", " ")).lower()
    for key, rx in NAME_FIRST:
        if re.search(rx, words):
            return key
    cats = info.get("category") or []
    for key, tags in TAG_MAP:
        if any(t in cats for t in tags):
            return key
    for key, rx in NAME_LAST:
        if re.search(rx, words):
            return key
    return "utility"


def control_kind(port):
    """(toggle, options) for a control port. A setting with a few fixed values is a switch or a row of choices, not a
    knob: an on/off (toggled, or a whole number 0 or 1), a list (enumeration, or labelled points that name every
    whole number of the range), or a whole number with two to five values (mode 1 or 2, 1 to 3 voices)."""
    props = port.get("properties") or []
    r = port.get("ranges") or {}
    lo, hi = r.get("minimum", 0.0), r.get("maximum", 1.0)
    pts = [{"label": str(s.get("label", "")), "value": s.get("value")} for s in (port.get("scalePoints") or [])
           if isinstance(s.get("value"), (int, float))]
    pts.sort(key=lambda s: s["value"])
    if "toggled" in props:
        return True, []
    if "enumeration" in props:
        return False, pts
    whole = all(float(v).is_integer() for v in (lo, hi)) and hi > lo
    every = whole and hi - lo <= 15 and {float(s["value"]) for s in pts} == {float(v) for v in range(int(lo), int(hi) + 1)}
    if pts and every:
        return False, pts
    if "integer" in props and whole and hi - lo <= 4:
        if lo == 0 and hi == 1:
            return True, []
        labels = {float(s["value"]): s["label"] for s in pts}
        return False, [{"label": labels.get(float(v)) or str(v), "value": v} for v in range(int(lo), int(hi) + 1)]
    return False, []


PICKS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "picks.json")


def load_picks(path=PICKS_FILE):
    """The effects the app shows first: the best of each kind (picks.json, the reasons in docs/EFFECTS.md).
    The rest stay installed, for presets that use them and for "Show all effects". Fills PICK_CATS too."""
    try:
        with open(path) as f:
            picks = [p for p in json.load(f).get("picks", []) if p.get("uri")]
    except (OSError, ValueError, AttributeError, TypeError, KeyError):
        return set()
    PICK_CATS.update({p["uri"]: p["category"] for p in picks if p.get("category")})
    return {p["uri"] for p in picks}


PICKS = load_picks()

# Plugins that break on the pedal (found by rendering presets through the pedal's own plugins, scripts/presets/render):
# not offered, and refused when asked for. VeJa's British 1960A and Cabinet share state between copies: from the
# second copy on (after a preset change too) they put out garbage, +300 dB and more. Calf's Mono Compressor puts out
# NaN, then silence, when its first sound is already loud (a preset loaded while playing). rkr Vibe and VeJa Bass
# Cabinets read memory they never set (scripts/presets/render/torture.py, "dirty heap"): NaN, then silence.
BROKEN = {
    "http://VeJaPlugins.com/plugins/Release/veja-1960-cab":
        "The British 1960A screams after a preset change. Use the IR loader with a 1960 4x12 IR.",
    "http://VeJaPlugins.com/plugins/Release/cabsim":
        "The Cabinet block screams after a preset change. Use the IR loader with a cab IR.",
    "http://calf.sourceforge.net/plugins/MonoCompressor":
        "Calf's compressor goes silent when a preset loads while you play. Use ZamComp.",
    # these read memory they never set: after some preset changes, NaN and silence
    "http://rakarrack.sourceforge.net/effects.html#Vibe":
        "rkr Vibe goes silent after some preset changes. Use GxPhaser or a chorus.",
    "http://VeJaPlugins.com/plugins/Release/BassCab":
        "Bass Cabinets goes silent after some preset changes. Use the SVT's own cab or the IR loader.",
}


def http_json(path, data=None, timeout=15):
    req = urllib.request.Request(MODUI + path, data=data)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read().decode() or "null"
    try:
        return json.loads(body)
    except ValueError:
        return body


class Board:
    def __init__(self, log):
        self.log = log
        self.lock = threading.RLock()
        self.ws = None
        self.connected = False
        self.plugins = {}        # instance -> {uri, x, y, bypassed, label}
        self.params = {}         # instance -> {symbol: value}
        self.patches = {}        # instance -> {param uri: value}
        self.conns = set()       # (source port, target port), as the app sees it (In/Out folded away)
        self.raw = set()         # the connections mod-ui really has
        self.io = {}             # In/Out instances -> uri; they sit on the jacks, not in the chain
        self.hw_in = set(CAPTURES)
        self.hw_out = set(PLAYBACKS)
        self.loading = False
        self.cpu = 0.0
        self.xruns = 0
        self.edited = False
        self.bpm = 120.0
        self.version = 0         # bumps on every structural change
        self.info_cache = {}
        self.plugin_list = None
        self.plugin_lock = threading.Lock()
        self.plugin_cache = None     # file the effect list is kept in between starts
        self.plugin_dirs = []        # plugin folders; the cache is dropped when one changes
        self.clean_ok = False        # the running In block has hum and noise removal (new in an update: next audio start)
        self.levels_ok = False       # the running In/Out have the jack's own level and the master (same)
        self.pickup_ok = False       # the running In block has the pickup built in (same)
        self.master = {"in": 0.0, "out": 0.0}   # the pedal's master input and output (dB), not part of a preset
        self.tuner_mute = False      # silent while the tuner is open (every Out muted, each one's own mute kept)
        self.mute_before = {}        # Out instance -> its mute before the tuner muted it
        self.on_stereo_fixed = None  # called with the load's number after fix_stereo changed the board
        self.load_gen = 0            # bumps when a preset starts loading
        self.busy = threading.RLock()  # held around a load and the stereo fix after it (the agent shares its own)
        self.outputs = {}            # instance -> symbols mod-ui reports as outputs (meters): never set back
        self.bundle = ""             # the preset mod-ui last loaded (its folder)
        self.stash = None            # the board as it was when mod-ui went away (audio restart): put back after
        self.stash_max_age = 300.0   # s: an audio restart that took longer than this is not put back

    # ------------------------------------------------------------ websocket
    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            try:
                self.ws = websocket.WebSocketApp(
                    WS_URL, on_open=self._on_open, on_message=self._on_message,
                    on_close=self._on_close, on_error=lambda ws, e: None)
                self.ws.run_forever(ping_interval=20, ping_timeout=10)
            except Exception as e:  # noqa: BLE001
                self.log("board websocket:", e)
            self.connected = False
            time.sleep(3)

    def _on_open(self, ws):
        with self.lock:
            # mod-ui (re)started (Restart audio, a buffer change, the interface plugged in or out): it comes
            # back on the last saved preset, so keep what was playing, edits included, to put back after.
            if self.plugins or self.io:
                self.stash = self.capture()
            self._clear()
            self.connected = True
            self.version += 1
        # mod-ui (re)started: the plugins it knows may be new (an update brings a new In block)
        threading.Thread(target=self._check_clean, daemon=True).start()

    def _check_clean(self):
        self.info_cache.pop(IN_URI, None)
        ports = (self.info(IN_URI, timeout=30).get("ports") or {}).get("control") or {}
        self.clean_ok = any(p.get("symbol") == "hum" for p in ports.get("input") or [])
        self.pickup_ok = any(p.get("symbol") == "pickup" for p in ports.get("input") or [])
        self.info_cache.pop(OUT_URI, None)
        out = (self.info(OUT_URI, timeout=30).get("ports") or {}).get("control") or {}
        self.levels_ok = any(p.get("symbol") == "master" for p in out.get("input") or []) and \
            any(p.get("symbol") == "master" for p in ports.get("input") or [])

    def _on_close(self, ws, *a):
        self.connected = False

    def _on_message(self, ws, msg):
        cmd, _, rest = msg.partition(" ")
        try:
            if cmd == "ping":
                ws.send("pong"); return
            if cmd == "data_ready":
                ws.send("data_ready " + rest); return
            with self.lock:
                if cmd == "param_set":
                    inst, sym, val = rest.split(" ", 2)
                    v = float(val)
                    if sym == ":bypass" and inst in self.plugins:
                        self.plugins[inst]["bypassed"] = v > 0.5
                    self.params.setdefault(inst, {})[sym] = v
                elif cmd == "output_set":               # a plugin's output values (In: hum found, noise floor)
                    inst, sym, val = rest.split(" ", 2)
                    self.params.setdefault(inst, {})[sym] = float(val)
                    self.outputs.setdefault(inst, set()).add(sym)
                elif cmd == "patch_set":
                    parts = rest.split(" ", 3)
                    if len(parts) == 4:
                        inst, uri, _vt, val = parts
                        self.patches.setdefault(inst, {})[uri] = val.strip('"')
                elif cmd == "add":
                    d = rest.split(" ", 10)
                    inst = d[0]
                    if d[1] in IO_URIS:
                        self.io[inst] = d[1]
                        self._relink(); self.version += 1
                        return
                    self.plugins[inst] = {"uri": d[1], "x": float(d[2]), "y": float(d[3]),
                                          "bypassed": int(d[4]) != 0,
                                          "label": d[7].replace("_", " ") if len(d) > 7 else ""}
                    self.version += 1
                elif cmd == "remove":
                    if rest == ":all":
                        self._clear()
                    else:
                        self.plugins.pop(rest, None); self.params.pop(rest, None); self.patches.pop(rest, None)
                        self.io.pop(rest, None)
                        self.raw = {c for c in self.raw if not (c[0].startswith(rest + "/") or c[1].startswith(rest + "/"))}
                        self._relink()
                    self.version += 1
                elif cmd == "add_hw_port":
                    port = rest.split(" ", 1)[0]
                    if " audio " in " " + rest + " ":
                        if port.startswith("/graph/capture_"):
                            self.hw_in.add(port)
                        elif port.startswith("/graph/playback_"):
                            self.hw_out.add(port)
                elif cmd == "connect":
                    a, b = rest.split(" ", 1)
                    self.raw.add((a, b)); self._relink(); self.version += 1
                elif cmd == "disconnect":
                    a, b = rest.split(" ", 1)
                    self.raw.discard((a, b)); self._relink(); self.version += 1
                elif cmd == "loading_start":
                    self.loading = True
                    self.load_gen += 1
                    self._clear()
                    self.version += 1
                elif cmd == "loading_end":
                    self.loading = False; self.version += 1
                    threading.Thread(target=self._after_load, args=(self.load_gen,), daemon=True).start()
                elif cmd == "pedalboard_edited":
                    self.edited = rest.strip() == "1"
                elif cmd == "transport":
                    parts = rest.split(" ")
                    if len(parts) >= 3:
                        self.bpm = float(parts[2])
                elif cmd == "stats":
                    c, x = rest.split(" ", 1)
                    self.cpu, self.xruns = float(c), int(x)
        except (ValueError, IndexError):
            pass

    def _clear(self):
        self.plugins.clear(); self.params.clear(); self.patches.clear()
        self.conns.clear(); self.raw.clear(); self.io.clear(); self.outputs.clear()

    # ------------------------------------------------------------ audio restarts
    def capture(self):
        """The board as mod-ui has it now, edits included (call with the lock held)."""
        return {"at": time.time(), "bundle": self.bundle,
                "plugins": {i: dict(p) for i, p in self.plugins.items()}, "io": dict(self.io),
                "params": {i: {k: v for k, v in ps.items() if k not in self.outputs.get(i, ())}
                           for i, ps in self.params.items()},
                "patches": {i: dict(p) for i, p in self.patches.items()}, "raw": set(self.raw)}

    def current_bundle(self, timeout=5):
        try:
            path = http_json("/pedalboard/current", timeout=timeout)
        except Exception:  # noqa: BLE001
            return ""
        return path if isinstance(path, str) else ""

    def restore(self, stash):
        """After an audio restart mod-ui reloads the last saved preset: put back what played before it, with
        the edits that weren't saved (effects added or removed, cables, knobs, files, on/off). Only onto the
        same preset, and only once. Returns the number of changes made."""
        if not stash or time.time() - stash["at"] > self.stash_max_age:
            return 0
        if stash["bundle"] and self.current_bundle() != stash["bundle"]:
            return 0
        done = 0
        with self.lock:
            now = dict(self.plugins); now_io = dict(self.io); raw = set(self.raw)
        want = dict(stash["plugins"]); want_io = stash["io"]
        for inst in [i for i in list(now) + list(now_io) if i not in want and i not in want_io]:
            http_json("/effect/remove%s" % inst, timeout=30); done += 1
        for inst, uri in [(i, p["uri"]) for i, p in want.items() if now.get(i, {}).get("uri") != p["uri"]] + \
                         [(i, u) for i, u in want_io.items() if now_io.get(i) != u]:
            if inst in now or inst in now_io:
                http_json("/effect/remove%s" % inst, timeout=30)
                self._wait_for(lambda: inst not in self.plugins and inst not in self.io)
            p = want.get(inst, {})
            http_json("/effect/add%s?uri=%s&x=%f&y=%f" % (inst, urllib.parse.quote(uri, safe=""),
                                                          p.get("x", 0.0), p.get("y", 0.0)), timeout=30)
            self._wait_for(lambda: inst in self.plugins or inst in self.io)
            done += 1
        with self.lock:
            raw = set(self.raw)
        for a, b in sorted(raw - stash["raw"]):
            http_json("/effect/disconnect%s,%s" % (a, b)); done += 1
        for a, b in sorted(stash["raw"] - raw):
            http_json("/effect/connect%s,%s" % (a, b)); done += 1
        for inst, ps in stash["params"].items():
            with self.lock:
                have = dict(self.params.get(inst, {}))
            for sym, v in ps.items():
                if sym not in have or abs(have[sym] - v) > 1e-6:
                    self.set_param(inst, sym, v); done += 1
        for inst, ps in stash["patches"].items():
            with self.lock:
                have = dict(self.patches.get(inst, {}))
            for uri, v in ps.items():
                if have.get(uri) != v:
                    self.set_file(inst, uri, v); done += 1
        if done:
            self._settle()
        return done

    # ------------------------------------------------------------ In / Out on the jacks
    # An In block sits between an interface input and what it feeds, an Out block between a lane and a
    # pair of interface outputs. They are named after their jack, so the app never sees them as blocks:
    # the graph it gets has them folded away, and every connect/disconnect is mapped onto them.
    @staticmethod
    def in_inst(cap):
        return "/graph/pso_in_%d" % Board._jack_no(cap)

    @staticmethod
    def out_inst(pb):
        """(Out instance for this jack's pair, side 0 = left / 1 = right). Pairs are 1+2, 3+4, ..."""
        j = Board._jack_no(pb)
        first = j if j % 2 else j - 1
        return "/graph/pso_out_%d" % first, j - first

    def _relink(self):
        conns = set()
        for a, b in self.raw:
            na, nb = self._node(a), self._node(b)
            if self.io.get(nb) == IN_URI or self.io.get(na) == OUT_URI:
                continue                         # jack -> In, Out -> jack: inside the socket
            if self.io.get(na) == IN_URI:
                a = "/graph/capture_" + na.rsplit("_", 1)[1]
            if self.io.get(nb) == OUT_URI:
                b = "/graph/playback_%d" % (int(nb.rsplit("_", 1)[1]) + (1 if b.endswith("_r") else 0))
            conns.add((a, b))
        self.conns = conns

    def _real(self, a, b):
        """A connection as the app names it -> the ports mod-ui has to connect."""
        if a.startswith("/graph/capture_") and self.in_inst(a) in self.io:
            a = self.in_inst(a) + "/out"
        if b.startswith("/graph/playback_"):
            inst, side = self.out_inst(b)
            if inst in self.io:
                b = inst + ("/in_r" if side else "/in_l")
        return a, b

    def _ensure_io(self, jack):
        """The In or Out block for a jack, made the first time its level is changed."""
        is_in = jack.startswith("/graph/capture_")
        inst = self.in_inst(jack) if is_in else self.out_inst(jack)[0]
        if inst in self.io:
            return inst
        uri = IN_URI if is_in else OUT_URI
        y = 100.0 * self._jack_no(jack)
        res = http_json("/effect/add%s?uri=%s&x=%f&y=%f" % (inst, urllib.parse.quote(uri, safe=""),
                                                            -400.0 if is_in else 4000.0, y), timeout=30)
        if res is False or res is None or not self._wait_for(lambda: inst in self.io):
            raise RuntimeError("the pedal could not add the level control")
        if is_in:
            http_json("/effect/connect%s,%s" % (jack, inst + "/in"))
            with self.lock:
                old = [(a, b) for a, b in self.raw if a == jack and b != inst + "/in"]
            for a, b in old:                      # each one moves over: a few ms of silence, no jump
                http_json("/effect/disconnect%s,%s" % (a, b))
                http_json("/effect/connect%s,%s" % (inst + "/out", b))
        else:
            first = int(inst.rsplit("_", 1)[1])
            pair = ["/graph/playback_%d" % first, "/graph/playback_%d" % (first + 1)]
            for k, pb in enumerate(pair):
                if pb in self.hw_outs():
                    http_json("/effect/connect%s,%s" % (inst + ("/out_r" if k else "/out_l"), pb))
            with self.lock:
                old = [(a, b) for a, b in self.raw if b in pair and self._node(a) != inst]
            for a, b in old:
                http_json("/effect/disconnect%s,%s" % (a, b))
                http_json("/effect/connect%s,%s" % (a, inst + ("/in_r" if b == pair[1] else "/in_l")))
        self._settle()
        return inst

    def io_values(self, jack):
        if jack.startswith("/graph/capture_"):
            v = self.params.get(self.in_inst(jack), {})
            out = {k: v.get(k, d) for k, d in IN_DEFAULTS.items()}
            for k in ("hum", "noise"):
                out[k] = int(round(out[k]))
            if "hum_found" in v:
                out["hum_found"] = int(round(v["hum_found"]))
            if "hum_lines" in v:
                out["hum_lines"] = int(round(v["hum_lines"]))
            if "noise_floor" in v and v["noise_floor"] > -119:
                out["noise_floor"] = round(v["noise_floor"], 1)
            out["clean"] = self.clean_ok
            out["pickup_ok"] = self.pickup_ok
            if out["pickup_ok"]:
                for k, d in IN_PICKUP.items():
                    out[k] = v.get(k, d) if k == "pu_tone" else int(round(v.get(k, d)))
                out["pickup"] = out["pickup"] > 0
                out["pu_found_hz"] = round(v.get("pu_found_hz", 0.0))
                out["pu_found_type"] = int(round(v.get("pu_found_type", 0)))
                out["pu_sure"] = round(v.get("pu_sure", 0.0), 2)
            return out
        inst, side = self.out_inst(jack)
        v = self.params.get(inst, {})
        return {"level": v.get("level", 0.0), "pan": v.get("pan", 0.0), "mute": v.get("mute", 0.0) > 0.5,
                "own": v.get("level_r" if side else "level_l", 0.0)}

    def set_io(self, jack, values):
        """Input trim (gain, dB) with hum (0 off, 1 auto, 2 50 Hz, 3 60 Hz) and noise removal (0 off, 1 auto,
        2 manual; noise_thresh and noise_depth in dB), or output level (dB), balance (-100..100) and mute."""
        if not (jack.startswith("/graph/capture_") or jack.startswith("/graph/playback_")):
            raise KeyError(jack)
        limits = {"gain": (-24.0, 24.0), "level": (-60.0, 12.0), "own": (-60.0, 12.0), "pan": (-100.0, 100.0), "mute": (0.0, 1.0),
                  "hum": (0.0, 3.0), "noise": (0.0, 2.0), "noise_thresh": (-96.0, -30.0), "noise_depth": (0.0, 40.0),
                  "pickup": (0.0, 1.0), "pu_source": (0.0, 6.0), "pu_target": (0.0, 19.0), "pu_position": (0.0, 2.0),
                  "pu_tone": (0.0, 1.0)}
        if jack.startswith("/graph/capture_"):
            allowed = tuple(IN_DEFAULTS) if self.clean_ok else ("gain",)
            if self.pickup_ok:
                allowed += tuple(IN_PICKUP)
        else:
            allowed = ("level", "pan", "mute") + (("own",) if self.levels_ok else ())
        todo = {}
        for k in allowed:
            if k in values:
                v = values[k]
                v = (1.0 if v else 0.0) if isinstance(v, bool) else float(v)
                todo[k] = max(limits[k][0], min(limits[k][1], v))
        if not todo:
            return self.io_values(jack)
        inst = self._ensure_io(jack)
        for k, v in todo.items():
            if k == "own":                       # this jack alone: its side of the pair's Out
                k = "level_r" if self.out_inst(jack)[1] else "level_l"
            self.set_param(inst, k, v)
        self._master_on(inst)
        return self.io_values(jack)

    # ------------------------------------------------------------ master input and output
    def _master_on(self, inst):
        """Give one In or Out the pedal's master level, if it isn't there yet."""
        if not self.levels_ok:
            return
        want = self.master["in" if self.io.get(inst) == IN_URI else "out"]
        if abs(self.params.get(inst, {}).get("master", 0.0) - want) > 0.01:
            self.set_param(inst, "master", want)

    def set_master(self, inp=None, out=None):
        """The pedal's master input and output (dB): set on every In and Out, made on every jack in use when it
        isn't 0 dB. Kept by the agent (pso.conf), not in presets; put back on every preset after it loads."""
        if inp is not None:
            self.master["in"] = max(-24.0, min(24.0, float(inp)))
        if out is not None:
            self.master["out"] = max(-60.0, min(12.0, float(out)))
        self.apply_master()
        return dict(self.master)

    def set_tuner_mute(self, on):
        """Mutes every output while tuning (the tuner hears the input itself); off puts each Out's own mute back."""
        self.tuner_mute = bool(on)
        return self.apply_tuner_mute()

    def apply_tuner_mute(self):
        with self.lock:
            used_out = sorted({b for a, b in self.conns if b.startswith("/graph/playback_")} & set(self.hw_outs()))
        n = 0
        if self.tuner_mute:
            for j in used_out:
                inst = self.out_inst(j)[0]
                if inst not in self.io:
                    inst = self._ensure_io(j)
                if inst in self.io and self.params.get(inst, {}).get("mute", 0.0) < 0.5:
                    self.mute_before.setdefault(inst, self.params.get(inst, {}).get("mute", 0.0))
                    self.set_param(inst, "mute", 1)
                    n += 1
        else:
            for inst, was in list(self.mute_before.items()):
                if inst in self.io:
                    self.set_param(inst, "mute", was)
                    n += 1
            self.mute_before = {}
        return n

    def apply_master(self):
        if not self.levels_ok:
            return 0
        with self.lock:
            used_in = sorted({a for a, b in self.conns if a.startswith("/graph/capture_")} & set(self.hw_in))
            used_out = sorted({b for a, b in self.conns if b.startswith("/graph/playback_")} & set(self.hw_outs()))
        n = 0
        for jacks, key in ((used_in, "in"), (used_out, "out")):
            for j in jacks:
                inst = self.in_inst(j) if key == "in" else self.out_inst(j)[0]
                if inst not in self.io and abs(self.master[key]) > 0.01:
                    inst = self._ensure_io(j)
                if inst in self.io:
                    before = self.params.get(inst, {}).get("master", 0.0)
                    self._master_on(inst)
                    n += abs(before - self.master[key]) > 0.01
        return n

    def send(self, text):
        if not (self.ws and self.connected):
            raise RuntimeError("editor not connected yet")
        self.ws.send(text)

    # ------------------------------------------------------------ plugin info
    def info(self, uri, timeout=15):
        if uri not in self.info_cache:
            r = http_json("/effect/get?uri=" + urllib.parse.quote(uri, safe=""), timeout=timeout)
            if not isinstance(r, dict):
                return {}            # not kept: asked again next time
            self.info_cache[uri] = r
        return self.info_cache[uri]

    def audio_ports(self, inst):
        """(inputs, outputs) as full port paths, or hardware ports."""
        if inst == "input":
            return [], [p for p in CAPTURES]
        if inst == "output":
            return [p for p in PLAYBACKS], []
        uri = self.plugins[inst]["uri"]
        ports = (self.info(uri).get("ports") or {}).get("audio") or {}
        ins = [inst + "/" + p["symbol"] for p in ports.get("input", [])]
        outs = [inst + "/" + p["symbol"] for p in ports.get("output", [])]
        return ins, outs

    def _plugins_key(self):
        """Changes when a plugin folder changes, so a cached effect list from an older image isn't used."""
        key = []
        for d in self.plugin_dirs:
            try:
                key.append([d, os.stat(d).st_mtime, len(os.listdir(d))])
            except OSError:
                key.append([d, 0, 0])
        return key

    def list_plugins(self):
        """The effect list, each marked best (one of the picks) or not. With no picks file every effect is
        best, so nothing is hidden."""
        out = self._list_plugins()
        # The kind is worked out again each time (not kept in the cached list), so a better rule or new
        # picks take effect with an update.
        return [dict(p, best=(not PICKS) or p.get("uri") in PICKS,
                     category=category_of({"uri": p.get("uri", ""), "name": p.get("name") or "", "category": p.get("tags") or []}))
                for p in out if p.get("uri") not in BROKEN]

    def _list_plugins(self):
        """mod-ui takes a long while to build the list on this CPU, so it is fetched once in the
        background after start (prefetch_plugins) and kept on disk until the plugin folders change."""
        with self.plugin_lock:
            if self.plugin_list is not None:
                return self.plugin_list
            if self.plugin_cache:
                try:
                    with open(self.plugin_cache) as f:
                        c = json.load(f)
                    if c.get("key") == self._plugins_key() and c.get("plugins"):
                        self.plugin_list = c["plugins"]
                        return self.plugin_list
                except (OSError, ValueError, AttributeError):
                    pass
            raw = http_json("/effect/list", timeout=120) or []
            out = []
            self._list_unsure = False
            for p in raw if isinstance(raw, list) else []:
                if not isinstance(p, dict) or p.get("uri") in (SPLIT_URI, MIXER_URI) + IO_URIS:
                    continue  # lanes are made with "Split into lanes", not from the effect list
                if not self._audio_effect(p):
                    continue  # only audio effects belong in a guitar chain
                out.append({"uri": p.get("uri"), "name": p.get("name") or p.get("label"),
                            "brand": p.get("brand", ""), "category": category_of(p),
                            "tags": p.get("category") or []})
            out.sort(key=lambda p: (p["category"], (p["name"] or "").lower()))
            # A list with guesses in it (mod-ui was busy) is handed out but built again next time; after three
            # tries a plugin that never answers stays a guess and the list is kept.
            self._list_tries = getattr(self, "_list_tries", 0) + 1
            if out and (not self._list_unsure or self._list_tries >= 3):
                self.plugin_list = out
                if self.plugin_cache:
                    try:
                        tmp = self.plugin_cache + ".tmp"
                        with open(tmp, "w") as f:
                            json.dump({"key": self._plugins_key(), "plugins": out}, f)
                        os.replace(tmp, self.plugin_cache)
                    except OSError:
                        pass
            return out

    def _audio_effect(self, p):
        """Audio in and audio out. mod-ui's list gives no ports, only an I/O type (1 mono, 2 stereo); 0 also
        covers mono in, stereo out (many reverbs), so those are looked up one by one (once, then on disk)."""
        aud = (p.get("ports") or {}).get("audio")
        if aud is None:
            io = p.get("iotype")
            if io in (1, 2):
                return True
            if io not in (0, None):
                return False          # instruments and MIDI tools
            try:
                info = self.info(p.get("uri"), timeout=4)
            except Exception:  # noqa: BLE001
                info = {}
            if not info.get("ports"):
                self._list_unsure = True   # mod-ui busy: keep it listed, and don't keep this list on disk
                return True
            aud = info["ports"].get("audio") or {}
        return bool(aud.get("input")) and bool(aud.get("output"))

    def prefetch_plugins(self):
        """Have the effect list ready before anyone opens "Add effect"."""
        while True:
            if self.connected:
                try:
                    self.list_plugins()
                    if self.plugin_list is not None:
                        return
                except Exception as e:  # noqa: BLE001
                    self.log("effect list: %s" % e)
            time.sleep(5)

    # ------------------------------------------------------------ graph
    @staticmethod
    def is_hw(node):
        return node.startswith("/graph/capture_") or node.startswith("/graph/playback_")

    def _node(self, port):
        if self.is_hw(port):
            return port                      # every interface jack is its own node
        parts = port.split("/")
        return "/".join(parts[:3]) if len(parts) >= 3 else port

    def kind(self, inst):
        uri = self.plugins.get(inst, {}).get("uri")
        return "split" if uri == SPLIT_URI else "mixer" if uri == MIXER_URI else "block"

    @staticmethod
    def _jack_no(port):
        m = re.search(r"_(\d+)$", port)
        return int(m.group(1)) if m else 0

    def hw_ins(self):
        return sorted(self.hw_in | {a for a, _ in self.conns if a.startswith("/graph/capture_")}, key=self._jack_no)

    def hw_outs(self):
        return sorted(self.hw_out | {b for _, b in self.conns if b.startswith("/graph/playback_")}, key=self._jack_no)

    def _succ(self):
        out = {}
        for a, b in self.conns:
            na, nb = self._node(a), self._node(b)
            if na != nb:
                out.setdefault(na, []).append(nb)
        return {k: sorted(set(v), key=lambda n: self.plugins.get(n, {}).get("y", 0.0)) for k, v in out.items()}

    def lane_ports(self, inst, lane):
        """Split: the lane's output pair. Mixer: the lane's input pair."""
        ins, outs = self.audio_ports(inst)
        ports = outs if self.kind(inst) == "split" else ins
        return ports[2 * lane:2 * lane + 2]

    def lane_targets(self, split, lane):
        ports = set(self.lane_ports(split, lane))
        return sorted({self._node(b) for a, b in self.conns if a in ports},
                      key=lambda n: self.plugins.get(n, {}).get("y", 0.0))

    def mixer_of(self, split):
        """The Mixer that closes this Split: the first one reachable from it."""
        succ = self._succ()
        seen, todo = set(), list(succ.get(split, []))
        while todo:
            n = todo.pop(0)
            if n in seen:
                continue
            seen.add(n)
            if self.kind(n) == "mixer":
                return n
            todo += succ.get(n, [])
        return None

    def lane_members(self, split, lane):
        """Blocks on one lane between a Split and its Mixer, in order."""
        mixer = self.mixer_of(split)
        succ = self._succ()
        out, cur = [], [n for n in self.lane_targets(split, lane) if n != mixer]
        while cur:
            n = cur[0]
            if n in out or n == mixer or n not in self.plugins:
                break
            out.append(n)
            cur = [x for x in succ.get(n, []) if x != mixer and not self.is_hw(x)]
        return out

    def layout(self):
        """Columns by longest path from the inputs. Rows like Quad Cortex: each interface input starts a
        lane, each extra lane of a Split (and any plain fan-out) gets a new row under the current one."""
        with self.lock:
            succ = self._succ()
            depth = {n: 0 for n in self.hw_ins()}
            changed, guard = True, 0
            while changed and guard < 96:
                changed, guard = False, guard + 1
                for a, bs in succ.items():
                    if a not in depth:
                        continue
                    for b in bs:
                        if b in self.plugins and depth.get(b, -1) < depth[a] + 1:
                            depth[b] = depth[a] + 1
                            changed = True
            row_of, lanes, rows = {}, {}, [0]

            def new_row():
                rows[0] += 1
                return rows[0] - 1

            pending = []

            def walk(start, row):
                cur = start
                while True:
                    if not (cur and cur in self.plugins and cur not in row_of):
                        if not pending:
                            break
                        cur, row = pending.pop(0)
                        continue
                    row_of[cur] = row
                    nxt = None
                    if self.kind(cur) == "split":
                        mixer = self.mixer_of(cur)
                        for lane in range(LANES):
                            tg = self.lane_targets(cur, lane)
                            if not tg:
                                continue
                            r = row if lane == 0 else new_row()
                            lanes.setdefault(cur, []).append({"lane": lane, "row": r, "next": tg,
                                                              "empty": tg == [mixer]})
                            first = [t for t in tg if t != mixer]
                            if lane == 0:
                                nxt = first[0] if first else mixer
                            elif first:
                                pending.append((first[0], r))
                    else:
                        nx = [n for n in succ.get(cur, []) if n in self.plugins]
                        if nx:
                            nxt = nx[0]
                            for extra in nx[1:]:
                                if extra not in row_of and self.kind(extra) != "mixer":
                                    pending.append((extra, new_row()))
                    cur = nxt

            for cap in self.hw_ins():
                for n in succ.get(cap, []):
                    if n in self.plugins and n not in row_of:
                        walk(n, new_row())
            for inst in self.plugins:                         # nothing feeds it: own row
                if inst not in row_of:
                    walk(inst, new_row())
            col_keys = sorted({depth.get(i, 999) for i in self.plugins})
            col_of = {d: c for c, d in enumerate(col_keys)}
            order = [(i, col_of[depth.get(i, 999)], row_of[i], i not in depth) for i in self.plugins]
            order.sort(key=lambda t: (t[1], t[2]))
            return order, succ, lanes, row_of

    def snapshot(self):
        order, succ, lanes, row_of = self.layout()
        blocks = []
        with self.lock:
            for inst, col, row, detached in order:
                p = self.plugins[inst]
                try:
                    info = self.info(p["uri"])
                except Exception:  # noqa: BLE001
                    info = {"uri": p["uri"]}
                k = self.kind(inst)
                role, role_name = role_of(inst)
                b = {
                    "id": inst, "uri": p["uri"],
                    "name": role_name or p.get("label") or info.get("label") or info.get("name") or inst.split("/")[-1],
                    "plugin": info.get("name", ""), "brand": info.get("brand", ""),
                    "category": k if k != "block" else category_of(info), "bypassed": p["bypassed"],
                    "col": col, "row": row, "detached": detached, "next": succ.get(inst, []),
                }
                if role:
                    b["role"] = role
                files = [t for prm in info.get("parameters") or [] if prm.get("type") == "http://lv2plug.in/ns/ext/atom#Path"
                         for t in (prm.get("fileTypes") or ["file"])]
                if files:
                    b["files"] = files      # what it loads: "cabsim" (an IR), "nammodel", "aidadspmodel"...
                if k == "split":
                    b["lanes"] = lanes.get(inst, [])
                    b["mixer"] = self.mixer_of(inst)
                blocks.append(b)
            ins = [{"id": c, "label": "In %d" % self._jack_no(c), "next": [n for n in succ.get(c, []) if n in self.plugins],
                    "direct": sorted((n for n in succ.get(c, []) if n.startswith("/graph/playback_")), key=self._jack_no),
                    **self.io_values(c)}
                   for c in self.hw_ins()]
            for i in ins:
                i["row"] = min((row_of.get(n, 0) for n in i["next"]), default=None)
            outs = []
            for pb in self.hw_outs():
                prev = sorted({self._node(a) for a, b in self.conns if b == pb and self._node(a) in self.plugins})
                outs.append({"id": pb, "label": "Out %d" % self._jack_no(pb), "prev": prev,
                             "row": min((row_of.get(n, 0) for n in prev), default=None), **self.io_values(pb)})
            return {"version": self.version, "loading": self.loading, "connected": self.connected,
                    "edited": self.edited, "bpm": self.bpm, "cpu": self.cpu, "xruns": self.xruns,
                    "blocks": blocks, "ins": ins, "outs": outs, "master": dict(self.master), "levels": self.levels_ok}

    # ------------------------------------------------------------ one block
    def block(self, inst):
        with self.lock:
            p = self.plugins.get(inst)
            if not p:
                raise KeyError(inst)
            values = dict(self.params.get(inst, {}))
            patches = dict(self.patches.get(inst, {}))
            outs = set(self.outputs.get(inst, ()))
        info = self.info(p["uri"])
        controls = []
        for port in ((info.get("ports") or {}).get("control") or {}).get("input", []):
            props = port.get("properties") or []
            if "notOnGUI" in props:
                continue
            r = port.get("ranges") or {}
            sym = port["symbol"]
            toggle, options = control_kind(port)
            controls.append({
                "symbol": sym, "name": port.get("shortName") or port.get("name") or sym,
                "min": r.get("minimum", 0.0), "max": r.get("maximum", 1.0), "default": r.get("default", 0.0),
                "value": values.get(sym, r.get("default", 0.0)),
                "toggle": toggle, "integer": "integer" in props or "enumeration" in props or bool(options),
                "log": "logarithmic" in props, "options": options,
                "unit": ((port.get("units") or {}).get("symbol") or ""),
            })
        files = []
        for prm in info.get("parameters") or []:
            if prm.get("type") == "http://lv2plug.in/ns/ext/atom#Path" and prm.get("writable", True):
                files.append({"uri": prm.get("uri"), "name": prm.get("label") or "File",
                              "types": prm.get("fileTypes") or [],
                              "value": patches.get(prm.get("uri"), "")})
        return {"id": inst, "uri": p["uri"], "name": role_of(inst)[1] or p.get("label") or info.get("name"),
                "plugin": info.get("name", ""), "brand": info.get("brand", ""),
                "category": category_of(info), "bypassed": p["bypassed"],
                "controls": controls, "files": files,
                # what the plugin reports back (its output controls: the Pickup block's pickup found, ...)
                "readings": {k: round(values[k], 3) for k in sorted(outs) if k in values}}

    def set_param(self, inst, symbol, value):
        self.send("param_set %s/%s %f" % (inst, symbol, float(value)))
        with self.lock:
            self.params.setdefault(inst, {})[symbol] = float(value)
            if symbol == ":bypass" and inst in self.plugins:
                self.plugins[inst]["bypassed"] = float(value) > 0.5

    def set_tempo(self, bpm):
        bpm = max(20.0, min(300.0, float(bpm)))
        self.send("transport-bpm %f" % bpm)
        self.bpm = bpm

    def set_file(self, inst, param_uri, path):
        self.send('patch_set %s %s p %s' % (inst, param_uri, path))
        with self.lock:
            self.patches.setdefault(inst, {})[param_uri] = path

    # ------------------------------------------------------------ structure
    # Every edit works on ports, so stereo stays stereo: a block taken out of the chain hands each of
    # its outputs' destinations the signal that fed the matching input channel, and so on.
    def _connect(self, a, b):
        return http_json("/effect/connect%s,%s" % self._real(a, b))

    def _disconnect(self, a, b):
        return http_json("/effect/disconnect%s,%s" % self._real(a, b))

    def _ports_in(self, node):
        return [node] if self.is_hw(node) else self.audio_ports(node)[0]

    def _ports_out(self, node):
        return [node] if self.is_hw(node) else self.audio_ports(node)[1]

    @staticmethod
    def _pairs(outs, ins, dual=False):
        """How a group of outputs meets a group of inputs. Mono to stereo fans out; stereo into mono
        sums, unless the stereo pair is dual-mono (a Split lane), where it takes the left only."""
        outs, ins = list(outs), list(ins)
        if not outs or not ins:
            return []
        if len(outs) == len(ins):
            return list(zip(outs, ins))
        if len(outs) == 1:
            return [(outs[0], i) for i in ins]
        if len(ins) == 1:
            return [(outs[0], ins[0])] if dual else [(o, ins[0]) for o in outs]
        return [(outs[min(i, len(outs) - 1)], d) for i, d in enumerate(ins)]

    def _wire(self, outs, ins, dual=False):
        for a, b in self._pairs(outs, ins, dual):
            self._connect(a, b)

    def _rewire(self, old, new):
        """Go from connections `old` to `new`, touching only what changes, and wait until mod-ui has them."""
        old, new = set(old), set(new)
        for a, b in sorted(old - new):
            self._disconnect(a, b)
        for a, b in sorted(new - old):
            self._connect(a, b)
        if not self._wait_for(lambda: new <= self.conns and not (old - new) & self.conns, 3.0):
            with self.lock:
                missing = new - self.conns
            for a, b in sorted(missing):          # once more for anything mod-ui dropped
                self._connect(a, b)
            self._wait_for(lambda: new <= self.conns, 2.0)

    def _group(self, ports):
        """Ports grouped by node; interface jacks count as one group (a stereo pair is one destination)."""
        g = {}
        for p in ports:
            key = "hw-in" if p.startswith("/graph/capture_") else "hw-out" if p.startswith("/graph/playback_") else self._node(p)
            g.setdefault(key, []).append(p)
        return {k: sorted(v, key=lambda p: (self._jack_no(p), p)) for k, v in g.items()}

    def _settle(self):
        time.sleep(0.25)

    # ------------------------------------------------------------ both sides
    # Many factory boards play a stereo effect's left output only and send the dry signal to the right
    # (or feed one input of a stereo effect), so through headphones an effect sits on one side. After a
    # board loads, the unused side of each stereo pair gets the matching signal.
    def stereo_fixes(self):
        """[(disconnect pairs, connect pairs)] that make every stereo pair carry both sides."""
        with self.lock:
            conns = set(self.conns)
            nodes = [n for n in self.plugins if self.kind(n) == "block"]
        cut, add = set(), set()
        srcs = lambda port: sorted(a for a, b in conns | add if b == port and (a, b) not in cut)
        dsts = lambda port: sorted(b for a, b in conns | add if a == port and (a, b) not in cut)
        ports = {}
        for n in nodes:
            try:
                ports[n] = self.audio_ports(n)
            except Exception:  # noqa: BLE001
                continue
        for n, (ins, outs) in ports.items():
            if len(outs) != 2 or not dsts(outs[0]) or dsts(outs[1]):
                continue
            for d in dsts(outs[0]):          # left output used, right output unused
                dn = self._node(d)
                if dn in ports and len(ports[dn][0]) == 2 and d == ports[dn][0][0]:
                    right = ports[dn][0][1]
                    cut |= {(a, right) for a in srcs(right)}
                    add.add((outs[1], right))
                elif d.startswith("/graph/playback_") and self._jack_no(d) % 2:
                    right = "/graph/playback_%d" % (self._jack_no(d) + 1)
                    if right in self.hw_outs() and not srcs(right):
                        add.add((outs[1], right))
        for n, (ins, outs) in ports.items():
            if len(ins) != 2:
                continue
            for k in (0, 1):                 # one input fed, the other not
                if srcs(ins[k]) and not srcs(ins[1 - k]):
                    add |= {(a, ins[1 - k]) for a in srcs(ins[k])}
        return sorted(cut - add), sorted(add - conns)

    def fresh(self, gen):
        """True while the preset of load number `gen` is the one loaded (no other load started since)."""
        with self.lock:
            return not self.loading and self.load_gen == gen

    def wait_loaded(self, gen, timeout=10.0):
        """After asking mod-ui for a preset: wait until a load newer than `gen` has finished."""
        return self.connected and self._wait_for(lambda: self.load_gen > gen and not self.loading, timeout)

    def fix_stereo(self, gen=None):
        """Wire the unused side of stereo pairs. Stops as soon as another preset starts loading, so the
        connections of one preset never end up in the next."""
        cut, add = self.stereo_fixes()
        done = 0
        for fn, pairs in ((self._disconnect, cut), (self._connect, add)):
            for a, b in pairs:
                if gen is not None and not self.fresh(gen):
                    return 0
                fn(a, b)
                done += 1
        if done:
            self._settle()
        return done

    def _after_load(self, gen):
        time.sleep(1.0)
        if not self.busy.acquire(timeout=30):
            return
        try:
            if not self.fresh(gen):
                return                          # the next preset is on its way: leave it alone
            self.bundle = self.current_bundle()
            stash, self.stash = self.stash, None   # only the first load after an audio restart
            if self.fix_stereo(gen) and self.fresh(gen) and self.on_stereo_fixed and not stash:
                self.on_stereo_fixed(gen)
            if stash and self.fresh(gen):
                n = self.restore(stash)
                if n:
                    self.log("audio restart: put back %d unsaved changes" % n)
            if self.fresh(gen):
                self.apply_master()
                if self.tuner_mute:             # a preset picked while tuning stays silent too
                    self.mute_before = {}
                    self.apply_tuner_mute()
        except Exception as e:  # noqa: BLE001
            self.log("stereo fix: %s" % e)
        finally:
            self.busy.release()

    def detach(self, inst):
        """Take a block out of its lane and join the lane back up, channel by channel."""
        ins, outs = self.audio_ports(inst)
        with self.lock:
            feeds = [(a, b) for a, b in self.conns if self._node(b) == inst]
            goes = [(a, b) for a, b in self.conns if self._node(a) == inst]
        for a, b in feeds + goes:
            self._disconnect(a, b)
        by_in = {}
        for a, b in feeds:
            by_in.setdefault(ins.index(b) if b in ins else 0, []).append(a)
        for a, t in goes:
            k = outs.index(a) if a in outs else 0
            srcs = by_in.get(min(k, len(ins) - 1), []) if ins else []
            for src in srcs:
                self._connect(src, t)
        self._settle()

    def insert_at(self, inst, src_ports, only_node=None):
        """Put `inst` right after `src_ports` (and before what they fed, or only before `only_node`)."""
        ins, outs = self.audio_ports(inst)
        src_ports = list(src_ports)
        with self.lock:
            old = [(a, b) for a, b in self.conns if a in src_ports and (only_node is None or self._node(b) == only_node)]
        for a, b in old:
            self._disconnect(a, b)
        dual = any(self.kind(self._node(p)) == "split" for p in src_ports)
        self._wire(src_ports, ins, dual)
        for group in self._group({b for _, b in old}).values():
            self._wire(outs, group)
        self._settle()

    def _add_instance(self, uri, near=None, dy=0.0, dx=None, role=None):
        if uri in BROKEN:
            raise RuntimeError(BROKEN[uri])
        inst = self.new_instance(uri, role)
        with self.lock:
            x = self.plugins.get(near, {}).get("x", 0.0) + (dx if dx is not None else 300.0 if dy == 0 else 0.0)
            y = self.plugins.get(near, {}).get("y", 200.0) + dy
        res = http_json("/effect/add%s?uri=%s&x=%f&y=%f" % (inst, urllib.parse.quote(uri, safe=""), x, y), timeout=30)
        if res is False or res is None:
            raise RuntimeError("the pedal could not load that effect")
        self._wait_for(lambda: inst in self.plugins)
        return inst

    def new_instance(self, uri, role=None):
        """A free instance name: from the plugin, or the role's name (NAM_amp, NAM_amp_cab, ...) when given one."""
        if role is not None and role not in ROLES:
            raise ValueError("unknown block role")
        info = {} if role else self.info(uri)
        base = role or re.sub(r"[^A-Za-z0-9_]", "_", (info.get("symbol") or info.get("label") or info.get("name") or "fx"))[:24] or "fx"
        name = "/graph/" + base
        n = 1
        with self.lock:
            while name in self.plugins:
                n += 1
                name = "/graph/%s_%d" % (base, n)
        return name

    def _wait_for(self, cond, timeout=8.0):
        end = time.time() + timeout
        while time.time() < end:
            with self.lock:
                if cond():
                    return True
            time.sleep(0.05)
        return False

    def _src_ports(self, after, lane=None):
        if after in (None, "", "input"):
            return [CAPTURES[0]]
        if self.is_hw(after):
            return [after]
        if lane is not None and self.kind(after) == "split":
            return self.lane_ports(after, int(lane))
        return self.audio_ports(after)[1]

    def add_after(self, uri, after, lane=None, role=None):
        """Add a block after `after` (a block, an interface input, or one lane of a Split)."""
        inst = self._add_instance(uri, after if after in self.plugins else None, role=role)
        src = self._src_ports(after, lane)
        with self.lock:
            fed = any(a in src for a, _ in self.conns)
        if fed:
            self.insert_at(inst, src, only_node=self.mixer_of(after) if lane is not None and self.kind(after) == "split" else None)
        else:   # nothing after it yet: this block goes to the main outputs
            ins, outs = self.audio_ports(inst)
            self._wire(src, ins)
            self._wire(outs, PLAYBACKS)
        return inst

    def add_before(self, uri, before, role=None):
        """Add a block right before `before`: it takes what fed `before`, channel by channel, and feeds it."""
        ins_b, _ = self.audio_ports(before)
        inst = self._add_instance(uri, before, dx=-300.0, role=role)
        with self.lock:
            feeds = sorted(((a, b) for a, b in self.conns if b in ins_b), key=lambda c: (ins_b.index(c[1]), c[0]))
        for a, b in feeds:
            self._disconnect(a, b)
        src = list(dict.fromkeys(a for a, _ in feeds))
        ins, outs = self.audio_ports(inst)
        self._wire(src, ins, any(self.kind(self._node(p)) == "split" for p in src))
        self._wire(outs, ins_b)
        self._settle()
        return inst

    def replace(self, inst, uri, role=None):
        """Swap an effect for another in the same place: the new one takes the old one's feeds and
        destinations, channel by channel (mono for stereo and back follows the usual rules)."""
        if self.kind(inst) != "block":
            raise RuntimeError("only an effect can be replaced")
        ins_o, outs_o = self.audio_ports(inst)
        with self.lock:
            feeds = sorted(((a, b) for a, b in self.conns if b in ins_o), key=lambda c: (ins_o.index(c[1]), c[0]))
            goes = [(a, b) for a, b in self.conns if a in outs_o]
        new = self._add_instance(uri, inst, dx=0.0, role=role)
        for a, b in feeds + goes:
            self._disconnect(a, b)
        src = list(dict.fromkeys(a for a, _ in feeds))
        ins, outs = self.audio_ports(new)
        self._wire(src, ins, any(self.kind(self._node(p)) == "split" for p in src))
        for group in self._group({b for _, b in goes}).values():
            self._wire(outs, group)
        http_json("/effect/remove%s" % inst, timeout=30)
        self._wait_for(lambda: inst not in self.plugins)
        self._settle()
        return new

    def empty_lane(self, inputs, outputs, remove=False):
        """A lane with no blocks yet: the input(s) wired straight to the output(s), so it plays dry until
        the first effect goes in. remove=True takes those direct connections away again."""
        inputs = sorted(inputs, key=self._jack_no)
        outputs = sorted(outputs, key=self._jack_no)
        if remove:
            with self.lock:
                old = [(a, b) for a, b in self.conns if a in inputs and b in outputs]
            for a, b in old:
                self._disconnect(a, b)
        else:
            self._wire(inputs, outputs)

    def new_lane(self, uri, inputs, outputs):
        """A lane of its own: from interface input(s) to interface output(s), e.g. a second instrument.
        An empty lane on the same jacks becomes this one (its direct connections go)."""
        self.empty_lane(inputs, outputs, remove=True)
        inst = self._add_instance(uri, None, dy=260.0 * (len(self.hw_ins()) + 1))
        ins, outs = self.audio_ports(inst)
        self._wire(sorted(inputs, key=self._jack_no), ins)
        self._wire(outs, sorted(outputs, key=self._jack_no))
        return inst

    def set_input(self, node, inputs):
        """Which interface input(s) feed the lane that starts at `node`."""
        ins, _ = self.audio_ports(node)
        with self.lock:
            old = [(a, b) for a, b in self.conns if b in ins and a.startswith("/graph/capture_")]
        self._rewire(old, self._pairs(sorted(inputs, key=self._jack_no), ins))

    def set_output(self, node, outputs):
        """Which interface output(s) the lane ending at `node` plays to."""
        _, outs = self.audio_ports(node)
        with self.lock:
            old = [(a, b) for a, b in self.conns if a in outs and b.startswith("/graph/playback_")]
        self._rewire(old, self._pairs(outs, sorted(outputs, key=self._jack_no)))

    def split(self, inst, lanes=2):
        """Make parallel lanes around `inst`: a Split before it, a Mixer after it. `inst` stays on lane A,
        the other lanes start empty (straight from the Split to the Mixer)."""
        sp = self._add_instance(SPLIT_URI, inst, dy=0.0)
        mx = self._add_instance(MIXER_URI, inst, dy=0.0)
        ins, outs = self.audio_ports(inst)
        with self.lock:
            feeds = [(a, b) for a, b in self.conns if self._node(b) == inst]
            goes = [(a, b) for a, b in self.conns if self._node(a) == inst]
        for a, b in feeds + goes:
            self._disconnect(a, b)
        sp_in, _ = self.audio_ports(sp)
        _, mx_out = self.audio_ports(mx)
        for group in self._group({a for a, _ in feeds}).values():
            self._wire(group, sp_in)
        self._wire(self.lane_ports(sp, 0), ins, dual=True)
        self._wire(outs, self.lane_ports(mx, 0))
        for lane in range(1, max(2, min(LANES, int(lanes)))):
            self._wire(self.lane_ports(sp, lane), self.lane_ports(mx, lane))
        for group in self._group({b for _, b in goes}).values():
            self._wire(mx_out, group)
        self._settle()
        return sp

    def add_lane(self, split):
        mixer = self.mixer_of(split)
        for lane in range(LANES):
            if not self.lane_targets(split, lane):
                self._wire(self.lane_ports(split, lane), self.lane_ports(mixer, lane))
                return lane
        raise RuntimeError("a Split has four lanes at most")

    def remove_lane(self, split, lane):
        lane = int(lane)
        if lane == 0:
            raise RuntimeError("lane A is the main lane; remove the split instead")
        mixer = self.mixer_of(split)
        for inst in self.lane_members(split, lane):
            http_json("/effect/remove%s" % inst, timeout=30)
            self._wait_for(lambda i=inst: i not in self.plugins)
        ports = set(self.lane_ports(split, lane)) | set(self.lane_ports(mixer, lane))
        with self.lock:
            left = [(a, b) for a, b in self.conns if a in ports or b in ports]
        for a, b in left:
            self._disconnect(a, b)
        # The lanes after it move up a letter (A, B, D becomes A, B, C), mixer settings included.
        for j in range(lane + 1, LANES):
            if self._lane_used(split, mixer, j):
                self._shift_lane(split, mixer, j, j - 1)
        self._settle()

    def _lane_used(self, split, mixer, lane):
        ports = set(self.lane_ports(split, lane)) | set(self.lane_ports(mixer, lane) if mixer else [])
        with self.lock:
            return any(a in ports or b in ports for a, b in self.conns)

    def _shift_lane(self, split, mixer, src, dst):
        """Move a lane's cables (and its level, pan and polarity on the Mixer) from lane `src` to `dst`."""
        sp_s, sp_d = self.lane_ports(split, src), self.lane_ports(split, dst)
        mx_s, mx_d = (self.lane_ports(mixer, src), self.lane_ports(mixer, dst)) if mixer else ([], [])
        with self.lock:
            moves = [(a, b) for a, b in self.conns if a in sp_s or b in mx_s]
        for a, b in moves:
            self._disconnect(a, b)
        for a, b in moves:
            self._connect(sp_d[sp_s.index(a)] if a in sp_s else a, mx_d[mx_s.index(b)] if b in mx_s else b)
        if mixer:
            letters = "abcd"
            with self.lock:
                vals = dict(self.params.get(mixer, {}))
            for sym, default in (("level", 0.0), ("pan", 0.0), ("polarity", 0.0)):
                v = vals.get("%s_%s" % (letters[src], sym), default)
                self.set_param(mixer, "%s_%s" % (letters[dst], sym), v)
                self.set_param(mixer, "%s_%s" % (letters[src], sym), default)

    def to_lane(self, inst, split, lane):
        """Move a block to the end of another lane of the same Split."""
        mixer = self.mixer_of(split)
        self.detach(inst)
        mports = set(self.lane_ports(mixer, int(lane)))
        with self.lock:
            src = sorted({a for a, b in self.conns if b in mports})
        if not src:
            src = self.lane_ports(split, int(lane))
            self._wire(src, sorted(mports))
            self._settle()
        self.insert_at(inst, src, only_node=mixer)

    def unsplit(self, split):
        """Remove the parallel lanes: blocks on lanes B-D go, lane A stays in the chain."""
        mixer = self.mixer_of(split)
        for lane in range(1, LANES):
            if self.lane_targets(split, lane):
                self.remove_lane(split, lane)
        for n in (split, mixer):
            if n:
                self.detach(n)
                http_json("/effect/remove%s" % n, timeout=30)
                self._wait_for(lambda i=n: i not in self.plugins)

    def remove(self, inst):
        k = self.kind(inst)
        if k == "split":
            return self.unsplit(inst)
        if k == "mixer":
            with self.lock:
                splits = [s for s in self.plugins if self.kind(s) == "split" and self.mixer_of(s) == inst]
            return self.unsplit(splits[0]) if splits else None
        self.detach(inst)
        res = http_json("/effect/remove%s" % inst, timeout=30)
        self._wait_for(lambda: inst not in self.plugins)
        return res

    def _single(self, nodes, what):
        nodes = [n for n in nodes if n in self.plugins]
        if len(nodes) != 1:
            raise RuntimeError("nothing to move past on the " + what)
        return nodes[0]

    def move(self, inst, direction):
        """One place left or right along the lane. A Split or Mixer moving takes a block into or out of
        lane A, which makes the parallel section longer or shorter."""
        succ = self._succ()
        with self.lock:
            prev = sorted({self._node(a) for a, b in self.conns if self._node(b) == inst} - {inst})
        k = self.kind(inst)
        if k == "mixer" and direction < 0:
            # the last block of lane A steps out, after the Mixer
            mports = set(self.lane_ports(inst, 0))
            with self.lock:
                last = sorted({self._node(a) for a, b in self.conns if b in mports})
            last = self._single([n for n in last if self.kind(n) == "block"], "left (lane A is empty)")
            self.detach(last)
            return self.insert_at(last, self.audio_ports(inst)[1])
        if k == "split" and direction > 0:
            sp = self.lane_targets(inst, 0)
            first = self._single([n for n in sp if self.kind(n) == "block"], "right (lane A is empty)")
            self.detach(first)
            with self.lock:
                src = sorted({a for a, b in self.conns if self._node(b) == inst})
            return self.insert_at(first, src, only_node=inst)
        if direction > 0:
            nxt = self._single([n for n in succ.get(inst, []) if not self.is_hw(n)], "right")
            if k == "block" and self.kind(nxt) != "block":
                if self.kind(nxt) == "split":   # step over the Split into lane A
                    self.detach(inst)
                    return self.insert_at(inst, self.lane_ports(nxt, 0), only_node=None)
                raise RuntimeError("use Move to lane to leave a parallel section")
            if k == "mixer":                    # the block after the Mixer joins the end of lane A
                mports = set(self.lane_ports(inst, 0))
                self.detach(nxt)
                with self.lock:
                    src = sorted({a for a, b in self.conns if b in mports})
                return self.insert_at(nxt, src, only_node=inst)
            self.detach(inst)
            return self.insert_at(inst, self.audio_ports(nxt)[1])
        p = self._single([n for n in prev if not self.is_hw(n)], "left")
        if k == "split":                        # the block before the Split joins the start of lane A
            self.detach(p)
            return self.insert_at(p, self.lane_ports(inst, 0))
        if self.kind(p) == "split":
            raise RuntimeError("use Move to lane to leave a parallel section")
        if self.kind(p) == "mixer":             # step back over the Mixer into the end of lane A
            mports = set(self.lane_ports(p, 0))
            self.detach(inst)
            with self.lock:
                src = sorted({a for a, b in self.conns if b in mports})
            return self.insert_at(inst, src, only_node=p)
        self.detach(inst)
        with self.lock:
            src = sorted({a for a, b in self.conns if self._node(b) == p})
        return self.insert_at(inst, src, only_node=p)

    def _hop(self, cur, direction):
        """The plain block right next to `cur` along its lane, or None (a Split, Mixer, jack or a fork)."""
        if direction > 0:
            n = [x for x in self._succ().get(cur, []) if not self.is_hw(x)]
        else:
            with self.lock:
                n = sorted({self._node(a) for a, b in self.conns if self._node(b) == cur} - {cur})
            if any(self.is_hw(x) for x in n):
                return None
        return n[0] if len(n) == 1 and self.kind(n[0]) == "block" else None

    def move_by(self, inst, steps):
        """Drag and drop. Along a plain stretch of lane the block jumps in one go (taken out once, put in
        once); past a Split or Mixer it goes on step by step."""
        direction = 1 if steps > 0 else -1
        left = abs(int(steps))
        moved = 0
        if left and self.kind(inst) == "block":
            target, cur = None, inst
            while moved < left:
                nxt = self._hop(cur, direction)
                if nxt is None:
                    break
                target, cur = nxt, nxt
                moved += 1
            if target is not None:
                self.detach(inst)
                if direction > 0:
                    self.insert_at(inst, self.audio_ports(target)[1])
                else:
                    with self.lock:
                        src = sorted({a for a, b in self.conns if self._node(b) == target})
                    self.insert_at(inst, src, only_node=target)
        while moved < left:
            try:
                self.move(inst, direction)
            except RuntimeError:
                break
            moved += 1
        return moved
