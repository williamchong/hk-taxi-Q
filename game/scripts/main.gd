extends Node
## The entry point (`P5-24`): the one node that holds both `World` and `GUI`,
## and therefore the one that may hand the HUD its car.
##
## The guide's rule is that siblings know only their own hierarchies and an
## ancestor mediates; before this the HUD found the first car in a group,
## which crossed the World / GUI boundary from below. A level change swaps
## `World`'s child and hands the next car in here — nothing under `GUI`
## searches for one.
##
## The start menu (`P6-1`) is mediated here for the same reason: it sits under
## `GUI`, the level it holds still sits under `World`, and this is the one node
## that may tell the level to park while the menu is up and to go on `started`.
##
## And the shift's end (`Q162`): on the level's `shift_over` the level parks,
## the best is recorded and a fresh menu opens on the report, whose AGAIN is a
## `started` like the first — the level restarts in place, never reloads.
##
## And the pause (`Q165`, the user's ask): Esc, the HUD's button or the app
## losing the screen pause the TREE — not `DriveLevel.park`, which stands the
## car in the showroom — so the car, the fare's clock, the shift's hour and
## the parked roster hold where they are. A fresh menu on PAUSE runs alone over
## it. RESUME unpauses; the way out parks the level and opens HOME, writing no
## best: half a shift is not a total, though what it did joins the lifetime
## record, saved as the pause opens. A free drive's way out opens its REPORT
## instead (`Q189`): what it banked and how long it drove. This node stays
## pausable — its children would inherit anything else — so the menu's signals
## are what reach it while the tree is held.
##
## And the saved run (`Q253`, the user's ask): what is in play is written to
## `RunSave` as the pause opens — the app losing the screen and END both pass
## through it — as the window closes, at every fare's start and end, and every
## `MenuProfile.autosave_s` of game time for a kill with no notice. HOME offers
## CONTINUE while one is saved; PLAY replaces it and 交更 removes it.
##
## And Android's back (`P6-1`, `Q294`): Godot quits on it by default, mid-fare
## included. With a menu, it does what the cancel key does instead — a drive
## pauses, a page steps back, the pause resumes — and leaves the app only from
## HOME or a REPORT, the pages with nothing behind them.

## How long `--menu-page=pause` drives before it pauses: the chase rig is
## snapped onto the car at start and needs a moment to frame it.
const PAUSE_PAGE_AFTER_S: float = 1.0
## The router is an autoload with no `class_name` (`VehicleController` says
## why), so it is reached by its path and called by name.
const INPUT_ROUTER: NodePath = ^"/root/InputRouter"

## The level in play. Assign in the scene.
@export var level: DriveLevel
## The player's HUD. Assign in the scene.
@export var hud: Hud
## The start menu. Assign in the scene; a scene without one, or a run under
## `--menu=off`, boots straight into the drive as it always did.
@export var menu: StartMenu

## Where a menu opened after the first one goes: the first one's parent.
var _gui: Node = null
## Whether a run has ended, so the next start needs a fresh HUD.
var _ended: bool = false
## The menu over a paused drive, while one is up.
var _pause_menu: StartMenu = null
## Saves the run every `MenuProfile.autosave_s` of game time; a child, so it
## holds with the tree under the pause.
var _autosave: Timer = null
## The run in play's anonymous id and the player's pauses and resets in it
## (`Q278`): kept in `RunSave`, so a CONTINUE goes on counting the same run.
var _run_id: String = ""
var _pauses: int = 0
var _resets: int = 0
## The run in play's frame rate, for `run_ended` (`Q326`) and `run_frames`.
var _frames: FrameTally = null
## Sends `run_frames` every `MenuProfile.frames_report_s` of game time; a
## child, held under the pause as `_autosave` is.
var _frames_report: Timer = null
## `Time.get_ticks_msec` as the boot's cover went up, for `menu_ready`.
var _cover_from_ms: int = 0


