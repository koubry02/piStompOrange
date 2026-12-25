#!/usr/bin/env python3
"""Runs the card's boot scripts (stage0.cmd, boot.cmd) in real U-Boot under qemu, on a card image laid out like
the pedal's (scripts/ab/card.py), with little test systems in the slots: one that starts fine, one whose kernel
dies, one that hangs, one with a broken kernel, an empty slot. Between starts the test reads and writes the boot
state with the pedal's own code (pso-sysupdate), as the pedal does (mark a start good, put a slot on trial), so the
format both sides use is checked too.

    eval "$(scripts/ab-test/setup.sh)"      # U-Boot for qemu, a kernel, busybox (cached)
    python3 scripts/ab-test/test_boot.py [-k NAME]

Needs qemu-system-aarch64, mkimage (u-boot-tools), mtools, dosfstools, e2fsprogs, sfdisk, cpio.
"""
import argparse
import gzip
import os
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "scripts/ab"))
import card  # noqa: E402
from sysupdate import load_sysupdate  # noqa: E402

su = load_sysupdate()
# The pedal's own boot state code (pso-sysupdate), under the names this test uses.
bootstate = types.SimpleNamespace(read=su.state_read, read_raw=su.state_read_raw, write=su.state_write,
                                  encode=su.state_encode, other=su.other)

BOOTDIR = os.path.join(REPO, "userpatches/overlay/rootfs/usr/lib/pso/boot")
UBOOT = os.environ.get("PSO_UBOOT", "")
KERNEL = os.environ.get("PSO_TEST_KERNEL", "")
BUSYBOX = os.environ.get("PSO_TEST_BUSYBOX", "")
MIB = card.MIB

fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or not detail else "   [%s]" % detail), flush=True)
    fails += 0 if ok else 1


INIT = r"""#!/bin/busybox sh
/bin/busybox mkdir -p /proc /dev /sys
/bin/busybox mount -t proc proc /proc
/bin/busybox mount -t devtmpfs dev /dev
say() { echo "$*" > /dev/ttyAMA0; }
say "PSO-TEST BOOTED version=$(cat /version) cmdline: $(cat /proc/cmdline)"
case "$(cat /behavior)" in
	good) say "PSO-TEST GOOD"; /bin/busybox poweroff -f ;;
	crash) say "PSO-TEST CRASH"; echo b > /proc/sysrq-trigger ;;
	panic) say "PSO-TEST PANIC"; echo c > /proc/sysrq-trigger ;;
	hang) say "PSO-TEST HANG"; while true; do /bin/busybox sleep 3600; done ;;
esac
"""


class Tmp:
    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="pso-ab-")

    def path(self, *p):
        return os.path.join(self.dir, *p)


def initrd(tmp, behavior, version):
    root = tmp.path("initrd-%s-%s" % (behavior, version))
    os.makedirs(root + "/bin", exist_ok=True)
    shutil.copy(BUSYBOX, root + "/bin/busybox")
    for name in ("sh", "mount", "cat", "echo", "sleep", "poweroff", "mkdir"):
        link = root + "/bin/" + name
        if not os.path.exists(link):
            os.symlink("busybox", link)
    with open(root + "/init", "w") as f:
        f.write(INIT)
    os.chmod(root + "/init", 0o755)
    open(root + "/behavior", "w").write(behavior + "\n")
    open(root + "/version", "w").write(version + "\n")
    cpio = subprocess.run("cd %s && find . | cpio -o -H newc --quiet" % root, shell=True, check=True,
                          capture_output=True).stdout
    gz = root + ".cpio.gz"
    with gzip.open(gz, "wb", compresslevel=1) as f:
        f.write(cpio)
    out = root + ".uInitrd"
    card.run("mkimage", "-A", "arm64", "-O", "linux", "-T", "ramdisk", "-C", "none", "-d", gz, out,
             stdout=subprocess.DEVNULL)
    return out


