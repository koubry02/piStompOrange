"""The tone builder: makes a preset that sounds like a guitar part of a song, from the effects on the pedal.

It plays the player's own dry guitar (a few seconds recorded while they played along) through candidate chains in an
offline LV2 host (pso-lv2render, the render host built for the pedal) and measures each result against the song's
guitar (pso-tonematch score: spectrum, drive, effects). The search, in stages, each stage's renders in parallel on
every core (the audio engine is off while it runs):
  1. the amp: every amp the pedal has (and NAM with the amp captures on it), each at a low, middle and high gain;
     the best few have their gain refined;
  2. a pedal in front, when the song is more driven than the best amp gets alone: the drives, each with its gain;
  3. the cab: every IR the pedal has (amps with a cab of their own are tried without one too);
  4. the amp's tone knobs (bass, mid, treble, presence, tone), one at a time, twice round;
  5. effects from what was heard: a delay at the echo's time, a room as big as the gaps are full, a tremolo at the
     rate heard;
  6. a match EQ (Eq10) for what the blocks can't reach, kept only if it helps; the level set to the factory
     presets' (about -20 dBFS).
Knobs are found by what they are called in the plugin's own TTL (gain, drive, bass, mid, treble...), so any amp or
drive plugin takes part. Run it on a target (pso-tonematch target) and a dry recording; it writes a preset bundle.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

import presetgen as PG

HOST = "/usr/local/bin/pso-lv2render"
TM = "/usr/local/bin/pso-tonematch"
LV2_DIRS = ("/home/pistomp/.lv2", "/usr/lib/lv2", "/usr/local/lib/lv2")
USER_FILES = "/home/pistomp/data/user-files"
PICKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "picks.json")
FS = 48000
SECONDS = 4.0

ROLE_RE = [
    ("gain", r"^(gain|drive|dist|distortion|overdrive|pregain|pre_gain|gain1|fuzz|sustain|sus|grit|crunch|input_level)$|gain$|drive$"),
    ("bass", r"^(bass|low|lows)$|bass"),
    ("mid", r"^(mid|middle|mids)$|mid"),
    ("treble", r"^(treble|high|highs|treb)$|treble"),
    ("presence", r"presen"),
    ("tone", r"^(tone|color|colour|filter|bright)$|tone$"),
    ("level", r"^(volume|level|master|output|out|vol|output_level)$|volume|level"),
]


def knob_roles(uri):
    """{role: port} for the plugin's continuous input knobs, named for what they do."""
    out = {}
    for p in PG.DB.get(uri, {}).get("ports", []):
        if "ControlPort" not in p["types"] or "InputPort" not in p["types"]:
            continue
        if set(p.get("props") or []) & {"toggled", "enumeration", "integer"} or p.get("min") is None or p.get("max") is None:
            continue
        key = ((p.get("symbol") or "") + " " + (p.get("name") or "")).lower()
        sym = (p.get("symbol") or "").lower()
        if re.search(r"freq|hz\b|_f$|time|rate|speed|depth|mix|bypass|sag|bias|room|width", key):
            continue
        for role, rx in ROLE_RE:
            if role not in out and (re.search(rx, sym) or re.search(rx, key)):
                out[role] = p
                break
    # amps with a pre volume and a master (Guitarix's Plexi): the pre volume is the gain
    if "gain" not in out:
        ports = {(p.get("symbol") or "").upper(): p for p in PG.DB.get(uri, {}).get("ports", [])}
        if "VOLUME" in ports and "MASTER" in ports:
            out["gain"], out["level"] = ports["VOLUME"], ports["MASTER"]
    return out


def at(port, x):
    """A knob at x (0..1) along its range."""
    lo, hi = float(port["min"]), float(port["max"])
    return round(lo + (hi - lo) * max(0.0, min(1.0, x)), 4)


