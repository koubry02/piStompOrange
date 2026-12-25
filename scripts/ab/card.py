#!/usr/bin/env python3
"""The pedal's card layout, built into a disk image file. Used by CI to turn Armbian's image into the A/B
card image (make_card_image.py) and by the boot tests (scripts/ab-test/test_boot.py), so both use one layout.

    0        8 KiB   U-Boot (SPL and U-Boot proper, from Armbian's image)
    12 MiB           boot state, 16 KiB (bootstate.py); 13 MiB: its copy
    16 MiB   p1      BOOT, FAT, marked bootable: /boot.scr (stage 0), pso/boot.scr (stage 1)
             p2      slot A, ext4
             p3      slot B, ext4    } made on the pedal at the first start (pso-layout) when not in the image
             p4      data, ext4      }
MBR, not GPT: the H618's boot ROM reads U-Boot from 8 KiB, where GPT's partition table would be.
"""
import os
import shutil
import subprocess
import tempfile

MIB = 1 << 20
SECTOR = 512
BOOT_START_MIB = 16
BOOT_MIB = 128
STATE_OFFSETS = (12 * MIB, 13 * MIB)
UBOOT_END = 12 * MIB          # U-Boot must end below the boot state


def run(*cmd, **kw):
    return subprocess.run(list(cmd), check=True, **kw)


def mkimage_script(src, dst, name="piStompOrange boot"):
    run("mkimage", "-A", "arm64", "-O", "linux", "-T", "script", "-C", "none", "-n", name, "-d", src, dst,
        stdout=subprocess.DEVNULL)


def fat_image(path, mib, files, label="PSOBOOT"):
    """A FAT file system image holding files {path on it: local file}."""
    with open(path, "wb") as f:
        f.truncate(mib * MIB)
    run("mkfs.vfat", "-n", label, path, stdout=subprocess.DEVNULL)
    dirs = sorted({os.path.dirname(p) for p in files if os.path.dirname(p)})
    for d in dirs:
        run("mmd", "-i", path, "::" + d)
    for dst, src in files.items():
        run("mcopy", "-i", path, src, "::" + dst)


def ext4_image(path, mib, tree=None, label="pso-root"):
    with open(path, "wb") as f:
        f.truncate(mib * MIB)
    cmd = ["mkfs.ext4", "-q", "-F", "-L", label]
    if tree:
        cmd += ["-d", tree]
    run(*cmd, path)


def build(out, boot_files, slots, data_mib=0, uboot=None, disk_id=None):
    """Write the card image.
    boot_files: {path on BOOT: local file}
    slots: [(image file or None, partition size in MiB)] for A, then B (B may be left out)
    uboot: Armbian's image (or a raw U-Boot blob) to take the bytes 8 KiB .. 12 MiB from."""
    parts = []
    start = BOOT_START_MIB
    parts.append((start, BOOT_MIB, "c", True))
    start += BOOT_MIB
    for img, mib in slots:
        parts.append((start, mib, "83", False))
        start += mib
    if data_mib:
        parts.append((start, data_mib, "83", False))
        start += data_mib
    total = start * MIB
    with open(out, "wb") as f:
        f.truncate(total)
    script = "label: dos\nunit: sectors\n"
    if disk_id:
        script += "label-id: %s\n" % disk_id
    for s, m, t, boot in parts:
        script += "start=%d, size=%d, type=%s%s\n" % (s * MIB // SECTOR, m * MIB // SECTOR, t, ", bootable" if boot else "")
    run("sfdisk", "--quiet", "--no-reread", "--no-tell-kernel", out, input=script.encode())
    with tempfile.TemporaryDirectory() as tmp:
        fat = os.path.join(tmp, "boot.fat")
        fat_image(fat, BOOT_MIB, boot_files)
        put(out, fat, BOOT_START_MIB * MIB)
    for (img, mib), (s, m, _, _) in zip(slots, parts[1:]):
        if img:
            if os.path.getsize(img) > m * MIB:
                raise ValueError("%s is bigger than its slot" % img)
            put(out, img, s * MIB)
    if uboot:
        with open(uboot, "rb") as src, open(out, "r+b") as dst:
            src.seek(8192)
            blob = src.read(UBOOT_END - 8192)
            dst.seek(8192)
            dst.write(blob)
    return parts


def put(card, img, offset):
    with open(img, "rb") as src, open(card, "r+b") as dst:
        dst.seek(offset)
        shutil.copyfileobj(src, dst, 4 * MIB)


def partitions(card):
    """[(number, start byte, size bytes)] from the card's MBR."""
    import json
    out = subprocess.run(["sfdisk", "--json", card], check=True, capture_output=True).stdout
    table = json.loads(out)["partitiontable"]
    return [(i, p["start"] * SECTOR, p["size"] * SECTOR) for i, p in enumerate(table["partitions"], 1)]
