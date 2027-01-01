# Project settings

`game/project.godot`, `export_presets.cfg`, every `.tres` and `.tscn` are committed in the form the
editor's writer produces, so an editor save is a no-op (`Q119`). The writer drops comments and omits
any key equal to its default; such a key stays in force.

- Rationale lives in this table (config) or a sidecar `<name>.md` (resource), never in the file.
- Values are asserted by `game/tools/verify_settings.gd`, read back through `ProjectSettings`.
- A full scene save takes two passes: a scene saved before the scene it instances has a uid does
  not carry that uid.
- A typed node export (`@export var camera: Camera3D`) needs `node_paths=PackedStringArray(...)` on
  the node line or it reads null from a hand-authored scene. References to the `InputRouter`
  autoload stay `NodePath`, because `node_paths=` resolves inside the scene only.
- Headless runs leave both config files byte-identical. A dirty `project.godot` is a real change.

| Setting | Value | Why |
|---|---|---|
| `application/config/name` | `Hong Kong Taxi Ace` | `Q208`; `name_localized` has `zh_HK` 香港的士車神. Kept in step by hand with `menu_text.json`'s `title` and the Android preset's `package/name`. A desktop names `user://` after this key |
| `application/config/version` | `1.1.0` | The store version every preset stamps (`CFBundleShortVersionString`); Godot's default without it is 1.0.0. Kept in step by hand with `fastlane/Fastfile`'s `APP_VERSION`. Bump it once Apple approves a version: that train takes no more builds |
| `application/config/icon` | `assets/authored/icon/icon.png` | The drifting taxi on night asphalt, 1024 px and opaque (`Q277`, `tools/make_icon.py`); every export without its own icon slot scales from it, so only Android's adaptive layers are set. The PCK carries it for the desktop window icon |
| `application/boot_splash/image`, `bg_color` | `assets/authored/loading/boot_splash.png`, `HudStyle.plate_field` | The loading cover's still (`Q209`, `tools/make_splash.py`); `verify_menu` holds both |
| `application/run/max_fps.mobile` | `60` | Desktop uncapped. The player's FRAME RATE pick replaces it on a phone (`Q223`) |
| `display/window/size`, `stretch/mode`, `stretch/aspect` | 1920 × 1080, `canvas_items`, `expand` | Resolution-independent UI over the HUD's design frame |
| `display/window/handheld/orientation` | `4` (sensor landscape) | Either landscape, never portrait (`Q224`); `HudLayout.inset_for_safe_area` gives both sides the larger inset |
| `display/window/frame_pacing/android/swappy_mode` | `0` (`pipeline_forced_on`) | On trial. The engine's default 2 lets Swappy choose the rate, and a game between 40 and 60 on a 60 Hz screen is held at a steady 30: two players' handsets ran a median of exactly 30 at cap 60. 0 holds `Engine.max_fps`. In 29967463, unmeasured on a handset (`Q339`) |
| `rendering/renderer/rendering_method` | `mobile` | Locked decision. `.web` is `gl_compatibility` by engine default: absent from the file, asserted anyway |
| `rendering/textures/vram_compression/import_etc2_astc` | `true` | Required to export any arm64 target |
| `rendering/anti_aliasing/quality/msaa_3d` | `2` (4x) | A sub-pixel stripe breaks into dashes without it (`Q91`). Fill-rate cost, invisible to draw-call counts. Never 8x: WebGL2 `MAX_SAMPLES` is 4 |
| `rendering/anti_aliasing/quality/msaa_3d.mobile` | `1` (2x) | The phone app only: 270.4 → 235.9 MB video memory on an iPhone Air (`Q236`). Railing shimmer in motion is the user's to judge on the handset |
| `rendering/occlusion_culling/use_occlusion_culling` | `true` | Reads the tiles' `-occonly` occluders. Stock web templates cannot cull (`Q122`) |
| `rendering/occlusion_culling/use_occlusion_culling.android` | `false` | Godot through 4.8 reads past the end of an occluder's vertices on every occluder update, and Android's allocator faults on it: the game fell over on start on two handsets. Off until the engine carries the fix (`Q333`) |
| `input_devices/sensors/enable_gravity`, `enable_gyroscope` | `true` | The handset's motion as steering and as a look (`Q321`); the engine reads neither on Android without them. On always, whatever the player's switches say: a project setting cannot follow a pick, so a phone's sensors run for the session even with both off (the battery cost is unmeasured). Accelerometer and magnetometer stay off |
| `[input]` `look_left`, `look_right` | `Q` / `E`, right stick X | Looking round (`Q320`); `look_back` also takes the right stick pulled down. `free_look_camera.gd` reads `Q` / `E` raw in the preview scenes, which have no car |
| `physics/3d/physics_engine` | `Jolt Physics` | Locked decision, stated so an engine default change is not followed silently |
| `[importer_defaults] scene.import_script/path` | `res://tools/generated_scene_import.gd` | Dispatches materials by name; glTF cannot express them. A default because generated `.import` files are gitignored |
| `[importer_defaults] scene.meshes/force_disable_compression` | `true` | Godot quantises positions over the mesh's AABB: 0.025 m steps on `lamps.glb` against a 0.06 m arm (`Q82`). +2.0% PCK. The taxi body, tyre and `central_plaza.glb` imports keep `false` deliberately |
| `[importer_defaults] scene.meshes/generate_lods` | `false` | The ETL ships the tiers; −8.6% PCK (`Q120`) |
| `[importer_defaults] texture.mipmaps/generate` | `true` | The glyph atlases are sampled `filter_linear_mipmap_anisotropic`, and without mipmaps a far glyph shimmers (`Q260`'s debt, `Q273`). The texture defaults reach only the gitignored generated atlases: the three authored textures keep their committed sidecars, and the splash and icon want none |
| `[importer_defaults] texture.compress/mode` | `0` (lossless) | A glyph's edge is its coverage; a lossy block format smears it |
| `[importer_defaults] texture.detect_3d/compress_to` | `0` (off) | The importer's default switches a texture it sees used in 3D to VRAM compression on the next import, so the atlases' format depended on the machine's import history |
| `[shader_globals] exposure_anchor` | `float` `1.0` | The rig's exposure (`Q38`, `Q33`), set by `LightingRig`. Applied after `vertex_srgb_to_linear`, never to a `.tres` colour. Type pinned: an undeclared global resolves to zero (black city, green checks), an `int` truncates |
| `[shader_globals] outline_speed` | `float` `0.0` | Car speed as a share of `car_outline.tres`'s `full_speed_kph` (`Q158`). One writer: `car_outline.gd` on the player's car |
| `[shader_globals] sky_light`, `night_lights` | `vec3 (1,1,1)`, `float 0.0` | The rig's hour (`Q160`): reflected sky, and the scale of every lit layer. Defaults are noon |
| `[shader_globals] sun_toward` | `vec3 (0,1,0)` | The unit vector toward the key light (`Q371`), written by `LightingRig` with the two above, for the listed façades' glint. The default is straight up: a scene with no rig glints off nothing seen from the street |

`[importer_defaults]` seeds only a newly created `.import`. After changing a key, delete the sidecars
and re-import; `check.sh`'s `sidecars` step fails a stale one.

Deliberately not set: `directional_shadow/soft_shadow_filter_quality` (Godot ships a `.mobile`
override of 0, so a base value only degrades desktop) and `directional_shadow/size` (8192² costs
134 MB against a 512 MB budget). Cascade count and distance are properties of the rig's sun.

`run/main_scene` is `scenes/main.tscn`. `[input]` deadzones are 0.2 on axes, 0.5 on buttons.

**Autoloads** (three; hot-path code):

- `DebugHud` — every dev readout.
- `InputRouter` — the one reader of raw input. Reached by `NodePath` (`^"/root/InputRouter"`),
  never by global name.
- `BeamBudget` — the renderer-global spot-light cap.

Deliberately not autoloads: `RoadGraph.shared()` (a static `WeakRef`, parsed once per scene and
dropped with it, `Q124`), `Cmdline` (the one reader of the command line) and `Settings`
(`user://settings.cfg`). `Locale.language()` reads `--lang=`, then the saved setting, then the OS.
`RunSave` (`user://run.cfg`, `Q253`) is the run in play, written by `Main._save_run` and read back by
CONTINUE through `DriveLevel.continue_run`; a scripted run never writes or reads it.

Game flags follow `--` and are read through `Cmdline`; each is documented at its reader
(`grep -rn '"--' game/scripts`). The ones scripted runs use: `--region=`, `--menu=off`,
`--debug-view=`, `--hud=off`, `--minimap=off`, `--lang=`, `--fares=off`, `--fare-seed=`,
`--traffic=off`, `--trams=off`, `--time-of-day=`, `--touch=`, `--perf-log=`, `--autopilot=lap|fares`
(`Q328`).

## `export_presets.cfg`

Four presets: macOS, Web Demo, Android (arm64 only), iOS. Committed comment-free. Never put keystore
passwords, provisioning profiles, signing identities or the App Store Team ID in it.

| Setting | Value | Why |
|---|---|---|
| `exclude_filter` (all four) | `tools/*`, `scenes/dev/*`, `scripts/dev/*`, `assets/authored/fixtures/*`, `assets/authored/greybox_wanchai.json`, `assets/authored/icon/taxi_layer.png`, `assets/authored/icon/android_*` | The dev tree stays out of the PCK, and so do the icon's inputs: the exporter reads the Android layers from the project, not the PCK. The four move together |
| `launcher_icons/adaptive_foreground_432x432`, `adaptive_background_432x432` (Android) | `assets/authored/icon/android_*.png` | `tools/make_icon.py`'s two layers; the taxi is scaled into the 66 dp safe circle. No `adaptive_monochrome`: the silhouette reads as a blob |
| `application/bundle_identifier` (macOS, iOS), `package/unique_name` (Android) | `cloud.williamchong.hktaxiq` | Move together. Permanent once published |
| `shader_baker/enabled` (iOS) | `true` | First frame in ~12 s on an iPhone Air instead of none in 260 s (`Q207`). Others `false` until a handset measures them |
| `storyboard/image_scale_mode` (iOS) | `2` (Scale to Fit) | Matches the boot splash's fit, so the taxi does not shrink at the hand-over (`Q209`) |
| `application/export_project_only`, `app_store_team_id` (iOS) | `false`, empty | `tools/ios.sh` sets both for the length of an export and restores the file |
| `gradle_build/use_gradle_build`, `export_format` (Android) | `true`, `1` (AAB) | Play takes only an App Bundle, and only the Gradle build writes one. `tools/android.sh` installs the template into `game/android/` (ignored) when missing or from another Godot version; it targets SDK 36, min 24 |
| `version/code` (Android) | `1` | `tools/android.sh` sets the upload's code (minutes since the epoch by default) for the length of an export and restores the file. `version/name` stays empty: the exporter takes `config/version` |
| `variant/thread_support` (web) | `true` | The host must serve cross-origin isolation headers |
| `include_filter` (all four) | `addons/posthog/LICENSE` | A file with no resource type; `EngineNotices` reads it into ENGINE NOTICES (`Q256`) |
| `permissions/internet` (Android) | `true` | `Analytics` (`Q256`). An install-time permission: no dialog |
| `privacy/collected_data/performance_data` (macOS, iOS) | collected, not linked, not tracking, purpose Analytics (`1`) | `run_ended`'s `fps_p50` / `fps_p05` (`Q326`), which Apple counts as Performance Data |
| `privacy/collected_data/product_interaction` (macOS, iOS) | collected, not linked, not tracking, purpose Analytics (`1`) | The privacy manifest for `Analytics` (`Q256`). `privacy/tracking_enabled` stays `false`: no ATT prompt |

The shader baker fails silently (unbaked PCK, exit 0) on a `--headless` export, which has no GPU,
and without Apple's Metal toolchain (`xcodebuild -downloadComponent MetalToolchain`). A baked PCK
holds `.godot/shader_cache/*.metal.cache` entries; `tools/ios.sh` refuses one without.

## The debug overlay

`DebugHud` (`scripts/ui/debug_hud.gd`). `F3` cycles off → minimal (position block, frame counter) →
full (registered readouts, 3D debug geometry); `--debug-view=` sets the start, and `off` is the
default in every build. `F3` is a raw key, so `drive.sh --hold=` cannot press it; `drive.sh`
(`.claude/skills/run-hk-taxi-q/`) appends `--debug-view=minimal` unless told otherwise. The player's
HUD is separate: a clean art frame needs `--debug-view=off` and `--hud=off`; `--minimap=off` takes
the map alone (`Q136`).
