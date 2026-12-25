#!/usr/bin/env python3
"""The factory presets: written as mod-ui pedalboard bundles from the specs below.

Run: python3 scripts/presets/make_presets.py
Writes userpatches/overlay/rootfs/usr/lib/pso/presets/ (one .pedalboard folder per preset and factory.json with the
order, tags and the files each preset links to). prepare_content.py puts them in the image in place of every other
preset; scripts/presets/test_factory.py checks them.

Ports, ranges and versions come from the plugins' own TTL files (scripts/presets/plugins.json, made with lv2db.py
from the plugin bundle the image installs, plus our pso-routing.lv2), so every value set here exists and is in range.

Rules the specs keep: one guitar on In 1; dynamics, then drive, amp, cab, modulation, delay, reverb; mono until the
first stereo effect, stereo after (never stereo back to mono); after a NAM block only the DIE reverb (NAM can put out
NaN while it loads, and a delay or reverb with feedback keeps that as a burst of noise; DIE Reverb is NaN-safe).
"""
import json
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso/presets")
DB = json.load(open(os.path.join(HERE, "plugins.json")))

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
    "basscab": "http://VeJaPlugins.com/plugins/Release/BassCab",
    "irloader": "http://moddevices.com/plugins/mod-devel/cabsim-IR-loader",
    "nam": "http://github.com/mikeoliphant/neural-amp-modeler-lv2",
    "chorus": "http://guitarix.sourceforge.net/plugins/gx_chorus_stereo#_chorus_stereo",
    "vibe": "http://rakarrack.sourceforge.net/effects.html#Vibe",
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


def room(name="room", dry=88, late=14, size=14, decay=1.0):
    return B(name, "room", dry_level=dry, early_level=10, late_level=late, size=size, decay=decay, predelay=6,
             in_low_cut=80, in_high_cut=9000)


def plate(name="plate", dry=85, wet=16, decay=1.6, algorithm=1, high_cut=9000):
    return B(name, "plate", dry_level=dry, early_level=wet, decay=decay, algorithm=algorithm, predelay=8, low_cut=120,
             high_cut=high_cut)


