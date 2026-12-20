class_name StartMenu
extends CanvasLayer
## The start menu (`P6-1`, the user's ask): the two modes, options, credits,
## drawn over the taxi standing on the start line with the camera placed by the page (`Q164`).
##
## **Two ways to play** (`Q162`): 特更 / THE SHIFT, morning to night with the
## total weighed against the best at 交更, and 兜風 / FREE MODE, the drive with
## no end — one PLAY on HOME, the two behind it on PLAY (the user's call); the
## shift's best is RECORD's and REPORT's, not HOME's (`Q283`). FREE MODE asks
## its hour on its own page before it starts: DAY TO NIGHT, ALWAYS DAY or ALWAYS
## NIGHT, and the pause over a free drive offers the same three under DISPLAY.
## Never HOME's OPTIONS: the hour is a drive's, not the game's. `Main` opens a
## fresh one on the REPORT page when a shift ends; its AGAIN is a `started`
## like the first.
##
## **And over a paused drive** (the user's ask): `Main` opens a fresh one with
## `pausing` set on the PAUSE page, over a tree it has paused, so this one
## alone runs — RESUME, HOW TO PLAY, OPTIONS, and the way out of the run,
## asked again on its own page (`Q282`). Its
## OPTIONS are the ones a held drive can take (`Q223`): the sound, the
## steering thumb's response, the camera, a phone's frame cap, a free drive's hour. Never the language nor the
## thumbs' sides: each is a new HUD (`Main._renew_hud`), and a HUD readied
## mid-fare would never hear the fare's signals already sent.
##
## **OPTIONS is a list of groups, a page each** (`Q223`, the user's pick):
## SOUND, CONTROLS, DISPLAY, LANGUAGE, PRIVACY. A group with nothing in it for this
## device and this menu is not listed (`_groups`), and a list of one is
## skipped for its page. A group's page is one line an option (`Q282`).
##
## Under `GUI` beside the HUD, and it never reaches into the level: `Main` parks
## the level while this is up and resumes it on `started`, the same way it hands
## the HUD its car. Everything drawn is the HUD's head-up glass — `HudStyle`'s
## colours, frame and bare lettering (`Q163`, one display) — and every number is
## `MenuProfile`'s. Every string is `MenuText`'s, in the one language `Locale`
## names, and the credits it shows are the attribution hard rule 6 and
## `LICENSING.md` require; `verify_menu.gd` holds their wording.
##
## ⚠️ **`--menu=off` boots straight into the drive**, and `drive.sh` passes it
## unless a run names the flag, so every scripted drive is what it was.
## `--menu-page=<home|play|free|guide|options|credits|notices|report|record|pause|sound|controls|display|language|privacy|setup>`
## opens on that page, so a frame of any sheet is one `drive.sh` run and never a click; the
## report so opened is an empty shift's, and the pause `Main`'s over the car on
## the start line. `--menu-sample=on` fills the 成績表 on any of them for a frame,
## and a run naming either flag saves nothing to the record (`Main`).
##
## ⚠️ **The first Controls in this project that take a click.** `InputRouter`
## never marks an event handled, so the buttons see the pointer and the touch;
## while the menu is up the car is parked, so the thumbs the router still reads
## move nothing. `ui_cancel` is read here — a UI action, not a gameplay one —
## for the way back from a page.
##
## **This script is the node and the way round it** (`Q319`): which page is
## up, the way back, the focus, what a choice hands `Main`. The pages are built
## by the scripts `_ready` makes, each a `MenuWidgets` handed this menu and
## building under `_root`: `MenuHome` (HOME, PLAY, FREE), `MenuOptions`
## (OPTIONS and its groups), `MenuSheets` (GUIDE, CREDITS, NOTICES),
## `MenuReport` (REPORT, RECORD, the 成績表), `MenuPause` (PAUSE, END) and
## `MenuSetup` (SETUP, the first PLAY's three picks, `Q322`).

