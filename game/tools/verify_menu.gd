extends "res://tools/verify_tool.gd"

## The start menu's two contracts (`P6-1`): its tables load whole, and the
## credits say what the licences require them to say.
##
## ⚠️ **Runs without a built region**, like `verify_hud.gd`: both tables are
## committed tuning, so CI checks them on every push — and a wording edit to a
## licence text is exactly the change that lands on a branch with no city.
##
## **Why the wording is asserted and not read.** Hard rule 6 says attribution
## is stronger than naming a source: the screen must acknowledge the
## Government's and the relevant organisations' OWNERSHIP of the intellectual
## property rights and name BOTH portals, and `LICENSING.md` adds the typeface's
## CC BY credit that must travel with every distributed copy. A credits screen
## that drifted off one of those phrases would still render perfectly, so the
## phrases are the check — in both languages, because the menu shows one.
##
## ⚠️ **Nothing here references a `class_name` global.** A `--script` tool that
## does fails to parse on a fresh clone, where the class cache has not been
## written, and the SceneTree then exits **0** having checked nothing.
## `ARCHITECTURE.md` records the trap; everything is `preload`ed by path.
##
## 🔴 This tool can print `ok` having checked nothing if a preloaded script
## fails to compile — `verify_hud.gd` explains — which is why only
## `check.sh`'s exit code means anything.

const HandsetScript = preload("res://scripts/core/handset.gd")
const MenuProfileScript = preload("res://scripts/ui/menu_profile.gd")
const MenuShotScript = preload("res://scripts/camera/menu_shot.gd")
const MenuTextScript = preload("res://scripts/ui/menu_text.gd")
const GuideCardScript = preload("res://scripts/ui/guide_card.gd")
const EngineNoticesScript = preload("res://scripts/ui/engine_notices.gd")
const SettingsScript = preload("res://scripts/core/settings.gd")
const StartMenuScript = preload("res://scripts/ui/start_menu.gd")
const SessionTallyScript = preload("res://scripts/fares/session_tally.gd")
const ExamSheetScript = preload("res://scripts/fares/exam_sheet.gd")
const FareScript = preload("res://scripts/fares/fare.gd")
const StreetPlateScript = preload("res://scripts/ui/street_plate.gd")
const SheetImageScript = preload("res://scripts/ui/sheet_image.gd")
const DayClockScript = preload("res://scripts/world/day_clock.gd")
const ControlOptionsScript = preload("res://scripts/input/control_options.gd")
const LoadingCoverScript = preload("res://scripts/ui/loading_cover.gd")
const ShaderWarmupScript = preload("res://scripts/ui/shader_warmup.gd")
const FareTariffScript = preload("res://scripts/fares/fare_tariff.gd")
const HudStyleScript = preload("res://scripts/ui/hud_style.gd")
const HudLayoutScript = preload("res://scripts/ui/hud_layout.gd")
const RunSaveScript = preload("res://scripts/core/run_save.gd")
const GeneratedRegionsScript = preload("res://scripts/city/generated_regions.gd")

## The file the settings round trip writes, never the player's own.
const SETTINGS_PATH: String = "user://verify_menu_settings.cfg"
## The file the saved-run round trip writes, never the player's run: every
## HOME this tool builds reads it, so none shows a run this machine drove.
const RUN_PATH: String = "user://verify_menu_run.cfg"
## The iPhone Air's home bar: `--safe-area`'s 30 of a 1368 x 630 window's
## height, as a share of the canvas.
const AIR_HOME_BAR_SHARE: float = 30.0 / 630.0
## The menus `_check_fits_glass` holds to a phone's glass.
const GLASS_MENUS: PackedStringArray = ["boot", "shift pause", "free pause"]

## Every string the menu asks for, so a row missing from the table is a
## failure here and not a bracketed key on screen.
const KEYS: PackedStringArray = [
	"title",
	"subtitle",
	"start",
	"continue",
	"saved_run",
	"shift",
	"free",
	"best",
	"handover",
	"report_fares",
	"new_best",
	"again",
	"menu",
	"loading",
	"paused",
	"resume",
	"reset_car",
	"end_shift",
	"end_drive",
	"driven",
	"again_free",
	"record",
	"record_runs",
	"sheet_title",
	"sheet_bonus",
	"sheet_penalty",
	"sheet_count",
	"sheet_subtotal",
	"sheet_meter",
	"sheet_time",
	"sheet_floored",
	"sheet_total",
	"sheet_walked",
	"sheet_best_slide",
	"sheet_best_flight",
	"sheet_best_pass",
	"sheet_best_speed",
	"sheet_best_combo",
	"sheet_bests",
	"sheet_sums",
	"sheet_combo",
	"sheet_save",
	"sheet_saved",
	"sheet_save_failed",
	"guide",
	"options",
	"credits",
	"back",
	"language",
	"language_zh",
	"language_en",
	"time",
	"time_cycle",
	"time_day",
	"time_night",
	"sound",
	"sound_on",
	"sound_off",
	"volume",
	"music",
	"controls",
	"display",
	"privacy",
	"analytics",
	"privacy_policy",
	"steering",
	"steering_gentle",
	"steering_normal",
	"steering_sharp",
	"anchor",
	"anchor_relative",
	"anchor_fixed",
	"wheel",
	"wheel_spin",
	"wheel_slide",
	"touch_size",
	"touch_size_small",
	"touch_size_normal",
	"touch_size_large",
	"handbrake",
	"handbrake_left",
	"handbrake_right",
	"side",
	"side_left",
	"side_right",
	"frame_rate",
	"frame_120",
	"frame_60",
	"frame_30",
	"notices",
	"notices_title",
	"notices_lead",
]
const LANGUAGES: PackedStringArray = ["en", "zh"]

## The phrases the credits must carry, per language. The English is
## `DATA_SOURCES.md`'s drafted text; the Chinese is its rendering.
const REQUIRED: Dictionary = {
	"en":
	[
		"Government of the Hong Kong Special Administrative Region",
		"DATA.GOV.HK",
		"Common Spatial Data Infrastructure (CSDI) Portal",
		"Leisure and Cultural Services Department",
		"Buildings Department",
		"Food and Environmental Hygiene Department",
		"own the intellectual property rights",
		"does not endorse",
		"Free HK Kai",
		"Creative Commons Attribution 4.0",
		"Noto Sans HK",
		"Bakudai",
		"Knewave",
		"SIL Open Font License 1.1",
		"Godot Engine",
	],
	"zh":
	[
		"香港特別行政區政府",
		"資料一線通",
		"空間數據共享平台",
		"康樂及文化事務署",
		"屋宇署",
		"食物環境衞生署",
		"擁有該等數據的知識產權",
		"並不認可",
		"自由香港楷書",
		"署名 4.0 國際",
		"Noto Sans HK",
		"莫大毛筆",
		"Knewave",
		"SIL Open Font License 1.1",
		"Godot Engine",
	],
}

## The profile's keys that draw something and therefore may not be zero.
const POSITIVE: PackedStringArray = [
	"shot_response",
	"button_gap_px",
	"option_label_px",
	"choice_px",
	"card_pad_px",
	"card_feather_px",
	"volume_step",
	"volume_track_px",
	"credits_pad_px",
	"ledger_row_px",
	"ledger_rule_px",
	"ledger_count_px",
	"ledger_money_px",
	"ledger_gutter_px",
	"ledger_gap_px",
	"ledger_head_size",
	"ledger_head_size_zh",
	"ledger_title_size",
	"ledger_title_size_zh",
	"ledger_total_size",
	"ledger_total_size_zh",
	"ledger_total_row_px",
	"ledger_stacked_scale",
	"ledger_stacked_width_px",
	"sheet_image_scale",
	"title_size",
	"title_size_zh",
	"subtitle_size",
	"subtitle_size_zh",
	"button_size",
	"button_size_zh",
	"heading_size",
	"heading_size_zh",
	"page_heading_size",
	"page_heading_size_zh",
	"option_label_size",
	"option_label_size_zh",
	"body_size",
	"body_size_zh",
	"autosave_s",
	"cover_wait_frames",
	"cover_settle_frames",
	"cover_warm_frames",
	"cover_fade_s",
	"warm_distance_m",
	"warm_size_m",
]
const POSITIVE_VECTORS: PackedStringArray = [
	"margin_px", "button_px", "credits_px", "guide_px", "guide_picture_px", "ledger_px"
]
## A camera shot per page (`MenuShot`), and its keys that may not be zero. The
## yaw is left out: 0 is behind the car, a value.
const SHOTS: PackedStringArray = [
	"shot_home", "shot_play", "shot_options", "shot_sheet", "shot_report"
]
const SHOT_POSITIVE: PackedStringArray = ["distance_m", "height_m", "fov_deg"]


func _init() -> void:
	RunSaveScript.use_file(RUN_PATH)
	RunSaveScript.clear()
	_check_profile()
	_check_text()
	_check_notices()
	_check_settings()
	_check_record()
	_check_run_save()
	_check_splash()
	# The pause needs a tree, and autoloads register on the first frame.
	_check_pause.call_deferred()
	_start_watchdog.call_deferred("verify_menu", 30.0)


## The menu over a paused drive (`Q165`): it runs alone over the paused tree,
## its END names the run, HOW TO PLAY leads back to it and not HOME, and the
## key that paused resumes — once, the menu leaving.
func _check_pause() -> void:
	await process_frame
	var menu := StartMenuScript.new()
	menu.pausing = true
	menu.pausing_shift = true
	var resumes: Array[int] = [0]
	menu.resumed.connect(func() -> void: resumes[0] += 1)
	paused = true
	root.add_child(menu)
	await process_frame
	var pages: Dictionary = menu._pages
	var page: Control = pages.get(StartMenuScript.Page.PAUSE)
	_expect(
		menu.process_mode == Node.PROCESS_MODE_ALWAYS and page != null and page.visible,
		"pause",
		"the pause opens on its page and runs over the paused tree"
	)
	if page == null:
		paused = false
		_finish("verify_menu")
		return
	var text := MenuTextScript.load_text()
	var end: Button = page.get_node("End/Button")
	_expect(
		end.text in [text.say("end_shift", "en"), text.say("end_shift", "zh")],
		"pause",
		"a shift's way out is END SHIFT"
	)
	(page.get_node("Guide/Button") as Button).pressed.emit()
	var guide: Control = pages.get(StartMenuScript.Page.GUIDE)
	(guide.get_node("Centre/Pad/Column/Foot/Back/Button") as Button).pressed.emit()
	_expect(page.visible and not guide.visible, "pause", "HOW TO PLAY's way back is the pause")
	var cancel := InputEventAction.new()
	cancel.action = &"ui_cancel"
	cancel.pressed = true
	menu._unhandled_input(cancel)
	_expect(
		resumes[0] == 1 and menu.is_queued_for_deletion(),
		"pause",
		"the key that paused resumes, and the menu leaves"
	)
	paused = false
	await _check_pause_reset()
	await _check_back_taps()
	await _check_continue()
	await _check_fits_glass()
	await _check_options()
	await _check_sheet()
	await _check_stacked()
	await _check_loading()
	await _check_warmup()
	_finish("verify_menu")