func _ready() -> void:
	# The saved sound options, before anything plays.
	Settings.apply_sound()
	ControlOptions.apply_frame_cap()
	# After `World` and `GUI` have readied: children ready first, so the level
	# has placed its car and the HUD has built its plate before this runs.
	if hud == null:
		push_warning("Main has no HUD assigned; the plate and the speed will not draw.")
	if level == null:
		push_warning("Main has no level assigned; the HUD has no car to read.")
		return
	# Under `--menu=off` the menu frees itself in its own `_ready`, which is
	# deferred to the end of this frame, so the export still points at a node
	# that is leaving: its own queued state is the one answer, not a second
	# read of the flag.
	var menu_up: bool = menu != null and not menu.is_queued_for_deletion()
	if menu_up:
		_gui = menu.get_parent()
		get_tree().quit_on_go_back = false
	_hand_over()
	level.shift_over.connect(_on_shift_over)
	if not menu_up:
		return
	# Only a player's run sends anything (`Q256`); a scripted one never starts it.
	if _records_run():
		Analytics.start()
	_frames = FrameTally.new()
	_frames.name = "FrameTally"
	add_child(_frames)
	_follow_run()
	if Cmdline.value(StartMenu.PAGE_ARG).to_lower() == "pause":
		# A frame of the pause is one `drive.sh` run: the drive starts as
		# PLAY would start it and is held once the chase rig has settled.
		menu.queue_free()
		_on_started(DayClock.mode_from_flag())
		# On physics time: the boot's load stalls the wall clock past a second.
		get_tree().create_timer(PAUSE_PAGE_AFTER_S, false, true).timeout.connect(pause)
		return
	level.park()
	level.light_showroom()
	if is_instance_valid(hud):
		hud.visible = false
	_follow_menu(menu)
	_cover_boot(menu)


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed(&"ui_cancel") and _can_pause():
		get_viewport().set_input_as_handled()
		pause()


## The app losing the screen holds the run: a call or a notification must not
## spend a shift. Delivered whether or not the tree is paused, and ignored
## where there is nothing to hold.
func _notification(what: int) -> void:
	match what:
		NOTIFICATION_APPLICATION_PAUSED, NOTIFICATION_APPLICATION_FOCUS_OUT:
			pause(false)
			if what == NOTIFICATION_APPLICATION_PAUSED:
				# The client flushes once a backgrounding, which may have been
				# at the focus lost before this: without a second the event
				# could wait on disk for the next open.
				_track_run_frames()
				Analytics.flush()
		NOTIFICATION_WM_CLOSE_REQUEST:
			_save_run()
		NOTIFICATION_WM_GO_BACK_REQUEST:
			# Deferred: the notification is still walking the tree, and a pause
			# opened inside the walk would hand its new menu the same back.
			_go_back.call_deferred()


## Android's back: a drive in play pauses, a menu takes one step back, and a
## menu with none behind it leaves the app, as Godot's own default would.
func _go_back() -> void:
	if _can_pause():
		pause()
		return
	var shown: StartMenu = _menu_up()
	# None: a frame between two menus, or `--menu=off`, where Godot's own quit
	# was left on.
	if shown == null:
		return
	# HOME and a REPORT stand over a parked car: no run in play to save.
	if not shown.go_back():
		get_tree().quit()


## The menu on screen, if any: the pause over a drive, or the one under `GUI`.
func _menu_up() -> StartMenu:
	if _pause_menu != null:
		return _pause_menu
	if _gui == null:
		return null
	for child: Node in _gui.get_children():
		if child is StartMenu and not child.is_queued_for_deletion():
			return child
	return null


## Only a drive in play pauses: never under `--menu=off` (every scripted run),
## over a menu, or twice.
func _can_pause() -> bool:
	return (
		_gui != null
		and _pause_menu == null
		and level != null
		and level.vehicle != null
		and not level.vehicle.parked
		and not get_tree().paused
	)


