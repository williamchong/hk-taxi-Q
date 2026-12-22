#!/usr/bin/env bash
# Run every Godot-side check, and fail if any of them fails.
#
#   tools/check.sh
#
# Exists because none of these checks can fail on their own. Godot exits 0 no
# matter what: 0 when a script fails to parse, 0 when a GDScript warning is
# treated as an error, 0 when --import cannot compile a dependency. quit(1) in
# a verify tool only runs if that tool parsed, which is exactly the case a
# parse error rules out — dea1f36 fixed one route to that failure and promoting
# warnings to errors opened another. So stderr is the signal, and this script
# is the only thing that turns it into an exit code.
#
# Expects the repo-root venv the README creates, and godot on PATH. Override
# with GODOT= / GDFORMAT= if yours live elsewhere, and VERIFY_GENERATED=0 if
# there is no built city to check.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GODOT="${GODOT:-godot}"
GDFORMAT="${GDFORMAT:-$ROOT/.venv/bin/gdformat}"

# Every Godot run is time-limited. A GDScript error can leave a run that never
# exits (an unused variable promoted to an error, a --script run on a
# class_name script), and an unbounded hang is a check.sh that never says FAIL.
# Exit 124 is the limit, and judge_godot names it. Override with
# GODOT_TIMEOUT=<whole seconds>. Applied through a wrapper (below, beside $POOL),
# so the pooled `bash -c` jobs, which take Godot as `$0`, get it too.
GODOT_TIMEOUT="${GODOT_TIMEOUT:-900}"

# The verify tools assert facts about generated assets, which are build output —
# absent from a fresh clone until the ETL has run and been synced. Set
# VERIFY_GENERATED=0 where there is no city to check; CI does, because building
# one there means downloading 320 MB from a government server on every push. The
# skip is announced, never silent: a check that reported nothing because it had
# nothing to look at is the exact failure this script exists to turn into an
# exit code.
#
# Compared as a string, and only an exact 0 skips. `((VERIFY_GENERATED))` was
# the obvious form and is a trapdoor: under `set -u`, VERIFY_GENERATED=true dies
# mid-run with `unbound variable` and still exits 0, while =1x reports "value
# too great for base", takes the skip branch, and prints "All checks passed".
# Both are the false green this whole script exists to prevent. Anything
# unrecognised therefore runs the checks.
VERIFY_GENERATED="${VERIFY_GENERATED:-1}"

# VERIFY_TRAFFIC=0 leaves out verify_traffic alone, per region and joined, and
# runs every other tool. Its drives are most of this script's length (measured:
# 144 s of a 183 s run), and a change nowhere near the traffic need not wait on
# them while it is being worked on. It is for iterating, never for marking work
# done: the skip is announced after the other tools' results, and the last line
# of the run says so again. Only an exact 0 skips, as above.
VERIFY_TRAFFIC="${VERIFY_TRAFFIC:-1}"
VERIFY_TOOLS=(
	verify_city verify_tiles verify_road_surface verify_road_graph verify_city_streamer
	verify_spawn verify_landmarks verify_fence verify_tramway verify_arrows verify_boxjunctions verify_crossings
	verify_stopmarks verify_paint_merge
	verify_roadtext
	verify_stops
	verify_railings verify_signs verify_roadmarks verify_lamps verify_fares verify_water
	verify_parked verify_trees verify_planters verify_paths verify_signboards verify_direction_signs verify_backdrop verify_signals verify_traffic verify_trams
)

# The verify tools that need no built region, so they run whatever
# VERIFY_GENERATED says. Most grade the taxi, which is a committed authored asset
# plus its tuning: verify_beam_budget builds its own stub rigs, and
# verify_vehicle instantiates taxi_tyre.tscn. Grouping them with the generated-asset
# tools above would skip them exactly where they are cheapest to run: CI builds
# no region, so these are the only runtime contracts it can check at all.
#
# verify_hud (which also builds the Hud itself, and runs again under each HUD
# flag after this list) is here for a sharper version of that reason: what it protects is
# P2-4's future screen space, and P2-4 is exactly the kind of work that lands on
# a branch where nobody has built a city.
#
# verify_input is here for the sharpest version of it: P0-3b has no handset, so
# until it lands that tool is the only thing that exercises the touch scheme at
# all. Gating it on a built region would mean the input path went unchecked on
# exactly the branches where input work happens.
#
# verify_authored is here because its subject is committed: the Blender-exported
# fixture under assets/authored/fixtures/ and what the importer does with it
# (P5-10). A branch with no city is exactly where a hand-made asset arrives.
#
# verify_menu is here because what it holds is a licence term, not a frame: the
# credits screen's wording (hard rule 6, LICENSING.md) and the menu's two
# languages are committed tuning, and a clone with no city is where a wording
# edit is most likely to land.
#
# verify_day_cycle is here because its subject is committed tuning too: the rig
# scene, its cycle and the clock (Q160). What it holds is that the DAY writes
# nothing — the promise every scripted daylight frame rests on.
#
# verify_music is here because its subject is committed too: the music's table
# and its files (Q246). What it holds is what no frame shows — the beds'
# shares round the day, and the combo's layers at each count.
ALWAYS_TOOLS=(
	verify_beam_budget verify_vehicle verify_mesh_contract verify_hud verify_input verify_look
	verify_authored verify_menu verify_day_cycle verify_perf_recorder verify_music
)

