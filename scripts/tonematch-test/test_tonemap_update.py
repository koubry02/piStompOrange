#!/usr/bin/env python3
"""pso-tonemap off the pedal: a local server stands in for the "tonemap" release.
   python3 scripts/tonematch-test/test_tonemap_update.py"""
import gzip
import http.server
import os
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/local/sbin/pso-tonemap")
sys.path.insert(0, os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso"))
fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


root = tempfile.mkdtemp()
pub, lib, store = (os.path.join(root, d) for d in ("pub", "lib", "store"))
for d in (pub, lib):
    os.makedirs(d)
MAP = "# tone map\n" + "".join("%d 0.1 0.2 0.3\n" % i for i in range(5000))


def ver_of(text):
    import hashlib
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def publish(key, text=MAP, broken=False, version=True, wrong_version=False):
    open(os.path.join(pub, "tonemap.key"), "w").write(key + "\n")
    data = gzip.compress(text.encode())
    open(os.path.join(pub, "tonemap.txt.gz"), "wb").write(data[:len(data) // 2] if broken else data)
    vp = os.path.join(pub, "tonemap.version")
    if version:
        open(vp, "w").write(("0" * 16 if wrong_version else ver_of(text)) + "\n")
    elif os.path.exists(vp):
        os.remove(vp)


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=pub, **k)

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % srv.server_address[1]


def run(base=base, cmd="get"):
    env = dict(os.environ, PSO_TONEMATCH_LIB=lib, PSO_TONEMAP_DIR=store, PSO_TONEMAP_BASE=base)
    return subprocess.run([sys.executable, TOOL, cmd], env=env, capture_output=True, text=True, timeout=60)


def status():
    import json
    return json.loads(run(cmd="check").stdout)


open(os.path.join(lib, "tonemap.txt"), "w").write("# small\n1 0 0 0\n")
open(os.path.join(lib, "tonemap.code"), "w").write("abc123\n")
check("nothing downloads without being asked (no command: usage only)",
      subprocess.run([sys.executable, TOOL], capture_output=True, text=True).returncode == 2)
publish("other")
st = status()
check("check: the built-in map, nothing newer for this code", st["using"] == "built-in" and st["points"] == 1 and not st["newer"], st)
r = run()
check("a map for other tone code is left alone", r.returncode == 0 and not os.path.exists(os.path.join(store, "tonemap.txt")), r.stdout)
publish("abc123", broken=True)
r = run()
check("a broken download changes nothing", r.returncode == 1 and not os.path.exists(os.path.join(store, "tonemap.txt")), r.stdout)
publish("abc123", text="# tiny\n1 0 0 0\n")
r = run()
check("a map that is too small changes nothing", r.returncode == 1 and not os.path.exists(os.path.join(store, "tonemap.txt")), r.stdout)
publish("abc123")
st = status()
check("check: a newer map is published for this code, and checking fetched nothing", st["newer"] and
      not os.path.exists(os.path.join(store, "tonemap.txt")), st)
r = run()
st = status()
check("check after get: the newer map is in use, nothing more to get", st["using"] == "newer" and st["points"] == 5000 and not st["newer"], st)
got = open(os.path.join(store, "tonemap.txt")).read() if os.path.exists(os.path.join(store, "tonemap.txt")) else ""
check("the map for this tone code is fetched", r.returncode == 0 and got == MAP and "5000 points" in r.stdout, r.stdout)
os.remove(os.path.join(pub, "tonemap.txt.gz"))
r = run()
check("once fetched, it isn't fetched again (the same version)", r.returncode == 0 and r.stdout == "", r.stdout)
# a better map for the same tone code (more points): a new version, taken from the app without a software update
MAP2 = MAP + "".join("%d 0.4 0.5 0.6\n" % i for i in range(1000))
publish("abc123", text=MAP2, wrong_version=True)
r = run()
check("a download that doesn't match its version changes nothing", r.returncode == 1 and
      open(os.path.join(store, "tonemap.txt")).read() == MAP, r.stdout)
publish("abc123", text=MAP2)
st = status()
check("check: a newer version for the same tone code", st["newer"] and st["version"] == ver_of(MAP), st)
r = run()
st = status()
check("get: the new version is in use", r.returncode == 0 and st["points"] == 6000 and not st["newer"] and st["version"] == ver_of(MAP2), st)
publish("abc123", text=MAP, version=False)
st = status()
check("a release from before versions: a map already fetched for this code is kept", not st["newer"] and st["points"] == 6000, st)
r = run("http://127.0.0.1:9")
check("no internet: quiet, nothing changes", r.returncode == 0 and open(os.path.join(store, "tonemap.txt")).read() == MAP2)

# Tone match builds with it, and only with a map for its own code
import tonematch_ctl as T  # noqa: E402
T.TONEMAP = os.path.join(lib, "tonemap.txt")
T.TONEMAP_STORES = (store,)
check("Tone match builds with the fetched map", T.current_tonemap(T.TONEMAP) == os.path.join(store, "tonemap.txt"))
open(os.path.join(lib, "tonemap.code"), "w").write("newcode\n")
check("after a software update to other tone code, the built-in map again", T.current_tonemap(T.TONEMAP) == T.TONEMAP)
check("a map named by the caller is kept", T.current_tonemap("/x/map.txt") == "/x/map.txt")
open(os.path.join(lib, "tonemap.key"), "w").write("newcode\n")
open(os.path.join(lib, "tonemap.version"), "w").write(ver_of(MAP) + "\n")
publish("newcode", text=MAP)
r = run()
check("the image's own map is the published version: nothing to fetch", r.returncode == 0 and r.stdout == "", r.stdout)
publish("newcode", text=MAP2)
st = status()
check("... and a newer version of it is offered", st["using"] == "built-in" and st["newer"], st)
srv.shutdown()
print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
