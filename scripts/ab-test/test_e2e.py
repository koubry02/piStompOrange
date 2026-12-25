#!/usr/bin/env python3
"""End to end, as a pedal lives it, with every real piece:
  1. Armbian-like image -> make_card_image.py (the card CI publishes) -> a 3 GB card
  2. first start: pso-layout makes slot B and the data partition; U-Boot (under qemu) starts slot A
  3. update v2 (with a newer boot script): pso-sysupdate downloads only what changed from a server that redirects
     like GitHub, writes slot B, puts it on trial; U-Boot starts B with the new boot script; the start check keeps
     both
  4. update v3 that crashes at start (and an even newer boot script): written to A, started three times, given up;
     U-Boot goes back to B by itself; the start check says so; the broken boot script is dropped; Go back into the
     broken system is refused
Between starts the test does what the pedal's own services do (pso-sysupdate boot-ok after each start), with the
same program, on the same card.
    eval "$(scripts/ab-test/setup.sh)"; sudo -E python3 scripts/ab-test/test_e2e.py
"""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "scripts/ab"))
import card  # noqa: E402
import test_boot as TB  # noqa: E402
import test_sysupdate as TS  # noqa: E402
from sysupdate import PATH as UPDATER, load_sysupdate  # noqa: E402

su = load_sysupdate()
MIB = card.MIB
fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or not detail else "   [%s]" % str(detail)[-1500:]), flush=True)
    fails += 0 if ok else 1


def sh(*cmd, **kw):
    return subprocess.run(list(cmd), check=True, capture_output=True, text=True, **kw).stdout


def armbian(tmp, version, behavior="good", boot_version=1):
    """An image laid out like Armbian's, whose system is a little test system with the real boot files."""
    tree = tmp.path("tree-" + version)
    os.makedirs(tree + "/boot", exist_ok=True)
    os.makedirs(tree + "/etc/pso", exist_ok=True)
    shutil.copy(TB.KERNEL, tree + "/boot/Image")
    shutil.copy(TB.initrd(tmp, behavior, version), tree + "/boot/uInitrd")
    open(tree + "/boot/armbianEnv.txt", "w").write("verbosity=1\nconsole=serial\nextraargs=console=ttyAMA0\n")
    open(tree + "/etc/pso/version", "w").write(version + "\n")
    open(tree + "/etc/pso/variant", "w").write("rt\n")
    open(tree + "/etc/fstab", "w").write("UUID=x / ext4 defaults 0 1\n")
    root = tmp.path("armroot-%s.ext4" % version)
    card.ext4_image(root, 160, tree)
    img = tmp.path("armbian-%s.img" % version)
    with open(img, "wb") as f:
        f.truncate(4 * MIB + 160 * MIB)
    sh("sfdisk", "--quiet", img, input="label: dos\nunit: sectors\nstart=8192, type=83\n")
    card.put(img, root, 4 * MIB)
    out, rootfs = tmp.path("card-%s.img" % version), tmp.path("rootfs-%s.ext4" % version)
    sh(sys.executable, os.path.join(REPO, "scripts/ab/make_card_image.py"), img, out, rootfs, "--version", version,
       "--headroom-mib", "16")
    if boot_version != 1:
        src = open(os.path.join(TB.BOOTDIR, "boot.cmd")).read().replace("setenv pso_boot_version 1",
                                                                       "setenv pso_boot_version %d" % boot_version)
        open(tmp.path("b.cmd"), "w").write(src)
        card.mkimage_script(tmp.path("b.cmd"), tmp.path("b.scr"))
        sh("debugfs", "-w", "-R", "rm /usr/lib/pso/boot/boot.scr", rootfs)
        sh("debugfs", "-w", "-R", "write %s /usr/lib/pso/boot/boot.scr" % tmp.path("b.scr"), rootfs)
    return out, rootfs


