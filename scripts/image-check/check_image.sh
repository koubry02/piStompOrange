#!/bin/bash
# Checks a built image without booting it: ownership of system folders and our files, Wi-Fi and
# Bluetooth pieces, services enabled. Reads the root filesystem with debugfs (e2fsprogs), no mount,
# no root needed.
#   scripts/image-check/check_image.sh piStompOrange-v0.1.N-stable-orangepizero3.img.xz
set -euo pipefail
img=${1:?usage: check_image.sh IMAGE.img[.xz]}
repo=$(cd "$(dirname "$0")/../.." && pwd)
work=$(mktemp -d "${TMPDIR:-/tmp}/image-check.XXXXXX")
trap 'rm -rf "$work"' EXIT

cat_img() { if [[ $img == *.xz ]]; then xz -dc "$img"; else cat "$img"; fi || true; }  # true: head closes the pipe early
# The A/B card (docs/UPDATES.md): partition 1 the boot partition (FAT, bootable), partition 2 slot A (ext4).
cat_img | head -c $((16 * 1024 * 1024 + 512)) > "$work/head.bin" || true   # head closes the pipe early
mbr() { od -An -tu"$2" -j$(($1)) -N"$2" "$work/head.bin" | tr -d ' '; }
type1=$(mbr 450 1); boot1=$(mbr 446 1); start1=$(mbr 454 4); size1=$(mbr 458 4)
type2=$(mbr 466 1); start2=$(mbr 470 4); size2=$(mbr 474 4)
[[ $start2 -gt 0 ]] || { echo "no partition table in $img (or not an A/B card)"; exit 1; }
cat_img | tail -c +$((start1 * 512 + 1)) | head -c $((size1 * 512)) > "$work/boot.fat" || true   # head closes the pipe early
cat_img | tail -c +$((start2 * 512 + 1)) | head -c $((size2 * 512)) > "$work/root.ext4" || true   # head closes the pipe early
fs=$work/root.ext4

fails=0
bad() { echo "FAIL: $*"; fails=$((fails + 1)); }

# The card: boot partition first and the only bootable one, at 16 MiB (the boot state sits at 12 and 13 MiB),
# with stage 0 and stage 1; the boot state area blank; slot A ext4; slot B and data made at the first start.
[[ $type1 == 12 && $boot1 == 128 && $start1 == 32768 ]] || bad "partition 1 is not the bootable FAT boot partition at 16 MiB"
[[ $type2 == 131 ]] || bad "partition 2 is not slot A (Linux)"
[[ $(mbr 482 1) == 0 && $(mbr 498 1) == 0 ]] || bad "the card image has more than two partitions"
cmp -s <(head -c $((16 * 1024 * 1024)) "$work/head.bin" | tail -c $((4 * 1024 * 1024))) <(head -c $((4 * 1024 * 1024)) /dev/zero) ||
	bad "the boot state area (12 to 16 MiB) is not blank"
if command -v mdir >/dev/null; then
	files=$(MTOOLS_SKIP_CHECK=1 mdir -i "$work/boot.fat" -b -/ :: 2>/dev/null)
	grep -q '::/boot.scr' <<< "$files" || bad "no stage 0 (/boot.scr) on the boot partition"
	grep -q '::/pso/boot.scr' <<< "$files" || bad "no stage 1 (pso/boot.scr) on the boot partition"
else
	echo "note: mtools missing, the boot partition's files weren't checked"
fi
dbg() { debugfs -R "$1" "$fs" 2>/dev/null; }
exists() { dbg "stat \"$1\"" | grep -q '^Inode:'; }
owner() { dbg "stat $1" | sed -n 's/.*User: *\([0-9]*\).*/\1/p' | head -1; }

# Everything outside /home belongs to root. A copy that keeps the build runner's uid breaks
# systemd's service folders ("unsafe path transition"): no Bluetooth, no hotspot.
paths=(/ /etc /usr /usr/lib /usr/local /usr/local/sbin /var /boot /etc/systemd/system)
# (Live Room's source FLACs are decoded into drums/DRS by fetch_kits.sh and then deleted: not looked for)
while IFS= read -r p; do paths+=("/$p"); done < <(cd "$repo/userpatches/overlay/rootfs" && find . -mindepth 1 -printf '%P\n' |
	grep -v '^usr/share/pso/drums-src' | sort)