## The pause's RESET CAR (`Q229`): on a shift's pause and a free drive's, it
## says so once and the menu leaves, as RESUME does — `Main` unpauses on it.
func _check_pause_reset() -> void:
	for pausing_shift: bool in [true, false]:
		var menu := StartMenuScript.new()
		menu.pausing = true
		menu.pausing_shift = pausing_shift
		var resets: Array[int] = [0]
		var others: Array[int] = [0]
		menu.reset.connect(func() -> void: resets[0] += 1)
		menu.resumed.connect(func() -> void: others[0] += 1)
		menu.ended.connect(func() -> void: others[0] += 1)
		paused = true
		root.add_child(menu)
		await process_frame
		var page: Control = menu._pages.get(StartMenuScript.Page.PAUSE)
		var button: Button = page.get_node_or_null("Reset/Button") if page != null else null
		if button != null:
			button.pressed.emit()
		_expect(
			resets[0] == 1 and others[0] == 0 and menu.is_queued_for_deletion(),
			"pause",
			(
				"RESET CAR on a %s's pause says so once, alone, and the menu leaves"
				% ("shift" if pausing_shift else "free drive")
			)
		)
		if not menu.is_queued_for_deletion():
			menu.queue_free()
		paused = false
		await process_frame


## BACK tapped over and over from a group under a shift's pause (the user's
## report): every column grows from one corner, so each BACK lands where the
## page under it has its last choice, which on PAUSE is END. The taps reach
## PAUSE and stop there, the run going on; END asks again, its BACK in that
## spot, and only the END beside it ends the run, once. Taps, not presses
## (`Q241`).
func _check_back_taps() -> void:
	var menu: StartMenuScript = await _menu_for(false, false, true, true)
	var ends: Array[int] = [0]
	menu.ended.connect(func() -> void: ends[0] += 1)
	var pages: Dictionary = StartMenuScript.Page
	paused = true
	await _tap(menu._pages[pages.PAUSE].get_node("Options/Button"))
	await _tap(menu._pages[pages.OPTIONS].get_node("Sound/Button"))
	var back: Button = menu._pages[pages.SOUND].get_node("Back/Button")
	var spot: Vector2 = _centre(back)
	var walked: Array[int] = []
	for tap: int in 5:
		await _tap_at(spot)
		if not is_instance_valid(menu) or menu.is_queued_for_deletion():
			break
		walked.append(menu._page)
	_expect(
		(
			ends[0] == 0
			and walked.size() == 5
			and walked.slice(0, 2) == [pages.OPTIONS, pages.PAUSE]
			and pages.END in walked
		),
		"pause",
		"BACK tapped five times from SOUND walks to PAUSE and never ends the run: %s" % [walked]
	)
	if not is_instance_valid(menu) or menu.is_queued_for_deletion():
		paused = false
		await process_frame
		return
	if menu._page != pages.END:
		await _tap(menu._pages[pages.PAUSE].get_node("End/Button"))
	await _tap(menu._pages[pages.END].get_node("End/Button"))
	var gone: bool = not is_instance_valid(menu) or menu.is_queued_for_deletion()
	_expect(
		ends[0] == 1 and gone, "pause", "END asked again ends the run once, and the menu leaves"
	)
	if not gone:
		menu.queue_free()
	paused = false
	await process_frame


## `control`'s centre in the window's pixels, where a tap lands.
func _centre(control: Control) -> Vector2:
	return (
		root.get_final_transform()
		* (control.get_global_transform_with_canvas() * (control.size / 2.0))
	)


## A left click pressed and released on `control`'s centre.
func _tap(control: Control) -> void:
	await _tap_at(_centre(control))


## A left click pressed and released at `at`, through the root's GUI as a
## player's would come, a frame each.
func _tap_at(at: Vector2) -> void:
	for pressed: bool in [true, false]:
		var click := InputEventMouseButton.new()
		click.button_index = MOUSE_BUTTON_LEFT
		click.pressed = pressed
		click.position = at
		click.global_position = at
		root.push_input(click)
		await process_frame
	await process_frame


## The sound on OPTIONS' SOUND page: the slider is heard and saved as it moves with its
## line renamed, the bottom of its travel is silence, and OFF mutes the bus
## whatever the slider says. On the check's own file, like `_check_settings`.
func _check_options() -> void:
	_forget_settings_file()
	SettingsScript.use_file(SETTINGS_PATH)
	var master: int = AudioServer.get_bus_index(SettingsScript.MASTER_BUS)
	var menu := StartMenuScript.new()
	root.add_child(menu)
	await process_frame
	var page: Control = menu._pages.get(StartMenuScript.Page.SOUND)
	var slider: HSlider = page.get_node_or_null("VolumeLine/VolumeSlider") if page != null else null
	_expect(slider != null, "options", "SOUND carries the volume slider")
	if slider != null:
		_expect(
			slider.value == 1.0 and slider.step == menu._profile.volume_step,
			"options",
			"the slider stands at the saved level on the table's notch"
		)
		slider.value = 0.5
		_expect(
			(
				SettingsScript.volume() == 0.5
				and is_equal_approx(
					AudioServer.get_bus_volume_db(master), SettingsScript.level_db(0.5)
				)
				and not AudioServer.is_bus_mute(master)
			),
			"options",
			"the slider at half is saved and heard: %.1f dB" % AudioServer.get_bus_volume_db(master)
		)
		_expect(
			"50" in (page.get_node("VolumeLine/Volume") as Label).text,
			"options",
			"the line over the slider reads 50%"
		)
		slider.value = 0.0
		_expect(AudioServer.is_bus_mute(master), "options", "the slider at nothing is silence")
		slider.value = 0.5
		_expect(
			not AudioServer.is_bus_mute(master),
			"options",
			"raised from nothing, the bus sounds again"
		)
		(page.get_node("SoundsLine/Sounds/Off/Button") as Button).pressed.emit()
		_expect(
			not SettingsScript.sound_on() and AudioServer.is_bus_mute(master),
			"options",
			"OFF is saved and mutes the bus"
		)
		# The press rebuilt the page: the marker moved, and ON is the choice left.
		await process_frame
		page = menu._pages.get(StartMenuScript.Page.SOUND)
		_expect(
			(
				(page.get_node("SoundsLine/Sounds/Off/Button") as Button).disabled
				and (page.get_node("VolumeLine/VolumeSlider") as HSlider).value == 0.5
			),
			"options",
			"the rebuilt page marks OFF and keeps the slider's level"
		)
		(page.get_node("SoundsLine/Sounds/On/Button") as Button).pressed.emit()
		_expect(
			SettingsScript.sound_on() and not AudioServer.is_bus_mute(master),
			"options",
			"ON sounds again at the slider's level"
		)
		await process_frame
		await _check_music(menu, master)
	menu.queue_free()
	await _check_groups()
	await _check_free_page()
	await _check_go_back()
	_forget_settings_file()
	SettingsScript.use_file(SettingsScript.PATH)
	for bus: int in [master, AudioServer.get_bus_index(SettingsScript.MUSIC_BUS)]:
		AudioServer.set_bus_mute(bus, false)
		AudioServer.set_bus_volume_db(bus, 0.0)


## The music's own switch and level under the sound's (`Q246`): they move the
## Music bus and never the Master, and the sound's leave the Music bus alone.
func _check_music(menu: Node, master: int) -> void:
	var music: int = AudioServer.get_bus_index(SettingsScript.MUSIC_BUS)
	var page: Control = menu._pages.get(StartMenuScript.Page.SOUND)
	var slider: HSlider = page.get_node_or_null("MusicVolumeLine/MusicVolumeSlider")
	_expect(
		(
			music >= 0
			and slider != null
			and page.get_node_or_null("MusicLine/Music/Off/Button") != null
		),
		"options",
		"SOUND carries the music's switch and slider, and the layout its bus"
	)
	if music < 0 or slider == null:
		return
	var master_db: float = AudioServer.get_bus_volume_db(master)
	slider.value = 0.5
	_expect(
		(
			SettingsScript.music_volume() == 0.5
			and is_equal_approx(AudioServer.get_bus_volume_db(music), SettingsScript.level_db(0.5))
			and AudioServer.get_bus_volume_db(master) == master_db
			and "50" in (page.get_node("MusicVolumeLine/MusicVolume") as Label).text
		),
		"options",
		"the music's slider at half is saved, named and heard on its bus alone"
	)
	slider.value = 0.0
	_expect(
		AudioServer.is_bus_mute(music) and not AudioServer.is_bus_mute(master),
		"options",
		"the music's slider at nothing silences the music and nothing else"
	)
	slider.value = 0.5
	(page.get_node("MusicLine/Music/Off/Button") as Button).pressed.emit()
	_expect(
		(
			not SettingsScript.music_on()
			and AudioServer.is_bus_mute(music)
			and not AudioServer.is_bus_mute(master)
			and SettingsScript.sound_on()
		),
		"options",
		"the music's OFF is saved and mutes the music alone"
	)
	await process_frame
	page = menu._pages.get(StartMenuScript.Page.SOUND)
	_expect(
		(
			(page.get_node("MusicLine/Music/Off/Button") as Button).disabled
			and not (page.get_node("SoundsLine/Sounds/Off/Button") as Button).disabled
			and (page.get_node("MusicVolumeLine/MusicVolumeSlider") as HSlider).value == 0.5
		),
		"options",
		"the rebuilt page marks the music's OFF, not the sound's, and keeps its level"
	)
	(page.get_node("MusicLine/Music/On/Button") as Button).pressed.emit()
	_expect(
		SettingsScript.music_on() and not AudioServer.is_bus_mute(music),
		"options",
		"the music's ON plays again at its slider's level"
	)
	await process_frame


