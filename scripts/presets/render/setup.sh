#!/bin/bash
# Sets up the work folder render.py needs, on an x86 Linux machine with qemu-user-static, aarch64-linux-gnu-gcc,
# lv2-dev, ffmpeg, python3 (numpy, rdflib) and git: the pedal's plugin bundle (the same download the image uses),
# an arm64 sysroot from Debian 13 packages, pi-Stomp's DI recordings, one NAM capture, and the offline host.
# Usage: scripts/presets/render/setup.sh <work dir>      then: python3 scripts/presets/render/render.py <work dir> <out>
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../.." && pwd)
w=${1:?work dir}
mkdir -p "$w"/dl "$w"/deb
cd "$w"
if ! gzip -t dl/lv2plugins.tar.gz 2>/dev/null; then
	for i in 1 2 3 4 5; do
		curl -fsSL -A "Mozilla/5.0" -o dl/lv2plugins.tar.gz https://www.treefallsound.com/downloads/lv2plugins.tar.gz || true
		gzip -t dl/lv2plugins.tar.gz 2>/dev/null && break
		sleep 10
	done
fi
bundles=$(python3 -c "
import json
d = json.load(open('$repo/scripts/presets/plugins.json'))
print(' '.join(sorted({'.lv2/' + v['bundle'] for v in d.values() if v.get('bundle') and 'routing' not in v['bundle']} | {'.lv2/veja-1960-cab.lv2'})))")
tar -xzf dl/lv2plugins.tar.gz $bundles
mkdir -p .lv2/pso-routing.lv2
cp "$repo"/userpatches/overlay/rootfs/usr/lib/pso/routing/*.ttl .lv2/pso-routing.lv2/
aarch64-linux-gnu-gcc -O2 -fPIC -shared -o .lv2/pso-routing.lv2/pso-routing.so "$repo/userpatches/overlay/rootfs/usr/lib/pso/routing/pso-routing.c" -lm
[[ -f deb/Packages ]] || { curl -fsS http://deb.debian.org/debian/dists/trixie/main/binary-arm64/Packages.xz -o deb/Packages.xz && xz -df deb/Packages.xz; }
python3 "$here/sysroot.py" deb/Packages sysroot libc6 libstdc++6 libgcc-s1 libfftw3-single3 libfftw3-double3 libsndfile1 \
	libsamplerate0 libexpat1 libfluidsynth3 libzita-resampler1 libzita-convolver4 libfreetype6 >/dev/null
ln -sfn usr/lib sysroot/lib
ln -sf libfluidsynth.so.3 sysroot/usr/lib/aarch64-linux-gnu/libfluidsynth.so.2   # the image's libfluidsynth2-compat
mkdir -p sysroot/home/pistomp && ln -sfn "$w/.lv2" sysroot/home/pistomp/.lv2       # some bundles name this path
[[ -d uf ]] || git clone -q --depth 1 https://github.com/TreeFallSound/pi-stomp-user-files uf
if [[ ! -f "nm/Tim R JCM2000 Crunch.nam" ]]; then
	git clone -q --depth 1 --filter=blob:none --no-checkout https://github.com/pelennor2170/NAM_models.git nm
	git -C nm checkout -q HEAD -- "Tim R JCM2000 Crunch.nam"
fi
mkdir -p tools
aarch64-linux-gnu-gcc -O2 -Wall -Wno-array-bounds -Wno-stringop-overflow -o tools/host "$here/../../../userpatches/overlay/rootfs/usr/lib/pso/tonematch/lv2render.c" -ldl -Wl,--no-as-needed -lm   # libm for every plugin, as mod-host has it
echo "ready: python3 $here/render.py $w <out dir>"
