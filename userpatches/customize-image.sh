#!/bin/bash
# piStompOrange image customization. Armbian runs this inside the target rootfs (chroot).
# Arguments from Armbian: RELEASE LINUXFAMILY BOARD BUILD_DESKTOP ARCH
set -Eeuo pipefail
trap 'echo "customize-image.sh failed at line $LINENO: $BASH_COMMAND" >&2' ERR

OVERLAY=/tmp/overlay
VARIANT="$(cat "$OVERLAY/pso-variant" 2>/dev/null || echo stable)"
PSO_VERSION="$(cat "$OVERLAY/pso-version" 2>/dev/null || echo dev)"
USER_NAME=pistomp
HOME_DIR=/home/$USER_NAME
DATA=$HOME_DIR/data
export DEBIAN_FRONTEND=noninteractive
APT=(apt-get -y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold --no-install-recommends)

echo "=== piStompOrange $PSO_VERSION ($VARIANT) on $3 / $1"

# ---------------------------------------------------------------- packages
# The MOD stack (jack2, mod-host, mod-ui) comes prebuilt for arm64 Debian 13 from the
# pi-Stomp project. The repo is unsigned upstream, hence trusted=yes.
echo "deb [arch=arm64 trusted=yes] https://treefallsound.github.io/pi-gen-pistomp trixie main" \
	> /etc/apt/sources.list.d/pistomp.list
apt-get update

"${APT[@]}" install \
	network-manager dnsmasq-base hostapd avahi-daemon libnss-mdns iptables \
	bluez rfkill python3 python3-dbus python3-gi python3-websocket \
	alsa-utils usbutils iw git curl ca-certificates sudo psmisc htop rsync unzip file openssh-server openssl \
	mtools dosfstools e2fsprogs fdisk \
	jack-example-tools liblilv-0-0 rtirq-init \
	bluez-alsa-utils libasound2-plugins

# Runtime libraries the factory plugin set links against. Tolerant: one renamed package
# must not sink the build; anything still missing is listed after the plugins unpack.
for p in python3-lilv python3-liblo python3-rtmidi python3-mido libfftw3-single3 libsndfile1 \
	libsamplerate0 libzita-convolver4 libzita-resampler1 libfluidsynth3 libgtk2.0-0t64 \
	libcairo2 libpango-1.0-0 libglib2.0-0t64 libx11-6 libgl1 libboost-system1.83.0 \
	libgomp1 libsamplerate0 libjpeg62-turbo libpng16-16t64 libcurl4t64 libssl3t64 libgsl28 \
	libserd-0-0 libsord-0-0 libsratom-0-0 liblo7 libaubio5 libsoxr0 librubberband2; do
	"${APT[@]}" install "$p" >/dev/null 2>&1 || echo "library package $p unavailable" >&2
done

# browsepy (file manager) needs Flask from Debian; unicategories is our stand-in in the overlay.
"${APT[@]}" install jack2-pistomp hylia mod-host-pistomp mod-midi-merger mod-ui browsepy python3-flask \
	cabsim-lv2 veja-1960-cab-lv2 veja-bass-cab-lv2

# Optional extras: do not fail the image if one disappears upstream.
for p in libfluidsynth2-compat sfizz-pistomp fluidsynth-headless jack-capture; do
	"${APT[@]}" install "$p" || echo "optional package $p not installed" >&2
done

# ---------------------------------------------------------------- users
if ! id "$USER_NAME" >/dev/null 2>&1; then
	if getent passwd 1000 >/dev/null; then useradd -m -s /bin/bash "$USER_NAME"; else useradd -m -u 1000 -s /bin/bash "$USER_NAME"; fi