mapfile -t paths < <(printf '%s\n' "${paths[@]}" | awk '!seen[$0]++')
for p in "${paths[@]}"; do
	if ! exists "$p"; then bad "missing $p"; continue; fi
	u=$(owner "$p"); [[ $u == 0 ]] || bad "$p owned by uid $u, not root"
done

# Wi-Fi and Bluetooth (UWE5622, Armbian's uwe5622-allwinner extension) and our services.
for p in /usr/lib/systemd/system/aw859a-wifi.service /usr/lib/systemd/system/aw859a-bluetooth.service \
	/usr/sbin/aw859a-bt-attach /usr/libexec/bluetooth/bluetoothd /usr/sbin/NetworkManager /usr/sbin/dnsmasq /usr/sbin/hostapd \
	/usr/local/sbin/pso-hotspot /etc/systemd/system/pso-hotspot.service \
	/lib/firmware/uwe5622/wcnmodem.bin /etc/systemd/system/dbus-org.bluez.service /etc/pso/variant /etc/pso/version \
	/usr/local/bin/pso-tuner /usr/local/bin/pso-meter /usr/local/bin/pso-click /usr/local/bin/pso-looper /usr/local/bin/pso-jam /usr/local/bin/pso-tonematch /usr/local/bin/pso-lv2render \
	/usr/local/bin/pso-demucs /usr/share/pso/models/ggml-model-htdemucs-6s-f16.bin /usr/share/pso/drums/DRS \
	"/usr/share/pso/drums/GMRockKit/Kick-Hard.wav" "/usr/share/pso/drums/Jazzkit/bass/bass22-01.wav" "/usr/share/pso/drums/Fashionbass/bass.txt" /usr/lib/pso/jam/drummer.bin /usr/sbin/sshd; do
	exists "$p" || bad "missing $p"
done
kver=$(dbg "ls -p /lib/modules" | cut -d/ -f6 | grep -v '^\.' | head -1)
for m in unisocwifi/sprdwl_ng.ko tty-sdio/sprdbt_tty.ko unisocwcn/uwe5622_bsp_sdio.ko; do
	exists "/lib/modules/$kver/kernel/drivers/net/wireless/uwe5622/$m" || bad "missing module $m ($kver)"
done
dbg "cat /etc/modules" | grep -qx sprdbt_tty || bad "sprdbt_tty not in /etc/modules"
wants=$(dbg "ls -p /etc/systemd/system/multi-user.target.wants" | cut -d/ -f6)
for s in NetworkManager aw859a-wifi aw859a-bluetooth pso-firstboot pso-network pso-agent pso-tune pso-console jack mod-host mod-ui; do
	grep -qx "$s.service" <<< "$wants" || bad "$s.service not enabled"
done
# The pedal's own files under /home (Armbian drops /home unless INCLUDE_HOME_DIR=yes).
for p in /home/pistomp/data/.pedalboards /home/pistomp/data/user-files /home/pistomp/.lv2/pso-routing.lv2/pso-routing.so \
	/usr/lib/python3/dist-packages/flask /usr/lib/python3/dist-packages/unicategories.py; do
	exists "$p" || bad "missing $p"
done
[[ $(owner /home/pistomp) == 1000 ]] || bad "/home/pistomp not owned by pistomp"
lv2=$(dbg "ls -p /home/pistomp/.lv2" | cut -d/ -f6 | grep -c '\.lv2$')
((lv2 > 20)) || bad "only $lv2 plugin bundles in /home/pistomp/.lv2"
dbg "cat /etc/default/cpufrequtils" | grep -qE '^(MIN|MAX)_SPEED=0' && bad "cpufrequtils caps the CPU (a 0 limit means the lowest speed)"
# The 20 factory presets and Empty, nothing else; the files the NAM preset loads.
pbs=$(dbg "ls -p /home/pistomp/data/.pedalboards" | cut -d/ -f6 | grep -c '\.pedalboard$')
((pbs == 22)) || bad "$pbs presets, not the 20 factory ones, Empty and mod-ui's default"
dbg "cat /home/pistomp/data/.pedalboards/default.pedalboard/default.ttl" | grep -q 'ingen:block' && bad "default.pedalboard is still pi-Stomp's"
exists /home/pistomp/data/.pedalboards/Orange_Crunch.pedalboard/Orange_Crunch.ttl || bad "no factory presets"
for ir in "piStompOrange 2x12" "piStompOrange 1x12 open back" "1960 4x12 SM57" "1960 4x12 U87"; do
	exists "/home/pistomp/data/user-files/Speaker Cabinets IRs/piStompOrange/$ir.wav" || bad "no $ir IR"