def slot_image(tmp, name, behavior="good", version="1", kernel="ok", env_extra=""):
    """An ext4 slot like the pedal's root: /boot/Image, /boot/uInitrd, /boot/armbianEnv.txt."""
    tree = tmp.path("slot-" + name)
    os.makedirs(tree + "/boot", exist_ok=True)
    os.makedirs(tree + "/etc/pso", exist_ok=True)
    open(tree + "/etc/pso/version", "w").write(version + "\n")
    if kernel == "ok":
        shutil.copy(KERNEL, tree + "/boot/Image")
    elif kernel == "garbage":
        open(tree + "/boot/Image", "wb").write(os.urandom(4096))
    if kernel != "none":
        shutil.copy(initrd(tmp, behavior, version), tree + "/boot/uInitrd")
    # The pedal's console is ttyS0; qemu's is ttyAMA0 (the test system also writes there directly).
    open(tree + "/boot/armbianEnv.txt", "w").write(
        "verbosity=1\nconsole=serial\nrootdev=UUID=ignored-by-stage1\nextraargs=console=ttyAMA0 pso.test=%s%s\n"
        % (name, env_extra))
    img = tmp.path("slot-%s.ext4" % name)
    card.ext4_image(img, 96, tree)
    return img


def scripts(tmp, stage1_src=None, name="boot"):
    s0 = tmp.path("stage0.scr")
    card.mkimage_script(os.path.join(BOOTDIR, "stage0.cmd"), s0)
    s1 = tmp.path(name + ".scr")
    card.mkimage_script(stage1_src or os.path.join(BOOTDIR, "boot.cmd"), s1)
    return s0, s1


def make_card(tmp, a=None, b=None, extra_boot=None, stage1=None):
    s0, s1 = scripts(tmp)
    files = {"boot.scr": s0, "pso/boot.scr": stage1 or s1}
    files.update(extra_boot or {})
    out = tmp.path("card.img")
    card.build(out, files, [(a, 100), (b, 100)], data_mib=16, disk_id="0x50534f21")
    return out


