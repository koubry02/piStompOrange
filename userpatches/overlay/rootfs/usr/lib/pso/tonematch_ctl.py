"""Tone match, the agent's side: a preset built to sound like the guitar in a song.

1. Listen: the player plays the song on their phone over Bluetooth and plays along for a few seconds; the pedal
   records both together (pso-tonematch rec along). Not playing along works too (a reference guitar stands in).
2. Build, with the audio engine off (the whole board for it): the guitar is picked out of the mix (pso-demucs, the
   neural model, when it is there; else by where it sits), the guitars in the song are found (a song can have
   several: by place and section), and for each (the main one first, up to three) a chain is built from the pedal's
   own effects (tonebuild.py: the famous player's rig when the song's artist is known, the tone map's nearest points,
   then renders of the player's own take). Audio comes back on.
3. Choose: each guitar, with what it sounds like and the chain built for it. Using one writes it as a new preset
   (named after the song) and loads it. A match EQ can be fine-tuned by playing the part again (tune), with an
   amount; the presets the pedal has that come closest are offered too.

The last 10 listens are kept (DIR/listens/<id>: the recordings, the guitars picked out and the result), so a
restart, a trip to another screen or a new listen loses nothing: any of them opens again (open) and builds again.
A built tone can be tried without saving (try_built: a preset outside the list, "(trying)"); Use this saves it.

States: idle, listening, separating, building, ready, tuning, tuned, error. One job at a time, on its own thread.
"""
import json
import os
import re
import shutil
import subprocess
import threading
import time

import tonebuild as TB

DIR = "/var/lib/pso/tonematch"
BIN = "/usr/local/bin/pso-tonematch"
DEMUCS = "/usr/local/bin/pso-demucs"
MODEL = "/usr/share/pso/models/ggml-model-htdemucs-6s-f16.bin"
HERE = os.path.dirname(os.path.abspath(__file__))
PRINTS = os.path.join(HERE, "tonematch", "fingerprints.txt")
TONEMAP = os.path.join(HERE, "tonematch", "tonemap.txt")
TONEMAP_STORES = ("/data/tonemap", "/var/lib/pso/tonemap")   # where pso-tonemap puts a newer map


def _read(p):
    try:
        with open(p) as f:
            return f.read().strip()
    except OSError:
        return ""


def current_tonemap(builtin):
    """The map to build with: one pso-tonemap fetched for this tone code, else the built-in one."""
    if builtin != TONEMAP:
        return builtin                      # tests and tools that name their own map
    code = _read(os.path.join(os.path.dirname(builtin), "tonemap.code"))
    for d in TONEMAP_STORES:
        p = os.path.join(d, "tonemap.txt")
        if code and _read(os.path.join(d, "tonemap.key")) == code and os.path.exists(p):
            return p
    return builtin
REFERENCE = "/home/pistomp/data/user-files/Audio Recordings/Metal Guitar DI.wav"
EQ_URI = "http://moddevices.com/plugins/caps/Eq10"
EQ_BANDS = TB.EQ_SYMS
EQ_ROLE = "Tone_match_EQ"
MAX_PARTS = 3
KEEP = 10                       # listens kept
TRIAL_TITLE = " (trying)"


