#!/usr/bin/env python3
"""Tests the A/B card image and its first start, on loop devices:
  - make_card_image.py on an image laid out like Armbian's (U-Boot at 8 KiB, one ext4 root): boot partition
    with both boot scripts, slot A = the slot image, U-Boot copied, the boot state area blank, fstab and
    system-version written into the system, the system shrunk;
  - pso-layout on 16, 32 and 8 GB cards with slot A mounted (as on the running pedal): slot sizes, slot B wiped,
    the data partition made, run again changes nothing, an interrupted run is finished;
  - pso-data: the factory files move to the data partition once; a newer system adds only its new ones.
Needs root. sudo python3 scripts/ab-test/test_layout.py
"""
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "scripts/ab"))
import card  # noqa: E402

SBIN = os.path.join(REPO, "userpatches/overlay/rootfs/usr/local/sbin")
MIB, GIB = card.MIB, 1 << 30
fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or not detail else "   [%s]" % str(detail)[-1200:]), flush=True)
    fails += 0 if ok else 1


def sh(*cmd, **kw):
    return subprocess.run(list(cmd), check=True, capture_output=True, text=True, **kw).stdout


def armbian_image(tmp):
    """Like Armbian's: MBR, U-Boot from 8 KiB, the root (ext4) from 4 MiB, with /boot and an fstab by UUID."""
    t = tmp + "/armbian-root"
    for d in ("boot/dtb/allwinner", "etc/pso", "home/pistomp/data/.pedalboards/One.pedalboard", "usr/share/big"):
        os.makedirs(t + "/" + d, exist_ok=True)
    open(t + "/etc/fstab", "w").write("UUID=1234 / ext4 defaults,commit=600 0 1\n")
    open(t + "/etc/pso/version", "w").write("v0.2.70\n")
    open(t + "/boot/Image", "wb").write(b"K" * 200000)
    open(t + "/boot/armbianEnv.txt", "w").write("verbosity=1\nrootdev=UUID=1234\n")
    open(t + "/home/pistomp/data/.pedalboards/One.pedalboard/One.ttl", "w").write("one\n")
    open(t + "/usr/share/big/blob", "wb").write(random.Random(5).randbytes(20 * MIB))
    root = tmp + "/armbian-root.ext4"
    card.ext4_image(root, 160, t)
    img = tmp + "/armbian.img"
    with open(img, "wb") as f:
        f.truncate(4 * MIB + 160 * MIB)
    sh("sfdisk", "--quiet", img, input="label: dos\nunit: sectors\nstart=8192, type=83\n")
    uboot = random.Random(9).randbytes(700000)
    with open(img, "r+b") as f:
        f.seek(8192)
        f.write(uboot)
    card.put(img, root, 4 * MIB)
    return img, uboot


class Loop:
    def __init__(self, path):
        self.dev = sh("losetup", "-f", "--show", "-P", path).strip()
        self.ensure()

    def ensure(self, parts=(1, 2)):
        for _ in range(60):
            if all(os.path.exists("%sp%d" % (self.dev, n)) for n in parts):
                return
            subprocess.run(["blockdev", "--rereadpt", self.dev], capture_output=True)
            subprocess.run(["partx", "-a", self.dev], capture_output=True)
            time.sleep(0.1)

    def p(self, n):
        return "%sp%d" % (self.dev, n)

    def close(self):
        subprocess.run(["losetup", "-d", self.dev], capture_output=True)


def table(path):
    t = json.loads(sh("sfdisk", "--json", path))["partitiontable"]
    return {int(p["node"][len(p["node"].rstrip("0123456789")):]): (p["start"] * 512, p["size"] * 512, p.get("type"), p.get("bootable", False))
            for p in t["partitions"]}


