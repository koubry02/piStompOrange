#!/bin/bash
# The tone map, built natively in CI: Debian trixie on an arm64 runner (the pedal's libraries), the pedal's own plugin
# set and cab IRs, two reference guitars (pi-Stomp's DI recordings). Run inside the container:
#   bash scripts/tonematch-test/ci_tonemap.sh <repo> <lv2plugins.tar.gz> <out tonemap.txt>
set -euo pipefail
repo=$1 tarball=$2 out=$3
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends gcc libc6-dev lv2-dev libjack-jackd2-dev ffmpeg python3 python3-numpy \
	git curl ca-certificates >/dev/null
for p in libfftw3-single3 libsndfile1 libsamplerate0 libzita-convolver4 libzita-resampler1 libfluidsynth3 libgtk2.0-0t64 \
	libcairo2 libpango-1.0-0 libglib2.0-0t64 libx11-6 libgl1 libboost-system1.83.0 libgomp1 libjpeg62-turbo libpng16-16t64 \
	libcurl4t64 libssl3t64 libgsl28 libserd-0-0 libsord-0-0 libsratom-0-0 liblo7 libaubio5 libsoxr0 librubberband2 liblilv-0-0; do
	apt-get install -y -qq --no-install-recommends "$p" >/dev/null 2>&1 || echo "no $p"
done
echo "deb [arch=arm64 trusted=yes] https://treefallsound.github.io/pi-gen-pistomp trixie main" > /etc/apt/sources.list.d/pistomp.list
apt-get update -qq
apt-get install -y -qq --no-install-recommends cabsim-lv2 veja-1960-cab-lv2 >/dev/null || echo "no cabsim / veja packages"
w=$(mktemp -d)
mkdir -p "$w/home"
tar -xzf "$tarball" -C "$w/home"
pso=$repo/userpatches/overlay/rootfs/usr/lib/pso
uf=$w/uf
irs="$uf/Speaker Cabinets IRs/piStompOrange"
mkdir -p "$irs"
python3 - "$pso" "$irs" <<'PY'
import os, shutil, sys
sys.path.insert(0, sys.argv[1])
import cabir, prepare_content as PC
cabir.write(os.path.join(sys.argv[2], "piStompOrange 2x12.wav"))
for name, rel in PC.IRS_1960.items():
    for root in ("/usr/lib/lv2", os.path.expanduser("~/.lv2")):
        src = os.path.join(root, "veja-1960-cab.lv2", "IR", rel)
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(sys.argv[2], name)); break
print(sorted(os.listdir(sys.argv[2])))
PY
git clone -q --depth 1 --recurse-submodules --shallow-submodules https://github.com/TreeFallSound/pi-stomp-user-files "$w/psuf"
refs="$w/psuf/Audio Recordings/Metal Guitar DI.wav,$w/psuf/Audio Recordings/Metal Guitar Drop-C DI.wav"
gcc -O2 -Wno-array-bounds -Wno-stringop-overflow -o "$w/host" "$pso/tonematch/lv2render.c" -ldl -Wl,--no-as-needed -lm
# our own In, Out, Split and Mixer (every chain starts and ends with them)
mkdir -p "$w/ours/pso-routing.lv2"
gcc -O2 -fPIC -shared -o "$w/ours/pso-routing.lv2/pso-routing.so" "$pso/routing/pso-routing.c" -lm
cp "$pso/routing/manifest.ttl" "$pso/routing/pso-routing.ttl" "$w/ours/pso-routing.lv2/"
HOST=$w/host LV2_DIRS="$w/home/.lv2:/usr/lib/lv2:$w/ours" PER=${PER:-120} python3 "$repo/scripts/tonematch-test/make_tonemap.py" "$w/home" "$refs" "$uf"
cp "$pso/tonematch/tonemap.txt" "$out"
wc -l "$out"
