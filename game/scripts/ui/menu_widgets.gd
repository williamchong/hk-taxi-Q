class_name MenuWidgets
extends RefCounted
## What every page of the start menu is built from (`Q319`, moved out of
## `start_menu.gd`): the column off the corner on its blurred card, a sheet, a
## choice with its stroke of the brush, an option's line of choices, and the
## lines of text, each in the page's language and `MenuProfile`'s numbers.
##
## The parent of the page scripts (`MenuHome`, `MenuOptions`, `MenuSheets`,
## `MenuReport`, `MenuPause`), so a page calls `_button` as it did inside the
## menu. Each is handed the `StartMenu` and builds under its root; the menu
## keeps what a page only reads or tells — which page is up (`_show`), where
## the focus lands (`_first`), the faces, and the signals `Main` hears.
##
## ⚠️ A `RefCounted`: a signal's connection holds no reference to it, so the
## menu holds each page script for as long as it lives.

## The menu these pages are built for, and its three tables.
var _menu: StartMenu = null
var _profile: MenuProfile = null
var _style: HudStyle = null
var _text: MenuText = null
## The menu's language and its root, read through: both change under a
## rebuild (`StartMenu._relabel`).
var _language: String:
	get:
		return _menu._language
var _root: Control:
	get:
		return _menu._root


func _init(menu: StartMenu) -> void:
	_menu = menu
	_profile = menu._profile
	_style = menu._style
	_text = menu._text


## A column of controls off the safe area's bottom-left corner, growing up, on
## its blurred card (`_fit_card`).
func _column(node_name: String) -> VBoxContainer:
	var column := VBoxContainer.new()
	column.name = node_name
	column.add_theme_constant_override(&"separation", _profile.button_gap_px)
	column.set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	column.grow_vertical = Control.GROW_DIRECTION_BEGIN
	column.offset_left = _profile.margin_px.x
	column.offset_right = _profile.margin_px.x + _profile.button_px.x
	column.offset_top = -_profile.margin_px.y
	column.offset_bottom = -_profile.margin_px.y
	# The card behind it: the root's child, before the column so it draws
	# under it, shown and hidden with it — a child of the column would be laid
	# out by it, and a top-level one drew over it.
	var backdrop: ColorRect = _backdrop(_root)
	column.visibility_changed.connect(_follow.bind(backdrop, column))
	column.item_rect_changed.connect(_fit_card.bind(backdrop, column))
	column.minimum_size_changed.connect(_fit_height.bind(column))
	# A lambda: every column's `_fit_height.bind` on the root's `resized` would be one connection.
	_root.resized.connect(func() -> void: _fit_height(column))
	_root.add_child(column)
	return column


## Keep a column's top `margin_px.y / 2` under the safe area's top edge, the
## 成績表's inset: where it would grow past that (HOME with CONTINUE on a
## phone), its gaps close up to fit, never under 0. The corner stays put, so
## each BACK lands where the last one did.
func _fit_height(column: VBoxContainer) -> void:
	var gaps: int = -1
	for child: Node in column.get_children():
		if child is Control and (child as Control).visible:
			gaps += 1
	if gaps < 1:
		return
	var separation: int = column.get_theme_constant(&"separation")
	var content: float = column.get_combined_minimum_size().y - separation * gaps
	var room: float = _root.size.y - _profile.margin_px.y * 1.5
	var fit: int = clampi(floori((room - content) / gaps), 0, _profile.button_gap_px)
	if fit != separation:
		column.add_theme_constant_override(&"separation", fit)


## The blurred card around `column` (`Q282`): `card_pad_px` past its lines on
## every side, fading in over `card_feather_px` from each edge, so the text
## has a field and the city round it stays sharp.
func _fit_card(backdrop: ColorRect, column: Control) -> void:
	var card: Rect2 = column.get_rect().grow(_profile.card_pad_px)
	backdrop.position = card.position
	backdrop.size = card.size
	var material: ShaderMaterial = backdrop.material
	material.set_shader_parameter(&"feather", Vector2.ONE * _profile.card_feather_px / card.size)