# title, tags, what it is, tempo, In (hum, noise), chain. A chain item is a block, or a Split:
# {"split": type, "lanes": [[blocks], [blocks]], "mixer": {values}}.
PRESETS = [
    ("Clean Sparkle", ["Clean"], "Compressed clean with a slow stereo chorus and a plate.", 100, (1, 0), [
        B("comp", "comp", thr=-20, rat=3, att=10, rel=150, mak=4, kn=3),
        B("amp", "supersonic", GAIN=0.12, BASS=0.45, TREBLE=0.6, VOLUME=0.35),
        cab(),
        B("chorus", "chorus", level=0.35, delay=0.02, depth=0.03, freq=0.8),
        plate(),
    ]),
    ("Edge of Breakup", ["Crunch", "Clean"], "A Klon into a Vox: clean when you play soft, it growls when you dig in.", 110, (1, 0), [
        B("klon", "klon", gain=0.35, treble=0.55, level=0.55, mode=0),
        B("amp", "ac30", topboost=1, gain1=0.5, gain2=0.4, treble=0.55, bass=0.45, volume=0.45),
        cab(ir=IR_1960_414),
        room(),
    ]),
    ("Orange Crunch", ["Crunch", "Rock"], "An Orange Tiny Terror into an Orange 2x12: classic rock crunch.", 120, (1, 0), [
        B("amp", "tinyterror", GAIN1=0.55, TONE=0.55, VOLUME=0.5),
        cab(),
        B("reverb", "die", blend=0.15, roomsz=0.55, enable=1),
    ]),
    ("Plexi Crunch", ["Crunch", "Rock"], "A Plexi into a 4x12 with a 57 close up.", 120, (1, 0), [
        B("amp", "plexi", BASS=0.45, MID=0.65, TREBLE=0.55, PRESENSE=0.3, VOLUME=0.55, MASTER=0.45),
        cab(ir=IR_1960_57),
        room(dry=90, late=10, size=10, decay=0.7),
    ]),
    ("Blues Lead", ["Lead", "Blues"], "A Tube Screamer into a Fender, a tape echo and a little room.", 96, (1, 0), [
        B("ts", "ts9", fslider0_=-8, fslider1_=550, fslider2_=0.45),
        B("amp", "supersonic", GAIN=0.45, BASS=0.5, TREBLE=0.5, VOLUME=0.3),
        cab(),
        B("delay", "ddelay", BPM=96, NOTES=8, FEEDBACK=20, LEVEL=20, MODE=2, HIGHPASS=150, HOWPASS=4000),
        B("reverb", "die", blend=0.18, roomsz=0.6, enable=1),
    ]),
    ("Rock Rhythm", ["Rock", "High gain"], "Tight, gated rhythm: an SD-1 into a Dark Terror, no reverb.", 120, (1, 1), [
        B("gate", "gate", threshold=-55, attack=1, hold=50, decay=150, gaterange=-70),
        B("sd1", "sd1", DRIVE=0.4, LEVEL=-6, TONE=600),
        B("amp", "darkterror", GAIN=0.45, SHAPE=0.55, VOLUME=0.5),
        cab(ir=IR_1960_57CAP),
    ]),
    ("Modern Metal", ["High gain", "Metal"], "Gate, a clean Tube Screamer boost into a cranked Dark Terror, a 4x12, tight lows.", 140, (1, 1), [
        B("gate", "gate", threshold=-50, attack=0.5, hold=30, decay=80, gaterange=-80),
        B("boost", "ts9", fslider0_=-2, fslider1_=700, fslider2_=0.0),
        B("amp", "darkterror", GAIN=0.75, SHAPE=0.35, VOLUME=0.45),
        cab(ir=IR_1960_57CAP),
        B("eq", "eq10", band63hz=-4, band125hz=1, band500hz=-3, band2khz=2, band8khz=-3),
        room(dry=92, late=8, size=10, decay=0.6),
    ]),
    ("Lead Delay", ["Lead", "Rock"], "Boosted Plexi lead with a stereo delay on the tempo (dotted eighths left, quarters right).", 120, (1, 0), [
        B("ts", "ts9", fslider0_=-8, fslider1_=500, fslider2_=0.3),
        B("amp", "plexi", BASS=0.4, MID=0.75, TREBLE=0.55, PRESENSE=0.35, VOLUME=0.7, MASTER=0.45),
        cab(ir=IR_1960_87),
        B("delay", "bollie", tempo_mode=0, mix=25, feedback=35, crossf=30, low_on=1, low_f=150, high_on=1, high_f=4500,
          div_l=3, div_r=0),
        plate(dry=85, wet=15, decay=2.0),
    ]),
    ("Ambient Wet and Dry", ["Ambient", "Lanes"], "Two lanes: the dry clean amp on A, a long delay into a big reverb, all wet, on B.", 80, (1, 0), [
        B("comp", "comp", thr=-16, rat=2.5, att=20, rel=250, mak=3, kn=3),
        B("amp", "supersonic", GAIN=0.15, BASS=0.5, TREBLE=0.55, VOLUME=0.35),
        cab(),
        {"split": 0, "lanes": [[], [
            B("delay", "bollie", tempo_mode=0, mix=100, feedback=55, crossf=40, low_on=1, low_f=250, high_on=1,
              high_f=3500, div_l=3, div_r=0),
            B("reverb", "mverb", mix=100, decay=85, size=90, predelay=20, damping=40, density=70, bandwidth=60,
              earlymix=40, gain=100),
        ]], "mixer": {"a_level": 0, "b_level": -6}},
    ]),
    ("Funk Wah", ["Clean", "Funk"], "Squeezed clean into an auto-wah that follows your picking.", 100, (1, 0), [
        B("comp", "comp", thr=-22, rat=4, att=5, rel=100, mak=6, kn=3),
        B("wah", "autowah"),
        B("amp", "supersonic", GAIN=0.1, BASS=0.4, TREBLE=0.65, VOLUME=0.35),
        cab(ir=IR_1960_414),
        room(dry=92, late=8, size=10, decay=0.5),
    ]),
    ("Country Slapback", ["Clean", "Country"], "Snappy compressed Fender with one short tape slap.", 120, (1, 0), [
        B("comp", "comp", thr=-20, rat=4, att=3, rel=80, mak=5, kn=3),
        B("amp", "supersonic", GAIN=0.2, BASS=0.4, TREBLE=0.7, VOLUME=0.35),
        cab(),
        B("slap", "ddelay", BPM=120, NOTES=11, FEEDBACK=1, LEVEL=35, MODE=2, HIGHPASS=200, HOWPASS=5000),
        B("reverb", "die", blend=0.12, roomsz=0.5, enable=1),
    ]),
    ("Jazz Warm", ["Clean", "Jazz"], "Dark, round clean with a soft room.", 90, (1, 0), [
        B("amp", "supersonic", GAIN=0.12, BASS=0.6, TREBLE=0.3, VOLUME=0.35),
        cab(ir=IR_1960_121),
        B("eq", "eq10", band250hz=1, band4khz=-3, band8khz=-6, band16khz=-8),
        room(dry=85, late=15, size=16, decay=1.2),
    ]),
    ("Fuzz Rock", ["Fuzz", "Rock"], "A Fuzz Face into a clean-ish Plexi: roll the guitar's volume back to clean it up.", 120, (1, 1), [
        B("fuzz", "fuzzface", FUZZ=0.7, LEVEL=0.45),
        B("amp", "plexi", BASS=0.45, MID=0.6, TREBLE=0.55, PRESENSE=0.25, VOLUME=0.35, MASTER=0.5),
        cab(ir=IR_1960_57),
        room(dry=90, late=10, size=12, decay=0.8),
    ]),
    ("Doom Fuzz", ["Fuzz", "High gain"], "Big Muff into a Tiny Terror and a 4x12: low, thick and slow.", 70, (1, 1), [
        B("muff", "muff", Sustain=0.8, Tone=0.4, Level=0.5),
        B("amp", "tinyterror", GAIN1=0.6, TONE=0.4, VOLUME=0.5),
        cab(ir=IR_1960_57CAP),
        B("reverb", "die", blend=0.2, roomsz=0.75, enable=1),
    ]),
    ("Vibe Trip", ["Modulation", "Crunch"], "A Uni-Vibe throb into a Vox, with a wide reverb.", 90, (1, 0), [
        B("vibe", "vibe", WIDTH=80, TEMPO=40, DEPTH=80, WETDRY=64, FB=30, TYPE=0, STEREO=0),
        B("amp", "ac30", topboost=0, gain1=0.6, gain2=0.4, treble=0.5, bass=0.5, volume=0.45),
        cab(ir=IR_1960_414),
        B("reverb", "mverb", mix=20, decay=50, size=60, predelay=10, damping=50, density=60, bandwidth=60,
          earlymix=50, gain=100),
    ]),
    ("Surf Tremolo", ["Clean", "Modulation"], "Bright Fender, tube tremolo and a splashy plate.", 120, (1, 0), [
        B("amp", "supersonic", GAIN=0.15, BASS=0.45, TREBLE=0.65, VOLUME=0.35),
        cab(),
        B("tremolo", "tremolo", sinewave=0, depth=0.6, speed=6, gain=0),
        plate(dry=75, wet=35, decay=2.5, algorithm=2, high_cut=6000),
    ]),
    ("Octave Lead", ["Fuzz", "Lead"], "An octave down under a Big Muff: huge single notes, with a delay on the tempo.", 110, (1, 1), [
        B("octave", "oc2", DIRECT=0.6, OCTAVE1=0.6, OCTAVE2=0.0),
        B("muff", "muff", Sustain=0.65, Tone=0.55, Level=0.5),
        B("amp", "plexi", BASS=0.45, MID=0.6, TREBLE=0.5, PRESENSE=0.25, VOLUME=0.35, MASTER=0.5),
        cab(ir=IR_1960_57),
        B("delay", "bollie", tempo_mode=0, mix=20, feedback=30, crossf=20, low_on=1, low_f=150, high_on=1, high_f=4000,
          div_l=2, div_r=2),
    ]),
    ("NAM Amp and IR", ["NAM", "Crunch"], "Your amp from TONE3000 or the Starter amps, through a cab IR. Pick another amp or IR in its block.", 120, (1, 1), [
        B("boost", "ts9", fslider0_=-6, fslider1_=600, fslider2_=0.15),
        B("NAM_amp", "nam", input_level=0, output_level=0, quality_scale=0.25, file=NAM_FILE),
        B("ir", "irloader", Gain=-6, file=IR_FILE),
        B("reverb", "die", blend=0.18, roomsz=0.6, enable=1),
    ]),
    ("Two Amps Stereo", ["Lanes", "Crunch"], "Two lanes: a Vox on the left, an Orange through a 2x12 IR on the right.", 120, (1, 0), [
        {"split": 0, "lanes": [[
            B("amp_a", "ac30", topboost=1, gain1=0.55, gain2=0.4, treble=0.55, bass=0.45, volume=0.45),
            cab("cab_a", IR_1960_414),
        ], [
            B("amp_b", "tinyterror", GAIN1=0.5, TONE=0.5, VOLUME=0.5),
            cab("cab_b"),
        ]], "mixer": {"a_level": -7.5, "a_pan": -70, "b_level": 1.5, "b_pan": 70}},
        B("reverb", "die", blend=0.12, roomsz=0.55, enable=1),
    ]),
    ("Bass DI", ["Bass"], "For bass: compressor, an SVT and an Ampeg cab.", 100, (1, 0), [
        B("comp", "comp", thr=-16, rat=4, att=15, rel=200, mak=4, kn=3),
        B("amp", "svt", BASS=0.55, MIDDLE=0.5, TREBLE=0.45, VOLUME=0.3, LOWSWITCH=1, MIDSWITCH=1, HIGHSWITCH=0, CABSWITCH=0),
        B("cab", "basscab", Model=0),
    ]),
]