done
exists /home/pistomp/data/user-files/"NAM Models/Tone3000/_current.nam" || bad "no default amp for the NAM preset"
exists /home/pistomp/.lv2/neural_amp_modeler.lv2/pso-build.txt || echo "note: NAM is pi-Stomp's build, not the Cortex-A53 one"
exists /etc/sudoers.d/010-pistomp && bad "pistomp still has password-free sudo"
dbg "cat /etc/pso/pso.conf" | grep -q '^PSO_AP_BAND=a' || bad "hotspot not on 5 GHz by default"
dbg "cat /etc/netplan/01-pso.yaml" | grep -q 'renderer: NetworkManager' || bad "netplan does not hand the network to NetworkManager"
# Signed updates: the public key is in the image when CI had PSO_UPDATE_SECRET (PSO_EXPECT_SIGNED=1); the
# private key never is.
if exists /etc/pso/update-key.pem; then
	dbg "cat /etc/pso/update-key.pem" | grep -q 'BEGIN PUBLIC KEY' || bad "update-key.pem is not a public key"
	echo "note: takes signed updates only"
else
	[[ ${PSO_EXPECT_SIGNED:-} == 1 ]] && bad "no update key, but CI had the signing secret"
	echo "note: no update key (updates checked by SHA-256 only)"
fi
dbg "ls -p /etc/pso" | grep -q '/key\.pem/' && bad "a private key in /etc/pso"
dbg "cat /etc/pso/update-key.pem" 2>/dev/null | grep -q 'PRIVATE KEY' && bad "the update key in the image is a private key"

# Bluetooth MIDI controllers (AIRSTEP Kat) need BlueZ built with its MIDI support: a warning, not a failure.
for b in /usr/libexec/bluetooth/bluetoothd /usr/lib/bluetooth/bluetoothd; do
	if exists "$b"; then
		dbg "dump $b $work/bluetoothd" >/dev/null
		grep -qai "03b80e5a-ede8-4b33-a751-6ce34ec4c700" "$work/bluetoothd" \
			|| echo "WARNING: bluetoothd has no MIDI support; Bluetooth MIDI controllers won't connect (USB ones still do)"
		break
	fi
done

# A/B: the root by slot, the data partition, what lays out the card and checks updates at each start.
dbg "cat /etc/fstab" | grep -q '^/dev/root / ext4' || bad "fstab doesn't mount the slot that started as root"
dbg "cat /etc/fstab" | grep -q '^LABEL=pso-data /data ext4' || bad "fstab has no data partition"
for p in /usr/local/sbin/pso-sysupdate /usr/local/sbin/pso-layout /usr/local/sbin/pso-data /usr/lib/pso/boot/boot.scr \
	/usr/lib/pso/boot/stage0.scr /etc/pso/system-version /usr/bin/mcopy /usr/sbin/sfdisk /usr/bin/partx /data; do
	exists "$p" || bad "missing $p"
done
dbg "stat /etc/systemd/system/armbian-resize-filesystem.service" | grep -q 'Type: symlink' ||
	bad "Armbian's resize isn't masked (it would take the whole card)"
dbg "ls -p /etc/systemd/system/sysinit.target.wants" | cut -d/ -f6 | grep -qx pso-bootguard.service || bad "pso-bootguard.service not enabled"
dbg "ls -p /etc/systemd/system/sysinit.target.wants" | cut -d/ -f6 | grep -qx pso-data.service || bad "pso-data.service not enabled"
dbg "ls -p /etc/systemd/system/local-fs.target.wants" | cut -d/ -f6 | grep -qx pso-layout.service || bad "pso-layout.service not enabled"
grep -qx pso-bootcheck.service <<< "$wants" || bad "pso-bootcheck.service not enabled"

if ((fails)); then echo "$fails problem(s) in $img"; exit 1; fi
echo "image OK: $(basename "$img") (kernel $kver)"