## The player picked a mode. `Main` starts the level in it and frees this.
signal started(mode: DayClock.Mode)
## The player picked CONTINUE (`Q253`): `Main` puts `run`, the save HOME
## read, back.
signal continued(run: RunSave)
## Free mode's hour picked on its pause; `DayClock.free_time()` already answers
## it, and `Main` tells the running clock.
signal free_time_changed
## The player picked a language; `Locale.language()` already answers it.
signal language_changed(code: String)
## The player picked the steering thumb's response; `ControlOptions.steering()`
## already answers it, and `Main` tells the router.
signal steering_changed
## The player swapped the thumbs' sides: new touch zones and a new HUD, `Main`'s.
signal side_changed
## The player picked the drive's camera; `ControlOptions.camera()` already
## answers it, and `Main` tells the rig.
signal camera_changed
## A page opened; `Main` hands `shot` to the camera round the parked car.
signal page_shown(shot: MenuShot)
## The pause's RESUME: `Main` unpauses the drive where it stood and frees this.
signal resumed
## The pause's RESET CAR (`Q229`): `Main` unpauses and has the level put the
## car back onto the nearest road, the run and its fare going on.
signal reset
## The pause's way out: `Main` parks the level and opens a fresh menu, on a
## free drive's REPORT or on HOME.
signal ended

## Chooses whether the menu is shown at all. `off` for every scripted run.
const MENU_ARG: String = "--menu="
## The page the menu opens on; absent or unknown, the home page.
const PAGE_ARG: String = "--menu-page="
## `on` fills the 成績表 with `SessionTally.sample`, for a frame.
const SAMPLE_ARG: String = "--menu-sample="
## Over the HUD (10), under the dev overlay (127).
const LAYER: int = 20
## The blur behind the menu's text (`Q163`).
const BACKDROP: Shader = preload("res://assets/shaders/backdrop_blur.gdshader")
## Where `MenuWidgets._sheet` puts a sheet's column, for the page that fills it.
const SHEET_COLUMN: NodePath = ^"Centre/Pad/Column"
## The scroll a stacked 成績表 stands in (`Q206`), under its sheet's column.
const SCROLL: String = "Scroll"
## The margin between the scroll and the card, clear of the scroll's bar.
const GUTTER: String = "Gutter"

## `PAGE_ARG` names one of these, lower-cased; `driver.gd` validates the same
## list by hand, since a `--script` tool cannot preload a `class_name` script.
enum Page {
	HOME,
	PLAY,
	OPTIONS,
	CREDITS,
	GUIDE,
	NOTICES,
	REPORT,
	PAUSE,
	RECORD,
	SOUND,
	CONTROLS,
	DISPLAY,
	LANGUAGE,
	PRIVACY,
	FREE,
	END,
	SETUP
}

## OPTIONS' groups in the order listed, each with the key of its name.
const GROUPS: Dictionary[Page, String] = {
	Page.SOUND: "sound",
	Page.CONTROLS: "controls",
	Page.DISPLAY: "display",
	Page.LANGUAGE: "language",
	Page.PRIVACY: "privacy",
}


## What a run banked, for the REPORT page (`Q162`). Filled by `Main`: at a
## shift's 交更, or when a free drive ends from its PAUSE (the user's ask), which
## reads the time driven where a shift reads its best.
class Report:
	extends RefCounted
	## The run reported, and the one AGAIN starts.
	var mode: DayClock.Mode = DayClock.Mode.SHIFT
	var total_hkd: float = 0.0
	var deliveries: int = 0
	var bails: int = 0
	## The best after this shift, this one included.
	var best_hkd: float = 0.0
	var new_best: bool = false
	## The run's books, for the 成績表 beside the total; its `driven_s` is a
	## free drive's length.
	var tally: SessionTally = SessionTally.new()


