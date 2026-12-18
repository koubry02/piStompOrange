"""Live model of the current pedalboard, kept in sync with mod-ui over its websocket.

The app edits the board through this module. Every change goes through mod-ui (websocket
param_set / patch_set, HTTP add / remove / connect), so mod-ui, mod-host, a browser on the
classic editor and the app all stay in step, and saving the board works as usual.
"""
import json
import re
import threading
import time
import urllib.parse
import urllib.request

import websocket  # python3-websocket

MODUI = "http://127.0.0.1"
WS_URL = "ws://127.0.0.1/websocket"
CAPTURES = ["/graph/capture_1", "/graph/capture_2"]
PLAYBACKS = ["/graph/playback_1", "/graph/playback_2"]

CATEGORY_MAP = [
    ("nam", ("Neural", "NAM", "neural_amp", "neural-amp", "aidadsp", "Aida")),
    ("amp", ("Simulator", "Amplifier", "Amp")),
    ("cab", ("Cabinet", "cabsim", "IR")),
    ("drive", ("Distortion", "Overdrive", "Fuzz", "Waveshaper")),
    ("dynamics", ("Dynamics", "Compressor", "Gate", "Limiter", "Expander")),
    ("eq", ("Equaliser", "Equalizer", "Filter", "EQ", "Highpass", "Lowpass", "Bandpass", "Parametric")),
    ("modulation", ("Modulator", "Chorus", "Flanger", "Phaser", "Tremolo", "Vibrato")),
    ("delay", ("Delay",)),
    ("reverb", ("Reverb",)),
    ("pitch", ("Pitch", "Harmonizer", "Synth", "Generator", "Instrument", "Oscillator")),
]


def http_json(path, data=None, timeout=15):
    req = urllib.request.Request(MODUI + path, data=data)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read().decode() or "null"
    try:
        return json.loads(body)
    except ValueError:
        return body


def category_of(info):
    cats = info.get("category") or []
    hay = " ".join(cats) + " " + info.get("uri", "") + " " + info.get("name", "")
    for key, words in CATEGORY_MAP:
        if any(w.lower() in hay.lower() for w in words):
            return key
    return "utility"


