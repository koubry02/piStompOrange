"""The agent's side of the looper (pso-looper, looper/looper.h): starts it on first use with memory sized to the
board, passes commands and settings, keeps its status, follows the board tempo, lets a fresh loop set the tempo,
saves loops to the pedal and loads them (or any WAV: a backing track) into a track.

Settings (kept in /var/lib/pso/looper.json):
  autorec     arm and start recording at the first note
  sync        with the metronome or the band's drums sounding, loops start and end on their beat; else, or with this off,
              the first loop's bars come from the playing (the board tempo is only a hint, with this on)
  bars        how long the first loop is: 0 as many bars as were played, else 1 to 16; with a beat to hear (count-in,
              metronome, drums) recording ends by itself
  set_tempo   a first loop timed by the playing sets the board tempo (delays, metronome and drums follow it)
  decay       overdubs let the older layers fade (1 = keep them all)
  threshold   auto-record: how loud the first note must be (dBFS)
  dry         record before the effects: loops of the guitar as it comes in, played into the preset (a preset change
              re-amps them); takes effect once every track is empty
"""
import json
import os
import re
import subprocess
import threading
import time

COMMANDS = ("button", "record", "play", "overdub", "stop", "undo", "redo", "clear", "multiply", "reverse", "half",
            "fade", "stopall", "playall", "clearall", "shorter", "longer")
LOOPS = "/home/pistomp/data/loops"


def memory_seconds():
    """How many seconds of stereo loop the board can spare: about an eighth of its memory, 60 to 300 s."""
    try:
        with open("/proc/meminfo") as f:
            total = int(re.search(r"MemTotal:\s+(\d+)", f.read()).group(1)) / 1024.0
    except (OSError, AttributeError, ValueError):
        total = 1024.0
    return int(max(60, min(300, total * 0.125 / (48000 * 2 * 4 / 1048576.0))))


def safe_name(name):
    n = re.sub(r"[^\w .,()+-]", "", str(name or "")).strip()[:60]
    return n or time.strftime("Loop %Y-%m-%d %H.%M.%S")