## The shift to report, set before this enters the tree; null opens on HOME.
var report: Report = null
## The free drive's books, for the 成績表 on its PAUSE (`Q169`); null on a shift's
## PAUSE, which has only the way on and the way out.
var pause_tally: SessionTally = null
## Whether this is the pause over a running drive, set before this enters the
## tree; it opens on PAUSE and its ways back lead there, not HOME.
var pausing: bool = false
## Whether the paused run is a shift: its way out is END SHIFT, a free drive's
## END DRIVE, which `Main` follows with the drive's REPORT.
var pausing_shift: bool = false
## Whether the 成績表 stacks into one scrolling column (`Q206`): on a touch
## screen, or set before this enters the tree, as `verify_menu` does.
var stacked: bool = false
## Whether this is a phone, which alone is offered a frame cap: read from the
## device, or set before this enters the tree, as `verify_menu` does.
var phone: bool = false

var _profile: MenuProfile = null
var _style: HudStyle = null
var _text: MenuText = null
var _language: String = Locale.DEFAULT
## The 黑體 the menu's running text and tables are set in, the brush for the
## headings and the choices, and its heavier cut for the game's name (`Q218`).
var _font_hei: Font = null
var _font_brush: Font = null
var _font_title: Font = null
## The same two lines in the English menu: a Latin brush (`Q218`).
var _font_brush_en: Font = null
var _font_title_en: Font = null
var _root: Control = null
var _page: Page = Page.HOME
var _pages: Dictionary[int, Control] = {}
## Where the focus lands when a page opens, so a pad or the keys can drive it.
var _first: Dictionary[int, Button] = {}
## OPTIONS' groups on this device, in this menu (`_groups`), read at build.
var _shown_groups: Array[Page] = []
## Opens a web address in the system's browser; `verify_menu` swaps it to see
## what a tap opens without a browser.
var _open_url: Callable = OS.shell_open
## The run HOME offers to CONTINUE, read as HOME was built; null for none.
var _saved: RunSave = null
## The notices' label, filled on the first visit: the text is the engine's and
## costs a build, so neither boot nor a language change pays for a page the
## player may never open.
var _notices_label: RichTextLabel = null
## Whether the last press was a finger (`Q281`): then nothing takes the focus but the
## choice it taps, so the lit choice is the one touched, never a page's first
## or one a finger last left the pointer over. A key or a pad's button wakes
## the focus on the page's first choice; a mouse's own hover lights as ever.
var _touching: bool = false
## The scripts that build the pages (`Q319`), made once the tables load and
## held here: a connection to one's method keeps no reference to it.
var _home_pages: MenuHome = null
var _option_pages: MenuOptions = null
var _sheet_pages: MenuSheets = null
var _report_pages: MenuReport = null
var _pause_pages: MenuPause = null
var _setup_pages: MenuSetup = null


## `--menu=off` turns it off; anything else, including nothing, leaves it on.
func wanted() -> bool:
	return not Cmdline.off(MENU_ARG)


func _ready() -> void:
	layer = LAYER
	# Freed rather than parked, like the HUD; nothing holds a reference to this
	# but `Main`'s export, which checks it is alive.
	if not wanted() or not _load():
		set_process_unhandled_input(false)
		queue_free()
		return
	_language = Locale.language()
	_touching = HudLayout.is_touch()
	_home_pages = MenuHome.new(self)
	_option_pages = MenuOptions.new(self)
	_sheet_pages = MenuSheets.new(self)
	_report_pages = MenuReport.new(self)
	_pause_pages = MenuPause.new(self)
	_setup_pages = MenuSetup.new(self)
	var wanted_page: String = Cmdline.value(PAGE_ARG).to_upper()
	if Page.has(wanted_page):
		_page = Page[wanted_page] as Page
	if pausing:
		# The one thing that runs over the paused tree.
		process_mode = Node.PROCESS_MODE_ALWAYS
		_page = Page.PAUSE
	elif _page == Page.PAUSE:
		# The flag's pause is `Main`'s to open, over a drive; this boot menu is
		# freed before it shows.
		_page = Page.HOME
	if report != null:
		_page = Page.REPORT
	elif _page == Page.REPORT:
		report = Report.new()
		# `--mode=free` shoots a free drive's report; anything else a shift's.
		if Cmdline.value(DayClock.MODE_ARG).to_lower() == "free":
			report.mode = DayClock.Mode.FREE
		report.best_hkd = Settings.best_shift_hkd()
		var shown: SessionTally = _shown_tally(report.tally)
		report.tally = shown
		report.total_hkd = shown.total_hkd()
		report.deliveries = shown.deliveries
		report.bails = shown.bails
	_build()