## OPTIONS is a list of groups, a page each (`Q223`): which are listed is the
## device's and the menu's, a list of one is skipped, the way back is one
## step, and a pause never offers what needs a new HUD — the language, the
## thumbs' sides. The hour is a free drive's pause's alone (the user's ask):
## never HOME's OPTIONS, never a shift's pause. The camera is every menu's
## DISPLAY (`Q274`), so a desk lists DISPLAY too.
func _check_groups() -> void:
	var pages: Dictionary = StartMenuScript.Page
	var desk: StartMenuScript = await _menu_for(false, false, false)
	_expect(
		desk._shown_groups == [pages.SOUND, pages.DISPLAY, pages.LANGUAGE, pages.PRIVACY],
		"groups",
		"a desk lists SOUND, DISPLAY, LANGUAGE and PRIVACY"
	)
	var list: Control = desk._pages[pages.OPTIONS]
	_expect(
		(
			list.get_node_or_null("Sound/Button") != null
			and list.get_node_or_null("Language/Button") != null
			and list.get_node_or_null("Controls") == null
		),
		"groups",
		"the list carries a choice per group and none for CONTROLS"
	)
	var display: Control = desk._pages[pages.DISPLAY]
	_expect(
		(
			display.get_node_or_null("CamerasLine/Cameras") != null
			and display.get_node_or_null("FrameCapsLine/FrameCaps") == null
			and display.get_node_or_null("TimesLine/Times") == null
		),
		"groups",
		"a desk's boot DISPLAY is the camera alone: no frame cap, no hour"
	)
	await _check_camera(desk)
	desk._show(pages.SOUND)
	var cancel := InputEventAction.new()
	cancel.action = &"ui_cancel"
	cancel.pressed = true
	desk._unhandled_input(cancel)
	var on_list: bool = desk._page == pages.OPTIONS
	desk._unhandled_input(cancel)
	_expect(
		on_list and desk._page == pages.HOME,
		"groups",
		"back from a group is the list, and back from the list is HOME"
	)
	# PRIVACY's switch saves the usage events' consent (`Q256`); a verify run is
	# an editor build, so `Analytics` saves it and starts nothing.
	var was_on: bool = SettingsScript.analytics_on()
	(
		(desk._pages[pages.PRIVACY].get_node("AnalyticsLine/Analytics/Off/Button") as Button)
		. pressed
		. emit()
	)
	await process_frame
	var off_saved: bool = not SettingsScript.analytics_on()
	(
		(desk._pages[pages.PRIVACY].get_node("AnalyticsLine/Analytics/On/Button") as Button)
		. pressed
		. emit()
	)
	await process_frame
	_expect(
		was_on and off_saved and SettingsScript.analytics_on(),
		"groups",
		"PRIVACY is on by default, and its OFF and ON are saved"
	)
	# Google Play wants the policy linked inside the app: PRIVACY POLICY opens
	# the address both stores' listings give, tapped as a player would.
	var opened: PackedStringArray = []
	desk._open_url = func(url: String) -> Error:
		opened.append(url)
		return OK
	desk._show(pages.PRIVACY)
	await process_frame
	await _tap(desk._pages[pages.PRIVACY].get_node("Policy/Button"))
	var metadata: String = (
		ProjectSettings.globalize_path("res://../fastlane/metadata").simplify_path()
	)
	var listed: PackedStringArray = []
	for locale: String in DirAccess.get_directories_at(metadata):
		var path: String = metadata.path_join(locale).path_join("privacy_url.txt")
		listed.append(FileAccess.get_file_as_string(path).strip_edges())
	_expect(
		(
			opened.size() == 1
			and not opened[0].is_empty()
			and listed.size() >= 2
			and Array(listed).all(func(url: String) -> bool: return url == opened[0])
		),
		"groups",
		"PRIVACY POLICY opens the stores' privacy address: %s, listed %s" % [opened, listed]
	)
	desk.queue_free()

	# The response is a slid wheel's (`Q251`): CONTROLS offers it under SLIDE.
	SettingsScript.set_wheel("slide")
	var phone: StartMenuScript = await _menu_for(true, true, false)
	_expect(
		(
			phone._shown_groups
			== [pages.SOUND, pages.CONTROLS, pages.DISPLAY, pages.LANGUAGE, pages.PRIVACY]
		),
		"groups",
		"a phone lists all five"
	)
	_expect(
		phone._pages[pages.DISPLAY].get_node_or_null("TimesLine/Times") == null,
		"groups",
		"a phone's boot DISPLAY is the frame cap alone, never the hour"
	)
	var steerings: Array[int] = [0]
	var sides: Array[int] = [0]
	phone.steering_changed.connect(func() -> void: steerings[0] += 1)
	phone.side_changed.connect(func() -> void: sides[0] += 1)
	var controls: Control = phone._pages[pages.CONTROLS]
	_expect(
		(
			(
				controls.get_node("SteeringsLine/Steerings").get_child_count()
				== ControlOptionsScript.STEERINGS.size()
			)
			and (controls.get_node("SteeringsLine/Steerings/Normal/Button") as Button).disabled
			and (controls.get_node("SidesLine/Sides/Left/Button") as Button).disabled
		),
		"groups",
		"CONTROLS offers the three responses and the two sides, the shipped ones marked"
	)
	(controls.get_node("SteeringsLine/Steerings/Sharp/Button") as Button).pressed.emit()
	(controls.get_node("SidesLine/Sides/Right/Button") as Button).pressed.emit()
	_expect(
		(
			SettingsScript.steering() == "sharp"
			and SettingsScript.steer_on_right()
			and steerings[0] == 1
			and sides[0] == 1
		),
		"groups",
		"a pick of each is saved and said once"
	)
	(
		(phone._pages[pages.DISPLAY].get_node("FrameCapsLine/FrameCaps/Fps30/Button") as Button)
		. pressed
		. emit()
	)
	_expect(SettingsScript.frame_cap() == 30, "groups", "a phone's DISPLAY saves the 30 fps cap")
	await process_frame
	controls = phone._pages[pages.CONTROLS]
	_expect(
		(
			(controls.get_node("SteeringsLine/Steerings/Sharp/Button") as Button).disabled
			and (controls.get_node("SidesLine/Sides/Right/Button") as Button).disabled
			and (
				(
					phone._pages[pages.DISPLAY].get_node("FrameCapsLine/FrameCaps/Fps30/Button")
					as Button
				)
				. disabled
			)
		),
		"groups",
		"the rebuilt pages mark the picks"
	)
	# CONTROL SIZE (`Q276`), on DISPLAY: NORMAL marked as shipped, LARGE saved
	# and said.
	var phone_display: Node = phone._pages[pages.DISPLAY]
	var sized_normal: bool = (
		controls.get_node_or_null("TouchSizesLine/TouchSizes") == null
		and (phone_display.get_node("TouchSizesLine/TouchSizes/Normal/Button") as Button).disabled
		and not (
			(phone_display.get_node("TouchSizesLine/TouchSizes/Large/Button") as Button).disabled
		)
	)
	(phone_display.get_node("TouchSizesLine/TouchSizes/Large/Button") as Button).pressed.emit()
	_expect(
		sized_normal and SettingsScript.touch_size() == "large" and steerings[0] == 2,
		"groups",
		"DISPLAY's CONTROL SIZE marks NORMAL, and LARGE is saved and said once"
	)
	await process_frame
	controls = phone._pages[pages.CONTROLS]
	SettingsScript.set_touch_size("")
	# Tapping SPIN takes the response away, and SLIDE brings it back.
	(controls.get_node("WheelsLine/Wheels/Spin/Button") as Button).pressed.emit()
	await process_frame
	var spun_hides: bool = (
		phone._pages[pages.CONTROLS].get_node_or_null("SteeringsLine/Steerings") == null
	)
	(
		(phone._pages[pages.CONTROLS].get_node("WheelsLine/Wheels/Slide/Button") as Button)
		. pressed
		. emit()
	)
	await process_frame
	_expect(
		(
			spun_hides
			and phone._pages[pages.CONTROLS].get_node_or_null("SteeringsLine/Steerings") != null
		),
		"groups",
		"SPIN hides STEERING RESPONSE, and SLIDE shows it again"
	)
	phone.queue_free()

	var held: StartMenuScript = await _menu_for(true, true, true)
	_expect(
		held._shown_groups == [pages.SOUND, pages.CONTROLS, pages.DISPLAY],
		"groups",
		"a phone's pause lists SOUND, CONTROLS and DISPLAY, never LANGUAGE"
	)
	_expect(
		(
			held._pages[pages.CONTROLS].get_node_or_null("SteeringsLine/Steerings") != null
			and held._pages[pages.DISPLAY].get_node_or_null("TouchSizesLine/TouchSizes") != null
			and held._pages[pages.CONTROLS].get_node_or_null("SidesLine/Sides") == null
			and held._pages[pages.DISPLAY].get_node_or_null("FrameCapsLine/FrameCaps") != null
			and held._pages[pages.DISPLAY].get_node_or_null("TimesLine/Times") != null
			and not held._pages.has(pages.LANGUAGE)
		),
		"groups",
		"its CONTROLS has no sides; DISPLAY the size, cap and hour; no LANGUAGE"
	)
	SettingsScript.set_wheel("")
	_expect(
		held._pages[pages.PAUSE].get_node_or_null("Options/Button") != null,
		"groups",
		"the pause offers OPTIONS"
	)
	held.queue_free()

	var held_desk: StartMenuScript = await _menu_for(false, false, true, true)
	held_desk._show(held_desk._options_page())
	var held_on_list: bool = held_desk._page == pages.OPTIONS
	held_desk._show(held_desk._back_of(held_desk._page))
	_expect(
		(
			held_desk._shown_groups == [pages.SOUND, pages.DISPLAY]
			and held_on_list
			and held_desk._page == pages.PAUSE
			and held_desk._pages[pages.DISPLAY].get_node_or_null("TimesLine/Times") == null
		),
		"groups",
		"a desk's shift pause has the sound and the camera, never the hour; back is the pause"
	)
	held_desk.queue_free()

	# A touch screen that is no phone (`Q276`): no frame cap, but DISPLAY for
	# the controls' size, on a shift's pause too.
	var touch_shift: StartMenuScript = await _menu_for(true, false, true, true)
	var display_page: Node = touch_shift._pages.get(pages.DISPLAY)
	_expect(
		(
			touch_shift._shown_groups == [pages.SOUND, pages.CONTROLS, pages.DISPLAY]
			and display_page != null
			and display_page.get_node_or_null("TouchSizesLine/TouchSizes") != null
			and display_page.get_node_or_null("FrameCapsLine/FrameCaps") == null
		),
		"groups",
		"a touch screen's shift pause has DISPLAY for the controls' size, without a frame cap"
	)
	touch_shift.queue_free()
	await _check_pause_hour()


