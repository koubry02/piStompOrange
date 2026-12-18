#!/bin/bash
# Off-phone check of the Board's lanes (android/chaintest): the demo pedal through every lane edit, each
# result laid out with planChain and checked; one PNG per step in android/chaintest/build/chain.
set -eo pipefail
cd "$(dirname "$0")/../../android"
./gradlew --console=plain :chaintest:test -Pverbose "$@" 2>&1 | grep -vE '^(> Task|Picked up|$)'
echo "PNGs: $(pwd)/chaintest/build/chain"
