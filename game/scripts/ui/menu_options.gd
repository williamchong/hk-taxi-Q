class_name MenuOptions
extends MenuWidgets
## The start menu's OPTIONS (`Q319`, moved out of `start_menu.gd`): the list
## of groups, a page a group (`Q223`) — SOUND, CONTROLS, DISPLAY, LANGUAGE,
## PRIVACY — and what each pick saves and tells. Which groups this device and
## this menu list is `StartMenu._groups`; a pick redraws the page through
## `StartMenu._relabel` and says so on the menu's own signals.


## OPTIONS: its groups, a choice each, and the way back (`Q223`).
func _options() -> Control:
	var column: VBoxContainer = _column("Options")
	_page_heading(column, _text.say("options", _language))
	for group: StartMenu.Page in _menu._shown_groups:
		var choice: Button = _button(
			column, _group_name(group), StartMenu.GROUPS[group], _menu._show.bind(group)
		)
		if not _menu._first.has(StartMenu.Page.OPTIONS):
			_menu._first[StartMenu.Page.OPTIONS] = choice
	column.add_child(_gap("Gap", _profile.button_gap_px))
	_button(column, "Back", "back", _menu._show.bind(_menu._home_page()))
	return column


## A group's node name: "Sound" for `Page.SOUND`.
func _group_name(group: StartMenu.Page) -> String:
	return str(StartMenu.Page.find_key(group)).capitalize()


## One of OPTIONS' groups: its name, its options — each a row of choices with
## the current one marked — and the way back.
func _group(group: StartMenu.Page) -> Control:
	var column: VBoxContainer = _column(_group_name(group))
	_page_heading(column, _text.say(StartMenu.GROUPS[group], _language))
	match group:
		StartMenu.Page.SOUND:
			_sound(column)
		StartMenu.Page.CONTROLS:
			_controls(column)
		StartMenu.Page.DISPLAY:
			_display(column)
		StartMenu.Page.LANGUAGE:
			_languages(column)
		StartMenu.Page.PRIVACY:
			_privacy(column)
	column.add_child(_gap("Gap", _profile.button_gap_px))
	_button(column, "Back", "back", _menu._show.bind(_menu._back_of(group)))
	# The focus lands on the first choice that is one: a current choice is a
	# marker, and BACK is always there to take it.
	for found: Node in column.find_children("Button", "Button", true, false):
		if not (found as Button).disabled:
			_menu._first[group] = found as Button
			break
	return column


## The language: the two, the current one marked.
func _languages(column: VBoxContainer) -> void:
	_choices(
		column,
		"Languages",
		"",
		[
			["Chinese", "language_zh", _pick.bind(Locale.CHINESE)],
			["English", "language_en", _pick.bind(Locale.ENGLISH)],
		],
		0 if _language == Locale.CHINESE else 1
	)


## Whether anonymous usage events are sent (`Q256`): on or off, through
## `Analytics`, which saves the pick and tells the client. Under it the privacy
## policy, which Google Play requires the app itself to link to, the stores'
## own address (`fastlane/metadata/*/privacy_url.txt`, held by `verify_menu`).
func _privacy(column: VBoxContainer) -> void:
	_choices(
		column,
		"Analytics",
		"analytics",
		[
			["On", "sound_on", _pick_analytics.bind(true)],
			["Off", "sound_off", _pick_analytics.bind(false)],
		],
		0 if Settings.analytics_on() else 1
	)
	var url: String = str(_text.links.get("privacy_policy", ""))
	if not url.is_empty():
		_button(column, "Policy", "privacy_policy", _menu._open_link.bind(url))


func _pick_analytics(on: bool) -> void:
	if on == Settings.analytics_on():
		return
	Analytics.set_enabled(on)
	_menu._relabel.call_deferred()


