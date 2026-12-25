"""Tone match, the agent's side. The player plays a song on their phone over Bluetooth; the pedal records a short
part (pso-tonematch rec song), picks the guitar out (the neural model, pso-demucs, when it is on the pedal: at low
priority on two cores, while nobody plays; else by where it sits in the mix), finds the guitars in it (a song can
have several), and for each says what it sounds like and which presets come closest. The player tries one, plays
the same part, and the pedal sets a match EQ (an Eq10 block named Tone match EQ, right before the Out block) to
bring their sound to the song's, with an amount to dial it back; it also says if the song has more or less gain or
an echo the preset lacks.

States: idle, listening, separating, analyzing, ready, tuning, tuned, error. One job at a time, on its own thread;
the app polls GET /api/tonematch.
"""
import json
import os
import subprocess
import threading
import time

DIR = "/var/lib/pso/tonematch"
BIN = "/usr/local/bin/pso-tonematch"
DEMUCS = "/usr/local/bin/pso-demucs"
MODEL = "/usr/share/pso/models/ggml-model-htdemucs-6s-f16.bin"
PRINTS = "/usr/lib/pso/tonematch/fingerprints.txt"
EQ_URI = "http://moddevices.com/plugins/caps/Eq10"
EQ_BANDS = ("band31hz", "band63hz", "band125hz", "band250hz", "band500hz", "band1khz", "band2khz", "band4khz",
            "band8khz", "band16khz")
EQ_ROLE = "Tone_match_EQ"