## Hold the drive where it stands and put the pause over it. `by_player` is
## false where the app lost the screen: that pause is no sign of the drive.
func pause(by_player: bool = true) -> void:
	if not _can_pause():
		return
	if by_player:
		_pauses += 1
	get_tree().paused = true
	var profile: MenuProfile = load(MenuProfile.PATH) as MenuProfile
	if profile != null:
		ControlOptions.hold_frames(profile.pause_fps)
	# Before anything can end the app: this is also the way out of a run, and
	# nothing moves while the tree is held, so END needs no second save.
	_save_run()
	var shown := StartMenu.new()
	shown.name = "PauseMenu"
	shown.pausing = true
	shown.pausing_shift = _in_shift()
	if not shown.pausing_shift and is_instance_valid(level.fares):
		shown.pause_tally = level.fares.tally
	shown.resumed.connect(_release_pause)
	shown.reset.connect(_on_reset)
	# The options under a pause that something outside the menu must hear: the
	# steering response and a free drive's hour. Never the side: that is a new HUD, which the pause does not offer.
	shown.steering_changed.connect(_on_steering_changed)
	shown.free_time_changed.connect(_on_free_time_changed)
	shown.camera_changed.connect(_on_camera_changed)
	shown.ended.connect(_on_run_ended)
	_gui.add_child(shown)
	_pause_menu = shown


## A free drive's hour picked on its pause: the clock takes it at once.
func _on_free_time_changed() -> void:
	if level.clock != null:
		level.clock.set_free_time(DayClock.free_time())


## RESUME, and the first half of the way out: the pause menu has freed itself
## and the tree runs again.
func _release_pause() -> void:
	_pause_menu = null
	ControlOptions.release_frames()
	get_tree().paused = false


## RESET CAR (`Q229`): the run goes on from the nearest road.
func _on_reset() -> void:
	_resets += 1
	_release_pause()
	level.recover()


## Out of a paused run: the level parks under a fresh HOME as at boot, or a
## free drive's REPORT, and the next PLAY starts clean through
## `DriveLevel.play`. Read before the park: nothing resets the books but
## `play`, and the tally was banked as the pause opened.
func _on_run_ended() -> void:
	var report: StartMenu.Report = _free_report()
	# A shift ended early has no REPORT, but its books are still the run's end.
	if report == null:
		_track_run_ended(_report_of_run(), DayClock.Mode.SHIFT, false)
	else:
		_track_run_ended(report, DayClock.Mode.FREE, false)
	_release_pause()
	level.park()
	_ended = true
	if is_instance_valid(hud):
		hud.visible = false
	_open_menu(report)


## The run's end as an event (`Q256`): `finished` is 交更's alone, END from the
## pause is not. Whole dollars: the cents say nothing a chart needs. A run
## left by a kill sends none: its `run_id` with no end is the abandonment
## (`Q278`).
func _track_run_ended(report: StartMenu.Report, mode: DayClock.Mode, finished: bool) -> void:
	var properties: Dictionary = {
		"run_id": _run_id,
		"mode": _mode_name(mode),
		"finished": finished,
		"total_hkd": roundi(report.total_hkd),
		"deliveries": report.deliveries,
		"bails": report.bails,
		"new_best": report.new_best,
		"driven_s": roundi(_driven_s()),
		"pauses": _pauses,
		"resets": _resets,
	}
	_frames.end()
	properties.merge(_frames.properties())
	Analytics.track("run_ended", properties)


## Count a run's frames from nothing, and its `run_frames` from now: the timer
## has run under the menu, and a first one a few seconds into the drive would
## fall under `FrameTally.MIN_FRAMES` and be lost.
func _begin_frames() -> void:
	_frames.begin()
	if _frames_report != null:
		_frames_report.start()


## The run's frame rate so far, as the app leaves the screen (`Q339`): a run
## left there and never ended sends no `run_ended`, and its frame rate went
## with it. Counted since the run was begun or continued, so the last one of a
## `run_id` is the one to read. Never `run_ended` itself: a run with no end is
## the abandonment (`Q278`). Sent again by a second leaving under one pause,
## the same numbers.
##
## And on `_frames_report`'s timer while the run is in play: an event sent as
## the app leaves reaches the server within a minute about half the time, one
## sent mid-run nearly always.
func _track_run_frames() -> void:
	if _frames == null or not _frames.counting():
		return
	var properties: Dictionary = _frames.properties()
	if properties.is_empty():
		return
	properties["run_id"] = _run_id
	Analytics.track("run_frames", properties)


