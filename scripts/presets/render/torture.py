"""Puts every picked effect (usr/lib/pso/picks.json) through what breaks plugins on the pedal, with the pedal's own
arm64 binaries under qemu: a loud first block (a preset loaded while you play), a heap full of garbage (mod-host
after some preset changes: shows reads of memory the plugin never set), and a second copy in the same process
(after a preset change). A plugin fails on NaN, on garbage levels, or on silence where it played before.
Usage: python3 torture.py <work dir from setup.sh> <out dir>      (ONLY=substring tests just matching URIs)"""
import glob
import json
import os
import subprocess
import sys
import numpy as np
import rdflib

RT, OUT = sys.argv[1], sys.argv[2]
REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.."))
FS = 48000
os.makedirs(OUT, exist_ok=True)
LV2NS = rdflib.Namespace("http://lv2plug.in/ns/lv2core#")
picks = [p["uri"] for p in json.load(open(REPO + "/userpatches/overlay/rootfs/usr/lib/pso/picks.json"))["picks"]]
only = os.environ.get("ONLY")
if only:
    picks = [u for u in picks if only in u]

# which bundle declares each pick (from the bundle's manifest, as lilv sees it), and extract them
listing = subprocess.run(["tar", "-tzf", os.path.join(RT, "dl/lv2plugins.tar.gz")], capture_output=True, text=True).stdout
manifests = [l for l in listing.splitlines() if l.count("/") == 2 and l.endswith("/manifest.ttl")]
have = set(os.listdir(os.path.join(RT, ".lv2")))
need = [m for m in manifests if m.split("/")[1] not in have]
if need:
    subprocess.run(["tar", "-xzf", os.path.join(RT, "dl/lv2plugins.tar.gz"), "-C", RT] + need, check=True)
where = {}
for man in glob.glob(os.path.join(RT, ".lv2/*/manifest.ttl")):
    txt = "\n".join(l for l in open(man, errors="replace").read().splitlines() if not l.lstrip().startswith("#"))
    for u in picks:
        if "<%s>" % u in txt:
            where.setdefault(u, os.path.basename(os.path.dirname(man)))
bundles = sorted(set(where.values()) - have)
if bundles:
    subprocess.run(["tar", "-xzf", os.path.join(RT, "dl/lv2plugins.tar.gz"), "-C", RT] + [".lv2/" + b for b in bundles],
                   check=True)


def describe(uri, bundle):
    """ports and binary from the bundle's TTL files"""
    g = rdflib.Graph()
    for t in glob.glob(os.path.join(RT, ".lv2", bundle, "*.ttl")):
        try:
            g.parse(t, format="turtle", publicID="file://" + os.path.abspath(t))
        except Exception:  # noqa: BLE001
            pass
    s = rdflib.URIRef(uri)
    binary = g.value(s, LV2NS.binary)
    ports = []
    for port in g.objects(s, LV2NS.port):
        types = {str(x).split("#")[-1] for x in g.objects(port, rdflib.RDF.type)}
        v = lambda p: g.value(port, p)
        idx = v(LV2NS["index"])
        if idx is None:
            continue
        d = v(LV2NS.default)
        ports.append({"index": int(idx), "symbol": str(v(LV2NS.symbol)), "types": types,
                      "default": float(d.toPython()) if d is not None else (float(v(LV2NS.minimum).toPython()) if v(LV2NS.minimum) is not None else 0.0)})
    return (str(binary).replace("file://", "") if binary else None), sorted(ports, key=lambda p: p["index"])


