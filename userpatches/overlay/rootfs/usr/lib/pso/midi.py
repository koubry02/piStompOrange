"""MIDI foot controllers on the pedal: USB ones and Bluetooth (BLE MIDI) ones such as the AIRSTEP Kat.

Every input is read from ALSA's sequencer (aseqdump), so a controller works whether or not JACK sees it.
A mapping says what one message does: next or previous preset, a preset, a scene, an effect on or off,
tap tempo, or a knob that follows a pedal (expression). Learn listens for the next message and says what
it was. Roland messages (what the AIRSTEP Kat sends a Katana) are matched by the setting they change, so
one switch is one mapping whatever value it sends.

Bluetooth controllers are found and connected with bluetoothctl; BlueZ's MIDI support turns a connected
one into a sequencer port like a USB one. Remembered ones are connected again when they come back.
"""
import json
import os
import re
import struct
import subprocess
import threading
import time

BLE_MIDI_UUID = "03b80e5a-ede8-4b33-a751-6ce34ec4c700"
BLE_HID_UUID = "00001812-0000-1000-8000-00805f9b34fb"   # page turners and other Bluetooth foot switches act as keyboards
TURNER_RE = r"airstep|midi|page|turner|pageflip|airturn|cubilux|donner|ikkegol|footswitch|foot switch|pedal|m-vave|chocolate"
KEY_NAMES = {28: "Enter", 57: "Space", 103: "Up", 104: "Page up", 105: "Left", 106: "Right", 108: "Down", 109: "Page down",
             114: "Volume down", 115: "Volume up", 163: "Next track", 164: "Play/Pause", 165: "Previous track",
             2: "1", 3: "2", 4: "3", 5: "4", 30: "A", 48: "B", 46: "C", 32: "D"}
EVENT_FMT = "llHHi"                                      # struct input_event on a 64-bit kernel
NOT_CONTROLLERS = ("System", "Midi Through", "mod-host", "jack", "JACK", "PipeWire", "a2j", "aseqdump", "pso-")
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
ROLAND_MODELS = {"00000033": "Katana"}
ACTIONS = ("next", "prev", "preset", "program", "scene", "scene_next", "stomp", "tap", "knob", "looper", "jam")
# looper footswitch: what a press does (arg "button:0" = record/play/overdub on track 1); holding it 1.5 s undoes
# the last overdub, 3 s clears the track (as on most loop pedals), when the switch sends its release
JAM_CMDS = ("startstop", "start", "stop", "fill", "toggle", "verse", "chorus", "arm")
LOOPER_CMDS = ("button", "stop", "undo", "redo", "clear", "playall", "stopall", "multiply", "reverse", "half", "fade")
CURVES = ("even", "slow", "fast")   # expression pedal: as it moves; more travel at the heel (volume, wah); at the toe
SWITCH_GAP = 1.0      # s: a release this soon after a press is the same press (momentary switches)


def sh(cmd, timeout=10):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except Exception:  # noqa: BLE001
        return ""


def proc_name(pid):
    try:
        return open("/proc/%d/comm" % int(pid)).read().strip()
    except (OSError, ValueError):
        return ""


# ------------------------------------------------------------------ parsing
def parse_inputs(text, name_of_pid=proc_name):
    """aconnect -i -l: the sequencer ports that send MIDI, without the system's own."""
    out, client = [], None
    for line in text.splitlines():
        m = re.match(r"client (\d+): '([^']*)' \[([^\]]*)\]", line)
        if m:
            info = dict(kv.split("=", 1) for kv in m.group(3).split(",") if "=" in kv)
            kind = "usb" if "card" in info else ("bluetooth" if name_of_pid(info.get("pid", "0")) == "bluetoothd" else "other")
            name = m.group(2).strip()
            client = None if int(m.group(1)) == 0 or name.startswith(NOT_CONTROLLERS) else (int(m.group(1)), name, kind)
            continue
        m = re.match(r"\s+(\d+) '([^']*)'", line)
        if m and client:
            out.append({"port": "%d:%s" % (client[0], m.group(1)), "name": client[1], "kind": client[2],
                        "port_name": m.group(2).strip()})
    return out


EVENT_RE = re.compile(r"^\s*(\d+:\d+)\s+(?:\d+\s+)?(Program change|Control change|Note on|Note off|System exclusive)\s*(.*)$")