# Tuning resources and scenes that carry no sidecar .md, and are allowed not
# to. The `tuning` step below fails anything else without one, so the default
# is inverted: a new .tres has to explain itself or be named here deliberately.
# Reasons are given, because an unexplained exemption is how a list like this
# rots into a way of silencing the check.
#
#   camera.tres       Q98 is three commits old and its argument is still in the
#                     decision entry rather than in the file.
#   handling.tres     Its rationale is in handling_profile.gd's field docs and
#                     Q50-Q89; the tyre model's table has its sidecar (tyre.md).
#   golden_hour.tres  clean_daylight.tres carries the comparison for both rigs.
#   streaming.tres    Three numbers, all of them in ARCHITECTURE.md's budget.
#   greybox.tscn      A P0-5 harness that predates the convention.
UNDOCUMENTED_OK=(
	game/tuning/camera.tres
	game/tuning/handling.tres
	game/tuning/golden_hour.tres
	game/tuning/streaming.tres
	game/scenes/dev/greybox.tscn
)

# Godot reports a compile failure with any of these and still exits 0.
FATAL='Parse Error|SCRIPT ERROR|Failed to load script|Failed to compile|SHADER ERROR'

failed=0

# How many Godot processes the warnings sweep and the per-region verify tools
# run at once. CHECK_JOBS=1 is the serial run this script always was, and the
# one to read when two tools' output must not be suspected of interleaving —
# it cannot, each job writes its own file, but 1 is the proof. Capped at 8:
# measured on 14 cores, the sweep is 21.6 s serial and 2.9 s at 8, and past
# that the floor is one tool's own run time.
#
# Anything that is not a positive integer runs serial rather than aborting:
# `xargs -P true` dies with a usage error, and a pool that never started is a
# sweep that checked nothing.
CHECK_JOBS="${CHECK_JOBS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 1)}"
if [[ ! "$CHECK_JOBS" =~ ^[1-9][0-9]*$ ]]; then
	CHECK_JOBS=1
fi
if ((CHECK_JOBS > 8)); then
	CHECK_JOBS=8
fi

# Where the pooled jobs write. One file per job, never a shared pipe: macOS's
# PIPE_BUF is 512 bytes, so two tools writing one pipe can split each other's
# lines, and a split `Parse Error` is a line the greps below no longer match.
POOL="$(mktemp -d)"
trap 'rm -rf "$POOL"' EXIT

# -k: a Godot spinning in a script loop ignores the TERM, so KILL follows.
timeout_cmd="$(command -v timeout || command -v gtimeout || true)"
if [[ -n "$timeout_cmd" ]]; then
	printf '#!/bin/sh\nexec %q -k 10 %q %q "$@"\n' "$timeout_cmd" "$GODOT_TIMEOUT" "$GODOT" >"$POOL/godot"
	chmod +x "$POOL/godot"
	GODOT="$POOL/godot"
else
	echo "  WARN  no timeout or gtimeout on PATH: a Godot run that hangs will hang this script" >&2
fi

# Judges one finished Godot run and fails the script if either signal says it
# went wrong: a compile failure named in the output, or a non-zero status. Both
# are needed. The output check catches parse failures, which exit 0. The status
# check catches a verify tool that parsed fine and then found real problems,
# which reports them through quit(1) and prints nothing matching FATAL.
judge_godot() {
	local label="$1" out="$2" status="$3"
	echo "$out"
	if ((status == 124 || status == 137)); then
		echo "  FAIL  $label — still running after ${GODOT_TIMEOUT}s; usually a script error" >&2
		failed=1
		return
	fi
	if ((status != 0)); then
		echo "  FAIL  $label — exit $status" >&2
		failed=1
		return
	fi
	if grep -qE "$FATAL" <<<"$out"; then
		echo "  FAIL  $label — compile failure, and Godot still exited 0" >&2
		failed=1
		return
	fi
	echo "  ok    $label"
}

run_godot() {
	local label="$1"
	shift
	local out status
	out="$("$GODOT" "$@" 2>&1)"
	status=$?
	judge_godot "$label" "$out" "$status"
}