## The tables, or false having said why.
func _load() -> bool:
	_profile = load(MenuProfile.PATH) as MenuProfile
	_style = load(HudStyle.PATH) as HudStyle
	_text = MenuText.load_text()
	if _profile == null or _style == null or not _text.loaded:
		push_warning(
			(
				"menu: %s, %s or %s did not load; no menu this run"
				% [MenuProfile.PATH, HudStyle.PATH, MenuText.PATH]
			)
		)
		return false
	return true


func _build() -> void:
	stacked = stacked or HudLayout.is_touch()
	phone = phone or ControlOptions.caps_frames()
	_root = HudLayout.safe_root(self)
	_load_faces()
	_pages.clear()
	_first.clear()
	_shown_groups = _groups()
	_pages[Page.GUIDE] = _sheet_pages._guide()
	_pages[Page.OPTIONS] = _option_pages._options()
	for group: Page in _shown_groups:
		_pages[group] = _option_pages._group(group)
	if pausing:
		# The pages a pause reaches, and no more: built on the tap's frame, with
		# the language and the thumbs' sides left out by construction.
		_pages[Page.PAUSE] = _pause_pages._pause()
		_pages[Page.END] = _pause_pages._end()
	else:
		_pages[Page.HOME] = _home_pages._home()
		_pages[Page.PLAY] = _home_pages._play()
		_pages[Page.FREE] = _home_pages._free()
		_pages[Page.CREDITS] = _sheet_pages._credits()
		_pages[Page.NOTICES] = _sheet_pages._notices()
		_pages[Page.REPORT] = _report_pages._report()
		_pages[Page.RECORD] = _report_pages._record()
		_pages[Page.SETUP] = _setup_pages._setup()
	# The HUD's glass (`Q163`): the drive's brackets, so the menu and the drive
	# are one display. Last, over the pages' backdrops, and unshaded — the
	# backdrops shade the text.
	_root.add_child(HeadUpFrame.styled(_style, false))
	# A page this menu did not build — a group this device has nothing for,
	# named by the flag — is the page the menu starts from.
	if not _pages.has(_page):
		_page = _home_page()
	_show(_page)


## The faces the page's language draws with, loaded the first time it is built
## in that language: an English menu never reads the Chinese files, nor a
## Chinese one the Latin brush.
func _load_faces() -> void:
	if _language != Locale.CHINESE:
		if _font_brush_en == null:
			_font_brush_en = StreetPlate.load_font_brush_en("menu")
			_font_title_en = StreetPlate.load_font_brush_en("menu", true)
	elif _font_hei == null:
		_font_hei = StreetPlate.load_font_hei("menu")
		_font_brush = StreetPlate.load_font_brush("menu")
		_font_title = StreetPlate.load_font_brush("menu", true)


## Rebuild in the other language, on the same page: every label is set from
## the table at build, so a rebuild is the one switch and nothing is missed.
func _relabel() -> void:
	_root.free()
	_build()


func _show(page: Page) -> void:
	var moved: bool = page != _page
	_page = page
	for key: int in _pages:
		_pages[key].visible = key == page
	if moved:
		page_shown.emit(shot())
	if page == Page.NOTICES and _notices_label.text.is_empty():
		_notices_label.text = EngineNotices.compose()
	if _first.has(page) and not _touching:
		# Deferred: the page has just been shown and focus needs a laid-out
		# control.
		_first[page].grab_focus.call_deferred()