func _follow(backdrop: CanvasItem, page: CanvasItem) -> void:
	backdrop.visible = page.visible


## A panel that draws nothing of its own (`Q163`): the HUD's readouts float on
## the glass, and so do the menu's.
func _panel(node_name: String) -> ChamferPanel:
	return ChamferPanel.bare(_style, node_name)


## A sheet for a page with more than a column of buttons on it: the whole
## screen dimmed by the scrim, and a padded column of `size_px` centred on it.
## With `full_height_width_px` the padded column is that wide and runs top to
## foot of the safe area instead (`Q206`), for a sheet whose middle scrolls.
func _sheet(node_name: String, size_px: Vector2, full_height_width_px: int = 0) -> ChamferPanel:
	var full_height: bool = full_height_width_px > 0
	var panel: ChamferPanel = _panel(node_name)
	panel.set_anchors_preset(Control.PRESET_FULL_RECT)
	_root.add_child(panel)
	var shade: ColorRect = _backdrop(panel)
	shade.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	# To the glass, past the notch's line (`Q204`); the text stays inside it.
	HudLayout.bleed(shade, _root)

	var centre: Control = Control.new() if full_height else CenterContainer.new()
	centre.name = "Centre"
	centre.set_anchors_preset(Control.PRESET_FULL_RECT)
	panel.add_child(centre)

	var pad: MarginContainer = StartMenu.padded(_profile.credits_pad_px)
	if full_height:
		pad.set_anchors_preset(Control.PRESET_CENTER_TOP)
		pad.anchor_bottom = 1.0
		pad.offset_left = -full_height_width_px / 2.0
		pad.offset_right = full_height_width_px / 2.0
	else:
		pad.custom_minimum_size = size_px
	centre.add_child(pad)

	var column := VBoxContainer.new()
	column.name = "Column"
	column.add_theme_constant_override(&"separation", _profile.button_gap_px)
	pad.add_child(column)
	return panel


## The blurred, tinted screen behind `parent`'s text (`backdrop_blur.gdshader`),
## edge to edge until `_fit_card` feathers it; add it before the text it is for.
func _backdrop(parent: Control) -> ColorRect:
	var backdrop := ColorRect.new()
	backdrop.name = "Backdrop"
	backdrop.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var material := ShaderMaterial.new()
	material.shader = StartMenu.BACKDROP
	material.set_shader_parameter(&"blur_lod", _profile.backdrop_lod)
	material.set_shader_parameter(&"tint", _style.scrim)
	backdrop.material = material
	parent.add_child(backdrop)
	return backdrop


## A sheet's foot: the way back to `to`, right-aligned. Returned for the focus.
func _foot(column: VBoxContainer, to: StartMenu.Page = StartMenu.Page.HOME) -> Button:
	return _button(_foot_row(column), "Back", "back", _menu._show.bind(to))


## The foot's row, for a sheet with more than the way back in it.
func _foot_row(column: VBoxContainer) -> HBoxContainer:
	var foot := HBoxContainer.new()
	foot.name = SheetImage.FOOT
	foot.alignment = BoxContainer.ALIGNMENT_END
	foot.add_theme_constant_override(&"separation", _profile.button_gap_px)
	column.add_child(foot)
	return foot


