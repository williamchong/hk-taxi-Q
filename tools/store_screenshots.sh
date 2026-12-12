#!/usr/bin/env bash
# Take the App Store and Google Play screenshots from the game itself.
#
#   tools/store_screenshots.sh [--compose]
#
# Six scenes in each language the game speaks, at the two sizes App Store
# Connect asks for, into fastlane/screenshots/<locale>/ — which `fastlane ios
# metadata` uploads — and at Play's 16:9 phone size with Play's feature graphic
# into fastlane/screenshots_play/<locale>/, which `fastlane android metadata`
# uploads. They are renders of the generated city, so they are build output and
# gitignored like it.
#
# Each scene shows one thing the game does and says so above the frame:
# tools/caption_screenshot.py sets the scene's line from
# fastlane/screenshot_captions.json in the menu's own faces. `--compose` sets
# the captions again over the frames the last run kept in build/store/raw/,
# for a change of wording: no window, nothing captured.
#
# A phone frame is drawn at 2868x1320 with the touch controls and a handset's
# insets; Android's at 1920x1080 with none, as the preset does not draw edge to
# edge. A 2732x2048 window does not fit this screen, so the iPad frame is
# drawn at 2048x1536 and scaled up.
#
# Needs a window, and the machine left alone while it runs: the game takes the
# focus for every scene. A scene whose capture stalls is tried three times.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-$ROOT/.venv/bin/python}"
DRIVE="$ROOT/.claude/skills/run-hk-taxi-q/drive.sh"
RAW="$ROOT/build/store/raw"
SHOTS="$ROOT/fastlane/screenshots"
PLAY="$ROOT/fastlane/screenshots_play"

# name | the frame's time | the run
SCENES=(
	"1_hennessy|5|--spawn-fare=wan_chai/f_016 --seconds=6 --hold=accelerate@0.5+5.5"
	"2_drift|3.7|--seconds=6 --hold=accelerate@0.3+5.7 --hold=steer_right@3.0+1.5 --hold=handbrake@3.0+1.5"
	"3_shift|3|--mode=shift --spawn-fare=wan_chai/f_018 --seconds=6 --hold=accelerate@0.5+5.5"
	"4_harbour|5|--seconds=6 --hold=accelerate@0.5+5.5"
	"5_night|3|--time-of-day=0.95 --spawn-fare=wan_chai/f_017 --seconds=6 --hold=accelerate@0.5+5.5"
	"6_menu|2|--menu=on --seconds=3"
)
# The feature graphic's frame: the first scene's, once, with no HUD, so both
# languages share it. 2048x1000 is Play's 1024x500 twice over.
FEATURE_WINDOW="2048x1000"
# App Store locale | the game's language | Play locale
LOCALES=("en-US|en|en-US" "zh-Hant|zh|zh-HK")
# device | window | insets | uploaded size
DEVICES=(
	"iphone|2868x1320|214,0,214,63|2868x1320"
	"ipad|2048x1536|0,0,0,0|2732x2048"
	"android|1920x1080|0,0,0,0|1920x1080"
)

COMPOSE=0
case "$*" in
"") rm -rf "$RAW" ;;
--compose) COMPOSE=1 ;;
*)
	echo "usage: tools/store_screenshots.sh [--compose]" >&2
	exit 2
	;;
esac
rm -rf "$SHOTS" "$PLAY"

# drive.sh's run of one frame into $out, tried three times; under --compose the
# frame the last run kept. Sets $frame; fails with no frame.
capture() {
	local out="$1" at="$2" run="$3"
	shift 3
	local run_args
	# drive.sh names a frame by its time.
	frame="$out/$(printf 't%05.2f' "$at").png"
	mkdir -p "$out"
	read -r -a run_args <<<"$run"
	if [[ "$COMPOSE" -eq 1 ]]; then
		[[ -f "$frame" ]] && return 0
	else
		for _ in 1 2 3; do
			if "$DRIVE" "${run_args[@]}" --shots="$at" "$@" --debug-view=off \
				--out="$out" >"$out.log" 2>&1; then
				return 0
			fi
		done
	fi
	echo "$out has no frame; see $out.log" >&2
	return 1
}

for locale in "${LOCALES[@]}"; do
	IFS='|' read -r store_locale lang play_locale <<<"$locale"
	mkdir -p "$SHOTS/$store_locale" "$PLAY/$play_locale"
	for device in "${DEVICES[@]}"; do
		IFS='|' read -r device_name window insets size <<<"$device"
		for scene in "${SCENES[@]}"; do
			IFS='|' read -r name at run <<<"$scene"
			out="$RAW/$store_locale/$device_name/$name"
			capture "$out" "$at" "$run" --lang="$lang" --window="$window" \
				--safe-area="$insets" --touch=on --fare-seed=7
			if [[ "$device_name" == android ]]; then
				shot="$PLAY/$play_locale/phone_$name.jpg"
			else
				shot="$SHOTS/$store_locale/${device_name}_$name.jpg"
			fi
			"$PYTHON" "$ROOT/tools/caption_screenshot.py" "$frame" \
				"$shot" --size "$size" --scene "$name" --lang "$lang"
			echo "${shot#"$ROOT/fastlane/"}"
		done
	done
done

IFS='|' read -r name at run <<<"${SCENES[0]}"
capture "$RAW/feature/$name" "$at" "$run" --window="$FEATURE_WINDOW" --hud=off --fare-seed=7
for locale in "${LOCALES[@]}"; do
	IFS='|' read -r _ lang play_locale <<<"$locale"
	shot="$PLAY/$play_locale/featureGraphic.png"
	"$PYTHON" "$ROOT/tools/feature_graphic.py" "$frame" "$shot" --lang "$lang"
	echo "${shot#"$ROOT/fastlane/"}"
done
