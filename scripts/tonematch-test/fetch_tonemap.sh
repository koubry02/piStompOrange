#!/bin/bash
# Puts the published tone map (the "tonemap" release, made by .github/workflows/tonemap.yml) into <dir> when it was
# made from this same tone code (tonemap_key.sh); else the map in the repository stays. Needs gh and GH_TOKEN.
set -u
dir=${1:?usage: fetch_tonemap.sh <dir>}
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
key=$(bash "$here/tonemap_key.sh")
tmp=$(mktemp -d)
if gh release download tonemap -p 'tonemap.txt.gz' -p 'tonemap.key' -D "$tmp" 2>/dev/null; then
	if [[ $(cat "$tmp/tonemap.key") == "$key" ]]; then
		gunzip -c "$tmp/tonemap.txt.gz" > "$dir/tonemap.txt" && echo "tone map: the published one ($(grep -vc '^#' "$dir/tonemap.txt") points)"
	else
		echo "tone map: the published one is from other tone code ($(cat "$tmp/tonemap.key"), this is $key): the repository's stays"
	fi
else
	echo "tone map: none published yet: the repository's stays"
fi
rm -rf "$tmp"
