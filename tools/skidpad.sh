#!/usr/bin/env bash
# Grade the handling model on the skidpad and print the table.
#
#   tools/skidpad.sh [ablation args...]
#
# Everything after the script name is passed to skidpad_ablation.gd:
#
#   --only=drift                     one manoeuvre instead of all eighteen
#                                    (corner, liftoff, drift, tap, brake, coast,
#                                    wall, traffic, break, bump, lift, hold, catch, turn,
#                                    turnin, flick, trailbrake, handbrake).
#                                    --only=break coasts into a lamp column
#                                    and a sign pole at 15–60 kph through the
#                                    game's BreakawayPosts (Q288)
#                                    --only=technique runs the three P3-54
#                                    techniques with their controls, printed
#                                    in windows from each one's own input
#                                    under its control (Q153): flick@held /
#                                    @lift / @brake a feint left (throttle
#                                    held, lifted, or the brake on) then in, against
#                                    corner; handbrake@held / @lift the button
#                                    0.5 s into corner's turn, against corner;
#                                    trailbrake the brake into the turn, then
#                                    the throttle, against turnin, the same
#                                    with no brake. turn is
#                                    the street's 90° drift (Q153): the tap,
#                                    ended at 45° of heading by letting the
#                                    steering go (off), the throttle too
#                                    (lift) or full opposite lock (counter);
#                                    `slide at` / `turned` say when the slide
#                                    began and how far round the car was,
#                                    `came out` the heading it settled on.
#                                    liftoff is
#                                    corner with the throttle lifted at 1 s and
#                                    no handbrake, printed beside corner in
#                                    windows around the lift (speed, yaw rate,
#                                    radius, front wheels, slip): a radius that
#                                    falls on liftoff and not on corner is a
#                                    pivot, not shed speed (Q153); --only=liftoff
#                                    runs corner too. lift, hold and ride print
#                                    their own table (Q152): lift lets the
#                                    throttle go mid-slide, hold puts a
#                                    countersteering driver on the wheel, ride
#                                    is tap's run reprinted there as the
#                                    player's plain input (--only=ride runs
#                                    tap), and `longest` is the unbroken dwell
#                                    the fare's drift pays on
#   --flick-s=0.35,0.7,1.0           the flick rows' feint lengths, a row per
#                                    value labelled with it (default 0.35, the
#                                    bar's own, unlabelled)
#   --catch-s=0.1,0.2,0.4,0.8        the catch rows: the tap, then full OPPOSITE
#                                    lock held for each of these seconds from
#                                    the slide's peak, then the wheel let go.
#                                    `snap` is the peak slip the OTHER way
#                                    after it, `yaw@hold` the heading swept
#                                    while it was held (positive = the other
#                                    way). `to lock`, `settled` and `turns`
#                                    time, from the wheel going over, the
#                                    wheel reaching full lock, the slip
#                                    falling under the threshold and the car
#                                    first turning the other way;
#                                    `wheel@turn` is the share of lock then.
#                                    `capped` times the tyre car's own cap on
#                                    the countersteer engaging, `fronts@off`
#                                    is the front wheels' angle as the hold
#                                    ends (`wheel` is the player's input).
#                                    --catch-lift lifts the throttle at
#                                    the catch; --catch-at=<s> countersteers
#                                    that far into the manoeuvre (early),
#                                    --catch-late=<s> that long after the peak
#   --wall-deg=10,30,90              the wall rows' angles between the travel
#                                    and the face (90 head-on). The wall
#                                    manoeuvre stands its own slab and grades
#                                    P3-50's penalty tiers: `approach` is the
#                                    tool's reading, `impact` the controller's
#                                    latch, and they must agree (Q148).
#                                    --only=traffic does the same against a
#                                    moving car-sized body (Q175): into a car
#                                    ahead closing at 5 / 20 kph, a car coming
#                                    at 50, hit from behind at rest at 40 and
#                                    under way closing at 20
#                                    bump (Q230) is a car going straight with
#                                    no hand on the wheel over or along what
#                                    the street puts there: a 0.15 m kerb met
#                                    at 10, 30 and 90 degrees, a rut under one
#                                    side, a wall brushed at 10 and clipped at
#                                    30, a post caught by a corner, and the
#                                    kerb and the rut again in a gentle bend.
#                                    `peak slip` and `yaw` are the obstacle's
#                                    doing alone; `impact` over 0 on a kerb is
#                                    one taken for a wall
#   --steer=touch                    the analogue path as a steering thumb's,
#                                    slewed at speed (touch.tres, Q230)
#   --steer=analog                   steer through the router's analogue path,
#                                    a stick's input as it reads;
#                                    default keys, shaped by the keyboard's
#                                    input assist (keyboard_steer.tres, Q210)
#   --sweep=FIELD=0.4,0.6,0.8        sweep any HandlingProfile, CarSpec or TyreProfile
#                                    float, or a system's as SYSTEM.FIELD
#                                    (traction_control.wheelspin_limit; the
#                                    tables under tuning/systems/, Q155). A
#                                    drift_* field re-runs only the
#                                    rows that hold the button, since the rest
#                                    cannot move; anything else re-runs all.
#                                    One sweep per run — a second is refused,
#                                    not merged
#   --scene=res://scenes/dev/...      grade a different car on the same ground
#   --run-up=6                       seconds of throttle before the manoeuvre,
#                                    i.e. the entry speed. Default 4 (~63 kph).
#                                    Rows are only comparable within one run-up;
#                                    quote `entry kph`, which is what was reached
#   --entry-kph=63                   run up to a speed instead of for a time
#                                    (Q152): a car with another drive reaches
#                                    another speed in the same seconds
#   --manoeuvre-s=30                 seconds drift, tap, lift and hold run,
#                                    default 4: `longest` cannot read past it
#                                    (Q179). catch keeps 4: its snap is a peak
#   --hold-target-deg=17             the slip hold's driver aims at, default 20;
#                                    a probe, never a graded table's driver
#
# Run it before AND after any change to VehicleController's drive model,
# HandlingProfile or handling.tres, and paste both tables (CLAUDE.md).
#
# Sweep with --sweep rather than by editing handling.tres in a shell loop: one
# such loop blanked the field it was sweeping and published a table of all-zero
# rows that read like a finding (Q86).
#
# Exists for the same reason drive.sh and tools/check.sh do: Godot exits 0 when a
# script fails to parse, so quit(1) never runs and a broken tool reports success.
# The ablation's own `_printed_rows` guard cannot cover that case — on a parse
# error _finish never runs at all. The exit code below comes from reading the
# output. tools/check.sh is the source of truth for the FATAL list; if a new
# exits-zero failure string turns up there, it belongs here too.
#
# Headless on purpose: nothing is captured, and the dummy rasteriser is faster
# and works over SSH. Override GODOT= if yours is not on PATH.
#
# --fixed-fps on purpose: without it Godot steps the physics against the wall
# clock, so 200 s of manoeuvres took 200 s at 15% of one core, and how many
# ticks landed in a frame — hence the spawn pose and the entry speed — moved
# with the machine's load. Fixed, a frame is exactly one tick and nothing waits:
# the full pad is about 5 s, and a table is byte-identical run to run, serial or
# several at once (the wall rows included), bar the `us/tick` cost columns,
# which read the clock. ⚠️ Rows shift about 0.1 kph against a table graded
# before this flag (entry 63.08 -> 63.22), so re-run the before side.
# ⚠️ 60 is the project's physics tick rate (Godot's default; project.godot does
# not set one) — move the two together.
#
# Needs an imported project: like every --script run, this one loads the
# autoloads, and they name class_name globals that resolve only out of the
# gitignored game/.godot/. On a fresh clone run tools/check.sh first. The failure
# is loud rather than silent — the FATAL grep below catches it — and it names
# itself.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GODOT="${GODOT:-godot}"
TOOL="$ROOT/tools/skidpad_ablation.gd"

