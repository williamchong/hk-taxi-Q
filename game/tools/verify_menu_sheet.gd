## `verify_menu.gd`'s checks of the report sheet and how the menu fits the
## glass. Moved here whole so each file can be read in one piece (`Q319`). Not
## a tool: `verify_menu.gd` extends this and is what runs.
extends "res://tools/verify_menu_options.gd"

const HandsetScript = preload("res://scripts/core/handset.gd")
const MenuProfileScript = preload("res://scripts/ui/menu_profile.gd")
const MenuTextScript = preload("res://scripts/ui/menu_text.gd")
const SessionTallyScript = preload("res://scripts/fares/session_tally.gd")
const ExamSheetScript = preload("res://scripts/fares/exam_sheet.gd")
const StreetPlateScript = preload("res://scripts/ui/street_plate.gd")
const SheetImageScript = preload("res://scripts/ui/sheet_image.gd")
const HudLayoutScript = preload("res://scripts/ui/hud_layout.gd")
const RunSaveScript = preload("res://scripts/core/run_save.gd")
const GeneratedRegionsScript = preload("res://scripts/city/generated_regions.gd")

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
	"gyro_steer",
	"gyro_look",
	"gyro_steer_sense",
	"gyro_look_sense",
	"sense_low",
	"sense_normal",
	"sense_high",
	"setup",
	"setup_steer",
	"setup_spin",
	"setup_slide",
	"setup_tilt",
	"setup_note",
	"setup_done",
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
	var ledger: Control = report.root.get_node_or_null("Ledger")
	var card: Node = report.root.get_node_or_null(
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
	report.show_page(StartMenuScript.Page.RECORD)
	await process_frame
	await process_frame
	var record: Control = report._pages[StartMenuScript.Page.RECORD]
	var record_column: Control = record.get_node(StartMenuScript.SHEET_COLUMN)
	var foot: Control = record_column.get_node("Foot")
	_expect(
		report.root.get_global_rect().grow(1.0).encloses(foot.get_global_rect()),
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
	var ledger: Node = report.root.get_node_or_null("Ledger")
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
	report.show_page(StartMenuScript.Page.HOME)
	await process_frame
	_expect(not (ledger as CanvasItem).visible, "sheet", "the ledger leaves with its page")
	report.show_page(StartMenuScript.Page.REPORT)
	await process_frame
	_expect((ledger as CanvasItem).visible, "sheet", "and comes back with it")
	report.queue_free()

	var fresh := StartMenuScript.new()
	fresh.report = StartMenuScript.Report.new()
	root.add_child(fresh)
	await process_frame
	var empty: Node = fresh.root.get_node("Ledger/Pad/Column/Card")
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
	fresh.show_page(StartMenuScript.Page.RECORD)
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
			(over.root.get_node_or_null("Ledger") != null) == pausing_free,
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
	var language: String = menu.language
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
			menu.root.offset_top = viewport_height - canvas_height
			menu.root.offset_bottom = -home_bar
			await process_frame
			_expect(
				is_equal_approx(menu.root.size.y, canvas_height - home_bar),
				"glass",
				"the safe root is the phone's, less its home bar (read %.0f)" % menu.root.size.y
			)
			var floor_px: float = menu._profile.margin_px.y / 2.0
			var checked: Array[int] = []
			for page: int in menu._pages:
				var column := menu._pages[page] as VBoxContainer
				if column == null or column.get_parent() != menu.root:
					continue
				checked.append(page)
				menu.show_page(page as StartMenuScript.Page)
				# The second: `_fit_height`'s new separation re-sorts deferred.
				await process_frame
				await process_frame
				var top: float = (
					column.get_global_rect().position.y - menu.root.get_global_rect().position.y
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
