#!/usr/bin/env python3
"""Tests the quick updater (pso-update: the pedal's own files, no restart) on a copy of a system (PSO_ROOT),
with systemctl and friends stubbed: install, settings kept, the update's own pso-update taking over (so a bug in
the old one doesn't block updates), Go back, and refusals that change nothing (damaged download, broken script,
broken new updater, unsigned or wrongly signed).
    python3 scripts/ab-test/test_quick.py        (root: files are installed root-owned)
"""
import base64
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
UPDATER = os.path.join(REPO, "userpatches/overlay/rootfs/usr/local/sbin/pso-update")
fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or not detail else "   [%s]" % str(detail)[-1200:]), flush=True)
    fails += 0 if ok else 1


class Box:
    def __init__(self):
        self.t = tempfile.mkdtemp(prefix="pso-quick-")
        self.root = self.t + "/root"
        for rel, data in {"etc/pso/version": "v0.2.5\n", "etc/pso/pso.conf": "PSO_MINE=1\n",
                          "usr/lib/pso/agent.py": "# old agent\n", "usr/lib/pso/old-only.py": "# old\n"}.items():
            self.put(self.root, rel, data)
        os.makedirs(self.root + "/usr/local/sbin", exist_ok=True)
        shutil.copy(UPDATER, self.root + "/usr/local/sbin/pso-update")
        os.makedirs(self.t + "/stub")
        for name in ("systemctl", "systemd-run", "logger"):
            p = self.t + "/stub/" + name
            open(p, "w").write("#!/bin/sh\necho %s \"$@\" >> %s/stub.log\n" % (name, self.t))
            os.chmod(p, 0o755)

    @staticmethod
    def put(root, rel, data):
        os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
        with open(os.path.join(root, rel), "w") as f:
            f.write(data)

    def pack(self, run, files, updater=None):
        d = tempfile.mkdtemp(dir=self.t)
        for rel, data in files.items():
            self.put(d + "/rootfs", rel, data)
        self.put(d + "/rootfs", "usr/local/sbin/pso-update", updater if updater is not None else open(UPDATER).read())
        os.chmod(d + "/rootfs/usr/local/sbin/pso-update", 0o755)
        open(d + "/VERSION", "w").write("%d\n" % run)
        out = self.t + "/pso-update-%d.tar.gz" % run
        with tarfile.open(out, "w:gz") as tf:
            tf.add(d + "/rootfs", "rootfs")
            tf.add(d + "/VERSION", "VERSION")
        return out, hashlib.sha256(open(out, "rb").read()).hexdigest()

    def run(self, *args):
        env = dict(os.environ, PSO_ROOT=self.root, PATH=self.t + "/stub:" + os.environ["PATH"])
        return subprocess.run(["bash", self.root + "/usr/local/sbin/pso-update"] + list(args), env=env,
                              capture_output=True, text=True, timeout=120)

    def read(self, rel):
        try:
            return open(os.path.join(self.root, rel)).read()
        except OSError:
            return None

    def close(self):
        shutil.rmtree(self.t, ignore_errors=True)


def main():
    b = Box()
    try:
        marker = b.t + "/handed-over"
        new_updater = open(UPDATER).read().replace(
            'apply() {', 'apply() {\n\t[[ -n ${PSO_UPDATE_HANDED_OVER:-} ]] && touch "%s"' % marker, 1)
        tar, sha = b.pack(6, {"usr/lib/pso/agent.py": "# new agent\n", "usr/lib/pso/added.py": "# added\n",
                              "etc/pso/pso.conf": "PSO_FACTORY=1\n"}, updater=new_updater)
        r = b.run("apply", tar, sha)
        check("a quick update installs", r.returncode == 0 and b.read("usr/lib/pso/agent.py") == "# new agent\n"
              and b.read("usr/lib/pso/added.py") == "# added\n", r.stdout + r.stderr)
        check("the update's own pso-update took over", os.path.exists(marker), r.stderr)
        check("the pedal's settings are never replaced", b.read("etc/pso/pso.conf") == "PSO_MINE=1\n")
        check("the version follows (v0.2.6), the change is on trial", b.read("etc/pso/version").strip() == "v0.2.6"
              and '"state": "trial"' in b.read("var/lib/pso/update/state"), b.read("var/lib/pso/update/state"))
        r = b.run("rollback")
        check("Go back restores the files and the version, removes what it added", r.returncode == 0
              and b.read("usr/lib/pso/agent.py") == "# old agent\n" and b.read("usr/lib/pso/added.py") is None
              and b.read("etc/pso/version").strip() == "v0.2.5", r.stdout + r.stderr)

        before = b.read("usr/lib/pso/agent.py")
        r = b.run("apply", tar, "0" * 64)
        check("a damaged download changes nothing", r.returncode != 0 and "damaged" in r.stderr and b.read("usr/lib/pso/agent.py") == before, r.stderr)
        tar2, sha2 = b.pack(7, {"usr/lib/pso/agent.py": "# seven\n", "usr/local/sbin/pso-broken": "#!/bin/bash\nif then fi (\n"})
        r = b.run("apply", tar2, sha2)
        check("a broken script in the update changes nothing", r.returncode != 0 and "broken" in r.stderr and b.read("usr/lib/pso/agent.py") == before, r.stderr)
        tar3, sha3 = b.pack(8, {"usr/lib/pso/agent.py": "# eight\n", "usr/lib/pso/bad.py": "def (:\n"})
        r = b.run("apply", tar3, sha3)
        check("a broken Python file (also one without .py) changes nothing", r.returncode != 0 and b.read("usr/lib/pso/agent.py") == before, r.stderr)
        tar4, sha4 = b.pack(9, {"usr/lib/pso/agent.py": "# nine\n"}, updater="#!/bin/bash\nif then (\n")
        r = b.run("apply", tar4, sha4)
        check("a broken new updater isn't handed over to, and the update is refused", r.returncode != 0
              and b.read("usr/lib/pso/agent.py") == before, r.stderr)

        # signed updates
        subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", b.t + "/key.pem"], check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", b.t + "/key.pem", "-pubout", "-out", b.root + "/etc/pso/update-key.pem"], check=True, capture_output=True)
        tar5, sha5 = b.pack(10, {"usr/lib/pso/agent.py": "# ten\n"})
        r = b.run("apply", tar5, sha5)
        check("with a key in the image, an unsigned update is refused", r.returncode != 0 and "isn't signed" in r.stderr, r.stderr)
        subprocess.run(["openssl", "pkeyutl", "-sign", "-inkey", b.t + "/key.pem", "-rawin", "-in", tar5, "-out", b.t + "/sig"], check=True)
        sig = base64.b64encode(open(b.t + "/sig", "rb").read()).decode()
        r = b.run("apply", tar5, sha5, sig)
        check("a signed one goes in", r.returncode == 0 and b.read("usr/lib/pso/agent.py") == "# ten\n", r.stderr)
        subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", b.t + "/other.pem"], check=True, capture_output=True)
        tar6, sha6 = b.pack(11, {"usr/lib/pso/agent.py": "# eleven\n"})
        subprocess.run(["openssl", "pkeyutl", "-sign", "-inkey", b.t + "/other.pem", "-rawin", "-in", tar6, "-out", b.t + "/sig"], check=True)
        r = b.run("apply", tar6, sha6, base64.b64encode(open(b.t + "/sig", "rb").read()).decode())
        check("one signed by another key is refused", r.returncode != 0 and b.read("usr/lib/pso/agent.py") == "# ten\n", r.stderr)
    finally:
        b.close()
    print("ALL GOOD" if not fails else "%d FAILED" % fails)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