class Board:
    def __init__(self, log):
        self.log = log
        self.lock = threading.RLock()
        self.ws = None
        self.connected = False
        self.plugins = {}        # instance -> {uri, x, y, bypassed, label}
        self.params = {}         # instance -> {symbol: value}
        self.patches = {}        # instance -> {param uri: value}
        self.conns = set()       # (source port, target port)
        self.loading = False
        self.cpu = 0.0
        self.xruns = 0
        self.edited = False
        self.bpm = 120.0
        self.version = 0         # bumps on every structural change
        self.info_cache = {}
        self.plugin_list = None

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
            self.plugins.clear(); self.params.clear(); self.patches.clear(); self.conns.clear()
            self.connected = True
            self.version += 1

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
                elif cmd == "patch_set":
                    parts = rest.split(" ", 3)
                    if len(parts) == 4:
                        inst, uri, _vt, val = parts
                        self.patches.setdefault(inst, {})[uri] = val.strip('"')
                elif cmd == "add":
                    d = rest.split(" ", 10)
                    inst = d[0]
                    self.plugins[inst] = {"uri": d[1], "x": float(d[2]), "y": float(d[3]),
                                          "bypassed": int(d[4]) != 0,
                                          "label": d[7].replace("_", " ") if len(d) > 7 else ""}
                    self.version += 1
                elif cmd == "remove":
                    if rest == ":all":
                        self.plugins.clear(); self.params.clear(); self.patches.clear(); self.conns.clear()
                    else:
                        self.plugins.pop(rest, None); self.params.pop(rest, None); self.patches.pop(rest, None)
                        self.conns = {c for c in self.conns if not (c[0].startswith(rest + "/") or c[1].startswith(rest + "/"))}
                    self.version += 1
                elif cmd == "connect":
                    a, b = rest.split(" ", 1)
                    self.conns.add((a, b)); self.version += 1
                elif cmd == "disconnect":
                    a, b = rest.split(" ", 1)
                    self.conns.discard((a, b)); self.version += 1
                elif cmd == "loading_start":
                    self.loading = True
                    self.plugins.clear(); self.params.clear(); self.patches.clear(); self.conns.clear()
                    self.version += 1
                elif cmd == "loading_end":
                    self.loading = False; self.version += 1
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

    def send(self, text):
        if not (self.ws and self.connected):
            raise RuntimeError("editor not connected yet")
        self.ws.send(text)

    # ------------------------------------------------------------ plugin info
    def info(self, uri):
        if uri not in self.info_cache:
            self.info_cache[uri] = http_json("/effect/get?uri=" + urllib.parse.quote(uri, safe=""))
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

    def list_plugins(self):
        if self.plugin_list is None:
            raw = http_json("/effect/list", timeout=60) or []
            out = []
            for p in raw:
                aud = (p.get("ports") or {}).get("audio") or {}
                if not aud.get("input") or not aud.get("output"):
                    continue  # only audio effects belong in a guitar chain
                out.append({"uri": p.get("uri"), "name": p.get("name") or p.get("label"),
                            "brand": p.get("brand", ""), "category": category_of(p),
                            "tags": p.get("category") or []})
            out.sort(key=lambda p: (p["category"], (p["name"] or "").lower()))
            self.plugin_list = out
        return self.plugin_list

    # ------------------------------------------------------------ chain layout
    def _node(self, port):
        if port.startswith("/graph/capture_"):
            return "input"
        if port.startswith("/graph/playback_"):
            return "output"
        parts = port.split("/")
        return "/".join(parts[:3]) if len(parts) >= 3 else port

    def layout(self):
        """Columns by longest path from the input; parallel branches stack in rows."""
        with self.lock:
            edges = {}
            for a, b in self.conns:
                na, nb = self._node(a), self._node(b)
                if na in self.plugins or na == "input":
                    if nb in self.plugins or nb == "output":
                        if na != nb:
                            edges.setdefault(na, set()).add(nb)
            depth = {"input": 0}
            changed = True
            guard = 0
            while changed and guard < 64:
                changed = False
                guard += 1
                for a, bs in edges.items():
                    if a not in depth:
                        continue
                    for b in bs:
                        if b != "output" and depth.get(b, -1) < depth[a] + 1:
                            depth[b] = depth[a] + 1
                            changed = True
            cols = {}
            for inst in self.plugins:
                d = depth.get(inst)
                key = d if d is not None else 999
                cols.setdefault(key, []).append(inst)
            order = []
            col_index = 0
            for d in sorted(cols):
                for row, inst in enumerate(sorted(cols[d], key=lambda i: self.plugins[i]["y"])):
                    order.append((inst, col_index, row, d == 999))
                col_index += 1
            return order, edges

    def snapshot(self):
        order, edges = self.layout()
        blocks = []
        with self.lock:
            for inst, col, row, detached in order:
                p = self.plugins[inst]
                try:
                    info = self.info(p["uri"])
                except Exception:  # noqa: BLE001
                    info = {"uri": p["uri"]}
                blocks.append({
                    "id": inst, "uri": p["uri"],
                    "name": p.get("label") or info.get("label") or info.get("name") or inst.split("/")[-1],
                    "plugin": info.get("name", ""), "brand": info.get("brand", ""),
                    "category": category_of(info), "bypassed": p["bypassed"],
                    "col": col, "row": row, "detached": detached,
                    "next": sorted(edges.get(inst, [])),
                })
            return {"version": self.version, "loading": self.loading, "connected": self.connected,
                    "edited": self.edited, "bpm": self.bpm,
                    "cpu": self.cpu, "xruns": self.xruns, "blocks": blocks,
                    "inputs": sorted(edges.get("input", []))}

    # ------------------------------------------------------------ one block
    def block(self, inst):
        with self.lock:
            p = self.plugins.get(inst)
            if not p:
                raise KeyError(inst)
            values = dict(self.params.get(inst, {}))
            patches = dict(self.patches.get(inst, {}))
        info = self.info(p["uri"])
        controls = []
        for port in ((info.get("ports") or {}).get("control") or {}).get("input", []):
            props = port.get("properties") or []
            if "notOnGUI" in props:
                continue
            r = port.get("ranges") or {}
            sym = port["symbol"]
            controls.append({
                "symbol": sym, "name": port.get("shortName") or port.get("name") or sym,
                "min": r.get("minimum", 0.0), "max": r.get("maximum", 1.0), "default": r.get("default", 0.0),
                "value": values.get(sym, r.get("default", 0.0)),
                "toggle": "toggled" in props, "integer": "integer" in props or "enumeration" in props,
                "log": "logarithmic" in props,
                "options": [{"label": s.get("label", ""), "value": s.get("value")}
                            for s in (port.get("scalePoints") or [])] if "enumeration" in props else [],
                "unit": ((port.get("units") or {}).get("symbol") or ""),
            })
        files = []
        for prm in info.get("parameters") or []:
            if prm.get("type") == "http://lv2plug.in/ns/ext/atom#Path" and prm.get("writable", True):
                files.append({"uri": prm.get("uri"), "name": prm.get("label") or "File",
                              "types": prm.get("fileTypes") or [],
                              "value": patches.get(prm.get("uri"), "")})
        return {"id": inst, "uri": p["uri"], "name": p.get("label") or info.get("name"),
                "plugin": info.get("name", ""), "brand": info.get("brand", ""),
                "category": category_of(info), "bypassed": p["bypassed"],
                "controls": controls, "files": files}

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
    def _connect(self, a, b):
        return http_json("/effect/connect%s,%s" % (a, b))

    def _disconnect(self, a, b):
        return http_json("/effect/disconnect%s,%s" % (a, b))

    @staticmethod
    def _pairs(srcs, dsts):
        if not srcs or not dsts:
            return []
        if len(srcs) == len(dsts):
            return list(zip(srcs, dsts))
        if len(srcs) == 1:
            return [(srcs[0], d) for d in dsts]
        if len(dsts) == 1:
            return [(s, dsts[0]) for s in srcs]
        return [(srcs[min(i, len(srcs) - 1)], d) for i, d in enumerate(dsts)]

    def _out_targets(self, node):
        """Ports fed by node's outputs (node = instance or 'input')."""
        with self.lock:
            return sorted({b for a, b in self.conns if self._node(a) == node})

    def _in_sources(self, node):
        with self.lock:
            return sorted({a for a, b in self.conns if self._node(b) == node})

    def _wait_for(self, cond, timeout=8.0):
        end = time.time() + timeout
        while time.time() < end:
            with self.lock:
                if cond():
                    return True
            time.sleep(0.05)
        return False

    def new_instance(self, uri):
        info = self.info(uri)
        base = re.sub(r"[^A-Za-z0-9_]", "_", (info.get("symbol") or info.get("label") or info.get("name") or "fx"))[:24] or "fx"
        name = "/graph/" + base
        n = 1
        with self.lock:
            while name in self.plugins:
                n += 1
                name = "/graph/%s_%d" % (base, n)
        return name

    def add_after(self, uri, after):
        """Insert a plugin after `after` (instance id or 'input')."""
        inst = self.new_instance(uri)
        with self.lock:
            ax = self.plugins.get(after, {}).get("x", 0.0)
            ay = self.plugins.get(after, {}).get("y", 200.0)
        res = http_json("/effect/add%s?uri=%s&x=%f&y=%f" % (inst, urllib.parse.quote(uri, safe=""), ax + 300.0, ay), timeout=30)
        if res is False or res is None:
            raise RuntimeError("the pedal could not load that effect")
        self._wait_for(lambda: inst in self.plugins)
        new_in, new_out = self.audio_ports(inst)
        _, src_outs = self.audio_ports(after) if after == "input" else self.audio_ports(after)
        if after == "input":
            src_outs = [CAPTURES[0]]
            targets = self._out_targets("input")
        else:
            targets = self._out_targets(after)
        if not targets and after == "input":
            targets = []
        # Old links from `after` to its targets go; `after` -> new -> old targets.
        old = [(a, b) for (a, b) in list(self.conns) if self._node(a) == after]
        for a, b in old:
            self._disconnect(a, b)
        for a, b in self._pairs(src_outs, new_in):
            self._connect(a, b)
        dst = targets or PLAYBACKS
        for a, b in self._pairs(new_out, dst):
            self._connect(a, b)
        return inst

    def add_parallel(self, uri, beside):
        """A new block on its own path next to `beside`: same source, same destination.
        The paths split where `beside` is fed and mix back together (JACK sums them) where it goes."""
        if beside not in self.plugins:
            raise RuntimeError("pick a block to go in parallel with")
        inst = self.new_instance(uri)
        with self.lock:
            bx = self.plugins[beside].get("x", 0.0)
            by = self.plugins[beside].get("y", 200.0)
        res = http_json("/effect/add%s?uri=%s&x=%f&y=%f" % (inst, urllib.parse.quote(uri, safe=""), bx, by + 220.0), timeout=30)
        if res is False or res is None:
            raise RuntimeError("the pedal could not load that effect")
        self._wait_for(lambda: inst in self.plugins)
        new_in, new_out = self.audio_ports(inst)
        srcs = self._in_sources(beside) or [CAPTURES[0]]
        dsts = self._out_targets(beside) or PLAYBACKS
        for a, b in self._pairs(srcs, new_in):
            self._connect(a, b)
        for a, b in self._pairs(new_out, dsts):
            self._connect(a, b)
        return inst

    def move_by(self, inst, steps):
        """Drag and drop: swap with neighbours until the block has moved `steps` places."""
        moved = 0
        for _ in range(abs(int(steps))):
            before = self.version
            try:
                self.move(inst, 1 if steps > 0 else -1)
            except RuntimeError:
                break
            moved += 1
            # wait for mod-ui to report the new cables before the next swap
            self._wait_for(lambda: self.version != before, timeout=3.0)
            time.sleep(0.15)
        return moved

    def remove(self, inst):
        srcs = self._in_sources(inst)
        tgts = self._out_targets(inst)
        res = http_json("/effect/remove%s" % inst, timeout=30)
        self._wait_for(lambda: inst not in self.plugins)
        for a, b in self._pairs(srcs, tgts):
            self._connect(a, b)
        return res

    def move(self, inst, direction):
        """Swap with the previous (-1) or next (+1) block in a straight chain."""
        if direction > 0:
            nxt = {self._node(b) for b in self._out_targets(inst)} - {"output"}
            if len(nxt) != 1:
                raise RuntimeError("nothing to swap with on the right")
            return self.move(nxt.pop(), -1)
        prev = {self._node(a) for a in self._in_sources(inst)} - {"input"}
        if len(prev) != 1:
            raise RuntimeError("nothing to swap with on the left")
        p = prev.pop()
        a_srcs = self._in_sources(p)                     # A -> P
        b_tgts = self._out_targets(inst)                 # X -> B
        with self.lock:
            links = [(a, b) for (a, b) in self.conns
                     if self._node(b) == p or (self._node(a) == p and self._node(b) == inst) or self._node(a) == inst]
        for a, b in links:
            self._disconnect(a, b)
        p_in, p_out = self.audio_ports(p)
        x_in, x_out = self.audio_ports(inst)
        for a, b in self._pairs(a_srcs, x_in) + self._pairs(x_out, p_in) + self._pairs(p_out, b_tgts):
            self._connect(a, b)
        return True