class Pedal:
    def __init__(self, tmp, card_img):
        self.tmp = tmp
        self.card = tmp.path("pedal.img")
        shutil.copy(card_img, self.card)
        with open(self.card, "r+b") as f:
            f.truncate(3 * 10 ** 9 // 512 * 512)
        self.loop = sh("losetup", "-f", "--show", "-P", self.card).strip()
        self.ensure()
        t = tmp.path("sys")
        os.makedirs(t + "/root/etc/pso", exist_ok=True)
        open(t + "/root/etc/pso/variant", "w").write("rt\n")
        sh("openssl", "genpkey", "-algorithm", "ed25519", "-out", t + "/key.pem")
        sh("openssl", "pkey", "-in", t + "/key.pem", "-pubout", "-out", t + "/root/etc/pso/update-key.pem")
        os.makedirs(t + "/rel", exist_ok=True)
        os.makedirs(t + "/stub", exist_ok=True)
        open(t + "/stub/systemctl", "w").write("#!/bin/sh\nexit 0\n")
        os.chmod(t + "/stub/systemctl", 0o755)
        self.t = t
        self.server = TS.Server(t + "/rel")
        self.cmdline = ""

    def ensure(self):
        for _ in range(60):
            if all(os.path.exists("%sp%d" % (self.loop, n)) for n in (1, 2)):
                return
            subprocess.run(["blockdev", "--rereadpt", self.loop], capture_output=True)
            subprocess.run(["partx", "-a", self.loop], capture_output=True)
            time.sleep(0.1)

    def flush(self):
        subprocess.run(["sync"])
        subprocess.run(["blockdev", "--flushbufs", self.loop], capture_output=True)

    def start(self):
        """One start under qemu; then what the pedal's own start check does."""
        self.flush()
        slot, ver, cmdline, text, end = TB.boot(self.card)
        self.flush()
        self.cmdline = cmdline
        return slot, ver, cmdline, text

    def run(self, *args, **env):
        self.ensure()
        e = dict(os.environ, PSO_DISK=self.loop, PSO_CMDLINE=self.cmdline, PSO_SYSROOT=self.t + "/root",
                 PSO_SYSUPDATE_DIR=self.t + "/data-sysupdate", PSO_SYSUPDATE_STATUS=self.t + "/status.json",
                 PSO_REBOOT_CMD="true", PSO_BOOT_OK_FLAG=self.t + "/boot-ok", PATH=self.t + "/stub:" + os.environ["PATH"])
        e.update(env)
        r = subprocess.run([sys.executable, UPDATER] + list(args), env=e, capture_output=True, text=True, timeout=900)
        self.flush()
        return r

    def boot_ok(self, version):
        open(self.t + "/root/etc/pso/version", "w").write(version + "\n")
        return self.run("boot-ok", PSO_HEALTH_CMD="true")

    def publish(self, rootfs, version):
        rel = self.t + "/rel"
        for f in os.listdir(rel):
            os.remove(os.path.join(rel, f))
        sh(sys.executable, os.path.join(REPO, "scripts/ab/make_update.py"), rootfs, rel, "--name", "pso-system-rt",
           "--run", version.split(".")[-1], "--variant", "rt", "--version", version, "--updater", UPDATER, "--part-size", str(3 << 20))
        m = rel + "/pso-system-rt.json"
        sh("openssl", "pkeyutl", "-sign", "-inkey", self.t + "/key.pem", "-rawin", "-in", m, "-out", m + ".bin")
        open(m + ".sig", "w").write(base64.b64encode(open(m + ".bin", "rb").read()).decode())
        os.remove(m + ".bin")
        return json.load(open(m))

    def state(self):
        self.flush()
        return su.state_read(self.loop)

    def bootfile(self, name):
        out = self.t + "/bf"
        r = subprocess.run(["mcopy", "-n", "-i", "%sp1" % self.loop, "::" + name, out], capture_output=True,
                           env=dict(os.environ, MTOOLS_SKIP_CHECK="1"))
        return open(out, "rb").read() if r.returncode == 0 else None

    def close(self):
        self.server.stop()
        subprocess.run(["losetup", "-d", self.loop], capture_output=True)


def main():
    if os.geteuid() != 0:
        sys.exit("needs root")
    for need, what in ((TB.UBOOT, "PSO_UBOOT"), (TB.KERNEL, "PSO_TEST_KERNEL"), (TB.BUSYBOX, "PSO_TEST_BUSYBOX")):
        if not need or not os.path.exists(need):
            sys.exit("%s not set: run eval \"$(scripts/ab-test/setup.sh)\" first" % what)
    tmp = TB.Tmp()
    p = None
    try:
        print("-- the card and its first start", flush=True)
        card1, _ = armbian(tmp, "v0.2.70")
        _, rootfs2 = armbian(tmp, "v0.2.71", boot_version=2)
        _, rootfs3 = armbian(tmp, "v0.2.72", behavior="crash", boot_version=3)
        p = Pedal(tmp, card1)
        r = subprocess.run([sys.executable, os.path.join(REPO, "userpatches/overlay/rootfs/usr/local/sbin/pso-layout")],
                           env=dict(os.environ, PSO_DISK=p.loop), capture_output=True, text=True)
        p.flush()
        p.ensure()
        check("first start: slot B and the data partition are made", r.returncode == 0 and os.path.exists(p.loop + "p4"), r.stdout + r.stderr)
        slot, ver, cmdline, text = p.start()
        check("U-Boot starts slot A, version 1, through the card's boot scripts", slot == "A" and ver == "v0.2.70", text[-1500:])
        r = p.boot_ok("v0.2.70")
        check("the start check keeps it (three starts)", r.returncode == 0 and p.state()["PSO_A_LEFT"] == "3", r.stderr)

        print("-- update to version 2 (with a newer boot script)", flush=True)
        man = p.publish(rootfs2, "v0.2.71")
        p.server.sent = 0
        r = p.run("install", "--base", p.server.base)
        check("installed into slot B (%.1f MB downloaded of a %.1f MB pack)" % (p.server.sent / 1e6, man["pack"]["size"] / 1e6),
              r.returncode == 0 and p.state()["PSO_TRIAL"] == "B", r.stdout + r.stderr)
        check("only what changed was downloaded (the kernel was already there)", p.server.sent < man["pack"]["size"] * 0.5, p.server.sent)
        slot, ver, cmdline, text = p.start()
        check("U-Boot starts the new system in B, with the new boot script on trial", slot == "B" and ver == "v0.2.71"
              and "pso.scr=pso/boot-new.scr" in cmdline and "pso.boot=2" in cmdline, cmdline or text[-1500:])
        r = p.boot_ok("v0.2.71")
        st = p.state()
        check("the start check keeps B and the boot script", st["PSO_TRIAL"] == "0" and st["PSO_B_LEFT"] == "3"
              and su._scr_version(p.bootfile("pso/boot.scr")) == 2 and p.bootfile("pso/boot-new.scr") is None, (st, r.stderr))
        slot, ver, cmdline, text = p.start()
        check("next start: B again, with boot script 2 as the one", slot == "B" and "pso.scr=pso/boot.scr" in cmdline
              and "pso.boot=2" in cmdline, cmdline)
        p.boot_ok("v0.2.71")

        print("-- update to version 3, which crashes at start", flush=True)
        p.publish(rootfs3, "v0.2.72")
        r = p.run("install", "--base", p.server.base)
        check("installed into slot A, on trial, boot script 3 on trial", r.returncode == 0 and p.state()["PSO_TRIAL"] == "A"
              and p.state()["PSO_SCR_TRY"] == "2", r.stdout + r.stderr)
        seen = []
        for _ in range(5):
            slot, ver, cmdline, text = p.start()
            seen.append((slot, ver))
            if slot == "B":
                break
        check("v3 is tried three times, then U-Boot goes back to B by itself (%s)" % seen,
              seen == [("A", "v0.2.72")] * 3 + [("B", "v0.2.71")], seen)
        r = p.boot_ok("v0.2.71")
        st = p.state()
        last = json.load(open(p.t + "/data-sysupdate/last.json"))
        check("the start check notices and says so", last.get("result") == "went-back" and st["PSO_TRIAL"] == "0"
              and st["PSO_ORDER"] == "B A", (last, st))
        check("the broken update's boot script is dropped, 2 stays", p.bootfile("pso/boot-new.scr") is None
              and su._scr_version(p.bootfile("pso/boot.scr")) == 2)
        r = p.run("go-back")
        check("Go back into the system that just failed is refused", r.returncode != 0 and "didn't start properly" in r.stdout, r.stdout)
        slot, ver, cmdline, text = p.start()
        check("and the pedal keeps starting B", slot == "B" and ver == "v0.2.71")
    finally:
        if p:
            p.close()
        shutil.rmtree(tmp.dir, ignore_errors=True)
    print("ALL GOOD" if not fails else "%d FAILED" % fails)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
