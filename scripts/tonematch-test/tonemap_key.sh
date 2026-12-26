#!/bin/bash
# The tone map's key: a hash of what makes a map fit the pedal's code (the tone reading, the renders, the chains'
# plugins and how they are written). Of tonebuild.py only the parts the map uses count (the catalog, knob roles,
# render length, how a chain is rendered and read), not how the builder searches. A published map is used only by
# code with the same key. Which points a map holds (make_tonemap.py, ci_tonemap.sh) is not in it: a better map for
# the same key is a new version of it (tonemap.version), which a pedal takes from the app without a software update.
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
p=userpatches/overlay/rootfs/usr/lib/pso
{
	cat $p/tonematch/tonematch.h $p/tonematch/pso-tonematch.c $p/tonematch/lv2render.c $p/presetgen.py \
		$p/presetgen/plugins.json $p/picks.json scripts/tonematch-test/make_tonemap.py scripts/tonematch-test/ci_tonemap.sh
	# ast.dump's text differs between Python versions: the key is made with 3.12 wherever it exists (as on CI's
	# runners), so a newer python3 here or there doesn't silently stop images from taking the published map
	py=$(command -v python3.12 || command -v python3)
	"$py" - "$p/tonebuild.py" <<'PY'
import ast, sys
src = open(sys.argv[1]).read()
tree = ast.parse(src)
keep_top = {"SECONDS", "knob_roles", "at", "Catalog"}
keep_builder = {"__init__", "_paths", "_render", "score", "tones", "amp_block", "drive_block", "cab_block", "chain"}
for node in tree.body:
    name = getattr(node, "name", None) or (node.targets[0].id if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) else None)
    if name in keep_top:
        print(ast.dump(node))
    elif name == "Builder":
        for f in node.body:
            if getattr(f, "name", None) in keep_builder:
                print(ast.dump(f))
PY
} | sha256sum | cut -c1-16
