"""Pedalboard bundles from a chain of blocks, for mod-ui: the factory presets (scripts/presets/make_presets.py) and
the presets tone match builds on the pedal use the same code. Also the plan the offline render host runs
(scripts/presets/render/host.c, and pso-tonebuild on the pedal) for a chain.

Ports, ranges and versions come from the plugins' own TTL files (plugins.json, next to this file in the image; made
with scripts/presets/lv2db.py), so every value set exists and is in range.
"""
import json
import os
import shutil
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
DB = json.load(open(os.path.join(HERE, "presetgen", "plugins.json")))

U = {
    "comp": "urn:zamaudio:ZamComp",
    "gate": "http://hippie.lt/lv2/gate",
    "ts9": "http://guitarix.sourceforge.net/plugins/gxts9#ts9sim",
    "klon": "https://github.com/jatinchowdhury18/KlonCentaur",
    "sd1": "http://guitarix.sourceforge.net/plugins/gx_sd1sim_#_sd1sim_",
    "fuzzface": "http://guitarix.sourceforge.net/plugins/gx_fuzzface_#_fuzzface_",
    "muff": "http://moddevices.com/plugins/mod-devel/BigMuffPi",
    "supersonic": "http://guitarix.sourceforge.net/plugins/gx_supersonic_#_supersonic_",
    "ac30": "https://github.com/brummer10/VintageAC30",
    "plexi": "http://guitarix.sourceforge.net/plugins/gx_plexi_#_plexi_",
    "tinyterror": "http://guitarix.sourceforge.net/plugins/XTinyTerror_#_tinyterror_",
    "darkterror": "http://guitarix.sourceforge.net/plugins/XDarkTerror_#_darkterror_",
    "svt": "http://guitarix.sourceforge.net/plugins/gx_ampegsvt_#_ampegsvt_",
    "irloader": "http://moddevices.com/plugins/mod-devel/cabsim-IR-loader",
    "nam": "http://github.com/mikeoliphant/neural-amp-modeler-lv2",
    "chorus": "http://guitarix.sourceforge.net/plugins/gx_chorus_stereo#_chorus_stereo",
    "phaser": "http://guitarix.sourceforge.net/plugins/gx_phaser#_phaser",
    "tremolo": "http://guitarix.sourceforge.net/plugins/gxtubetremelo#tubetremelo",
    "autowah": "http://guitarix.sourceforge.net/plugins/gxautowah#autowah",
    "oc2": "http://guitarix.sourceforge.net/plugins/gx_oc_2_#_oc_2_",
    "bollie": "https://ca9.eu/lv2/bolliedelay",
    "ddelay": "http://guitarix.sourceforge.net/plugins/gx_digital_delay_#_digital_delay_",
    "plate": "urn:dragonfly:plate",
    "room": "urn:dragonfly:room",
    "die": "urn:distrho:a-reverb",
    "eq10": "http://moddevices.com/plugins/caps/Eq10",
    "mverb": "http://distrho.sf.net/plugins/MVerb",
    "split": "https://github.com/koubry02/piStompOrange#split",
    "mixer": "https://github.com/koubry02/piStompOrange#merge",
    "in": "https://github.com/koubry02/piStompOrange#in",
    "out": "https://github.com/koubry02/piStompOrange#out",
}

