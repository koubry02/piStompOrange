#!/usr/bin/env python3
"""leds.py against a fake /sys/class/leds: patterns for each pedal state, sysfs writes, dropout flash.
   python3 scripts/led-test/test_leds.py
"""
import os
import sys
import tempfile
import time

root = tempfile.mkdtemp()
os.environ["PSO_LED_DIR"] = root
for name in ("green:power", "red:status", "mmc0::"):
    os.makedirs(os.path.join(root, name))
    for f, v in (("trigger", "none"), ("brightness", "0")):
        open(os.path.join(root, name, f), "w").write(v)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../userpatches/overlay/rootfs/usr/lib/pso"))
import leds  # noqa: E402

fails = 0


def check(what, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += 0 if ok else 1


def read(name, f):
    try:
        return open(os.path.join(root, name, f)).read()
    except OSError:
        return None


P = leds.pattern
# booting, ready, connected, pairing, problem
check("booting: green off, red heartbeat", P(True, False, False, False, False) == (leds.OFF, leds.HEARTBEAT))
check("booting but already ready: no heartbeat", P(True, True, False, False, False) == (leds.SLOW, leds.OFF))
check("ready, no app: green slow blink", P(False, True, False, False, False) == (leds.SLOW, leds.OFF))
check("app connected: green steady", P(False, True, True, False, False) == (leds.ON, leds.OFF))
check("pairing window: green fast blink", P(False, True, True, True, False) == (leds.FAST, leds.OFF))
check("problem: red fast blink", P(False, True, True, False, True)[1] == leds.FAST)
check("nothing up after boot: green off, red blink", P(False, False, False, False, True) == (leds.OFF, leds.FAST))

L = leds.Leds()
check("finds green:power and red:status", L.paths["green"].endswith("green:power") and L.paths["red"].endswith("red:status"))
L.show(leds.SLOW, leds.OFF)
check("slow blink writes timer 1000/1000", read("green:power", "trigger") == "timer"
      and read("green:power", "delay_on") == "1000" and read("green:power", "delay_off") == "1000")
check("red off", read("red:status", "trigger") == "none" and read("red:status", "brightness") == "0")
L.show(leds.ON, leds.OFF)
check("steady green", read("green:power", "trigger") == "none" and read("green:power", "brightness") == "1")
open(os.path.join(root, "green:power", "brightness"), "w").write("x")
L.show(leds.ON, leds.OFF)
check("no rewrite when nothing changed", read("green:power", "brightness") == "x")

L.flash()
check("dropout: red on", read("red:status", "brightness") == "1")
L.show(leds.ON, leds.OFF)
check("loop doesn't cut the flash short", read("red:status", "brightness") == "1")
time.sleep(0.3)
check("flash ends by itself", read("red:status", "brightness") == "0")
L.show(leds.ON, leds.FAST)
L.flash()
check("no flash over a problem blink", read("red:status", "trigger") == "timer")

os.environ["PSO_LED_DIR"] = os.path.join(root, "none")
leds.LED_DIR = os.environ["PSO_LED_DIR"]
M = leds.Leds()
M.show(leds.ON, leds.FAST)
M.flash()
check("no LEDs on the board: nothing breaks", M.paths == {"green": None, "red": None})

print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
