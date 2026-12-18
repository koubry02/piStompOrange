#!/bin/bash
# Captures the real app (demo pedal) on the running emulator. Usage: screens.sh <outdir> <apk>
set -u
out=$1; apk=$2
mkdir -p "$out"
adb install -r "$apk" >/dev/null
adb shell settings put global window_animation_scale 0
adb shell settings put global transition_animation_scale 0
adb shell settings put global animator_duration_scale 0
adb shell settings put system accelerometer_rotation 0
pkg=com.koubry.pistomporange
shot() {  # name screen [block | tuner | tempo | page:<name>]
	local extra=()
	case ${3:-} in
		"") ;;
		tuner) extra=(--ez tuner true) ;;
		tempo) extra=(--ez tempo true) ;;
		page:*) extra=(--es page "${3#page:}") ;;
		*) extra=(--es select "$3") ;;
	esac
	adb shell wm user-rotation lock "${rot:-0}" >/dev/null 2>&1 || true
	adb shell am start -S -W -n $pkg/.MainActivity --ez demo true --es screen "$2" "${extra[@]}" >/dev/null
	sleep 5
	adb exec-out screencap -p > "$out/$1.png"
	echo "captured $1 ($(stat -c %s "$out/$1.png") bytes)"
}
for rot in 0 1; do
	adb shell wm user-rotation lock $rot >/dev/null 2>&1 || adb shell settings put system user_rotation $rot
	sleep 3
	o=rot$rot
	shot "$o-1-board" Board
	shot "$o-2-board-amp" Board /graph/nam
	shot "$o-3-board-delay" Board /graph/delay
	shot "$o-4-gig" Gig
	shot "$o-5-presets" Presets
	shot "$o-6-amps" Amps
	shot "$o-7-settings" Settings
	shot "$o-8-tuner" Gig tuner
	shot "$o-9-tempo" Board tempo
	shot "$o-10-playalong" Settings page:playalong
	shot "$o-11-latency" Settings page:latency
	shot "$o-12-mixer" Board /graph/mixer
done
adb shell wm user-rotation lock 0 >/dev/null 2>&1 || adb shell settings put system user_rotation 0
adb shell am force-stop $pkg
adb shell pm clear $pkg >/dev/null
adb shell am start -W -n $pkg/.MainActivity >/dev/null; sleep 4
adb shell input keyevent KEYCODE_BACK; sleep 1
adb shell am start -W -n $pkg/.MainActivity >/dev/null; sleep 3
adb exec-out screencap -p > "$out/rot0-0-connect.png"
adb logcat -d -b crash > "$out/crash.log" 2>/dev/null || true
