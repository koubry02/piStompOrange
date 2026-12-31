#!/usr/bin/env python3
"""The dropout trace (xruntrace.py): with a program hogging a core, the snapshot names it and says another program took
the CPU; each cause in its turn (audio starting, a preset loading, a slowed or hot CPU, a preset too big, network
traffic, nothing clear); 40 kept; the report lines. Run: python3 scripts/log-test/test_xrun.py"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso"))
import xruntrace  # noqa: E402

fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


hog = subprocess.Popen([sys.executable, "-c", "import sys\nsys.argv[0]='hog'\nwhile True: pass"])
try:
    tr = xruntrace.Trace()
    time.sleep(0.3)
    tr.sample()
    time.sleep(1.5)
    ev = tr.snapshot(since_start=600, since_load=300, preset="Orange Crunch", mhz=1512, max_mhz=1512, temp=50, cpu=40)
finally:
    hog.kill(); hog.wait()
names = [n for _, n in ev["top"]]
check("a program hogging a core is among the busiest", any(n.startswith("python") for n in names), str(ev["top"]))
check("... and named as the cause", ev["cause"].startswith("another program took the CPU (python"), ev["cause"])
check("interrupts and network read", isinstance(ev["irqs"], list) and ev["net_kbs"] is not None)

base = dict(since_start=600, since_load=300, mhz=1512, max_mhz=1512, temp=50, cpu=40, top=[(5, "mod-host")], net_kbs=1)
for what, change, want in (
        ("audio starting", {"since_start": 8}, "while the audio was starting"),
        ("a preset loading", {"since_load": 2}, "while a preset was loading"),
        ("a slowed CPU", {"mhz": 480}, "the CPU was slowed down (480 of 1512 MHz)"),
        ("a hot CPU", {"temp": 85}, "the CPU was hot (85 C)"),
        ("the audio's own programs never blamed", {"top": [(95, "mod-host"), (30, "jackd")]}, "no clear cause"),
        ("a preset too big", {"cpu": 96}, "the preset needs more CPU than there is (96%)"),
        ("network traffic", {"net_kbs": 2400}, "heavy Wi-Fi or Bluetooth traffic (2400 KB/s)"),
        ("a late band", {"late": "pso-jam"}, "the band was late (pso-jam)"),
        ("a late band while something else ran",
         {"late": "pso-jam", "top": [(40, "dbus-daemon")]},
         "the band was late (pso-jam) while another program took the CPU (dbus-daemon, 40%)"),
        ("a late program we don't know", {"late": "someclient"}, "someclient was late (someclient)"),
        ("nothing clear", {}, "no clear cause")):
    ev2 = dict(base, **change)
    check("cause: " + what, xruntrace.cause(ev2) == want, xruntrace.cause(ev2))

# JACK's own lines, as the pedal logged them
check("the late program read from JACK's line",
      xruntrace.late_client("JackEngine::XRun: client = pso-jam was not finished, state = Running") == "pso-jam")
check("... also from 'finished after'", xruntrace.late_client("JackEngine::XRun: client pso-jam finished after current callback") == "pso-jam")
check("... and none from the other lines", xruntrace.late_client("JackAudioDriver::ProcessGraphAsyncMaster: Process error") is None)
ev3 = dict(base, cause="no clear cause", late=None)
xruntrace.note_late(ev3, "pso-looper")
check("a later line of the same dropout names who was late", ev3["cause"] == "the looper was late (pso-looper)", ev3["cause"])
xruntrace.note_late(ev3, "mod-host")
check("... and the first name stays", ev3["late"] == "pso-looper")
xruntrace.note_late(None, "pso-jam")

for i in range(50):
    tr.snapshot(since_start=600)
check("the last 40 kept", len(tr.events) == 40)
tr.events[-1] = ev
lines = xruntrace.text(tr.events[-2:]).splitlines()
check("report lines", len(lines) == 2 and "Orange Crunch" in lines[1] and "python" in lines[1], lines[1][:120])
print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