if ! command -v "$GODOT" >/dev/null 2>&1; then
	echo "godot not found as '$GODOT' — install it, or set GODOT=/path/to/godot" >&2
	exit 1
fi

FATAL='Parse Error|SCRIPT ERROR|Failed to load script|Failed to compile'

LOG="$(mktemp -t hk-taxi-skidpad)"
trap 'rm -f "$LOG"' EXIT

# ⚠️ The car's own scripts spray SCRIPT ERROR under --script — vehicle_lamps.gd
# resolves its controller by class, which is exactly the lookup that cannot work
# here — so the FATAL grep would fire on every healthy run. Filtered to lines the
# ablation itself is responsible for: anything naming the tool, and the
# parse/compile failures, which name a file either way. (wheel_visual.gd was the
# other one until Q50 deleted it: a VehicleWheel3D moves its own mesh.)
"$GODOT" --headless --fixed-fps 60 --path "$ROOT/game" --script "$TOOL" -- "$@" 2>&1 | tee "$LOG"
status=${PIPESTATUS[0]}

if grep -E "$FATAL" "$LOG" | grep -qv 'vehicle_lamps.gd'; then
	echo >&2
	echo "FAILED — a script error, and Godot still exited 0." >&2
	# ⚠️ A clone that has never been imported fails here, and without this hint it
	# fails as a wall of parse errors naming scripts this tool never touches. A
	# class_name resolves out of .godot/global_script_class_cache.cfg, which only
	# the import scan writes, and the autoloads Godot instantiates around any
	# --script run name four globals between them — the defect tools/check.sh hit
	# at Q119. Named rather than pre-checked: this only refines the message on a
	# run that is already failing, so it can never wave one through.
	#
	# ⚠️ The wording hedges on purpose. A missing cache file cannot tell a fresh
	# clone from an import that was interrupted, or from a Godot that names the
	# file something else — and the remedy is the same either way, so the hint
	# points at it without claiming to know which.
	if [[ ! -f "$ROOT/game/.godot/global_script_class_cache.cfg" ]]; then
		echo "         No class_name cache here, so this clone looks unimported or" >&2
		echo "         half-imported and the autoloads cannot parse. Run tools/check.sh," >&2
		echo "         or godot --headless --path \"$ROOT/game\" --import." >&2
	fi
	exit 1
fi
if ((status != 0)); then
	echo >&2
	echo "FAILED — the ablation exited $status." >&2
	exit "$status"
fi
if ! grep -q 'ABLATION OK' "$LOG"; then
	echo >&2
	echo "FAILED — no ABLATION OK; it died before finishing." >&2
	exit 1
fi
