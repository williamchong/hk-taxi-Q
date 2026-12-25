## The game itself, booted as a player boots it (`Q324`): `main.tscn` loaded
## headless on every listed region, the boot's cover lifted, HOME's PLAY tapped
## through the first-time setup page to a shift, and the taxi driven off under
## the throttle on the road it was placed on.
##
## Every other tool builds the piece it grades; none loads the project's main
## scene, so a `Main` that could not hand the wheel over, a level that placed
## the car on nothing or a menu that never took its first tap passed them all.
## This is the one run where they meet. It grades no fare: `verify_fares` holds
## the loop.
##
## ⚠️ On its own settings and run files, never the player's, pointed there
## before the scene is made: `Main._ready` reads the sound options at once.
## ⚠️ It sends nothing: a `--script` run is the editor's binary, where
## `Analytics.allowed` is false, and that is asserted before the scene loads.
## ⚠️ No `class_name` global is named; the scene's own scripts resolve theirs at
## run time from the cache `check.sh`'s import wrote.
extends "res://tools/verify_tool.gd"

const SettingsScript = preload("res://scripts/core/settings.gd")
const RunSaveScript = preload("res://scripts/core/run_save.gd")
const AnalyticsScript = preload("res://scripts/core/analytics.gd")
const StartMenuScript = preload("res://scripts/ui/start_menu.gd")
const MenuProfileScript = preload("res://scripts/ui/menu_profile.gd")
const MAIN_SCENE: String = "res://scenes/main.tscn"
const SETTINGS_PATH: String = "user://verify_boot_settings.cfg"
const RUN_PATH: String = "user://verify_boot_run.cfg"
## The setup page's DONE under its sheet.
const SETUP_DONE: String = "Centre/Pad/Column/Foot/Done/Button"
## The most frames the boot's cover may take to lift: its own wait for the
## tiles is `MenuProfile.cover_wait_frames`, 600, and the warm-up follows.
const COVER_FRAMES: int = 1500
## How long the throttle is held, in physics ticks: four seconds at 60.
const DRIVE_TICKS: int = 240
## The least the car must have covered by then, and the most it may have
## fallen: a car with no road under it drops further in the first second.
const MOVED_M: float = 5.0
const FALL_M: float = 1.5


func _init() -> void:
	_run.call_deferred()
	_start_watchdog.call_deferred("verify_boot", 90.0)


func _run() -> void:
	# Autoloads register on the first frame.
	await process_frame
	_forget_files()
	SettingsScript.use_file(SETTINGS_PATH)
	RunSaveScript.use_file(RUN_PATH)
	var silent: bool = not AnalyticsScript.allowed()
	_expect(silent, "boot", "this run may send no usage event")
	var scene := load(MAIN_SCENE) as PackedScene if silent else null
	if scene == null:
		if silent:
			_fail("boot", "%s did not load" % MAIN_SCENE)
		_finish("verify_boot")
		return
	var main: Node = scene.instantiate()
	root.add_child(main)
	var menu := main.get("menu") as StartMenuScript
	var level := main.get("level") as Node3D
	var car := level.get("vehicle") as RigidBody3D if level != null else null
	var whole: bool = menu != null and car != null
	_expect(whole, "boot", "Main holds a menu, a level and its car")
	if not whole:
		_finish("verify_boot")
		return
	_expect(bool(car.get("parked")), "boot", "the car stands parked under the menu")
	# The cover stops every tap until its fade ends and it frees itself.
	var waited: int = 0
	while _covered(main, menu) and waited < COVER_FRAMES:
		await process_frame
		waited += 1
	_expect(
		not _covered(main, menu),
		"boot",
		"the boot's cover lifts and the menu takes input (%d frames)" % waited
	)
	# A menu is not a run (`Q339`). Read on the tally in the tree: the engine
	# turns `_process` on as a node readies, whatever its `_init` set.
	var tally: Node = main.get_node_or_null(^"FrameTally")
	_expect(
		tally != null and not bool(tally.call("counting")),
		"boot",
		"no run's frames are counted under the menu"
	)
	await _start_a_shift(menu)
	_expect(
		tally != null and bool(tally.call("counting")),
		"play",
		"the run's frames are counted from PLAY"
	)
	_expect(not is_instance_valid(menu) or menu.is_queued_for_deletion(), "play", "the menu leaves")
	_expect(not bool(car.get("parked")), "play", "the car is handed over, out of the showroom")
	var hud := main.get("hud") as CanvasLayer
	_expect(hud != null and hud.visible, "play", "the HUD shows")
	# `run_frames` on a timer (`Q339`): what this run sends is nothing, so the
	# timer running at the table's step and wired to the send is what is held.
	var report := main.get_node_or_null(^"FramesReport") as Timer
	var step: float = float(load(MenuProfileScript.PATH).get("frames_report_s"))
	_expect(
		(
			report != null
			and not report.is_stopped()
			and is_equal_approx(report.wait_time, step)
			and report.timeout.is_connected(Callable(main, "_track_run_frames"))
		),
		"play",
		"the run_frames timer runs every %.0f s and calls the send" % step
	)
	await _drive(car)
	main.queue_free()
	await process_frame
	SettingsScript.use_file(SettingsScript.PATH)
	RunSaveScript.use_file(RunSaveScript.PATH)
	_forget_files()
	_finish("verify_boot")


func _covered(main: Node, menu: StartMenuScript) -> bool:
	return menu.process_mode == Node.PROCESS_MODE_DISABLED or main.has_node(^"GUI/BootCover")


## HOME's PLAY, the first-time setup page's DONE, then PLAY's shift: taps, as a
## player's come (`Q241`).
func _start_a_shift(menu: StartMenuScript) -> void:
	var pages: Dictionary = StartMenuScript.Page
	await _tap(menu._pages[pages.HOME].get_node("Play/Button"))
	_expect(menu._page == pages.SETUP, "play", "a first PLAY opens the setup page")
	if menu._page == pages.SETUP:
		await _tap(menu._pages[pages.SETUP].get_node(SETUP_DONE))
	_expect(menu._page == pages.PLAY, "play", "DONE leads to the modes")
	if menu._page == pages.PLAY:
		await _tap(menu._pages[pages.PLAY].get_node("Shift/Button"))
	await process_frame


## The throttle held for `DRIVE_TICKS`: the car covers ground and stays on it.
func _drive(car: RigidBody3D) -> void:
	# The car settles onto its wheels before the start is read.
	for _tick: int in 30:
		await physics_frame
	var from: Vector3 = car.global_position
	Input.action_press(&"accelerate")
	for _tick: int in DRIVE_TICKS:
		await physics_frame
	Input.action_release(&"accelerate")
	var to: Vector3 = car.global_position
	var moved_m: float = Vector2(to.x - from.x, to.z - from.z).length()
	_expect(
		moved_m >= MOVED_M,
		"drive",
		"%.1f m covered under the throttle in %d ticks" % [moved_m, DRIVE_TICKS]
	)
	_expect(
		from.y - to.y <= FALL_M and to.is_finite(),
		"drive",
		"the car stays on the road (%.2f m down)" % (from.y - to.y)
	)


## A missing file is the state wanted, so the error is not read.
func _forget_files() -> void:
	for path: String in [SETTINGS_PATH, RUN_PATH]:
		DirAccess.remove_absolute(ProjectSettings.globalize_path(path))