POWER_ON = "Orange Crunch"

# Each preset's Out level (dB), so they all play about as loud as each other: about -20 dBFS RMS with peaks under
# -1 dBFS, measured by rendering every preset through the pedal's own plugins (scripts/presets/render).
LEVELS = {
    "Clean Sparkle": 4.5,
    "Edge of Breakup": -4.5,
    "Orange Crunch": 7.5,
    "Plexi Crunch": -3.5,
    "Blues Lead": 0.5,
    "Rock Rhythm": -2.0,
    "Modern Metal": -1.5,
    "Lead Delay": -10.5,
    "Ambient Wet and Dry": 2.5,
    "Funk Wah": -6.0,
    "Country Slapback": 1.5,
    "Jazz Warm": -3.0,
    "Fuzz Rock": -3.0,
    "Doom Fuzz": -1.0,
    "Vibe Trip": -2.0,
    "Surf Tremolo": -0.5,
    "Octave Lead": -10.0,
    "NAM Amp and IR": 6.5,
    "Two Amps Stereo": 4.5,
    "Bass DI": 9.0,
}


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


def build(title, chain, inn):
    b = Board(title)
    x = 300.0
    _, cur, _ = b.add("pso_in_1", U["in"], {"hum": inn[0], "noise": inn[1]}, 0.0, 100.0)
    b.arcs.append(("capture_1", "pso_in_1/in"))
    files = {}

    def place(blk, cur, y):
        nonlocal x
        uri = U[blk["kind"]]
        vals = dict(blk["values"])
        f = vals.pop("file", None)
        ins, outs, n = b.add(blk["name"], uri, vals, x, y)
        x += 280.0
        if blk["kind"] == "vibe":                 # stereo plugin in mono mode: both in, the left out
            outs = outs[:1]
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
    _, oouts, _ = b.add("pso_out_1", U["out"], {"level": LEVELS.get(title, 0.0)}, x, 100.0)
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


