## The base every counting verify tool extends: the failure counter, the two
## assertion shapes, the list ending, the finish line and the watchdog, written
## once.
##
## Eight tools carried `_expect` / `_fail` / the end-of-run block by hand, four
## of them byte-identical and the rest drifted in their spacing, their summary
## channel and their "ok" line; only one had the watchdog. A tool extends this
## BY PATH — `extends "res://tools/verify_tool.gd"` — because a `--script` tool
## cannot resolve a `class_name` global on a fresh clone (`ARCHITECTURE.md`),
## and the chain still reaches `SceneTree`, which is what `--script` needs.
##
## 🔴 **A tool that aborts before `quit()` never exits.** `verify_hud.gd`
## records that a `preload`ed script failing to compile aborts the calling
## function on the spot; a `SceneTree` tool that aborts before its `quit()`
## then wedges `check.sh` and CI rather than failing them. It happened on
## `verify_input`'s first run, from an autoload identifier that does not exist
## under `--script`, and a guard inside the run cannot help because the abort is
## at the guard itself. `_start_watchdog` is a separate coroutine, so an abort
## inside the run cannot take it down too. The tools that run as a deferred
## coroutine arm it in `_init`; a tool whose whole run is `_init` needs none,
## since an abort there exits the process.
##
## ⚠️ `check.sh` parses none of these lines; it reads the exit code and greps
## stderr for a parse or compile error. The wording here is for a reader.
extends SceneTree

var _failed: int = 0
## Set by `_finish`, read by the watchdog.
var _finished: bool = false


## An assertion by area: printed as it passes, counted as it fails.
func _expect(condition: bool, area: String, what: String) -> void:
	if condition:
		print("  %s: %s" % [area, what])
		return
	_fail(area, what)


func _fail(area: String, what: String) -> void:
	_failed += 1
	printerr("  FAIL %s: %s" % [area, what])


## A failure with no area: the shape the mesh, vehicle and beam tools use,
## whose checks print their own "ok" lines as they go.
func _problem(message: String) -> void:
	_failed += 1
	printerr("  FAIL  %s" % message)


## The end of the run: the count on stderr and exit 1, or the tool's name and
## exit 0. `label` is the tool's name, so the line says which tool spoke.
func _finish(label: String) -> void:
	_finished = true
	if _failed > 0:
		printerr("  FAIL  %s: %d check(s) failed" % [label, _failed])
		quit(1)
		return
	print("  ok    %s" % label)
	quit(0)


## The end of a run that collected its failures as a list: each one counted
## and printed, then `_finish`. The shape the tools that check a document or a
## mesh use, whose checks return what they found.
func _report(problems: PackedStringArray, label: String) -> void:
	for problem: String in problems:
		_problem(problem)
	_finish(label)


## Fail the run if `_finish` is not reached within `seconds`. Armed from
## `_init` by a tool whose run is a deferred coroutine.
func _start_watchdog(label: String, seconds: float) -> void:
	await create_timer(seconds).timeout
	if _finished:
		return
	push_error(
		(
			"%s: gave up after %.0f s without finishing — a depended script almost certainly failed to compile, which aborts the run mid-function"
			% [label, seconds]
		)
	)
	quit(1)


## `control`'s centre in the window's pixels, where a tap lands.
func _centre(control: Control) -> Vector2:
	return (
		root.get_final_transform()
		* (control.get_global_transform_with_canvas() * (control.size / 2.0))
	)


## A left click pressed and released on `control`'s centre.
func _tap(control: Control) -> void:
	await _tap_at(_centre(control))


## A left click pressed and released at `at`, through the root's GUI as a
## player's would come, a frame each.
func _tap_at(at: Vector2) -> void:
	for pressed: bool in [true, false]:
		var click := InputEventMouseButton.new()
		click.button_index = MOUSE_BUTTON_LEFT
		click.pressed = pressed
		click.position = at
		click.global_position = at
		root.push_input(click)
		await process_frame
	await process_frame


## A finger down and up at `at`, as a touch screen sends it: the touch itself,
## and the mouse the engine emulates from it — the pointer moved there and the
## left button, each from `DEVICE_ID_EMULATION`. Pushed whole because the
## emulation is `Input`'s, which `push_input` does not pass through.
func _touch_at(at: Vector2) -> void:
	for pressed: bool in [true, false]:
		var touch := InputEventScreenTouch.new()
		touch.index = 0
		touch.position = at
		touch.pressed = pressed
		root.push_input(touch)
		if pressed:
			_point_at(at, InputEvent.DEVICE_ID_EMULATION)
		var click := InputEventMouseButton.new()
		click.device = InputEvent.DEVICE_ID_EMULATION
		click.button_index = MOUSE_BUTTON_LEFT
		click.pressed = pressed
		click.position = at
		click.global_position = at
		root.push_input(click)
		await process_frame
	await process_frame


## One key, down or up, through the root as a keyboard's comes.
func _key(keycode: Key, pressed: bool) -> void:
	var key := InputEventKey.new()
	key.keycode = keycode
	key.physical_keycode = keycode
	key.pressed = pressed
	root.push_input(key)
	await process_frame


## The pointer moved to `at` by `device`: a mouse's own, or a finger's emulated.
func _point_at(at: Vector2, device: int = 0) -> void:
	var motion := InputEventMouseMotion.new()
	motion.device = device
	motion.position = at
	motion.global_position = at
	root.push_input(motion)


## One string constant off a script `load`ed by path, or "" where it is not
## there — the way a tool reads another script's `PATH` or a parameter name
## without naming a `class_name` global.
func _constant(path: String, key: String) -> String:
	var constants: Dictionary = _constants(path)
	if not constants.has(key):
		return ""
	return str(constants[key])


## A script's constants, or an empty dictionary if it did not load.
##
## Built once per call — `get_script_constant_map()` returns a fresh Dictionary
## every time, so indexing it inside the loop that walks it rebuilds it per hit.
func _constants(path: String) -> Dictionary:
	var script := load(path) as GDScript
	if script == null:
		_problem("%s did not load" % path)
		return {}
	return script.get_script_constant_map()
