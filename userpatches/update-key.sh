#!/bin/bash
# CI only (not copied into the image): the Ed25519 key for signed pedal updates, made from the repository
# secret PSO_UPDATE_SECRET. The same secret always gives the same key, so nothing else has to be stored.
#   update-key.sh SECRET DIR   ->  DIR/key.pem (private), DIR/pub.pem (public)
set -euo pipefail
secret=$1 dir=$2
mkdir -p "$dir" && chmod 700 "$dir"
seed=$(printf %s "$secret" | sha256sum | cut -c1-64)
# PKCS#8 wrapping of a raw Ed25519 seed.
python3 -c "import sys; sys.stdout.buffer.write(bytes.fromhex('302e020100300506032b657004220420' + sys.argv[1]))" "$seed" > "$dir/key.der"
openssl pkey -inform DER -in "$dir/key.der" -out "$dir/key.pem"
openssl pkey -in "$dir/key.pem" -pubout -out "$dir/pub.pem"
rm -f "$dir/key.der"