fi
echo "$USER_NAME:pistomp" | chpasswd
echo "root:pistomp" | chpasswd
for g in audio sudo netdev bluetooth plugdev dialout video; do getent group "$g" >/dev/null && usermod -aG "$g" "$USER_NAME"; done
getent group jack >/dev/null || addgroup --system jack
id jack >/dev/null 2>&1 || adduser --system --no-create-home --ingroup jack jack
usermod -aG jack "$USER_NAME"; usermod -aG jack root; usermod -aG audio jack
# No password-free sudo: nothing we install calls sudo (mod-ui runs as root, the rest as jack or pistomp;
# pistomp-audio's IRQ helper, the only user of sudo in pi-Stomp's packages, is not installed). SSH takes keys only.
rm -f /etc/sudoers.d/010-pistomp
# Headless: skip Armbian's interactive first-login wizard.
rm -f /root/.not_logged_in_yet

# ---------------------------------------------------------------- our files
# Owned by root: plain cp -a keeps the build runner's uid (1001) and put it on /, /etc and /usr.
# systemd then refuses to create service folders below them ("unsafe path transition"), and
# bluetoothd, tmpfiles and friends fail at boot: no Bluetooth, no hotspot.
cp -a --no-preserve=ownership "$OVERLAY/rootfs/." /
chown root:root /
(cd "$OVERLAY/rootfs" && find . -mindepth 1 -printf '/%P\0') | xargs -0 chown -h root:root
chmod 755 /usr/local/sbin/pso-* /usr/lib/pso/*.py
# A/B card (docs/UPDATES.md): the shared data partition is mounted here; Armbian's resize of the root partition
# would take the whole card, pso-layout makes slot B and the data partition instead.
mkdir -p /data
systemctl mask armbian-resize-filesystem.service 2>/dev/null || true
echo "$VARIANT" > /etc/pso/variant
echo "$PSO_VERSION" > /etc/pso/version

# ---------------------------------------------------------------- data: plugins, boards, files
mkdir -p "$DATA/config" "$DATA/keys" /usr/mod/scripts
git clone --depth 1 https://github.com/TreeFallSound/pi-stomp-pedalboards "$DATA/.pedalboards"
rm -rf "$DATA/.pedalboards/.git"
ln -sfn "$DATA/.pedalboards" "$HOME_DIR/.pedalboards"
git clone --depth 1 --recurse-submodules --shallow-submodules \
	https://github.com/TreeFallSound/pi-stomp-user-files "$DATA/user-files"
find "$DATA/user-files" -name .git -prune -exec rm -rf {} +
mkdir -p "$DATA/user-files/NAM Models/Tone3000"

# Jam drum kits (Hydrogen's and drum_sklad's, at fixed commits; only the samples kits.txt uses, about 30 MB).
# docs/JAM.md lists them with their licences.
"${APT[@]}" install flac
bash /usr/lib/pso/jam/fetch_kits.sh /usr/share/pso/drums
rm -rf /usr/share/pso/drums-src                  # Live Room's FLACs, now decoded into drums/DRS
bash /usr/lib/pso/jam/fetch_bass.sh /usr/share/pso/drums
apt-get -y purge flac >/dev/null 2>&1 || true

# Factory LV2 plugin set used by pi-Stomp (aarch64, runs on Cortex-A53).
if [[ -f $OVERLAY/lv2plugins.tar.gz ]]; then
	cp "$OVERLAY/lv2plugins.tar.gz" /tmp/lv2plugins.tar.gz
else
	curl -fL --retry 5 -A "Mozilla/5.0" -o /tmp/lv2plugins.tar.gz https://www.treefallsound.com/downloads/lv2plugins.tar.gz
fi
gzip -t /tmp/lv2plugins.tar.gz
excl=(--anchored)
for bundle in /usr/lib/lv2/*/; do
	so=$(find "$bundle" -name '*.so' -print -quit 2>/dev/null || true)
	[[ -n $so ]] && dpkg -S "$so" >/dev/null 2>&1 && excl+=(--exclude=".lv2/$(basename "$bundle")" --exclude=".lv2/$(basename "$bundle")/*")