def boot(disk, hang_after=25, limit=150):
    """One start in qemu, to its end (power off, reset, or the hang timeout standing in for the watchdog).
    Returns (slot or None, version, cmdline, U-Boot and console output, how it ended)."""
    cmd = ["qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53", "-m", "1024", "-nographic", "-no-reboot",
           "-bios", UBOOT, "-drive", "if=none,file=%s,format=raw,id=hd" % disk, "-device",
           "virtio-blk-device,drive=hd", "-monitor", "none", "-serial", "stdio"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    out, booted_at, end = b"", None, "exit"
    start = time.time()
    while True:
        r, _, _ = select.select([p.stdout], [], [], 1)
        if r:
            chunk = os.read(p.stdout.fileno(), 65536)
            if not chunk:
                break
            out += chunk
            if booted_at is None and b"PSO-TEST HANG" in out:
                booted_at = time.time()
        if p.poll() is not None and not r:
            break
        if booted_at and time.time() - booted_at > 2:
            end = "watchdog"
            break
        if time.time() - start > limit:
            end = "timeout"
            break
    if p.poll() is None:
        p.kill()
    p.wait()
    text = out.decode(errors="replace")
    m = re.search(r"PSO-TEST BOOTED version=(\S+) cmdline: (.*)", text)
    if not m:
        return None, None, "", text, end
    cmdline = m.group(2).strip()
    slot = re.search(r"pso\.slot=(\S+)", cmdline)
    return (slot.group(1) if slot else None), m.group(1), cmdline, text, end


def state(disk):
    return bootstate.read(disk)


def setstate(disk, **kw):
    env = bootstate.read(disk)
    env.update({k: str(v) for k, v in kw.items()})
    bootstate.write(disk, env)


def main():
    global fails
    ap = argparse.ArgumentParser()
    ap.add_argument("-k", default="", help="only tests whose name has this in it")
    args = ap.parse_args()
    for need, what in ((UBOOT, "PSO_UBOOT"), (KERNEL, "PSO_TEST_KERNEL"), (BUSYBOX, "PSO_TEST_BUSYBOX")):
        if not need or not os.path.exists(need):
            sys.exit("%s not set: run eval \"$(scripts/ab-test/setup.sh)\" first" % what)
    tests = [(n[5:], f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        if args.k and args.k not in name:
            continue
        print("-- " + name, flush=True)
        tmp = Tmp()
        try:
            fn(tmp)
        except Exception as e:  # noqa: BLE001
            check("%s ran" % name, False, repr(e))
        finally:
            shutil.rmtree(tmp.dir, ignore_errors=True)
    print("ALL GOOD" if not fails else "%d FAILED" % fails)
    sys.exit(1 if fails else 0)


def test_01_fresh_card(tmp):
    disk = make_card(tmp, slot_image(tmp, "a"))
    check("a fresh card has no boot state", bootstate.read_raw(disk)[0] is None)
    slot, ver, cmdline, text, end = boot(disk)
    check("a fresh card starts slot A", slot == "A", text[-2000:])
    raw, copy = bootstate.read_raw(disk)
    check("U-Boot wrote the state, in the format the pedal reads", raw is not None and copy == 1, str(raw))
    st = state(disk)
    check("the start was counted (A has 2 left)", st["PSO_A_LEFT"] == "2", str(st))
    check("the kernel gets the slot's root by partition, panic=10, the scripts' versions",
          "root=PARTUUID=50534f21-02" in cmdline and "panic=10" in cmdline and "pso.scr=pso/boot.scr" in cmdline
          and "pso.boot=1" in cmdline, cmdline)
    check("armbianEnv.txt of the slot is read (extraargs), its rootdev is not",
          "pso.test=a" in cmdline and "ignored-by-stage1" not in cmdline, cmdline)



def good_start(disk, slot):
    """What the pedal does once a start works: three starts again for that slot."""
    setstate(disk, **{"PSO_%s_LEFT" % slot: 3})


def put_on_trial(disk, slot):
    """What an update does after writing a slot (pso-bootctl trial)."""
    setstate(disk, PSO_ORDER="%s %s" % (slot, bootstate.other(slot)), PSO_TRIAL=slot, **{"PSO_%s_LEFT" % slot: 3})


def starts(disk, n, mark_good=None):
    res = []
    for _ in range(n):
        slot, ver, cmdline, text, end = boot(disk)
        res.append((slot, ver, end, text))
        if slot and mark_good and slot in mark_good:
            good_start(disk, slot)
    return res


def test_02_update_to_b_and_keep_it(tmp):
    disk = make_card(tmp, slot_image(tmp, "a", version="1"), slot_image(tmp, "b", version="2"))
    slot, ver, *_ = boot(disk)
    good_start(disk, "A")
    put_on_trial(disk, "B")
    slot, ver, cmdline, text, end = boot(disk)
    check("after an update the new slot starts (B, version 2)", slot == "B" and ver == "2", text[-1500:])
    st = state(disk)
    check("its start is counted, the trial stays marked for the pedal to check", st["PSO_B_LEFT"] == "2" and st["PSO_TRIAL"] == "B", str(st))
    setstate(disk, PSO_B_LEFT=3, PSO_TRIAL=0)
    slot, ver, *_ = boot(disk)
    check("kept: B starts again", slot == "B")


def fallback_case(tmp, behavior, kernel="ok", name=""):
    disk = make_card(tmp, slot_image(tmp, "a", version="1"), slot_image(tmp, "b", behavior=behavior, version="2", kernel=kernel))
    boot(disk)
    good_start(disk, "A")
    put_on_trial(disk, "B")
    res = starts(disk, 4, mark_good={"A"})
    slots = [r[0] for r in res]
    want_b = [None, None, None] if kernel != "ok" else ["B", "B", "B"]
    check("%s: B is tried three times, then A starts (%s)" % (name, slots), slots == want_b + ["A"], res[-1][3][-1500:])
    st = state(disk)
    check("%s: B has no start left, A is first that still works" % name, st["PSO_B_LEFT"] == "0", str(st))
    return res


def test_03_new_system_crashes(tmp):
    fallback_case(tmp, "crash", name="crashes at start")


def test_04_new_kernel_panics(tmp):
    res = fallback_case(tmp, "panic", name="kernel panic")
    check("a kernel panic restarts the pedal by itself (panic=10)", "Rebooting in 10 seconds" in res[0][3], res[0][3][-800:])


def test_05_new_system_hangs(tmp):
    res = fallback_case(tmp, "hang", name="hangs (watchdog)")
    check("a hang ended by the watchdog counts as a failed start", res[0][2] == "watchdog")


def test_06_broken_kernel(tmp):
    res = fallback_case(tmp, "good", kernel="garbage", name="broken kernel file")
    check("a kernel U-Boot can't start makes it restart, not stop", "did not start" in res[0][3], res[0][3][-1200:])


def test_07_empty_slot_costs_nothing_but_its_tries(tmp):
    disk = make_card(tmp, slot_image(tmp, "a"), None)
    put_on_trial(disk, "B")
    res = starts(disk, 4, mark_good={"A"})
    check("an empty slot B is passed over in the same start: A every time (%s)" % [r[0] for r in res],
          [r[0] for r in res] == ["A"] * 4)
    check("and it used up its tries", state(disk)["PSO_B_LEFT"] == "0", str(state(disk)))


def test_08_first_copy_damaged(tmp):
    disk = make_card(tmp, slot_image(tmp, "a", version="1"), slot_image(tmp, "b", version="2"))
    put_on_trial(disk, "B")
    with open(disk, "r+b") as f:
        f.seek(card.STATE_OFFSETS[0] + 40)
        f.write(b"\xff\x00\xff")
    raw, copy = bootstate.read_raw(disk)
    check("the pedal reads the second copy when the first is damaged", copy == 2 and raw["PSO_ORDER"] == "B A")
    slot, ver, cmdline, text, end = boot(disk)
    check("so does U-Boot: B starts", slot == "B" and "second copy" in text, text[-1200:])
    check("and both copies are whole again", bootstate.read_raw(disk)[1] == 1)


def test_09_both_copies_damaged(tmp):
    disk = make_card(tmp, slot_image(tmp, "a", version="1"), slot_image(tmp, "b", version="2"))
    put_on_trial(disk, "B")
    with open(disk, "r+b") as f:
        for off in card.STATE_OFFSETS:
            f.seek(off + 40)
            f.write(b"\xff\x00\xff")
    slot, ver, cmdline, text, end = boot(disk)
    check("both copies damaged: the defaults, slot A", slot == "A" and "no boot state yet" in text, text[-1200:])


def test_10_foreign_variables_are_not_imported(tmp):
    disk = make_card(tmp, slot_image(tmp, "a"))
    blob = bootstate.encode({"PSO_ORDER": "A B", "PSO_A_LEFT": "3", "bootcmd": "reset", "bootargs": "evil=1",
                             "pso_slot": "B"})
    with open(disk, "r+b") as f:
        for off in card.STATE_OFFSETS:
            f.seek(off)
            f.write(blob)
    slot, ver, cmdline, text, end = boot(disk)
    check("only PSO_ names are taken from the state", slot == "A" and "evil=1" not in cmdline, cmdline)


def stage1_variant(tmp, name, body=None, version=None):
    src = open(os.path.join(BOOTDIR, "boot.cmd")).read()
    if version:
        src = src.replace("setenv pso_boot_version 1", "setenv pso_boot_version %s" % version)
    if body is not None:
        src = body
    path = tmp.path(name + ".cmd")
    open(path, "w").write(src)
    out = tmp.path(name + ".scr")
    card.mkimage_script(path, out)
    return out


def test_11_new_boot_script_on_trial(tmp):
    new = stage1_variant(tmp, "new", version="2")
    disk = make_card(tmp, slot_image(tmp, "a"), extra_boot={"pso/boot-new.scr": new})
    setstate(disk, PSO_SCR_TRY=2)
    slot, ver, cmdline, text, end = boot(disk)
    check("a new boot script on trial is the one used", "pso.scr=pso/boot-new.scr" in cmdline and "pso.boot=2" in cmdline, cmdline)
    check("and its start is counted", state(disk)["PSO_SCR_TRY"] == "1", str(state(disk)))


def test_12_new_boot_script_that_restarts_is_given_up(tmp):
    bad = stage1_variant(tmp, "bad", body="echo broken stage 1\nreset\n")
    disk = make_card(tmp, slot_image(tmp, "a"), extra_boot={"pso/boot-new.scr": bad})
    setstate(disk, PSO_SCR_TRY=2)
    res = starts(disk, 3)
    check("a new boot script that never starts a system: two tries, then the old one (%s)" % [r[0] for r in res],
          [r[0] for r in res] == [None, None, "A"])
    check("the old one is what started it", "pso.scr=pso/boot.scr" in res[2][3])


def test_13_damaged_new_boot_script_is_skipped(tmp):
    new = stage1_variant(tmp, "new", version="2")
    blob = bytearray(open(new, "rb").read())
    blob[200] ^= 0xFF
    open(new, "wb").write(bytes(blob))
    disk = make_card(tmp, slot_image(tmp, "a"), extra_boot={"pso/boot-new.scr": new})
    setstate(disk, PSO_SCR_TRY=2)
    slot, ver, cmdline, text, end = boot(disk)
    check("a damaged script fails its CRC and the good one starts the pedal in the same start",
          slot == "A" and "pso.scr=pso/boot.scr" in cmdline, text[-1500:])


def test_14_new_boot_script_that_returns(tmp):
    ret = stage1_variant(tmp, "ret", body="echo stage 1 that forgot to boot\n")
    disk = make_card(tmp, slot_image(tmp, "a"), extra_boot={"pso/boot-new.scr": ret})
    setstate(disk, PSO_SCR_TRY=2)
    slot, ver, cmdline, text, end = boot(disk)
    check("a script that comes back without starting: the next one, same start", slot == "A" and "pso.scr=pso/boot.scr" in cmdline, text[-1500:])


def test_15_old_copy_when_boot_scr_is_gone(tmp):
    s0, s1 = scripts(tmp)
    out = tmp.path("card.img")
    card.build(out, {"boot.scr": s0, "pso/boot-old.scr": s1}, [(slot_image(tmp, "a"), 100)], data_mib=16, disk_id="0x50534f21")
    slot, ver, cmdline, text, end = boot(out)
    check("pso/boot.scr missing (cut off while being replaced): pso/boot-old.scr starts the pedal",
          slot == "A" and "pso.scr=pso/boot-old.scr" in cmdline, text[-1500:])


def test_16_no_stage1_at_all(tmp):
    s0, _ = scripts(tmp)
    out = tmp.path("card.img")
    card.build(out, {"boot.scr": s0}, [(slot_image(tmp, "a"), 100), (slot_image(tmp, "b"), 100)], data_mib=16, disk_id="0x50534f21")
    slot, ver, cmdline, text, end = boot(out)
    check("no stage-1 script at all: stage 0 starts slot A itself", slot == "A" and "pso.scr=none" in cmdline
          and "root=PARTUUID=50534f21-02" in cmdline, text[-1500:])


def test_17_no_start_left_anywhere(tmp):
    disk = make_card(tmp, slot_image(tmp, "a"), slot_image(tmp, "b"))
    setstate(disk, PSO_ORDER="A B", PSO_A_LEFT=0, PSO_B_LEFT=0)
    slot, *_ = boot(disk)
    st = state(disk)
    check("no slot with a start left: both get three again, A starts", slot == "A" and st["PSO_A_LEFT"] == "2" and st["PSO_B_LEFT"] == "3", str(st))


def test_18_slot_dropped_from_the_order_comes_back(tmp):
    disk = make_card(tmp, slot_image(tmp, "a"), None)
    setstate(disk, PSO_ORDER="B", PSO_A_LEFT=0, PSO_B_LEFT=0)
    slot, *_ = boot(disk)
    st = state(disk)
    check("a slot missing from the order is put back when nothing else works", slot == "A" and st["PSO_ORDER"] == "B A", str(st))


def test_19_go_back_to_the_other_slot(tmp):
    disk = make_card(tmp, slot_image(tmp, "a", version="1"), slot_image(tmp, "b", version="2"))
    put_on_trial(disk, "B")
    boot(disk)
    setstate(disk, PSO_B_LEFT=3, PSO_TRIAL=0)
    put_on_trial(disk, "A")
    slot, ver, *_ = boot(disk)
    check("Go back: the other slot (A, version 1) starts", slot == "A" and ver == "1")


if __name__ == "__main__":
    main()
