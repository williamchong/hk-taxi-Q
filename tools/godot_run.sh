#!/usr/bin/env bash
# What tools/skidpad.sh and .claude/skills/run-hk-taxi-q/drive.sh share: one
# scripted Godot run, limited in time and judged by its output. Sourced, never
# run.
#
#   source "$ROOT/tools/godot_run.sh"
#   godot_timed "$LOG" godot --path ... --script ... -- "$@"
#   godot_judge "$ROOT" "$LOG" "$godot_status" "the driver" "DRIVER OK"
#
# Godot exits 0 when a script fails to parse, so the exit code comes from
# reading the output. tools/check.sh keeps its own copy of the list and of the
# wrapper, built round its job pool: a failure string added there belongs in
# GODOT_FATAL too.
#
# GODOT_TIMEOUT=<whole seconds> limits the run, and 0 turns the limit off. A
# script error after the tool's coroutine starts leaves Godot in its main loop
# with nothing left to call quit(), and neither tool has a watchdog of its own:
# without the limit that run never ends.

GODOT_FATAL='Parse Error|SCRIPT ERROR|Failed to load script|Failed to compile|SHADER ERROR'

# Runs the command with its output streamed and kept in $1, and leaves its exit
# status in $godot_status. Streamed through tee rather than captured, so a slow
# start and a hang do not look alike while the run is happening.
godot_timed() {
	local log="$1" limit="${GODOT_TIMEOUT:-900}" timeout_cmd
	shift
	timeout_cmd="$(command -v timeout || command -v gtimeout || true)"
	if [[ "$limit" == 0 ]]; then
		"$@" 2>&1 | tee "$log"
	elif [[ -n "$timeout_cmd" ]]; then
		# -k: a Godot spinning in a script loop ignores the TERM, so KILL follows.
		# --foreground: timeout otherwise takes Godot into its own process group,
		# where a Ctrl-C on a hands-on drive never reaches it.
		"$timeout_cmd" --foreground -k 10 "$limit" "$@" 2>&1 | tee "$log"
	else
		echo "WARN  no timeout or gtimeout on PATH: a Godot run that hangs will hang this script" >&2
		"$@" 2>&1 | tee "$log"
	fi
	godot_status=${PIPESTATUS[0]}
}

# Exits non-zero unless the run in log $2 with status $3 finished and said $5.
# $4 names the tool in the messages. $6, if given, is a pattern of lines whose
# errors are not the tool's own and do not fail it.
godot_judge() {
	local root="$1" log="$2" status="$3" what="$4" ok="$5" spared="${6:-}"
	local errors
	errors="$(grep -E "$GODOT_FATAL" "$log" || true)"
	if [[ -n "$spared" ]]; then
		errors="$(grep -v "$spared" <<<"$errors" || true)"
	fi
	if ((status == 124 || status == 137)); then
		echo >&2
		echo "FAILED — $what was still running after ${GODOT_TIMEOUT:-900}s; usually a script error." >&2
		echo "         GODOT_TIMEOUT=<seconds> moves the limit, 0 removes it." >&2
		exit 1
	fi
	if [[ -n "$errors" ]]; then
		echo >&2
		echo "FAILED — a script error, and Godot still exited 0." >&2
		# ⚠️ A clone that has never been imported fails here, and without this hint
		# it fails as a wall of parse errors naming scripts the tool never touches.
		# A class_name resolves out of .godot/global_script_class_cache.cfg, which
		# only the import scan writes, and the autoloads Godot instantiates around
		# any --script run name four globals between them (Q119). Named rather
		# than pre-checked: this only refines the message on a run that is already
		# failing, so it can never wave one through.
		#
		# ⚠️ The wording hedges on purpose. A missing cache file cannot tell a fresh
		# clone from an import that was interrupted, and the remedy is the same
		# either way.
		if [[ ! -f "$root/game/.godot/global_script_class_cache.cfg" ]]; then
			echo "         No class_name cache here, so this clone looks unimported or" >&2
			echo "         half-imported and the autoloads cannot parse. Run tools/check.sh," >&2
			echo "         or godot --headless --path \"$root/game\" --import." >&2
		fi
		exit 1
	fi
	if ((status != 0)); then
		echo >&2
		echo "FAILED — $what exited $status." >&2
		exit "$status"
	fi
	if ! grep -q "$ok" "$log"; then
		echo >&2
		echo "FAILED — $what never reported $ok; it died before finishing." >&2
		exit 1
	fi
}