class ToneMatch:
    def __init__(self, board=lambda: None, presets=lambda: [], load=lambda i: False, log=print, run=None,
                 save=lambda title: None, tag=lambda title, tags: None,
                 dir=DIR, binary=BIN, demucs=DEMUCS, model=MODEL, prints=PRINTS):
        self.board, self.presets, self.load, self.log = board, presets, load, log
        self.save_fn, self.tag_fn = save, tag
        self.tried = ""              # the preset tried last (its name), for the new preset's name and tags
        self.run = run or self._run
        self.dir, self.bin, self.demucs, self.model, self.prints = dir, binary, demucs, model, prints
        self.lock = threading.Lock()
        self.state, self.error, self.progress, self.step = "idle", "", 0.0, ""
        self.result = None           # {"stem": bool, "parts": [...]}
        self.part = 0
        self.tune = None             # {"eq": [...] at 100%, "gain", "echo", "inst"}
        self.amount = 1.0
        self.job = None

    # ------------------------------------------------------------ plumbing
    @staticmethod
    def _run(args, timeout, nice=False):
        if nice:
            args = ["nice", "-n", "19", "taskset", "-c", "2-3"] + args
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        out = (p.stdout or "").strip().splitlines()
        return p.returncode, (out[-1] if out else ""), (p.stderr or "")[-400:]

    def separation(self):
        return os.path.exists(self.demucs) and os.path.exists(self.model)

    def _busy(self):
        return self.job is not None and self.job.is_alive()

    def _start(self, fn, *args):
        if self._busy():
            raise RuntimeError("tone match is busy; wait for it to finish")
        self.error = ""
        self.job = threading.Thread(target=self._guard, args=(fn,) + args, daemon=True)
        self.job.start()

    def _guard(self, fn, *args):
        try:
            fn(*args)
        except Exception as e:  # noqa: BLE001
            self.state, self.error = "error", str(e)
            self.log("tonematch: %s" % e)

    def _json(self, line, what):
        try:
            j = json.loads(line)
        except ValueError:
            raise RuntimeError("%s went wrong" % what)
        if "error" in j:
            raise RuntimeError(j["error"])
        return j

    # ------------------------------------------------------------ listen to the song
    def listen(self, seconds=12.0, separate=True):
        seconds = max(6.0, min(30.0, float(seconds)))
        os.makedirs(self.dir, exist_ok=True)
        self._start(self._listen, seconds, separate)
        return self.read()

    def _listen(self, seconds, separate):
        song = os.path.join(self.dir, "song.wav")
        stem_dir = os.path.join(self.dir, "stems")
        self.result, self.tune, self.part = None, None, 0
        self.state, self.step, self.progress = "listening", "Listening to the song", 0.0
        self._t0 = time.time()
        code, line, _ = self.run([self.bin, "rec", "song", "%.1f" % seconds, song], timeout=seconds + 20)
        self._json(line, "Recording the song")
        stem = None
        if separate and self.separation():
            self.state, self.step = "separating", "Picking the guitar out of the mix"
            if os.path.isdir(stem_dir):
                for f in os.listdir(stem_dir):
                    os.remove(os.path.join(stem_dir, f))
            os.makedirs(stem_dir, exist_ok=True)
            code, line, err = self.run([self.demucs, self.model, song, stem_dir], timeout=900, nice=True)
            cand = [os.path.join(stem_dir, f) for f in os.listdir(stem_dir) if "guitar" in f.lower()]
            if code == 0 and cand:
                stem = cand[0]
            else:
                self.log("tonematch: separation failed, using the mix: %s" % err)
        self.state, self.step = "analyzing", "Finding the guitars"
        args = [self.bin, "analyze", song, self.prints] + ([stem] if stem else [])
        code, line, _ = self.run(args, timeout=120, nice=True)
        res = self._json(line, "Finding the guitars")
        known = {p.get("title") for p in self.presets()}
        for part in res.get("parts", []):
            part["presets"] = [q for q in part.get("presets", []) if not known or q["name"] in known] or part.get("presets", [])
        self.result = res
        self.state, self.step, self.progress = "ready", "", 1.0

    # ------------------------------------------------------------ try a preset
    def try_preset(self, part, name):
        if not self.result:
            raise ValueError("listen to a song first")
        self.part = max(0, min(int(part), len(self.result["parts"]) - 1))
        idx = next((p["i"] for p in self.presets() if p.get("title") == name), None)
        if idx is None:
            raise ValueError("that preset isn't on the pedal")
        self.tune = None
        self.tried = name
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
        me = os.path.join(self.dir, "me.wav")
        self.state, self.step = "tuning", "Play the same part"
        code, line, _ = self.run([self.bin, "rec", "me", "%.1f" % seconds, me], timeout=seconds + 20)
        self._json(line, "Recording you")
        p = self.result["parts"][self.part]
        self.state, self.step = "tuning", "Matching"
        code, line, _ = self.run([self.bin, "eq", os.path.join(self.dir, "song.wav"), str(p.get("where_id", 0)),
                                  "%.2f" % p.get("from", 0), "%.2f" % p.get("to", 0), me, "1.0"], timeout=120, nice=True)
        res = self._json(line, "Matching")
        self.tune = {"eq": res["eq"], "gain": res.get("gain", "same"), "echo": res.get("echo", "same"),
                     "distance": res.get("distance", 0)}
        self._apply()
        self.state, self.step = "tuned", ""

    def _eq_inst(self, b):
        with b.lock:
            return next((i for i in b.plugins if i.split("/")[-1].startswith(EQ_ROLE)), None)

    def _apply(self):
        """The EQ block: put in before the Out block (or at the end), then its ten bands set to the match scaled by
        the amount."""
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
        """The tone made here as a new preset: the preset tried, with the match EQ (and whatever the player changed),
        under a name of its own (the song's, if given), tagged Tone match. The preset tried stays as it was."""
        if not self.result:
            raise ValueError("listen to a song first")
        base = " ".join(str(name or "").split())[:40] or ("%s match" % self.tried if self.tried else "Tone match")
        titles = {p.get("title", "").lower() for p in self.presets()}
        title, n = base, 2
        while title.lower() in titles:
            title = "%s %d" % (base, n)
            n += 1
        self.save_fn(title)
        src = next((p for p in self.presets() if p.get("title") == self.tried), {})
        tags = ["Tone match"] + [t for t in src.get("tags", []) if t != "Tone match"]
        try:
            self.tag_fn(title, tags[:6])
        except Exception as e:  # noqa: BLE001
            self.log("tonematch: tags: %s" % e)
        self.saved = title
        return {**self.read(), "saved": title}

    def reset(self):
        if self._busy():
            raise RuntimeError("tone match is busy; wait for it to finish")
        self.state, self.error, self.result, self.tune, self.part, self.step = "idle", "", None, None, 0, ""
        return self.read()

    def read(self):
        tune = None
        if self.tune:
            tune = {**{k: v for k, v in self.tune.items() if k != "inst"},
                    "eq_now": [round(v * self.amount, 1) for v in self.tune["eq"]], "amount": round(self.amount * 100)}
        return {"state": self.state, "step": self.step, "error": self.error, "separation": self.separation(),
                "elapsed": round(time.time() - getattr(self, "_t0", time.time()), 1) if self._busy() else 0,
                "result": self.result, "part": self.part, "tune": tune}
