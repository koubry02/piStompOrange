#!/bin/bash
# Fetches the band's recorded bass at a fixed commit and puts the notes it plays in <dest>/Fashionbass (16-bit mono,
# trimmed): Karoryfer's Fashionbass (CC0 1.0), a Killer KB-Simmony bass played with the fingers, recorded direct from
# its neck pickup. Needs git and python3. Used by customize-image.sh and the update build, next to fetch_kits.sh.
# Run: fetch_bass.sh <dest>
set -euo pipefail
dest=${1:?usage: fetch_bass.sh <dest>}
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
FASHIONBASS_REF=0703973b300a6bacb837602be9b588ab64732a72
src=$(mktemp -d)
trap 'rm -rf "$src"' EXIT
for try in 1 2 3; do
	rm -rf "$src/fb"
	git clone -q --filter=blob:none --no-checkout https://github.com/sfzinstruments/karoryfer.fashionbass.git "$src/fb" &&
		git -C "$src/fb" checkout -q "$FASHIONBASS_REF" -- fashionbass_clean.sfz LICENSE readme.txt &&
		files=$(python3 "$here/install_bass.py" --list "$src/fb/fashionbass_clean.sfz") &&
		(cd "$src/fb" && echo "$files" | tr '\n' '\0' | xargs -0 git checkout -q "$FASHIONBASS_REF" --) &&
		break
	((try < 3)) || { echo "fetch_bass: the bass repository can't be reached" >&2; exit 1; }
	sleep $((try * 10))
done
python3 "$here/install_bass.py" "$src/fb/fashionbass_clean.sfz" "$dest/Fashionbass"