## The camera's place round the parked car for the page up now.
func shot() -> MenuShot:
	match _page:
		Page.PLAY, Page.FREE:
			return _profile.shot_play
		Page.OPTIONS, Page.SOUND, Page.CONTROLS, Page.DISPLAY, Page.LANGUAGE, Page.PRIVACY:
			return _profile.shot_options
		Page.CREDITS, Page.GUIDE, Page.NOTICES, Page.RECORD, Page.SETUP:
			return _profile.shot_sheet
		Page.REPORT:
			return _profile.shot_report
	return _profile.shot_home


func _input(event: InputEvent) -> void:
	if event is InputEventScreenTouch or event is InputEventScreenDrag:
		_touching = true
	elif event is InputEventMouse:
		# A touch reaches the buttons as an emulated mouse too.
		_touching = event.device == InputEvent.DEVICE_ID_EMULATION
	elif (
		_touching
		and (event is InputEventKey or event is InputEventJoypadButton)
		and event.is_pressed()
		and not event.is_echo()
	):
		_touching = false
		if not _first.has(_page) or get_viewport().gui_get_focus_owner() != null:
			return
		_first[_page].grab_focus()
		# The press that wakes the focus shows where it is and does no more;
		# `ui_cancel` passes, for `_unhandled_input`'s way back.
		if _first[_page].has_focus() and not event.is_action_pressed(&"ui_cancel"):
			get_viewport().set_input_as_handled()


## The pointer over `control` lights it, unless it is a finger's.
func _hover(control: Control) -> void:
	if not _touching:
		control.grab_focus()


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed(&"ui_cancel") and go_back():
		get_viewport().set_input_as_handled()


## One step back, as the cancel key and Android's back take it: false on a
## page with none behind it, HOME or a REPORT, where Android's back leaves the
## app (`Main`).
func go_back() -> bool:
	if _page == Page.PAUSE:
		# The key that paused the drive resumes it.
		_on_resume()
		return true
	if _page in [Page.HOME, Page.REPORT]:
		return false
	_show(_back_of(_page))
	return true


## Where a way back lands: HOME, or PAUSE over a paused drive.
func _home_page() -> Page:
	return Page.PAUSE if pausing else Page.HOME


## One step back from `page`: the notices hang off the credits and a group off
## OPTIONS' list, where there is a list.
func _back_of(page: Page) -> Page:
	if page == Page.NOTICES:
		return Page.CREDITS
	if page == Page.FREE:
		return Page.PLAY
	if page in _shown_groups and _shown_groups.size() > 1:
		return Page.OPTIONS
	return _home_page()


## OPTIONS' groups for this device and this menu, in `GROUPS`' order.
func _groups() -> Array[Page]:
	var groups: Array[Page] = [Page.SOUND]
	# The thumbs' own: nothing in it for a keyboard or a pad.
	if stacked:
		groups.append(Page.CONTROLS)
	# Every menu's: the camera is on it (`Q274`), beside a
	# phone's frame cap and a free drive's pause's hour.
	groups.append(Page.DISPLAY)
	# The language and the usage events (`Q256`) are the boot menu's alone.
	if not pausing:
		groups.append(Page.LANGUAGE)
		groups.append(Page.PRIVACY)
	return groups


## Whether this is the pause over a free drive, whose hour can change.
func _pausing_free() -> bool:
	return pausing and not pausing_shift


## Where the OPTIONS choice leads: the list, or the one group there is.
func _options_page() -> Page:
	return Page.OPTIONS if _shown_groups.size() > 1 else _shown_groups[0]


## Free mode's hours in `Settings.FREE_TIMES`' order.
static func _free_times() -> Array[DayClock.FreeTime]:
	var times: Array[DayClock.FreeTime] = []
	for code: String in Settings.FREE_TIMES:
		times.append(DayClock.free_time_of(code))
	return times


func _open_link(url: String) -> void:
	_open_url.call(url)


## `time` saved as free mode's hour; a `--day-cycle=` flag beats it this run.
func _save_time(time: DayClock.FreeTime) -> void:
	Settings.set_free_time(DayClock.free_time_code(time))
	if not Cmdline.value(DayClock.CYCLE_ARG).is_empty():
		push_warning("menu: --day-cycle= pins the hour this run; the choice is saved for the next")