class Catalog:
    """What the pedal can build with: amps, drives, cab IRs and NAM captures, and where each plugin's binary is."""
    def __init__(self, lv2_dirs=LV2_DIRS, user_files=USER_FILES, picks=PICKS):
        self.binaries = self._binaries(lv2_dirs)
        try:
            items = json.load(open(picks))
            items = items.get("picks", items) if isinstance(items, dict) else items
        except (OSError, ValueError):
            items = []
        mono = lambda u: len(PG.ports(u, "AudioPort", "InputPort")) == 1 and len(PG.ports(u, "AudioPort", "OutputPort")) == 1
        ok = lambda u: u in PG.DB and u in self.binaries and u not in PG_BROKEN and mono(u)   # mono into the cab
        self.amps = [x["uri"] for x in items if x.get("category") == "amp" and ok(x["uri"]) and not re.search(r"svt|bass", x["name"], re.I)
                     and "gain" in knob_roles(x["uri"])]
        self.drives = [x["uri"] for x in items if x.get("category") == "drive" and ok(x["uri"]) and "gain" in knob_roles(x["uri"])]
        self.user_files = user_files
        # ours first (the 2x12, the open-back 1x12 and the 1960 4x12s), so a crowded IR folder never pushes them out
        self.irs = sorted(self._files("Speaker Cabinets IRs", (".wav",)), key=lambda p: ("/piStompOrange/" not in p, p))[:12]
        self.nams = sorted(self._files("NAM Models", (".nam",)), key=lambda p: ("_current" not in p, p))[:4]
        self.cab_amps = {u for u in self.amps if any(p["symbol"].upper() in ("CABSWITCH", "CAB") for p in PG.DB[u]["ports"])}

    def _files(self, folder, exts):
        root = os.path.join(self.user_files, folder)
        out = []
        for d, _, fs in os.walk(root):
            for f in fs:
                if f.lower().endswith(exts) and not f.startswith("."):
                    out.append(os.path.relpath(os.path.join(d, f), self.user_files))
        return out

    @staticmethod
    def _binaries(dirs):
        """{plugin uri: (bundle dir, .so path)} from the bundles' manifest.ttl (a plain reading: subject, binary)."""
        out = {}
        for root in dirs:
            if not os.path.isdir(root):
                continue
            for b in os.listdir(root):
                man = os.path.join(root, b, "manifest.ttl")
                try:
                    txt = open(man, encoding="utf-8", errors="replace").read()
                except OSError:
                    continue
                prefixes = dict(re.findall(r"@prefix\s+(\w*):\s*<([^>]*)>", txt))
                for stmt in re.split(r"\.\s*\n", txt):
                    m = re.search(r"lv2:binary\s+<([^>]+)>", stmt)
                    s = re.match(r"\s*(<[^>]+>|\w*:\w+)", stmt)
                    if not m or not s:
                        continue
                    subj = s.group(1)
                    if subj.startswith("<"):
                        uri = subj[1:-1]
                    else:
                        pre, local = subj.split(":", 1)
                        uri = prefixes.get(pre, "") + local
                    so = m.group(1)
                    out.setdefault(uri, (os.path.join(root, b), so if so.startswith("/") else os.path.join(root, b, so)))
        return out


try:
    from board import BROKEN as PG_BROKEN  # noqa: E402
except Exception:  # noqa: BLE001
    PG_BROKEN = {}


RIGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tonematch", "rigs.json")


def load_rigs(path=RIGS):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return {"rigs": [], "families": {}}


def find_rig(artist, rigs=None):
    """The famous player behind a song, from its artist (as the phone sends it): the first rig naming that artist."""
    a = " " + re.sub(r"[^a-z0-9&/' ]", " ", (artist or "").lower()) + " "
    a = re.sub(r"\s+", " ", a)
    for r in (rigs or load_rigs())["rigs"]:
        for name in r["artists"]:
            if " %s " % name in a or a.strip() == name:
                return r
    return None


def family_plugins(uris, words):
    """The plugins (of uris) whose name holds one of the words, in the words' order."""
    out = []
    for w in words:
        for u in uris:
            if w in PG.DB.get(u, {}).get("name", "").lower() and u not in out:
                out.append(u)
    return out


