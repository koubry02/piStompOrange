"""The agent's side of Jam (pso-jam, jam/): starts it on first use, passes commands and settings, keeps its status
and its catalogue (styles, kits, basses), and keeps the tempo in one place with the board:
  - following off: the band plays at the board tempo (tap tempo, the tempo sheet, a preset's tempo);
  - following on: the band takes the player's tempo, and the board follows it, so the looper rounds loops to it
    and tempo delays repeat in time.
Settings kept in /var/lib/pso/jam.json: style, kit and bass (each style brings its own unless one was picked),
levels, what it follows, count-in.
"""
import json
import os
import subprocess
import threading
import time

JAM_DIR = "/usr/lib/pso/jam"
DRUMS = "/usr/share/pso/drums"
COMMANDS = ("start", "stop", "stopnow", "fill", "verse", "chorus", "toggle", "arm", "startstop", "half", "double")


class Jam:
    PATH = "/var/lib/pso/jam.json"
    BIN = "/usr/local/bin/pso-jam"

    def __init__(self, board=lambda: None, log=print, path=None, binary=None, jam_dir=JAM_DIR, drums=DRUMS, input_port=None):
        self.board, self.log = board, log
        self.PATH = path or self.PATH
        self.BIN = binary or self.BIN
        self.jam_dir, self.drums, self.input_port = jam_dir, drums, input_port
        self.proc = None
        self.lock = threading.Lock()
        self.status, self.catalog = {}, {}
        self.cfg = {"style": 0, "kit": -1, "bass": -1, "drums": 0.65, "bass_level": 0.6, "follow_tempo": False,
                    "follow_chords": True, "follow_dynamics": True, "stop_with_me": True, "count_in": True, "drummer": True,
                    "ending": 0}
        try:
            with open(self.PATH) as f:
                self.cfg.update({k: v for k, v in json.load(f).items() if k in self.cfg})
        except (OSError, ValueError):
            pass
        self.sent_bpm = None
        self.board_set_at = 0.0
        threading.Thread(target=self._tempo, daemon=True).start()

    # -------------------------------------------------------------- the process
    def running(self):
        return bool(self.proc and self.proc.poll() is None)

    def ensure(self):
        with self.lock:
            if self.running():
                return True
            if not os.path.isdir(self.drums):
                raise RuntimeError("the drum kits aren't on this pedal yet (a pedal update brings them)")
            env = dict(os.environ, JACK_PROMISCUOUS_SERVER="jack", JACK_NO_START_SERVER="1")
            args = ["taskset", "-c", "1-3", self.BIN, os.path.join(self.jam_dir, "kits.txt"), self.drums,
                    os.path.join(self.jam_dir, "styles.txt")]
            if self.input_port:
                args.append(self.input_port)
            try:
                self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env, bufsize=1)
            except OSError as e:
                self.log("jam: %s" % e)
                self.proc = None
                return False
            threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
            self.sent_bpm = None
        for _ in range(100):                     # its catalogue comes first: the kit loads before it
            if self.catalog or not self.running():
                break
            time.sleep(0.05)
        self._push()
        return self.running()

    def _say(self, line):
        try:
            self.proc.stdin.write(line + "\n")
            self.proc.stdin.flush()
        except (OSError, AttributeError, ValueError):
            pass

    def _push(self):
        c = self.cfg
        lines = ["style %d" % int(c["style"])]
        if int(c["kit"]) >= 0:
            lines.append("kit %d" % int(c["kit"]))
        if int(c["bass"]) >= 0:
            lines.append("bass %d" % int(c["bass"]))
        lines += ["levels %.3f %.3f" % (float(c["drums"]), float(c["bass_level"])),
                  "follow %d %d %d %d" % tuple(1 if c[k] else 0 for k in ("follow_tempo", "follow_chords", "follow_dynamics", "stop_with_me")),
                  "countin %d" % (1 if c["count_in"] else 0), "drummer %d" % (1 if c["drummer"] else 0),
                  "ending %d" % int(c.get("ending", 0))]
        for l in lines:
            self._say(l)
        self.sent_bpm = None

    def _read(self, proc):
        for line in proc.stdout:
            try:
                st = json.loads(line)
            except ValueError:
                continue
            if "styles" in st:
                self.catalog = st
            elif "state" in st:
                self.status = st

    def _tempo(self):
        """One tempo: the board's drives the band, unless the band follows the player; then the board follows it."""
        while True:
            time.sleep(0.25)
            if not self.running():
                continue
            b = self.board()
            st = self.status
            if b is None:
                continue
            if self.cfg["follow_tempo"]:
                if st.get("state") == "playing" and st.get("locked"):
                    bpm = float(st.get("bpm") or 0)
                    if bpm and abs(bpm - float(b.bpm)) >= 1.0 and time.time() - self.board_set_at > 2:
                        self.board_set_at = time.time()
                        try:
                            b.set_tempo(round(bpm, 1))
                        except Exception as e:  # noqa: BLE001
                            self.log("jam: board tempo: %s" % e)
            else:
                bpm = float(b.bpm)
                if bpm != self.sent_bpm:
                    self.sent_bpm = bpm
                    self._say("bpm %.2f" % bpm)

    # -------------------------------------------------------------- what the app and footswitches use
    def action(self, cmd):
        if cmd not in COMMANDS:
            raise ValueError("unknown jam command")
        if not self.ensure():
            raise RuntimeError("the band could not start")
        if cmd == "startstop":
            # one footswitch: stops the band when it plays; else starts it (waits for you when it follows your tempo)
            st = self.status.get("state", "stopped") if self.running() else "stopped"
            cmd = "stop" if st in ("playing", "intro", "waiting") else ("arm" if self.cfg["follow_tempo"] else "start")
            if cmd == "stop" and st == "waiting":
                cmd = "stopnow"
        if cmd == "arm" and not self.cfg["follow_tempo"]:
            self.set({"follow_tempo": True})
        if cmd == "start":
            b = self.board()
            if b is not None and not self.cfg["follow_tempo"]:
                self._say("bpm %.2f" % float(b.bpm))
        self._say(cmd)
        time.sleep(0.05)
        return self.read()

    def set(self, p):
        with self.lock:
            for k in ("follow_tempo", "follow_chords", "follow_dynamics", "stop_with_me", "count_in", "drummer"):
                if k in p:
                    self.cfg[k] = str(p[k]).lower() in ("1", "true", "on")
            if "style" in p:
                self.cfg["style"] = max(0, int(p["style"]))
                if "kit" not in p:
                    self.cfg["kit"] = -1        # the style brings its own kit and bass
                if "bass" not in p:
                    self.cfg["bass"] = -1
                styles = self.catalog.get("styles") or []
                if 0 <= self.cfg["style"] < len(styles) and not self.cfg["follow_tempo"]:
                    b = self.board()
                    if b is not None and p.get("tempo_from_style", True):
                        try:
                            b.set_tempo(float(styles[self.cfg["style"]]["bpm"]))
                        except Exception as e:  # noqa: BLE001
                            self.log("jam: style tempo: %s" % e)
            if "ending" in p:
                self.cfg["ending"] = max(0, min(2, int(p["ending"])))     # 0 a fill and the ending, 1 one hit, 2 fade out
            if "kit" in p:
                self.cfg["kit"] = int(p["kit"])
            if "bass" in p:
                self.cfg["bass"] = int(p["bass"])
            if "drums" in p:
                self.cfg["drums"] = max(0.0, min(1.5, float(p["drums"])))
            if "bass_level" in p:
                self.cfg["bass_level"] = max(0.0, min(1.5, float(p["bass_level"])))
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
        b = self.board()
        return {**self.cfg, "running": self.running(), "state": st.get("state", "stopped"), "part": st.get("part", "verse"),
                "bar": st.get("bar", 0), "beat": st.get("beat", 1), "bpm": st.get("bpm") or (float(b.bpm) if b is not None else 100.0),
                "chord": st.get("chord", ""), "key": st.get("key", ""), "intensity": st.get("intensity", 0.0),
                "soloing": bool(st.get("soloing")), "cycle": st.get("cycle", 0), "heard": bool(st.get("heard")),
                "playing_kit": st.get("kit", -1), "playing_bass": st.get("bass", -1),
                "styles": self.catalog.get("styles", []), "kits": self.catalog.get("kits", []),
                "basses": self.catalog.get("basses", []), "available": os.path.isdir(self.drums),
                "has_drummer": bool(st.get("has_drummer")) if st else os.path.exists(os.path.join(self.jam_dir, "drummer.bin"))}
