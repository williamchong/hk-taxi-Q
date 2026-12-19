class_name HudKit
extends RefCounted
## What every part of the HUD is built from (`Q319`): the two tables, the
## language, the faces, and the small builders `hud.gd` held before its parts
## moved to scripts of their own — `hud_street.gd`, `hud_drive.gd`,
## `hud_fares.gd`, `hud_clock.gd`. One is made per HUD, by `Hud._build`, and
## handed to each part.

var style: HudStyle = null
var layout: HudLayout = null
## The language the callout reads in (`Locale`); the plate stays bilingual.
var language: String = Locale.DEFAULT
## The plate's Chinese face, kept for the callout's second line.
var font_zh: Font = null
## The 黑體 for what is interface and not a name: captions, units, a sum
## flashed alone.
## The Kai keeps the plate and the callout's place and road, as on a street.
var font_hei: Font = null
## What a skill or a penalty is named in (`StreetPlate.load_font_flash`): the
## flash, and the combo's lines.
var font_flash: Font = null
## `street_plate.json`'s display substitutions (`Q54`), for the plate and the
## callout.
var substitutions: Dictionary = {}


func _init(hud_style: HudStyle, hud_layout: HudLayout, graph: RoadGraph) -> void:
	style = hud_style
	layout = hud_layout
	language = Locale.language()
	var plate_tuning: Dictionary = StreetPlate.load_tuning()
	substitutions = plate_tuning.get("substitutions", {}) as Dictionary
	# ⚠️ Skipped where there is no city, and that is not a micro-optimisation:
	# the face is **6.4 MB**, and without a road graph no street ever resolves,
	# so the plate stays hidden for the life of the run. That is every headless
	# verify tool that instantiates a drive scene, and every clone that has not
	# built a region. `Hud._wanted()` deliberately does not skip headless, so this is
	# the guard that keeps it honest.
	if graph != null and not graph.is_empty():
		font_zh = StreetPlate.load_font_zh("hud")
		# Every line set in it is Chinese; the Kai is loaded either way, the
		# Chinese plate being built and hidden in English.
		if Locale.language() == Locale.CHINESE:
			font_hei = StreetPlate.load_font_hei("hud")
		font_flash = StreetPlate.load_font_flash("hud", Locale.language())


## A panel in the housing's colours, placed on its rect and hidden: every fare
## panel starts dark and `HudFares._paint_fares` shows what has something to say.
func housing(node_name: String, root: Control, rect: Rect2) -> ChamferPanel:
	var panel: ChamferPanel = ChamferPanel.housing(style, node_name)
	panel.visible = false
	layout.place(root, panel, rect)
	return panel


## A panel with no housing (`Q163`): placed and hidden like `housing`, drawing
## nothing of its own — its lettering floats on the head-up frame.
func bare(node_name: String, root: Control, rect: Rect2) -> ChamferPanel:
	var panel: ChamferPanel = ChamferPanel.bare(style, node_name)
	panel.visible = false
	layout.place(root, panel, rect)
	return panel


## A meter's LED in the meter's face — its red, its ghost and lean — at a
## digit size in a count of cells: the fare's, the tip's and the total's differ
## only there.
func seven_segment(
	node_name: String, digit_px: float, segment_px: float, cells: int
) -> SevenSegment:
	var led := SevenSegment.new()
	led.name = node_name
	led.cells = cells
	led.digit_px = digit_px
	led.segment_px = segment_px
	led.slant = style.meter_slant
	led.lit = style.meter_lit
	led.unlit = style.meter_unlit
	led.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	return led


## A centred line of HUD text. Four of these differed only in a name, a size and
## a colour.
##
## ⚠️ **Centred, and the plate must not override it.** The plate's lettering
## briefly followed whichever screen edge the panel was pinned to, which
## right-aligned 博覽道東 under EXPO DRIVE EAST — two lines of very different
## width ragged against one side. A sign centres its lines: the panel moves, the
## words do not.
static func new_label(node_name: String, size: int, ink: Color) -> Label:
	var label := Label.new()
	label.name = node_name
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.add_theme_color_override(&"font_color", ink)
	label.add_theme_font_size_override(&"font_size", size)
	return label


## `label` in `face`, or back in the theme's with none.
static func set_face(label: Label, face: Font) -> void:
	if face == null:
		label.remove_theme_font_override(&"font")
	else:
		label.add_theme_font_override(&"font", face)


## Set interface lines — captions and units — in the 黑體 when the HUD is
## Chinese (`Q218`); English keeps the theme's face.
func in_hei(labels: Array[Label]) -> void:
	if language != Locale.CHINESE or font_hei == null:
		return
	for label: Label in labels:
		set_face(label, font_hei)


## A style number for the callout's language: the Kai face sets larger than
## the Latin at every line.
func sized(zh: int, en: int) -> int:
	return Locale.pick(zh, en, language)


## Numerals with the housing's dark round them, for a readout with no panel.
func outlined(label: Label) -> Label:
	label.add_theme_constant_override(&"outline_size", style.timer_outline_px)
	label.add_theme_color_override(&"font_outline_color", style.plate_field)
	return label


## A centred row of controls, `gap` px apart, inside `parent`.
static func new_row(parent: Control, node_name: String, gap: int) -> HBoxContainer:
	var row := HBoxContainer.new()
	row.name = node_name
	row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_theme_constant_override(&"separation", gap)
	parent.add_child(row)
	return row


## A panel's stack of lines, centred in it.
static func new_lines(panel: Control, separation: int) -> VBoxContainer:
	var box := VBoxContainer.new()
	box.name = "Lines"
	box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	box.set_anchors_preset(Control.PRESET_FULL_RECT)
	box.add_theme_constant_override(&"separation", separation)
	box.alignment = BoxContainer.ALIGNMENT_CENTER
	panel.add_child(box)
	return box


## A label's text width off its font, as `StreetPlate.fitted_size` measures it:
## a label written this frame can report a stale minimum size.
static func text_px(label: Label) -> float:
	var font: Font = label.get_theme_font(&"font")
	var size: int = label.get_theme_font_size(&"font_size")
	return font.get_string_size(label.text, HORIZONTAL_ALIGNMENT_LEFT, -1.0, size).x
