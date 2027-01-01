extends "res://tools/verify_menu_sheet.gd"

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

const MenuShotScript = preload("res://scripts/camera/menu_shot.gd")
const GuideCardScript = preload("res://scripts/ui/guide_card.gd")
const EngineNoticesScript = preload("res://scripts/ui/engine_notices.gd")
const FareScript = preload("res://scripts/fares/fare.gd")
const LoadingCoverScript = preload("res://scripts/ui/loading_cover.gd")
const ShaderWarmupScript = preload("res://scripts/ui/shader_warmup.gd")
const FareTariffScript = preload("res://scripts/fares/fare_tariff.gd")
const HudStyleScript = preload("res://scripts/ui/hud_style.gd")
## The file the saved-run round trip writes, never the player's run: every
## HOME this tool builds reads it, so none shows a run this machine drove.
const RUN_PATH: String = "user://verify_menu_run.cfg"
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
		"OpenStreetMap contributors",
		"Open Database License",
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
		"OpenStreetMap contributors",
		"Open Database License",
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
	"setup_tile_foot_px",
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
	"margin_px",
	"button_px",
	"credits_px",
	"guide_px",
	"guide_picture_px",
	"setup_px",
	"setup_tile_px",
	"ledger_px"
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
	_expect(RecordScript.best_shift_hkd() == 0.0, "records", "no best with nothing saved")
	_expect(RecordScript.record_shift(120.5), "records", "a first shift is a record")
	_expect(not RecordScript.record_shift(120.5), "records", "a tie is not a record")
	_expect(not RecordScript.record_shift(80.0), "records", "a lower total is not a record")
	SettingsScript.use_file(SETTINGS_PATH)
	_expect(
		RecordScript.best_shift_hkd() == 120.5 and SettingsScript.language() == "zh",
		"records",
		"the best reads HK$120.5 after a restart, beside the options"
	)
	_expect(RecordScript.record_shift(200.0), "records", "a higher total is a record")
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
	RecordScript.record_shift(99.0)
	var old: SessionTallyScript = RecordScript.lifetime()
	_expect(
		old.is_empty() and is_zero_approx(old.total_hkd()),
		"record",
		"an older file reads as empty books"
	)

	var run: SessionTallyScript = SessionTallyScript.new()
	RecordScript.bank_tally(run, false)
	var disk := ConfigFile.new()
	disk.load(SETTINGS_PATH)
	_expect(
		not disk.has_section_key(RecordScript.RECORDS, "drift_count"),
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
	RecordScript.bank_tally(run, false)
	RecordScript.bank_tally(run, false)
	SettingsScript.use_file(SETTINGS_PATH)
	var saved: SessionTallyScript = RecordScript.lifetime()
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
	RecordScript.bank_tally(run, true)
	SettingsScript.use_file(SETTINGS_PATH)
	saved = RecordScript.lifetime()
	_expect(
		saved.counts[FareScript.Skill.DRIFT] == 5 and is_equal_approx(saved.meter_hkd, 70.0),
		"record",
		"a later save adds only what is new"
	)
	_expect(is_equal_approx(saved.longest_slide_s, 2.0), "record", "a shorter slide keeps the best")
	_expect(RecordScript.shifts_finished() == 1, "record", "交更 counts a shift")

	# A second run on the same books adds, and a tighter pass is the new best.
	var next: SessionTallyScript = SessionTallyScript.new()
	next.counts[FareScript.Skill.DRIFT] = 2
	next.closest_pass_m = 0.2
	next.combo_best[FareScript.Skill.SPEED] = 4
	next.combo_best[FareScript.Skill.DRIFT] = 6
	next.combo_best_total = 7
	RecordScript.bank_tally(next, false)
	saved = RecordScript.lifetime()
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
			and RecordScript.shifts_finished() == 1
		),
		"record",
		"a new run adds to the lifetime, its pass the tighter, and END SHIFT is no shift"
	)
	_expect(
		is_equal_approx(RecordScript.best_shift_hkd(), 99.0), "record", "the shift's best is kept"
	)
	disk = ConfigFile.new()
	disk.load(SETTINGS_PATH)
	_expect(
		disk.get_value(RecordScript.RECORDS, "drift_count", -1) == 7,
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
		button != null and menu.first.get(StartMenuScript.Page.HOME) == button,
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
