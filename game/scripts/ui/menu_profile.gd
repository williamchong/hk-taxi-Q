class_name MenuProfile
extends Resource
## What the start menu is made of (`P6-1`): the hero shots round the parked
## taxi, the column's geometry and the type scale.
##
## Colours and the panel shape are NOT here: they are `HudStyle`'s, so the menu
## is drawn in the cab's one housing (`Q139`) and a second theme for a second
## car re-skins both at once.
##
## 🔴 **No `@export` here declares a default**, on `HudStyle`'s convention: a
## default is a second copy of the tuning table, and a second copy drifts.
## `verify_menu.gd` refuses a zero it would draw with.

## Path to the shipped table, so `start_menu.gd`, `menu_orbit.gd` and
## `verify_menu.gd` cannot load two different files.
const PATH: String = "res://tuning/menu.tres"

@export_group("Hero shots")
## Where the camera stands round the parked car on each page (`MenuOrbit`):
## HOME circles it, PLAY looks at it ready to pull away, OPTIONS stands at its
## tail, the sheets (guide, credits, notices) look down on it from over the
## street, and the shift's REPORT faces it head on.
@export var shot_home: MenuShot
@export var shot_play: MenuShot
@export var shot_options: MenuShot
@export var shot_sheet: MenuShot
@export var shot_report: MenuShot
## How fast the camera closes on a new page's shot, per second — the chase
## rig's filter (`ChaseProfile.yaw_response`).
@export var shot_response: float

@export_group("Layout")
## The column's inset from the safe area's bottom-left corner.
@export var margin_px: Vector2
@export var button_px: Vector2
@export var button_gap_px: int
## An option's line on an OPTIONS page: its name in a column this wide, and
## each choice beside it as wide as its words, never narrower than this.
@export var option_label_px: int
@export var choice_px: int
## The volume slider on OPTIONS: a notch of its travel, 0 to 1, and its
## track's thickness. It is a choice's size, `button_px`.
@export var volume_step: float
@export var volume_track_px: int
## The credits panel, centred, and the padding inside its keyline.
@export var credits_px: Vector2
@export var credits_pad_px: int
## The guide sheet, centred, and each step's drawn picture.
@export var guide_px: Vector2
@export var guide_picture_px: Vector2
## The first drive's setup sheet (`Q322`), centred, a pick's tile — its
## picture over its name — and the strip at the tile's foot the name stands in.
@export var setup_px: Vector2
@export var setup_tile_px: Vector2
@export var setup_tile_foot_px: int
## The 成績表 (`LedgerCard`): the sheet beside a column, a row's height and a
## ruled line's, the two number columns, the gutter between tables and the gap
## between the tables and the books under them.
@export var ledger_px: Vector2
@export var ledger_row_px: int
@export var ledger_rule_px: int
@export var ledger_count_px: int
@export var ledger_money_px: int
@export var ledger_gutter_px: int
@export var ledger_gap_px: int
## The sheet's ranks of type beside the body's (`LedgerCard.Rank`): a column
## head under it, a block's title and the total over it, and the total's row.
@export var ledger_head_size: int
@export var ledger_head_size_zh: int
@export var ledger_title_size: int
@export var ledger_title_size_zh: int
@export var ledger_total_size: int
@export var ledger_total_size_zh: int
@export var ledger_total_row_px: int
## On a touch screen (`Q206`) the 成績表 is one column the thumb scrolls: its
## type, rows and number columns this many times the desk's, and RECORD's sheet
## this wide (REPORT's and PAUSE's take what the page's column leaves).
@export var ledger_stacked_scale: float
@export var ledger_stacked_width_px: int
## The 成績表 saved as a picture (`SheetImage`, `P3-80`): drawn this many times
## over `ledger_px`, so the picture is sharper than the screen it came from.
@export var sheet_image_scale: float

@export_group("Type")
@export var title_size: int
@export var title_size_zh: int
@export var subtitle_size: int
@export var subtitle_size_zh: int
@export var button_size: int
@export var button_size_zh: int
@export var heading_size: int
@export var heading_size_zh: int
## A column page's name (`Q282`): over the choices at `button_size`, as an
## option's label sits under them.
@export var page_heading_size: int
@export var page_heading_size_zh: int
@export var option_label_size: int
@export var option_label_size_zh: int
@export var body_size: int
@export var body_size_zh: int

@export_group("Backdrop")
## The blur behind the menu's text (`Q163`, the user's ask): the screen's mip
## level it reads, and a column's card (`Q282`): how far past its lines it
## runs, and how far in from each edge it fades in.
@export var backdrop_lod: float
@export var card_pad_px: int
@export var card_feather_px: int

@export_group("Pause")
## The most frames a second the pause draws (`Q165`,
## `ControlOptions.hold_frames`); 0 leaves the drive's cap in force.
@export var pause_fps: int
## Game seconds between saves of the run in play (`Q253`, `Main._save_run`),
## besides the pause and every fare's start and end: what a kill with no
## notice can lose.
@export var autosave_s: float
## Game seconds between a run in play's `run_frames` (`Q339`,
## `Main._track_run_frames`), besides the one as the app leaves the screen; 0
## sends that one alone.
@export var frames_report_s: float

@export_group("Boot cover")
## The cover over the menu's first seconds (`ShaderWarmup`): how many frames it
## waits for the city's first settle at most, how many more it lets pass once
## settled, how many frames the warm copies stand, and its fade.
@export var cover_wait_frames: int
@export var cover_settle_frames: int
@export var cover_warm_frames: int
@export var cover_fade_s: float
## Where the warm copies stand in front of the camera, and the size each is
## shrunk to.
@export var warm_distance_m: float
@export var warm_size_m: float


## `px` as the 成績表 draws it: the desk's, or `ledger_stacked_scale` times it
## in the phone's column (`Q206`).
func ledger_scaled(px: int, stacked: bool) -> int:
	return roundi(px * ledger_stacked_scale) if stacked else px
