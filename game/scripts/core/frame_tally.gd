class_name FrameTally
extends Node
## The frame rate of a run in play, for `run_ended` (`Q326`) and for
## `run_frames` as the app leaves the screen (`Q339`): how fast the handsets
## players own draw the game, which no two test phones can say.
##
## A histogram, not a series: a shift at 120 fps is 100,000 frames, and two
## percentiles need only the count in each `BIN_MS` of frame time.
##
## ⚠️ **Frame time is read off the clock, never off `delta`**, which Godot
## smooths (`perf_recorder.gd` holds the same rule for the same reason).
##
## ⚠️ **Pausable, and the gap across a hold is dropped**: the pause, the app in
## the background and a window out of focus are not frames the game drew.
##
## A CONTINUE counts from where it was taken up: the histogram is not saved.

## One bin's width. 0.1 ms tells 60 from 59 fps and 120 from 119.
const BIN_MS: float = 0.1
## Bins up to 100 ms; a slower frame is counted in the last.
const BINS: int = 1000
## Fewer frames than this and the run says nothing: about five seconds at 60.
const MIN_FRAMES: int = 300

var _bins: PackedInt32Array = PackedInt32Array()
var _frames: int = 0
var _last_us: int = -1


func _init() -> void:
	_bins.resize(BINS)
	process_mode = Node.PROCESS_MODE_PAUSABLE


## ⚠️ Here and not in `_init`: the engine turns `_process` on as a node with
## one readies, whatever `_init` set, and a tally in the tree counted the menu
## as a run, its `run_frames` sent with no `run_id` (`Q339`).
func _ready() -> void:
	set_process(false)


## A run begins, or is taken up again: count from nothing.
func begin() -> void:
	_bins.fill(0)
	_frames = 0
	_last_us = -1
	set_process(true)


## The run is over; what was counted stays to be read.
func end() -> void:
	set_process(false)


func _process(_delta: float) -> void:
	var now_us: int = Time.get_ticks_usec()
	if _last_us >= 0:
		add(float(now_us - _last_us) / 1e3)
	_last_us = now_us


func _notification(what: int) -> void:
	if (
		what == NOTIFICATION_UNPAUSED
		or what == NOTIFICATION_APPLICATION_RESUMED
		or what == NOTIFICATION_APPLICATION_FOCUS_IN
	):
		_last_us = -1


## One frame of `frame_ms`.
func add(frame_ms: float) -> void:
	_bins[clampi(int(frame_ms / BIN_MS), 0, BINS - 1)] += 1
	_frames += 1


## The frame rate that `slowest_share` of the frames fell under: 0.5 is the
## median, 0.05 the rate the slowest twentieth ran below. -1 on a run too
## short to say.
func fps_at(slowest_share: float) -> int:
	if _frames < MIN_FRAMES:
		return -1
	var rank: int = maxi(ceili((1.0 - slowest_share) * float(_frames)), 1)
	var seen: int = 0
	for bin: int in BINS:
		seen += _bins[bin]
		if seen >= rank:
			return roundi(1000.0 / ((float(bin) + 0.5) * BIN_MS))
	return 0


## Whether a run is being counted: from `begin` to `end`, the pause included.
func counting() -> bool:
	return is_processing()


## The event's numbers — the two rates and the frames they are read off — or
## nothing on a run too short to say.
func properties() -> Dictionary:
	if _frames < MIN_FRAMES:
		return {}
	return {"fps_p50": fps_at(0.5), "fps_p05": fps_at(0.05), "frames": _frames}
