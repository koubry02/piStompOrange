#!/usr/bin/env python3
"""Tests the pedal's full system updater (pso-sysupdate) on a card image attached as a loop device, like the
pedal's card: slot A holds version 1, the update to version 2 is built with make_update.py and served by a
local HTTP server that redirects like GitHub's release downloads and can misbehave on purpose (drop the
connection, damage a byte, expire its links). Checks the download is only what's new, the new slot is exactly
the image, settings come over, the boot state and boot script end up right, a damaged or unsigned update
changes nothing, an interrupted one resumes, the updater hands over to the one the update brings, and the
start-up checks (keep, went back, guard, go back).

Needs root (loop devices, mount), mkfs.ext4, mkfs.vfat, mtools, mkimage, debugfs, openssl, sfdisk.
    sudo python3 scripts/ab-test/test_sysupdate.py
"""
import base64
import hashlib
import http.server
import json
import os
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "scripts/ab"))
import card  # noqa: E402
import make_update  # noqa: E402
from sysupdate import PATH as UPDATER, load_sysupdate  # noqa: E402

su = load_sysupdate()
BOOTDIR = os.path.join(REPO, "userpatches/overlay/rootfs/usr/lib/pso/boot")
MIB = card.MIB
fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or not detail else "   [%s]" % str(detail)[-1500:]), flush=True)
    fails += 0 if ok else 1