# The files a block loads: the NAM block plays the amp picked in the app (TONE3000 or Starter amps), the IR loader
# the cab IR the image makes. prepare_content.py links them into the preset.
NAM_FILE = ("default.nam", "NAM Models/Tone3000/_current.nam", "http://github.com/mikeoliphant/neural-amp-modeler-lv2#model")
IR_PARAM = "http://moddevices.com/plugins/mod-devel/cabsim-IR-loader#ir"
IR_FILE = ("piStompOrange 2x12.wav", "Speaker Cabinets IRs/piStompOrange/piStompOrange 2x12.wav", IR_PARAM)
# Two IRs of a 1960 4x12 from VeJa's British 1960A bundle, copied in by prepare_content.py (the plugin itself puts
# out garbage from its second copy on, so the presets play its IRs through the IR loader instead).
IR_1960_57 = ("1960 4x12 SM57.wav", "Speaker Cabinets IRs/piStompOrange/1960 4x12 SM57.wav", IR_PARAM)
IR_1960_87 = ("1960 4x12 U87.wav", "Speaker Cabinets IRs/piStompOrange/1960 4x12 U87.wav", IR_PARAM)
IR_1960_57CAP = ("1960 4x12 SM57 cap.wav", "Speaker Cabinets IRs/piStompOrange/1960 4x12 SM57 cap.wav", IR_PARAM)
IR_1960_414 = ("1960 4x12 C414.wav", "Speaker Cabinets IRs/piStompOrange/1960 4x12 C414.wav", IR_PARAM)
IR_1960_121 = ("1960 4x12 R121.wav", "Speaker Cabinets IRs/piStompOrange/1960 4x12 R121.wav", IR_PARAM)
# VeJa's Cabinet plugin is not used either: from its second copy on it puts out garbage, like the 1960A.


def cab(name="cab", ir=IR_FILE):
    return B(name, "irloader", Gain=0, file=ir)


def B(name, kind, **values):
    return {"name": name, "kind": kind, "values": values}


def P(name, uri, **values):
    """A block of any plugin, by its URI (the tone builder picks from every effect on the pedal)."""
    return {"name": name, "kind": "", "uri": uri, "values": values}


def room(name="room", dry=88, late=14, size=14, decay=1.0):
    return B(name, "room", dry_level=dry, early_level=10, late_level=late, size=size, decay=decay, predelay=6,
             in_low_cut=80, in_high_cut=9000)


def plate(name="plate", dry=85, wet=16, decay=1.6, algorithm=1, high_cut=9000):
    return B(name, "plate", dry_level=dry, early_level=wet, decay=decay, algorithm=algorithm, predelay=8, low_cut=120,
             high_cut=high_cut)


def ports(uri, kind, io):
    return [p for p in DB[uri]["ports"] if kind in p["types"] and io in p["types"]]


def bundle_name(title):
    return "".join(c if c.isalnum() else "_" for c in title).strip("_") + ".pedalboard"


class Board:
    def __init__(self, title):
        self.title, self.blocks, self.arcs, self.n = title, [], [], 0

    def add(self, name, uri, values, x, y, on=True):
        self.n += 1
        self.blocks.append({"name": name, "uri": uri, "values": values, "x": x, "y": y, "on": on, "number": self.n})
        ins = ["%s/%s" % (name, p["symbol"]) for p in ports(uri, "AudioPort", "InputPort")]
        outs = ["%s/%s" % (name, p["symbol"]) for p in ports(uri, "AudioPort", "OutputPort")]
        return ins, outs, self.n

    def wire(self, src, dst):
        """Mono into stereo feeds both sides; stereo into stereo side by side. Never stereo into mono."""
        if not src or not dst:
            return
        if len(src) == 1:
            for d in dst[:2]:
                self.arcs.append((src[0], d))
        elif len(dst) == 1:
            raise ValueError("%s: stereo into mono at %s" % (self.title, dst[0]))
        else:
            for s, d in zip(src[:2], dst[:2]):
                self.arcs.append((s, d))


