import re, sys, os, subprocess, urllib.request
pk, out = sys.argv[1], sys.argv[2]
db = {}
cur = {}
for line in open(pk, encoding="utf-8", errors="replace"):
    if line.strip() == "":
        if "Package" in cur: db.setdefault(cur["Package"], cur)
        cur = {}; continue
    if line[0] in " \t": continue
    k, _, v = line.partition(":"); cur[k] = v.strip()
prov = {}
for n, p in db.items():
    for x in p.get("Provides", "").split(","):
        x = x.strip().split(" ")[0]
        if x: prov.setdefault(x, n)
skip = {"debconf", "perl-base", "dpkg", "install-info", "libc-bin", "gcc-14-base", "base-files", "tzdata", "sensible-utils"}
want = sys.argv[3:]
seen, order = set(), []
def add(n):
    n = n if n in db else prov.get(n)
    if not n or n in seen or n in skip: return
    seen.add(n); order.append(n)
    for alt in db[n].get("Depends", "").split(",") + db[n].get("Pre-Depends", "").split(","):
        alt = alt.strip()
        if alt: add(alt.split("|")[0].strip().split(" ")[0].split(":")[0])
for w in want: add(w)
os.makedirs(out, exist_ok=True)
for n in order:
    url = "http://deb.debian.org/debian/" + db[n]["Filename"]
    f = os.path.join(out, "..", "debs", os.path.basename(url)); os.makedirs(os.path.dirname(f), exist_ok=True)
    if not os.path.exists(f): urllib.request.urlretrieve(url, f)
    subprocess.run(["dpkg-deb", "-x", f, out], check=True)
print(len(order), " ".join(order))