## A free drive's pause at a desk (the user's ask): OPTIONS lists SOUND and
## DISPLAY, and DISPLAY's three hours mark the saved one; a pick is saved, said
## once to the drive, and marked on the rebuilt page.
func _check_pause_hour() -> void:
	var pages: Dictionary = StartMenuScript.Page
	SettingsScript.set_free_time("day")
	var held: StartMenuScript = await _menu_for(false, false, true)
	var changes: Array[int] = [0]
	held.free_time_changed.connect(func() -> void: changes[0] += 1)
	_expect(
		held._shown_groups == [pages.SOUND, pages.DISPLAY],
		"hour",
		"a desk's free pause lists SOUND and DISPLAY"
	)
	var times: Node = held._pages[pages.DISPLAY].get_node_or_null("TimesLine/Times")
	_expect(
		(
			times != null
			and times.get_child_count() == 3
			and (times.get_node("Day/Button") as Button).disabled
			and held._pages[pages.DISPLAY].get_node_or_null("FrameCapsLine/FrameCaps") == null
		),
		"hour",
		"its DISPLAY offers the three hours with ALWAYS DAY marked, and no frame cap"
	)
	if times != null:
		(times.get_node("Night/Button") as Button).pressed.emit()
		(times.get_node("Day/Button") as Button).pressed.emit()
		await process_frame
		times = held._pages[pages.DISPLAY].get_node("TimesLine/Times")
		_expect(
			(
				SettingsScript.free_time() == "day"
				and changes[0] == 2
				and (times.get_node("Day/Button") as Button).disabled
			),
			"hour",
			"NIGHT and then DAY are saved and said once each, and the page marks the last"
		)
		(times.get_node("Cycle/Button") as Button).pressed.emit()
		_expect(
			SettingsScript.free_time() == "cycle" and changes[0] == 3,
			"hour",
			"DAY TO NIGHT is saved and said"
		)
	held.queue_free()
	SettingsScript.set_free_time("day")
	await process_frame


## FREE MODE's hour (the user's ask): PLAY's FREE opens a page of the three,
## the saved one focused; a pick saves it and starts a free drive, once; BACK
## and the cancel key are PLAY.
func _check_free_page() -> void:
	var pages: Dictionary = StartMenuScript.Page
	SettingsScript.set_free_time("day")
	var menu: StartMenuScript = await _menu_for(false, false, false)
	var modes: Array[int] = []
	menu.started.connect(func(mode: int) -> void: modes.append(mode))
	menu._show(pages.PLAY)
	(menu._pages[pages.PLAY].get_node("Free/Button") as Button).pressed.emit()
	var free: Control = menu._pages.get(pages.FREE)
	_expect(
		(
			menu._page == pages.FREE
			and modes.is_empty()
			and free.get_node_or_null("Cycle/Button") != null
			and menu._first.get(pages.FREE) == free.get_node("Day/Button")
		),
		"free",
		"FREE opens the hours, starts nothing, and focuses the saved ALWAYS DAY"
	)
	var cancel := InputEventAction.new()
	cancel.action = &"ui_cancel"
	cancel.pressed = true
	menu._unhandled_input(cancel)
	var back_on_play: bool = menu._page == pages.PLAY
	menu._show(pages.FREE)
	(free.get_node("Back/Button") as Button).pressed.emit()
	_expect(
		back_on_play and menu._page == pages.PLAY, "free", "the cancel key and BACK lead to PLAY"
	)
	menu._show(pages.FREE)
	(free.get_node("Night/Button") as Button).pressed.emit()
	_expect(
		(
			modes.size() == 1
			and modes[0] == DayClockScript.Mode.FREE
			and SettingsScript.free_time() == "night"
			and menu.is_queued_for_deletion()
		),
		"free",
		"ALWAYS NIGHT is saved, a free drive starts once, and the menu leaves"
	)
	await process_frame
	var again: StartMenuScript = await _menu_for(false, false, false)
	_expect(
		again._first.get(pages.FREE) == again._pages[pages.FREE].get_node("Night/Button"),
		"free",
		"the next FREE focuses the hour last picked"
	)
	again.queue_free()
	SettingsScript.set_free_time("day")
	await process_frame


## Android's back (`Q294`) through `go_back`, the cancel key's own step: one
## page back at a time to HOME, and false there and on a REPORT, the pages
## `Main` leaves the app from.
func _check_go_back() -> void:
	var pages: Dictionary = StartMenuScript.Page
	var menu: StartMenuScript = await _menu_for(false, false, false)
	menu._show(pages.NOTICES)
	var steps: Array[int] = []
	var moved: Array[bool] = []
	for i: int in 3:
		moved.append(menu.go_back())
		steps.append(menu._page)
	_expect(
		moved == [true, true, false] and steps == [pages.CREDITS, pages.HOME, pages.HOME],
		"back",
		"back steps NOTICES → CREDITS → HOME, then has nowhere to go (read %s %s)" % [moved, steps]
	)
	menu.queue_free()
	var report := StartMenuScript.new()
	report.report = StartMenuScript.Report.new()
	root.add_child(report)
	await process_frame
	_expect(
		report._page == pages.REPORT and not report.go_back() and report._page == pages.REPORT,
		"back",
		"a REPORT has nothing behind it"
	)
	report.queue_free()
	await process_frame


## A menu in the tree for `_check_groups`: on a touch screen or not, a phone
## or not, the boot menu or the pause, a shift's or a free drive's.
func _menu_for(
	touch: bool, phone: bool, pausing: bool, pausing_shift: bool = false
) -> StartMenuScript:
	var menu := StartMenuScript.new()
	menu.stacked = touch
	menu.phone = phone
	menu.pausing = pausing
	menu.pausing_shift = pausing_shift
	root.add_child(menu)
	await process_frame
	return menu


## The boot splash (`Q209`): the taxi standing still, on the cover's own field,
## so the letterbox, the splash and the cover that follows are one colour.
func _check_splash() -> void:
	var image: String = str(ProjectSettings.get_setting("application/boot_splash/image", ""))
	_expect(
		image == "res://assets/authored/loading/boot_splash.png" and FileAccess.file_exists(image),
		"splash",
		"the boot splash is tools/make_splash.py's image, and it is there (read %s)" % image
	)
	var style := load(HudStyleScript.PATH) as HudStyleScript
	var field: Color = ProjectSettings.get_setting("application/boot_splash/bg_color", Color.BLACK)
	_expect(
		style != null and field.is_equal_approx(style.plate_field),
		"splash",
		"the splash's field is HudStyle.plate_field (read %s)" % field
	)


## The loading cover's meter (`Q209`): the flag fall at nothing loaded, the full
## fare and every cell at the end, and never backwards.
func _check_loading() -> void:
	var cover := LoadingCoverScript.new()
	root.add_child(cover)
	await process_frame
	var tariff := load(FareTariffScript.PATH) as FareTariffScript
	var drawing: Dictionary = cover._drawing
	_expect(not drawing.is_empty(), "loading", "the taxi's drawing loads")
	if drawing.is_empty() or tariff == null:
		cover.queue_free()
		return
	var spec: Dictionary = drawing["meter"]
	var cells: int = int(spec["bar_cells"])
	_expect(
		is_equal_approx(cover.fare_hkd(), tariff.flagfall_hkd) and cover.lit_cells() == 0,
		"loading",
		(
			"nothing loaded reads the flag fall, no cell lit (read %.1f, %d)"
			% [cover.fare_hkd(), cover.lit_cells()]
		)
	)
	_expect(
		cover._meter.text == "%.1f" % tariff.flagfall_hkd,
		"loading",
		"the LED shows the fare (read %s)" % cover._meter.text
	)
	cover.progress = 0.5
	cover.progress = 0.2
	_expect(
		is_equal_approx(cover.progress, 0.5) and cover.lit_cells() == roundi(cells * 0.5),
		"loading",
		"the meter never runs back (read %.2f, %d cells)" % [cover.progress, cover.lit_cells()]
	)
	cover.progress = 2.0
	_expect(
		is_equal_approx(cover.fare_hkd(), float(spec["full_hkd"])) and cover.lit_cells() == cells,
		"loading",
		(
			"done reads the full fare and every cell (read %.1f, %d)"
			% [cover.fare_hkd(), cover.lit_cells()]
		)
	)
	var text := MenuTextScript.load_text()
	_expect(
		cover._line == "%s · %s" % [text.say("loading", "zh"), text.say("loading", "en")],
		"loading",
		"the line is menu_text.json's loading row in both languages, as the splash draws it"
	)
	cover.queue_free()
	await process_frame


## The cover over the menu (`ShaderWarmup`): its meter only rises frame to frame
## and is full when the cover starts to fade, on the path with no city to wait on.
func _check_warmup() -> void:
	var warmup := ShaderWarmupScript.new()
	root.add_child(warmup)
	var level := Node3D.new()
	root.add_child(level)
	var seen: Array[float] = []
	var at_finish: Array[float] = []
	var loading: LoadingCover = warmup._loading
	warmup.finished.connect(func() -> void: at_finish.append(loading.progress))
	warmup.warm(level, null, null)
	var frames: int = 0
	while at_finish.is_empty() and frames < 600:
		seen.append(loading.progress)
		await process_frame
		frames += 1
	var rising: bool = true
	for i: int in range(1, seen.size()):
		rising = rising and seen[i] >= seen[i - 1]
	_expect(
		rising and seen.size() > 2 and seen[-1] > seen[0],
		"loading",
		(
			"the cover's meter rises frame by frame (%d frames, %.2f → %.2f)"
			% [
				seen.size(),
				seen[0] if not seen.is_empty() else -1.0,
				seen[-1] if not seen.is_empty() else -1.0
			]
		)
	)
	_expect(
		at_finish.size() == 1 and is_equal_approx(at_finish[0], 1.0),
		"loading",
		"the meter is full as the cover starts to fade (read %s)" % [at_finish]
	)
	level.queue_free()
	await process_frame