# One pooled job: a verify tool for a region (`-` for none) and a part (`-` for
# the whole tool), its output to $POOL/verify/<n>.out and its status beside it.
# Invoked by xargs with the job's fields as ARGUMENTS — never interpolated into
# a command string, which is the form the warnings step's history refuses.
# shellcheck disable=SC2016
VERIFY_JOB='
	user_args=()
	if [[ "$5" != "-" && "$5" != "+" ]]; then
		user_args+=("--region=$5")
	fi
	if [[ "$6" != "-" ]]; then
		user_args+=("--part=$6")
	fi
	case " $AUTOPILOT_TOOLS " in *" $4 "*)
		user_args+=(--menu=off --autopilot=lap --traffic=off --trams=off) ;;
	esac
	if ((${#user_args[@]})); then
		user_args=(-- "${user_args[@]}")
	fi
	fixed=()
	case " $FIXED_STEP_TOOLS " in *" $4 "*) fixed=(--fixed-fps 60) ;; esac
	"$0" --headless ${fixed[@]+"${fixed[@]}"} --path "$1" --script "res://tools/$4.gd" \
		${user_args[@]+"${user_args[@]}"} >"$2/$3.out" 2>&1
	echo $? >"$2/$3.status"
'

# The survey tables under etl/sources/ are gitignored, so the only thing git
# holds of them is etl/survey_fingerprints.json (`Q342`). A table on this
# machine that is not the recorded one fails here; a clone with no tables has
# nothing to compare and passes.
# Asked only where there is a sources tree: CI's Godot job has neither one nor
# the ETL's Python stack, and with no table there is nothing to compare.
echo "==> surveys"
if [[ ! -d "$ROOT/etl/sources" ]]; then
	echo "  ok    no etl/sources on this machine, so no survey table to compare"
elif survey_out="$("${PYTHON:-$ROOT/.venv/bin/python}" "$ROOT/tools/survey_fingerprint.py" 2>&1)"; then
	echo "  ok    $(grep -c '^  ok' <<<"$survey_out") survey tables match their fingerprints, $(grep -c '^  absent' <<<"$survey_out") absent"
else
	echo "$survey_out" >&2
	failed=1
fi

# The root CLAUDE.md loads into every session whole, and it grew 12k -> 150k
# chars in a month at a bullet per closed question until the harness refused it.
# A checklist belongs in .claude/rules/<name>.md, which loads with the files in
# its `paths:`, and its trigger in docs/RULES.md's table, which the root kept
# until `Q319` measured it at 9k of the 24k. Counted in characters, as the
# harness counts, because the file is dense with multi-byte marks.
echo "==> instructions"
CLAUDE_MD_MAX_CHARS=16000
claude_md_chars="$(LC_ALL=en_US.UTF-8 wc -m <"$ROOT/CLAUDE.md" | tr -d ' ')"
if ((claude_md_chars > CLAUDE_MD_MAX_CHARS)); then
	echo "  FAIL  CLAUDE.md is $claude_md_chars chars, over $CLAUDE_MD_MAX_CHARS —" >&2
	echo "        move the new checklist into .claude/rules/ and its trigger into docs/RULES.md" >&2
	failed=1
else
	echo "  ok    CLAUDE.md is $claude_md_chars of $CLAUDE_MD_MAX_CHARS chars"
fi

# ⚠️ The file count is asserted, not just the status. Pointed at a directory
# holding no .gd — a wrong $ROOT, a partial checkout — gdformat prints "0 files
# would be left unchanged" and exits 0, so the step passed having formatted
# nothing. Same shape as the warnings sweep below, and the only step that
# reported no `ok` line at all to say what it had covered.
# game/android/ is Godot's Gradle template, installed by tools/android.sh and
# ignored: its own test scripts are untyped and not ours to format.
echo "==> gdformat"
fmt_out="$(find "$ROOT/game" -path "$ROOT/game/android" -prune -o -name '*.gd' -print0 |
	xargs -0 "$GDFORMAT" --check 2>&1)"
fmt_status=$?
echo "$fmt_out"
fmt_files="$(sed -n 's/^\([0-9][0-9]*\) file.*/\1/p' <<<"$fmt_out" | head -1)"
if ((fmt_status != 0)); then
	echo "  FAIL  gdformat — see above" >&2
	failed=1
elif [[ -z "$fmt_files" || "$fmt_files" == 0 ]]; then
	echo "  FAIL  gdformat — checked 0 files under $ROOT/game, so nothing was" >&2
	echo "        checked. That is not the same as nothing being wrong." >&2
	failed=1
else
	echo "  ok    gdformat — $fmt_files files"
fi

# Rationale for a .tres/.tscn lives in a sidecar .md beside it, never in the
# file. Godot's writer regenerates a resource from the object in memory on every
# editor save and drops every comment — on 2026-08-31 one save took ~30 lines
# of Q31's contrast argument out of clean_daylight.tres, and on 2026-09-07 the
# 1,334 comment lines then inside 26 files were moved out so a save costs
# nothing. Measured before the move: the writer omits only what already equals
# the class default, so a .tres cannot lose a value that is doing work (0
# differing stored properties across the stripped Environment, Sky and sky
# material). What was at risk was always the argument, never the numbers.
#
# Three assertions, and each is a false green rather than a style point:
#   1. Every .tres/.tscn has a non-empty sidecar unless UNDOCUMENTED_OK names
#      it, so a new tuning resource cannot slip in unexplained.
#   2. No .tres/.tscn carries a `;` line at all. A comment put back into the
#      resource is the hazard returning, and it would survive exactly until
#      the next editor save.
#   3. No sidecar stands beside a file that is gone, and no exemption names a
#      file that has since gained a sidecar — the list must describe the tree.
#
# ⚠️ Three shell guards here, each a false green rather than a style point.
# `-type f`, because a directory named `*.tres` makes the grep fail with empty
# stdout and the old `grep -c` form read that as 0. `grep -q` rather than `-c`,
# because the question is existence and its error status reads as "no prose",
# which fails loudly. And `[@]+`, because bash 3.2 ships on macOS and
# `"${arr[@]}"` on an EMPTY array under `set -u` aborts the whole script.
echo "==> tuning"
resources="$(
	{
		find "$ROOT/game/tuning" -type f -name '*.tres'
		find "$ROOT/game/scenes" -type f -name '*.tscn'
	} | sort
)"
# One pass over the resources answers both questions; the two lists are split
# by their prefix afterwards, because a `while` in a `$( )` cannot set two
# variables in the calling shell.
findings="$(
	while IFS= read -r doc; do
		rel="${doc#"$ROOT/"}"
		grep -q '^;' "$doc" && echo "I  $rel"
		exempt=0
		for ok in "${UNDOCUMENTED_OK[@]+"${UNDOCUMENTED_OK[@]}"}"; do
			if [[ "$rel" == "$ok" ]]; then
				exempt=1
				break
			fi
		done
		((exempt)) && continue
		sidecar="${doc%.*}.md"
		if [[ ! -f "$sidecar" ]] || ! grep -q '[^[:space:]]' "$sidecar"; then
			echo "M  $rel — no sidecar ${sidecar#"$ROOT/"}"
		fi
	done <<<"$resources"
)"
missing="$(sed -n 's/^M //p' <<<"$findings")"
inline="$(sed -n 's/^I //p' <<<"$findings")"
orphans="$(
	{
		find "$ROOT/game/tuning" -type f -name '*.md'
		find "$ROOT/game/scenes" -type f -name '*.md'
	} | sort | while IFS= read -r sidecar; do
		stem="${sidecar%.md}"
		if [[ ! -f "$stem.tres" && ! -f "$stem.tscn" ]]; then
			echo "  ${sidecar#"$ROOT/"} — no .tres or .tscn beside it"
		fi
	done
)"
stale="$(
	for ok in "${UNDOCUMENTED_OK[@]+"${UNDOCUMENTED_OK[@]}"}"; do
		if [[ ! -f "$ROOT/$ok" ]]; then
			echo "  $ok — no such file"
		elif [[ -f "$ROOT/${ok%.*}.md" ]]; then
			echo "  $ok — has a sidecar now, so the exemption is stale"
		fi
	done
)"
if [[ -n "$missing" ]]; then
	echo "$missing"
	echo "  FAIL  tuning — the files above carry no rationale. Write the sidecar;" >&2
	echo "        do NOT add them to UNDOCUMENTED_OK to quiet this." >&2
	failed=1
