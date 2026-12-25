#!/bin/bash
# Builds the NAM bench in several ways (compiler, flags, NeuralAudio options) and runs each on the same models:
# how fast, and how far its output is from the plugin's current build (the first one). Runs on arm64 Debian 13
# (CI: .github/workflows/bench.yml). Usage: run.sh <neural-amp-modeler-lv2 checkout> <models dir> <out dir>
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
src=$1 models=$2 out=$3
mkdir -p "$out"
cpu=${BENCH_CPU-"-mcpu=cortex-a53 -mtune=cortex-a53"}
# name | C++ compiler | flags | cmake options
variants=(
	"current|g++|$cpu|-DDEFAULT_QUALITY_SCALE=0.25"
	"lto|g++|$cpu -flto=auto|-DDEFAULT_QUALITY_SCALE=0.25"
	"clang|clang++|$cpu|-DDEFAULT_QUALITY_SCALE=0.25"
	"clang-lto|clang++|$cpu -flto|-DDEFAULT_QUALITY_SCALE=0.25"
	"frames128|g++|$cpu|-DDEFAULT_QUALITY_SCALE=0.25 -DWAVENET_FRAMES=128"
	"frames32|g++|$cpu|-DDEFAULT_QUALITY_SCALE=0.25 -DWAVENET_FRAMES=32"
	"multiframe8|g++|$cpu|-DDEFAULT_QUALITY_SCALE=0.25 -DMULTIFRAME_8X8_CONVOLUTION=8"
	"multiframe2|g++|$cpu|-DDEFAULT_QUALITY_SCALE=0.25 -DMULTIFRAME_8X8_CONVOLUTION=2"
	"inline-gemm|g++|$cpu|-DDEFAULT_QUALITY_SCALE=0.25 -DNAM_USE_INLINE_GEMM=ON"
	"fast-math|g++|$cpu -ffast-math|-DDEFAULT_QUALITY_SCALE=0.25"
	"no-plt|g++|$cpu -fno-plt -fno-semantic-interposition|-DDEFAULT_QUALITY_SCALE=0.25"
)
# model file | quality scale
runs=()
for m in "$models"/*.nam; do
	runs+=("$m|1.0")
	grep -q '"version": "0.6\|"version":"0.6\|a2' <<<"$(basename "$m")" && runs+=("$m|0.25")
done
summary="$out/summary.md"
echo "| build | model | quality | x real time | % of a core | diff from current |" > "$summary"
echo "|---|---|---|---|---|---|" >> "$summary"
for v in "${variants[@]}"; do
	IFS='|' read -r name cxx flags opts <<<"$v"
	b="$out/build-$name"
	cc=${cxx/++/}; [[ $cc == g ]] && cc=gcc
	if ! { CC=$cc CXX=$cxx cmake -S "$here" -B "$b" -DCMAKE_BUILD_TYPE=Release -DNAM_SRC="$src" \
		-DCMAKE_CXX_FLAGS="$flags" -DCMAKE_C_FLAGS="$flags" $opts >"$b.log" 2>&1 &&
		cmake --build "$b" -j"$(nproc)" >>"$b.log" 2>&1; }; then
		echo "| $name | build failed | | | | |" >> "$summary"; tail -5 "$b.log"; continue
	fi
	for r in "${runs[@]}"; do
		IFS='|' read -r m q <<<"$r"
		tag="$(basename "$m" .nam)-$q"
		line=$("$b/bench" "$m" "$q" "$out/$name-$tag.f32" 2>&1 | tail -1)
		xrt=$(sed -n 's/.*: \([0-9.]*\)x real time.*/\1/p' <<<"$line")
		pct=$(sed -n 's/.*, \([0-9.]*\)% of a core.*/\1/p' <<<"$line")
		diff=$(python3 - "$out/current-$tag.f32" "$out/$name-$tag.f32" <<'PY'
import sys, numpy as np
a, b = (np.fromfile(f, np.float32) for f in sys.argv[1:3])
if len(a) != len(b) or not len(a): print("n/a"); sys.exit()
d = np.abs(a.astype(np.float64) - b); ref = np.sqrt(np.mean(a.astype(np.float64) ** 2)) + 1e-30
print("identical" if d.max() == 0 else "max %.1f dB, rms %.1f dB below signal" % (20 * np.log10(d.max() + 1e-30), 20 * np.log10(ref / (np.sqrt(np.mean(d ** 2)) + 1e-30))))
PY
)
		echo "| $name | $(basename "$m" .nam) | $q | ${xrt:-?} | ${pct:-?} | $diff |" | tee -a "$summary"
	done
done
