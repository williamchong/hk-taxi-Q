class_name MenuPause
extends MenuWidgets
## The start menu over a held drive (`Q319`, moved out of `start_menu.gd`):
## PAUSE and the way out asked twice (`Q282`). Built only where
## `StartMenu.pausing` is set.


## The drive held (the user's ask): a column off the corner like HOME's over
## the frozen frame — the way on, how to play, the options a held drive can
## take (`_groups`), and the way out of the run, a
## shift's END SHIFT recording no best, since half a shift is not a total, and
## a free drive's END DRIVE leading to its REPORT.
func _pause() -> Control:
	var column: VBoxContainer = _column("Pause")
	_page_heading(column, _text.say("paused", _language))
	_menu.first[StartMenu.Page.PAUSE] = _button(column, "Resume", "resume", _menu.on_resume)
	_button(column, "Reset", "reset_car", _menu.on_reset)
	_button(column, "Guide", "guide", _menu.show_page.bind(StartMenu.Page.GUIDE))
	_button(column, "Options", "options", _menu.show_page.bind(_menu.options_page()))
	if _menu.pause_tally != null:
		_menu.report_pages._save_button(
			column, _menu.report_pages._beside(column, _menu.pause_tally)
		)
	column.add_child(_gap("Gap", _profile.button_gap_px))
	_button(column, "End", _end_key(), _menu.show_page.bind(StartMenu.Page.END))
	return column


## The way out asked twice: every column grows from the one corner, so BACK on
## a page under PAUSE stands where END stands on PAUSE, and BACK tapped down
## from an OPTIONS page ended the run. Here BACK, focused, holds that spot.
func _end() -> Control:
	var column: VBoxContainer = _column("EndConfirm")
	# The heading names what is asked, in the dial's amber over the choice: no
	# question mark, which neither brush subset draws.
	_page_heading(column, _text.say(_end_key(), _language))
	_button(column, "End", _end_key(), _menu.on_end)
	column.add_child(_gap("Gap", _profile.button_gap_px))
	_menu.first[StartMenu.Page.END] = _button(
		column, "Back", "back", _menu.show_page.bind(StartMenu.Page.PAUSE)
	)
	return column


func _end_key() -> String:
	return "end_shift" if _menu.pausing_shift else "end_drive"