done
tar "${excl[@]}" -zxf /tmp/lv2plugins.tar.gz -C "$HOME_DIR"/
rm -f /tmp/lv2plugins.tar.gz
ln -sfn "$HOME_DIR/.lv2" "$DATA/.lv2"
# Neural Amp Modeler built for the Cortex-A53 in CI (newer: NAM A2 captures, Quality knob). Same plugin URI,
# so every board keeps working; without it the image keeps pi-Stomp's older build.
if [[ -f $OVERLAY/pso-plugins.tar.gz ]] && gzip -t "$OVERLAY/pso-plugins.tar.gz"; then
	rm -rf "$HOME_DIR/.lv2/neural_amp_modeler.lv2"
	tar -zxf "$OVERLAY/pso-plugins.tar.gz" -C "$HOME_DIR/.lv2/" --no-same-owner
	echo "NAM: $(cat "$HOME_DIR/.lv2/neural_amp_modeler.lv2/pso-build.txt" 2>/dev/null)"
else
	echo "NAM: pi-Stomp's build (no Cortex-A53 build in this image)"
fi
echo "LV2 bundles: $(ls "$HOME_DIR/.lv2" | wc -l)"
missing=$(find "$HOME_DIR/.lv2" /usr/lib/lv2 -name '*.so' -exec ldd {} \; 2>/dev/null | awk '/not found/{print $1}' | sort -u)
[[ -z $missing ]] && echo "All plugin libraries resolved" || { echo "PLUGIN LIBS NOT FOUND:"; echo "$missing"; }

# Tuner and metronome: tiny JACK clients, compiled here (no compiler left in the image).
"${APT[@]}" install gcc libc6-dev lv2-dev
gcc -O2 -o /usr/local/bin/pso-tuner /usr/lib/pso/pso-tuner.c -ljack -lm
gcc -O2 -o /usr/local/bin/pso-meter /usr/lib/pso/pso-meter.c -ljack -lm
gcc -O2 -o /usr/local/bin/pso-click /usr/lib/pso/pso-click.c -ljack -lm
# The looper: a JACK client of its own, so loops play on through preset changes.
gcc -O2 -o /usr/local/bin/pso-looper /usr/lib/pso/looper/pso-looper.c -ljack -lm -lpthread
# Jam: drums and bass that follow the player (also its own JACK client).
gcc -O2 -o /usr/local/bin/pso-jam /usr/lib/pso/jam/pso-jam.c -ljack -lm
# Tone match: reading a guitar's tone, recording, the offline LV2 host the tone builder renders with.
gcc -O2 -o /usr/local/bin/pso-tonematch /usr/lib/pso/tonematch/pso-tonematch.c -ljack -lm
gcc -O2 -Wno-array-bounds -Wno-stringop-overflow -o /usr/local/bin/pso-lv2render /usr/lib/pso/tonematch/lv2render.c -ldl \
	-Wl,--no-as-needed -lm
# The guitar separator (HT-Demucs 6 stems, MIT): demucs.cpp at a fixed commit with our patch (half the memory), for the
# Cortex-A53 with OpenBLAS; its weights (52 MB). Tone match works without them (from the mix), so a failure here only
# says so.
DEMUCS_REF=4edae497a114de1ccb17ac9b4a2b8fc0144714d7
DEMUCS_MODEL_SHA=09704f4ceae204e56e77d5eefd6ac71d7275be81fd507e6913371d59abcee856
if "${APT[@]}" install g++ make cmake libopenblas-dev >/dev/null; then    # make: cmake's "Unix Makefiles" need it
	dsrc=$(mktemp -d)
	if git clone -q --recurse-submodules --shallow-submodules https://github.com/sevagh/demucs.cpp "$dsrc" &&
		git -C "$dsrc" checkout -q "$DEMUCS_REF" && git -C "$dsrc" submodule update -q --init --recursive &&
		git -C "$dsrc" apply /usr/lib/pso/tonematch/demucs-cpp-blocks.patch; then
		sed -i 's/-march=native/-mcpu=cortex-a53/' "$dsrc/CMakeLists.txt"
		cmake -S "$dsrc" -B "$dsrc/build" -DCMAKE_BUILD_TYPE=Release -DUSE_OPENBLAS=ON >/dev/null &&
			cmake --build "$dsrc/build" --target demucs.cpp.main -j"$(nproc)" >/dev/null &&
			install -m 755 "$dsrc/build/demucs.cpp.main" /usr/local/bin/pso-demucs || echo "pso-demucs: build failed" >&2
	fi
	rm -rf "$dsrc"
	apt-get -y purge g++ make cmake libopenblas-dev >/dev/null 2>&1 || true
	"${APT[@]}" install libopenblas0 libgomp1 >/dev/null 2>&1 || true