def parse_event(line):
    """One aseqdump line, or None for what isn't a message a switch sends."""
    m = EVENT_RE.match(line)
    if not m:
        return None
    port, kind, rest = m.groups()
    nums = [int(x) for x in re.findall(r"\b\d+\b", rest)]
    if kind == "Program change" and len(nums) >= 2:
        return {"port": port, "type": "pc", "ch": nums[0], "num": nums[1], "value": None}
    if kind == "Control change" and len(nums) >= 3:
        return {"port": port, "type": "cc", "ch": nums[0], "num": nums[1], "value": nums[2]}
    if kind in ("Note on", "Note off") and len(nums) >= 3:
        return {"port": port, "type": "note", "ch": nums[0], "num": nums[1], "value": nums[2] if kind == "Note on" else 0}
    if kind == "System exclusive":
        data = bytes(int(b, 16) for b in re.findall(r"\b[0-9A-Fa-f]{2}\b", rest))
        if data:
            return {"port": port, "type": "sysex", "data": data, "value": None}
    return None


def roland_set(data):
    """A Roland "set this" message (DT1: F0 41 dev model.. 12 addr4 value.. sum F7) as (model, address, value)."""
    if len(data) < 12 or data[0] != 0xF0 or data[1] != 0x41 or data[-1] != 0xF7:
        return None
    for mlen in (4, 3, 2, 1):            # the model id is 1 to 4 bytes long; 0x12 follows it
        k = 3 + mlen
        if len(data) >= k + 7 and data[k] == 0x12:
            body = data[k + 1:-2]
            if (sum(body) + data[-2]) % 128 == 0 and len(body) >= 5:
                return data[3:k].hex(), body[:4].hex(), body[4]
    return None


def curve(kind, x):
    """An expression pedal's travel, 0..1, through its curve: even, slow (more travel at the heel, like a volume
    pedal's audio taper) or fast (most of the change at the start)."""
    x = max(0.0, min(1.0, x))
    if kind == "slow":
        return x * x
    if kind == "fast":
        return 1.0 - (1.0 - x) * (1.0 - x)
    return x


def parse_key_devices(text):
    """/proc/bus/input/devices: keyboards on USB or Bluetooth (page turners, foot switches that type keys)."""
    out = []
    for block in text.split("\n\n"):
        name = re.search(r'^N: Name="([^"]*)"', block, re.M)
        bus = re.search(r"^I: Bus=([0-9a-f]{4})", block, re.M)
        hand = re.search(r"^H: Handlers=(.*)$", block, re.M)
        if not (name and bus and hand) or bus.group(1) not in ("0003", "0005") or "kbd" not in hand.group(1):
            continue
        ev = re.search(r"\bevent(\d+)\b", hand.group(1))
        if ev and not re.search(r"gpio|hdmi|cec|vc4", name.group(1), re.I):
            out.append({"port": "/dev/input/event" + ev.group(1), "name": name.group(1).strip(),
                        "kind": "bluetooth" if bus.group(1) == "0005" else "usb", "keys": True})
    return out


def key_of(ev):
    if ev["type"] == "key":
        return "key:%d" % ev["num"]
    if ev["type"] in ("pc", "cc", "note"):
        return "%s:%d:%d" % (ev["type"], ev["ch"], ev["num"])
    r = roland_set(ev["data"])
    if r:
        return "roland:%s:%s" % (r[0], r[1])
    return "sysex:" + ev["data"].hex()[:96]


def value_of(ev):
    if ev["type"] == "sysex":
        r = roland_set(ev["data"])
        return r[2] if r else None
    return ev["value"]