def write(out=OUT):
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    meta = {"order": [], "tags": {}, "notes": {}, "links": {}, "power_on": bundle_name(POWER_ON)}
    for title, tags, note, bpm, inn, chain in PRESETS:
        b, files = build(title, chain, inn)
        name = bundle_name(title)
        base = name[:-len(".pedalboard")]
        d = os.path.join(out, name)
        os.makedirs(d)
        open(os.path.join(d, base + ".ttl"), "w").write(ttl(b, bpm))
        open(os.path.join(d, "manifest.ttl"), "w").write(MANIFEST % (base, base))
        open(os.path.join(d, "addressings.json"), "w").write("{}\n")
        for rel, f in files.items():
            eff, fn = rel.split("/")
            uri = next(blk["uri"] for blk in b.blocks if "effect-%d" % blk["number"] == eff)
            os.makedirs(os.path.join(d, eff), exist_ok=True)
            from urllib.parse import quote
            open(os.path.join(d, eff, "effect.ttl"), "w").write(STATE % (uri, f["param"], quote(fn)))
            open(os.path.join(d, eff, "manifest.ttl"), "w").write(STATE_MANIFEST % uri)
            meta["links"].setdefault(name, {})[rel] = f["target"]
        meta["order"].append(name)
        meta["tags"][name] = tags
        meta["notes"][name] = note
    json.dump(meta, open(os.path.join(out, "factory.json"), "w"), indent=1)
    return meta


if __name__ == "__main__":
    m = write()
    print("%d presets in %s" % (len(m["order"]), os.path.normpath(OUT)))