fi
mkdir -p /usr/share/pso/models
model=/usr/share/pso/models/ggml-model-htdemucs-6s-f16.bin
for try in 1 2 3 4; do
	curl -fsSL -o "$model" "https://huggingface.co/datasets/Retrobear/demucs.cpp/resolve/main/ggml-model-htdemucs-6s-f16.bin" &&
		[[ $(sha256sum "$model" | cut -d' ' -f1) == "$DEMUCS_MODEL_SHA" ]] && break
	rm -f "$model"; sleep $((try * 30))
done
[[ -f $model ]] || echo "the guitar separator's weights didn't download: tone match works from the mix" >&2
# Split and Mixer blocks for parallel lanes (our own LV2 bundle, next to the other plugins).
install -d "$HOME_DIR/.lv2/pso-routing.lv2"
gcc -O2 -fPIC -shared -o "$HOME_DIR/.lv2/pso-routing.lv2/pso-routing.so" /usr/lib/pso/routing/pso-routing.c -lm
cp /usr/lib/pso/routing/manifest.ttl /usr/lib/pso/routing/pso-routing.ttl "$HOME_DIR/.lv2/pso-routing.lv2/"
chown -R pistomp:pistomp "$HOME_DIR/.lv2/pso-routing.lv2"
apt-get -y purge gcc lv2-dev >/dev/null 2>&1 || true
apt-get -y autoremove --purge >/dev/null 2>&1 || true

# Tune the factory content for this board (NAM forced to A2-Lite, light A1 models, banks).
python3 /usr/lib/pso/prepare_content.py --home "$HOME_DIR"

chown -R "$USER_NAME:$USER_NAME" "$HOME_DIR"
chown -R "$USER_NAME:$USER_NAME" /opt/pistomp 2>/dev/null || true

# ---------------------------------------------------------------- system tuning
# Network: NetworkManager owns everything (Ethernet DHCP, hotspot, client Wi-Fi).
rm -f /etc/netplan/*.yaml 2>/dev/null || true
if [[ -d /etc/netplan ]]; then
	printf 'network:\n  version: 2\n  renderer: NetworkManager\n' > /etc/netplan/01-pso.yaml
	chmod 600 /etc/netplan/01-pso.yaml
fi
systemctl disable systemd-networkd.service systemd-networkd-wait-online.service 2>/dev/null || true
systemctl enable NetworkManager.service

# Kernel command line: threaded IRQs (no-op on RT, where they always are).
if [[ -f /boot/armbianEnv.txt ]]; then
	if grep -q '^extraargs=' /boot/armbianEnv.txt; then
		sed -i 's/^extraargs=\(.*\)$/extraargs=\1 threadirqs usbcore.autosuspend=-1/' /boot/armbianEnv.txt
	else
		echo "extraargs=threadirqs usbcore.autosuspend=-1" >> /boot/armbianEnv.txt
	fi
	grep -q '^verbosity=' /boot/armbianEnv.txt && sed -i 's/^verbosity=.*/verbosity=1/' /boot/armbianEnv.txt
fi

# CPU: fixed at the top frequency, no ramp-up stalls. No MIN_SPEED/MAX_SPEED: cpufrequtils hands 0 on as a
# limit and the kernel clamps it to the lowest step (480 MHz on the H618), and NAM then misses every deadline.
# pso-tune also sets each core's ceiling to the chip's own top speed (1416 or 1512 MHz by speed bin).
cat > /etc/default/cpufrequtils <<-EOF
	ENABLE=true
	GOVERNOR=performance
EOF

# Fewer SD card writes; journal lives in RAM.
mkdir -p /etc/systemd/journald.conf.d
printf '[Journal]\nStorage=volatile\nRuntimeMaxUse=24M\n' > /etc/systemd/journald.conf.d/pso.conf

