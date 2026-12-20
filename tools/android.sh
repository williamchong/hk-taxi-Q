#!/usr/bin/env bash
# Build the signed Android App Bundle for Google Play.
#
#   GODOT_ANDROID_KEYSTORE_RELEASE_PATH=<upload.keystore> \
#   GODOT_ANDROID_KEYSTORE_RELEASE_USER=<alias> \
#   GODOT_ANDROID_KEYSTORE_RELEASE_PASSWORD=<password> \
#   tools/android.sh [<version code>]
#
# Writes build/android/hk-taxi-Q.aab, signed with the upload key; Play App
# Signing re-signs it for players. The three variables are Godot's own and
# never live in export_presets.cfg (docs/ARCHITECTURE.md); they can live in
# fastlane/.env, which git ignores (tools/local_env.sh). The version name is
# the project's config/version; the version code defaults to minutes since the
# Unix epoch, which only ever rises and stays under Play's 2,100,000,000 for
# millennia. The preset is edited for the length of the export and put back.
#
# The Gradle template is installed into game/android/ (ignored) when missing or
# from another Godot version.

set -euo pipefail

GODOT="${GODOT:-/Applications/Godot.app/Contents/MacOS/Godot}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PRESETS="$ROOT/game/export_presets.cfg"
OUT="$ROOT/build/android"
AAB="$OUT/hk-taxi-Q.aab"

# shellcheck source=tools/local_env.sh
source "$ROOT/tools/local_env.sh"

for var in GODOT_ANDROID_KEYSTORE_RELEASE_PATH GODOT_ANDROID_KEYSTORE_RELEASE_USER; do
	if [[ -z "${!var:-}" ]]; then
		echo "$var is not set: see the head of $0" >&2
		exit 1
	fi
done
if [[ ! -f "$GODOT_ANDROID_KEYSTORE_RELEASE_PATH" ]]; then
	echo "no keystore at $GODOT_ANDROID_KEYSTORE_RELEASE_PATH" >&2
	exit 1
fi

VERSION_CODE="${1:-$(($(date -u +%s) / 60))}"
if ! [[ "$VERSION_CODE" =~ ^[1-9][0-9]*$ ]] || ((VERSION_CODE > 2100000000)); then
	echo "version code must be a whole number from 1 to 2100000000: $VERSION_CODE" >&2
	exit 1
fi
VERSION="$(sed -n 's|^config/version="\(.*\)"|\1|p' "$ROOT/game/project.godot")"
if [[ -z "$VERSION" ]]; then
	echo "game/project.godot names no config/version" >&2
	exit 1
fi

# The password may stay in the macOS Keychain: the generic password whose
# service is $ANDROID_KEYSTORE_KEYCHAIN_ITEM, read when none is given. Asked for
# last, so a refused argument never raises a Keychain prompt.
if [[ -z "${GODOT_ANDROID_KEYSTORE_RELEASE_PASSWORD:-}" && -n "${ANDROID_KEYSTORE_KEYCHAIN_ITEM:-}" ]]; then
	if ! GODOT_ANDROID_KEYSTORE_RELEASE_PASSWORD="$(security find-generic-password \
		-s "$ANDROID_KEYSTORE_KEYCHAIN_ITEM" -w)"; then
		echo "no Keychain password under $ANDROID_KEYSTORE_KEYCHAIN_ITEM" >&2
		exit 1
	fi
	export GODOT_ANDROID_KEYSTORE_RELEASE_PASSWORD
fi
if [[ -z "${GODOT_ANDROID_KEYSTORE_RELEASE_PASSWORD:-}" ]]; then
	echo "GODOT_ANDROID_KEYSTORE_RELEASE_PASSWORD is not set: see the head of $0" >&2
	exit 1
fi

BACKUP=""
restore_presets() {
	if [[ -n "$BACKUP" ]]; then
		cp "$BACKUP" "$PRESETS"
		rm -f "$BACKUP"
		BACKUP=""
	fi
}
# The build's id for Analytics' $app_build (Q278): the version code, as
# tools/ios.sh stamps the store build number.
STAMP="$ROOT/game/build_stamp.json"
trap 'restore_presets; rm -f "$STAMP"' EXIT
trap 'exit 130' INT TERM
printf '{"build": "%s"}\n' "$VERSION_CODE" >"$STAMP"

echo "==> export $VERSION ($VERSION_CODE)"
BACKUP="$(mktemp)"
cp "$PRESETS" "$BACKUP"
# Only the Android preset has a version/code line.
if ! grep -q '^version/code=1$' "$PRESETS"; then
	echo "the Android preset no longer has the version/code=1 line this script sets" >&2
	exit 1
fi
sed -i '' -e "s|^version/code=1$|version/code=$VERSION_CODE|" "$PRESETS"

mkdir -p "$OUT"
rm -f "$AAB"
# `4.7.2.stable.official.ed1daf0bf` -> `4.7.2.stable`, the template's .build_version.
GODOT_VERSION="$("$GODOT" --version | sed -E 's/^([0-9]+\.[0-9]+(\.[0-9]+)?\.[a-z]+[0-9]*)\..*/\1/')"
install=()
if [[ "$(cat "$ROOT/game/android/.build_version" 2>/dev/null)" != "$GODOT_VERSION" ]]; then
	install=(--install-android-build-template)
fi
# No shader baker on Android yet (docs/ARCHITECTURE.md), so --headless loses nothing.
"$GODOT" --headless --path "$ROOT/game" ${install[@]+"${install[@]}"} \
	--export-release "Android" "$AAB" >"$OUT/export.log" 2>&1 || true
restore_presets

# Godot exits 0 on an export that wrote nothing.
if [[ ! -f "$AAB" ]]; then
	grep -E "ERROR|FAILURE|error:" "$OUT/export.log" >&2 || true
	echo "no bundle was written; see $OUT/export.log" >&2
	exit 1
fi
if ! jarsigner -verify "$AAB" >/dev/null 2>&1; then
	echo "the bundle is not signed; see $OUT/export.log" >&2
	exit 1
fi
echo "    $AAB ($(du -h "$AAB" | cut -f1 | tr -d ' ')), version $VERSION ($VERSION_CODE)"
