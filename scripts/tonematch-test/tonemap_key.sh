#!/bin/bash
# The tone map's key: a hash of every file that shapes it (the tone reading, the renders, the builder's chains, the
# plugins, the map maker). A published map is used only by code with the same key.
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
p=userpatches/overlay/rootfs/usr/lib/pso
cat $p/tonematch/tonematch.h $p/tonematch/pso-tonematch.c $p/tonematch/lv2render.c $p/tonebuild.py $p/presetgen.py \
	$p/presetgen/plugins.json $p/picks.json scripts/tonematch-test/make_tonemap.py scripts/tonematch-test/ci_tonemap.sh |
	sha256sum | cut -c1-16
