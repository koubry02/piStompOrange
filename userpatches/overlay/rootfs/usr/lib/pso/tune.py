#!/usr/bin/env python3
"""Self-tuning audio buffer for piStompOrange.

The buffer only ever changes when audio is (re)started: at boot, or when the user taps
"Apply" in the app. It never changes mid-song.

Ladder of (period, nperiods) settings, lowest latency first. The guard in pso-agent
watches JACK for dropouts:
  * dropouts at rung r  -> next start uses r+1, and r is never tried again (floor = r+1)
  * 2 hours clean at r  -> next start tries r-1, if that is not below the floor
So it settles on the lowest latency that has stayed clean on this board.

Usage: tune.py boot     -> apply any pending change, print "PERIOD NPERIODS"
       tune.py show     -> print state JSON
       tune.py reset    -> forget everything learned
"""
import json
import os
import re
import shlex
import sys
import time

LADDER = [(64, 3), (128, 2), (128, 3), (256, 2), (256, 3)]
STATE = "/var/lib/pso/tune.json"
CONF = "/etc/pso/pso.conf"
PROMOTE_AFTER_S = 2 * 3600


def read_conf(path=CONF):
    """pso.conf is a shell file; values are read the way bash reads them (quotes, # comments)."""
    conf = {}
    try:
        with open(path) as f:
            for line in f:
                try:
                    words = shlex.split(line, comments=True)
                except ValueError:
                    continue
                if words and "=" in words[0] and re.fullmatch(r"[A-Z_][A-Z0-9_]*", words[0].split("=", 1)[0]):
                    k, v = words[0].split("=", 1)
                    conf[k] = v
    except OSError:
        pass
    return conf


def variant():
    try:
        return open("/etc/pso/variant").read().strip()
    except OSError:
        return "stable"


def default_rung():
    return 1 if variant() == "rt" else 2


def load():
    st = {"rung": default_rung(), "pending": None, "floor": 0, "clean_s": 0.0,
          "fails": [], "promoted_from": None, "updated": 0}
    try:
        with open(STATE) as f:
            st.update(json.load(f))
    except (OSError, ValueError):
        pass
    st["rung"] = max(0, min(len(LADDER) - 1, int(st["rung"])))
    return st


def save(st):
    st["updated"] = int(time.time())
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, STATE)


def fixed_buffer(conf):
    """PSO_BUFFER=128x2 style override, or None for auto."""
    v = conf.get("PSO_BUFFER", "auto").lower()
    if "x" in v:
        try:
            p, n = v.split("x", 1)
            return int(p), int(n)
        except ValueError:
            return None
    return None


def latency_ms(period, nperiods, rate=48000):
    # Round trip ~ capture + playback buffering plus the USB/converter overhead (~2.5 ms).
    return round((period * nperiods + period) / rate * 1000 + 2.5, 1)


def on_dropouts(st):
    """Called by the guard when the current rung keeps dropping out."""
    r = st["rung"]
    st["fails"] = (st.get("fails") or [])[-9:] + [{"rung": r, "t": int(time.time())}]
    st["floor"] = max(st.get("floor", 0), r + 1)
    if st["floor"] > len(LADDER) - 1:
        st["floor"] = len(LADDER) - 1
    st["pending"] = min(r + 1, len(LADDER) - 1) if r < len(LADDER) - 1 else None
    st["clean_s"] = 0.0
    return st


def on_clean(st, seconds):
    st["clean_s"] = float(st.get("clean_s", 0.0)) + seconds
    r = st["rung"]
    if st["pending"] is None and st["clean_s"] >= PROMOTE_AFTER_S and r - 1 >= st.get("floor", 0):
        st["pending"] = r - 1
    return st


def boot():
    conf = read_conf()
    st = load()
    fixed = fixed_buffer(conf)
    if fixed:
        return fixed
    if st.get("pending") is not None:
        st["rung"] = int(st["pending"])
        st["pending"] = None
        st["clean_s"] = 0.0
    save(st)
    return LADDER[st["rung"]]


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
    if cmd == "boot":
        p, n = boot()
        print(p, n)
    elif cmd == "reset":
        try:
            os.remove(STATE)
        except OSError:
            pass
        print("reset")
    else:
        st = load()
        p, n = LADDER[st["rung"]]
        st["period"], st["nperiods"], st["latency_ms"] = p, n, latency_ms(p, n)
        print(json.dumps(st, indent=1))


if __name__ == "__main__":
    main()