class ToneMatch:
    def __init__(self, board=lambda: None, presets=lambda: [], load=lambda i: False, log=print, run=None,
                 save=lambda title: None, tag=lambda title, tags: None, audio_off=lambda: None, audio_on=lambda: None,
                 now_playing=lambda: {}, write_dir="/home/pistomp/data/.pedalboards", refresh=lambda: None,
                 dir=DIR, binary=BIN, demucs=DEMUCS, model=MODEL, prints=PRINTS, tonemap=TONEMAP, reference=REFERENCE,
                 builder=None, load_bundle=lambda path: False):
        self.board, self.presets, self.load, self.log = board, presets, load, log
        self.save_fn, self.tag_fn = save, tag
        self.audio_off, self.audio_on, self.now_playing = audio_off, audio_on, now_playing
        self.write_dir, self.refresh = write_dir, refresh
        self.run = run or self._run
        self.dir, self.bin, self.demucs, self.model = dir, binary, demucs, model
        self.prints, self.tonemap, self.reference = prints, tonemap, reference
        self.builder = builder or self._build_part
        self.load_bundle = load_bundle
        self.lock = threading.Lock()
        self.state, self.error, self.step, self.progress = "idle", "", "", 0.0
        self.result = None           # {"stem", "track", "rig", "parts": [{..., "built": {...}}], "played": bool}
        self.part = 0
        self.tried = ""
        self.tune = None
        self.amount = 1.0
        self.job = None
        self._t0 = time.time()
        self._last = None
        self.trying = None              # the guitar whose built tone is being tried (not saved)
        self.cur = os.path.join(self.dir, "listens", "none")   # the listen on show: its own folder
        self._open_newest()

    # ------------------------------------------------------------ plumbing
    @staticmethod
    def _run(args, timeout, nice=False):
        if nice:
            args = ["nice", "-n", "10"] + args
        # JACK runs as another user: without the first, pso-tonematch never sees it ("the audio isn't running")
        env = dict(os.environ, JACK_PROMISCUOUS_SERVER="jack", JACK_NO_START_SERVER="1")
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, env=env)
        out = (p.stdout or "").strip().splitlines()
        return p.returncode, (out[-1] if out else ""), (p.stderr or "")[-400:]

    def separation(self):
        return os.path.exists(self.demucs) and os.path.exists(self.model)

    def _busy(self):
        return self.job is not None and self.job.is_alive()

    def _start(self, fn, *args, first=None):
        if self._busy():
            raise RuntimeError("tone match is busy; wait for it to finish")
        self.error = ""
        if first:                                 # the new state at once, so the answer to the request already shows it
            self._say(*first)
        self.job = threading.Thread(target=self._guard, args=(fn,) + args, daemon=True)
        self.job.start()

    def _guard(self, fn, *args):
        try:
            fn(*args)
        except Exception as e:  # noqa: BLE001
            self.state, self.error = "error", str(e)[:1].upper() + str(e)[1:]
            self.log("tonematch: %s" % e)

    def _json(self, line, what):
        try:
            j = json.loads(line)
        except ValueError:
            raise RuntimeError("%s went wrong" % what)
        if "error" in j:
            raise RuntimeError(j["error"])
        return j

    def _say(self, state, step, frac=None):
        self.state, self.step = state, step
        if frac is not None:
            self.progress = frac

    # ------------------------------------------------------------ 1 + 2: listen and build
    def listen(self, seconds=7.8, separate=True):
        # 7.8 s by default: exactly one window of the separator (a little more costs a whole second window)
        seconds = max(6.0, min(15.6, float(seconds)))
        if self._busy():
            raise RuntimeError("tone match is busy; wait for it to finish")
        # a new id sorts after every listen from the same second, also after one pruned away (never reused)
        base = time.strftime("%Y%m%d-%H%M%S")
        try:
            same = [x for x in os.listdir(os.path.join(self.dir, "listens")) if x == base or x.startswith(base + "-")]
        except OSError:
            same = []
        nums = [int(x.rsplit("-", 1)[1]) if x != base and x.rsplit("-", 1)[1].isdigit() else 1 for x in same]
        lid = base if not same else "%s-%d" % (base, max(nums) + 1)
        self.cur = os.path.join(self.dir, "listens", lid)
        os.makedirs(self.cur, exist_ok=True)
        self._start(self._listen, seconds, separate, first=("listening", "Listening to the song (play along)", 0.02))
        return self.read()

    def _listen(self, seconds, separate):
        try:
            self._listen_in(seconds, separate)
        except Exception:
            if not os.path.exists(os.path.join(self.cur, "listen.json")):
                shutil.rmtree(self.cur, ignore_errors=True)        # nothing came of it: not kept
            raise

    def _listen_in(self, seconds, separate):
        song, dry = os.path.join(self.cur, "song.wav"), os.path.join(self.cur, "dry.wav")
        self.result, self.tune, self.part, self.tried = None, None, 0, ""
        self._t0 = time.time()
        track = {}
        try:
            track = self.now_playing() or {}
        except Exception:  # noqa: BLE001
            pass
        self._say("listening", "Listening to the song (play along)", 0.02)
        code, line, _ = self.run([self.bin, "rec", "along", "%.1f" % seconds, song, dry], timeout=seconds + 20)
        rec = self._json(line, "Recording the song")
        played = float(rec.get("dry_peak", 0)) > 0.01
        self._last = {"track": track, "played": played, "separate": separate}
        self._process(song, dry, track, played, separate, reuse=False)

    def rebuild(self):
        """Build again from the last recording (a capture was added since, say): no listening, no separating."""
        if not self._last or not os.path.exists(os.path.join(self.cur, "song.wav")):
            raise ValueError("Listen to a song first")
        self._start(self._rebuild, first=("building", "Building again", 0.45))
        return self.read()

    def _rebuild(self):
        self.result, self.tune, self.part, self.tried = None, None, 0, ""
        self._t0 = time.time()
        L = self._last
        self._process(os.path.join(self.cur, "song.wav"), os.path.join(self.cur, "dry.wav"), L["track"], L["played"],
                      L["separate"], reuse=True)

    def _process(self, song, dry, track, played, separate, reuse):
        rig = TB.find_rig(track.get("artist", ""))
        # the whole board for the rest: the audio engine stops (the looper and the band come back with it)
        self.audio_off()
        try:
            stem = None
            kept = os.path.join(self.cur, "stems", "guitars.wav")
            if reuse and separate and os.path.exists(kept):
                stem = kept                          # the guitars picked out last time
            elif separate and self.separation():
                self._say("separating", "Picking the guitar out of the mix", 0.1)
                stem_dir = os.path.join(self.cur, "stems")
                shutil.rmtree(stem_dir, ignore_errors=True)
                os.makedirs(stem_dir, exist_ok=True)
                code, line, err = self.run([self.demucs, self.model, song, stem_dir], timeout=900)
                resid = os.path.join(stem_dir, "guitars.wav")
                ok = code == 0 and self._json(self.run([self.bin, "residual", song, stem_dir, resid], timeout=120)[1], "Picking the guitar out")
                if ok and os.path.exists(resid):
                    stem = resid                     # the mix less drums, bass, vocals and piano: every guitar, lows kept
                else:
                    self.log("tonematch: separation failed, using the mix: %s" % err)
            self._say("building", "Finding the guitars", 0.45)
            code, line, _ = self.run([self.bin, "analyze", song, self.prints] + ([stem] if stem else []), timeout=180)
            res = self._json(line, "Finding the guitars")
            parts = self._rank(res.get("parts", []))[:MAX_PARTS]
            known = {p.get("title") for p in self.presets()}
            for p in parts:
                p["presets"] = [q for q in p.get("presets", []) if not known or q["name"] in known] or p.get("presets", [])
            for k, p in enumerate(parts):
                self._say("building", "Building the tone for %s" % self._part_name(p, k, len(parts)),
                          0.5 + 0.45 * k / max(1, len(parts)))
                try:
                    p["built"] = self.builder(song if not stem else stem, p, dry if played else None, rig)
                except Exception as e:  # noqa: BLE001
                    p["built"] = None
                    self.log("tonematch: building %d: %s" % (k, e))
                p["name"] = self._part_name(p, k, len(parts))
            self.result = {"stem": stem is not None, "track": track, "rig": rig and {k: rig[k] for k in ("name", "gain", "tone3000")},
                           "parts": parts, "played": played}
        finally:
            self._say("building", "Starting the audio again", 0.97)
            self.audio_on()
        if not any(p.get("built") for p in self.result["parts"]):
            raise RuntimeError("couldn't build a tone for this song; try a part where the guitar is clearer")
        self._keep()
        self._say("ready", "", 1.0)

    # ------------------------------------------------------------ the last listens
    def _keep(self):
        """This listen's result next to its recordings; only the newest KEEP listens stay."""
        try:
            with open(os.path.join(self.cur, "listen.json.part"), "w") as f:
                json.dump({"at": time.time(), "last": self._last, "result": self.result}, f)
            os.replace(os.path.join(self.cur, "listen.json.part"), os.path.join(self.cur, "listen.json"))
        except (OSError, TypeError, ValueError) as e:
            self.log("tonematch: keeping the listen: %s" % e)
        keep = set(self._listens()[:KEEP]) | {os.path.basename(self.cur)}
        d = os.path.join(self.dir, "listens")
        for old in os.listdir(d):
            if old not in keep:                      # older ones, and any left half done by a power cut
                shutil.rmtree(os.path.join(d, old), ignore_errors=True)

    def _listens(self):
        """The kept listens' ids, newest first."""
        d = os.path.join(self.dir, "listens")
        try:
            ids = [x for x in os.listdir(d) if os.path.exists(os.path.join(d, x, "listen.json"))]
        except OSError:
            return []
        def order(x):                     # "20261225-101439", then "-2", "-3".. "-10" within the same second
            parts = x.split("-")
            return parts[0], parts[1] if len(parts) > 1 else "", int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1
        return sorted(ids, key=order, reverse=True)

    def _open(self, lid):
        with open(os.path.join(self.dir, "listens", lid, "listen.json")) as f:
            j = json.load(f)
        self.cur, self.result, self._last = os.path.join(self.dir, "listens", lid), j["result"], j.get("last")
        self.part, self.tried, self.tune, self.error = 0, "", None, ""
        self._say("ready", "", 1.0)

    def _open_newest(self):
        for lid in self._listens()[:1]:
            try:
                self._open(lid)
            except (OSError, ValueError, KeyError) as e:
                self.log("tonematch: the last listen: %s" % e)

    def open(self, lid):
        """One of the kept listens back on show, as it was: its guitars, its built tones, Build again."""
        if self._busy():
            raise RuntimeError("tone match is busy; wait for it to finish")
        lid = os.path.basename(str(lid))
        if lid not in self._listens():
            raise ValueError("that listen isn't kept any more")
        self._open(lid)
        return self.read()

    def history(self):
        out = []
        for lid in self._listens()[:KEEP]:
            try:
                with open(os.path.join(self.dir, "listens", lid, "listen.json")) as f:
                    j = json.load(f)
            except (OSError, ValueError):
                continue
            r = j.get("result") or {}
            tr = r.get("track") or {}
            out.append({"id": lid, "at": round(j.get("at", 0)), "artist": tr.get("artist", ""), "title": tr.get("title", ""),
                        "guitars": len(r.get("parts") or []), "current": lid == os.path.basename(self.cur)})
        return out

    @staticmethod
    def _rank(parts):
        """The main guitar first: the one that plays most of the time and loudest; a lead in the middle counts more."""
        def score(p):
            return p.get("share", 0) * 10 ** (p.get("level", 0) / 40.0) * (1.25 if p.get("where") == "middle" else 1.0)
        return sorted(parts, key=score, reverse=True)

    @staticmethod
    def _part_name(p, k, n):
        if n == 1:
            return "the guitar"
        where = {"both sides": "rhythm (both sides)", "left": "left guitar", "right": "right guitar", "middle": "middle guitar"}
        name = where.get(p.get("where"), "guitar %d" % (k + 1))
        if k == 0:
            name = "main: " + name
        return name

    def _build_part(self, source, part, dry_wav, rig):
        """One guitar part's chain: its target, the player's take over the same seconds (or the reference guitar)."""
        tgt = os.path.join(self.cur, "target.txt")
        code, line, _ = self.run([self.bin, "target", source, str(part.get("where_id", 0)), "%.2f" % part.get("from", 0),
                                  "%.2f" % part.get("to", 0), tgt], timeout=120)
        self._json(line, "Reading the part")
        dry_f32 = os.path.join(self.cur, "dry.f32")
        src = dry_wav if dry_wav else self.reference
        a, b = (part.get("from", 0), part.get("to", 0)) if dry_wav else (2.0, 14.0)
        code, line, _ = self.run([self.bin, "cut", src, "%.2f" % a, "%.2f" % b, "%.1f" % TB.SECONDS, dry_f32], timeout=60)
        self._json(line, "Reading your guitar")
        tm = current_tonemap(self.tonemap)
        b = TB.Builder(tgt, dry_f32, tonemap=tm if os.path.exists(tm) else None, rig=rig, log=self.log,
                       progress=lambda f, s: None)
        try:
            res = b.build()
        finally:
            b.close()
        return {"chain": res["chain"], "level": res["level"], "distance": res["distance"], "sounds": TB.describe(res),
                "match": max(0, round(100 * (1 - res["distance"] / 20.0))), "seconds": res["seconds"]}

    # ------------------------------------------------------------ 3: choose
    def use(self, part, name=""):
        """Writes the chosen guitar's built chain as a new preset, named after the song, and loads it."""
        if not self.result:
            raise ValueError("listen to a song first")
        k = max(0, min(int(part), len(self.result["parts"]) - 1))
        p = self.result["parts"][k]
        if not p.get("built"):
            raise ValueError("no tone was built for that guitar")
        tr = self.result.get("track") or {}
        base = " ".join(str(name or "").split())[:40]
        if not base:
            song = " - ".join(x for x in (tr.get("artist"), tr.get("title")) if x)[:34] or "Tone match"
            base = song if len(self.result["parts"]) == 1 else "%s %s" % (song, ["main", "2", "3"][min(k, 2)])
        base = base.strip()
        titles = {x.get("title", "").lower() for x in self.presets()}
        bundles = set(os.listdir(self.write_dir)) if os.path.isdir(self.write_dir) else set()
        title, n = base, 2
        while title.lower() in titles or TB.PG.bundle_name(title) in bundles:
            title, n = "%s %d" % (base, n), n + 1
        TB.write_preset(p["built"], self.write_dir, title)
        self.refresh()
        bundle = TB.PG.bundle_name(title)
        idx = next((x["i"] for x in self.presets() if os.path.basename(str(x.get("bundle", "")).rstrip("/")) == bundle
                    or x.get("title") == title), None)
        tags = ["Tone match"] + ([self.result["rig"]["name"]] if self.result.get("rig") else [])
        try:
            self.tag_fn(title, tags)
        except Exception as e:  # noqa: BLE001
            self.log("tonematch: tags: %s" % e)
        if idx is not None:
            self.load(idx)
        self.part, self.tried, self.tune = k, title, None
        self.trying = None
        return {**self.read(), "saved": title, "loaded": idx is not None}

    def try_built(self, part):
        """The built tone playing now, without saving it: a preset outside the list, called "<song> (trying)".
        Use this saves it for real; saving the one being tried makes a new preset (agent.py)."""
        if not self.result:
            raise ValueError("listen to a song first")
        k = max(0, min(int(part), len(self.result["parts"]) - 1))
        p = self.result["parts"][k]
        if not p.get("built"):
            raise ValueError("no tone was built for that guitar")
        tr = self.result.get("track") or {}
        song = " - ".join(x for x in (tr.get("artist"), tr.get("title")) if x)[:34] or "Tone match"
        title = (song if len(self.result["parts"]) == 1 else "%s %s" % (song, ["main", "2", "3"][min(k, 2)])) + TRIAL_TITLE
        trial = self.trial_dir()
        shutil.rmtree(trial, ignore_errors=True)
        os.makedirs(trial, exist_ok=True)
        TB.write_preset(p["built"], trial, title)
        bundle = os.path.join(trial, TB.PG.bundle_name(title))
        ok = self.load_bundle(bundle)
        self.part, self.tried, self.tune = k, title, None
        self.trying = k
        return {**self.read(), "loaded": bool(ok)}

    def trial_dir(self):
        return os.path.join(self.dir, "trial")

    def try_preset(self, part, name):
        """One of the pedal's own presets that comes close (the fingerprint suggestions)."""
        if not self.result:
            raise ValueError("listen to a song first")
        self.part = max(0, min(int(part), len(self.result["parts"]) - 1))
        idx = next((p["i"] for p in self.presets() if p.get("title") == name), None)
        if idx is None:
            raise ValueError("that preset isn't on the pedal")
        self.tune, self.tried, self.trying = None, name, None
        ok = self.load(idx)
        return {**self.read(), "loaded": bool(ok)}

    # ------------------------------------------------------------ fine tune: the player plays the same part
    def tune_to(self, part=None, seconds=10.0):
        if not self.result:
            raise ValueError("listen to a song first")
        if part is not None:
            self.part = max(0, min(int(part), len(self.result["parts"]) - 1))
        self._start(self._tune, max(5.0, min(30.0, float(seconds))))
        return self.read()

    def _tune(self, seconds):
        me = os.path.join(self.cur, "me.wav")
        self._say("tuning", "Play the same part")
        code, line, _ = self.run([self.bin, "rec", "me", "%.1f" % seconds, me], timeout=seconds + 20)
        self._json(line, "Recording you")
        p = self.result["parts"][self.part]
        self._say("tuning", "Matching")
        code, line, _ = self.run([self.bin, "eq", os.path.join(self.cur, "song.wav"), str(p.get("where_id", 0)),
                                  "%.2f" % p.get("from", 0), "%.2f" % p.get("to", 0), me, "1.0"], timeout=120, nice=True)
        res = self._json(line, "Matching")
        self.tune = {"eq": res["eq"], "gain": res.get("gain", "same"), "echo": res.get("echo", "same"),
                     "distance": res.get("distance", 0)}
        self._apply()
        self._say("tuned", "")

    def _eq_inst(self, b):
        with b.lock:
            return next((i for i in b.plugins if i.split("/")[-1].startswith(EQ_ROLE)), None)

    def _apply(self):
        b = self.board()
        if b is None or not self.tune:
            return
        inst = self._eq_inst(b)
        if inst is None:
            outs = [i for i in b.plugins if i.split("/")[-1].startswith("pso_out")]
            inst = b.add_before(EQ_URI, outs[0], role=EQ_ROLE) if outs else None
            if inst is None:
                raise RuntimeError("this preset has no Out block to put the EQ before")
        for sym, v in zip(EQ_BANDS, self.tune["eq"]):
            b.set_param(inst, sym, round(float(v) * self.amount, 1))
        self.tune["inst"] = inst

    def set_amount(self, value):
        self.amount = max(0.0, min(1.0, float(value) / 100.0))
        if self.tune:
            self._apply()
        return self.read()

    def remove_eq(self):
        b = self.board()
        inst = self._eq_inst(b) if b is not None else None
        if inst:
            b.remove(inst)
        if self.tune:
            self.tune.pop("inst", None)
        return self.read()

    def save(self, name=""):
        """The preset playing now (a built one, or one tried, with the fine-tuning) saved as a new preset."""
        if not self.result:
            raise ValueError("listen to a song first")
        base = " ".join(str(name or "").split())[:40] or ("%s match" % self.tried if self.tried else "Tone match")
        titles = {p.get("title", "").lower() for p in self.presets()}
        title, n = base, 2
        while title.lower() in titles:
            title, n = "%s %d" % (base, n), n + 1
        self.save_fn(title)
        src = next((p for p in self.presets() if p.get("title") == self.tried), {})
        tags = ["Tone match"] + [t for t in src.get("tags", []) if t != "Tone match"]
        try:
            self.tag_fn(title, tags[:6])
        except Exception as e:  # noqa: BLE001
            self.log("tonematch: tags: %s" % e)
        return {**self.read(), "saved": title}

    def reset(self):
        if self._busy():
            raise RuntimeError("tone match is busy; wait for it to finish")
        # back to Listen; the listen on show stays kept (open brings it back)
        self.state, self.error, self.result, self.tune, self.part, self.step = "idle", "", None, None, 0, ""
        self.trying = None
        return self.read()

    def read(self):
        tune = None
        if self.tune:
            tune = {**{k: v for k, v in self.tune.items() if k != "inst"},
                    "eq_now": [round(v * self.amount, 1) for v in self.tune["eq"]], "amount": round(self.amount * 100)}
        res = None
        if self.result:
            res = dict(self.result, parts=[{k: v for k, v in p.items() if k != "built"} | (
                {"built": {k: p["built"][k] for k in ("sounds", "distance", "match", "level", "seconds")}} if p.get("built") else {"built": None})
                for p in self.result["parts"]])
        return {"state": self.state, "step": self.step, "progress": round(self.progress, 2), "error": self.error,
                "separation": self.separation(), "map": os.path.exists(current_tonemap(self.tonemap)),
                "elapsed": round(time.time() - self._t0, 1) if self._busy() else 0,
                "result": res, "part": self.part, "tried": self.tried, "tune": tune,
                "again": bool(self._last) and os.path.exists(os.path.join(self.cur, "song.wav")),
                "trying": getattr(self, "trying", None), "history": self.history(), "listen": os.path.basename(self.cur)}