## A phone's 成績表 (`Q206`): one column in a scroll, the same rows by the same
## names, REPORT's sheet right of its column and never over it, RECORD's
## buttons on the glass, and the saved picture the whole card, not its window.
func _check_stacked() -> void:
	var tally: SessionTallyScript = SessionTallyScript.sample()
	var report := StartMenuScript.new()
	report.stacked = true
	report.report = StartMenuScript.Report.new()
	report.report.tally = tally
	root.add_child(report)
	await process_frame
	await process_frame
	var ledger: Control = report._root.get_node_or_null("Ledger")
	var card: Node = report._root.get_node_or_null(
		"Ledger/Pad/Column/%s/%s/Card" % [StartMenuScript.SCROLL, StartMenuScript.GUTTER]
	)
	_expect(card != null, "stacked", "REPORT's sheet stands in a scroll")
	if card == null:
		report.queue_free()
		return
	_expect(
		(
			(card.get_node("Tables") as BoxContainer).vertical
			and (card.get_node("Books") as BoxContainer).vertical
		),
		"stacked",
		"the tables and the books stack, one over the other"
	)
	_expect(
		(card.get_node("Books/Sums/Total/Value") as Label).text == "%.1f" % tally.total_hkd(),
		"stacked",
		"the stacked total reads the books' sum"
	)
	_expect(
		(
			card.get_node("Books").get_index() < card.get_node("Tables").get_index()
			and card.get_node("Books/Sums").get_index() < card.get_node("Books/Bests").get_index()
		),
		"stacked",
		"a phone reads the sums first: the total is on the scroll's first screen"
	)
	var column: Control = report._pages[StartMenuScript.Page.REPORT]
	_expect(
		ledger.get_global_rect().position.x >= column.get_global_rect().end.x,
		"stacked",
		"REPORT's sheet stands right of its column, never over the total"
	)
	var stacked_size: int = (card.get_node("Tables/Bonus/drift/Name") as Label).get_theme_font_size(
		&"font_size"
	)
	_expect(
		stacked_size > report._profile.body_size,
		"stacked",
		"the stacked sheet's type is larger than the desk's"
	)
	report._show(StartMenuScript.Page.RECORD)
	await process_frame
	await process_frame
	var record: Control = report._pages[StartMenuScript.Page.RECORD]
	var record_column: Control = record.get_node(StartMenuScript.SHEET_COLUMN)
	var foot: Control = record_column.get_node("Foot")
	_expect(
		report._root.get_global_rect().grow(1.0).encloses(foot.get_global_rect()),
		"stacked",
		"RECORD's buttons stay inside the safe area"
	)
	var scroll: Control = record_column.get_node(StartMenuScript.SCROLL)
	var record_card: Control = scroll.get_node("%s/Card" % StartMenuScript.GUTTER)
	var handset: Resource = load("res://tuning/hud_layout_touch.tres")
	_expect(
		record_card.size.y > (handset.get("design_size") as Vector2).y,
		"stacked",
		"a full sheet is taller than a handset's canvas, so the phone scrolls"
	)
	var staged: SubViewport = SheetImageScript.stage(record_column, report._profile, report._style)
	_expect(
		staged.size_2d_override.y > record_card.size.y,
		"stacked",
		"the saved picture holds the whole card, not the scroll's window"
	)
	staged.free()
	report.queue_free()


## The 成績表 (`P3-76`): two tables, every row reading the tally's numbers, on
## REPORT, a free drive's PAUSE and RECORD, and none on a shift's PAUSE; every
## word on it in the Kai.
func _check_sheet() -> void:
	var tally: SessionTallyScript = SessionTallyScript.sample()
	var text := MenuTextScript.load_text()

	var report := StartMenuScript.new()
	report.report = StartMenuScript.Report.new()
	report.report.tally = tally
	root.add_child(report)
	await process_frame
	var page: Control = report._pages.get(StartMenuScript.Page.REPORT)
	var ledger: Node = report._root.get_node_or_null("Ledger")
	if ledger == null or page == null or not page.visible:
		_fail("sheet", "REPORT has no ledger beside its column")
		report.queue_free()
		return
	var card: Node = ledger.get_node("Pad/Column/Card")
	for skill: int in SessionTallyScript.BONUSES:
		var row: Node = card.get_node("Tables/Bonus/%s" % ExamSheetScript.key_of(skill))
		_expect(
			(row.get_node("Count") as Label).text == str(tally.counts[skill]),
			"sheet",
			"%s's count reads the tally" % ExamSheetScript.key_of(skill)
		)
		_expect(
			(row.get_node("Money") as Label).text == "+" + "%.1f" % tally.banked[skill],
			"sheet",
			"%s's money reads the tally, signed" % ExamSheetScript.key_of(skill)
		)
		_expect(
			(row.get_node("Combo") as Label).text == "×%d" % tally.combo_best[skill],
			"sheet",
			"%s's best combo reads the tally (Q205)" % ExamSheetScript.key_of(skill)
		)
	for skill: int in SessionTallyScript.PENALTIES:
		var row: Node = card.get_node("Tables/Penalty/%s" % ExamSheetScript.key_of(skill))
		_expect(
			(row.get_node("Money") as Label).text == "−" + "%.1f" % -tally.banked[skill],
			"sheet",
			"%s docks with a proper minus" % ExamSheetScript.key_of(skill)
		)
	_expect(
		(card.get_node("Books/Sums/Total/Value") as Label).text == "%.1f" % tally.total_hkd(),
		"sheet",
		"the total is the books' sum"
	)
	_expect(
		card.get_node_or_null("Books/Sums/Floored") != null, "sheet", "a floored tip has its line"
	)
	_expect(
		(card.get_node("Books/Bests/Pass/Value") as Label).text == "0.18 m",
		"sheet",
		"the closest pass reads in metres"
	)
	_expect(
		(card.get_node("Books/Bests/Combo/Value") as Label).text == "×11",
		"sheet",
		"the best combo's total reads as a multiplier"
	)
	var total_px: int = _type_px(card.get_node("Books/Sums/Total/Value"))
	var title_px: int = _type_px(card.get_node("Books/Sums/Head/Name"))
	var row_px: int = _type_px(card.get_node("Tables/Bonus/drift/Name"))
	var head_px: int = _type_px(card.get_node("Tables/Bonus/Head/Count"))
	_expect(
		total_px > title_px and title_px > row_px and row_px > head_px,
		"sheet",
		(
			"four ranks of type: the total over a title over a row over a head (%d, %d, %d, %d)"
			% [total_px, title_px, row_px, head_px]
		)
	)
	_expect(
		_ink(card.get_node("Tables/Bonus/drift/Name")).is_equal_approx(report._style.plate_ink),
		"sheet",
		"a row something happened on is in the sheet's ink"
	)
	_expect(
		card.get_node("Tables").get_index() < card.get_node("Books").get_index(),
		"sheet",
		"at a desk the tables stand over the books"
	)
	_expect(
		card.get_node_or_null("Tables/Penalty/crash/Combo") == null,
		"sheet",
		"a penalty has no combo column: it ends a combo, never joins one"
	)
	_check_image_of(report._profile, report._style, page, ledger.get_node("Pad/Column"), tally)
	report._show(StartMenuScript.Page.HOME)
	await process_frame
	_expect(not (ledger as CanvasItem).visible, "sheet", "the ledger leaves with its page")
	report._show(StartMenuScript.Page.REPORT)
	await process_frame
	_expect((ledger as CanvasItem).visible, "sheet", "and comes back with it")
	report.queue_free()

	var fresh := StartMenuScript.new()
	fresh.report = StartMenuScript.Report.new()
	root.add_child(fresh)
	await process_frame
	var empty: Node = fresh._root.get_node("Ledger/Pad/Column/Card")
	_expect(
		(
			(empty.get_node("Books/Bests/Slide/Value") as Label).text == "—"
			and (empty.get_node("Books/Bests/Combo/Value") as Label).text == "—"
			and empty.get_node_or_null("Books/Sums/Floored") == null
			and empty.get_node_or_null("Books/Sums/Walked") == null
		),
		"sheet",
		"an empty run has no best, no floor line and no loss line"
	)
	_expect(
		(
			_ink(empty.get_node("Tables/Bonus/drift/Name")).is_equal_approx(fresh._style.chip_muted)
			and (_ink(empty.get_node("Tables/Penalty/crash/Money")).is_equal_approx(
				fresh._style.chip_muted
			))
			and _ink(empty.get_node("Books/Bests/Slide/Value")).is_equal_approx(
				fresh._style.chip_muted
			)
			and empty.get_node_or_null("Tables/Bonus/drift") != null
		),
		"sheet",
		"a row nothing happened on stays on the sheet, muted"
	)
	_expect(fresh._pages.has(StartMenuScript.Page.RECORD), "sheet", "RECORD is a page off HOME")
	var record: Control = fresh._pages[StartMenuScript.Page.RECORD]
	# Shown, so its containers have laid it out: the picture is sized off it.
	fresh._show(StartMenuScript.Page.RECORD)
	await process_frame
	var record_column: Node = record.get_node("Centre/Pad/Column")
	_expect(
		record_column.get_node_or_null("Foot/Save/Button") != null,
		"image",
		"RECORD offers SAVE RESULT beside BACK"
	)
	var staged: SubViewport = SheetImageScript.stage(record_column, fresh._profile, fresh._style)
	var foot: Control = record_column.get_node("Foot")
	_expect(
		(
			staged.get_node_or_null("Pad/Column/Foot") == null
			and staged.get_node_or_null("Pad/Column/Top/Heading") != null
			and (
				staged.size_2d_override.y
				< (record_column as Control).size.y + 2 * fresh._profile.credits_pad_px
			)
			and staged.size_2d_override.y > (record_column as Control).size.y - foot.size.y
		),
		"image",
		"RECORD's picture has its heading and none of its buttons, nor their room"
	)
	staged.free()
	fresh.queue_free()

	for pausing_free: bool in [true, false]:
		var over := StartMenuScript.new()
		over.pausing = true
		over.pausing_shift = not pausing_free
		if pausing_free:
			over.pause_tally = tally
		root.add_child(over)
		await process_frame
		_expect(
			(over._root.get_node_or_null("Ledger") != null) == pausing_free,
			"sheet",
			"a free drive's PAUSE has the sheet; a shift's has not"
		)
		_expect(
			(
				(over._pages[StartMenuScript.Page.PAUSE].get_node_or_null("Save") != null)
				== pausing_free
			),
			"image",
			"SAVE RESULT is where the sheet is, on a free drive's PAUSE alone"
		)
		var end_key: String = "end_drive" if pausing_free else "end_shift"
		_expect(
			(
				(over._pages[StartMenuScript.Page.PAUSE].get_node("End/Button") as Button).text
				in [text.say(end_key, "en"), text.say(end_key, "zh")]
			),
			"free",
			"a free drive's way out is END DRIVE, a shift's END SHIFT"
		)
		over.queue_free()

	await _check_free_report(tally, text)

	var kai: Font = load(str(StreetPlateScript.load_tuning().get("font_zh", ""))) as Font
	_expect(kai != null, "sheet", "the Kai loads")
	if kai == null:
		return
	for key: String in KEYS:
		if not key.begins_with("sheet_") and not key.begins_with("record"):
			continue
		var said: String = text.say(key, "zh")
		for index: int in said.length():
			if said.unicode_at(index) > 0x2FFF and not kai.has_char(said.unicode_at(index)):
				_fail("sheet", "the Kai has no '%s' for %s" % [said[index], key])


func _type_px(label: Node) -> int:
	return (label as Label).get_theme_font_size(&"font_size")


func _ink(label: Node) -> Color:
	return (label as Label).get_theme_color(&"font_color")