## A fare's end as an event (`Q256`): delivered or walked, its kind, and what it
## paid in whole dollars — never where it went.
func _track_fare(fare: Fare, delivered: bool) -> void:
	var properties: Dictionary = {
		"run_id": _run_id,
		"kind": str(Fare.Kind.find_key(fare.kind)).to_lower(),
		"fare_s": roundi(maxf(fare.allowance_s - fare.remaining_s, 0.0)),
		"banked_hkd": roundi(fare.banked_hkd),
		"tip_hkd": roundi(fare.tip_hkd),
		"skills": fare.awards.size(),
	}
	Analytics.track("fare_delivered" if delivered else "fare_bailed", properties)


static func _mode_name(mode: DayClock.Mode) -> String:
	return str(DayClock.Mode.find_key(mode)).to_lower()


## Seconds the run has driven, the menu and the pause not counted.
func _driven_s() -> float:
	return level.fares.tally.driven_s if is_instance_valid(level.fares) else 0.0


## `run_started`'s properties (`Q278`): the run, and the options it is driven
## with — every one a choice from a fixed list, as the menu offers them. And
## what the frame rate is read against (`Q339`): the window in real pixels
## (the SDK's `$screen_width` is the stretched canvas), the share of it the 3D
## scene is drawn at, and the screen's refresh rate, -1 where it does not say.
func _run_properties(mode: DayClock.Mode, continued: bool) -> Dictionary:
	var touch: bool = HudLayout.is_touch()
	var window: Vector2i = DisplayServer.window_get_size()
	var properties: Dictionary = {
		"run_id": _run_id,
		"mode": _mode_name(mode),
		"continued": continued,
		"language": Locale.language(),
		"camera": ControlOptions.camera(),
		"frame_cap": ControlOptions.frame_cap(),
		"window_w": window.x,
		"window_h": window.y,
		"scale_3d": snappedf(get_viewport().scaling_3d_scale, 0.01),
		"refresh_hz": roundi(DisplayServer.screen_get_refresh_rate()),
		"touch": touch,
	}
	if touch:
		properties["steering"] = ControlOptions.steering()
		properties["wheel"] = ControlOptions.wheel()
		properties["anchor"] = ControlOptions.anchor()
		properties["steer_side"] = "right" if ControlOptions.steer_on_right() else "left"
		properties["control_size"] = ControlOptions.touch_size()
	return properties


## A new run's anonymous id: random, and nothing else on the device names it.
static func _new_run_id() -> String:
	return Crypto.new().generate_random_bytes(8).hex_encode()


## A free drive's books for its REPORT, or null for a shift ended early, which
## goes HOME: half a shift is not a total.
func _free_report() -> StartMenu.Report:
	if _in_shift():
		return null
	var report: StartMenu.Report = _report_of_run()
	report.mode = DayClock.Mode.FREE
	return report


func _in_shift() -> bool:
	return level.clock != null and level.clock.mode == DayClock.Mode.SHIFT


## The run's books in a REPORT: blank under `--fares=off`, which frees the loop.
func _report_of_run() -> StartMenu.Report:
	var report := StartMenu.Report.new()
	if is_instance_valid(level.fares):
		report.tally = level.fares.tally
		report.total_hkd = level.fares.earned_hkd
		report.deliveries = level.fares.deliveries
		report.bails = level.fares.bails
	return report


## The boot's shaders compiled under a cover (`ShaderWarmup`): the menu takes
## no input until it lifts, so a key cannot start a drive the cover hides.
func _cover_boot(shown: StartMenu) -> void:
	var cover := ShaderWarmup.new()
	cover.name = "BootCover"
	_gui.add_child(cover)
	shown.process_mode = Node.PROCESS_MODE_DISABLED
	cover.finished.connect(_uncover.bind(shown))
	_cover_from_ms = Time.get_ticks_msec()
	cover.warm(level, level.regions, hud if is_instance_valid(hud) else null)