def build(title, chain, inn, level=0.0):
    b = Board(title)
    x = 300.0
    _, cur, _ = b.add("pso_in_1", U["in"], {"hum": inn[0], "noise": inn[1]}, 0.0, 100.0)
    b.arcs.append(("capture_1", "pso_in_1/in"))
    files = {}

    def place(blk, cur, y):
        nonlocal x
        uri = blk.get("uri") or U[blk["kind"]]
        vals = dict(blk["values"])
        f = vals.pop("file", None)
        ins, outs, n = b.add(blk["name"], uri, vals, x, y)
        x += 280.0
        b.wire(cur, ins)
        if f:
            files["effect-%d/%s" % (n, f[0])] = {"target": f[1], "param": f[2]}
        return outs

    for item in chain:
        if "split" in item:
            sins, souts, _ = b.add("split", U["split"], {"type": item["split"]}, x, 100.0)
            b.wire(cur, sins)
            x += 280.0
            x0, ends = x, []
            for k, lane in enumerate(item["lanes"]):
                x = x0
                lc = souts[2 * k:2 * k + 2]
                if lane:
                    lc = lc[:1]                    # a lane of mono blocks starts from the Split's left side
                for blk in lane:
                    lc = place(blk, lc, 100.0 + 220.0 * k)
                ends.append(lc)
            x = x0 + 280.0 * max(len(l) for l in item["lanes"])
            mins, mouts, _ = b.add("mixer", U["mixer"], item.get("mixer", {}), x, 100.0)
            x += 280.0
            for k, lc in enumerate(ends):
                b.wire(lc, mins[2 * k:2 * k + 2])
            cur = mouts
        else:
            cur = place(item, cur, 100.0)
    _, oouts, _ = b.add("pso_out_1", U["out"], {"level": level}, x, 100.0)
    b.wire(cur, ["pso_out_1/in_l", "pso_out_1/in_r"])
    b.arcs.append(("pso_out_1/out_l", "playback_1"))
    b.arcs.append(("pso_out_1/out_r", "playback_2"))
    return b, files


HEADER = """@prefix atom:  <http://lv2plug.in/ns/ext/atom#> .
@prefix doap:  <http://usefulinc.com/ns/doap#> .
@prefix ingen: <http://drobilla.net/ns/ingen#> .
@prefix lv2:   <http://lv2plug.in/ns/lv2core#> .
@prefix midi:  <http://lv2plug.in/ns/ext/midi#> .
@prefix mod:   <http://moddevices.com/ns/mod#> .
@prefix pedal: <http://moddevices.com/ns/modpedal#> .
@prefix rdfs:  <http://www.w3.org/2000/01/rdf-schema#> .
"""

HW = """
<capture_1>
    a lv2:AudioPort ,
        lv2:InputPort ;
    lv2:index 5 ;
    lv2:name "Capture 1" ;
    lv2:portProperty lv2:connectionOptional ;
    lv2:symbol "capture_1" .

<capture_2>
    a lv2:AudioPort ,
        lv2:InputPort ;
    lv2:index 6 ;
    lv2:name "Capture 2" ;
    lv2:portProperty lv2:connectionOptional ;
    lv2:symbol "capture_2" .

<playback_1>
    a lv2:AudioPort ,
        lv2:OutputPort ;
    lv2:index 7 ;
    lv2:name "Playback 1" ;
    lv2:portProperty lv2:connectionOptional ;
    lv2:symbol "playback_1" .

<playback_2>
    a lv2:AudioPort ,
        lv2:OutputPort ;
    lv2:index 8 ;
    lv2:name "Playback 2" ;
    lv2:portProperty lv2:connectionOptional ;
    lv2:symbol "playback_2" .
"""


