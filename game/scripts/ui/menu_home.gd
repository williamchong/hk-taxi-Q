class_name MenuHome
extends MenuWidgets
## The start menu's way into a drive (`Q319`, moved out of `start_menu.gd`):
## HOME with a saved run's CONTINUE (`Q253`), PLAY's two modes (`Q162`) and
## FREE MODE's hour (`Q266`). `StartMenu._build` calls each page once.


## The title and the three choices, a column off the bottom-left corner: the
## car is the picture and the column keeps off it.
func _home() -> Control:
	var column: VBoxContainer = _column("Home")
	# The game's name in the page's language (`Q208`): 香港的士車神 in the brush,
	# Hong Kong Taxi Ace in the theme's face.
	var title: Label = _line("Title", _text.say("title", _language))
	_size(title, _profile.title_size_zh, _profile.title_size, _brush(true))
	# One line, wider than the column: the name is the page's width, not the
	# buttons'.
	title.autowrap_mode = TextServer.AUTOWRAP_OFF
	column.add_child(title)
	# A stroke of the brush under the name, in the taxi's red.
	var swash := InkStroke.new()
	swash.name = "Swash"
	swash.ink = _style.brush_stroke
	swash.seed_value = 7
	swash.custom_minimum_size = Vector2(_profile.button_px.x, _profile.button_gap_px * 1.5)
	swash.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	column.add_child(swash)
	var subtitle: Label = _line("Subtitle", _text.say("subtitle", _language))
	_size(subtitle, _profile.subtitle_size_zh, _profile.subtitle_size)
	subtitle.add_theme_color_override(&"font_color", _style.chip_muted)
	column.add_child(subtitle)
	# No shift best here (`Q283`, the user's call): beside a saved run's line it
	# was two shift numbers on one page. RECORD's top line and REPORT carry it.
	_menu.saved_run = _saved_run()
	# The gap over the choices, but for a saved run's: its line under CONTINUE
	# is the row a handset has no room to add over the title.
	if _menu.saved_run == null:
		column.add_child(_gap("Gap", _profile.button_gap_px * 2))
	else:
		_saved_choices(column, _menu.saved_run)
	var play: Button = _button(column, "Play", "start", _menu.on_play)
	# CONTINUE took the focus where there is a run to continue.
	_menu.first[StartMenu.Page.HOME] = _menu.first.get(StartMenu.Page.HOME, play)
	_button(column, "Record", "record", _menu.show_page.bind(StartMenu.Page.RECORD))
	_button(column, "Guide", "guide", _menu.show_page.bind(StartMenu.Page.GUIDE))
	_button(column, "Options", "options", _menu.show_page.bind(_menu.options_page()))
	_button(column, "Credits", "credits", _menu.show_page.bind(StartMenu.Page.CREDITS))
	return column


## A saved run's CONTINUE (`Q253`), focused, over PLAY, with the run's line
## tight under it: a choice of its own, as wide as any (`Q283`).
func _saved_choices(column: VBoxContainer, saved: RunSave) -> void:
	var block := VBoxContainer.new()
	block.name = "Saved"
	block.add_theme_constant_override(&"separation", 0)
	column.add_child(block)
	_menu.first[StartMenu.Page.HOME] = _button(block, "Continue", "continue", _menu.on_continue)
	var caption: Label = _line("Caption", _saved_caption(saved))
	_size(caption, _profile.body_size_zh, _profile.body_size)
	caption.add_theme_color_override(&"font_color", _style.chip_muted)
	block.add_child(caption)


## The two ways to play (`Q162`), behind HOME's one PLAY: the shift first,
## then free mode, and the way back.
func _play() -> Control:
	var column: VBoxContainer = _column("Play")
	_page_heading(column, _text.say("start", _language))
	_menu.first[StartMenu.Page.PLAY] = _button(
		column, "Shift", "shift", _menu.on_start.bind(DayClock.Mode.SHIFT)
	)
	_button(column, "Free", "free", _menu.show_page.bind(StartMenu.Page.FREE))
	column.add_child(_gap("Gap", _profile.button_gap_px))
	_button(column, "Back", "back", _menu.show_page.bind(StartMenu.Page.HOME))
	return column


## FREE MODE's hour, picked as it begins (`Q266`): each of the three starts
## the drive, the last one picked focused, and BACK is PLAY. Its own page: as
## an option line on PLAY, beside the modes, it read as a third way to play
## (`Q283`, the user's call).
func _free() -> Control:
	var column: VBoxContainer = _column("Free")
	_page_heading(column, _text.say("time", _language))
	for time: DayClock.FreeTime in StartMenu.free_times():
		var code: String = DayClock.free_time_code(time)
		var choice: Button = _button(
			column, code.capitalize(), "time_" + code, _menu.on_free.bind(time)
		)
		if time == DayClock.free_time():
			_menu.first[StartMenu.Page.FREE] = choice
	column.add_child(_gap("Gap", _profile.button_gap_px))
	_button(column, "Back", "back", _menu.show_page.bind(StartMenu.Page.PLAY))
	return column


## The run CONTINUE picks up: the saved one, or a sample under `SAMPLE_ARG`,
## and none under any other frame's flag — a frame never shows what this
## machine last drove.
func _saved_run() -> RunSave:
	if Cmdline.value(StartMenu.SAMPLE_ARG) == "on":
		return RunSave.sample()
	if not Cmdline.value(StartMenu.PAGE_ARG).is_empty():
		return null
	return RunSave.load_saved()


## CONTINUE's line: the mode, the shift's hour or the time a free drive has
## run, and what the run has banked.
func _saved_caption(saved: RunSave) -> String:
	var shift: bool = saved.mode == DayClock.Mode.SHIFT
	var when: String = (
		DayClock.clock_text(saved.hour_h)
		if shift and not is_nan(saved.hour_h)
		else StartMenu.duration_text(saved.driven_s())
	)
	return (
		_text.say("saved_run", _language)
		% [
			_text.say("shift" if shift else "free", _language),
			when,
			FareFace.money(saved.earned_hkd())
		]
	)