## A free drive's REPORT (the user's ask): its name for the heading, the time
## driven where a shift has its best, and AGAIN a free drive, not a shift.
func _check_free_report(tally: SessionTallyScript, text: MenuTextScript) -> void:
	for case: Array in [[0.0, "0:00"], [65.9, "1:05"], [3599.0, "59:59"], [3729.0, "1:02:09"]]:
		_expect(
			StartMenuScript.duration_text(case[0]) == case[1],
			"free",
			"%.1f s reads %s" % [case[0], case[1]]
		)
	var menu := StartMenuScript.new()
	menu.report = StartMenuScript.Report.new()
	menu.report.mode = DayClockScript.Mode.FREE
	menu.report.tally = tally
	var modes: Array[int] = []
	menu.started.connect(func(mode: int) -> void: modes.append(mode))
	root.add_child(menu)
	await process_frame
	var page: Control = menu._pages.get(StartMenuScript.Page.REPORT)
	var language: String = menu._language
	var driven: Label = page.get_node_or_null("Driven") as Label
	_expect(
		(
			driven != null
			and (
				driven.text
				== text.say("driven", language) % StartMenuScript.duration_text(tally.driven_s)
			)
			and page.get_node_or_null("Best") == null
			and (page.get_node("Heading") as Label).text == text.say("free", language)
		),
		"free",
		"a free drive's REPORT reads its time driven under its name, and no best"
	)
	(page.get_node("Again/Button") as Button).pressed.emit()
	_expect(
		modes == [DayClockScript.Mode.FREE], "free", "its AGAIN starts a free drive, not a shift"
	)


func _check_profile() -> void:
	var profile: Resource = load(MenuProfileScript.PATH)
	if profile == null or profile.get_script() != MenuProfileScript:
		_fail("profile", "%s did not load as a MenuProfile" % MenuProfileScript.PATH)
		return
	for key: String in POSITIVE:
		var value: Variant = profile.get(key)
		_expect(
			(value is float or value is int) and float(value) > 0.0,
			"profile",
			"%s is %s (> 0)" % [key, value]
		)
	for key: String in POSITIVE_VECTORS:
		var value: Variant = profile.get(key)
		_expect(
			value is Vector2 and (value as Vector2).x > 0.0 and (value as Vector2).y > 0.0,
			"profile",
			"%s is %s (both > 0)" % [key, value]
		)
	for key: String in SHOTS:
		_check_shot(key, profile.get(key) as Resource)


func _check_shot(key: String, shot: Resource) -> void:
	if shot == null or shot.get_script() != MenuShotScript:
		_fail("profile", "%s is not a MenuShot" % key)
		return
	for field: String in SHOT_POSITIVE:
		var value: float = shot.get(field)
		_expect(value > 0.0, "profile", "%s.%s is %s (> 0)" % [key, field, value])
	# The pitch looks down on the car — a positive would look at the sky.
	var pitch: float = shot.get("pitch_deg")
	_expect(pitch < 0.0, "profile", "%s.pitch_deg is %s (< 0)" % [key, pitch])
	# Never a still frame: a still menu stalls a capture on "no frame drawn".
	var turn: float = shot.get("turn_period_s")
	var sway: float = shot.get("sway_deg")
	var sway_period: float = shot.get("sway_period_s")
	_expect(
		turn > 0.0 or (sway > 0.0 and sway_period > 0.0),
		"profile",
		"%s turns or sways (turn %s s, sway %s deg / %s s)" % [key, turn, sway, sway_period]
	)


func _check_text() -> void:
	var text: RefCounted = MenuTextScript.load_text()
	if not text.loaded:
		_fail("text", "%s did not load" % MenuTextScript.PATH)
		return
	for key: String in KEYS:
		for language: String in LANGUAGES:
			var said: String = text.say(key, language)
			_expect(not said.begins_with("["), "text", "%s/%s reads %s" % [key, language, said])

	var credits: Array = text.credits
	_expect(
		credits.size() >= 4, "credits", "%d entries (data, typeface, engine, code)" % credits.size()
	)
	for language: String in LANGUAGES:
		var whole: String = ""
		for index: int in credits.size():
			var entry: Variant = credits[index]
			if not entry is Dictionary:
				_fail("credits", "entry %d is not an object" % index)
				continue
			var heading: String = MenuTextScript.pick(
				(entry as Dictionary).get("heading"), language, ""
			)
			var body: String = MenuTextScript.pick((entry as Dictionary).get("body"), language, "")
			_expect(
				not heading.is_empty(), "credits", "entry %d has a %s heading" % [index, language]
			)
			_expect(not body.is_empty(), "credits", "entry %d has a %s body" % [index, language])
			whole += heading + "\n" + body + "\n"
		for phrase: String in REQUIRED[language]:
			_expect(whole.contains(phrase), "credits", '%s says "%s"' % [language, phrase])

	# The guide: every step captioned in both languages and drawn by a
	# picture that exists.
	var guide: Array = text.guide
	_expect(guide.size() >= 4, "guide", "%d steps" % guide.size())
	for index: int in guide.size():
		var entry: Variant = guide[index]
		if not entry is Dictionary:
			_fail("guide", "step %d is not an object" % index)
			continue
		var picture: String = str((entry as Dictionary).get("picture", ""))
		_expect(
			GuideCardScript.KINDS.has(picture),
			"guide",
			'step %d draws "%s" (one of %s)' % [index, picture, GuideCardScript.KINDS]
		)
		for language: String in LANGUAGES:
			var heading: String = MenuTextScript.pick(
				(entry as Dictionary).get("heading"), language, ""
			)
			var body: String = MenuTextScript.pick((entry as Dictionary).get("body"), language, "")
			_expect(not heading.is_empty(), "guide", "step %d has a %s heading" % [index, language])
			_expect(not body.is_empty(), "guide", "step %d has a %s body" % [index, language])


## The engine's third-party notices (`LICENSING.md` item 5): the composed
## text names every component the engine's table lists and carries every
## licence's text whole, so a build ships its notices in full, not the MIT
## screen alone. Read from the running engine, so what is checked is what
## ships from this version.
func _check_notices() -> void:
	var text: String = EngineNoticesScript.compose()
	_expect(
		text.length() > Engine.get_license_text().length(), "notices", "more than the MIT screen"
	)
	var components: Array = Engine.get_copyright_info()
	_expect(
		components.size() >= 50,
		"notices",
		"%d components in the engine's table" % components.size()
	)
	var missing: PackedStringArray = []
	for component: Dictionary in components:
		var name: String = str(component.get("name", ""))
		if not text.contains(name):
			missing.append(name)
	_expect(
		missing.is_empty(), "notices", "every component named (missing %s)" % ", ".join(missing)
	)
	for required: String in ["Godot Engine", "Jolt Physics"]:
		_expect(text.contains(required), "notices", 'names "%s"' % required)
	var licences: Dictionary = Engine.get_license_info()
	_expect(licences.size() >= 10, "notices", "%d licences in the engine's table" % licences.size())
	var unquoted: PackedStringArray = []
	for id: String in licences:
		if not text.contains(str(licences[id]).strip_edges()):
			unquoted.append(id)
	_expect(
		unquoted.is_empty(),
		"notices",
		"every licence text whole (missing %s)" % ", ".join(unquoted)
	)
	# The bundled add-ons' licences (`Q256`): the MIT notice read off the file
	# the release shipped in, so an add-on cannot ship without it.
	for addon: String in EngineNoticesScript.ADDONS:
		var notice: String = FileAccess.get_file_as_string(EngineNoticesScript.ADDONS[addon])
		_expect(
			not notice.is_empty() and text.contains(addon) and text.contains(notice.strip_edges()),
			"notices",
			"%s's licence carried whole" % addon
		)


## No language is saved on a first run, and a choice survives a restart: each
## read after `use_file`, which forgets the cached file as a new run would.
func _check_settings() -> void:
	_forget_settings_file()
	SettingsScript.use_file(SETTINGS_PATH)
	_expect(SettingsScript.language() == "", "settings", "no language with nothing saved")
	for code: String in ["en", "zh"]:
		SettingsScript.set_language(code)
		# The disk read first, apart from `Settings`: a cache kept across
		# `use_file` would answer the restart below from memory.
		var disk := ConfigFile.new()
		_expect(
			(
				disk.load(SETTINGS_PATH) == OK
				and disk.get_value(SettingsScript.SECTION, SettingsScript.KEY_LANGUAGE) == code
			),
			"settings",
			"the language saved %s is on disk" % code
		)
		SettingsScript.use_file(SETTINGS_PATH)
		_expect(
			SettingsScript.language() == code,
			"settings",
			"the language saved %s reads %s after a restart" % [code, code]
		)

	# Free mode keeps the daylight until the option says otherwise (`Q162`).
	_expect(SettingsScript.free_time() == "day", "settings", "free mode's hour is the day unsaved")
	SettingsScript.set_free_time("night")
	SettingsScript.set_free_time("dusk")
	_expect(
		SettingsScript.free_time() == "night",
		"settings",
		"ALWAYS NIGHT is saved, and a word that is no hour is not"
	)
	# The sound: on and full until the options say otherwise, and a level off
	# the slider's ends is held to them.
	_expect(
		SettingsScript.sound_on() and SettingsScript.volume() == 1.0,
		"settings",
		"the sound is on and full unsaved"
	)
	# Written past `set_volume`, as a hand's edit of the file would be: the
	# read holds the level, whatever the file says.
	var edited: Array[bool] = []
	for raw: float in [1.7, -0.3]:
		var hand := ConfigFile.new()
		hand.load(SETTINGS_PATH)
		hand.set_value(SettingsScript.SECTION, SettingsScript.KEY_VOLUME, raw)
		hand.save(SETTINGS_PATH)
		SettingsScript.use_file(SETTINGS_PATH)
		edited.append(SettingsScript.volume() == clampf(raw, 0.0, 1.0))
	_expect(
		edited == [true, true], "settings", "a level edited off the slider's ends reads its end"
	)
	SettingsScript.set_sound_on(false)
	SettingsScript.set_volume(0.5)
	SettingsScript.use_file(SETTINGS_PATH)
	_expect(
		not SettingsScript.sound_on() and SettingsScript.volume() == 0.5,
		"settings",
		"the sound off at half reads so after a restart"
	)
	SettingsScript.set_sound_on(true)
	SettingsScript.set_volume(1.0)
	# The music (`Q246`): on and full unsaved, its own two keys, held to the
	# slider's ends like the sound's.
	_expect(
		SettingsScript.music_on() and SettingsScript.music_volume() == 1.0,
		"settings",
		"the music is on and full unsaved"
	)
	var hand_music := ConfigFile.new()
	hand_music.load(SETTINGS_PATH)
	hand_music.set_value(SettingsScript.SECTION, SettingsScript.KEY_MUSIC_VOLUME, 1.7)
	hand_music.save(SETTINGS_PATH)
	SettingsScript.use_file(SETTINGS_PATH)
	_expect(
		SettingsScript.music_volume() == 1.0,
		"settings",
		"a music level edited past full reads full"
	)
	SettingsScript.set_music_on(false)
	SettingsScript.set_music_volume(0.25)
	SettingsScript.use_file(SETTINGS_PATH)
	_expect(
		(
			not SettingsScript.music_on()
			and SettingsScript.music_volume() == 0.25
			and SettingsScript.sound_on()
			and SettingsScript.volume() == 1.0
		),
		"settings",
		"the music off at a quarter reads so after a restart, the sound untouched"
	)
	SettingsScript.set_music_on(true)
	SettingsScript.set_music_volume(1.0)
	# The thumbs and the frame cap (`Q223`): the shipped scheme until picked,
	# and a cap the game does not offer reads the first that it does.
	_expect(
		(
			SettingsScript.steering() == ""
			and not SettingsScript.steer_on_right()
			and SettingsScript.frame_cap() == 60
		),
		"settings",
		"no steering pick, steering on the left and 60 fps unsaved"
	)
	SettingsScript.set_frame_cap(45)
	_expect(SettingsScript.frame_cap() == 60, "settings", "a cap not offered reads 60")
	# 120 is a 120 Hz screen's alone, a pick and never the default.
	var fast: PackedInt32Array = ControlOptionsScript.caps_for(120.0)
	var slow: PackedInt32Array = ControlOptionsScript.caps_for(60.0)
	_expect(
		(
			fast == PackedInt32Array([120, 60, 30])
			and slow == PackedInt32Array([60, 30])
			and ControlOptionsScript.caps_for(-1.0) == slow
		),
		"settings",
		"120 fps is offered on a 120 Hz screen alone, above 60 and 30"
	)
	_expect(SettingsScript.frame_cap(fast) == 60, "settings", "a 120 Hz screen still opens on 60")
	SettingsScript.set_frame_cap(120)
	_expect(
		SettingsScript.frame_cap(fast) == 120 and SettingsScript.frame_cap(slow) == 60,
		"settings",
		"a saved 120 is read on a 120 Hz screen and reads 60 on a slower one"
	)
	SettingsScript.set_steering("sharp")
	SettingsScript.set_steer_on_right(true)
	SettingsScript.set_frame_cap(30)
	SettingsScript.use_file(SETTINGS_PATH)
	_expect(
		(
			SettingsScript.steering() == "sharp"
			and SettingsScript.steer_on_right()
			and SettingsScript.frame_cap() == 30
		),
		"settings",
		"sharp, steering on the right and 30 fps read so after a restart"
	)
	SettingsScript.set_steering("")
	SettingsScript.set_steer_on_right(false)
	SettingsScript.set_frame_cap(60)
	_check_pause_cap()
	# 特更's best: only a higher total is a record, and it survives a restart.
	_expect(SettingsScript.best_shift_hkd() == 0.0, "records", "no best with nothing saved")
	_expect(SettingsScript.record_shift(120.5), "records", "a first shift is a record")
	_expect(not SettingsScript.record_shift(120.5), "records", "a tie is not a record")
	_expect(not SettingsScript.record_shift(80.0), "records", "a lower total is not a record")
	SettingsScript.use_file(SETTINGS_PATH)
	_expect(
		SettingsScript.best_shift_hkd() == 120.5 and SettingsScript.language() == "zh",
		"records",
		"the best reads HK$120.5 after a restart, beside the options"
	)
	_expect(SettingsScript.record_shift(200.0), "records", "a higher total is a record")
	_forget_settings_file()
	SettingsScript.use_file(SettingsScript.PATH)