## What is drawn: the drive's camera (`Q274`), a phone's frame cap (`Q223`), a
## touch screen's controls' size (`Q276`), and on a free drive's pause its
## hour (`Q160`, the user's ask) — the day running to night, or the daylight
## or the night held; a shift always runs the day (`Q162`).
func _display(column: VBoxContainer) -> void:
	# The four in one row, far to near, then fixed to the car.
	var cameras: Array = []
	for code: String in ControlOptions.CAMERAS:
		cameras.append([code.capitalize(), "camera_" + code, _pick_camera.bind(code)])
	_choices(
		column, "Cameras", "camera", cameras, ControlOptions.CAMERAS.find(ControlOptions.camera())
	)
	if _menu.phone:
		var offered: PackedInt32Array = ControlOptions.frame_caps()
		var caps: Array = []
		for fps: int in offered:
			caps.append(["Fps%d" % fps, "frame_%d" % fps, _pick_frame_cap.bind(fps)])
		_choices(column, "FrameCaps", "frame_rate", caps, offered.find(ControlOptions.frame_cap()))
	if _menu.stacked:
		# How large the wheel and the pedals are drawn and read (`Q276`), on any
		# touch screen and its pause: the sticks draw at the router's sizes and need
		# no new HUD. Here, not on CONTROLS, which holds the thumbs' own options.
		var sizes: Array = []
		for size: String in ControlOptions.SIZES:
			sizes.append([size.capitalize(), "touch_size_" + size, _pick_touch_size.bind(size)])
		_choices(
			column,
			"TouchSizes",
			"touch_size",
			sizes,
			ControlOptions.SIZES.find(ControlOptions.touch_size())
		)
	if _menu._pausing_free():
		_time_option(column, "time")


## Free mode's hour as an option line under `column`, named by `label_key`, the
## saved hour marked.
func _time_option(column: VBoxContainer, label_key: String) -> void:
	var times: Array[DayClock.FreeTime] = StartMenu._free_times()
	var rows: Array = []
	for time: DayClock.FreeTime in times:
		var code: String = DayClock.free_time_code(time)
		rows.append([code.capitalize(), "time_" + code, _pick_time.bind(time)])
	_choices(column, "Times", label_key, rows, times.find(DayClock.free_time()))


## The thumbs (`Q223`): how sharply the steering one answers, whether their
## controls follow them or stand still (`Q239`), and — on the boot menu alone,
## since it is a new HUD — which side the steering one is on. The response is
## a slid wheel's alone: a spun one has its own `spin_curve` under any pick
## (`Q251`), so it is not offered while SPIN is picked.
func _controls(column: VBoxContainer) -> void:
	# The wheel's own two rows, not offered while the handset's roll steers
	# (`Q329`): no wheel is drawn then, and the page is a row too long with them.
	if not ControlOptions.gyro_steer():
		_wheel_rows(column)
	# Where the controls stand (`Q239`). The pause offers it too: the sticks
	# draw where the router says a thumb's control is, so it needs no new HUD.
	_choices(
		column,
		"Anchors",
		"anchor",
		[
			["Relative", "anchor_relative", _pick_anchor.bind(ControlOptions.RELATIVE)],
			["Fixed", "anchor_fixed", _pick_anchor.bind(ControlOptions.FIXED)],
		],
		ControlOptions.ANCHORS.find(ControlOptions.anchor())
	)
	# Which side of the pedals the handbrake stands (`Q293`, the user's ask).
	# The pause offers it too: the sticks draw it where the router says.
	_choices(
		column,
		"Handbrakes",
		"handbrake",
		[
			["Left", "handbrake_left", _pick_handbrake.bind(ControlOptions.SIDE_LEFT)],
			["Right", "handbrake_right", _pick_handbrake.bind(ControlOptions.SIDE_RIGHT)],
		],
		1 if ControlOptions.handbrake_on_right() else 0
	)
	# The handset's own motion (`Q321`), each on its own switch and only where
	# there is a sensor to read. The pause's too: the router reads both on the
	# one signal and the sticks draw what it says. Under a switch that is on,
	# its sensitivity (`Q329`).
	if ControlOptions.has_motion_sensors() or ControlOptions.gyro_steer():
		_gyro_switch(
			column, "GyroSteers", "gyro_steer", ControlOptions.gyro_steer, Settings.set_gyro_steer
		)
	if ControlOptions.gyro_steer():
		_gyro_sense(
			column,
			"GyroSteerSenses",
			"gyro_steer_sense",
			ControlOptions.gyro_steer_sense,
			Settings.set_gyro_steer_sense
		)
	if ControlOptions.has_motion_sensors() or ControlOptions.gyro_look():
		_gyro_switch(
			column, "GyroLooks", "gyro_look", ControlOptions.gyro_look, Settings.set_gyro_look
		)
	if ControlOptions.gyro_look():
		_gyro_sense(
			column,
			"GyroLookSenses",
			"gyro_look_sense",
			ControlOptions.gyro_look_sense,
			Settings.set_gyro_look_sense
		)
	if not _menu.pausing:
		_choices(
			column,
			"Sides",
			"side",
			[
				["Left", "side_left", _pick_side.bind(false)],
				["Right", "side_right", _pick_side.bind(true)],
			],
			1 if ControlOptions.steer_on_right() else 0
		)