class Looper:
    PATH = "/var/lib/pso/looper.json"
    BIN = "/usr/local/bin/pso-looper"

    def __init__(self, board=lambda: None, log=print, loops=LOOPS, path=None, binary=None):
        self.board, self.log, self.loops = board, log, loops
        self.PATH = path or self.PATH
        self.BIN = binary or self.BIN
        self.proc = None
        self.lock = threading.Lock()
        self.status = {}
        self.replies = []
        self.cfg = {"autorec": False, "sync": True, "set_tempo": True, "countin": False, "decay": 1.0, "threshold": -34.0,
                    "levels": [1.0, 1.0, 1.0], "dry": False, "bars": 0}
        try:
            with open(self.PATH) as f:
                self.cfg.update({k: v for k, v in json.load(f).items() if k in self.cfg})
        except (OSError, ValueError):
            pass
        self.sent_bpm = None
        self.tempo_taken = 0.0
        threading.Thread(target=self._follow, daemon=True).start()

    # -------------------------------------------------------------- the process
    def running(self):
        return bool(self.proc and self.proc.poll() is None)

    def ensure(self):
        with self.lock:
            if self.running():
                return True
            env = dict(os.environ, JACK_PROMISCUOUS_SERVER="jack", JACK_NO_START_SERVER="1")
            try:
                self.proc = subprocess.Popen(["taskset", "-c", "1-3", self.BIN, str(memory_seconds())],
                                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env, bufsize=1)
            except OSError as e:
                self.log("looper: %s" % e)
                self.proc = None
                return False
            threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
            self.sent_bpm = None
            self._push()
            return True

    def _say(self, line):
        try:
            self.proc.stdin.write(line + "\n")
            self.proc.stdin.flush()
        except (OSError, AttributeError, ValueError):
            pass

    def _push(self):
        c = self.cfg
        self._say("autorec %d" % (1 if c["autorec"] else 0))
        self._say("countin %d" % (1 if c["countin"] else 0))
        self._say("clock %d" % (1 if c["sync"] else 0))
        self._say("bars %d" % int(c["bars"]))
        self._say("decay %.3f" % float(c["decay"]))
        self._say("source %s" % ("dry" if c["dry"] else "wet"))
        self._say("threshold %.5f" % (10 ** (float(c["threshold"]) / 20.0)))
        for k, v in enumerate(c["levels"][:3]):
            self._say("level %d %.3f" % (k, float(v)))
        self.sent_bpm = None

    def _read(self, proc):
        for line in proc.stdout:
            try:
                st = json.loads(line)
            except ValueError:
                continue
            if "tracks" in st:
                self.status = st
                self._take_tempo(st)
            else:
                self.replies.append(st)
                del self.replies[:-20]

    def _take_tempo(self, st):
        """A fresh first loop with no tempo to follow: its tempo becomes the board's, once."""
        t = float(st.get("found_tempo") or 0)
        b = self.board()
        if not t or t == self.tempo_taken or not self.cfg["set_tempo"] or b is None:
            return
        self.tempo_taken = t
        try:
            b.set_tempo(round(t, 2))
            self.log("looper: the loop set the tempo to %.2f" % t)
        except Exception as e:  # noqa: BLE001
            self.log("looper: tempo: %s" % e)

    def _follow(self):
        """With sync on, the looper knows the board tempo: the count-in's, and a hint for how fast the playing is."""
        while True:
            time.sleep(0.2)
            if not self.running():
                continue
            b = self.board()
            bpm = float(b.bpm) if (b is not None and self.cfg["sync"]) else 0.0
            if bpm != self.sent_bpm:
                self.sent_bpm = bpm
                self._say("bpm %.3f" % bpm)

    # -------------------------------------------------------------- what the app and footswitches use
    def action(self, cmd, track=0):
        if cmd not in COMMANDS:
            raise ValueError("unknown looper command")
        track = max(0, min(2, int(track)))
        if not self.ensure():
            raise RuntimeError("the looper could not start")
        if cmd == "clearall" or (cmd == "clear" and track == 0):
            self.tempo_taken = 0.0
        self._say("%s %d" % (cmd, track))
        time.sleep(0.03)
        return self.read()

    def set(self, p):
        with self.lock:
            for k in ("autorec", "sync", "set_tempo", "countin", "dry"):
                if k in p:
                    self.cfg[k] = str(p[k]).lower() in ("1", "true", "on")
            if "bars" in p:
                self.cfg["bars"] = max(0, min(16, int(p["bars"])))
            if "decay" in p:
                self.cfg["decay"] = max(0.0, min(1.0, float(p["decay"])))
            if "threshold" in p:
                self.cfg["threshold"] = max(-60.0, min(-6.0, float(p["threshold"])))
            if "level" in p and "track" in p:
                k = max(0, min(2, int(p["track"])))
                self.cfg["levels"][k] = max(0.0, min(1.5, float(p["level"])))
            try:
                os.makedirs(os.path.dirname(self.PATH), exist_ok=True)
                with open(self.PATH, "w") as f:
                    json.dump(self.cfg, f)
            except OSError:
                pass
        if self.running():
            self._push()
        return self.read()

    def read(self):
        st = dict(self.status) if self.running() else {}
        return {**self.cfg, "running": self.running(), "tracks": st.get("tracks") or [
            {"state": "empty", "length": 0, "position": 0, "layers": 0, "undo": 0, "redo": 0, "reverse": 0, "half": 0,
             "ending": 0, "goal": 0, "bars": 0, "level": self.cfg["levels"][k]} for k in range(3)],
            "memory": st.get("memory", 0.0), "seconds": st.get("seconds", memory_seconds()),
            "found_tempo": st.get("found_tempo", 0.0), "sources": st.get("sources", -1), "clock": st.get("clock", ""),
            "dry_now": bool(st.get("dry", 1 if self.cfg["dry"] else 0)), "loops": self.list_loops()}

    # -------------------------------------------------------------- saved loops
    def list_loops(self):
        try:
            names = [f for f in os.listdir(self.loops) if f.lower().endswith(".wav")]
        except OSError:
            return []
        out = []
        for n in sorted(names, key=lambda f: -os.path.getmtime(os.path.join(self.loops, f))):
            p = os.path.join(self.loops, n)
            try:
                out.append({"name": n[:-4], "size": os.path.getsize(p), "mtime": int(os.path.getmtime(p))})
            except OSError:
                pass
        return out

    def _wait_reply(self, key, file, timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            for r in list(self.replies):
                if r.get("file") == file and key in r:
                    return bool(r[key])
            time.sleep(0.05)
        return False

    def save(self, name, track=-1):
        if not self.running():
            raise RuntimeError("there is no loop to save")
        os.makedirs(self.loops, exist_ok=True)
        path = os.path.join(self.loops, safe_name(name) + ".wav")
        self._say("save %d %s" % (int(track), path))
        if not self._wait_reply("saved", path):
            raise RuntimeError("there is no loop to save")
        return {"ok": True, "name": os.path.basename(path)[:-4], "loops": self.list_loops()}

    def load(self, name, track=0):
        path = os.path.join(self.loops, safe_name(name) + ".wav")
        if not os.path.isfile(path):
            raise RuntimeError("no such loop")
        if not self.ensure():
            raise RuntimeError("the looper could not start")
        self._say("load %d %s" % (max(0, min(2, int(track))), path))
        if not self._wait_reply("loaded", path):
            raise RuntimeError("that track already has a loop, or the file can't be read")
        return self.read()

    def delete(self, name):
        try:
            os.remove(os.path.join(self.loops, safe_name(name) + ".wav"))
        except OSError:
            pass
        return {"ok": True, "loops": self.list_loops()}

    def file(self, name):
        p = os.path.join(self.loops, safe_name(name) + ".wav")
        return p if os.path.isfile(p) else None