def ttl(b, bpm):
    s = HEADER
    for i, (t, h) in enumerate(b.arcs, 1):
        s += "\n_:b%d\n    ingen:tail <%s> ;\n    ingen:head <%s> .\n" % (i, t, h)
    for blk in b.blocks:
        d = DB[blk["uri"]]
        ain, aout = ports(blk["uri"], "AudioPort", "InputPort"), ports(blk["uri"], "AudioPort", "OutputPort")
        cin, cout = ports(blk["uri"], "ControlPort", "InputPort"), ports(blk["uri"], "ControlPort", "OutputPort")
        syms = [p["symbol"] for p in ain + aout + cin + cout] + [":bypass"]
        s += """
<%s>
    ingen:canvasX %.1f ;
    ingen:canvasY %.1f ;
    ingen:enabled %s ;
    ingen:polyphonic false ;
    lv2:microVersion %d ;
    lv2:minorVersion %d ;
    mod:builderVersion 0 ;
    mod:releaseNumber 0 ;
    lv2:port <%s> ;
    lv2:prototype <%s> ;
    pedal:instanceNumber %d ;
    pedal:preset <> ;
    a ingen:Block .
""" % (blk["name"], blk["x"], blk["y"], "true" if blk["on"] else "false", int(d.get("micro") or 0),
       int(d.get("minor") or 0), "> ,\n             <".join("%s/%s" % (blk["name"], y) for y in syms), blk["uri"],
       blk["number"])
        for p in ain:
            s += "\n<%s/%s>\n    a lv2:AudioPort ,\n        lv2:InputPort .\n" % (blk["name"], p["symbol"])
        for p in aout:
            s += "\n<%s/%s>\n    a lv2:AudioPort ,\n        lv2:OutputPort .\n" % (blk["name"], p["symbol"])
        for p in cin:
            v = blk["values"].get(p["symbol"], p["default"])
            s += "\n<%s/%s>\n    ingen:value %f ;\n    a lv2:ControlPort ,\n        lv2:InputPort .\n" % (
                blk["name"], p["symbol"], float(v))
        for p in cout:
            s += "\n<%s/%s>\n    a lv2:ControlPort ,\n        lv2:OutputPort .\n" % (blk["name"], p["symbol"])
        s += "\n<%s/:bypass>\n    ingen:value %d ;\n    a lv2:ControlPort ,\n        lv2:InputPort .\n" % (
            blk["name"], 0 if blk["on"] else 1)
    s += """
<:bpb>
    ingen:value 4.000000 ;
    lv2:index 0 ;
    a lv2:ControlPort ,
        lv2:InputPort .

<:bpm>
    ingen:value %f ;
    lv2:index 1 ;
    a lv2:ControlPort ,
        lv2:InputPort .

<:rolling>
    ingen:value 0 ;
    lv2:index 2 ;
    a lv2:ControlPort ,
        lv2:InputPort .
""" % float(bpm)
    s += HW
    hw = ["capture_1", "capture_2", "playback_1", "playback_2"]
    s += """
<>
    doap:name "%s" ;
    pedal:unitName "" ;
    pedal:unitModel "" ;
    pedal:width 3000 ;
    pedal:height 2000 ;
    pedal:addressings <addressings.json> ;
    pedal:version 0 ;
    ingen:polyphony 1 ;
    ingen:arc %s ;
    ingen:block %s ;
    ingen:port <:bpb> ,
        <:bpm> ,
        <:rolling> ,
        %s ;
    lv2:port <:bpb> ,
        <:bpm> ,
        <:rolling> ,
        %s ;
    a lv2:Plugin ,
        ingen:Graph ,
        pedal:Pedalboard .
""" % (b.title, " ,\n        ".join("_:b%d" % i for i in range(1, len(b.arcs) + 1)),
       " ,\n        ".join("<%s>" % blk["name"] for blk in b.blocks),
       " ,\n        ".join("<%s>" % h for h in hw), " ,\n        ".join("<%s>" % h for h in hw))
    return s


MANIFEST = """@prefix ingen: <http://drobilla.net/ns/ingen#> .
@prefix lv2:   <http://lv2plug.in/ns/lv2core#> .
@prefix pedal: <http://moddevices.com/ns/modpedal#> .
@prefix rdfs:  <http://www.w3.org/2000/01/rdf-schema#> .

<%s.ttl>
    lv2:prototype ingen:GraphPrototype ;
    a lv2:Plugin ,
        ingen:Graph ,
        pedal:Pedalboard ;
    rdfs:seeAlso <%s.ttl> .
"""