## The pause's frame cap (`Q165`): it only ever slows the frames, and the cap it
## found is back when it lifts — a desk's none and a `--max-fps` boot's own,
## neither of which `apply_frame_cap` would restore.
func _check_pause_cap() -> void:
	var profile: Resource = load(MenuProfileScript.PATH)
	var pause_fps: int = profile.get("pause_fps") if profile != null else -1
	_expect(pause_fps >= 0, "pause cap", "pause_fps is %d (>= 0; 0 holds nothing)" % pause_fps)
	_expect(
		(
			ControlOptionsScript.held_cap(0, 30) == 30
			and ControlOptionsScript.held_cap(60, 30) == 30
			and ControlOptionsScript.held_cap(120, 30) == 30
			and ControlOptionsScript.held_cap(30, 30) == 30
			and ControlOptionsScript.held_cap(20, 30) == 20
			and ControlOptionsScript.held_cap(60, 0) == 60
			and ControlOptionsScript.held_cap(0, 0) == 0
		),
		"pause cap",
		"a pause caps an uncapped or faster run and never raises a slower one"
	)
	var before: int = Engine.max_fps
	for running: int in [0, 120, 20]:
		Engine.max_fps = running
		ControlOptionsScript.hold_frames(30)
		var held: int = Engine.max_fps
		# A second pause cannot open over the first; a second hold must not
		# take the pause's own cap for the one to go back to.
		ControlOptionsScript.hold_frames(30)
		ControlOptionsScript.release_frames()
		_expect(
			held == ControlOptionsScript.held_cap(running, 30) and Engine.max_fps == running,
			"pause cap",
			(
				"a run at %d holds at %d and is back at %d (now %d)"
				% [running, held, running, Engine.max_fps]
			)
		)
	Engine.max_fps = before


## The lifetime record (`P3-76`, `Q169`): saved, restarted and summed; a run saved
## at every pause counts each event once; an older file keeps its best and starts
## its books at nothing; a count is keyed by the skill's name, not its value.
func _check_record() -> void:
	var probe: SessionTallyScript = SessionTallyScript.new()
	for field: String in SessionTallyScript.SUMS + SessionTallyScript.BESTS:
		_expect(probe.get(field) != null, "record", "%s is a field of the tally" % field)
	_forget_settings_file()
	SettingsScript.use_file(SETTINGS_PATH)
	# A file from before the record: the best and nothing else.
	SettingsScript.record_shift(99.0)
	var old: SessionTallyScript = SettingsScript.lifetime()
	_expect(
		old.is_empty() and is_zero_approx(old.total_hkd()),
		"record",
		"an older file reads as empty books"
	)

	var run: SessionTallyScript = SessionTallyScript.new()
	SettingsScript.bank_tally(run, false)
	var disk := ConfigFile.new()
	disk.load(SETTINGS_PATH)
	_expect(
		not disk.has_section_key(SettingsScript.RECORDS, "drift_count"),
		"record",
		"an empty run writes nothing"
	)

	run.counts[FareScript.Skill.DRIFT] = 3
	run.banked[FareScript.Skill.DRIFT] = 6.0
	run.counts[FareScript.Skill.CRASH] = 1
	run.banked[FareScript.Skill.CRASH] = -5.0
	run.meter_hkd = 40.0
	run.deliveries = 1
	run.longest_slide_s = 2.0
	run.closest_pass_m = 0.5
	run.combo_best[FareScript.Skill.SPEED] = 10
	run.combo_best_total = 11
	SettingsScript.bank_tally(run, false)
	SettingsScript.bank_tally(run, false)
	SettingsScript.use_file(SETTINGS_PATH)
	var saved: SessionTallyScript = SettingsScript.lifetime()
	_expect(
		(
			saved.counts[FareScript.Skill.DRIFT] == 3
			and is_equal_approx(saved.banked[FareScript.Skill.CRASH], -5.0)
			and is_equal_approx(saved.meter_hkd, 40.0)
			and saved.deliveries == 1
		),
		"record",
		"mutation caught: saved twice with nothing new, a restart reads each event once"
	)
	_expect(
		is_equal_approx(saved.closest_pass_m, 0.5) and is_equal_approx(saved.longest_slide_s, 2.0),
		"record",
		"the bests survive a restart"
	)
	_expect(
		saved.combo_best[FareScript.Skill.SPEED] == 10 and saved.combo_best_total == 11,
		"record",
		"the style combo's bests survive a restart (Q205)"
	)

	run.counts[FareScript.Skill.DRIFT] = 5
	run.meter_hkd = 70.0
	run.longest_slide_s = 1.0
	SettingsScript.bank_tally(run, true)
	SettingsScript.use_file(SETTINGS_PATH)
	saved = SettingsScript.lifetime()
	_expect(
		saved.counts[FareScript.Skill.DRIFT] == 5 and is_equal_approx(saved.meter_hkd, 70.0),
		"record",
		"a later save adds only what is new"
	)
	_expect(is_equal_approx(saved.longest_slide_s, 2.0), "record", "a shorter slide keeps the best")
	_expect(SettingsScript.shifts_finished() == 1, "record", "交更 counts a shift")

	# A second run on the same books adds, and a tighter pass is the new best.
	var next: SessionTallyScript = SessionTallyScript.new()
	next.counts[FareScript.Skill.DRIFT] = 2
	next.closest_pass_m = 0.2
	next.combo_best[FareScript.Skill.SPEED] = 4
	next.combo_best[FareScript.Skill.DRIFT] = 6
	next.combo_best_total = 7
	SettingsScript.bank_tally(next, false)
	saved = SettingsScript.lifetime()
	_expect(
		(
			saved.combo_best[FareScript.Skill.SPEED] == 10
			and saved.combo_best[FareScript.Skill.DRIFT] == 6
			and saved.combo_best_total == 11
		),
		"record",
		"a combo best is weighed per skill, never summed, and a smaller total keeps the best"
	)
	_expect(
		(
			saved.counts[FareScript.Skill.DRIFT] == 7
			and is_equal_approx(saved.closest_pass_m, 0.2)
			and SettingsScript.shifts_finished() == 1
		),
		"record",
		"a new run adds to the lifetime, its pass the tighter, and END SHIFT is no shift"
	)
	_expect(
		is_equal_approx(SettingsScript.best_shift_hkd(), 99.0), "record", "the shift's best is kept"
	)
	disk = ConfigFile.new()
	disk.load(SETTINGS_PATH)
	_expect(
		disk.get_value(SettingsScript.RECORDS, "drift_count", -1) == 7,
		"record",
		"the file keys a count by the skill's name"
	)
	_forget_settings_file()
	SettingsScript.use_file(SettingsScript.PATH)