fi
if [[ -n "$inline" ]]; then
	echo "$inline"
	echo "  FAIL  tuning — the files above carry a \`;\` comment. Rationale goes in" >&2
	echo "        the sidecar .md; the next editor save would delete this." >&2
	failed=1
fi
if [[ -n "$orphans" ]]; then
	echo "$orphans"
	echo "  FAIL  tuning — orphan sidecars. Delete them or restore the resource." >&2
	failed=1
fi
if [[ -n "$stale" ]]; then
	echo "$stale"
	echo "  FAIL  tuning — UNDOCUMENTED_OK no longer describes the tree. Drop" >&2
	echo "        the entries above; each one is a hole in the check." >&2
	failed=1
fi
if [[ -z "$missing$inline$orphans$stale" ]]; then
	echo "  ok    tuning"
fi

echo "==> import"
run_godot "import" --headless --path "$ROOT/game" --import

# 🔴 NO GODOT PROCESS MAY BE LAUNCHED ABOVE `==> import`. That is the durable
# rule; what follows is why, and which step learned it the hard way.
#
# A `class_name` resolves out of .godot/global_script_class_cache.cfg, which
# only the import scan writes — so on a clone that has never been imported,
# every autoload naming one fails to parse and Godot reports that on stderr of
# WHATEVER command ran first. ⚠️ The tool itself need not name a global:
# verify_settings.gd names none, and the autoloads Godot instantiates around
# any --script run name four between them. This step was that command, and it took CI red on
# CityManifest, VehicleController, TouchProfile and HudLayout while the tool
# itself printed `ok`. It ran first when it was a grep, which needed no engine;
# turning it into a Godot script gave it a prerequisite the position never had.
# Nothing is lost by moving it. The import does read two of the pinned settings
# — the [importer_defaults] keys and import_etc2_astc — but this script never
# exits early: a failed step sets `failed` and the run continues, so the import
# always ran on whatever project.godot said whether or not the check had already
# reported the loss. Checking first never protected that import; it only
# reported sooner, into a run that goes on to the end regardless.
# docs/DECISIONS.md `Q119` "The settings step needed the import that ran
# after it" has the measurement and the CI log that named the wrong step.
#
# Settings that no other check would notice going missing, read back through
# ProjectSettings by tools/verify_settings.gd rather than grepped out of
# project.godot. The grep was the wrong instrument: Godot's own writer — the
# editor's save and ProjectSettings.save() alike — omits every key whose value
# equals the engine's registered default, so three of the 21 warning promotions
# and rendering_method.web vanish from the FILE on every save while staying in
# FORCE. For three weeks that read as "an editor save dropped the settings";
# it never had. Reading the value back passes a canonical, editor-written
# project.godot and fails a setting that has really been lost — which is the
# only distinction worth checking. docs/SETTINGS.md has
# the rows and the history.
echo "==> settings"
run_godot "verify_settings" --headless --path "$ROOT/game" --script "res://tools/verify_settings.gd"

