#!/usr/bin/env bash
# Launch a scene, drive it with scripted input, and screenshot it.
#
#   .claude/skills/run-hk-taxi-q/drive.sh [driver args...]
#
# Everything after the script name is passed to driver.gd. With no arguments it
# drives city_drive.tscn for 6 s under full throttle and writes three frames.
#
#   --scene=res://scenes/dev/city_preview.tscn
#   --seconds=8
#   --shots=0.5,4,8                  sim times (s) to capture
#   --out=dir                        default build/driver/, relative to the repo
#   --camera=x,y,z --look=x,y,z      place the camera (preview scenes only)
#   --camera-to=x,y,z                glide it there from --camera over the run
#   --spawn-fare=wan_chai/f_045      start the drive at that fare node
#                                    (city_drive only; a scene with no drive
#                                    harness, or an unknown fare, is refused)
#   --hold=accelerate@0.5+5.0        press an action at 0.5 s, hold for 5 s
#                                    (repeatable; actions are the [input] names
#                                    in project.godot — steer_left, steer_right,
#                                    accelerate, brake_reverse, handbrake, horn,
#                                    look_back)
#   --trace=file                     per-tick car state, the collider under it,
#                                    and bodies entering/leaving, each with its
#                                    physics tick — diff two runs for the first
#                                    tick they part at
#   --debug-view=off|minimal|full    debug overlay; defaults to minimal here
#
# Exists for the same reason tools/check.sh does: Godot exits 0 when a script
# fails to parse, so quit(1) in the driver never runs and a broken driver
# reports success. The exit code below comes from reading the output, not from
# trusting the engine. tools/check.sh is the source of truth for that pattern
# and for the FATAL list — if a new exits-zero failure string turns up there,
# it belongs here too.
#
# Override GODOT= if yours is not on PATH. Needs a real window — a --headless
# run has no rasteriser, and the driver refuses to screenshot without one.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
GODOT="${GODOT:-godot}"
DRIVER="$ROOT/.claude/skills/run-hk-taxi-q/driver.gd"

if ! command -v "$GODOT" >/dev/null 2>&1; then
	echo "godot not found as '$GODOT' — install it, or set GODOT=/path/to/godot" >&2
	exit 1
fi

if [[ $# -eq 0 ]]; then
	set -- --seconds=6 --shots=0.5,3,6 --hold=accelerate@0.5+5.5
fi

# The debug overlay is off by default in the game and on by default here, and
# the two are not in conflict: a person launching the game is playing it, while
# everything that comes through this script is a scripted run someone is reading
# afterwards. A screenshot that does not say where it was taken cannot be acted
# on — the frame shows a wall, and the position block is what makes it a
# *located* wall.
#
# `minimal` and not `full`: two lines in the top left and +8 draw calls measured,
# against +19 and a five-line text block over the city for `full`. Pass your own
# --debug-view= to override — `off` for a frame judged on how it looks, `full`
# for the road graph's chevrons and readout.
case " $* " in
*" --debug-view="*) ;;
*) set -- "$@" --debug-view=minimal ;;
esac
# The start menu parks the car (P6-1), and a scripted run is a drive: skip it
# unless the run names the flag — `--menu=on --seconds=3 --shots=2` is a menu
# frame, the orbit moving the camera so the capture never stalls.
case " $* " in
*" --menu="*) ;;
*) set -- "$@" --menu=off ;;
esac
# `Locale` reads the machine's saved option and its OS language when no flag
# names one (P6-1); a scripted run's frames are compared across machines, so
# the flag is always named here — Chinese, the default before the readers.
case " $* " in
*" --lang="*) ;;
*) set -- "$@" --lang=zh ;;
esac
# The touch steering's response, the thumbs' sides and their anchor are saved options too
# (Q223, `ControlOptions`): named here for the same reason, at their defaults.
case " $* " in
*" --touch-steer="*) ;;
*) set -- "$@" --touch-steer=normal ;;
esac
case " $* " in
*" --touch-side="*) ;;
*) set -- "$@" --touch-side=left ;;
esac
case " $* " in
*" --touch-anchor="*) ;;
*) set -- "$@" --touch-anchor=fixed ;;
esac
case " $* " in
*" --touch-wheel="*) ;;
*) set -- "$@" --touch-wheel=spin ;;
esac
# And the drive's camera view (`ControlOptions.CAMERAS`), at the near chase every older frame was
# shot at. Not `--camera=`, which is the harness's fixed pose.
case " $* " in
*" --camera-view="*) ;;
*) set -- "$@" --camera-view=near ;;
esac
case " $* " in
*" --touch-size="*) ;;
*) set -- "$@" --touch-size=normal ;;
esac
case " $* " in
*" --touch-handbrake="*) ;;
*) set -- "$@" --touch-handbrake=auto ;;
esac

# Godot reports a failure with any of these and still exits 0.
case " $* " in
*" --day-cycle="*) ;;
*) set -- "$@" --day-cycle=off ;;
esac

FATAL='Parse Error|SCRIPT ERROR|Failed to load script|Failed to compile'

# `--window=WxH` is the engine's, not the driver's: the window's size from boot,
# before any layout resolves — a handset's aspect at a desk, with `--safe-area=`
# for its insets (Q204). Taken out of the driver's arguments here.
ENGINE=()
DRIVER_ARGS=()
for arg in "$@"; do
	case "$arg" in
	--window=*) ENGINE+=(--resolution "${arg#--window=}") ;;
	*) DRIVER_ARGS+=("$arg") ;;
	esac
done
set -- "${DRIVER_ARGS[@]}"

# Streamed through tee rather than captured into a variable, so the per-second
# telemetry arrives while the run is happening. A captured run shows nothing
# until the process exits, which makes a hang — the failure this and the
# driver's capture timeout are both built against — look identical to a slow
# start: no output at all, and no clue which.
LOG="$(mktemp -t hk-taxi-drive)"
trap 'rm -f "$LOG"' EXIT

"$GODOT" ${ENGINE[@]+"${ENGINE[@]}"} --path "$ROOT/game" --script "$DRIVER" -- "$@" 2>&1 | tee "$LOG"
status=${PIPESTATUS[0]}

if grep -qE "$FATAL" "$LOG"; then
	echo >&2
	echo "FAILED — a script error, and Godot still exited 0." >&2
	# Same hint tools/skidpad.sh carries, for the same reason: this is a --script
	# run, so Godot instantiates the autoloads, and they name class_name globals
	# that resolve only out of the gitignored game/.godot/. On a clone nobody has
	# imported, that is a wall of parse errors naming scripts a drive never
	# touches (Q119). Named rather than pre-checked — it only refines a message on
	# a run that is already failing, so it can never wave one through. The wording
	# hedges because a missing cache cannot tell a fresh clone from an interrupted
	# import, and the remedy is the same either way.
	if [[ ! -f "$ROOT/game/.godot/global_script_class_cache.cfg" ]]; then
		echo "         No class_name cache here, so this clone looks unimported or" >&2
		echo "         half-imported and the autoloads cannot parse. Run tools/check.sh," >&2
		echo "         or godot --headless --path \"$ROOT/game\" --import." >&2
	fi
	exit 1
fi
if ((status != 0)); then
	echo >&2
	echo "FAILED — driver exited $status." >&2
	exit "$status"
fi
if ! grep -q 'DRIVER OK' "$LOG"; then
	echo >&2
	echo "FAILED — the driver never reported DRIVER OK; it died before finishing." >&2
	exit 1
fi
