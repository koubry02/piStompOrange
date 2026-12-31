"""What was going on at each dropout (a JACK xrun), so a report says why and not only how many.

The agent samples the system every two seconds (sample()): CPU time of every program, interrupt counts, network
bytes. At a dropout, snapshot() compares now with the last sample: the programs that took the most CPU since, the
interrupts that fired most, Wi-Fi and Bluetooth traffic, the CPU speed and temperature, and how long after the audio
start or a preset load it came. cause() turns that into one plain line. The last 40 are kept (the log report and
/api/diag show them). Reads only /proc and /sys: no extra programs, nothing on the audio thread.
"""
import os
import re
import time

KEEP = 40
AUDIO = re.compile(r"^(jackd|mod-host|pso-jam|pso-looper|pso-click|pso-tuner|pso-meter|bluealsa.*|jack.*)$")


def _read(p):
    try:
        with open(p) as f:
            return f.read()
    except OSError:
        return ""


class Trace:
    def __init__(self, proc="/proc", sys_="/sys"):
        self.proc, self.sys = proc, sys_
        self.prev = None
        self.events = []
        self.hz = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100

    def _procs(self):
        out = {}
        for pid in os.listdir(self.proc):
            if not pid.isdigit():
                continue
            s = _read(os.path.join(self.proc, pid, "stat"))
            if not s:
                continue
            try:
                name = s[s.index("(") + 1:s.rindex(")")]
                f = s[s.rindex(")") + 2:].split()
                out[int(pid)] = (name, int(f[11]) + int(f[12]))     # utime + stime, in ticks
            except (ValueError, IndexError):
                continue
        return out

    def _irqs(self):
        out = {}
        for line in _read(os.path.join(self.proc, "interrupts")).splitlines()[1:]:
            w = line.split()
            if not w or not w[0].endswith(":"):
                continue
            nums = []
            for x in w[1:]:
                if x.isdigit():
                    nums.append(int(x))
                else:
                    break
            label = " ".join(w[1 + len(nums):])[-40:] or w[0][:-1]
            out[w[0][:-1]] = (label, sum(nums))
        return out

    def _net(self):
        out = {}
        for line in _read(os.path.join(self.proc, "net/dev")).splitlines()[2:]:
            if ":" in line:
                name, rest = line.split(":", 1)
                w = rest.split()
                if len(w) >= 9:
                    out[name.strip()] = int(w[0]) + int(w[8])
        return out

    def sample(self, now=None):
        self.prev = (now or time.time(), self._procs(), self._irqs(), self._net())

    def snapshot(self, now=None, since_start=None, since_load=None, preset="", mhz=None, max_mhz=None, temp=None, cpu=None,
                 late=None):
        now = now or time.time()
        ev = {"at": round(now, 1), "since_start": since_start, "since_load": since_load, "preset": preset, "late": late,
              "mhz": mhz, "max_mhz": max_mhz, "temp": temp, "cpu": cpu, "top": [], "irqs": [], "net_kbs": None}
        if self.prev:
            t0, procs0, irqs0, net0 = self.prev
            dt = max(0.2, now - t0)
            procs = self._procs()
            use = []
            for pid, (name, ticks) in procs.items():
                if pid in procs0 and procs0[pid][0] == name:
                    pct = 100.0 * (ticks - procs0[pid][1]) / self.hz / dt
                    if pct >= 3:
                        use.append((round(pct), name))
            ev["top"] = sorted(use, reverse=True)[:5]
            irqs = self._irqs()
            fired = [(round((n - irqs0[k][1]) / dt), lab) for k, (lab, n) in irqs.items() if k in irqs0 and n > irqs0[k][1]]
            ev["irqs"] = sorted(fired, reverse=True)[:4]
            net = self._net()
            ev["net_kbs"] = round(sum(b - net0.get(k, b) for k, b in net.items() if k != "lo") / dt / 1024, 1)
        ev["cause"] = cause(ev)
        self.events = (self.events + [ev])[-KEEP:]
        return ev


# JACK names the program that was still working when the block was due
LATE_RE = re.compile(r"client = (\S+) was not finished|client (\S+) finished after")
LATE_NAMES = {"pso-jam": "the band", "pso-looper": "the looper", "mod-host": "the effects", "pso-btsink": "Bluetooth audio",
              "pso-tonematch": "Tone match", "mod-ui": "the web interface"}


def late_client(line):
    """the JACK client a dropout line names as late, or None"""
    m = LATE_RE.search(line)
    return (m.group(1) or m.group(2)) if m else None


def note_late(ev, name):
    """a later line of the same dropout named the late program"""
    if ev is not None and name and not ev.get("late"):
        ev["late"] = name
        ev["cause"] = cause(ev)


def cause(ev):
    """the likeliest reason, in plain words"""
    if ev.get("since_start") is not None and ev["since_start"] < 20:
        return "while the audio was starting"
    if ev.get("since_load") is not None and ev["since_load"] < 5:
        return "while a preset was loading"
    if ev.get("mhz") and ev.get("max_mhz") and ev["mhz"] < 0.7 * ev["max_mhz"]:
        return "the CPU was slowed down (%s of %s MHz)" % (ev["mhz"], ev["max_mhz"])
    if ev.get("temp") and ev["temp"] >= 80:
        return "the CPU was hot (%.0f C)" % ev["temp"]
    others = [(p, n) for p, n in ev.get("top") or [] if not AUDIO.match(n)]
    late = ev.get("late")
    if late:
        who = LATE_NAMES.get(late.split(":")[0], late)
        if others and others[0][0] >= 25:
            return "%s was late (%s) while another program took the CPU (%s, %d%%)" % (who, late, others[0][1], others[0][0])
        return "%s was late (%s)" % (who, late)
    if others and others[0][0] >= 25:
        return "another program took the CPU (%s, %d%%)" % (others[0][1], others[0][0])
    if ev.get("cpu") is not None and ev["cpu"] >= 90:
        return "the preset needs more CPU than there is (%.0f%%)" % ev["cpu"]
    if ev.get("net_kbs") and ev["net_kbs"] > 500:
        return "heavy Wi-Fi or Bluetooth traffic (%.0f KB/s)" % ev["net_kbs"]
    return "no clear cause"


def text(events):
    """the events as lines for the log report"""
    out = []
    for e in events:
        out.append("%s  %s  preset %s, CPU %s%%, %s MHz, %s C; busiest: %s; interrupts: %s; network %s KB/s" % (
            time.strftime("%H:%M:%S", time.gmtime(e["at"])), e["cause"], e.get("preset") or "?", e.get("cpu"), e.get("mhz"),
            e.get("temp"), ", ".join("%s %d%%" % (n, p) for p, n in e.get("top") or []) or "-",
            ", ".join("%s %d/s" % (lab, n) for n, lab in e.get("irqs") or []) or "-", e.get("net_kbs")))
    return "\n".join(out)
