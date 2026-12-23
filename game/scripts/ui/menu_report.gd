class_name MenuReport
extends MenuWidgets
## The start menu's results (`Q319`, moved out of `start_menu.gd`): a run's
## REPORT (`Q162`), the lifetime RECORD (`Q169`), and the 成績表 either stands
## beside or over — stacked into a scroll on a touch screen (`Q206`) — with
## its SAVE RESULT. `MenuPause` puts the same sheet beside a free drive's
## PAUSE. What a run banked is `StartMenu.Report`, filled by `Main`; the press
## that saves the picture is `StartMenu.save_sheet`, which waits on the tree.


## 交更 (`Q162`): what the shift banked, over the best, and the way to the
## next — a column off the corner like HOME's, so the car stays the picture.
## A free drive's has its name for a heading and the time driven for the best:
## a drive with no end has no total to weigh.
func _report() -> Control:
	var column: VBoxContainer = _column("Report")
	var shown: StartMenu.Report = _menu.report if _menu.report != null else StartMenu.Report.new()
	var free: bool = shown.mode == DayClock.Mode.FREE
	var heading: Label = _line("Heading", _text.say("free" if free else "handover", _language))
	_size(heading, _profile.heading_size_zh, _profile.heading_size, _brush())
	heading.add_theme_color_override(&"font_color", _style.dial_needle)
	column.add_child(heading)
	var total: Label = _line("Total", "HK$" + FareFace.money(shown.total_hkd))
	total.add_theme_font_size_override(&"font_size", _profile.title_size)
	column.add_child(total)
	var fares: Label = _line(
		"Fares", _text.say("report_fares", _language) % [shown.deliveries, shown.bails]
	)
	_size(fares, _profile.body_size_zh, _profile.body_size)
	fares.add_theme_color_override(&"font_color", _style.chip_muted)
	column.add_child(fares)
	var best: Label
	if free:
		best = _line(
			"Driven", _text.say("driven", _language) % StartMenu.duration_text(shown.tally.driven_s)
		)
	else:
		best = _line(
			"Best",
			(
				_text.say("new_best", _language)
				if shown.new_best
				else _text.say("best", _language) + FareFace.money(shown.best_hkd)
			)
		)
	_size(best, _profile.body_size_zh, _profile.body_size)
	best.add_theme_color_override(
		&"font_color", _style.accent if shown.new_best else _style.dial_needle
	)
	column.add_child(best)
	column.add_child(_gap("Gap", _profile.button_gap_px))
	_menu.first[StartMenu.Page.REPORT] = _button(
		column, "Again", "again_free" if free else "again", _menu.on_start.bind(shown.mode)
	)
	_button(column, "Menu", "menu", _menu.show_page.bind(StartMenu.Page.HOME))
	# Only a real report: every other menu builds this page and never shows it.
	if _menu.report != null:
		_save_button(column, _beside(column, _menu.report.tally))
	return column


## The lifetime record (`P3-76`, `Q169`), off HOME: the 成績表's form on every run
## added up, over the shifts and the fares.
func _record() -> Control:
	var panel: ChamferPanel = _sheet(
		"Record", _profile.ledger_px, _profile.ledger_stacked_width_px if _menu.stacked else 0
	)
	var column: VBoxContainer = panel.get_node(StartMenu.SHEET_COLUMN)
	# The page's name and the best shift on one line, the best on the right
	# where the sheet's money stands, and the runs under them: three lines of
	# one size took a third of a phone's glass before the first table.
	var top := HBoxContainer.new()
	top.name = "Top"
	column.add_child(top)
	_sheet_type(_heading(top, "Heading", _text.say("record", _language)))
	var best: Label = _note(
		top,
		"Best",
		_text.say("best", _language) + FareFace.money(DriverRecord.best_shift_hkd()),
		_style.plate_ink
	)
	best.size_flags_horizontal = Control.SIZE_SHRINK_END
	best.size_flags_vertical = Control.SIZE_SHRINK_END
	best.autowrap_mode = TextServer.AUTOWRAP_OFF
	_sheet_type(best)
	var tally: SessionTally = _menu.shown_tally(DriverRecord.lifetime())
	_sheet_type(
		_note(
			column,
			"Runs",
			(
				_text.say("record_runs", _language)
				% [DriverRecord.shifts_finished(), tally.deliveries, tally.bails]
			),
			_style.chip_muted
		)
	)
	_scrolled(column, _ledger(tally))
	var foot: HBoxContainer = _foot_row(column)
	_save_button(foot, column)
	_menu.first[StartMenu.Page.RECORD] = _button(
		foot, "Back", "back", _menu.show_page.bind(StartMenu.Page.HOME)
	)
	return panel


