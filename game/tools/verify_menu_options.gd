## `verify_menu.gd`'s checks of the options pages. Moved here whole so each
## file can be read in one piece (`Q319`). Not a tool: `verify_menu.gd` extends
## this and is what runs.
extends "res://tools/verify_tool.gd"

const SettingsScript = preload("res://scripts/core/settings.gd")
const RecordScript = preload("res://scripts/fares/driver_record.gd")
const StartMenuScript = preload("res://scripts/ui/start_menu.gd")
const DayClockScript = preload("res://scripts/world/day_clock.gd")
const ControlOptionsScript = preload("res://scripts/input/control_options.gd")
const SetupCardScript = preload("res://scripts/ui/setup_card.gd")
const MenuSetupScript = preload("res://scripts/ui/menu_setup.gd")
## Where a sheet's rows stand under its page.
const SHEET_COLUMN: String = "Centre/Pad/Column/"
## The file the settings round trip writes, never the player's own.
const SETTINGS_PATH: String = "user://verify_menu_settings.cfg"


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
	await _check_setup()
	await _check_touch_focus()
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
		desk.shown_groups == [pages.SOUND, pages.DISPLAY, pages.LANGUAGE, pages.PRIVACY],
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
	desk.show_page(pages.SOUND)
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
	desk.show_page(pages.PRIVACY)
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
			phone.shown_groups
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
	# The handset's sensitivities (`Q329`): no row while its switch is off, as
	# at a desk; the row itself marks NORMAL, and HIGH is saved and said once.
	controls = phone._pages[pages.CONTROLS]
	var unswitched: bool = (
		controls.get_node_or_null("GyroSteerSensesLine/GyroSteerSenses") == null
		and controls.get_node_or_null("GyroLookSensesLine/GyroLookSenses") == null
	)
	phone.option_pages._gyro_sense(
		controls.get_node("WheelsLine").get_parent(),
		"GyroSteerSenses",
		"gyro_steer_sense",
		ControlOptionsScript.gyro_steer_sense,
		SettingsScript.set_gyro_steer_sense
	)
	await process_frame
	var senses: Node = controls.get_node("GyroSteerSensesLine/GyroSteerSenses")
	var said: int = steerings[0]
	var marked: bool = (
		senses.get_child_count() == ControlOptionsScript.SENSES.size()
		and (senses.get_node("Normal/Button") as Button).disabled
	)
	(senses.get_node("High/Button") as Button).pressed.emit()
	_expect(
		(
			unswitched
			and marked
			and SettingsScript.gyro_steer_sense() == ControlOptionsScript.SENSE_HIGH
			and ControlOptionsScript.gyro_steer_sense() == ControlOptionsScript.SENSE_HIGH
			and steerings[0] == said + 1
		),
		"groups",
		"a tilt sensitivity shows only under its switch, marks NORMAL, and HIGH is saved and said"
	)
	SettingsScript.set_gyro_steer_sense("")
	await process_frame
	phone.queue_free()

	var held: StartMenuScript = await _menu_for(true, true, true)
	_expect(
		held.shown_groups == [pages.SOUND, pages.CONTROLS, pages.DISPLAY],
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
	held_desk.show_page(held_desk.options_page())
	var held_on_list: bool = held_desk._page == pages.OPTIONS
	held_desk.show_page(held_desk.back_of(held_desk._page))
	_expect(
		(
			held_desk.shown_groups == [pages.SOUND, pages.DISPLAY]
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
			touch_shift.shown_groups == [pages.SOUND, pages.CONTROLS, pages.DISPLAY]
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
		held.shown_groups == [pages.SOUND, pages.DISPLAY],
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
	menu.show_page(pages.PLAY)
	(menu._pages[pages.PLAY].get_node("Free/Button") as Button).pressed.emit()
	var free: Control = menu._pages.get(pages.FREE)
	_expect(
		(
			menu._page == pages.FREE
			and modes.is_empty()
			and free.get_node_or_null("Cycle/Button") != null
			and menu.first.get(pages.FREE) == free.get_node("Day/Button")
		),
		"free",
		"FREE opens the hours, starts nothing, and focuses the saved ALWAYS DAY"
	)
	var cancel := InputEventAction.new()
	cancel.action = &"ui_cancel"
	cancel.pressed = true
	menu._unhandled_input(cancel)
	var back_on_play: bool = menu._page == pages.PLAY
	menu.show_page(pages.FREE)
	(free.get_node("Back/Button") as Button).pressed.emit()
	_expect(
		back_on_play and menu._page == pages.PLAY, "free", "the cancel key and BACK lead to PLAY"
	)
	menu.show_page(pages.FREE)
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
		again.first.get(pages.FREE) == again._pages[pages.FREE].get_node("Night/Button"),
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
	menu.show_page(pages.NOTICES)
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


## On a touch screen the highlight is the finger's (`Q281`): a page a finger
## opens lights no first choice, the pointer a finger leaves behind lights
## nothing, and a pick that rebuilds its page does not either; a key wakes the
## focus on the page's first choice and does no more, the cancel key still
## steps back, and a mouse's own hover lights as it did. Fingers and keys as
## events, never calls (`Q241`). On the check's own file: the pick is saved.
func _check_touch_focus() -> void:
	_forget_settings_file()
	SettingsScript.use_file(SETTINGS_PATH)
	var pages: Dictionary = StartMenuScript.Page
	var menu: StartMenuScript = await _menu_for(false, false, false)
	await process_frame
	_expect(
		root.gui_get_focus_owner() == menu.first[pages.HOME],
		"touch",
		"with no finger down HOME opens with its first choice lit"
	)

	await _touch_at(_centre(menu._pages[pages.HOME].get_node("Options/Button")))
	await process_frame
	_expect(
		menu._page == pages.OPTIONS and root.gui_get_focus_owner() == null,
		"touch",
		"a finger on OPTIONS opens the page and lights none of its choices"
	)
	var display: Button = menu._pages[pages.OPTIONS].get_node("Display/Button")
	_point_at(_centre(menu.first[pages.OPTIONS]), InputEvent.DEVICE_ID_EMULATION)
	await process_frame
	_expect(
		root.gui_get_focus_owner() == null,
		"touch",
		"the pointer a finger leaves over a choice lights nothing"
	)

	await _touch_at(_centre(display))
	await process_frame
	var bumper: Button = menu._pages[pages.DISPLAY].get_node("CamerasLine/Cameras/Bumper/Button")
	await _touch_at(_centre(bumper))
	await process_frame
	_expect(
		(
			menu._page == pages.DISPLAY
			and ControlOptionsScript.camera() == "bumper"
			and root.gui_get_focus_owner() == null
		),
		"touch",
		"a finger's pick is saved, and the page it rebuilds lights no first choice"
	)

	var first: Button = menu.first[pages.DISPLAY]
	await _key(KEY_DOWN, true)
	await _key(KEY_DOWN, false)
	_expect(
		root.gui_get_focus_owner() == first,
		"touch",
		"a key wakes the focus on the page's first choice and moves it no further"
	)

	await _touch_at(_centre(menu._pages[pages.DISPLAY].get_node("Back/Button")))
	await process_frame
	_expect(
		menu._page == pages.OPTIONS and root.gui_get_focus_owner() == null,
		"touch",
		"a finger again, and BACK's page lights none"
	)
	await _key(KEY_ESCAPE, true)
	await _key(KEY_ESCAPE, false)
	_expect(
		menu._page == pages.HOME,
		"touch",
		"the cancel key after a finger still steps back, never eaten to wake the focus"
	)

	var credits: Button = menu._pages[pages.HOME].get_node("Credits/Button")
	_point_at(_centre(credits))
	await process_frame
	_expect(
		root.gui_get_focus_owner() == credits,
		"touch",
		"a mouse's own pointer lights the choice under it, as before"
	)
	menu.queue_free()
	await process_frame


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


## The first drive's setup page (`Q322`): HOME's PLAY leads to it until its
## DONE has been tapped once, a tile saves its pick through OPTIONS' own
## handlers and is told on the menu's signals, a wheel tile turns the
## handset's roll off, and neither a pause nor a second PLAY shows it. Taps,
## not presses (`Q241`). On the check's own file.
func _check_setup() -> void:
	_forget_settings_file()
	SettingsScript.use_file(SETTINGS_PATH)
	var pages: Dictionary = StartMenuScript.Page
	var menu: StartMenuScript = await _menu_for(true, true, false)
	var told: Dictionary[String, int] = {"steering": 0, "side": 0, "camera": 0}
	menu.steering_changed.connect(func() -> void: told["steering"] += 1)
	menu.side_changed.connect(func() -> void: told["side"] += 1)
	menu.camera_changed.connect(func() -> void: told["camera"] += 1)
	await _tap(menu._pages[pages.HOME].get_node("Play/Button"))
	_expect(
		menu._page == pages.SETUP and not SettingsScript.setup_seen(),
		"setup",
		"the first PLAY opens the setup page"
	)
	var column: Node = menu._pages[pages.SETUP].get_node(SHEET_COLUMN)
	var kinds: Array[String] = []
	for card: Node in column.find_children("Picture", "Control", true, false):
		kinds.append(str(card.get("kind")))
	_expect(
		(
			column.get_node("SteersLine/Steers").get_child_count() == 2
			and column.get_node("SidesLine/Sides").get_child_count() == 2
			and (
				column.get_node("CamerasLine/Cameras").get_child_count()
				== ControlOptionsScript.CAMERAS.size()
			)
			and kinds.all(func(kind: String) -> bool: return SetupCardScript.KINDS.has(kind))
		),
		"setup",
		"a touch screen is asked the wheel, the thumb and the camera, each tile drawn: %s" % [kinds]
	)
	_expect(
		not (column.get_node("Note") as Label).text.is_empty(),
		"setup",
		"the page says the rest is in OPTIONS"
	)
	var wheel: String = ControlOptionsScript.wheel()
	var other: String = (
		ControlOptionsScript.SLIDE
		if wheel == ControlOptionsScript.SPIN
		else ControlOptionsScript.SPIN
	)
	_expect(
		(column.get_node("SteersLine/Steers/" + wheel.capitalize()) as Button).disabled,
		"setup",
		"the wheel in force is the marker, not a choice"
	)
	# The handset's roll saved on: a wheel tile turns it off.
	SettingsScript.set_gyro_steer(true)
	await _tap(column.get_node("SteersLine/Steers/" + other.capitalize()))
	await process_frame
	column = menu._pages[pages.SETUP].get_node(SHEET_COLUMN)
	_expect(
		(
			SettingsScript.wheel() == other
			and not SettingsScript.gyro_steer()
			and menu._page == pages.SETUP
			and (column.get_node("SteersLine/Steers/" + other.capitalize()) as Button).disabled
			and told["steering"] == 1
		),
		"setup",
		"a tapped wheel tile is saved, told and marked, and turns the handset's roll off"
	)
	await _tap(column.get_node("SidesLine/Sides/Right"))
	await process_frame
	column = menu._pages[pages.SETUP].get_node(SHEET_COLUMN)
	_expect(
		SettingsScript.steer_on_right() and told["side"] == 1,
		"setup",
		"a tapped RIGHT puts the wheel under the right thumb and says so"
	)
	await _tap(column.get_node("CamerasLine/Cameras/Bumper"))
	await process_frame
	column = menu._pages[pages.SETUP].get_node(SHEET_COLUMN)
	_expect(
		(
			SettingsScript.camera() == ControlOptionsScript.CAMERA_BUMPER
			and told["camera"] == 1
			and (column.get_node("CamerasLine/Cameras/Bumper") as Button).disabled
		),
		"setup",
		"a tapped BUMPER is the saved camera, told and marked"
	)
	# The tilt tile where it is offered: its press saves the roll on.
	var steers: Array = menu._setup_pages._steers(true)
	_expect(
		steers.size() == 3 and SetupCardScript.KINDS.has(steers[2][MenuSetupScript.KIND]),
		"setup",
		"with a sensor to read, HOW TO STEER offers the tilt third"
	)
	(steers[2][MenuSetupScript.PRESSED] as Callable).call()
	_expect(SettingsScript.gyro_steer(), "setup", "the tilt tile saves the handset's roll on")
	SettingsScript.set_gyro_steer(false)
	await process_frame
	await process_frame
	# BACK leaves it unseen; DONE is the one way past it.
	column = menu._pages[pages.SETUP].get_node(SHEET_COLUMN)
	await _tap(column.get_node("Foot/Back/Button"))
	_expect(
		menu._page == pages.HOME and not SettingsScript.setup_seen(),
		"setup",
		"BACK is HOME, and the page is still owed"
	)
	await _tap(menu._pages[pages.HOME].get_node("Play/Button"))
	_expect(menu._page == pages.SETUP, "setup", "PLAY opens it again until DONE")
	await _tap(menu._pages[pages.SETUP].get_node(SHEET_COLUMN + "Foot/Done/Button"))
	_expect(
		menu._page == pages.PLAY and SettingsScript.setup_seen(),
		"setup",
		"DONE is saved and leads on to the two modes"
	)
	menu.go_back()
	await _tap(menu._pages[pages.HOME].get_node("Play/Button"))
	_expect(menu._page == pages.PLAY, "setup", "the next PLAY goes straight to the modes")
	menu.queue_free()
	await process_frame
	var desk: StartMenuScript = await _menu_for(false, false, false)
	column = desk._pages[pages.SETUP].get_node(SHEET_COLUMN)
	_expect(
		(
			column.get_node_or_null("SteersLine") == null
			and column.get_node_or_null("SidesLine") == null
			and column.get_node_or_null("CamerasLine/Cameras") != null
		),
		"setup",
		"a desk is asked the camera alone"
	)
	desk.queue_free()
	var held: StartMenuScript = await _menu_for(true, true, true)
	_expect(not held._pages.has(pages.SETUP), "setup", "a pause has no setup page")
	held.queue_free()
	await process_frame
