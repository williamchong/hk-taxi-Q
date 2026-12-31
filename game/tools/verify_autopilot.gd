## The scripted driver on the real city (`Q328`): `main.tscn` booted as a
## scripted run boots it, with `--autopilot=lap` on the command line, and left
## to drive. `check.sh` hands the flags (`AUTOPILOT_TOOLS`), so the level builds
## the driver the way a handset run does; run without them, this fails.
##
## What is held is one whole lap — the Convention Centre's line to the Lockhart
## Road stand and back — inside a time bar, with no reset and no fall, on a fixed 60 Hz
## step with the traffic and the trams off: the lap is then the same drive
## every run. With traffic on it meets what is on the road, which is
## a measurement and not a gate.
##
## ⚠️ No `class_name` global is named; the scene's own scripts resolve theirs at
## run time from the cache `check.sh`'s import wrote.
extends "res://tools/verify_tool.gd"

const MAIN_SCENE: String = "res://scenes/main.tscn"
## Physics ticks left for the car to settle on its wheels and the driver to plan.
const SETTLE_TICKS: int = 30
## The longest a lap may take, in physics ticks: 410 s at 60 Hz. It takes 378,
## and 419 with the car stood at one post in its lane (`Q368`).
const LAP_TICKS: int = 24600
## The least route a lap passes: it is 3,822 m.
const ROUTE_M: float = 2900.0
## The most the car may have dropped: one with no road under it falls further.
const FALL_M: float = 3.0


func _init() -> void:
	_run.call_deferred()
	_start_watchdog.call_deferred("verify_autopilot", 600.0)


func _run() -> void:
	# Autoloads register on the first frame.
	await process_frame
	var scene := load(MAIN_SCENE) as PackedScene
	if scene == null:
		_fail("boot", "%s did not load" % MAIN_SCENE)
		_finish("verify_autopilot")
		return
	var main: Node = scene.instantiate()
	root.add_child(main)
	var level := main.get("level") as Node3D
	var car := level.get("vehicle") as RigidBody3D if level != null else null
	var pilot: Node = level.get_node_or_null(^"Autopilot") if level != null else null
	_expect(car != null, "boot", "Main holds a level and its car")
	_expect(pilot != null, "boot", "--autopilot=lap builds the level a driver")
	if car == null or pilot == null:
		_finish("verify_autopilot")
		return
	for _tick: int in SETTLE_TICKS:
		await physics_frame
	_expect(pilot.is_physics_processing(), "boot", "the driver found its lap and did not give up")
	var from: Vector3 = car.global_position
	var ticks: int = 0
	while int(pilot.get("laps")) < 1 and ticks < LAP_TICKS:
		await physics_frame
		ticks += 1
	var to: Vector3 = car.global_position
	var route_m: float = pilot.get("route_m")
	_expect(
		int(pilot.get("laps")) == 1,
		"drive",
		"a lap in %.1f s, under the %.0f s bar" % [ticks / 60.0, LAP_TICKS / 60.0]
	)
	_expect(
		route_m >= ROUTE_M,
		"drive",
		"%.0f m of route passed (%.0f m covered)" % [route_m, pilot.get("driven_m")]
	)
	_expect(int(pilot.get("recoveries")) == 0, "drive", "no reset was needed")
	_expect(
		to.is_finite() and from.y - to.y <= FALL_M,
		"drive",
		"the car stays on the road (%.2f m down)" % (from.y - to.y)
	)
	main.queue_free()
	await process_frame
	_finish("verify_autopilot")