# The importer's sidecars, against [importer_defaults] (P5-16, Q122).
#
# [importer_defaults] seeds a NEW .import only (Q82): change a key in
# project.godot and every asset that already has a sidecar keeps importing under
# the old value, silently, and nothing above can see it — verify_settings reads
# the project back and the import reads the sidecar. So "one value to reverse",
# which P5-13's LODs-off shipped on, was one value plus deleting every generated
# sidecar; and a sidecar from before P5-13 imports the importer's own LODs on
# top of the ETL's tiers, with check.sh green.
#
# This reads each importer's pinned keys out of the project and asserts every
# sidecar of it present carries them verbatim — scenes under generated/ AND
# authored/, textures under generated/ alone.
# Over whatever is there, deliberately: a clone with no city has no generated
# sidecars, and this must not become the step that makes check.sh need a built
# region — so an empty tree reports 0 checked and passes, while verify_settings
# above still pins the values themselves. The fix a failure names is the one
# that works: delete the sidecar and re-import; editing it by hand is what the
# next --import undoes. An authored sidecar is committed, so after the
# re-import it is committed again in the importer's own form.
#
# ⚠️ authored/ is checked too, and must stay so (P5-20, Q124): a committed
# sidecar is what a clone imports under, not [importer_defaults], and all five
# committed ones contradicted the pins while this read generated/ alone.
#
# ⚠️ The keys come from the project file, not from a list here, so a key added
# to [importer_defaults] is checked without touching this script — and the
# count of keys is asserted, because a project.godot that had lost the block
# would otherwise make this pass on every sidecar with nothing to compare.
echo "==> sidecars"
# The key=value lines one importer's block in [importer_defaults] pins. A
# quoted value (the import script's path) is left out: no sidecar spells it so.
pins_of() {
	sed -n "/^$1={\$/,/^}\$/s/^\"\([a-z0-9_]*\/[a-z0-9_]*\)\": \([a-z0-9.]*\),*\$/\1=\2/p" \
		"$ROOT/game/project.godot"
}
# check_sidecars <importer> <least keys> <sidecars, one a line>
check_sidecars() {
	local pinned pinned_count sidecar_count stale_sidecars
	pinned="$(pins_of "$1")"
	pinned_count="$(grep -c . <<<"$pinned")"
	sidecar_count="$(grep -c . <<<"$3")"
	if ((pinned_count < $2)); then
		echo "  FAIL  sidecars — read $pinned_count $1 keys out of [importer_defaults]," >&2
		echo "        so there is nothing to hold the sidecars to. See verify_settings above." >&2
		failed=1
	elif [[ -z "$3" ]]; then
		echo "  ok    sidecars — 0 $1 sidecars checked (none present; the"
		echo "        importer defaults are still pinned by verify_settings above)"
	else
		stale_sidecars="$(
			while IFS= read -r sidecar; do
				while IFS= read -r line; do
					if ! grep -qxF "$line" "$sidecar"; then
						echo "  ${sidecar#"$ROOT/"} — lacks $line"
					fi
				done <<<"$pinned"
			done <<<"$3"
		)"
		if [[ -n "$stale_sidecars" ]]; then
			echo "$stale_sidecars"
			echo "  FAIL  sidecars — the sidecars above import under a value project.godot" >&2
			echo "        no longer pins. [importer_defaults] seeds a NEW sidecar only:" >&2
			echo "        delete them and re-import (godot --headless --path game --import)," >&2
			echo "        and commit any reseeded under assets/authored/." >&2
			failed=1
		else
			echo "  ok    sidecars — $sidecar_count $1 sidecars checked against $pinned_count pinned keys"
		fi
	fi
}
check_sidecars scene 2 "$(find "$ROOT/game/assets/generated" "$ROOT/game/assets/authored" \
	-type f -name '*.glb.import' 2>/dev/null | sort)"
# Textures under generated/ only (Q273): the glyph atlases. The authored splash
# and icon are 2D and keep their committed sidecars, mipmaps off.
check_sidecars texture 3 "$(find "$ROOT/game/assets/generated" -type f -name '*.png.import' \
	2>/dev/null | sort)"

