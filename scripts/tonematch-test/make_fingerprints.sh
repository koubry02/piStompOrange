#!/bin/bash
# The factory presets' fingerprints for tone match, from the preset renders (scripts/presets/render: the same dry guitar
# through each preset). Run after a factory preset changes (with the renders made again):
#   bash scripts/tonematch-test/make_fingerprints.sh <renders folder>
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
renders=${1:?usage: make_fingerprints.sh <renders folder>}
tm=$here/../../userpatches/overlay/rootfs/usr/lib/pso/tonematch
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
gcc -O2 -Wall -Wno-unused-function -o "$tmp/pso-tonematch" "$tm/pso-tonematch.c" -ljack -lm
{
	echo "# Factory preset fingerprints (pso-tonematch fingerprint): name | drive bright echo echo_ms room move fill level, then"
	echo "# the guitar's spectrum in third octaves 80 Hz - 8 kHz (dB). Made by scripts/tonematch-test/make_fingerprints.sh."
	for f in "$renders"/[0-9][0-9]\ *.mp3; do
		name=$(basename "$f" .mp3); name=${name:3}
		[[ $name == "Input (dry guitar)" ]] && continue
		ffmpeg -v error -y -i "$f" -ar 48000 -ac 2 -c:a pcm_f32le "$tmp/x.wav"
		"$tmp/pso-tonematch" fingerprint "$tmp/x.wav" "$name"
	done
} > "$tm/fingerprints.txt"
echo "$(grep -vc '^#' "$tm/fingerprints.txt") fingerprints in $tm/fingerprints.txt"