## A choice: bare brush lettering (`Q163`, `Q218`), with a stroke of the brush
## behind the words while the pointer or the focus is on it. Returned for the
## focus and the marker; the panel goes under `parent`.
func _button(
	parent: Control, node_name: String, key: String, pressed: Callable = Callable()
) -> Button:
	var panel: ChamferPanel = _panel(node_name)
	panel.custom_minimum_size = _profile.button_px
	# Its own width in any container: a lone BACK under a row of two would
	# otherwise stretch to the row.
	panel.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	parent.add_child(panel)
	# The highlight: a stroke of the brush behind the words, unseen until the
	# pointer or the focus is on the choice. Each choice its own hand.
	var stroke := InkStroke.new()
	stroke.name = "Stroke"
	stroke.ink = Color.TRANSPARENT
	stroke.seed_value = key.hash()
	stroke.set_anchors_preset(Control.PRESET_FULL_RECT)
	stroke.offset_left = -_style.plate_pad.y
	stroke.offset_top = _style.plate_pad.y / 2.0
	stroke.offset_bottom = -_style.plate_pad.y / 2.0
	panel.add_child(stroke)

	var button := Button.new()
	button.name = "Button"
	button.flat = true
	button.text = _text.say(key, _language)
	button.set_anchors_preset(Control.PRESET_FULL_RECT)
	button.focus_mode = Control.FOCUS_ALL
	button.alignment = HORIZONTAL_ALIGNMENT_LEFT
	# The stroke is the whole look; the theme's box would draw over it.
	var empty := StyleBoxEmpty.new()
	empty.content_margin_left = _style.plate_pad.y * 2.0
	for state: StringName in [
		&"normal", &"hover", &"pressed", &"focus", &"hover_pressed", &"disabled"
	]:
		button.add_theme_stylebox_override(state, empty)
	button.add_theme_color_override(&"font_color", _style.plate_ink)
	# An outline, not `HudStyle.shade`'s shadow: a `Button` has no shadow.
	button.add_theme_color_override(&"font_outline_color", _style.float_shadow)
	button.add_theme_constant_override(&"outline_size", _style.float_shadow_px)
	for state: StringName in [
		&"font_focus_color", &"font_pressed_color", &"font_hover_pressed_color"
	]:
		button.add_theme_color_override(state, _style.chip_ink)
	_size(button, _profile.button_size_zh, _profile.button_size, _brush())
	if pressed.is_valid():
		button.pressed.connect(pressed)
	# Hover IS focus, so the stroke follows the pointer and the pad alike
	# and there is one highlighted choice at a time. The hover's ink follows
	# the focus, not the pointer: a finger leaves the pointer over the last
	# choice it tapped.
	button.mouse_entered.connect(_menu._hover.bind(button))
	button.focus_entered.connect(_light.bind(button, stroke, true))
	button.focus_exited.connect(_light.bind(button, stroke, false))
	_light(button, stroke, false)
	panel.add_child(button)
	return button


func _light(button: Button, stroke: InkStroke, lit: bool) -> void:
	stroke.ink = _style.brush_stroke if lit else Color.TRANSPARENT
	button.add_theme_color_override(
		&"font_hover_color", _style.chip_ink if lit else _style.plate_ink
	)


## The current option: lit in the dial's amber — not the accent, which is the
## focus's and would make the current choice and the cursor one colour — and
## not a button any more.
func _mark_current(button: Button, current: bool) -> void:
	if not current:
		return
	button.disabled = true
	button.focus_mode = Control.FOCUS_NONE
	button.add_theme_color_override(&"font_disabled_color", _style.dial_needle)


## An option under `column`: one line, `label_key`'s name in the label column
## — none for "", where the page's own heading says it — and beside it a row
## named `node_name` of choices as wide as their words, the one at `current`
## marked. Each of `choices` is a node name, a text key and what a press does.
## One line an option (`Q282`) keeps a phone's tallest group on the glass.
func _choices(
	column: VBoxContainer, node_name: String, label_key: String, choices: Array, current: int
) -> void:
	var row := HBoxContainer.new()
	row.name = node_name
	row.add_theme_constant_override(&"separation", _profile.button_gap_px)
	_option_line(column, node_name, label_key).add_child(row)
	for index: int in choices.size():
		var choice: Array = choices[index]
		# The current one is the marker: lit and not a choice, so there is
		# nothing to press that changes nothing.
		_mark_current(_choice(row, choice[0], choice[1], choice[2]), index == current)


## An option's line under `column`, named `node_name` + "Line", with `label_key`'s
## name in the label column, or none for "". Returned for what goes beside it.
func _option_line(column: VBoxContainer, node_name: String, label_key: String) -> HBoxContainer:
	var line := HBoxContainer.new()
	line.name = node_name + "Line"
	line.add_theme_constant_override(&"separation", _profile.button_gap_px)
	column.add_child(line)
	if not label_key.is_empty():
		# The label under the choices it names (`Q282`): the interface face, small
		# and muted, so the eye goes to the page's name and then the choices.
		var label: Label = _line("Label", _text.say(label_key, _language))
		_size(label, _profile.option_label_size_zh, _profile.option_label_size)
		label.add_theme_color_override(&"font_color", _style.chip_muted)
		_label_column(label)
		line.add_child(label)
	return line