class Builder:
    def __init__(self, target, dry, catalog=None, host=HOST, tm=TM, workers=None, log=lambda m: None, progress=None,
                 tonemap=None, rig=None):
        self.target, self.dry = target, dry
        self.cat = catalog or Catalog()
        self.host, self.tm, self.log = host, tm, log
        self.workers = workers or max(1, os.cpu_count() or 1)
        self.progress = progress or (lambda frac, step: None)
        self.tmp = tempfile.mkdtemp(prefix="tonebuild-")
        self.renders = 0
        self.rendered = 0                    # chains rendered, all told
        self.tonemap = tonemap
        self.rig = rig
        fams = load_rigs().get("families", {}) if rig else {}
        self.rig_amps = family_plugins(self.cat.amps, [w for f in (rig or {}).get("amps", []) for w in fams.get(f, [])])[:3]
        self.rig_drives = family_plugins(self.cat.drives, [w for f in (rig or {}).get("drives", []) for w in fams.get(f, [])])[:3]
        self.want = self._target_tone()

    def _target_tone(self):
        line = [l for l in open(self.target) if "|" in l][0]
        v = [float(x) for x in line.split("|", 1)[1].split()]
        return {"drive": v[0], "bright": v[1], "echo": v[2], "echo_ms": v[3], "room": v[4], "move": v[5], "fill": v[6],
                "move_hz": v[29] if len(v) > 29 else 0.0}

    # -------------------------------------------------------------- rendering and scoring
    def _paths(self, files):
        return {f["target"]: os.path.join(self.cat.user_files, f["target"]) for f in files.values()}

    def _render(self, chains):
        """Renders the chains over the dry guitar, spread over the workers: [(output file, [chain indexes in it])]."""
        plans = []
        for k, ch in enumerate(chains):
            b, files = PG.build("tb", ch, (0, 0), 0.0)
            p = os.path.join(self.tmp, "p%d_%d.txt" % (self.renders, k))
            open(p, "w").write(PG.plan(b, files, self.cat.binaries, self._paths(files)))
            plans.append(p)
        self.rendered += len(plans)
        w = min(self.workers, len(plans))
        groups = [list(range(i, len(plans), w)) for i in range(w)]

        def run(i):
            o = os.path.join(self.tmp, "o%d_%d.f32" % (self.renders, i))
            r = subprocess.run([self.host, self.dry, o] + [plans[k] for k in groups[i]], capture_output=True, text=True, timeout=900)
            if r.returncode:
                self.log("render failed: %s" % r.stderr[-300:])
                return None, groups[i]
            return o, groups[i]
        with ThreadPoolExecutor(w) as ex:
            outs = list(ex.map(run, range(w)))
        for p in plans:
            os.remove(p)
        self.renders += 1
        return outs

    def score(self, chains):
        """Each chain rendered over the dry guitar and scored: [(distance, chain, tone, rms)], in the chains' order."""
        if not chains:
            return []
        res = [None] * len(chains)
        for o, idx in self._render(chains):
            if not o:
                continue
            r = subprocess.run([self.tm, "score", self.target, "%.3f" % SECONDS, o], capture_output=True, text=True, timeout=300)
            lines = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{")]
            for k, line in zip(idx, lines):
                res[k] = (float(line.get("d", 999)), chains[k], line.get("tone"), line.get("rms", -99))
            os.remove(o)
        return [r or (999.0, chains[k], None, -99) for k, r in enumerate(res)]

    def tones(self, chains):
        """Each chain's tone as fingerprint values (for the tone map), in the chains' order; None where it failed."""
        res = [None] * len(chains)
        for o, idx in self._render(chains):
            if not o:
                continue
            r = subprocess.run([self.tm, "tones", "%.3f" % SECONDS, o], capture_output=True, text=True, timeout=600)
            for k, line in zip(idx, r.stdout.splitlines()):
                if "|" in line:
                    res[k] = line.split("|", 1)[1].strip()
            os.remove(o)
        return res

    def nearest(self, k=12):
        """The tone map's points nearest the target (their chain states), when there is a map."""
        if not self.tonemap or not os.path.exists(self.tonemap):
            return []
        ref = self.reference()
        r = subprocess.run([self.tm, "nearest", self.target, self.tonemap, str(k * 4)], capture_output=True, text=True, timeout=60)
        out = []
        for l in r.stdout.splitlines():
            try:
                j = json.loads(l)
            except ValueError:
                continue
            st = j.get("chain")
            if isinstance(st, dict) and ref is not None and st.get("ref", ref) != ref:
                continue
            if isinstance(st, dict) and (st.get("amp") in self.cat.amps or str(st.get("amp", "")).startswith("nam:")):
                if st.get("drive") and st["drive"] not in self.cat.drives:
                    continue
                if st.get("cab") not in (None, "own") and st["cab"] not in self.cat.irs:
                    st["cab"] = next((i for i in self.cat.irs if "2x12" in i), self.cat.irs[0] if self.cat.irs else None)
                out.append((j["d"], st))
        return out[:k]

    def reference(self):
        """Which of the tone map's reference guitars sounds most like the player's (their dry take's tone)."""
        refs = [l[1:].strip() for l in open(self.tonemap) if l.startswith("#ref ")]
        if len(refs) < 2:
            return None
        rf = os.path.join(self.tmp, "refs.txt")
        with open(rf, "w") as f:
            for l in refs:
                head, tone = l.split(" | ", 1)
                f.write(json.dumps({"ref": int(head.split()[1])}) + " | " + tone + "\n")
        dt = os.path.join(self.tmp, "dry.txt")
        subprocess.run([self.tm, "drytone", self.dry, dt], capture_output=True, timeout=60)
        r = subprocess.run([self.tm, "nearest", dt, rf, "1"], capture_output=True, text=True, timeout=60)
        try:
            return json.loads(r.stdout.splitlines()[0])["chain"]["ref"]
        except (ValueError, IndexError, KeyError, TypeError):
            return None

    # -------------------------------------------------------------- the blocks
    def amp_block(self, amp, gain, tone=None, cab_on=False):
        if amp.startswith("nam:"):
            f = amp[4:]
            # NAM: the capture plays as recorded; the input level drives it harder or softer
            return PG.P("amp", PG.U["nam"], input_level=round(-12 + 24 * gain, 1), output_level=0, quality_scale=0.25,
                        file=(os.path.basename(f), f, "http://github.com/mikeoliphant/neural-amp-modeler-lv2#model"))
        roles = knob_roles(amp)
        v = {}
        if "gain" in roles:
            v[roles["gain"]["symbol"]] = at(roles["gain"], gain)
        for r, x in (tone or {}).items():
            if r in roles:
                v[roles[r]["symbol"]] = at(roles[r], x)
        for p in PG.DB[amp]["ports"]:
            if p["symbol"].upper() in ("CABSWITCH", "CAB"):
                v[p["symbol"]] = 1 if cab_on else 0
            if p["symbol"].upper() == "BYPASS":
                v[p["symbol"]] = 1
        return PG.P("amp", amp, **v)

    def drive_block(self, drive, gain):
        roles = knob_roles(drive)
        v = {roles["gain"]["symbol"]: at(roles["gain"], gain)}
        if "tone" in roles:
            v[roles["tone"]["symbol"]] = at(roles["tone"], 0.5)
        if "level" in roles:
            v[roles["level"]["symbol"]] = at(roles["level"], 0.6)
        return PG.P("drive", drive, **v)

    def cab_block(self, ir):
        return PG.P("cab", PG.U["irloader"], Gain=0, file=(os.path.basename(ir), ir, PG.IR_PARAM))

    def chain(self, s):
        """A chain from a state: {amp, gain, tone, drive, dgain, cab, comp}."""
        c = []
        if s.get("comp"):
            # a compressor first: the long, even sustain of a clean or fuzz lead
            c.append(PG.B("comp", "comp", thr=-24, rat=4, att=10, rel=200, mak=6, kn=3))
        if s.get("drive"):
            c.append(self.drive_block(s["drive"], s["dgain"]))
        if s["amp"]:                       # no amp: the guitar straight (an acoustic part, a very clean DI sound)
            c.append(self.amp_block(s["amp"], s["gain"], s.get("tone"), cab_on=s.get("cab") == "own"))
        if s.get("cab") and s["cab"] != "own":
            c.append(self.cab_block(s["cab"]))
        return c

    # -------------------------------------------------------------- the search
    def build(self):
        t0 = time.time()
        cat = self.cat
        default_ir = next((i for i in cat.irs if "2x12" in i), cat.irs[0] if cat.irs else None)
        amps = list(cat.amps) + ["nam:" + f for f in cat.nams]
        if not amps:
            raise RuntimeError("no amps to build with")
        # 1. amp and gain: the famous player's own amp and pedals first (when the song's artist is known), then the
        #    tone map's nearest points (a few renders on the player's own guitar check them), else every amp at three gains
        self.progress(0.05, "Trying the amps")
        seeds = self.nearest(16)
        states = []
        for a in self.rig_amps:
            for g in (0.3, 0.55, 0.8):
                states.append({"amp": a, "gain": g, "cab": "own" if a in cat.cab_amps else default_ir})
            for dv in self.rig_drives:
                for ag in (0.12, 0.4):
                    states.append({"amp": a, "gain": ag, "cab": "own" if a in cat.cab_amps else default_ir, "drive": dv, "dgain": 0.6})
        if seeds:
            seen = {(s["amp"], s.get("drive")) for s in states}
            for d, st in seeds:
                key = (st["amp"], st.get("drive"))
                if key in seen and len(states) >= 4:
                    continue
                seen.add(key)
                states.append(st)
                if len(states) >= 8 + len(self.rig_amps) * (3 + 2 * len(self.rig_drives)):
                    break
            # NAM captures aren't in the map (they are the player's own): tried as they are
            states += [{"amp": "nam:" + f, "gain": g, "cab": default_ir} for f in cat.nams for g in (0.35, 0.65)]
        elif not states:
            for a in amps:
                own = a in cat.cab_amps
                for g in (0.2, 0.5, 0.85):
                    states.append({"amp": a, "gain": g, "cab": "own" if own else default_ir})
        # and no amp at all, for a clean part brighter and plainer than any amp (an acoustic, a DI'd clean): the match
        # EQ and the compressor shape it later
        if self.want["drive"] < 0.45:
            states.append({"amp": None, "gain": 0.0, "cab": None})
        scored = self.score([self.chain(s) for s in states])
        ranked = sorted(zip(scored, states), key=lambda x: x[0][0])
        best = [s for _, s in ranked[:3]]
        # refine the gain of the best three
        self.progress(0.3, "Setting the gain")
        refine = [dict(s, gain=max(0.0, min(1.0, s["gain"] + d))) for s in best if s["amp"] for d in (-0.15, -0.07, 0.07, 0.15)]
        r2 = self.score([self.chain(s) for s in refine])
        pool = ranked[:3] + list(zip(r2, refine))
        pool.sort(key=lambda x: x[0][0])
        (d_best, _, tone_best, _), s_best = pool[0]
        # 2. a pedal in front, when the song is more driven than the amp alone gets
        if tone_best and self.want["drive"] > 0.45 and cat.drives:
            self.progress(0.45, "Trying pedals in front")
            # in front of the amp as it is, and into the amp nearly clean (a fuzz or a Muff into a loud clean amp)
            tries = [dict(s_best, drive=dv, dgain=g) for dv in cat.drives for g in (0.35, 0.75)]
            tries += [dict(s_best, drive=dv, dgain=g, gain=0.12) for dv in cat.drives for g in (0.5, 0.85)]
            r3 = self.score([self.chain(s) for s in tries])
            for (d, _, t, _), s in zip(r3, tries):
                if d < d_best:
                    d_best, tone_best, s_best = d, t, s
        # 3. the cab
        self.progress(0.6, "Choosing the cab")
        # no cab too: a bright clean guitar (a Tele on a country song, an 80s clean) can be brighter than any cab IR here
        # (only for a clean part: a driven amp straight into the PA is fizz, never a guitar sound anyone records)
        cabs = list(cat.irs) + (["own"] if s_best["amp"] in cat.cab_amps else []) + ([None] if self.want["drive"] < 0.45 else [])
        tries = [dict(s_best, cab=c) for c in cabs if c != s_best.get("cab")]
        for (d, _, t, _), s in zip(self.score([self.chain(s) for s in tries]), tries):
            # no cab is a big step from a guitar amp's sound: it has to win clearly, not by the separation's noise
            if d < d_best - (0.3 if s["cab"] is None else 0.0):
                d_best, tone_best, s_best = d, t, s
        # 4. the tone knobs, one at a time, twice round
        self.progress(0.72, "Setting the tone")
        roles = [r for r in ("bass", "mid", "treble", "presence", "tone")
                 if s_best["amp"] and not s_best["amp"].startswith("nam:") and r in knob_roles(s_best["amp"])]
        tone = {r: 0.5 for r in roles}
        # first round out to the ends (a bright clean wants treble and presence all the way up), then closer in
        for rnd, steps in enumerate(((0.0, 0.25, 0.75, 1.0), (0.35, 0.65))):
            for r in roles:
                tries = [dict(s_best, tone=dict(tone, **{r: v})) for v in steps]
                for (d, _, t, _), s in zip(self.score([self.chain(s) for s in tries]), tries):
                    if d < d_best:
                        d_best, tone_best, s_best = d, t, s
                        tone = dict(s["tone"])
        # a compressor in front, kept if it helps
        tries = [dict(s_best, comp=True)]
        for (d, _, t, _), s in zip(self.score([self.chain(s) for s in tries]), tries):
            if d < d_best - 0.05:
                d_best, tone_best, s_best = d, t, s
        chain = self.chain(s_best)
        # 5. effects: the ones the song suggests, each tried, kept when the render comes closer (a reading of 4 s
        #    alone can be fooled; the render can't)
        self.progress(0.82, "Trying effects")
        w = self.want
        options = [[]]
        rooms = [PG.room(late=12, decay=0.8), PG.room(late=22, decay=1.4)]
        big = PG.plate(dry=80, wet=26, decay=3.2)                       # a big plate or hall: Gilmour's space
        options += [[r] for r in rooms] + [[big]]
        rig_fx = set((self.rig or {}).get("fx", []))
        if w["fill"] > -5.5 or rig_fx & {"chorus", "univibe", "rotary", "phaser", "flanger"}:
            # slow modulation can't be read from a few seconds: tried, kept if it helps (Breathe, the vibe)
            chorus = PG.B("chorus", "chorus", level=0.5, delay=0.02, depth=0.3, freq=0.7) if "chorus" in PG.U else None
            phaser = PG.B("phaser", "phaser", dry_wet=40, speed=0.5) if "phaser" in PG.U else None
            for m in (chorus, phaser):
                if m:
                    options += [[m, rooms[1]], [m, big]]
        # a delay: at the echo heard, and, when the song's gaps are fuller than the render's (an echo a fuzz's sustain
        # hides from the reading), at the usual times too
        mk = lambda ms, mix, fb: PG.B("delay", "bollie", tempo_mode=1, tempo_user=max(6, min(1000, round(60000.0 / ms, 1))), mix=mix,
                                      feedback=fb, crossf=20, low_on=1, low_f=200, high_on=1, high_f=4000, div_l=0, div_r=0)
        times = []
        if w["echo"] > 0.45 and 120 <= w["echo_ms"] <= 900:
            times.append(w["echo_ms"])
        fuller = tone_best is not None and w["fill"] - (tone_best.get("fill") or -99) > 0.8
        if fuller or rig_fx & {"delay", "dotted", "slapback"}:
            times += [t for t in (380, 480, 600) if all(abs(t - x) > 40 for x in times)]
        if "slapback" in rig_fx:
            times.append(110)
        for ms in times:
            for mix, fb in ((25, 30), (40, 50)):                      # a slap or a long, repeating delay
                options += [[mk(ms, mix, fb)], [mk(ms, mix, fb), big]]
        if w["move"] > 12.5:
            trem = PG.B("tremolo", "tremolo", sinewave=1, depth=0.5, speed=max(1.0, min(12.0, w.get("move_hz") or 5.0)), gain=0)
            options += [[trem], [trem, rooms[0]]]
        if "plate" in rig_fx or "delay" in rig_fx or "dotted" in rig_fx:
            options.append([big])
        best_fx, fx = d_best, []
        scored_fx = list(zip(self.score([chain + o for o in options]), options))
        for (d, _, t, _), opt in scored_fx:
            if d < best_fx - 0.05:
                best_fx, fx = d, opt
        # a delay the player is known for (Gilmour, The Edge): kept when it sounds as close as the best. A few seconds
        # of a sustained lead can't show an echo for certain (the riff's own repeats look the same), the rig can.
        if rig_fx & {"delay", "dotted"} and not any(b["name"] == "delay" for b in fx):
            with_delay = [(d, o) for (d, _, _, _), o in scored_fx if any(b["name"] == "delay" for b in o)]
            if with_delay:
                d, o = min(with_delay, key=lambda x: x[0])
                if d <= best_fx + 0.15:
                    best_fx, fx = d, o
        if fx:
            d_best = best_fx
        # 6. the match EQ, kept only if it helps; then the level
        self.progress(0.88, "Matching the EQ")
        pre = chain + fx
        res = self.score([pre])
        d_pre = res[0][0]
        eq = self.fix(pre)
        final, d_final = pre, d_pre
        if eq:
            best_eq = None
            for amount in (1.0, 0.6):
                gains = [round(v * amount, 1) for v in eq]
                cand = chain + [PG.B("eq", "eq10", **dict(zip(EQ_SYMS, gains)))] + fx
                d = self.score([cand])[0][0]
                if d < d_final:
                    final, d_final, best_eq = cand, d, gains
            # the Eq10 bands overlap, so one pass falls short of a big tilt (a song far brighter than any cab):
            # measure what is still missing with the EQ in, add it, keep it while it gets closer (up to +-18 dB)
            for _ in range(3):
                if best_eq is None:
                    break
                more = self.fix(final)
                if not more or max(abs(v) for v in more) < 1.0:
                    break
                gains = [round(max(-18.0, min(18.0, g + m)), 1) for g, m in zip(best_eq, more)]
                cand = chain + [PG.B("eq", "eq10", **dict(zip(EQ_SYMS, gains)))] + fx
                d = self.score([cand])[0][0]
                if d >= d_final - 0.05:
                    break
                final, d_final, best_eq = cand, d, gains
        rms = self.score([final])[0][3]
        level = max(-12.0, min(12.0, -20.0 - rms)) if rms > -90 else 0.0
        self.progress(1.0, "")
        return {"chain": final, "level": round(level, 1), "distance": round(d_final, 2), "first": round(ranked[0][0][0], 2),
                "state": s_best, "seconds": round(time.time() - t0, 1), "renders": self.renders, "rendered": self.rendered, "tone": tone_best,
                "seed": round(ranked[0][0][0], 2)}

    def fix(self, chain):
        b, files = PG.build("tb", chain, (0, 0), 0.0)
        p = os.path.join(self.tmp, "fix.txt")
        open(p, "w").write(PG.plan(b, files, self.cat.binaries, self._paths(files)))
        o = os.path.join(self.tmp, "fix.f32")
        r = subprocess.run([self.host, self.dry, o, p], capture_output=True, text=True, timeout=120)
        if r.returncode:
            return None
        r = subprocess.run([self.tm, "fix", self.target, o, "1.0"], capture_output=True, text=True, timeout=60)
        try:
            return json.loads(r.stdout.strip().splitlines()[-1])["eq"]
        except (ValueError, IndexError, KeyError):
            return None

    def close(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


EQ_SYMS = ("band31hz", "band63hz", "band125hz", "band250hz", "band500hz", "band1khz", "band2khz", "band4khz",
           "band8khz", "band16khz")


def describe(result):
    """The chain in a guitarist's words: "Klon into Plexi, 1960 4x12 SM57 cab, delay 380 ms, room"."""
    names = []
    for blk in result["chain"]:
        uri = blk.get("uri") or PG.U.get(blk["kind"], "")
        if blk["name"] == "cab":
            f = blk["values"].get("file")
            names.append((os.path.splitext(os.path.basename(f[1]))[0] if f else "cab") + " cab")
        elif blk["name"] == "amp" and uri == PG.U["nam"]:
            f = blk["values"].get("file")
            names.append("NAM " + (os.path.splitext(os.path.basename(f[1]))[0] if f else "amp"))
        else:
            names.append(PG.DB.get(uri, {}).get("name", blk["name"]))
    if not any(b["name"] == "amp" for b in result["chain"]):
        names.insert(0, "no amp")
    return ", ".join(names)


def write_preset(result, out_dir, title):
    """The built tone as a pedalboard bundle (In, the chain, Out at the right level)."""
    d, links = PG.write_bundle(out_dir, title, result["chain"], (1, 0), 120, result["level"])
    return d, links