## The 成績表 under a page's column, off the safe area's right edge on its own
## blurred ground, shown and hidden with `page`. Returns the sheet's column.
func _beside(page: Control, tally: SessionTally) -> VBoxContainer:
	var panel: ChamferPanel = _panel("Ledger")
	if _menu.stacked:
		# What the page's column leaves, top to foot (`Q206`): never over it.
		panel.set_anchors_preset(Control.PRESET_FULL_RECT)
		panel.offset_left = _profile.margin_px.x * 1.5 + _profile.button_px.x
		panel.offset_right = -_profile.margin_px.x / 2.0
		panel.offset_top = _profile.margin_px.y / 2.0
		panel.offset_bottom = -_profile.margin_px.y / 2.0
	else:
		panel.set_anchors_preset(Control.PRESET_CENTER_RIGHT)
		panel.offset_left = -_profile.margin_px.x / 2.0 - _profile.ledger_px.x
		panel.offset_right = -_profile.margin_px.x / 2.0
		panel.offset_top = -_profile.ledger_px.y / 2.0
		panel.offset_bottom = _profile.ledger_px.y / 2.0
	_root.add_child(panel)
	_backdrop(panel).set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	var pad: MarginContainer = StartMenu.padded(_profile.credits_pad_px)
	pad.set_anchors_preset(Control.PRESET_FULL_RECT)
	panel.add_child(pad)
	var column := VBoxContainer.new()
	column.name = "Column"
	column.add_theme_constant_override(&"separation", _profile.button_gap_px)
	pad.add_child(column)
	_sheet_type(_heading(column, "Heading", _text.say("sheet_title", _language)))
	_scrolled(column, _ledger(_menu.shown_tally(tally)))
	# A lambda, not `_follow.bind`: the column's backdrop already holds that
	# connection, and two binds of one method are one connection to Godot.
	page.visibility_changed.connect(func() -> void: panel.visible = page.visible)
	return column


## SAVE RESULT under `parent`, for `sheet`'s column (`SheetImage`, `P3-80`); none
## on a phone.
func _save_button(parent: Control, sheet: Control) -> void:
	if not SheetImage.offered():
		return
	var button: Button = _button(parent, "Save", "sheet_save")
	button.pressed.connect(_menu.save_sheet.bind(sheet, button))


func _ledger(tally: SessionTally) -> LedgerCard:
	var card := LedgerCard.new()
	card.name = "Card"
	card.build(tally, _text, _profile, _style, _language, _menu.font_hei, _menu.stacked)
	return card


## `card` under `column`: as it is at a desk, or stacked in a scroll that takes
## the column's slack on a phone, so the page's buttons stay on the glass.
func _scrolled(column: VBoxContainer, card: LedgerCard) -> void:
	if not _menu.stacked:
		column.add_child(card)
		return
	var scroll := ScrollContainer.new()
	scroll.name = StartMenu.SCROLL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	# The bar draws over the scroll's child, so the card stands clear of it:
	# its last column of digits was under the bar.
	var gutter := MarginContainer.new()
	gutter.name = StartMenu.GUTTER
	gutter.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	gutter.add_theme_constant_override(
		&"margin_right",
		ceili(scroll.get_v_scroll_bar().get_combined_minimum_size().x) + _profile.button_gap_px
	)
	gutter.add_child(card)
	scroll.add_child(gutter)
	column.add_child(scroll)


## A sheet's own line at the stacked 成績表's scale, so a heading over the
## tables is never smaller than the rows under it (`Q206`).
func _sheet_type(label: Label) -> void:
	var px: int = label.get_theme_font_size(&"font_size")
	label.add_theme_font_size_override(&"font_size", _profile.ledger_scaled(px, _menu.stacked))