def label_of(ev):
    """What a guitarist reads in the app: which message came in."""
    ch = ev.get("ch", 0) + 1
    if ev["type"] == "key":
        return "Key " + KEY_NAMES.get(ev["num"], str(ev["num"]))
    if ev["type"] == "pc":
        return "Program %d, channel %d" % (ev["num"], ch)
    if ev["type"] == "cc":
        return "CC %d = %d, channel %d" % (ev["num"], ev["value"], ch)
    if ev["type"] == "note":
        return "Note %s%d, channel %d" % (NOTE_NAMES[ev["num"] % 12], ev["num"] // 12 - 1, ch)
    r = roland_set(ev["data"])
    if r:
        addr = " ".join(r[1][i:i + 2] for i in range(0, 8, 2)).upper()
        return "%s setting %s = %d" % (ROLAND_MODELS.get(r[0], "Roland"), addr, r[2])
    return "SysEx message, %d bytes" % len(ev["data"])


def key_label(key):
    """The same words for a stored key (without its value)."""
    t, _, rest = key.partition(":")
    if t == "key":
        return "Key " + KEY_NAMES.get(int(rest), rest)
    if t in ("pc", "cc", "note"):
        ch, _, num = rest.partition(":")
        if num == "*":
            return "Any program, channel %d" % (int(ch) + 1)
        n = int(num)
        if t == "pc":
            return "Program %d, channel %d" % (n, int(ch) + 1)
        if t == "cc":
            return "CC %d, channel %d" % (n, int(ch) + 1)
        return "Note %s%d, channel %d" % (NOTE_NAMES[n % 12], n // 12 - 1, int(ch) + 1)
    if t == "roland":
        model, _, addr = rest.partition(":")
        return "%s setting %s" % (ROLAND_MODELS.get(model, "Roland"), " ".join(addr[i:i + 2] for i in range(0, len(addr), 2)).upper())
    return "SysEx message"


def clean_mapping(m):
    if not isinstance(m, dict) or not isinstance(m.get("key"), str) or m.get("action") not in ACTIONS:
        raise ValueError("a mapping needs a message and one of: " + ", ".join(ACTIONS))
    if not re.fullmatch(r"key:\d{1,3}|(pc|cc|note):\d{1,2}:(\d{1,3}|\*)|roland:[0-9a-f]{2,8}:[0-9a-f]{8}|sysex:[0-9a-f]{2,96}", m["key"]):
        raise ValueError("that isn't a message the pedal knows")
    out = {"key": m["key"], "action": m["action"], "label": key_label(m["key"]),
           "every": bool(m.get("every")), "name": str(m.get("name") or "")[:24]}
    arg = m.get("arg")
    if m["action"] in ("preset", "scene"):
        out["arg"] = max(0, int(arg or 0))
    elif m["action"] == "stomp":
        out["arg"] = str(arg or "")[:80]
        if not out["arg"]:
            raise ValueError("pick the effect it turns on and off")
    elif m["action"] == "looper":
        cmd, _, track = str(arg or "button:0").partition(":")
        if cmd not in LOOPER_CMDS:
            raise ValueError("pick what the looper does")
        out["arg"] = "%s:%d" % (cmd, max(0, min(2, int(track or 0))))
    elif m["action"] == "jam":
        out["arg"] = str(arg or "startstop")
        if out["arg"] not in JAM_CMDS:
            raise ValueError("pick what the band does")
    elif m["action"] == "knob":
        if not isinstance(arg, dict) or not arg.get("id") or not arg.get("symbol"):
            raise ValueError("pick the knob it moves")
        out["arg"] = {"id": str(arg["id"])[:80], "symbol": str(arg["symbol"])[:64],
                      "min": float(arg.get("min", 0.0)), "max": float(arg.get("max", 1.0)),
                      "label": str(arg.get("label") or "")[:48],
                      "curve": arg.get("curve") if arg.get("curve") in CURVES else "even"}
    return out


# ------------------------------------------------------------------ the controller side
class Midi:
    def __init__(self, path, actions, log=print, run=sh):
        """actions: step(d), load(i), scene(i), scene_step(d), stomp(target), tempo(bpm), knob(id, symbol, value),
           allow_pairing(seconds)."""
        self.path, self.actions, self.log, self.run = path, actions, log, run
        self.lock = threading.RLock()
        self.cfg = self._read()
        self.inputs = []
        self.key_inputs = []     # keyboards: page turners and foot switches that type keys
        self.last = []           # newest first: what came in, for the app's monitor
        self.learning = None     # {"until", "first", "events"}
        self.learned = None
        self.found = []          # Bluetooth MIDI controllers seen by the last search
        self.scanning = False
        self.connecting = ""
        self.taps = []
        self.pressed = {}        # key -> time of the last press (momentary switches send a release too)
        self.held = {}           # key -> since when a looper switch is down (its release clears it)
        self.proc = None

    # ---------------------------------------------------------- settings
    def _read(self):
        try:
            c = json.load(open(self.path))
        except (OSError, ValueError):
            c = {}
        maps = []
        for m in c.get("mappings") or []:
            try:
                maps.append(clean_mapping(m))
            except (ValueError, TypeError):
                pass
        ble = [b for b in c.get("ble") or [] if isinstance(b, dict) and re.fullmatch(r"[0-9A-Fa-f:]{17}", str(b.get("address", "")))]
        return {"mappings": maps, "ble": ble}

    def _save(self):
        tmp = self.path + ".part"
        with open(tmp, "w") as f:
            json.dump(self.cfg, f, indent=1)
        os.replace(tmp, self.path)
        os.sync()

    def set_mappings(self, maps, replace_keys=False):
        """Replaces every mapping (replace_keys: only those for the same messages, the rest stay)."""
        clean = [clean_mapping(m) for m in maps][:128]
        with self.lock:
            if replace_keys:
                keys = {m["key"] for m in clean}
                clean = [m for m in self.cfg["mappings"] if m["key"] not in keys] + clean
            self.cfg["mappings"] = clean[:128]
            self._save()
        return self.status()

    # ---------------------------------------------------------- messages
    def handle(self, ev, now=None):
        now = time.time() if now is None else now
        key, value = key_of(ev), value_of(ev)
        port_name = next((i["name"] for i in self.inputs + self.key_inputs if i["port"] == ev["port"]), ev["port"])
        with self.lock:
            self.last.insert(0, {"label": label_of(ev), "key": key, "value": value, "from": port_name, "at": now})
            del self.last[8:]
            lr = self.learning
            if lr and now < lr["until"]:
                if lr["first"] is None:
                    lr["first"], lr["events"], lr["from"] = now, [], port_name
                if now - lr["first"] <= SWITCH_GAP:
                    lr["events"].append((key, value, label_of(ev)))
                    return None
            maps = list(self.cfg["mappings"])
        hits = [m for m in maps if m["key"] == key]
        if not hits and ev["type"] == "pc":
            hits = [m for m in maps if m["key"] == "pc:%d:*" % ev["ch"]]
        done = []
        for m in hits:
            if m["action"] == "knob":
                if value is not None:
                    a = m["arg"]
                    self._do("knob", a["id"], a["symbol"], a["min"] + (a["max"] - a["min"]) * curve(a.get("curve"), min(127, value) / 127.0))
                    done.append(m["action"])
                continue
            if ev["type"] in ("cc", "note", "key") and not m["every"]:
                if not value:            # a release: the switch was already counted when it went down
                    self.held.pop(key, None)
                    continue
                if now - self.pressed.get(key, 0) < 0.05:
                    continue             # one press, sent twice
                self.pressed[key] = now
            if m["action"] == "next":
                self._do("step", 1)
            elif m["action"] == "prev":
                self._do("step", -1)
            elif m["action"] == "preset":
                self._do("load", m["arg"])
            elif m["action"] == "program":
                self._do("load", ev["num"])
            elif m["action"] == "scene":
                self._do("scene", m["arg"])
            elif m["action"] == "scene_next":
                self._do("scene_step", 1)
            elif m["action"] == "stomp":
                self._do("stomp", m["arg"])
            elif m["action"] == "tap":
                self.tap(now)
            elif m["action"] == "looper":
                cmd, _, track = m["arg"].partition(":")
                self._do("looper", cmd, int(track or 0))
                if cmd == "button":
                    self.held[key] = now
                    threading.Timer(1.5, self._looper_hold, args=(key, now, int(track or 0), "undo")).start()
                    threading.Timer(3.0, self._looper_hold, args=(key, now, int(track or 0), "clear")).start()
            elif m["action"] == "jam":
                self._do("jam", m["arg"])
            done.append(m["action"])
        return done

    def _looper_hold(self, key, since, track, cmd):
        """Still held since `since`: hold = undo (1.5 s), longer = clear (3 s)."""
        if self.held.get(key) == since:
            self._do("looper", cmd, track)

    def _do(self, name, *args):
        try:
            self.actions[name](*args)
        except Exception as e:  # noqa: BLE001
            self.log("midi: %s failed: %s" % (name, e))

    def tap(self, now):
        self.taps = [t for t in self.taps if now - t < 2.5] + [now]
        if len(self.taps) >= 2:
            gaps = [b - a for a, b in zip(self.taps, self.taps[1:])][-4:]
            self._do("tempo", round(60.0 / (sum(gaps) / len(gaps)), 1))

    # ---------------------------------------------------------- learn
    def learn(self, seconds=20):
        with self.lock:
            self.learning = {"until": time.time() + max(3, min(60, float(seconds))), "first": None, "events": []}
            self.learned = None
        return self.status()

    def stop_learning(self):
        with self.lock:
            self.learning = None
        return self.status()

    def _learn_tick(self, now=None):
        """A message was heard and its switch has had time to let go: say what it was."""
        now = time.time() if now is None else now
        with self.lock:
            lr = self.learning
            if not lr:
                return
            if lr["first"] is None:
                if now >= lr["until"]:
                    self.learning = None
                return
            if now - lr["first"] <= SWITCH_GAP:
                return
            key, value, label = lr["events"][0]
            same = [v for k, v, _ in lr["events"] if k == key]
            # pressed and let go: count the presses; one message per press (or a value each time): count each
            momentary = key.split(":")[0] in ("cc", "note", "key") and any(v for v in same) and any(not v for v in same)
            self.learned = {"key": key, "label": key_label(key), "heard": label, "from": lr.get("from", ""),
                            "every": not momentary and key.split(":")[0] in ("cc", "note"),
                            "values": sorted({v for v in same if v is not None})}
            self.learning = None

    # ---------------------------------------------------------- inputs
    def list_inputs(self):
        return parse_inputs(self.run(["aconnect", "-i", "-l"]))

    def _listen(self):
        """Keeps one aseqdump running on every controller port; starts it again when they change."""
        ports = None
        while True:
            try:
                ins = self.list_inputs()
                with self.lock:
                    self.inputs = ins
                now = sorted(i["port"] for i in ins)
                alive = self.proc is not None and self.proc.poll() is None
                if now != ports or (now and not alive):
                    if self.proc and self.proc.poll() is None:
                        self.proc.terminate()
                    self.proc = None
                    ports = now
                    if now:
                        self.proc = subprocess.Popen(["aseqdump", "-p", ",".join(now)], stdout=subprocess.PIPE,
                                                     stderr=subprocess.DEVNULL, text=True, bufsize=1)
                        threading.Thread(target=self._read_dump, args=(self.proc,), daemon=True).start()
                        self.log("midi: listening to " + ", ".join("%s (%s)" % (i["name"], i["port"]) for i in ins))
                self._learn_tick()
            except Exception as e:  # noqa: BLE001
                self.log("midi:", e)
            time.sleep(0.5 if self.learning else 2.0)

    def _read_dump(self, proc):
        for line in proc.stdout:
            ev = parse_event(line)
            if ev:
                self.handle(ev)

    # ---------------------------------------------------------- Bluetooth controllers
    def _bt_info(self, address):
        return self.run(["bluetoothctl", "info", address], timeout=5)

    def _bt_connected(self, address):
        return "Connected: yes" in self._bt_info(address)

    def scan(self, seconds=10):
        """Looks for Bluetooth MIDI controllers (switch the AIRSTEP on first)."""
        with self.lock:
            if self.scanning:
                return self.status()
            self.scanning = True

        def run():
            try:
                self.run(["bluetoothctl", "--timeout", str(int(seconds)), "scan", "le"], timeout=seconds + 5)
                found = []
                for line in self.run(["bluetoothctl", "devices"]).splitlines()[:60]:
                    parts = line.split(" ", 2)
                    if len(parts) < 2 or parts[0] != "Device":
                        continue
                    info = self._bt_info(parts[1])
                    name = parts[2] if len(parts) > 2 else parts[1]
                    if BLE_MIDI_UUID in info.lower() or BLE_HID_UUID in info.lower() or re.search(TURNER_RE, name, re.I):
                        rssi = re.search(r"RSSI: (?:0x[0-9a-f]+ \()?(-?\d+)", info)
                        found.append({"address": parts[1], "name": name, "rssi": int(rssi.group(1)) if rssi else None,
                                      "connected": "Connected: yes" in info})
                with self.lock:
                    self.found = found
            finally:
                with self.lock:
                    self.scanning = False
        threading.Thread(target=run, daemon=True).start()
        return self.status()

    def connect(self, address, name=""):
        if not re.fullmatch(r"[0-9A-Fa-f:]{17}", address or ""):
            raise ValueError("bad address")
        with self.lock:
            if not any(b["address"] == address for b in self.cfg["ble"]):
                self.cfg["ble"].append({"address": address, "name": str(name or address)[:40]})
                self._save()
            self.connecting = address

        def run():
            try:
                self._do("allow_pairing", 40)    # some controllers ask to pair (Just Works)
                self.run(["bluetoothctl", "trust", address])
                for _ in range(2):
                    self.run(["bluetoothctl", "--timeout", "20", "connect", address], timeout=25)
                    if self._bt_connected(address):
                        self.log("midi: Bluetooth controller %s connected" % address)
                        break
            finally:
                with self.lock:
                    self.connecting = ""
        threading.Thread(target=run, daemon=True).start()
        return self.status()

    def forget(self, address):
        with self.lock:
            self.cfg["ble"] = [b for b in self.cfg["ble"] if b["address"] != address]
            self._save()
        self.run(["bluetoothctl", "disconnect", address])
        self.run(["bluetoothctl", "untrust", address])
        return self.status()

    def _reconnect(self):
        """Remembered Bluetooth controllers come back by themselves when they are switched on again."""
        while True:
            time.sleep(15)
            with self.lock:
                want = [b["address"] for b in self.cfg["ble"]] if not self.connecting else []
            for a in want:
                if not self._bt_connected(a):
                    self.run(["bluetoothctl", "--timeout", "8", "connect", a], timeout=12)

    # ---------------------------------------------------------- the app
    def status(self):
        with self.lock:
            bt_connected = {i["name"] for i in self.inputs + self.key_inputs if i["kind"] == "bluetooth"}
            remembered = [{"address": b["address"], "name": b["name"],
                           "connected": b["name"] in bt_connected,
                           "connecting": self.connecting == b["address"]} for b in self.cfg["ble"]]
            known = {b["address"] for b in self.cfg["ble"]}
            return {"inputs": [{"name": i["name"], "kind": i["kind"], "port": i["port"]} for i in self.inputs]
                    + [{"name": i["name"], "kind": i["kind"], "port": i["port"], "keys": True} for i in self.key_inputs],
                    "bluetooth": remembered,
                    "found": [f for f in self.found if f["address"] not in known],
                    "scanning": self.scanning,
                    "mappings": list(self.cfg["mappings"]),
                    "last": [{k: v for k, v in m.items() if k != "at"} | {"ago": round(time.time() - m["at"], 1)} for m in self.last],
                    "learning": bool(self.learning), "learned": self.learned}

    def _keys(self):
        """Keyboards come and go (a page turner switched on): one reader each, keys pressed and let go as switches."""
        reading = set()
        while True:
            try:
                devs = parse_key_devices(open("/proc/bus/input/devices").read())
            except OSError:
                devs = []
            with self.lock:
                self.key_inputs = devs
            for d in devs:
                if d["port"] not in reading:
                    reading.add(d["port"])
                    threading.Thread(target=self._read_keys, args=(d["port"], reading), daemon=True).start()
            time.sleep(2.0)

    def _read_keys(self, path, reading):
        size = struct.calcsize(EVENT_FMT)
        try:
            fd = os.open(path, os.O_RDONLY)
        except OSError:
            reading.discard(path)
            return
        self.log("midi: keys from %s" % path)
        try:
            while True:
                data = os.read(fd, size * 16)
                if not data:
                    break
                for i in range(0, len(data) - size + 1, size):
                    _, _, typ, code, value = struct.unpack(EVENT_FMT, data[i:i + size])
                    if typ == 1 and value in (0, 1):            # a key down or up (2 is the key repeating)
                        self.handle({"port": path, "type": "key", "ch": 0, "num": code, "value": 127 if value else 0})
        except OSError:
            pass                                               # unplugged or switched off
        finally:
            os.close(fd)
            reading.discard(path)

    def start(self):
        threading.Thread(target=self._listen, daemon=True).start()
        threading.Thread(target=self._keys, daemon=True).start()
        threading.Thread(target=self._reconnect, daemon=True).start()