STATE = """@prefix lv2: <http://lv2plug.in/ns/lv2core#> .
@prefix pset: <http://lv2plug.in/ns/ext/presets#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix state: <http://lv2plug.in/ns/ext/state#> .

<>
	a pset:Preset ;
	lv2:appliesTo <%s> ;
	state:state [
		<%s> <%s>
	] .
"""

STATE_MANIFEST = """@prefix lv2: <http://lv2plug.in/ns/lv2core#> .
@prefix pset: <http://lv2plug.in/ns/ext/presets#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

<effect.ttl>
	lv2:appliesTo <%s> ;
	a pset:Preset ;
	rdfs:seeAlso <effect.ttl> .
"""




def write_bundle(out_dir, title, chain, inn=(1, 0), bpm=120, level=0.0):
    """One preset as a pedalboard bundle in out_dir. Returns (bundle path, {relative state file: target file})."""
    b, files = build(title, chain, inn, level)
    name = bundle_name(title)
    base = name[:-len(".pedalboard")]
    d = os.path.join(out_dir, name)
    os.makedirs(d)
    open(os.path.join(d, base + ".ttl"), "w").write(ttl(b, bpm))
    open(os.path.join(d, "manifest.ttl"), "w").write(MANIFEST % (base, base))
    open(os.path.join(d, "addressings.json"), "w").write("{}\n")
    links = {}
    for rel, f in files.items():
        eff, fn = rel.split("/")
        uri = next(blk["uri"] for blk in b.blocks if "effect-%d" % blk["number"] == eff)
        os.makedirs(os.path.join(d, eff), exist_ok=True)
        open(os.path.join(d, eff, "effect.ttl"), "w").write(STATE % (uri, f["param"], quote(fn)))
        open(os.path.join(d, eff, "manifest.ttl"), "w").write(STATE_MANIFEST % uri)
        links[rel] = f["target"]
    return d, links


def plan(b, files, binaries, paths):
    """The render host's plan for a built board: binaries {uri: (bundle dir, .so)}, paths {file target: real path}."""
    L = []
    for blk in b.blocks:
        uri = blk["uri"]
        if uri not in binaries:
            raise KeyError("no binary for %s" % uri)
        bd, so = binaries[uri]
        L.append("P\t%s\t%s\t%s\t%s" % (blk["name"], bd, so, uri))
        for p in DB[uri]["ports"]:
            ty = p["types"]
            kind = ("ai" if "InputPort" in ty else "ao") if "AudioPort" in ty else \
                   ("ci" if "InputPort" in ty else "co") if "ControlPort" in ty else \
                   ("atomi" if "InputPort" in ty else "atomo") if "AtomPort" in ty else None
            if kind is None:
                continue
            L.append("T\t%s\t%d\t%s" % (blk["name"], p["index"], kind))
            if kind in ("ci", "co"):
                v = blk["values"].get(p["symbol"], p["default"]) if kind == "ci" else 0
                L.append("V\t%s\t%d\t%s" % (blk["name"], p["index"], float(v if v is not None else 0)))
        for rel, f in files.items():
            if rel.startswith("effect-%d/" % blk["number"]):
                L.append("S\t%s\t%s\t%s" % (blk["name"], f["param"], paths[f["target"]]))
    idx = {}
    for blk in b.blocks:
        for p in DB[blk["uri"]]["ports"]:
            idx["%s/%s" % (blk["name"], p["symbol"])] = p["index"]
    for t, h in b.arcs:
        src = ("capture_1", 0) if t == "capture_1" else (t.split("/")[0], idx[t])
        dst = ("playback", int(h[-1]) - 1) if h.startswith("playback") else (h.split("/")[0], idx[h])
        L.append("C\t%s\t%d\t%s\t%d" % (src[0], src[1], dst[0], dst[1]))
    return "\n".join(L) + "\n"
