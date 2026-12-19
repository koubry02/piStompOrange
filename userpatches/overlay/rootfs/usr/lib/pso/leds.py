"""The board's two LEDs show what the pedal is doing.

Green (power LED)                    Red (status LED)
  off          booting                 heartbeat  booting (kernel default)
  slow blink   ready, waiting for app  off        all fine
  steady       app connected           fast blink problem: no audio interface, no Wi-Fi, no Bluetooth
  fast blink   Pairing open            one flash  an audio dropout

PSO_LEDS=off in /etc/pso/pso.conf keeps both dark (stage).

On the Orange Pi Zero 3 the device tree's names don't match the board: the LED you see green is
"red:status" (the one with the kernel heartbeat), and it lights when that line is low. Seen on a board:
the green LED stays lit and goes dark twice per heartbeat. BOARD below maps our colours to sysfs names
and polarity; the red LED is taken to be "green:power", wired the same way (not yet seen lit).
PSO_LED_MAP=dt uses the device tree's names as they are.
"""
import os
import threading
import time

LED_DIR = os.environ.get("PSO_LED_DIR", "/sys/class/leds")

# (trigger, brightness, delay_on, delay_off)
OFF = ("none", 0, None, None)
ON = ("none", 1, None, None)
HEARTBEAT = ("heartbeat", None, None, None)
SLOW = ("timer", None, 1000, 1000)
FAST = ("timer", None, 120, 120)


def pattern(booting, ready, connected, pairing, problem):
    """(green, red) for the pedal's state."""
    if booting and not ready:
        return OFF, HEARTBEAT
    green = FAST if pairing else ON if connected else SLOW if ready else OFF
    return green, FAST if problem else OFF


# our colour -> (sysfs name prefix, lit when the line is low)
BOARD = {"green": ("red", True), "red": ("green", True)}
DT = {"green": ("green", False), "red": ("red", False)}


def led_map():
    return DT if os.environ.get("PSO_LED_MAP") == "dt" else BOARD


def find(color):
    """sysfs folder of the LED whose name starts with the colour ("green:power", "red:status")."""
    try:
        names = sorted(os.listdir(LED_DIR))
    except OSError:
        return None
    for n in names:
        if n.startswith(color + ":"):
            return os.path.join(LED_DIR, n)
    return None


def _write(path, name, value):
    try:
        with open(os.path.join(path, name), "w") as f:
            f.write(str(value))
        return True
    except OSError:
        return False


class Leds:
    def __init__(self):
        m = led_map()
        self.paths = {c: find(m[c][0]) for c in ("green", "red")}
        self.low = {c: m[c][1] for c in ("green", "red")}
        self.shown = {}
        self.flash_until = 0.0
        self.lock = threading.Lock()

    def set(self, color, pat):
        with self.lock:
            self._set(color, pat)

    def _set(self, color, pat):
        path = self.paths.get(color)
        if not path or self.shown.get(color) == pat:
            return
        trigger, brightness, on, off = pat
        low = self.low.get(color, False)
        _write(path, "trigger", trigger)
        if brightness is not None:
            _write(path, "brightness", (1 - brightness) if low else brightness)
        if on is not None:  # the timer trigger creates delay_on / delay_off
            _write(path, "delay_on", off if low else on)
            _write(path, "delay_off", on if low else off)
        if trigger == "heartbeat":
            _write(path, "invert", 1 if low else 0)
        self.shown[color] = pat

    def show(self, green, red):
        self.set("green", green)
        if time.time() >= self.flash_until or red != OFF:
            self.set("red", red)

    def flash(self):
        """One short red flash (a dropout), unless red already shows a problem."""
        if self.shown.get("red") in (FAST, HEARTBEAT):
            return
        self.flash_until = time.time() + 0.15
        self.set("red", ON)
        threading.Timer(0.15, self._unflash).start()

    def _unflash(self):
        with self.lock:
            if self.shown.get("red") == ON:
                self._set("red", OFF)