## The sound (`Q221`): on or off, and how loud — the Master bus, so every voice
## follows. Then the driving music's own switch and level under it (`Q246`).
func _sound(column: VBoxContainer) -> void:
	_choices(
		column,
		"Sounds",
		"sound",
		[
			["On", "sound_on", _pick_switch.bind(true, Settings.sound_on, Settings.set_sound_on)],
			[
				"Off",
				"sound_off",
				_pick_switch.bind(false, Settings.sound_on, Settings.set_sound_on)
			],
		],
		0 if Settings.sound_on() else 1
	)
	_volume(column, "Volume", Settings.volume(), Settings.set_volume)
	_choices(
		column,
		"Music",
		"music",
		[
			["On", "sound_on", _pick_switch.bind(true, Settings.music_on, Settings.set_music_on)],
			[
				"Off",
				"sound_off",
				_pick_switch.bind(false, Settings.music_on, Settings.set_music_on)
			],
		],
		0 if Settings.music_on() else 1
	)
	_volume(column, "MusicVolume", Settings.music_volume(), Settings.set_music_volume)


func _pick(code: String) -> void:
	if code == _language:
		return
	Settings.set_language(code)
	# Through `Locale`, not the pick: a `--lang=` flag pins the language for
	# the run, and the menu must show the one the HUD will read.
	var chosen: String = Locale.language()
	if chosen != code:
		push_warning("menu: --lang= pins the language this run; the choice is saved for the next")
	if chosen == _language:
		return
	_menu._language = chosen
	# Deferred: the button asking for this sits under the root being freed, and
	# a node freed inside its own `pressed` is a use-after-free on return.
	_menu._relabel.call_deferred()
	_menu._tell_language(chosen)


## Save the steering thumb's response and say so; the page is redrawn so the
## marker moves. Through `ControlOptions`, not the pick: a flag pins it.
func _pick_steering(choice: String) -> void:
	Settings.set_steering(choice)
	if ControlOptions.steering() != choice:
		push_warning("menu: --touch-steer= pins the steering this run; the choice is saved")
		return
	_menu._tell_steering()
	_menu._relabel.call_deferred()


## Save where the thumbs' controls stand and say so, as the response is said:
## the router reads both on the one signal.
func _pick_anchor(choice: String) -> void:
	Settings.set_anchor(choice)
	if ControlOptions.anchor() != choice:
		push_warning("menu: --touch-anchor= pins the controls this run; the choice is saved")
		return
	_menu._tell_steering()
	_menu._relabel.call_deferred()