## The cover lifts on a menu that takes input (`Q278`): `boot_ms` from the
## process's start, `warmup_ms` the cover's own share — what an install that
## never starts a run waited through.
func _uncover(shown: StartMenu) -> void:
	if is_instance_valid(shown):
		shown.process_mode = Node.PROCESS_MODE_INHERIT
	var now_ms: int = Time.get_ticks_msec()
	Analytics.track("menu_ready", {"boot_ms": now_ms, "warmup_ms": now_ms - _cover_from_ms})


func _follow_menu(shown: StartMenu) -> void:
	shown.started.connect(_on_started)
	shown.continued.connect(_on_continued)
	shown.language_changed.connect(_on_language_changed)
	shown.steering_changed.connect(_on_steering_changed)
	shown.side_changed.connect(_on_side_changed)
	shown.camera_changed.connect(_on_camera_changed)
	shown.page_shown.connect(level.frame_menu)
	# The page it opened on was shown before anything listened; cut to it.
	level.frame_menu(shown.shot(), true)


## The HUD reads the level's car and fare loop. Guarded for `--hud=off`, where
## the HUD has freed itself before this runs.
func _hand_over() -> void:
	if not is_instance_valid(hud):
		return
	hud.vehicle = level.vehicle
	hud.fares = level.fares
	hud.clock = level.clock
	hud.pause_pressed.connect(pause)
	# No menu, no pause: the button would take a tap and do nothing.
	hud.pausable = _gui != null


func _on_started(mode: DayClock.Mode) -> void:
	# A new run replaces the saved one, before its first save can.
	if _records_run():
		RunSave.clear()
	_run_id = _new_run_id()
	_pauses = 0
	_resets = 0
	_take_the_wheel()
	level.play(mode)
	if is_instance_valid(hud):
		hud.visible = true
	_begin_frames()
	Analytics.track("run_started", _run_properties(mode, false))


## CONTINUE (`Q253`): the saved run HOME read, back where it was left.
func _on_continued(run: RunSave) -> void:
	# A save from before the id was kept goes on as a run of its own.
	_run_id = run.run_id if not run.run_id.is_empty() else _new_run_id()
	_pauses = run.pauses
	_resets = run.resets
	_take_the_wheel()
	level.continue_run(run)
	if is_instance_valid(hud):
		hud.visible = true
	_begin_frames()
	Analytics.track("run_started", _run_properties(run.mode, true))


## A fresh HUD where the last run's receipt and total are still on its face.
func _take_the_wheel() -> void:
	if _ended:
		_ended = false
		_renew_hud()


## 交更 (`Q162`): the level parks under the report, and the run's total is
## weighed against the best. A run with no menu — every scripted one — says
## the total on the log, parks, and writes no record: the best is a player's.
func _on_shift_over() -> void:
	var report: StartMenu.Report = _report_of_run()
	print(
		(
			"shift over: HK$%.1f, %d delivered, %d walked"
			% [report.total_hkd, report.deliveries, report.bails]
		)
	)
	level.park()
	_ended = true
	if is_instance_valid(hud):
		hud.visible = false
	if _gui == null:
		return
	report.new_best = DriverRecord.record_shift(report.total_hkd)
	report.best_hkd = DriverRecord.best_shift_hkd()
	_track_run_ended(report, DayClock.Mode.SHIFT, true)
	_bank_tally(true)
	# The shift is over: there is nothing left of it to continue.
	if _records_run():
		RunSave.clear()
	_open_menu(report)


## What the run has done since the last save, into the lifetime record (`P3-76`,
## `Q169`). `shift_finished` is 交更's alone. Only a player's run: no menu is a
## scripted one, and a run naming a menu page or the sample is taking a frame.
func _bank_tally(shift_finished: bool) -> void:
	if not _records_run():
		return
	DriverRecord.bank_tally(level.fares.tally, shift_finished)


## Whether this run is a player's, whose books and save are written: a menu,
## a fare loop, and no flag taking a frame.
func _records_run() -> bool:
	return (
		_gui != null
		and is_instance_valid(level.fares)
		and level.fares.usable()
		and Cmdline.value(StartMenu.PAGE_ARG).is_empty()
		and Cmdline.value(StartMenu.SAMPLE_ARG).is_empty()
	)


