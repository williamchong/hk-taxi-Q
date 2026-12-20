class_name MenuSetup
extends MenuWidgets
## The first drive's setup page (`Q322`, the user's ask): the one to three
## picks a new player should make before driving, each a row of pictured
## tiles, and a line saying the rest is in OPTIONS. `StartMenu._on_play` leads
## here from HOME's PLAY until DONE has been pressed once.
##
## Three rows at most, by device: HOW TO STEER and the steering thumb's side
## on a touch screen, the camera on every one. HOW TO STEER is two saved
## options asked as one question — the wheel spun or slid (`Q251`), or the
## handset's roll (`Q321`), offered where OPTIONS offers it.
##
## Nothing is saved or told here: a tile is `MenuOptions`' own pick, so the
## flags that pin an option, the signals `Main` hears and the rebuilt page are
## the OPTIONS pages'. Never the pause's: `StartMenu._build` leaves it out.

## A row's picks: each a node name, a text key, a `SetupCard` kind, whether it
## is the one in force, and what a press does.
const NAME: int = 0
const KEY: int = 1
const KIND: int = 2
const CURRENT: int = 3
const PRESSED: int = 4


func _setup() -> Control:
	var panel: ChamferPanel = _sheet("Setup", _profile.setup_px)
	var column: VBoxContainer = panel.get_node(StartMenu.SHEET_COLUMN)
	_heading(column, "Heading", _text.say("setup", _language))
	if _menu.stacked:
		_tiles(
			column,
			"Steers",
			"setup_steer",
			_steers(ControlOptions.has_motion_sensors() or ControlOptions.gyro_steer())
		)
		_tiles(column, "Sides", "side", _sides())
	_tiles(column, "Cameras", "camera", _cameras())
	_note(column, "Note", _text.say("setup_note", _language), _style.chip_muted)
	var foot: HBoxContainer = _foot_row(column)
	_button(foot, "Back", "back", _menu._show.bind(StartMenu.Page.HOME))
	_menu._first[StartMenu.Page.SETUP] = _button(foot, "Done", "setup_done", _menu._on_setup_done)
	return panel


## HOW TO STEER: the wheel spun, the wheel slid, or — with `tilt_offered`,
## where there is a sensor to read or a flag has it on — the handset rolled.
func _steers(tilt_offered: bool) -> Array:
	var options: MenuOptions = _menu._option_pages
	var tilting: bool = ControlOptions.gyro_steer()
	var wheel: String = ControlOptions.wheel()
	var steers: Array = [
		[
			"Spin",
			"setup_spin",
			"wheel_spin",
			not tilting and wheel == ControlOptions.SPIN,
			_pick_wheel.bind(ControlOptions.SPIN)
		],
		[
			"Slide",
			"setup_slide",
			"wheel_slide",
			not tilting and wheel == ControlOptions.SLIDE,
			_pick_wheel.bind(ControlOptions.SLIDE)
		],
	]
	if tilt_offered:
		steers.append(
			[
				"Tilt",
				"setup_tilt",
				"tilt",
				tilting,
				options._pick_gyro.bind(true, ControlOptions.gyro_steer, Settings.set_gyro_steer)
			]
		)
	return steers


## The wheel under a thumb: the handset's roll off, saved before the wheel's
## own pick redraws the page.
func _pick_wheel(choice: String) -> void:
	Settings.set_gyro_steer(false)
	if ControlOptions.gyro_steer():
		push_warning("menu: --gyro-steer= pins the handset's roll this run; the choice is saved")
	_menu._option_pages._pick_wheel(choice)


func _sides() -> Array:
	var options: MenuOptions = _menu._option_pages
	var on_right: bool = ControlOptions.steer_on_right()
	return [
		["Left", "side_left", "side_left", not on_right, options._pick_side.bind(false)],
		["Right", "side_right", "side_right", on_right, options._pick_side.bind(true)],
	]


func _cameras() -> Array:
	var options: MenuOptions = _menu._option_pages
	var cameras: Array = []
	var current: String = ControlOptions.camera()
	for code: String in ControlOptions.CAMERAS:
		cameras.append(
			[
				code.capitalize(),
				"camera_" + code,
				"camera_" + code,
				code == current,
				options._pick_camera.bind(code)
			]
		)
	return cameras


## A row of tiles named `node_name` under `column`, on an option's line with
## `label_key`'s name beside it.
func _tiles(column: VBoxContainer, node_name: String, label_key: String, picks: Array) -> void:
	var row := HBoxContainer.new()
	row.name = node_name
	row.add_theme_constant_override(&"separation", _profile.button_gap_px)
	_option_line(column, node_name, label_key).add_child(row)
	for pick: Array in picks:
		_tile(row, pick)


## One pick: a button a tile's size with nothing of its own drawn, its
## `SetupCard` under it and its name on the card's foot. The one in force is
## the marker, lit and not a choice (`_mark_current`).
func _tile(row: HBoxContainer, pick: Array) -> void:
	var button := Button.new()
	button.name = pick[NAME]
	button.flat = true
	button.custom_minimum_size = _profile.setup_tile_px
	button.focus_mode = Control.FOCUS_ALL
	var empty := StyleBoxEmpty.new()
	for state: StringName in [
		&"normal", &"hover", &"pressed", &"focus", &"hover_pressed", &"disabled"
	]:
		button.add_theme_stylebox_override(state, empty)
	row.add_child(button)

	var card := SetupCard.new()
	card.name = "Picture"
	card.kind = pick[KIND]
	card.style = _style
	card.foot_px = _profile.setup_tile_foot_px
	card.current = pick[CURRENT]
	card.set_anchors_preset(Control.PRESET_FULL_RECT)
	button.add_child(card)

	var label: Label = _line("Name", _text.say(pick[KEY], _language))
	_size(label, _profile.heading_size_zh, _profile.heading_size, _brush())
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	label.autowrap_mode = TextServer.AUTOWRAP_OFF
	label.set_anchors_preset(Control.PRESET_BOTTOM_WIDE)
	label.offset_top = -_profile.setup_tile_foot_px
	button.add_child(label)

	if pick[CURRENT]:
		button.disabled = true
		button.focus_mode = Control.FOCUS_NONE
		label.add_theme_color_override(&"font_color", _style.dial_needle)
		return
	button.pressed.connect(pick[PRESSED])
	button.mouse_entered.connect(_menu._hover.bind(button))
	button.focus_entered.connect(card.set.bind(&"lit", true))
	button.focus_exited.connect(card.set.bind(&"lit", false))