## Save how the wheel is turned and say so, as the anchor is said.
func _pick_wheel(choice: String) -> void:
	Settings.set_wheel(choice)
	if ControlOptions.wheel() != choice:
		push_warning("menu: --touch-wheel= pins the wheel this run; the choice is saved")
		return
	_menu._tell_steering()
	_menu._relabel.call_deferred()


## Save how large the thumbs' controls are and say so, as the anchor is said.
func _pick_touch_size(choice: String) -> void:
	Settings.set_touch_size(choice)
	if ControlOptions.touch_size() != choice:
		push_warning("menu: --touch-size= pins the controls' size this run; the choice is saved")
		return
	_menu._tell_steering()
	_menu._relabel.call_deferred()


## Save the handbrake's side and say so, as the anchor is said.
func _pick_handbrake(choice: String) -> void:
	Settings.set_handbrake_side(choice)
	if ControlOptions.handbrake_on_right() != (choice == ControlOptions.SIDE_RIGHT):
		push_warning("menu: --touch-handbrake= pins the handbrake this run; the choice is saved")
		return
	_menu._tell_steering()
	_menu._relabel.call_deferred()


## Save the steering thumb's side and say so: `Main` builds the zones and the
## HUD afresh.
func _pick_side(on_right: bool) -> void:
	Settings.set_steer_on_right(on_right)
	if ControlOptions.steer_on_right() != on_right:
		push_warning("menu: --touch-side= pins the thumbs' sides this run; the choice is saved")
		return
	_menu._tell_side()
	_menu._relabel.call_deferred()


## Save the drive's camera and say so: under the pause the held frame shows it.
func _pick_camera(choice: String) -> void:
	Settings.set_camera(choice)
	if ControlOptions.camera() != choice:
		push_warning("menu: --camera-view= pins the camera this run; the choice is saved")
		return
	_menu._tell_camera()
	_menu._relabel.call_deferred()


## Save a phone's frame cap and set it at once.
func _pick_frame_cap(fps: int) -> void:
	if fps == ControlOptions.frame_cap():
		return
	Settings.set_frame_cap(fps)
	ControlOptions.apply_frame_cap()
	_menu._relabel.call_deferred()


## Save free mode's hour, say so to the drive under the pause, and redraw the
## page so the marker moves. `DayClock` reads it when the car first drives off.
func _pick_time(time: DayClock.FreeTime) -> void:
	if time == DayClock.free_time():
		return
	_menu._save_time(time)
	_menu._tell_free_time()
	_menu._relabel.call_deferred()


## How the steering thumb turns the wheel, and a slid wheel's response.
func _wheel_rows(column: VBoxContainer) -> void:
	# Spun or slid, whichever way the controls stand (`Q251`); the pause's too. The
	# response under it is a slid wheel's alone.
	_choices(
		column,
		"Wheels",
		"wheel",
		[
			["Spin", "wheel_spin", _pick_wheel.bind(ControlOptions.SPIN)],
			["Slide", "wheel_slide", _pick_wheel.bind(ControlOptions.SLIDE)],
		],
		ControlOptions.WHEELS.find(ControlOptions.wheel())
	)
	if ControlOptions.wheel() == ControlOptions.SLIDE:
		var steerings: Array = []
		for steering: String in ControlOptions.STEERINGS:
			steerings.append(
				[steering.capitalize(), "steering_" + steering, _pick_steering.bind(steering)]
			)
		_choices(
			column,
			"Steerings",
			"steering",
			steerings,
			ControlOptions.STEERINGS.find(ControlOptions.steering())
		)


## One of the handset's motion switches: `shown` is the run's own reading
## (`ControlOptions`), which a flag pins, and `save` the pick's.
func _gyro_switch(
	column: VBoxContainer, node_name: String, label_key: String, shown: Callable, save: Callable
) -> void:
	_choices(
		column,
		node_name,
		label_key,
		[
			["On", "sound_on", _pick_gyro.bind(true, shown, save)],
			["Off", "sound_off", _pick_gyro.bind(false, shown, save)],
		],
		0 if shown.call() else 1
	)


