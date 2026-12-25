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
# First partition from the MBR (Armbian: one ext4 partition).
start=$(cat_img | head -c 512 | od -An -tu4 -j454 -N4 | tr -d ' ')
[[ $start -gt 0 ]] || { echo "no partition table in $img"; exit 1; }
cat_img | tail -c +$((start * 512 + 1)) > "$work/root.ext4"
fs=$work/root.ext4

fails=0
bad() { echo "FAIL: $*"; fails=$((fails + 1)); }
dbg() { debugfs -R "$1" "$fs" 2>/dev/null; }
exists() { dbg "stat \"$1\"" | grep -q '^Inode:'; }
owner() { dbg "stat $1" | sed -n 's/.*User: *\([0-9]*\).*/\1/p' | head -1; }

# Everything outside /home belongs to root. A copy that keeps the build runner's uid breaks
# systemd's service folders ("unsafe path transition"): no Bluetooth, no hotspot.
paths=(/ /etc /usr /usr/lib /usr/local /usr/local/sbin /var /boot /etc/systemd/system)
while IFS= read -r p; do paths+=("/$p"); done < <(cd "$repo/userpatches/overlay/rootfs" && find . -mindepth 1 -printf '%P\n' | sort)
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
	"/usr/share/pso/drums/GMRockKit/Kick-Hard.wav" "/usr/share/pso/drums/Jazzkit/bass/bass22-01.wav" /usr/lib/pso/jam/drummer.bin /usr/sbin/sshd; do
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
for ir in "piStompOrange 2x12" "1960 4x12 SM57" "1960 4x12 U87"; do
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

if ((fails)); then echo "$fails problem(s) in $img"; exit 1; fi
echo "image OK: $(basename "$img") (kernel $kver)"