## `label` in an option's label column: that wide, wrapping, and centred on
## the line's height.
func _label_column(label: Label) -> void:
	label.custom_minimum_size.x = _profile.option_label_px
	label.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	label.size_flags_vertical = Control.SIZE_SHRINK_CENTER


## A choice of an option's: `_button`'s, as wide as its words with the stroke's
## margin on both sides, and never narrower than `choice_px`.
func _choice(row: HBoxContainer, node_name: String, key: String, pressed: Callable) -> Button:
	var button: Button = _button(row, node_name, key, pressed)
	button.alignment = HORIZONTAL_ALIGNMENT_CENTER
	# Every state shares the one box `_button` made.
	var box: StyleBox = button.get_theme_stylebox(&"normal")
	box.content_margin_right = box.content_margin_left
	var panel: Control = button.get_parent()
	var fit: Callable = func() -> void:
		panel.custom_minimum_size.x = maxf(_profile.choice_px, button.get_combined_minimum_size().x)
	# The words' width is known once the button is in the tree, its font read.
	button.minimum_size_changed.connect(fit)
	fit.call()
	return button


## A column page's name over its choices (`Q282`): the heading in the page
## size, the top of the page's three ranks — the name, the choices in the
## brush at `button_size`, an option's label small in the interface face.
func _page_heading(column: VBoxContainer, text: String) -> void:
	var heading: Label = _heading(column, "Heading", text)
	_size(heading, _profile.page_heading_size_zh, _profile.page_heading_size, _brush())


## A sheet's heading under `parent`: a line in the dial's amber at the heading
## size.
func _heading(parent: Control, node_name: String, text: String) -> Label:
	var heading: Label = _line(node_name, text)
	_size(heading, _profile.heading_size_zh, _profile.heading_size, _brush())
	heading.add_theme_color_override(&"font_color", _style.dial_needle)
	parent.add_child(heading)
	return heading


## A line of menu text in the plate's ink and the HUD's shadow, wrapping inside
## its column.
func _line(node_name: String, text: String) -> Label:
	var label := Label.new()
	label.name = node_name
	label.text = text
	label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	label.add_theme_color_override(&"font_color", _style.plate_ink)
	return _style.shade(label)


## A line of body text under `parent`, in `ink`.
func _note(parent: Control, node_name: String, said: String, ink: Color) -> Label:
	var note: Label = _line(node_name, said)
	_size(note, _profile.body_size_zh, _profile.body_size)
	note.add_theme_color_override(&"font_color", ink)
	parent.add_child(note)
	return note


func _gap(node_name: String, px: int) -> Control:
	var gap := Control.new()
	gap.name = node_name
	gap.mouse_filter = Control.MOUSE_FILTER_IGNORE
	gap.custom_minimum_size = Vector2(0.0, px)
	return gap


## The brush for the page's language, the heavier cut for the game's name.
func _brush(title: bool = false) -> Font:
	if _language == Locale.CHINESE:
		return _menu._font_title if title else _menu._font_brush
	return _menu._font_title_en if title else _menu._font_brush_en


## A size for the language: a Chinese face sets larger than the Latin at every
## line. The line takes `face`; with none, Chinese takes the 黑體 — the menu's
## running text is interface, and the Kai is the HUD's, for names (`Q218`) —
## and English the theme's.
func _size(control: Control, zh: int, en: int, face: Font = null) -> void:
	var chinese: bool = _language == Locale.CHINESE
	control.add_theme_font_size_override(&"font_size", Locale.pick(zh, en, _language))
	var font: Font = face
	if font == null and chinese:
		font = _menu._font_hei
	if font != null:
		control.add_theme_font_override(&"font", font)
