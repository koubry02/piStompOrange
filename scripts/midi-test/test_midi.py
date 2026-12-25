#!/usr/bin/env python3
"""The pedal's MIDI controller side without a controller: ports, messages (Katana ones too), learn,
   what each mapping does, tap tempo, expression, Bluetooth search parsing.
   python3 scripts/midi-test/test_midi.py
"""
import os
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../userpatches/overlay/rootfs/usr/lib/pso"))
import midi  # noqa: E402

fails = 0


def check(what, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += 0 if ok else 1


ACONNECT = """client 0: 'System' [type=kernel]
    0 'Timer           '
    1 'Announce        '
client 14: 'Midi Through' [type=kernel]
    0 'Midi Through Port-0'
client 20: 'FS-1-WL' [type=kernel,card=1]
    0 'FS-1-WL MIDI 1  '
client 128: 'AIRSTEP Kat' [type=user,pid=612]
    0 'AIRSTEP Kat Bluetooth'
client 129: 'mod-host' [type=user,pid=700]
    0 'in'
"""
ins = midi.parse_inputs(ACONNECT, lambda pid: {"612": "bluetoothd"}.get(pid, "mod-host"))
check("controller ports: USB and Bluetooth, the system's own left out",
      [(i["port"], i["name"], i["kind"]) for i in ins] == [("20:0", "FS-1-WL", "usb"), ("128:0", "AIRSTEP Kat", "bluetooth")])

kat_bst = "F0 41 10 00 00 00 33 12 60 00 00 30 01 6F F7"
lines = {
    "pc": " 20:0   Program change          0, program 5",
    "cc": " 20:0   Control change          0, controller 64, value 127",
    "note": " 20:0   Note on                 1, note 60, velocity 100",
    "kat": "128:0   System exclusive           " + kat_bst,
    "ump": " 20:0    0  Program change          0, program 5",
}
ev = {k: midi.parse_event(v) for k, v in lines.items()}
check("aseqdump lines: program, CC, note, SysEx (and the newer layout with a group column)",
      ev["pc"]["num"] == 5 and ev["cc"]["value"] == 127 and ev["note"]["ch"] == 1 and ev["kat"]["data"][0] == 0xF0
      and ev["ump"]["num"] == 5 and midi.parse_event("Waiting for data. Press Ctrl+C to end.") is None)
check("a Katana message is matched by the setting it changes",
      midi.roland_set(ev["kat"]["data"]) == ("00000033", "60000030", 1) and midi.key_of(ev["kat"]) == "roland:00000033:60000030")
check("a bad checksum is not a Roland setting",
      midi.roland_set(bytes.fromhex("F0 41 10 00 00 00 33 12 60 00 00 30 01 6E F7".replace(" ", ""))) is None)
check("labels a guitarist reads",
      [midi.label_of(ev[k]) for k in ("pc", "cc", "note", "kat")] ==
      ["Program 5, channel 1", "CC 64 = 127, channel 1", "Note C4, channel 2", "Katana setting 60 00 00 30 = 1"])

done = []
acts = {n: (lambda n: lambda *a: done.append((n,) + a))(n)
        for n in ("step", "load", "scene", "scene_step", "stomp", "tempo", "knob", "looper", "jam", "allow_pairing")}
root = tempfile.mkdtemp()
m = midi.Midi(os.path.join(root, "pso-midi.json"), acts, log=lambda *a: None, run=lambda *a, **k: "")
m.inputs = ins
m.set_mappings([
    {"key": "cc:0:64", "action": "next"},
    {"key": "roland:00000033:60000030", "action": "stomp", "arg": "drive", "name": "A"},
    {"key": "pc:0:*", "action": "program"},
    {"key": "cc:0:7", "action": "knob", "arg": {"id": "/graph/vol", "symbol": "gain", "min": -20, "max": 0}},
    {"key": "note:1:60", "action": "tap"},
    {"key": "cc:0:80", "action": "scene", "arg": 2, "every": True},
])
check("mappings are kept on disk", len(midi.Midi(m.path, acts, run=m.run).cfg["mappings"]) == 6)

t = 1000.0
m.handle(midi.parse_event(lines["cc"]), t)
m.handle(midi.parse_event(" 20:0   Control change          0, controller 64, value 0"), t + 0.2)
check("a momentary switch (press then release) counts once", done == [("step", 1)])
done.clear()
m.handle(ev["kat"], t + 1)
m.handle(midi.parse_event("128:0   System exclusive  F0 41 10 00 00 00 33 12 60 00 00 30 00 70 F7"), t + 2)
check("each Katana press turns the effect on or off, whatever value it sends", done == [("stomp", "drive"), ("stomp", "drive")])
done.clear()
m.handle(midi.parse_event(" 20:0   Program change          0, program 9"), t + 3)
check("any program number picks that preset", done == [("load", 9)])
done.clear()
m.handle(midi.parse_event(" 20:0   Control change          0, controller 7, value 127"), t + 4)
m.handle(midi.parse_event(" 20:0   Control change          0, controller 7, value 0"), t + 4.1)
check("an expression pedal moves the knob across its range", done == [("knob", "/graph/vol", "gain", 0.0), ("knob", "/graph/vol", "gain", -20.0)])
done.clear()
# page turners: Bluetooth keyboards, read from /proc/bus/input/devices; their keys work as switches
DEVS = """I: Bus=0019 Vendor=0001 Product=0001 Version=0100
N: Name="gpio-keys"
H: Handlers=kbd event0
B: EV=3

I: Bus=0005 Vendor=1234 Product=5678 Version=0001
N: Name="PageFlip Butterfly"
H: Handlers=sysrq kbd leds event3
B: EV=120013

I: Bus=0003 Vendor=046d Product=c52b Version=0111
N: Name="USB Optical Mouse"
H: Handlers=mouse0 event4
B: EV=17
"""
kd = midi.parse_key_devices(DEVS)
check("a Bluetooth page turner is found as keys; the pedal's own buttons and a mouse aren't", [d["name"] for d in kd] == ["PageFlip Butterfly"]
      and kd[0]["port"] == "/dev/input/event3" and kd[0]["kind"] == "bluetooth")
mk = midi.Midi(os.path.join(root, "pso-midi-keys.json"), acts, log=lambda *a: None, run=lambda *a, **k: "")
mk.key_inputs = kd
mk.set_mappings([{"key": "key:109", "action": "next"}, {"key": "key:104", "action": "prev"}])
done.clear()
mk.handle({"port": "/dev/input/event3", "type": "key", "ch": 0, "num": 109, "value": 127}, t + 40)
mk.handle({"port": "/dev/input/event3", "type": "key", "ch": 0, "num": 109, "value": 0}, t + 40.1)
mk.handle({"port": "/dev/input/event3", "type": "key", "ch": 0, "num": 104, "value": 127}, t + 41)
check("Page down: next preset, Page up: previous (one step a press, the release ignored)", done == [("step", 1), ("step", -1)])
check("a key reads in plain words", midi.key_label("key:109") == "Key Page down" and mk.last[0]["from"] == "PageFlip Butterfly")
done.clear()
check("pedal curves: even, slow at the heel (x squared), fast at the heel", midi.curve("even", 0.5) == 0.5
      and midi.curve("slow", 0.5) == 0.25 and midi.curve("fast", 0.5) == 0.75 and midi.curve("slow", 1.0) == 1.0 and midi.curve(None, 2) == 1.0)
check("a curve is kept with its mapping, an unknown one becomes even",
      midi.clean_mapping({"key": "cc:0:7", "action": "knob", "arg": {"id": "/g/v", "symbol": "gain", "curve": "slow"}})["arg"]["curve"] == "slow"
      and midi.clean_mapping({"key": "cc:0:7", "action": "knob", "arg": {"id": "/g/v", "symbol": "gain", "curve": "x"}})["arg"]["curve"] == "even")
for k in range(4):
    m.handle(midi.parse_event(" 20:0   Note on                 1, note 60, velocity 100"), t + 10 + 0.5 * k)
check("tap tempo from the gaps between taps", done[-1] == ("tempo", 120.0))
done.clear()
m.handle(midi.parse_event(" 20:0   Control change          0, controller 80, value 0"), t + 20)
check("a toggle switch that sends 0 on every other press still counts with 'each message'", done == [("scene", 2)])

# learn: momentary (press and release) vs one message per press
done.clear()
m.learn(10)
now = m.learning["until"] - 9
m.handle(midi.parse_event(" 20:0   Control change          0, controller 81, value 127"), now)
m.handle(midi.parse_event(" 20:0   Control change          0, controller 81, value 0"), now + 0.1)
m._learn_tick(now + 1.5)
l1 = m.learned
m.learn(10)
now = m.learning["until"] - 9
m.handle(ev["kat"], now)
m._learn_tick(now + 1.5)
check("learn says what came in and whether the switch lets go by itself; nothing fires meanwhile",
      l1["key"] == "cc:0:81" and l1["every"] is False and m.learned["key"] == "roland:00000033:60000030"
      and m.learned["label"] == "Katana setting 60 00 00 30" and done == [])
m.set_mappings([{"key": "cc:0:64", "action": "prev"}], replace_keys=True)
check("a quick setup replaces only the switches it set", [x["action"] for x in m.cfg["mappings"] if x["key"] == "cc:0:64"] == ["prev"]
      and len(m.cfg["mappings"]) == 6)
for bad in ({"key": "cc:0:64", "action": "reboot"}, {"key": "rm -rf", "action": "next"}, {"key": "cc:0:1", "action": "stomp"}):
    try:
        midi.clean_mapping(bad)
        check("refused: %s" % bad, False)
    except ValueError:
        check("refused: %s" % bad, True)

# Bluetooth search: a controller with the MIDI service (or named like one), not other gear
answers = {
    ("bluetoothctl", "devices"): "Device AA:BB:CC:DD:EE:01 AIRSTEP Kat\nDevice AA:BB:CC:DD:EE:02 Galaxy Buds\n",
    ("bluetoothctl", "info", "AA:BB:CC:DD:EE:01"): "\tRSSI: 0xffffffc4 (-60)\n\tUUID: Vendor specific (03b80e5a-ede8-4b33-a751-6ce34ec4c700)\n",
    ("bluetoothctl", "info", "AA:BB:CC:DD:EE:02"): "\tUUID: Audio Sink (0000110b-0000-1000-8000-00805f9b34fb)\n",
}
m.run = lambda cmd, timeout=10: answers.get(tuple(cmd), "")
m.scan(1)
for _ in range(50):
    if not m.scanning:
        break
    import time
    time.sleep(0.05)
check("Bluetooth search finds MIDI controllers only", m.status()["found"] == [
    {"address": "AA:BB:CC:DD:EE:01", "name": "AIRSTEP Kat", "rssi": -60, "connected": False}])

# Looper footswitch: a press acts at once; held 1.5 s it undoes, held 3 s it clears (released before: nothing more)
import time as _t
m.set_mappings([{"key": "cc:0:92", "action": "jam", "arg": "startstop"}])
check("a band mapping keeps what it does", m.cfg["mappings"][-1]["arg"] == "startstop")
try:
    midi.clean_mapping({"key": "cc:0:93", "action": "jam", "arg": "dance"})
    check("an unknown band command is refused", False)
except ValueError:
    check("an unknown band command is refused", True)
m.set_mappings([{"key": "cc:0:90", "action": "looper", "arg": "button:1"}])
check("a looper mapping keeps what it does and the track", m.cfg["mappings"][-1]["arg"] == "button:1")
try:
    midi.clean_mapping({"key": "cc:0:91", "action": "looper", "arg": "explode:0"})
    check("an unknown looper command is refused", False)
except ValueError:
    check("an unknown looper command is refused", True)
press = lambda v: m.handle(midi.parse_event(" 20:0   Control change          0, controller 90, value %d" % v), _t.time())
done.clear()
press(127); _t.sleep(0.2); press(0); _t.sleep(1.6)
check("a looper press: record/play/overdub on that track, nothing else", done == [("looper", "button", 1)], )
m.set_mappings([{"key": "cc:0:92", "action": "jam", "arg": "startstop"}], replace_keys=True)
done.clear()
m.handle(midi.parse_event(" 20:0   Control change          0, controller 92, value 127"), _t.time())
check("a band press: start or stop the band", done == [("jam", "startstop")], )
done.clear()
press(127); _t.sleep(1.7)
check("held 1.5 s: undo", done == [("looper", "button", 1), ("looper", "undo", 1)])
_t.sleep(1.5); press(0)
check("held 3 s: clear", done[-1] == ("looper", "clear", 1))

print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
