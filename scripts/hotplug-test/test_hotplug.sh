#!/bin/bash
# Off-board check of pso-audio-restart's hotplug: a fake /proc/asound, a fake systemctl whose "restart
# jack" does what jack-prep does (interface if it's there, else the loopback stand-in).
# Run: bash scripts/hotplug-test/test_hotplug.sh
set -u
SCRIPT="$(cd "$(dirname "$0")/../.." && pwd)/userpatches/overlay/rootfs/usr/local/sbin/pso-audio-restart"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export PSO_ASOUND=$T/asound PSO_RUN=$T/run PSO_CONF=$T/pso.conf PSO_SETTLE=0.3 PSO_SYSTEMCTL=$T/systemctl
mkdir -p "$PSO_ASOUND" "$PSO_RUN/pistomp"
: > "$PSO_CONF"
fails=0

cat > "$T/systemctl" <<'EOS'
#!/bin/bash
[[ $1 == restart && $2 == jack.service ]] || exit 0
echo x >> "$PSO_RUN/restarts"
card=""
for c in "$PSO_ASOUND"/card[0-9]*; do
	[[ -e $c/usbid ]] && grep -qs Capture "$c/stream0" && { card=$(cat "$c/id"); break; }
done
if [[ -n $card ]]; then printf 'BACKEND=alsa\nCARD_ID=%s\n' "$card"; else printf 'BACKEND=loopback\nCARD_ID=%s\n' "${LAST:-Gen}"; fi \
	> "$PSO_RUN/pistomp/jack-backend"
date +%s > "$PSO_RUN/pso-jack-start"
EOS
chmod +x "$T/systemctl"

plug() {   # plug N ID [midi]: a USB card; "midi" has no capture
	mkdir -p "$PSO_ASOUND/card$1"; echo "$2" > "$PSO_ASOUND/card$1/id"; echo 1235:8210 > "$PSO_ASOUND/card$1/usbid"
	if [[ ${3:-} == midi ]]; then : > "$PSO_ASOUND/card$1/stream0"; else printf 'Playback:\n  Channels: 2\nCapture:\n  Channels: 2\n' > "$PSO_ASOUND/card$1/stream0"; fi
	ln -sfn "card$1" "$PSO_ASOUND/$2"
}
unplug() { rm -rf "$PSO_ASOUND/card$1" "$PSO_ASOUND/$2"; }
on() { printf 'BACKEND=%s\nCARD_ID=%s\n' "$1" "$2" > "$PSO_RUN/pistomp/jack-backend"; echo $(( $(date +%s) - 60 )) > "$PSO_RUN/pso-jack-start"; : > "$PSO_RUN/restarts"; }
restarts() { wc -l < "$PSO_RUN/restarts" | tr -d ' '; }
be() { sed -n 's/^BACKEND=//p' "$PSO_RUN/pistomp/jack-backend"; }
expect() { if eval "$1"; then echo "  ok   $2"; else echo "  FAIL $2 (restarts $(restarts), backend $(be))"; fails=$((fails + 1)); fi; }
run() { bash "$SCRIPT" hotplug "$@" > /dev/null; }

echo "== interface plugged in after power-on (audio on the stand-in)"
on loopback Gen; plug 1 Gen; run add controlC1
expect '[[ $(be) == alsa && $(restarts) == 1 ]]' 'audio moves onto it, one restart'

echo "== interface pulled out while playing"
on alsa Gen; unplug 1 Gen; run remove controlC1
expect '[[ $(be) == loopback && $(restarts) == 1 ]]' 'audio goes on the stand-in, one restart'

echo "== JACK noticed first and restarted itself on the stand-in"
on loopback Gen; date +%s > "$PSO_RUN/pso-jack-start"; run remove controlC1
expect '[[ $(be) == loopback && $(restarts) == 1 ]]' 'mod-host and mod-ui restarted along, once'

echo "== plugged back in"
plug 1 Gen; on loopback Gen; run add controlC1
expect '[[ $(be) == alsa && $(restarts) == 1 ]]' 'back on the interface'

echo "== pulled and put back before anything noticed"
on alsa Gen; unplug 1 Gen; plug 1 Gen
run remove controlC1; run add controlC1
expect '[[ $(be) == alsa && $(restarts) == 1 ]]' 'audio restarted on it once (JACK held the dead one)'

echo "== quick unplug and replug, events overlapping"
on alsa Gen; unplug 1 Gen
run remove controlC1 & sleep 0.1; plug 1 Gen; run add controlC1; wait
expect '[[ $(be) == alsa ]]' 'ends on the interface'

echo "== a USB MIDI controller plugged in (no capture)"
on alsa Gen; plug 2 Kat midi; run add controlC2
expect '[[ $(restarts) == 0 ]]' 'with the interface playing: audio left alone'
unplug 2 Kat; run remove controlC2
expect '[[ $(restarts) == 0 ]]' 'MIDI controller pulled out: audio left alone'
unplug 1 Gen; on loopback Gen; plug 2 Kat midi; run add controlC2
expect '[[ $(restarts) == 0 && $(be) == loopback ]]' 'with no interface: no pointless restart'
unplug 2 Kat

echo "== a second interface while one plays"
plug 1 Gen; on alsa Gen; plug 3 Other; run add controlC3
expect '[[ $(restarts) == 0 ]]' 'audio stays on the first one'
unplug 3 Other

echo "== boot: udev events before audio started"
rm -f "$PSO_RUN/pistomp/jack-backend"; : > "$PSO_RUN/restarts"; run add controlC1
expect '[[ $(restarts) == 0 ]]' 'nothing restarted; audio picks the interface itself'

echo "== interface named in pso.conf"
echo 'PSO_AUDIO_DEVICE="Other"' > "$PSO_CONF"; on loopback Other; plug 3 Other; run add controlC3
expect '[[ $(restarts) == 1 ]]' 'the named one plugged in: audio moves onto it'
: > "$PSO_CONF"

echo "== Bluetooth audio's device (pso-bt-alsa): its volume control on a card that is there"
BT=$(cd "$(dirname "$0")/../.." && pwd)/userpatches/overlay/rootfs/usr/local/sbin/pso-bt-alsa
export PSO_ASOUND_CONF=$T/asound.conf PSO_BT_CARD_FILE=$T/bt-card
rm -rf "$PSO_ASOUND"/*; plug 1 Gen
bash "$BT" Gen > /dev/null
expect 'grep -q "card \"Gen\"" "$PSO_ASOUND_CONF" && [[ $(cat "$PSO_BT_CARD_FILE") == Gen ]]' 'the interface there: the volume control on it'
unplug 1 Gen; mkdir -p "$PSO_ASOUND/card0"; echo Loopback > "$PSO_ASOUND/card0/id"; ln -sfn card0 "$PSO_ASOUND/Loopback"
bash "$BT" Gen > /dev/null
expect 'grep -q "card \"Loopback\"" "$PSO_ASOUND_CONF"' 'the interface gone: on the card that is there (it would not open on a missing one)'
rm -rf "$PSO_ASOUND"/*
bash "$BT" Gen > /dev/null
expect '! grep -q softvol "$PSO_ASOUND_CONF" && grep -q "pcm.pso_bt {" "$PSO_ASOUND_CONF" && [[ ! -e $PSO_BT_CARD_FILE ]]' 'no card at all: still a device, without the volume control'
expect 'grep -q "system:playback_1" "$PSO_ASOUND_CONF"' 'it plays into the pedal outputs'

[[ $fails == 0 ]] && echo "ALL GOOD" || echo "$fails FAILURES"
exit $(( fails > 0 ))
