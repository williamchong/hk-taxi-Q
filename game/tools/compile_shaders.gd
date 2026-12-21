## Compiles every shader in the project on a real renderer, so `check.sh` can
## fail on one that does not.
##
## Run WITHOUT `--headless`, once per renderer:
##
##     godot --path game --script res://tools/compile_shaders.gd
##     godot --rendering-method gl_compatibility --path game --script res://tools/compile_shaders.gd
##
## 🔴 **Under `--headless` this compiles nothing.** The dummy renderer accepts
## any shader code, so `undefined_symbol_xyz` planted in `marking_paint.gdshader`
## passed every headless step `check.sh` ran. A real renderer parses the code
## when the shader loads and prints `SHADER ERROR`, which `check.sh` greps for:
## Godot still exits 0.
##
## Walks `res://` for `.gdshader` files, so a shader added anywhere is
## compiled, except under a directory holding a `.gdignore`; an include
## (`.gdshaderinc`) compiles inside its includer. Exits non-zero if it found
## none, so a walk that reached nothing is not a pass.
##
## A shader that reads `VEHICLE_BATCHED` is compiled a second time with it
## defined, by `VehicleBodyBatch.batched_variant` as the game builds it at run
## time: that variant is the one on every traffic and parked vehicle, and it is
## in no file.
##
## ⚠️ **And it counts varyings** (`Q332`), which no desk renderer refuses: a
## varying costs a location whatever its width, the Mobile renderer spends 15
## of its own and an Adreno hands out 28, so the 14th in one shader compiled
## here and failed on the handset ("29 used, maximum supported is 28"). Counted
## off the text, includes followed and every `#ifdef` branch taken, so the one
## count is the worst variant's.
extends SceneTree

## The most `varying`s one shader may declare: 28 locations less the renderer's 15.
const MAX_VARYINGS: int = 13


func _init() -> void:
	var found := _shaders("res://")
	if found.is_empty():
		push_error("compile_shaders: no .gdshader under res://, so nothing was compiled")
		quit(1)
		return
	var over := false
	for path: String in found:
		var shader: Shader = load(path)
		# A bare load() compiled nothing (measured); reading the uniforms back
		# makes the server take the code.
		shader.get_shader_uniform_list()
		if shader.code.contains(VehicleBodyBatch.DEFINE.replace("#define", "#ifdef")):
			VehicleBodyBatch.batched_variant(shader).get_shader_uniform_list()
		var varyings := _varyings(shader.code)
		if varyings > MAX_VARYINGS:
			push_error(
				(
					"compile_shaders: %s declares %d varyings, over the %d a handset has room for"
					% [path, varyings, MAX_VARYINGS]
				)
			)
			over = true
	if over:
		quit(1)
		return
	print(
		(
			"  compiled %d shaders on %s"
			% [found.size(), RenderingServer.get_current_rendering_method()]
		)
	)
	quit(0)


func _shaders(dir_path: String) -> PackedStringArray:
	var out := PackedStringArray()
	var dir := DirAccess.open(dir_path)
	for sub: String in dir.get_directories():
		var sub_path := dir_path.path_join(sub)
		# A `.gdignore` is Godot's own "not the project": the Android build tree
		# keeps the last export's copy of every shader.
		if not sub.begins_with(".") and not FileAccess.file_exists(sub_path.path_join(".gdignore")):
			out.append_array(_shaders(sub_path))
	for file: String in dir.get_files():
		if file.ends_with(".gdshader"):
			out.append(dir_path.path_join(file))
	return out


## The `varying`s `code` declares, its includes' with them.
func _varyings(code: String) -> int:
	var count := 0
	for line: String in code.split("\n"):
		var text := line.strip_edges()
		if text.begins_with("varying "):
			count += 1
		elif text.begins_with("#include "):
			count += _varyings(FileAccess.get_file_as_string(text.get_slice('"', 1)))
	return count