# The GDScript lint pass. --import alone is not it: measured, it compiles
# autoloads and what they reach, so an untyped variable planted in
# greybox_builder.gd — reachable only through a dev scene — went unreported.
# --check-only reaches every file, and grepping for the promoted warnings keeps
# it honest, since it exits 0 and also reports autoload identifiers it cannot
# resolve on its own.
#
# The project directory is load-bearing. Resolve res:// from anywhere else and
# every script analyses clean, so this passes having checked nothing — measured
# with a planted `var x = 1`: `--path game` and a `cd` into it both report the
# promoted warning, and neither reports it.
#
# 🔴 Which is why the file list is taken FIRST and its emptiness is a failure.
# `cd` inside a `$( )` exits the SUBSHELL, not this script — so written as one
# substitution, `cd ... || exit 1` set `lint_hits` empty, `[[ -n ]]` read that as
# "no warnings", and the step printed `ok` having swept nothing. That is the
# exact false green the paragraph above warns about, sitting inside the check
# that warns about it. Splitting the list out makes the failure representable: a
# failed `cd` and a failed `find` both leave `$scripts` empty, and empty is
# fatal. The count is printed for the same reason — a swept 0 must be visible,
# and it is `grep -c .` rather than `wc -l` because a herestring appends a
# newline and `wc -l` would report a swept 0 as 1.
#
# 🔴 `Parse Error` is in the pattern as well as `treated as error`, and that is
# the hole this step shipped with. A file no autoload reaches, carrying a
# SEMANTIC parse error — `var x: NoSuchType = null` — formats clean under
# gdformat and is refused by Godot, and the old pattern matched neither. Measured
# on this tree: `check.sh` printed `ok warnings — 72 scripts swept` and
# `All checks passed`, exit 0, over a script the engine cannot parse. That is the
# header's own failure mode surviving inside the sweep built to catch it. ⚠️ A
# plain syntax error is caught by gdformat, which is why this went unseen; a
# semantic one is invisible to a formatter by construction.
#
# ⚠️ The pattern is NOT `$FATAL`, and widening it to that would break every run:
# `--check-only` resolves no autoloads, so a healthy sweep emits **4** lines
# matching `SCRIPT ERROR|Failed to load script` — `Identifier not found:
# DebugHud`, and `hud.gd` / `road_graph_overlay.gd` failing to compile behind it.
# `Parse Error` is measured at **0** across the healthy 71, which is what makes
# it the one term that can be added.
#
# ⚠️ Pooled, CHECK_JOBS at a time, and it was serial until the sweep doubled.
# `--check-only` writes nothing under `.godot/` (hashed before and after,
# byte-identical), so concurrent runs do not race the import cache. What kept it
# serial was portability and safety, not correctness: BSD/macOS `xargs` has no
# `-d`, and the `-I{} sh -c` form interpolates a filename into a shell command —
# a metacharacter in a path executing, in the one script whose job is not lying.
# That traded ~8.6 s at 72 scripts; at 143 it was 21.6 s of a 54 s run, against
# 2.9 s pooled. So this is the safe form: `xargs -0 -n 1`, the script handed to
# `bash -c` as an ARGUMENT (`$3`), never spliced into the command text.
#
# 🔴 The pool brings its own false green, so the count of files that came back
# is asserted against the count of scripts. An `xargs` that could not start
# `bash`, or died on a bad -P, leaves no hits — and no hits is what passing
# looks like. Each job writes its own file for the reason given at $POOL.
#
# ⚠️ The sweep itself takes `--path` and does NOT cd, deliberately. A second `cd`
# here would be the same subshell-exit shape again — succeeding on line one and
# failing here leaves `lint_hits` empty and prints `ok` with the stale count —
# and it bought nothing `--path` does not, which is what every other Godot call
# in this file already passes.
echo "==> warnings"
scripts="$(cd "$ROOT/game" && find . -path ./android -prune -o -name '*.gd' -print | sed 's|^\./|res://|')"
if [[ -z "$scripts" ]]; then
	echo "  FAIL  warnings — swept 0 scripts under $ROOT/game, so nothing was" >&2
	echo "        checked. That is not the same as nothing being wrong." >&2
	failed=1
else
	mkdir "$POOL/lint"
	# shellcheck disable=SC2016
	tr '\n' '\0' <<<"$scripts" | xargs -0 -n 1 -P "$CHECK_JOBS" bash -c '
		out="$(mktemp "$2/XXXXXX")"
		"$0" --headless --path "$1" --check-only --script "$3" 2>&1 | sed "s|^|$3: |" >"$out"
		case "${PIPESTATUS[0]}" in 124 | 137) echo "$3: timed out" >>"$out" ;; esac
	' "$GODOT" "$ROOT/game" "$POOL/lint"
	script_count="$(grep -c . <<<"$scripts")"
	swept="$(find "$POOL/lint" -type f | grep -c .)"
	lint_hits="$(find "$POOL/lint" -type f -exec cat {} + | grep -E 'treated as error|Parse Error|timed out' | sort)"
	if ((swept != script_count)); then
		echo "  FAIL  warnings — $swept of $script_count scripts reported back, so the" >&2
		echo "        pool did not sweep them all. Re-run with CHECK_JOBS=1." >&2
		failed=1
	elif [[ -n "$lint_hits" ]]; then
		echo "$lint_hits"
		echo "  FAIL  warnings — see above" >&2
		failed=1
	else
		echo "  ok    warnings — $script_count scripts swept"
	fi
