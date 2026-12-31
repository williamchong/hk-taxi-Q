#!/usr/bin/env bash
# Record the landing site's clips and stills from the game itself.
#
#   tools/site_media.sh [name...]
#
# Each clip is a scripted drive written out by Godot's movie writer
# (`--write-movie`, every frame rendered, 30 a second) and encoded to an H.264
# MP4 with a poster frame; each still is one drive.sh frame. No WebM beside the
# MP4: a VP9 one came out larger (Q334). They land in site/public/media/, which
# IS committed: the site is built on a runner that has no city (CI never runs
# the ETL), so unlike the store screenshots these renders cannot be build
# output there. With names, only those are made; with none, the icon and the
# share cards are made too.
#
# Needs a window, the synced city, ffmpeg, ImageMagick, and the machine left
# alone while it runs: the game takes the focus for every scene.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GODOT="${GODOT:-godot}"
SKILL="$ROOT/.claude/skills/run-hk-taxi-q"
RAW="$ROOT/build/site/raw"
MEDIA="$ROOT/site/public/media"
WINDOW="1920x1080"
# What drive.sh pins for a run that does not name them, and a frame with no
# debug overlay. A clip launches the driver directly, so it says them itself.
PINS="--debug-view=off --menu=off --lang=en --camera-view=near"

# name | seconds kept | seconds skipped from the start | the run
CLIPS=(
	"hero|12|2|--hud=off --spawn-fare=wan_chai/f_016 --autopilot=fares --day-cycle=off"
	"shift|12|1|--mode=shift --spawn-fare=wan_chai/f_018 --autopilot=fares --fare-seed=7 --day-cycle=off"
	"drift|4|1.8|--day-cycle=off --hold=accelerate@0.3+5.7 --hold=steer_right@3.0+1.5 --hold=handbrake@3.0+1.5"
	"city|9|2.5|--hud=off --scene=res://scenes/dev/city_preview.tscn --time-of-day=0.86 --camera=440,125,733 --camera-to=720,135,753 --look=520,45,1193"
	"night|10|2|--hud=off --time-of-day=0.95 --spawn-fare=wan_chai/f_017 --autopilot=fares --day-cycle=off"
)
# name | the frame's time | the run
STILLS=(
	"street_day|5|--hud=off --time-of-day=0.174 --spawn-fare=wan_chai/f_016 --seconds=6 --hold=accelerate@0.5+5.5 --traffic=off --trams=off"
	"street_night|5|--hud=off --time-of-day=0.95 --spawn-fare=wan_chai/f_016 --seconds=6 --hold=accelerate@0.5+5.5 --traffic=off --trams=off"
)

wanted() {
	[[ $# -eq 1 ]] && return 0
	local name="$1" pick
	shift
	for pick in "$@"; do [[ "$pick" == "$name" ]] && return 0; done
	return 1
}

# A name nothing answers to would make nothing and exit 0.
for pick in "$@"; do
	printf '%s\n' "${CLIPS[@]}" "${STILLS[@]}" | grep -q "^$pick|" || {
		echo "no clip or still named '$pick'" >&2
		exit 2
	}
done

mkdir -p "$RAW" "$MEDIA"

for clip in "${CLIPS[@]}"; do
	IFS='|' read -r name keep skip run <<<"$clip"
	wanted "$name" "$@" || continue
	read -r -a run_args <<<"$PINS $run"
	avi="$RAW/$name.avi"
	seconds="$(awk "BEGIN { print $keep + $skip }")"
	# Godot's exit code says little (drive.sh has the story), so the log decides;
	# tried three times, as a capture stalls now and then.
	for _ in 1 2 3; do
		"$GODOT" --resolution "$WINDOW" --write-movie "$avi" --fixed-fps 30 \
			--path "$ROOT/game" --script "$SKILL/driver.gd" -- "${run_args[@]}" \
			--seconds="$seconds" --shots="$skip" --out="$RAW/$name" >"$RAW/$name.log" 2>&1 || true
		grep -q 'DRIVER OK' "$RAW/$name.log" && break
	done
	grep -q 'DRIVER OK' "$RAW/$name.log" || {
		echo "$name did not drive; see $RAW/$name.log" >&2
		exit 1
	}
	cut=(-ss "$skip" -t "$keep" -i "$avi" -an -vf "scale=1280:-2")
	ffmpeg -v error -y "${cut[@]}" -c:v libx264 -preset veryslow -crf 27 \
		-pix_fmt yuv420p -movflags +faststart "$MEDIA/$name.mp4"
	# The poster is fetched with the page whether or not the clip ever plays, so
	# it is the clip's size and a WebP: a third of the full-size JPG.
	# Through ImageMagick: Homebrew's ffmpeg is built without a WebP encoder.
	ffmpeg -v error -ss "$skip" -i "$avi" -frames:v 1 -vf "scale=1280:-2" \
		-c:v png -f image2pipe - | magick - -quality 78 "$MEDIA/$name.webp"
	echo "media/$name.mp4"
done

for still in "${STILLS[@]}"; do
	IFS='|' read -r name at run <<<"$still"
	wanted "$name" "$@" || continue
	read -r -a run_args <<<"$run"
	out="$RAW/$name"
	frame="$out/$(printf 't%05.2f' "$at").png"
	# Cleared first, so a run that draws nothing cannot hand back the last
	# run's frame; tried three times, as a capture stalls now and then.
	rm -rf "$out"
	for _ in 1 2 3; do
		"$SKILL/drive.sh" "${run_args[@]}" --shots="$at" --debug-view=off \
			--window="$WINDOW" --out="$out" >"$out.log" 2>&1 && break
	done
	[[ -f "$frame" ]] || {
		echo "$name has no frame; see $out.log" >&2
		exit 1
	}
	ffmpeg -v error -y -i "$frame" -q:v 2 "$MEDIA/$name.jpg"
	echo "media/$name.jpg"
done

# The icon, and the card a shared link shows: the authored icon and the Play
# feature graphic tools/store_screenshots.sh draws, when that has been run.
if [[ $# -eq 0 ]]; then
	icon="$ROOT/game/assets/authored/icon/icon.png"
	magick "$icon" -define icon:auto-resize=48,32,16 "$ROOT/site/public/favicon.ico"
	magick "$icon" -resize 192x192 -strip "$ROOT/site/public/icon-192.png"
	magick "$icon" -resize 180x180 -background black -alpha remove -strip "$ROOT/site/public/apple-touch-icon.png"
	magick "$icon" -resize 360x360 -quality 88 "$MEDIA/icon.webp"
	for card in "en-US|en" "zh-HK|zh-hant"; do
		IFS='|' read -r play_locale code <<<"$card"
		graphic="$ROOT/fastlane/screenshots_play/$play_locale/featureGraphic.png"
		if [[ -f "$graphic" ]]; then
			magick "$graphic" -quality 86 "$MEDIA/og-$code.jpg"
		else
			echo "no $graphic: og-$code.jpg left as it is" >&2
		fi
	done
fi
