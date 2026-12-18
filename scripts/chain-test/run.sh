#!/bin/bash
# Usage: run.sh <out-dir>. Needs kotlinc and an org.json jar (JSON_JAR, built from github.com/stleary/JSON-java).
set -e
here=$(cd "$(dirname "$0")" && pwd); src=$here/../../android/app/src/main/java/com/koubry/pistomporange
out=${1:-/tmp/chain}; mkdir -p "$out"
kotlinc -nowarn -cp "$JSON_JAR" "$src/Models.kt" "$src/DemoGraph.kt" "$src/DemoPedal.kt" "$src/ChainPlan.kt" "$here/ChainTest.kt" -d "$out/test.jar" 2>&1 | grep -v "^warning" || true
java -Djava.awt.headless=true -cp "$out/test.jar:$JSON_JAR:$(dirname "$(readlink -f "$(which kotlinc)")")/../lib/kotlin-stdlib.jar" ChainTestKt "$out"