## The press: the sheet drawn and saved, and the button saying which. The
## focus goes back where it was: disabling the button dropped it.
func _save_sheet(sheet: Control, button: Button) -> void:
	var focused: bool = button.has_focus()
	button.disabled = true
	var image: Image = await SheetImage.shoot(self, sheet, _profile, _style)
	# The two frames it waited are enough for AGAIN or RESUME to take the menu.
	if not is_instance_valid(button):
		return
	var saved: bool = not SheetImage.save(image).is_empty()
	button.text = _text.say("sheet_saved" if saved else "sheet_save_failed", _language)
	button.disabled = false
	if focused:
		button.grab_focus()


## `seconds` on a stopwatch, to the second begun: "4:05" under the hour,
## "1:02:09" over it.
static func duration_text(seconds: float) -> String:
	var whole: int = floori(maxf(seconds, 0.0))
	var hours: int = floori(whole / 3600.0)
	var minutes: int = floori(whole / 60.0) % 60
	if hours > 0:
		return "%d:%02d:%02d" % [hours, minutes, whole % 60]
	return "%d:%02d" % [minutes, whole % 60]


## What a 成績表 shows: `tally`, or a filled sheet under `SAMPLE_ARG`.
func _shown_tally(tally: SessionTally) -> SessionTally:
	return SessionTally.sample() if Cmdline.value(SAMPLE_ARG) == "on" else tally


## HOME's PLAY: the two modes, by way of the setup page until its DONE has
## been pressed once (`Q322`). Read at the press, so the same button leads
## straight to PLAY from then on.
func _on_play() -> void:
	_show(Page.PLAY if Settings.setup_seen() else Page.SETUP)


## The setup page's DONE: never shown again, the picks counted — each is saved
## already, by the pick — and on to the modes.
func _on_setup_done() -> void:
	Settings.set_setup_seen(true)
	var picks: Dictionary = {
		"wheel": ControlOptions.wheel(),
		"gyro_steer": ControlOptions.gyro_steer(),
		"steer_on_right": ControlOptions.steer_on_right(),
		"camera": ControlOptions.camera(),
		"touch": stacked,
	}
	Analytics.track("setup_done", picks)
	_show(Page.PLAY)


func _on_start(mode: DayClock.Mode) -> void:
	_leave()
	started.emit(mode)


## A free drive begun at `time`, saved so the next one offers it first.
func _on_free(time: DayClock.FreeTime) -> void:
	_save_time(time)
	_on_start(DayClock.Mode.FREE)


func _on_continue() -> void:
	_leave()
	continued.emit(_saved)


func _on_resume() -> void:
	_leave()
	resumed.emit()


func _on_reset() -> void:
	_leave()
	reset.emit()


func _on_end() -> void:
	_leave()
	ended.emit()


## What a pick of `MenuOptions`' tells `Main`, emitted here: a signal is its
## own script's to emit, and one no line of this script emits fails the build.
func _tell_steering() -> void:
	steering_changed.emit()


func _tell_side() -> void:
	side_changed.emit()


func _tell_camera() -> void:
	camera_changed.emit()


func _tell_free_time() -> void:
	free_time_changed.emit()


func _tell_language(code: String) -> void:
	language_changed.emit(code)


## Off the screen, deaf and freed, before the signal that hands the run back.
func _leave() -> void:
	# Released first: a `ui_accept` still held would land on whatever took the
	# focus next, and Space is also the handbrake.
	get_viewport().gui_release_focus()
	set_process_input(false)
	set_process_unhandled_input(false)
	visible = false
	queue_free()


## A sheet's padding, `px` on every side: the panels', and `SheetImage`'s.
static func padded(px: int) -> MarginContainer:
	var pad := MarginContainer.new()
	pad.name = "Pad"
	for side: StringName in [&"margin_left", &"margin_top", &"margin_right", &"margin_bottom"]:
		pad.add_theme_constant_override(side, px)
	return pad