def test_card_image(tmp):
    img, uboot = armbian_image(tmp)
    out, rootfs = tmp + "/card.img", tmp + "/rootfs.ext4"
    sh(sys.executable, os.path.join(REPO, "scripts/ab/make_card_image.py"), img, out, rootfs, "--version", "v0.2.71",
       "--headroom-mib", "64")
    t = table(out)
    check("the card: boot partition (FAT, bootable) at 16 MiB, slot A after it, nothing else",
          sorted(t) == [1, 2] and t[1][0] == 16 * MIB and t[1][2] == "c" and t[1][3] and t[2][0] == t[1][0] + t[1][1], t)
    with open(out, "rb") as f:
        f.seek(8192)
        ub = f.read(len(uboot))
        f.seek(12 * MIB)
        st = f.read(4 * MIB)
        f.seek(t[2][0])
        slot = f.read(os.path.getsize(rootfs))
    check("U-Boot copied from Armbian's image", ub == uboot)
    check("the boot state area is blank (the first start writes it)", st == bytes(len(st)))
    check("slot A is the slot image byte for byte (so full updates start from what's there)", slot == open(rootfs, "rb").read())
    env = dict(os.environ, MTOOLS_SKIP_CHECK="1")
    lst = subprocess.run(["mdir", "-i", "%s@@%d" % (out, t[1][0]), "-b", "-/", "::"], capture_output=True, text=True, env=env).stdout
    check("the boot partition holds stage 0 and stage 1", "::/boot.scr" in lst and "::/pso/boot.scr" in lst, lst)
    fstab = subprocess.run(["debugfs", "-R", "cat /etc/fstab", rootfs], capture_output=True, text=True).stdout
    check("the system's fstab: root is /dev/root, /data from the data partition", "/dev/root / ext4" in fstab and "LABEL=pso-data /data" in fstab
          and "UUID=1234" not in fstab, fstab)
    for p, want in (("/etc/pso/system-version", "v0.2.71"), ("/usr/lib/pso/boot/boot.scr", "pso_boot_version"),
                    ("/usr/lib/pso/boot/stage0.scr", "boot state")):
        got = subprocess.run(["debugfs", "-R", "cat " + p, rootfs], capture_output=True).stdout
        check("the system has %s" % p, want.encode() in got)
    check("the system was shrunk to what it holds plus room (%d MiB)" % (os.path.getsize(rootfs) // MIB),
          os.path.getsize(rootfs) < 120 * MIB)
    return out, rootfs


def layout_case(tmp, base, card_gb, name):
    path = tmp + "/card-%s.img" % name
    shutil.copy(base, path)
    with open(path, "r+b") as f:
        f.truncate(int(card_gb * 1e9) // 512 * 512)
    lp = Loop(path)
    mnt = tempfile.mkdtemp(dir=tmp)
    try:
        sh("mount", "-o", "ro", lp.p(2), mnt)                 # slot A runs while the card is laid out
        before = hashlib.sha256(open(lp.p(2), "rb").read(64 * MIB)).hexdigest()
        r = subprocess.run([sys.executable, SBIN + "/pso-layout"], env=dict(os.environ, PSO_DISK=lp.dev), capture_output=True, text=True)
        lp.ensure((1, 2, 4))
        t = table(lp.dev)
        after = hashlib.sha256(open(lp.p(2), "rb").read(64 * MIB)).hexdigest()
        return r, t, lp, mnt, before == after
    except Exception:
        subprocess.run(["umount", mnt], capture_output=True)
        lp.close()
        raise


def test_layout_16(tmp, base):
    r, t, lp, mnt, same = layout_case(tmp, base, 16, "16")
    try:
        check("16 GB card: two 6 GiB slots and a data partition", r.returncode == 0 and sorted(t) == [1, 2, 3, 4]
              and t[2][1] == 6 * GIB and t[3][1] == 6 * GIB and t[4][1] > GIB, (t, r.stdout + r.stderr))
        check("slot A's system untouched while mounted", same)
        blk = sh("blkid", "-o", "value", "-s", "LABEL", lp.p(4)).strip()
        check("the data partition is ext4 labelled pso-data", blk == "pso-data", blk)
        b = subprocess.run(["blkid", lp.p(3)], capture_output=True, text=True)
        check("slot B is empty (no file system, the boot script passes it over)", b.returncode != 0 or "TYPE" not in b.stdout, b.stdout)
        r2 = subprocess.run([sys.executable, SBIN + "/pso-layout"], env=dict(os.environ, PSO_DISK=lp.dev), capture_output=True, text=True)
        check("running it again changes nothing", r2.returncode == 0 and table(lp.dev) == t, r2.stdout)
        # cut off between the partition table and the data file system
        subprocess.run(["wipefs", "-a", lp.p(4)], capture_output=True)
        r3 = subprocess.run([sys.executable, SBIN + "/pso-layout"], env=dict(os.environ, PSO_DISK=lp.dev), capture_output=True, text=True)
        blk = sh("blkid", "-o", "value", "-s", "LABEL", lp.p(4)).strip()
        check("a start cut off before the data partition was made: the next one makes it", r3.returncode == 0 and blk == "pso-data", r3.stdout)
    finally:
        subprocess.run(["umount", mnt], capture_output=True)
        lp.close()


def test_layout_32(tmp, base):
    r, t, lp, mnt, same = layout_case(tmp, base, 32, "32")
    try:
        check("32 GB card: two 8 GiB slots", t.get(2, (0, 0))[1] == 8 * GIB and t.get(3, (0, 0))[1] == 8 * GIB, t)
    finally:
        subprocess.run(["umount", mnt], capture_output=True)
        lp.close()


def test_layout_small(tmp, base, rootfs):
    # a card where two slots of this system don't fit
    gb = (16 * MIB + 128 * MIB + os.path.getsize(rootfs) * 2 + 700 * MIB) / 1e9
    r, t, lp, mnt, same = layout_case(tmp, base, gb, "small")
    try:
        check("a card too small for two slots: no slot B, still a data partition", 3 not in t and 4 in t, (t, r.stdout))
    finally:
        subprocess.run(["umount", mnt], capture_output=True)
        lp.close()


def test_leftovers(tmp, base):
    path = tmp + "/card-left.img"
    shutil.copy(base, path)
    with open(path, "r+b") as f:
        f.truncate(16 * 10 ** 9 // 512 * 512)
    t0 = table(path)
    b_start = t0[2][0] + 6 * GIB
    old = tmp + "/old.ext4"
    d = tmp + "/oldsys"
    os.makedirs(d + "/boot", exist_ok=True)
    open(d + "/boot/Image", "wb").write(b"OLD")
    card.ext4_image(old, 16, d)
    card.put(path, old, b_start)                 # a system from an earlier use of the card, where slot B goes
    lp = Loop(path)
    try:
        subprocess.run([sys.executable, SBIN + "/pso-layout"], env=dict(os.environ, PSO_DISK=lp.dev), capture_output=True)
        lp.ensure((1, 2, 3, 4))
        b = subprocess.run(["blkid", lp.p(3)], capture_output=True, text=True)
        check("an old system left on the card where slot B goes is wiped", "TYPE" not in b.stdout, b.stdout)
    finally:
        lp.close()


def test_data(tmp):
    data, home = tmp + "/data", tmp + "/home-data"
    for rel, txt in (("pb/A.ttl", "a1"), ("pb/B.ttl", "b1"), ("files/ir.wav", "ir")):
        os.makedirs(os.path.dirname(home + "/" + rel), exist_ok=True)
        open(home + "/" + rel, "w").write(txt)
    os.makedirs(data, exist_ok=True)
    open(tmp + "/sysver", "w").write("v0.2.71\n")
    env = dict(os.environ, PSO_DATA=data, PSO_HOMEDATA=home, PSO_SYSVER=tmp + "/sysver")
    r = subprocess.run(["bash", SBIN + "/pso-data"], env=env, capture_output=True, text=True)
    store = data + "/pistomp-data"
    check("first start: the factory files move to the data partition", r.returncode == 0 and open(store + "/pb/A.ttl").read() == "a1", r.stdout + r.stderr)
    os.remove(store + "/pb/B.ttl")                         # the player deletes a factory preset
    open(store + "/pb/A.ttl", "w").write("mine")           # changes another
    open(store + "/pb/Mine.ttl", "w").write("own")         # and makes one
    open(home + "/pb/C.ttl", "w").write("c2")              # the new system brings a new preset
    open(tmp + "/sysver", "w").write("v0.2.72\n")
    r = subprocess.run(["bash", SBIN + "/pso-data"], env=env, capture_output=True, text=True)
    check("a new system adds its new preset", r.returncode == 0 and os.path.exists(store + "/pb/C.ttl"), r.stdout + r.stderr)
    check("what the player deleted stays deleted", not os.path.exists(store + "/pb/B.ttl"))
    check("what the player changed or made stays theirs", open(store + "/pb/A.ttl").read() == "mine" and os.path.exists(store + "/pb/Mine.ttl"))
    r = subprocess.run(["bash", SBIN + "/pso-data"], env=env, capture_output=True, text=True)
    check("the same system again: nothing to do", r.returncode == 0 and "new factory" not in r.stdout, r.stdout)


def main():
    if os.geteuid() != 0:
        sys.exit("needs root")
    tmp = tempfile.mkdtemp(prefix="pso-layout-")
    try:
        print("-- card image", flush=True)
        base, rootfs = test_card_image(tmp)
        for name, fn, args in (("16 GB", test_layout_16, (base,)), ("32 GB", test_layout_32, (base,)),
                               ("small card", test_layout_small, (base, rootfs)), ("leftovers", test_leftovers, (base,)),
                               ("data partition", test_data, ())):
            print("-- " + name, flush=True)
            try:
                fn(tmp, *args)
            except Exception:  # noqa: BLE001
                import traceback
                check(name + " ran", False, traceback.format_exc())
    finally:
        subprocess.run("for m in $(grep %s /proc/mounts | cut -d' ' -f2); do umount $m; done" % tmp, shell=True)
        shutil.rmtree(tmp, ignore_errors=True)
    print("ALL GOOD" if not fails else "%d FAILED" % fails)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
