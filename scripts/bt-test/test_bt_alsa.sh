#!/bin/bash
# The ALSA device Bluetooth audio plays into (pso-bt-alsa's pso_bt), for real: a JACK server (dummy driver), the
# device as the pedal writes it with no sound card for the volume control, and something playing through it, as
# bluealsa-aplay does: its JACK ports must appear and feed system:playback_1/2. Needs jackd, aplay and the ALSA JACK
# plugin (libasound2-plugins); skips without them. Run: bash scripts/bt-test/test_bt_alsa.sh
set -u
for b in jackd aplay jack_lsp; do command -v $b >/dev/null || { echo "SKIPPED (no $b)"; exit 0; }; done
ls /usr/lib/*/alsa-lib/libasound_module_pcm_jack.so >/dev/null 2>&1 || { echo "SKIPPED (no ALSA JACK plugin)"; exit 0; }
T=$(mktemp -d)
BT=$(cd "$(dirname "$0")/../.." && pwd)/userpatches/overlay/rootfs/usr/local/sbin/pso-bt-alsa
export JACK_DEFAULT_SERVER=pso-bt-$$ JACK_NO_AUDIO_RESERVATION=1 JACK_NO_START_SERVER=1
jackd -n "$JACK_DEFAULT_SERVER" -d dummy -r 48000 -p 128 -P 2 -C 2 >/dev/null 2>&1 & J=$!
trap 'kill $J 2>/dev/null; rm -rf "$T"' EXIT
sleep 1.5
fails=0
expect() { if eval "$1"; then echo "  ok   $2"; else echo "  FAIL $2"; fails=$((fails + 1)); fi; }
mkdir -p "$T/asound"
mkdir -p "$T/home"; PSO_ASOUND=$T/asound PSO_ASOUND_CONF=$T/home/.asoundrc PSO_BT_CARD_FILE=$T/card bash "$BT" Gen >/dev/null
HOME=$T/home timeout 6 aplay -q -D pso_bt -t raw -f S16_LE -r 44100 -c 2 -d 3 /dev/urandom 2>"$T/err" & P=$!
sleep 1.5
lsp=$(jack_lsp -c 2>/dev/null)
expect 'grep -q "^pso-bt:" <<<"$lsp"' "the player shows up in JACK as pso-bt (44.1 kHz into a 48 kHz server)"
expect 'awk "/^pso-bt:out_000/{f=1;next} /^[^ ]/{f=0} f && /system:playback_1/{ok=1} END{exit !ok}" <<<"$lsp"' "it feeds Out 1"
expect 'awk "/^pso-bt:out_001/{f=1;next} /^[^ ]/{f=0} f && /system:playback_2/{ok=1} END{exit !ok}" <<<"$lsp"' "and Out 2"
wait $P; rc=$?
expect '[[ $rc == 0 ]]' "it plays to the end ($(tr '\n' ' ' < "$T/err"))"
# the agent knows it by the same name
expect 'python3 -c "import re,sys; sys.exit(0 if re.search(r\"^(pso-bt|bluealsa-aplay|alsa-jack)[^:\\n]*:\", sys.argv[1], re.M) else 1)" "$lsp"' "the agent's check finds it"
HOME=$T/home timeout 4 aplay -q -D pso_bt_plain -t raw -f S16_LE -r 48000 -c 2 -d 1 /dev/zero
expect '[[ $? == 0 ]]' "the plain fallback device opens too"
[[ $fails == 0 ]] && echo "ALL GOOD" || echo "$fails FAILURES"
exit $(( fails > 0 ))
