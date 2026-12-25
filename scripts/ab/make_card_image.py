#!/usr/bin/env python3
"""Turns the image Armbian builds (U-Boot, one ext4 root partition) into the pedal's A/B card image, and gives
the same root file system as the slot image full updates are made from (make_update.py).

    make_card_image.py ARMBIAN.img OUT.img ROOTFS.ext4 --version v0.2.N [--headroom-mib 768]

What it does to the root file system (mounted, so run it as root):
  - /etc/fstab: the root is /dev/root (whichever slot started), the shared data partition is /data
  - the boot scripts, compiled: /usr/lib/pso/boot/stage0.scr and boot.scr (stage 1)
  - /etc/pso/system-version: what full updates compare against (quick updates change /etc/pso/version only)
  - shrunk to what it holds plus some room, so the card image and the update stay small
Then the card: U-Boot from Armbian's image, the boot partition (stage 0 and stage 1), slot A. Slot B and the data
partition are made on the pedal at its first start (pso-layout), from the card's own size.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import card  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BOOTDIR = os.path.join(REPO, "userpatches/overlay/rootfs/usr/lib/pso/boot")
MIB = card.MIB

FSTAB = """# piStompOrange A/B card: the root is whichever slot the boot script started (/dev/root), the data partition
# is shared by both slots (presets, captures, user files: pso-data.service binds them into place).
/dev/root / ext4 defaults,noatime,commit=5,errors=remount-ro 0 1
LABEL=pso-data /data ext4 defaults,noatime,commit=5,nofail,x-systemd.device-timeout=15s 0 2
tmpfs /tmp tmpfs defaults,nosuid 0 0
"""


def run(*cmd, **kw):
    return subprocess.run(list(cmd), check=True, **kw)


def out(*cmd):
    return subprocess.run(list(cmd), check=True, capture_output=True, text=True).stdout


def root_partition(img):
    """(start byte, size bytes) of the ext4 root in Armbian's image: its last Linux partition."""
    parts = card.partitions(img)
    import json
    table = json.loads(out("sfdisk", "--json", img))["partitiontable"]["partitions"]
    linux = [(n, s, z) for (n, s, z), p in zip(parts, table) if p.get("type") in ("83", "0fc63daf-8483-4772-8e79-3d69d8477de4")]
    if not linux:
        sys.exit("no Linux root partition in " + img)
    return linux[-1][1], linux[-1][2]


def extract(img, start, size, dst):
    with open(img, "rb") as s, open(dst, "wb") as d:
        s.seek(start)
        left = size
        while left:
            b = s.read(min(8 * MIB, left))
            if not b:
                break
            d.write(b)
            left -= len(b)


def edit_root(rootfs, version):
    mnt = tempfile.mkdtemp(prefix="pso-root-")
    run("mount", "-o", "loop", rootfs, mnt)
    try:
        with open(os.path.join(mnt, "etc/fstab"), "w") as f:
            f.write(FSTAB)
        os.makedirs(os.path.join(mnt, "data"), exist_ok=True)
        bd = os.path.join(mnt, "usr/lib/pso/boot")
        os.makedirs(bd, exist_ok=True)
        card.mkimage_script(os.path.join(BOOTDIR, "stage0.cmd"), os.path.join(bd, "stage0.scr"), "piStompOrange stage 0")
        card.mkimage_script(os.path.join(BOOTDIR, "boot.cmd"), os.path.join(bd, "boot.scr"), "piStompOrange stage 1")
        with open(os.path.join(mnt, "etc/pso/system-version"), "w") as f:
            f.write(version + "\n")
        for p in ("usr/lib/pso/boot/stage0.scr", "usr/lib/pso/boot/boot.scr", "etc/pso/system-version", "etc/fstab"):
            os.chown(os.path.join(mnt, p), 0, 0)
        # Armbian's own /boot/boot.scr isn't used on this card (the boot partition's is); left as it is.
    finally:
        run("umount", mnt)
        os.rmdir(mnt)


def shrink(rootfs, headroom_mib):
    run("e2fsck", "-fy", rootfs, stdout=subprocess.DEVNULL)
    run("resize2fs", "-M", rootfs, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    info = out("dumpe2fs", "-h", rootfs)
    bs = int(re.search(r"Block size:\s+(\d+)", info).group(1))
    count = int(re.search(r"Block count:\s+(\d+)", info).group(1))
    target = (count * bs + headroom_mib * MIB + 4 * MIB - 1) // (4 * MIB) * (4 * MIB)
    run("resize2fs", rootfs, "%dK" % (target // 1024), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with open(rootfs, "r+b") as f:
        f.truncate(target)
    run("e2fsck", "-fy", rootfs, stdout=subprocess.DEVNULL)
    return target


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("armbian")
    ap.add_argument("out")
    ap.add_argument("rootfs")
    ap.add_argument("--version", required=True)
    ap.add_argument("--headroom-mib", type=int, default=768)
    a = ap.parse_args()
    start, size = root_partition(a.armbian)
    if start < 8192 + 64 * 1024:
        sys.exit("Armbian's root starts too early for U-Boot")
    extract(a.armbian, start, size, a.rootfs)
    edit_root(a.rootfs, a.version)
    fs = shrink(a.rootfs, a.headroom_mib)
    uboot_end = min(start, card.UBOOT_END)
    with tempfile.TemporaryDirectory() as tmp:
        s0, s1 = os.path.join(tmp, "stage0.scr"), os.path.join(tmp, "boot.scr")
        card.mkimage_script(os.path.join(BOOTDIR, "stage0.cmd"), s0, "piStompOrange stage 0")
        card.mkimage_script(os.path.join(BOOTDIR, "boot.cmd"), s1, "piStompOrange stage 1")
        # U-Boot is whatever Armbian put between 8 KiB and its first partition (it must end below 12 MiB).
        ub = os.path.join(tmp, "uboot.bin")
        with open(a.armbian, "rb") as s, open(ub, "wb") as d:
            d.write(s.read(uboot_end))
        card.build(a.out, {"boot.scr": s0, "pso/boot.scr": s1}, [(a.rootfs, fs // MIB)], uboot=ub,
                   disk_id="0x%08x" % int.from_bytes(os.urandom(4), "little"))
    print("card %s: boot %d MiB, slot A %d MiB; slot image %s" % (a.out, card.BOOT_MIB, fs // MIB, a.rootfs))


if __name__ == "__main__":
    main()