## One of the handset's two sensitivities (`Q329`): `shown` is the run's own
## reading (`ControlOptions`), which a flag pins, and `save` the pick's.
func _gyro_sense(
	column: VBoxContainer, node_name: String, label_key: String, shown: Callable, save: Callable
) -> void:
	var rows: Array = []
	for sense: String in ControlOptions.SENSES:
		rows.append([sense.capitalize(), "sense_" + sense, _pick_sense.bind(sense, shown, save)])
	_choices(column, node_name, label_key, rows, ControlOptions.SENSES.find(shown.call()))


## Save a sensitivity and say so, as the anchor is said.
func _pick_sense(choice: String, shown: Callable, save: Callable) -> void:
	save.call(choice)
	if shown.call() != choice:
		push_warning(
			"menu: a --gyro-*-sense flag pins the sensitivity this run; the choice is saved"
		)
		return
	_menu._tell_steering()
	_menu._relabel.call_deferred()


## Save a motion switch and say so, as the anchor is said.
func _pick_gyro(on: bool, shown: Callable, save: Callable) -> void:
	save.call(on)
	if shown.call() != on:
		push_warning("menu: a --gyro- flag pins the handset's motion this run; the choice is saved")
		return
	_menu._tell_steering()
	_menu._relabel.call_deferred()


## A switch of the sound's or the music's: `save` it where it differs from
## `saved`, set the buses and redraw the page so the marker moves.
func _pick_switch(on: bool, saved: Callable, save: Callable) -> void:
	if on == saved.call():
		return
	save.call(on)
	Settings.apply_sound()
	_menu._relabel.call_deferred()


## How loud, under `column`: the level `at` named in a line called `node_name`
## over a slider a choice's size (`node_name` + "Slider"), so a thumb takes it,
## and `save` handed where it went. The track is the muted ink, what is filled
## the dial's amber like a current choice, and the lighter ink under the
## pointer or the focus, where left and right move it a notch.
func _volume(column: VBoxContainer, node_name: String, at: float, save: Callable) -> void:
	# Its own line, the level in the label column and the slider beside it.
	var line: HBoxContainer = _option_line(column, node_name, "")
	var level: Label = _note(line, node_name, _volume_text(at), _style.chip_muted)
	_size(level, _profile.option_label_size_zh, _profile.option_label_size)
	_label_column(level)
	var slider := HSlider.new()
	slider.name = node_name + "Slider"
	slider.min_value = 0.0
	slider.max_value = 1.0
	slider.step = _profile.volume_step
	slider.value = at
	slider.custom_minimum_size = _profile.button_px
	slider.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	slider.add_theme_stylebox_override(&"slider", _track(_style.chip_muted))
	slider.add_theme_stylebox_override(&"grabber_area", _track(_style.dial_needle))
	slider.add_theme_stylebox_override(&"grabber_area_highlight", _track(_style.chip_ink))
	# Hover IS focus, as on a choice.
	slider.mouse_entered.connect(_menu._hover.bind(slider))
	slider.value_changed.connect(_on_volume.bind(save, level))
	slider.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	line.add_child(slider)


## A length of the slider's track in `ink`.
func _track(ink: Color) -> StyleBoxFlat:
	var track := StyleBoxFlat.new()
	track.bg_color = ink
	track.content_margin_top = _profile.volume_track_px / 2.0
	track.content_margin_bottom = _profile.volume_track_px / 2.0
	return track


## The slider moved: saved and heard at once, and the line over it renamed. No
## rebuild — the slider under the thumb is under the root a rebuild frees.
func _on_volume(value: float, save: Callable, level: Label) -> void:
	save.call(value)
	Settings.apply_sound()
	level.text = _volume_text(value)


func _volume_text(level: float) -> String:
	return _text.say("volume", _language) % roundi(level * 100.0)