# Things a pedal does not need. The second line is boot time: nothing here waits for the network to be
# "online", there is no desktop, the console keeps the default keymap and font, and the journal (in RAM)
# replaces rsyslog. Settings, Startup time in the app shows what is left. hostapd.service: the hotspot
# runs as pso-hotspot.service, started by pso-network.
for s in unattended-upgrades.service apt-daily.timer apt-daily-upgrade.timer man-db.timer \
	e2scrub_all.timer fstrim.timer armbian-firstrun-config.service motd-news.timer \
	ModemManager.service wpa_supplicant@wlan0.service \
	NetworkManager-wait-online.service systemd-networkd-wait-online.service rsyslog.service \
	keyboard-setup.service console-setup.service armbian-desktop-switch.service armbian-firstrun-gui.service \
	armbian-hardware-monitor.service e2scrub_reap.service hostapd.service; do
	systemctl disable "$s" 2>/dev/null || true
	systemctl mask "$s" 2>/dev/null || true
done

if [[ $VARIANT == rt ]]; then
	sed -i 's/^#\?RTIRQ_NAME_LIST=.*/RTIRQ_NAME_LIST="snd usb ehci ohci musb"/' /etc/default/rtirq
	sed -i 's/^#\?RTIRQ_PRIO_HIGH=.*/RTIRQ_PRIO_HIGH=90/' /etc/default/rtirq
	systemctl enable rtirq.service 2>/dev/null || true
else
	systemctl disable rtirq.service 2>/dev/null || true
fi

systemctl enable jack.service mod-host.service mod-ui.service browsepy.service \
	pso-firstboot.service pso-tune.service pso-network.service pso-agent.service \
	pso-latency.service pso-console.service pso-update-verify.service avahi-daemon.service \
	pso-layout.service pso-data.service pso-bootguard.service pso-bootcheck.service
# Bluetooth: shows up as a loudspeaker for phone audio, re-pairs without prompts.
if [[ -f /etc/bluetooth/main.conf ]]; then
	sed -i 's/^#\?\s*Class\s*=.*/Class = 0x240414/; s/^#\?\s*JustWorksRepairing\s*=.*/JustWorksRepairing = always/; s/^#\?\s*DiscoverableTimeout\s*=.*/DiscoverableTimeout = 0/' /etc/bluetooth/main.conf
	grep -q '^Class' /etc/bluetooth/main.conf || sed -i 's/^\[General\]/[General]\nClass = 0x240414/' /etc/bluetooth/main.conf
fi
systemctl disable bluealsa.service bluealsa-aplay.service bluealsad.service 2>/dev/null || true
systemctl enable pso-bluealsa.service pso-btsink.service
systemctl enable aw859a-wifi.service aw859a-bluetooth.service bluetooth.service 2>/dev/null || true
# The board LEDs show the pedal's state (pso-agent, leds.py). Armbian's save/restore of LED triggers
# would bring back the last pattern at the next boot, before the agent knows anything.
systemctl disable armbian-led-state.service 2>/dev/null || true
rm -f /etc/armbian-leds.conf

# ---------------------------------------------------------------- cleanup
apt-get clean
rm -rf /var/lib/apt/lists/* /var/cache/apt/*.bin /root/.cache
find /tmp -mindepth 1 -maxdepth 1 ! -name overlay ! -name customize-image.sh -exec rm -rf {} + 2>/dev/null || true

# ---------------------------------------------------------------- ownership check
# Fail the build if a system folder or one of our files does not belong to root.
wrong=$( { stat -c '%u %n' / /etc /usr /usr/lib /usr/local /var /boot
	# (files the build removed again, such as Live Room's source FLACs once decoded, are skipped)
	(cd "$OVERLAY/rootfs" && find . -mindepth 1 -printf '/%P\0') | while IFS= read -r -d '' f; do
		if [[ -e $f || -L $f ]]; then stat -c '%u %n' "$f"; fi
	done; } | awk '$1 != 0')
if [[ -n $wrong ]]; then echo "not owned by root:" >&2; echo "$wrong" >&2; exit 1; fi
echo "=== piStompOrange customization done"