## The run in play into the lifetime books and then into `RunSave` (`Q253`).
## Banked first, so the save's books are the banked ones and a resume adds
## only what follows (`SessionTally.from_dict`). A parked car is no run in
## play — a menu at boot, over a report, or after END — and writes no save.
func _save_run() -> void:
	_bank_tally(false)
	if not _records_run():
		return
	var run: RunSave = level.capture_run()
	if run == null:
		return
	run.run_id = _run_id
	run.pauses = _pauses
	run.resets = _resets
	run.write()
	# Any save restarts the count: the timer bounds the time since the last.
	if _autosave != null:
		_autosave.start()


## The saves a run in play takes besides the pause's: a fare's start and end,
## and the timer. A table with no step saves at those alone, and says so. And
## the timer its `run_frames` go out on (`Q339`).
func _follow_run() -> void:
	if not _records_run():
		return
	level.fares.boarded.connect(_save_run.unbind(1))
	level.fares.delivered.connect(_save_run.unbind(1))
	level.fares.bailed.connect(_save_run.unbind(1))
	level.fares.delivered.connect(_track_fare.bind(true))
	level.fares.bailed.connect(_track_fare.bind(false))
	var profile: MenuProfile = load(MenuProfile.PATH) as MenuProfile
	if profile != null and profile.frames_report_s > 0.0:
		_frames_report = Timer.new()
		_frames_report.name = "FramesReport"
		_frames_report.wait_time = profile.frames_report_s
		_frames_report.process_callback = Timer.TIMER_PROCESS_PHYSICS
		_frames_report.timeout.connect(_track_run_frames)
		add_child(_frames_report)
		_frames_report.start()
	if profile == null or profile.autosave_s <= 0.0:
		push_warning(
			(
				"Main: no autosave_s in %s; the run saves at the pause and fares only"
				% MenuProfile.PATH
			)
		)
		return
	_autosave = Timer.new()
	_autosave.name = "Autosave"
	_autosave.wait_time = profile.autosave_s
	_autosave.process_callback = Timer.TIMER_PROCESS_PHYSICS
	_autosave.timeout.connect(_save_run)
	add_child(_autosave)
	_autosave.start()


## A fresh menu over the parked level: on the report, or on HOME for none.
func _open_menu(report: StartMenu.Report) -> void:
	var shown := StartMenu.new()
	shown.name = "StartMenu"
	shown.report = report
	_gui.add_child(shown)
	_follow_menu(shown)


## The HUD built every language-bound label at boot from `Locale`, so a new
## language is a new HUD: the old one is retired and a fresh one readied in its
## place, hidden until start like the first. Re-instanced rather than re-labelled
## inside `hud.gd`, so the HUD keeps one build path and the check that grades it
## grades the one that ships.
func _on_language_changed(_code: String) -> void:
	_renew_hud()


## The steering thumb's response was picked again: the router reads it. Safe
## over a paused drive — the thumbs were let go as the pause began.
func _on_steering_changed() -> void:
	_tell_router(&"refresh_options")


## The drive's camera was picked again: the rig takes it, at once under a
## pause and from the drive's first tick under the boot menu.
func _on_camera_changed() -> void:
	if level.camera_rig != null:
		level.camera_rig.use_view()


## The thumbs swapped sides: the zones are built afresh, and the HUD with them,
## since it draws the wheel and the pedal where the thumbs rest.
func _on_side_changed() -> void:
	_tell_router(&"rebuild_zones")
	_renew_hud()


## Call `method` on the router, where there is one: a scene run without the
## autoload has no thumbs to tell.
func _tell_router(method: StringName) -> void:
	var router: Node = get_node_or_null(INPUT_ROUTER)
	if router != null:
		router.call(method)


func _renew_hud() -> void:
	if not is_instance_valid(hud):
		return
	var gui: Node = hud.get_parent()
	var retired: Hud = hud
	retired.name = "HudRetired"
	retired.queue_free()
	hud = Hud.new()
	hud.name = "Hud"
	gui.add_child(hud)
	hud.visible = false
	_hand_over()