## The saved run's file (`Q253`): what is written reads back, the books through
## the text a `ConfigFile` keeps, and a save driven over other regions — the
## pose in another frame — is refused and removed.
func _check_run_save() -> void:
	RunSaveScript.clear()
	_expect(
		RunSaveScript.load_saved(PackedStringArray(["a"])) == null,
		"run save",
		"no file, no run to continue"
	)
	var tally: SessionTallyScript = SessionTallyScript.new()
	tally.counts[FareScript.Skill.DRIFT] = 4
	tally.banked[FareScript.Skill.CRASH] = -5.0
	tally.combo_best[FareScript.Skill.SPEED] = 3
	tally.meter_hkd = 81.5
	tally.deliveries = 2
	tally.top_speed_kph = 120.0
	tally.driven_s = 300.0
	var run: RunSaveScript = RunSaveScript.new()
	run.mode = DayClockScript.Mode.SHIFT
	run.elapsed_s = 412.5
	run.hour_h = 13.25
	run.day_from_s = -61.5
	run.pose = Transform3D(Basis(Vector3.UP, 0.7), Vector3(12.0, 6.5, -40.0))
	run.books = {"earned_hkd": 210.5, "tally": tally.to_dict(), "fare": {"pickup": "a/f_001"}}
	run.regions = PackedStringArray(["a"])
	run.run_id = "00c0ffee12345678"
	run.pauses = 3
	run.resets = 1
	_expect(run.write(), "run save", "the run writes")
	var back: RunSaveScript = RunSaveScript.load_saved(PackedStringArray(["a"]))
	_expect(
		(
			back != null
			and back.run_id == "00c0ffee12345678"
			and back.pauses == 3
			and back.resets == 1
		),
		"run save",
		"the run's analytics id and its pauses and resets read back: a CONTINUE is the same run (Q278)"
	)
	_expect(
		(
			back != null
			and back.mode == DayClockScript.Mode.SHIFT
			and is_equal_approx(back.elapsed_s, 412.5)
			and is_equal_approx(back.hour_h, 13.25)
			and is_equal_approx(back.day_from_s, -61.5)
			and back.pose.is_equal_approx(run.pose)
			and is_equal_approx(back.earned_hkd(), 210.5)
			and is_equal_approx(back.driven_s(), 300.0)
			and back.carrying()
		),
		"run save",
		"the mode, the clock, the car and the books read back"
	)
	var books: SessionTallyScript = SessionTallyScript.from_dict(
		back.books.get("tally", {}) if back != null else {}
	)
	_expect(
		(
			books.counts[FareScript.Skill.DRIFT] == 4
			and is_equal_approx(books.banked[FareScript.Skill.CRASH], -5.0)
			and books.combo_best[FareScript.Skill.SPEED] == 3
			and is_equal_approx(books.meter_hkd, 81.5)
			and books.deliveries == 2
			and is_inf(books.closest_pass_m)
			and is_equal_approx(books.driven_s, 300.0)
		),
		"run save",
		"the tally reads back through the file, an untried pass still untried"
	)
	_expect(
		books.take_unsaved().is_empty(),
		"run save",
		"mutation caught: a restored tally is already banked, so the record never counts it twice"
	)
	_expect(
		RunSaveScript.load_saved(PackedStringArray(["b"])) == null and not RunSaveScript.exists(),
		"run save",
		"a save over other regions is refused and removed"
	)


## CONTINUE on HOME (`Q253`): only while a run is saved, first and focused,
## and a press says so once and the menu leaves; PLAY's mode still starts.
func _check_continue() -> void:
	RunSaveScript.clear()
	var bare := StartMenuScript.new()
	root.add_child(bare)
	await process_frame
	var home: Control = bare._pages.get(StartMenuScript.Page.HOME)
	_expect(
		home != null and home.get_node_or_null("Saved") == null,
		"continue",
		"no run saved, no CONTINUE"
	)
	bare.queue_free()
	var run: RunSaveScript = RunSaveScript.new()
	run.regions = PackedStringArray(["a"])
	run.books = {"earned_hkd": 12.0}
	run.write()
	# HOME reads the save over the regions this checkout has, so write it over
	# those: the round trip above holds the refusal.
	run.regions = GeneratedRegionsScript.resident()
	run.write()
	var menu := StartMenuScript.new()
	var continues: Array[int] = [0]
	var starts: Array[int] = [0]
	menu.continued.connect(
		func(saved: RunSaveScript) -> void: continues[0] += 1 if saved != null else 0
	)
	menu.started.connect(func(_mode: int) -> void: starts[0] += 1)
	root.add_child(menu)
	await process_frame
	home = menu._pages.get(StartMenuScript.Page.HOME)
	var button: Button = home.get_node_or_null("Saved/Continue/Button") if home != null else null
	_expect(
		button != null and menu._first.get(StartMenuScript.Page.HOME) == button,
		"continue",
		"a saved run puts CONTINUE first, focused"
	)
	var caption: Label = home.get_node_or_null("Saved/Caption") if home != null else null
	_expect(
		caption != null and caption.text.ends_with("HK$12.0"),
		"continue",
		"its line names what the run banked"
	)
	if button != null:
		button.pressed.emit()
	_expect(
		continues[0] == 1 and starts[0] == 0 and menu.is_queued_for_deletion(),
		"continue",
		"CONTINUE says so once, starts nothing new, and the menu leaves"
	)
	if not menu.is_queued_for_deletion():
		menu.queue_free()
	RunSaveScript.clear()
	await process_frame


## Every column page stands on a phone's glass (`Q276`, `Q282`): wider than
## 16:9, `expand` stretch keeps the canvas the touch table's `design_size`
## tall (`HudLayout.apply_scale`), and the iPhone Air's home bar,
## `--safe-area`'s 30 of 630 window pixels, takes its share off the bottom. On
## the boot menu and both pauses, in either language, with CONTINUE on HOME and
## SLIDE's response on CONTROLS — the tallest each page gets — each column's
## top keeps `margin_px.y / 2` under the safe area's top.
func _check_fits_glass() -> void:
	var handset := load(HudLayoutScript.TOUCH_PATH) as HudLayoutScript
	var canvas_height: float = handset.design_size.y
	var home_bar: float = canvas_height * AIR_HOME_BAR_SHARE
	# A headless run's canvas is the project window's, not the phone's, so the
	# safe root is cut to the phone's own over the canvas's foot.
	var viewport_height: float = root.get_visible_rect().size.y
	var pages: Dictionary = StartMenuScript.Page
	var run: RunSaveScript = RunSaveScript.new()
	run.regions = GeneratedRegionsScript.resident()
	run.books = {"earned_hkd": 12.0}
	run.write()
	SettingsScript.set_wheel(ControlOptionsScript.SLIDE)
	for language: String in LANGUAGES:
		SettingsScript.set_language(language)
		for kind: String in GLASS_MENUS:
			var pausing: bool = kind != "boot"
			var menu: StartMenuScript = await _menu_for(true, true, pausing, kind == "shift pause")
			menu._root.offset_top = viewport_height - canvas_height
			menu._root.offset_bottom = -home_bar
			await process_frame
			_expect(
				is_equal_approx(menu._root.size.y, canvas_height - home_bar),
				"glass",
				"the safe root is the phone's, less its home bar (read %.0f)" % menu._root.size.y
			)
			var floor_px: float = menu._profile.margin_px.y / 2.0
			var checked: Array[int] = []
			for page: int in menu._pages:
				var column := menu._pages[page] as VBoxContainer
				if column == null or column.get_parent() != menu._root:
					continue
				checked.append(page)
				menu._show(page as StartMenuScript.Page)
				# The second: `_fit_height`'s new separation re-sorts deferred.
				await process_frame
				await process_frame
				var top: float = (
					column.get_global_rect().position.y - menu._root.get_global_rect().position.y
				)
				_expect(
					top >= floor_px - 1.0,
					"glass",
					(
						"%s %s %s stands on a phone's glass (top %.0f, floor %.0f)"
						% [language, kind, pages.keys()[page], top, floor_px]
					)
				)
			var tallest: Array[int] = [
				pages.PAUSE if pausing else pages.HOME, pages.CONTROLS, pages.DISPLAY
			]
			_expect(
				tallest.all(func(page: int) -> bool: return page in checked),
				"glass",
				"%s %s's checked pages hold its root, CONTROLS and DISPLAY" % [language, kind]
			)
			menu.queue_free()
			await process_frame
	SettingsScript.set_language("")
	SettingsScript.set_wheel("")
	RunSaveScript.clear()


## The 成績表 as a picture (`P3-80`, `Q188`): offered beside the sheet but never
## on a phone, and staged as a copy of the sheet the player reads. The pixels
## need a renderer this headless run has not got; a frame is their check.
func _check_image_of(
	profile: MenuProfileScript,
	style: Resource,
	page: Control,
	column: Node,
	tally: SessionTallyScript
) -> void:
	_expect(page.get_node_or_null("Save/Button") != null, "image", "REPORT offers SAVE RESULT")
	for phone: String in ["mobile", "web_android", "web_ios"]:
		_expect(
			HandsetScript.is_phone(func(feature: String) -> bool: return feature == phone),
			"image",
			"%s is a phone, and gets no button" % phone
		)
	_expect(
		not HandsetScript.is_phone(
			func(feature: String) -> bool: return feature in ["web", "macos", "pc"]
		),
		"image",
		"a desktop browser is not a phone"
	)
	var staged: SubViewport = SheetImageScript.stage(column, profile, style)
	var total: Label = staged.get_node_or_null("Pad/Column/Card/Books/Sums/Total/Value")
	_expect(
		total != null and total.text == "%.1f" % tally.total_hkd(),
		"image",
		"the picture is a copy of the sheet, its total and all"
	)
	_expect(
		(
			staged.size_2d_override.x >= (column as Control).size.x
			and staged.size_2d_override.y >= (column as Control).size.y
			and (
				staged.size
				== Vector2i((Vector2(staged.size_2d_override) * profile.sheet_image_scale).round())
			)
			and not staged.transparent_bg
		),
		"image",
		"laid out round the whole sheet on an opaque field, drawn sheet_image_scale times over"
	)
	staged.free()


## A missing file is the state wanted, so the error is not read.
func _forget_settings_file() -> void:
	DirAccess.remove_absolute(ProjectSettings.globalize_path(SETTINGS_PATH))


## The camera (`Q274`): NEAR marked where none was saved,
## a press saves the pick and says so, and the flag beats the save.
func _check_camera(menu: StartMenuScript) -> void:
	var page: Node = menu._pages[StartMenuScript.Page.DISPLAY]
	var row: Node = page.get_node("CamerasLine/Cameras")
	_expect(
		(
			row.get_child_count() == ControlOptionsScript.CAMERAS.size()
			and (row.get_node("Near/Button") as Button).disabled
			and not (row.get_node("Far/Button") as Button).disabled
			and not (row.get_node("Bumper/Button") as Button).disabled
		),
		"camera",
		"DISPLAY offers the four views in one row with NEAR marked"
	)
	var heard: Array[bool] = [false]
	var hear: Callable = func() -> void: heard[0] = true
	menu.camera_changed.connect(hear)
	(row.get_node("Hood/Button") as Button).pressed.emit()
	menu.camera_changed.disconnect(hear)
	_expect(
		SettingsScript.camera() == "hood" and ControlOptionsScript.camera() == "hood" and heard[0],
		"camera",
		"a press saves HOOD and says so"
	)
	SettingsScript.set_camera("")
	_expect(
		(
			ControlOptionsScript.resolve_camera("far", "hood") == "far"
			and ControlOptionsScript.resolve_camera("", "hood") == "hood"
			and ControlOptionsScript.resolve_camera("", "") == "near"
			and ControlOptionsScript.resolve_camera("", "first") == "near"
		),
		"camera",
		"--camera-view= beats the save, and nothing or an old code is NEAR"
	)
	await process_frame
