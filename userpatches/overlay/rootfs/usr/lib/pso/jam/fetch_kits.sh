#!/bin/bash
# Fetches the Jam drum kits at fixed commits and puts the samples kits.txt uses in <dest> (16-bit, trimmed):
# Hydrogen's GMRockKit and TR808EmulationKit (GPL-2.0-or-later) and drum_sklad's Jazzkit, Sixties Rock, Sixties
# Basic and Drumulator (public domain); and Live Room, DrumGizmo's DRSKit mixed to stereo (CC BY 4.0), which is in
# the repository as FLAC. Needs git, flac and python3. Used by customize-image.sh and the update build.
# Run: fetch_kits.sh <dest>
set -euo pipefail
dest=${1:?usage: fetch_kits.sh <dest>}
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
HYDROGEN_REF=37f04a83c27ea17f66bb5fbede012acb3dc74ba1
SKLAD_REF=415577b8f662123fd63497892f121270a2112091
src=$(mktemp -d)
trap 'rm -rf "$src"' EXIT
for try in 1 2 3; do
	rm -rf "$src/hydrogen" "$src/drum_sklad"
	git clone -q --filter=blob:none --no-checkout https://github.com/hydrogen-music/hydrogen.git "$src/hydrogen" &&
		git -C "$src/hydrogen" checkout -q "$HYDROGEN_REF" -- data/drumkits/GMRockKit data/drumkits/TR808EmulationKit COPYING &&
		git clone -q --filter=blob:none --no-checkout https://github.com/psemiletov/drum_sklad.git "$src/drum_sklad" &&
		git -C "$src/drum_sklad" checkout -q "$SKLAD_REF" -- Jazzkit "Sixties Rock" "Sixties Basic" Drumulator LICENSE README.md &&
		break
	((try < 3)) || { echo "fetch_kits: the kit repositories can't be reached" >&2; exit 1; }
	sleep $((try * 10))
done
cp "$src/hydrogen/COPYING" "$src/hydrogen/data/drumkits/COPYING"
# Live Room (DRSKit mixed to stereo) is in the repository as FLAC (install_kits.py decodes it)
python3 "$here/install_kits.py" "$here/kits.txt" "$dest" "$src/hydrogen/data/drumkits" "$src/drum_sklad" \
	"$here/../../../share/pso/drums-src"
