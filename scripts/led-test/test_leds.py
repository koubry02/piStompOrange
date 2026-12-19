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

# Orange Pi Zero 3: our green is sysfs "red:status", our red is "green:power", both lit when low.
G, R = "red:status", "green:power"
L = leds.Leds()
check("green is red:status, red is green:power", L.paths["green"].endswith(G) and L.paths["red"].endswith(R))
L.show(leds.SLOW, leds.OFF)
check("slow blink writes timer 1000/1000", read(G, "trigger") == "timer"
      and read(G, "delay_on") == "1000" and read(G, "delay_off") == "1000")
check("red off = line high", read(R, "trigger") == "none" and read(R, "brightness") == "1")
L.show(leds.ON, leds.OFF)
check("steady green = line low", read(G, "trigger") == "none" and read(G, "brightness") == "0")
open(os.path.join(root, G, "brightness"), "w").write("x")
L.show(leds.ON, leds.OFF)
check("no rewrite when nothing changed", read(G, "brightness") == "x")
L.show(leds.ON, leds.HEARTBEAT)
check("heartbeat inverted", read(R, "trigger") == "heartbeat" and read(R, "invert") == "1")
L.show(leds.ON, leds.OFF)

L.flash()
check("dropout: red on", read(R, "brightness") == "0")
L.show(leds.ON, leds.OFF)
check("loop doesn't cut the flash short", read(R, "brightness") == "0")
time.sleep(0.3)
check("flash ends by itself", read(R, "brightness") == "1")
L.show(leds.ON, leds.FAST)
L.flash()
check("no flash over a problem blink", read(R, "trigger") == "timer")

os.environ["PSO_LED_MAP"] = "dt"
D = leds.Leds()
D.show(leds.ON, leds.OFF)
check("PSO_LED_MAP=dt: green is green:power, lit when high", D.paths["green"].endswith("green:power")
      and read("green:power", "brightness") == "1")
del os.environ["PSO_LED_MAP"]

os.environ["PSO_LED_DIR"] = os.path.join(root, "none")
leds.LED_DIR = os.environ["PSO_LED_DIR"]
M = leds.Leds()
M.show(leds.ON, leds.FAST)
M.flash()
check("no LEDs on the board: nothing breaks", M.paths == {"green": None, "red": None})

print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