fi

for tool in "${ALWAYS_TOOLS[@]}"; do
	echo "==> $tool"
	run_godot "$tool" --headless --path "$ROOT/game" --script "res://tools/$tool.gd"
done

# verify_hud's built HUD once more under each flag that changes what `Hud`
# builds (Q319): one process reads one set of flags, so the touch table's HUD,
# the plate without its map and the HUD that declines to exist each need a run.
# The list is the tool's own FLAGGED, and a flagged run grades the built HUD alone.
hud_flags="$(sed -n 's/^const FLAGGED: PackedStringArray = \[\(.*\)\]$/\1/p' "$ROOT/game/tools/verify_hud_built.gd" |
	grep -o '"[^"]*"' | tr -d '"')"
if [[ -z "$hud_flags" ]]; then
	echo "==> verify_hud [flags]"
	echo "  FAIL  verify_hud — read no FLAGGED out of game/tools/verify_hud_built.gd" >&2
	failed=1
fi
while IFS= read -r flag; do
	[[ -z "$flag" ]] && continue
	echo "==> verify_hud [$flag]"
	run_godot "verify_hud [$flag]" --headless --path "$ROOT/game" \
		--script "res://tools/verify_hud.gd" -- "$flag"
done <<<"$hud_flags"

# Every shader, compiled on both renderers the game ships (Mobile, and
# Compatibility for the web). 🔴 Not --headless: the dummy renderer accepts any
# shader code, so a broken shader passed every step above. A real renderer
# needs a display, so a machine without one (CI) skips, and says so.
if [[ "$(uname)" == Darwin || -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then
	for method in mobile gl_compatibility; do
		echo "==> shaders [$method]"
		run_godot "shaders [$method]" --rendering-method "$method" --path "$ROOT/game" \
			--script "res://tools/compile_shaders.gd"
	done
else
	echo "==> shaders"
	echo "  SKIP  no display to open a renderer on. The shaders were NOT compiled."
fi

# Once per synced region (P5-9b), in regions.json order, each tool handed its
# region as --region= so every locator opens that region's directory. The list
# is written by tools/sync_generated.sh in a fixed one-line form, which is what
# lets sed read it with no JSON tool on the path. No list means a tree synced
# before P5-9b, or none at all: the tools then run once as they always did and
# fail with the missing-city hint where there is no city.
#
# Pooled, CHECK_JOBS at a time: measured, the 36 runs are ~23 s serial and
# 4.8 s side by side, every exit 0 and the output identical bar timing lines.
# They write nothing under `.godot/` — only Godot's own log under user://. The
# runs are judged and printed afterwards in the order they always had, so the
# log reads the same at any CHECK_JOBS and a failure lands under its own `==>`.
#
# ⚠️ CLOCKED_TOOLS run first and ALONE, one at a time. verify_road_graph gates
# on p99 query and route budgets in microseconds, and it is the only verify tool
# that reads the clock (`get_ticks_usec`): beside 35 other processes one of its
# maxima read 745 us against 28 us alone. A budget that fails on a busy machine
# teaches people to re-run until green. A new tool that times anything joins
# this list.
#
# 🔴 A job with no status file did not run, and that is a FAIL, never a skip:
# the pool dying must not read as 37 tools with nothing to say.
#
# ⚠️ verify_traffic runs as one job per `--part=` and its parts go into the pool
# FIRST. Whole, it was ~240 s a region against ~40 s for every other step put
# together, so it alone set the run's length; its longest part, the routed drive,
# is ~60 s. The parts are read out of the tool's own `PARTS`, so a part added
# there is run here, and a list that reads empty is a FAIL rather than a tool
# silently not run.
#
# ⚠️ With two regions listed, verify_traffic's parts run once more on them
# JOINED, region `+`, which hands no --region so every listed region is
# resident — the map the game drives (`Q289`). Each region alone missed what
# joining them makes: a held stop in Hennessy Road's flow (`Q287`) and two
# turns meeting on Hysan Avenue (`Q289`) failed only joined.
CLOCKED_TOOLS=(verify_road_graph)
# Run on a fixed 60 Hz step and not the wall clock's: verify_boot's 270 driven
# ticks are 4.5 s of waiting otherwise, 6.7 s a run against 2.2 s, the distance
# covered the same. Never verify_traffic without its own decision: a fixed step
# changes what its drives compute.
# Exported: xargs appends the job's own fields, so the pooled job reads it
# from the environment.
export FIXED_STEP_TOOLS="verify_boot verify_autopilot"
# Booted as a scripted run with the scripted driver on and nothing else on the
# road (Q328): the flags reach the game as a handset run's would, through its
# own command line.
export AUTOPILOT_TOOLS="verify_autopilot"
SHARDED_TOOL=verify_traffic
shard_parts="$(awk '/^const PARTS/{on=1} on{print} on&&/\]$/{exit}' "$ROOT/game/tools/$SHARDED_TOOL.gd" |
	grep -o '"[a-z0-9_]*"' | tr -d '"')"
if [[ "$VERIFY_GENERATED" != 0 ]]; then
	regions="$(sed -n 's/^ *"regions": *\[\(.*\)\].*$/\1/p' "$ROOT/game/assets/generated/regions.json" 2>/dev/null |
		tr ',' '\n' | tr -d ' "')"
	if [[ -z "$regions" ]]; then
		regions="-"
	fi
	# The work list, in print order: `<tool> <region> <part>` a line, `-` for no
	# region, `+` for every listed region joined. Once, not per region, and last:
	# verify_boot, main.tscn booted on every listed region and driven off from
	# PLAY (Q324), and verify_join, the runtime merge of every listed region
	# against pipeline/join.py's (P5-9d). It passes with SKIP on one region.
	if [[ -z "$shard_parts" ]]; then
		echo "  FAIL  $SHARDED_TOOL — read no PARTS out of game/tools/$SHARDED_TOOL.gd," >&2
		echo "        so its parts would not run. Restore the list or check.sh's reader." >&2
		failed=1
	fi
	# After the guard above, so a PARTS list that cannot be read still fails:
	# with no parts the sharded tool has no job, alone or joined.
	if [[ "$VERIFY_TRAFFIC" == 0 ]]; then
		shard_parts=""
	fi
	jobs="$(
		while IFS= read -r region; do
			for tool in "${VERIFY_TOOLS[@]}"; do
				if [[ "$tool" == "$SHARDED_TOOL" ]]; then
					while IFS= read -r part; do
						if [[ -n "$part" ]]; then
							echo "$tool $region $part"
						fi
					done <<<"$shard_parts"
				else
					echo "$tool $region -"
				fi
			done
		done <<<"$regions"
		if (($(grep -c . <<<"$regions") > 1)); then
			while IFS= read -r part; do
				if [[ -n "$part" ]]; then
					echo "$SHARDED_TOOL + $part"
				fi
			done <<<"$shard_parts"
		fi
		echo "verify_boot - -"
		echo "verify_autopilot - -"
		echo "verify_join - -"
	)"
	mkdir "$POOL/verify"
	numbered="$(grep -n . <<<"$jobs" | tr ':' ' ')"
	clocked="$(printf ' %s \n' "${CLOCKED_TOOLS[@]}")"
	while read -r n tool region part; do
		if grep -qF " $tool " <<<"$clocked"; then
			bash -c "$VERIFY_JOB" "$GODOT" "$ROOT/game" "$POOL/verify" "$n" "$tool" "$region" "$part"
		fi
	done <<<"$numbered"
	# The sharded tool's parts first, by PARTS' longest-first order across every
	# region, the rest after, so a long job never starts last behind short ones.
	{
		while IFS= read -r part; do
			grep -E "^[0-9]+ $SHARDED_TOOL [^ ]+ $part\$" <<<"$numbered"
		done <<<"$shard_parts"
		grep -vE "^[0-9]+ $SHARDED_TOOL " <<<"$numbered"
	} | while read -r n tool region part; do
		if ! grep -qF " $tool " <<<"$clocked"; then
			printf '%s\0%s\0%s\0%s\0' "$n" "$tool" "$region" "$part"
		fi
	done |
		xargs -0 -n 4 -P "$CHECK_JOBS" bash -c "$VERIFY_JOB" "$GODOT" "$ROOT/game" "$POOL/verify"
	while read -r n tool region part; do
		label="$tool"
		if [[ "$region" == "+" ]]; then
			label="$tool [joined]"
		elif [[ "$region" != "-" ]]; then
			label="$tool [$region]"
		fi
		if [[ "$part" != "-" ]]; then
			label="$label $part"
		fi
		echo "==> $label"
		if [[ ! -f "$POOL/verify/$n.status" ]]; then
			echo "  FAIL  $label — never ran; the pool lost it. Re-run with CHECK_JOBS=1." >&2
			failed=1
			continue
		fi
		judge_godot "$label" "$(cat "$POOL/verify/$n.out")" "$(cat "$POOL/verify/$n.status")"
	done <<<"$numbered"
	if [[ "$VERIFY_TRAFFIC" == 0 ]]; then
		echo "==> $SHARDED_TOOL"
		echo "  SKIP  $SHARDED_TOOL, each region and joined — VERIFY_TRAFFIC=0."
		echo "        The traffic was NOT driven."
	fi
else
	echo "==> verify tools"
	echo "  SKIP  ${VERIFY_TOOLS[*]} — VERIFY_GENERATED=0."
	echo "        The generated-asset contracts were NOT checked."
fi

if ((failed)); then
	echo >&2
	echo "FAILED — at least one check above did not pass." >&2
	exit 1
fi
echo
if [[ "$VERIFY_GENERATED" != 0 && "$VERIFY_TRAFFIC" == 0 ]]; then
	echo "All checks passed, $SHARDED_TOOL NOT run (VERIFY_TRAFFIC=0)."
else
	echo "All checks passed."
fi
