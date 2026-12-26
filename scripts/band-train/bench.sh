#!/bin/bash
# A trained beat network, scored the way the pedal runs it: exported to C, built into band-test/new_eval.c (jam/beat.h
# and jam/beatnet.h), run on real takes it never trained on.
#   bench.sh MODEL.pt OUT_DIR --idmt DIR [--gset DIR] [--kinds comp,solo]
set -e
here=$(cd "$(dirname "$0")" && pwd)
model=$1; out=$2; shift 2
mkdir -p "$out"
python3 "$here/train_beat.py" export "$model" "$out/beatnet_model.h"
gcc -O2 -Wall -I"$out" -o "$out/new_eval" "$here/../band-test/new_eval.c" -lm
python3 "$here/../band-test/eval_tempo.py" "$out/new_eval" "$@"