# ------------------------------------------------------------------ a release server
class Server:
    """Serves DIR like GitHub: /gh/NAME answers 302 to /store/NAME?t=N, which serves byte ranges."""

    def __init__(self, root):
        self.root = root
        self.sent = 0
        self.requests = 0
        self.drop = 0          # close the next N range responses half way
        self.damage = 0        # flip a byte in the next N range responses
        self.expire = 0        # answer the next N storage requests with 403 (link expired)
        self.no_ranges = False
        srv = self

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_GET(self):
                srv.requests += 1
                path = self.path.split("?")[0]
                if path.startswith("/gh/"):
                    self.send_response(302)
                    self.send_header("Location", "/store/" + path[4:] + "?t=%d" % srv.requests)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if not path.startswith("/store/"):
                    self.send_error(404)
                    return
                if srv.expire:
                    srv.expire -= 1
                    self.send_response(403)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                f = os.path.join(srv.root, path[7:])
                if not os.path.isfile(f):
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                data = open(f, "rb").read()
                rng = self.headers.get("Range")
                if rng and not srv.no_ranges:
                    a, b = rng.split("=")[1].split("-")
                    a, b = int(a), min(int(b), len(data) - 1)
                    body = data[a:b + 1]
                    self.send_response(206)
                    self.send_header("Content-Range", "bytes %d-%d/%d" % (a, b, len(data)))
                else:
                    body = data
                    self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if rng and srv.damage and len(body) > 100:
                    srv.damage -= 1
                    body = bytearray(body)
                    body[len(body) // 2] ^= 0x55
                    body = bytes(body)
                if rng and srv.drop and len(body) > 100:
                    srv.drop -= 1
                    self.wfile.write(body[:len(body) // 2])
                    self.wfile.flush()
                    self.close_connection = True
                    srv.sent += len(body) // 2
                    return
                self.wfile.write(body)
                srv.sent += len(body)

        class T(socketserver.ThreadingMixIn, http.server.HTTPServer):
            daemon_threads = True
            allow_reuse_address = True

        self.httpd = T(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    @property
    def base(self):
        return "http://127.0.0.1:%d/gh" % self.port

    def stop(self):
        self.httpd.shutdown()


# ------------------------------------------------------------------ the pedal
def sh(*cmd, **kw):
    return subprocess.run(list(cmd), check=True, capture_output=True, text=True, **kw).stdout


def tree(root, version, boot_version, extra=None, drop=None, seed=1):
    """A slot's file system: big unchanged content (the plugins and captures), our files, a kernel."""
    import random
    rnd = random.Random(seed)
    os.makedirs(root + "/etc/pso", exist_ok=True)
    os.makedirs(root + "/usr/share/content", exist_ok=True)
    os.makedirs(root + "/usr/lib/pso/boot", exist_ok=True)
    os.makedirs(root + "/boot", exist_ok=True)
    rnd0 = random.Random(1234)        # the same "plugins" in every version
    for i in range(12):
        open(root + "/usr/share/content/plugin%02d.so" % i, "wb").write(rnd0.randbytes(1 << 20))
    open(root + "/etc/pso/version", "w").write(version + "\n")
    open(root + "/etc/pso/system-version", "w").write(version + "\n")
    open(root + "/etc/pso/variant", "w").write("rt\n")
    open(root + "/boot/Image", "wb").write(b"KERNEL" + rnd.randbytes(300000))
    open(root + "/usr/lib/pso/agent.py", "w").write("# agent %s\n" % version + "x = 1\n" * 2000)
    src = open(os.path.join(BOOTDIR, "boot.cmd")).read().replace("setenv pso_boot_version 1",
                                                               "setenv pso_boot_version %d" % boot_version)
    open(root + "/boot.cmd", "w").write(src)
    card.mkimage_script(root + "/boot.cmd", root + "/usr/lib/pso/boot/boot.scr")
    os.remove(root + "/boot.cmd")
    for rel, data in (extra or {}).items():
        os.makedirs(os.path.dirname(root + "/" + rel), exist_ok=True)
        open(root + "/" + rel, "wb").write(data)
    for rel in drop or ():
        os.remove(root + "/" + rel)


class Pedal:
    def __init__(self):
        self.tmp = tempfile.mkdtemp(prefix="pso-sysup-")
        self.loop = None
        t = self.tmp
        # signing key (the image carries the public half)
        sh("openssl", "genpkey", "-algorithm", "ed25519", "-out", t + "/key.pem")
        sh("openssl", "pkey", "-in", t + "/key.pem", "-pubout", "-out", t + "/pub.pem")
        # version 1 in slot A
        tree(t + "/v1", "v0.2.1", 1, extra={"usr/lib/pso/old.py": b"old\n" * 500})
        card.ext4_image(t + "/v1.ext4", 40, t + "/v1")
        s0, s1 = t + "/stage0.scr", t + "/stage1.scr"
        card.mkimage_script(os.path.join(BOOTDIR, "stage0.cmd"), s0)
        card.mkimage_script(os.path.join(BOOTDIR, "boot.cmd"), s1)
        card.build(t + "/card.img", {"boot.scr": s0, "pso/boot.scr": s1}, [(t + "/v1.ext4", 48), (None, 48)],
                   data_mib=8, disk_id="0x50534f22")
        self.loop = sh("losetup", "-f", "--show", "-P", t + "/card.img").strip()
        self.ensure()
        # the running system's own files (what gets carried over)
        r = t + "/sysroot"
        for rel, data in {"etc/pso/version": "v0.2.1\n", "etc/pso/system-version": "v0.2.1\n", "etc/pso/variant": "rt\n",
                          "etc/pso/pso.conf": "PSO_AP_BAND=a\nPSO_MINE=1\n", "etc/pso/identity": "PSO_NAME=piStomp-ABCD\n",
                          "etc/machine-id": "0123456789abcdef0123456789abcdef\n",
                          "etc/NetworkManager/system-connections/Home.nmconnection": "[wifi]\nssid=Home\n",
                          "var/lib/bluetooth/AA:BB/info": "paired\n", "root/.ssh/authorized_keys": "ssh-ed25519 KEY\n",
                          "var/lib/pso/jam.json": "{}\n", "var/lib/pso/update/state": "{}\n",
                          "var/lib/pso/routing-staged/x.so": "x\n"}.items():
            os.makedirs(os.path.dirname(r + "/" + rel), exist_ok=True)
            open(r + "/" + rel, "w").write(data)
        os.makedirs(r + "/etc/pso", exist_ok=True)
        shutil.copy(t + "/pub.pem", r + "/etc/pso/update-key.pem")
        os.makedirs(t + "/stub", exist_ok=True)
        for name in ("systemctl", "logger"):
            p = t + "/stub/" + name
            open(p, "w").write("#!/bin/sh\necho %s \"$@\" >> %s/%s.log\n" % (name, t, name))
            os.chmod(p, 0o755)
        self.rel = t + "/rel"
        os.makedirs(self.rel)
        self.server = Server(self.rel)

    def ensure(self):
        """The partitions' device nodes (partition scanning of loop devices is unreliable in containers)."""
        for _ in range(50):
            if all(os.path.exists("%sp%d" % (self.loop, n)) for n in (1, 2, 3, 4)):
                return
            subprocess.run(["blockdev", "--rereadpt", self.loop], capture_output=True)
            subprocess.run(["partx", "-a", self.loop], capture_output=True)
            time.sleep(0.1)
        raise RuntimeError("no partitions on " + self.loop)

    def env(self, slot="A", scr="pso/boot.scr", **kw):
        e = dict(os.environ)
        e.update({"PSO_SYSROOT": self.tmp + "/sysroot", "PSO_DISK": self.loop,
                  "PSO_CMDLINE": "root=x pso.slot=%s pso.scr=%s pso.boot=1" % (slot, scr),
                  "PSO_SYSUPDATE_DIR": self.tmp + "/state", "PSO_SYSUPDATE_STATUS": self.tmp + "/status.json",
                  "PSO_REBOOT_CMD": "echo reboot >> %s/reboots" % self.tmp, "PSO_BOOT_OK_FLAG": self.tmp + "/boot-ok",
                  "PATH": self.tmp + "/stub:" + e["PATH"]})
        e.update({k: str(v) for k, v in kw.items()})
        return e

    def run(self, *args, updater=UPDATER, timeout=300, **kw):
        self.ensure()
        r = subprocess.run([sys.executable, updater] + list(args), env=self.env(**kw), capture_output=True, text=True,
                           timeout=timeout)
        return r

    def release(self, version, boot_version, name="pso-system-rt", sign=True, updater=UPDATER, **tree_kw):
        t = self.tmp
        d = t + "/" + version
        shutil.rmtree(d, ignore_errors=True)
        tree(d, version, boot_version, **tree_kw)
        img = t + "/%s.ext4" % version
        card.ext4_image(img, 40, d)
        for f in os.listdir(self.rel):
            os.remove(os.path.join(self.rel, f))
        sh(sys.executable, os.path.join(REPO, "scripts/ab/make_update.py"), img, self.rel, "--name", name,
           "--run", version.split(".")[-1], "--variant", "rt", "--version", version, "--updater", updater, "--part-size", str(3 << 20))
        if sign:
            self.sign(name + ".json")
        return img

    def sign(self, name, key=None):
        m = os.path.join(self.rel, name)
        sh("openssl", "pkeyutl", "-sign", "-inkey", key or self.tmp + "/key.pem", "-rawin", "-in", m, "-out", m + ".bin")
        open(m + ".sig", "w").write(base64.b64encode(open(m + ".bin", "rb").read()).decode())
        os.remove(m + ".bin")

    def state(self):
        return su.state_read(self.loop)

    def part(self, n):
        self.ensure()
        return "%sp%d" % (self.loop, n)

    def slot_sha(self, n, size):
        h = hashlib.sha256()
        with open(self.part(n), "rb") as f:
            f.seek(0)
            h.update(f.read(size))
        return h.hexdigest()

    def bootfile(self, name):
        """A file on the boot partition (FAT, read with mtools like the pedal does), or None."""
        out = self.tmp + "/bootfile"
        r = subprocess.run(["mcopy", "-n", "-i", self.part(1), "::" + name, out], capture_output=True,
                           env=dict(os.environ, MTOOLS_SKIP_CHECK="1"))
        if r.returncode:
            return None
        data = open(out, "rb").read()
        os.remove(out)
        return data

    def same_tree(self, n, version):
        """Every file of VERSION's tree is in slot N, byte for byte."""
        mnt = self.mounted(n)
        try:
            root = self.tmp + "/" + version
            for dirpath, _, files in os.walk(root):
                for fn in files:
                    rel = os.path.relpath(os.path.join(dirpath, fn), root)
                    if not os.path.exists(mnt + "/" + rel) or open(mnt + "/" + rel, "rb").read() != open(root + "/" + rel, "rb").read():
                        print("   differs: " + rel)
                        return False
            return True
        finally:
            self.unmount(mnt)

    def mounted(self, n, fstype="ext4"):
        mnt = tempfile.mkdtemp(dir=self.tmp)
        sh("mount", "-o", "ro", "-t", fstype, self.part(n), mnt)
        return mnt

    def unmount(self, mnt):
        subprocess.run(["umount", mnt], check=False)

    def close(self):
        self.server.stop()
        if self.loop:
            subprocess.run(["losetup", "-d", self.loop], check=False)
        shutil.rmtree(self.tmp, ignore_errors=True)


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


# ------------------------------------------------------------------ tests
def t_install_delta(p):
    img = p.release("v0.2.2", 2, extra={"usr/lib/pso/new.py": b"new\n" * 900})
    man = json.load(open(p.rel + "/pso-system-rt.json"))
    r = p.run("check", "--base", p.server.base)
    out = json.loads(r.stdout or "{}")
    check("check: version 2 is on offer and newer", out.get("version") == "v0.2.2" and out.get("newer") is True, r.stdout + r.stderr)
    p.server.sent = 0
    r = p.run("install", "--base", p.server.base, timeout=600)
    check("install works", r.returncode == 0, r.stderr)
    pack = man["pack"]["size"]
    check("only what's new is downloaded (%.0f kB of a %.0f kB pack)" % (p.server.sent / 1e3, pack / 1e3),
          p.server.sent < pack * 0.5, p.server.sent)
    check("slot B holds the new system, every file", p.same_tree(3, "v0.2.2"))
    st = p.state()
    check("B starts next, on trial with three starts", st["PSO_ORDER"] == "B A" and st["PSO_TRIAL"] == "B" and st["PSO_B_LEFT"] == "3", st)
    check("the newer boot script waits on trial (two starts)", st["PSO_SCR_TRY"] == "2", st)
    new = p.bootfile("pso/boot-new.scr")
    check("pso/boot-new.scr is the slot's version 2", su._scr_version(new) == 2 and su._scr_ok(new))
    mnt = p.mounted(3)
    try:
        carried = all(os.path.exists(mnt + "/" + f) for f in ("etc/pso/pso.conf", "etc/machine-id", "var/lib/pso/jam.json",
                      "etc/NetworkManager/system-connections/Home.nmconnection", "var/lib/bluetooth/AA:BB/info",
                      "root/.ssh/authorized_keys"))
        check("settings came over (Wi-Fi, Bluetooth, machine id, keys, pedal settings)", carried)
        check("but not the old slot's update leftovers", not os.path.exists(mnt + "/var/lib/pso/update/state")
              and not os.path.exists(mnt + "/var/lib/pso/routing-staged/x.so"))
        check("the new version's own files stay its own", open(mnt + "/etc/pso/version").read().strip() == "v0.2.2"
              and os.path.exists(mnt + "/usr/lib/pso/new.py") and not os.path.exists(mnt + "/usr/lib/pso/old.py"))
    finally:
        p.unmount(mnt)
    status = json.loads(p.run("status").stdout)
    check("status: ready, restart to finish", status.get("progress", {}).get("state") == "ready", status)
    return img


def t_keep_after_start(p):
    r = p.run("boot-ok", slot="B", scr="pso/boot-new.scr", PSO_HEALTH_CMD="true")
    st = p.state()
    check("a good trial start keeps B (three starts, no trial)", r.returncode == 0 and st["PSO_TRIAL"] == "0"
          and st["PSO_B_LEFT"] == "3" and st["PSO_ORDER"] == "B A", (st, r.stderr))
    check("the new boot script became the one, the old one kept",
          su._scr_version(p.bootfile("pso/boot.scr")) == 2 and su._scr_version(p.bootfile("pso/boot-old.scr")) == 1
          and p.bootfile("pso/boot-new.scr") is None)
    last = json.load(open(p.tmp + "/state/last.json"))
    check("the app is told it was kept", last.get("result") == "kept", last)
    status = json.loads(p.run("status", slot="B").stdout)
    check("Go back is offered (version 1 is still in slot A)", status.get("can_go_back") is True
          and status["other"]["version"] == "v0.2.1", status)


def t_unsigned_and_wrongly_signed(p):
    before = p.state()
    p.release("v0.2.3", 2, sign=False)
    r = p.run("install", "--base", p.server.base)
    check("an unsigned update is refused", r.returncode != 0 and "isn't signed" in r.stdout, r.stdout + r.stderr)
    sh("openssl", "genpkey", "-algorithm", "ed25519", "-out", p.tmp + "/other.pem")
    p.sign("pso-system-rt.json", p.tmp + "/other.pem")
    r = p.run("install", "--base", p.server.base)
    check("one signed by another key is refused", r.returncode != 0 and "piStompOrange's key" in r.stdout, r.stdout)
    check("and nothing changed", p.state() == before, (before, p.state()))


def t_damaged_download(p):
    p.release("v0.2.4", 2, extra={"usr/lib/pso/four.py": os.urandom(400000)})
    before_order = p.state()["PSO_ORDER"]
    p.server.damage = 99
    r = p.run("install", "--base", p.server.base, slot="B")
    p.server.damage = 0
    st = p.state()
    check("a damaged download is caught, nothing is started", r.returncode != 0 and ("check out" in r.stdout or "damaged" in r.stdout)
          and st["PSO_TRIAL"] == "0", r.stdout + r.stderr)
    check("the half-written slot can't be started (no starts left, after the running one)",
          st["PSO_A_LEFT"] == "0" and st["PSO_ORDER"] == "B A", (st, before_order))
    status = json.loads(p.run("status", slot="B").stdout)
    check("and Go back isn't offered into it", status.get("can_go_back") is False, status)


def t_dropped_connections_and_expired_links(p):
    p.server.drop = 3
    p.server.expire = 1
    r = p.run("install", "--base", p.server.base, slot="B", timeout=600)
    p.server.drop = p.server.expire = 0
    man = json.load(open(p.rel + "/pso-system-rt.json"))
    check("dropped connections and an expired link: it carries on and finishes", r.returncode == 0, r.stdout + r.stderr)
    check("slot A holds the new system, every file", p.same_tree(2, "v0.2.4"))


def t_resume(p):
    p.release("v0.2.5", 2, extra={"usr/share/content/new-big.bin": os.urandom(6 << 20)})
    man = json.load(open(p.rel + "/pso-system-rt.json"))
    st = p.state()
    p.run("boot-ok", slot="A", PSO_HEALTH_CMD="true")     # pretend A (0.2.4) was started and kept
    env = p.env(slot="A")
    p.ensure()
    proc = subprocess.Popen([sys.executable, UPDATER, "install", "--base", p.server.base], env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    t0 = time.time()
    while time.time() - t0 < 120:
        try:
            if json.load(open(p.tmp + "/state/progress.json")).get("chunks", 0) > 0:
                break
        except (OSError, ValueError):
            pass
        time.sleep(0.05)
    proc.kill()
    proc.wait()
    try:
        shutil.copy(p.tmp + "/state/progress.json", p.tmp + "/first-run.json")
    except OSError:
        pass
    st = p.state()
    check("cut off mid-write: the half-written slot is not started", st["PSO_ORDER"] == "A B" and st["PSO_B_LEFT"] == "0", st)
    p.server.sent = 0
    r = p.run("install", "--base", p.server.base, timeout=600)
    first = json.load(open(p.tmp + "/first-run.json")) if os.path.exists(p.tmp + "/first-run.json") else {}
    check("run again, it picks up where it was and finishes", r.returncode == 0 and p.same_tree(3, "v0.2.5"), r.stdout + r.stderr)
    check("without starting over (%s chunks were already written)" % first.get("chunks"),
          0 < first.get("chunks", 0) < man["chunks"] if "chunks" in man else first.get("chunks", 0) > 0, first)


def t_updater_hands_over(p):
    new = p.tmp + "/pso-sysupdate-new"
    src = open(UPDATER).read().replace('def install(src, man, raw_manifest, sig, reboot_after=False):',
                                       'def install(src, man, raw_manifest, sig, reboot_after=False):\n'
                                       '    open(os.path.join(STATE_DIR, "new-updater-ran"), "w").write("yes")')
    open(new, "w").write(src)
    p.run("boot-ok", slot="B", PSO_HEALTH_CMD="true")
    p.release("v0.2.6", 2, updater=new)
    r = p.run("install", "--base", p.server.base, slot="B", timeout=600)
    check("the update's own updater did the install", r.returncode == 0 and os.path.exists(p.tmp + "/state/new-updater-ran"),
          r.stdout + r.stderr)
    # a manifest naming an updater that doesn't match its checksum
    p.run("boot-ok", slot="A", PSO_HEALTH_CMD="true")
    m = json.load(open(p.rel + "/pso-system-rt.json"))
    open(p.rel + "/pso-sysupdate", "a").write("# tampered\n")
    json.dump(m, open(p.rel + "/pso-system-rt.json", "w"))
    p.sign("pso-system-rt.json")
    r = p.run("install", "--base", p.server.base, slot="A")
    check("a tampered updater is refused", r.returncode != 0 and "updater is damaged" in r.stdout, r.stdout + r.stderr)


def t_trial_fails_and_went_back(p):
    p.run("trial", "B", slot="A")
    r = p.run("boot-ok", slot="B", PSO_HEALTH_CMD="false", PSO_HEALTH_SECONDS="2")
    check("a trial start that never gets healthy restarts the pedal", r.returncode == 1 and
          os.path.exists(p.tmp + "/reboots"), r.stderr)
    check("and keeps nothing (B stays on trial, its start used)", p.state()["PSO_TRIAL"] == "B")
    # U-Boot gave up on B and started A
    r = p.run("boot-ok", slot="A", PSO_HEALTH_CMD="true")
    st = p.state()
    last = json.load(open(p.tmp + "/state/last.json"))
    check("starting the old slot after a failed trial: noticed, told, order fixed", st["PSO_TRIAL"] == "0" and
          st["PSO_ORDER"] == "A B" and last.get("result") == "went-back", (st, last))


def t_guard(p):
    p.run("trial", "B", slot="A")
    for f in ("reboots", "boot-ok"):
        try:
            os.remove(p.tmp + "/" + f)
        except OSError:
            pass
    open(p.tmp + "/watchdog", "wb").close()
    r = p.run("guard", slot="B", PSO_GUARD_SECONDS="2", PSO_WATCHDOG=p.tmp + "/watchdog")
    check("a trial start that never finishes is restarted by the guard", r.returncode == 1 and os.path.exists(p.tmp + "/reboots"))
    check("the watchdog was fed, then stopped with the magic close", open(p.tmp + "/watchdog", "rb").read().endswith(b"V"))
    os.remove(p.tmp + "/reboots")
    open(p.tmp + "/boot-ok", "w").write("B\n")
    r = p.run("guard", slot="B", PSO_GUARD_SECONDS="5", PSO_WATCHDOG=p.tmp + "/watchdog")
    check("once the start is kept the guard ends quietly", r.returncode == 0 and not os.path.exists(p.tmp + "/reboots"))
    r = p.run("guard", slot="A", PSO_GUARD_SECONDS="1")
    check("a normal start has no guard", r.returncode == 0 and not os.path.exists(p.tmp + "/reboots"))


def t_go_back(p):
    p.run("boot-ok", slot="A", PSO_HEALTH_CMD="true")
    r = p.run("go-back", slot="A")
    st = p.state()
    check("Go back: the other slot starts next, on trial", r.returncode == 0 and st["PSO_ORDER"] == "B A"
          and st["PSO_TRIAL"] == "B", (st, r.stdout + r.stderr))


def t_too_big_and_wrong_variant(p):
    p.run("boot-ok", slot="A", PSO_HEALTH_CMD="true")
    d = p.tmp + "/big"
    shutil.rmtree(d, ignore_errors=True)
    tree(d, "v0.2.9", 2)
    img = p.tmp + "/big.ext4"
    card.ext4_image(img, 60, d)
    for f in os.listdir(p.rel):
        os.remove(os.path.join(p.rel, f))
    sh(sys.executable, os.path.join(REPO, "scripts/ab/make_update.py"), img, p.rel, "--name", "pso-system-rt",
       "--run", "9", "--variant", "rt", "--version", "v0.2.9", "--updater", UPDATER, "--part-size", str(3 << 20))
    p.sign("pso-system-rt.json")
    before = p.state()
    r = p.run("install", "--base", p.server.base, slot="A")
    check("a system bigger than the slot is refused before anything is written", r.returncode != 0 and "bigger than the slot" in r.stdout
          and p.state() == before, r.stdout)
    m = json.load(open(p.rel + "/pso-system-rt.json"))
    m["variant"] = "stable"
    json.dump(m, open(p.rel + "/pso-system-rt.json", "w"))
    p.sign("pso-system-rt.json")
    r = p.run("install", "--base", p.server.base, slot="A")
    check("an update for the other image (stable on an rt pedal) is refused", r.returncode != 0 and "stable" in r.stdout, r.stdout)


def t_live_slot(p):
    """The running slot is in use: blocks found in it can change before they are copied (free space fills up,
    files are rewritten). The install takes those chunks from the download instead of failing."""
    p.run("boot-ok", slot="A", PSO_HEALTH_CMD="true")
    p.release("v0.2.7", 2, extra={"usr/lib/pso/seven.py": b"seven\n" * 3000})
    scribble = p.tmp + "/scribble.py"
    open(scribble, "w").write(
        "import os, sys\nfd = os.open(sys.argv[1], os.O_WRONLY)\n"
        "os.pwrite(fd, os.urandom(30 << 20), 1 << 20)\nos.fsync(fd)\nos.close(fd)\n")
    p.server.sent = 0
    r = p.run("install", "--base", p.server.base, slot="A",
              PSO_TEST_AFTER_SEED="%s %s %s" % (sys.executable, scribble, p.part(2)))
    check("the running slot changed under the install: it downloads those parts and finishes",
          r.returncode == 0 and p.same_tree(3, "v0.2.7") and p.server.sent > 0, r.stdout + r.stderr)


def t_root_disk(p):
    mnt = p.mounted(2)
    try:
        check("the card under / is found by its device number (the mount may say /dev/root)",
              su.root_disk(mnt) == p.loop, su.root_disk(mnt))
    finally:
        p.unmount(mnt)


def t_guard_stopped(p):
    p.run("trial", "B", slot="A")
    for f in ("boot-ok", "watchdog"):
        try:
            os.remove(p.tmp + "/" + f)
        except OSError:
            pass
    open(p.tmp + "/watchdog", "wb").close()
    proc = subprocess.Popen([sys.executable, UPDATER, "guard"], env=p.env(slot="B", PSO_GUARD_SECONDS="60",
                            PSO_WATCHDOG=p.tmp + "/watchdog"), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    time.sleep(2)
    proc.terminate()
    proc.wait(10)
    check("the guard stopped (a restart) stops the watchdog first", open(p.tmp + "/watchdog", "rb").read().endswith(b"V"))


def t_pack_parts(p):
    """The pack in parts (GitHub takes files under 2 GB): read as one file, across part boundaries; an older
    one-file pack (format 1) still installs; parts that don't add up are refused."""
    p.run("boot-ok", slot="A", PSO_HEALTH_CMD="true")
    p.release("v0.2.8", 2, extra={"usr/share/content/eight.bin": os.urandom(5 << 20)})
    m = json.load(open(p.rel + "/pso-system-rt.json"))
    parts = m["pack"]["parts"]
    whole = b"".join(open(os.path.join(p.rel, x["name"]), "rb").read() for x in parts)
    check("the pack comes in parts (%d), the manifest says format 2" % len(parts), len(parts) >= 3 and m["format"] == 2
          and hashlib.sha256(whole).hexdigest() == m["pack"]["sha256"] and len(whole) == m["pack"]["size"])
    read = su.pack_reader(su.Source(p.rel), m["pack"])
    edge = m["pack"]["part_size"]
    check("a range across a part boundary reads as one", read(edge - 1000, 5000) == whole[edge - 1000:edge + 4000]
          and read(0, len(whole)) == whole)
    # the same pack as one file, format 1 (what the first A/B images published)
    open(p.rel + "/pso-system-rt.pack", "wb").write(whole)
    for x in parts:
        os.remove(os.path.join(p.rel, x["name"]))
    m1 = dict(m, format=1, pack={"name": "pso-system-rt.pack", "size": len(whole), "sha256": m["pack"]["sha256"]})
    json.dump(m1, open(p.rel + "/pso-system-rt.json", "w"))
    p.sign("pso-system-rt.json")
    r = p.run("install", "--base", p.server.base, slot="A", timeout=600)
    check("an update with a one-file pack (format 1) still installs", r.returncode == 0 and p.same_tree(3, "v0.2.8"),
          r.stdout + r.stderr)
    bad = dict(m["pack"], parts=[dict(parts[0], size=parts[0]["size"] - 1)] + parts[1:])
    try:
        su.pack_reader(su.Source(p.rel), bad)
        check("parts that don't add up are refused", False)
    except su.Fail as e:
        check("parts that don't add up are refused (%s)" % e, True)


def t_health(p):
    """What counts as "the pedal came up" (the agent answers)."""
    codes = {}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            c = codes.get(self.path, 404)
            self.send_response(c)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    su.AGENT = "http://127.0.0.1:%d" % srv.server_address[1]
    try:
        os.environ.pop("PSO_HEALTH_CMD", None)
        codes.update({"/api/ping": 200})
        check("the agent answers /api/ping: healthy", su.healthy())
        codes.clear()
        codes.update({"/api/status": 401})
        check("an older agent (no /api/ping) that wants its key: still healthy", su.healthy())
        codes.update({"/api/ping": 500, "/api/status": 500})
        check("an agent that errors: not healthy", not su.healthy())
    finally:
        srv.shutdown()
    su.AGENT = "http://127.0.0.1:9"
    check("no agent at all: not healthy", not su.healthy())


def t_state_power_cut(p):
    st = p.state()
    good = su.state_encode(st)
    with open(p.loop, "r+b") as f:          # copy one cut off half way through a write
        f.seek(su.STATE_OFFSETS[0] + 8)
        f.write(b"\x00" * 100)
    raw, copy = su.state_read_raw(p.loop)
    check("a write cut off in copy one: the pedal reads copy two, the whole old state", copy == 2 and su.state_normalize(raw) == st)
    with open(p.loop, "r+b") as f:
        f.seek(su.STATE_OFFSETS[0])
        f.write(good)


def main():
    if os.geteuid() != 0:
        sys.exit("needs root (loop devices, mount)")
    p = Pedal()
    try:
        for name, fn in [("install a delta update", t_install_delta), ("keep it after a good start", t_keep_after_start),
                         ("unsigned and wrongly signed", t_unsigned_and_wrongly_signed), ("damaged download", t_damaged_download),
                         ("dropped connections, expired links", t_dropped_connections_and_expired_links),
                         ("resume after a cut", t_resume), ("the updater hands over", t_updater_hands_over),
                         ("trial fails, went back", t_trial_fails_and_went_back), ("guard", t_guard), ("go back", t_go_back),
                         ("too big, wrong variant", t_too_big_and_wrong_variant), ("boot state power cut", t_state_power_cut),
                         ("health", t_health), ("root disk", t_root_disk), ("guard stopped", t_guard_stopped),
                         ("running slot changes during the install", t_live_slot), ("pack in parts", t_pack_parts)]:
            print("-- " + name, flush=True)
            try:
                fn(p)
            except Exception as e:  # noqa: BLE001
                import traceback
                check(name + " ran", False, traceback.format_exc())
    finally:
        p.close()
    print("ALL GOOD" if not fails else "%d FAILED" % fails)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