def plan(uri, bundle, binary, ports):
    L = ["P\tfx\t%s\t%s\t%s" % (os.path.join(RT, ".lv2", bundle), binary, uri)]
    ai, ao = [], []
    for p in ports:
        t = p["types"]
        if "AudioPort" in t:
            k = "ai" if "InputPort" in t else "ao"
            (ai if k == "ai" else ao).append(p["index"])
        elif "ControlPort" in t:
            k = "ci" if "InputPort" in t else "co"
        elif "AtomPort" in t:
            k = "atomi" if "InputPort" in t else "atomo"
        elif "CVPort" in t:
            continue
        else:
            continue
        L.append("T\tfx\t%d\t%s" % (p["index"], k))
        if k == "ci":
            L.append("V\tfx\t%d\t%s" % (p["index"], p["default"]))
    if not ai or not ao:
        return None
    for i in ai[:2]:
        L.append("C\tcapture_1\t0\tfx\t%d" % i)
    for j, o in enumerate(ao[:2]):
        L.append("C\tfx\t%d\tplayback\t%d" % (o, j))
    if len(ao) == 1:
        L.append("C\tfx\t%d\tplayback\t1" % ao[0])
    return "\n".join(L) + "\n"


raw = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(RT, "uf/Audio Recordings/Metal Guitar DI.wav"),
                      "-f", "f32le", "-ac", "1", "-"], capture_output=True, check=True).stdout
x = np.frombuffer(raw, np.float32)[2 * FS:4 * FS].copy()       # starts mid-riff: loud from the first sample
x.tofile(os.path.join(OUT, "in.f32"))
host = [os.path.join(RT, "tools/host")]


def run(planfile, times=1, dirty=False):
    env = dict(os.environ, **({"PSO_DIRTY": "1"} if dirty else {}))
    r = subprocess.run(["qemu-aarch64-static", "-L", os.path.join(RT, "sysroot")] + host +
                       [os.path.join(OUT, "in.f32"), os.path.join(OUT, "out.f32")] + [planfile] * times,
                       capture_output=True, text=True, env=env, timeout=600)
    if r.returncode:
        return None, r.stderr.strip().splitlines()[-1:] if r.stderr else ["exit %d" % r.returncode]
    y = np.fromfile(os.path.join(OUT, "out.f32"), np.float32).reshape(-1, 2)
    n = len(x)
    out = []
    for k in range(times):
        part = y[k * n:(k + 1) * n].astype(np.float64)
        nan = int((~np.isfinite(part)).sum())
        p = np.nan_to_num(part)
        out.append({"nan": nan, "peak": round(20 * np.log10(np.abs(p).max() + 1e-12), 1),
                    "rms": round(20 * np.log10(np.sqrt(np.mean(p ** 2)) + 1e-12), 1)})
    return out, None


report = []
for uri in picks:
    b = where.get(uri)
    row = {"uri": uri, "bundle": b}
    if not b:
        row["result"] = "not in the plugin bundle"
        report.append(row); print(json.dumps(row)); continue
    binary, ports = describe(uri, b)
    pl = plan(uri, b, binary, ports) if binary else None
    if not pl:
        row["result"] = "no audio in and out (skipped)"
        report.append(row); print(json.dumps(row)); continue
    pf = os.path.join(OUT, "p.txt")
    open(pf, "w").write(pl)
    fresh, e1 = run(pf)
    dirty, e2 = run(pf, dirty=True)
    twice, e3 = run(pf, times=2)
    row.update({"fresh": fresh, "dirty": dirty, "twice": twice, "errors": [e for e in (e1, e2, e3) if e]})
    problems = []
    if e1 or e2 or e3:
        problems.append("crashed")
    for name, res in (("fresh", fresh), ("dirty heap", dirty), ("second copy", (twice or [None, None])[1:])):
        for r in (res or []):
            if r is None:
                continue
            if r["nan"]:
                problems.append("NaN (%s)" % name)
            if r["peak"] > 40:
                problems.append("garbage level %.0f dB (%s)" % (r["peak"], name))
            if fresh and fresh[0]["rms"] > -100 and r["rms"] < -150:
                problems.append("silent (%s)" % name)
    row["result"] = "; ".join(sorted(set(problems))) or "ok"
    report.append(row)
    print(json.dumps({"uri": uri, "result": row["result"]}), flush=True)
json.dump(report, open(os.path.join(OUT, "torture.json"), "w"), indent=1)
bad = [r for r in report if r["result"] not in ("ok",) and not r["result"].startswith(("no audio", "not in"))]
print("%d effects, %d with problems:" % (len(report), len(bad)))
for r in bad:
    print("  %s: %s" % (r["uri"], r["result"]))
