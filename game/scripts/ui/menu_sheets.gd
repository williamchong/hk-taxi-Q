class_name MenuSheets
extends MenuWidgets
## The start menu's sheets of text (`Q319`, moved out of `start_menu.gd`): how
## to play, the credits hard rule 6 requires, and the engine's notices.
## `verify_menu.gd` holds the credits' wording.


## How to play, as a row of steps: a drawn picture over a caption each
## (`GuideCard` says why drawn), in reading order from the table.
func _guide() -> Control:
	var panel: ChamferPanel = _sheet("Guide", _profile.guide_px)
	var column: VBoxContainer = panel.get_node(StartMenu.SHEET_COLUMN)
	_heading(column, "Heading", _text.say("guide", _language))

	var row := HBoxContainer.new()
	row.name = "Steps"
	row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	row.add_theme_constant_override(&"separation", _profile.credits_pad_px)
	column.add_child(row)
	for index: int in _text.guide.size():
		var entry: Variant = _text.guide[index]
		if not entry is Dictionary:
			continue
		var step := VBoxContainer.new()
		step.name = "Step%d" % index
		step.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		step.add_theme_constant_override(&"separation", _profile.button_gap_px)
		row.add_child(step)
		var card := GuideCard.new()
		card.name = "Picture"
		card.kind = str((entry as Dictionary).get("picture", ""))
		card.style = _style
		card.custom_minimum_size = _profile.guide_picture_px
		card.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
		step.add_child(card)
		var title: Label = _line(
			"Heading",
			(
				"%d. %s"
				% [index + 1, MenuText.pick((entry as Dictionary).get("heading"), _language, "")]
			)
		)
		_size(title, _profile.heading_size_zh, _profile.heading_size, _brush())
		step.add_child(title)
		var body: Label = _line(
			"Body", MenuText.pick((entry as Dictionary).get("body"), _language, "")
		)
		_size(body, _profile.body_size_zh, _profile.body_size)
		body.add_theme_color_override(&"font_color", _style.chip_muted)
		step.add_child(body)

	_menu.first[StartMenu.Page.GUIDE] = _foot(column, _menu.home_page())
	return panel


## The credits, centred, scrolling: the data's owners, the typeface, the
## engine, and what the code and the hand-made assets are under.
func _credits() -> Control:
	var panel: ChamferPanel = _sheet("Credits", _profile.credits_px)
	var column: VBoxContainer = panel.get_node(StartMenu.SHEET_COLUMN)

	var scroll := ScrollContainer.new()
	scroll.name = "Scroll"
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	scroll.follow_focus = true
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	column.add_child(scroll)

	var lines := VBoxContainer.new()
	lines.name = "Lines"
	lines.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	lines.add_theme_constant_override(&"separation", _profile.button_gap_px)
	scroll.add_child(lines)
	for index: int in _text.credits.size():
		var entry: Variant = _text.credits[index]
		if not entry is Dictionary:
			continue
		_heading(
			lines,
			"Heading%d" % index,
			MenuText.pick((entry as Dictionary).get("heading"), _language, "")
		)
		var body: Label = _line(
			"Body%d" % index, MenuText.pick((entry as Dictionary).get("body"), _language, "")
		)
		_size(body, _profile.body_size_zh, _profile.body_size)
		lines.add_child(body)

	var foot: HBoxContainer = _foot_row(column)
	_button(foot, "Notices", "notices", _menu.show_page.bind(StartMenu.Page.NOTICES))
	_menu.first[StartMenu.Page.CREDITS] = _button(
		foot, "Back", "back", _menu.show_page.bind(StartMenu.Page.HOME)
	)
	return panel


## The engine's third-party notices, the engine's own words at runtime
## (`EngineNotices` says why they are read and not copied): a heading and a
## lead in the player's language over the English text, which is the only
## text the licences exist in. A `RichTextLabel` for its own scroll and its
## threaded layout — the text runs to some 100 components and 19 licences,
## which a `Label` in a `ScrollContainer` lays out on the main thread at every
## resize.
func _notices() -> Control:
	var panel: ChamferPanel = _sheet("Notices", _profile.credits_px)
	var column: VBoxContainer = panel.get_node(StartMenu.SHEET_COLUMN)
	_heading(column, "Heading", _text.say("notices_title", _language))
	var lead: Label = _line("Lead", _text.say("notices_lead", _language))
	_size(lead, _profile.body_size_zh, _profile.body_size)
	lead.add_theme_color_override(&"font_color", _style.chip_muted)
	column.add_child(lead)

	var text := RichTextLabel.new()
	text.name = "Text"
	text.bbcode_enabled = false
	text.threaded = true
	text.scroll_active = true
	text.selection_enabled = false
	text.focus_mode = Control.FOCUS_NONE
	text.size_flags_vertical = Control.SIZE_EXPAND_FILL
	text.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	# English, so the Latin size whatever the language; the theme's face, since
	# the Kai has no Latin of its own.
	text.add_theme_font_size_override(&"normal_font_size", _profile.body_size)
	text.add_theme_color_override(&"default_color", _style.plate_ink)
	column.add_child(text)
	_menu.notices_label = text

	_menu.first[StartMenu.Page.NOTICES] = _foot(column, StartMenu.Page.CREDITS)
	return panel
