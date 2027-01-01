# Architecture

Per-stage rationale is in `.claude/rules/<name>.md` and `docs/decisions/<ID>.md` (by `Q` / task ID);
per-resource rationale in the sidecar `.md` beside each `.tres` / `.tscn`.

## Stack

| Layer | Choice | Notes |
|---|---|---|
| Engine | Godot 4.8 (CI pins `4.8-stable`; 4.7 until 1.0.2, `Q318`) | MIT, no royalties |
| Renderer | Mobile; Compatibility on web | Forward+ only if a desktop tier ever justifies it |
| Physics | Jolt | Trimesh collision; the car is a `VehicleBody3D` whose tyre force is `TyreVehicleController`'s (`Q50`, `Q152`) |
| Game language | GDScript, statically typed | C# has no web export and experimental mobile export. Escape hatch is GDExtension, never C# |
| ETL | Python 3.11+: numpy, pyproj, pyyaml, pyogrio, shapely, pillow, pypdfium2 | Build-time only; no system GDAL/GEOS (`Q129`) |
| Targets | iOS, Android, desktop, web demo | |

### The importer can reinstate `VehicleWheel3D`

Godot's glTF importer converts nodes by name suffix: `_wheel` becomes a `VehicleWheel3D`, and
`_col`, `_convcol`, `_navmesh`, `_occ`, `_rigid`, `_vehicle` likewise, with no error. The tyre mesh
is `taxi_tyre.glb` and must stay so: it is a child of a real `VehicleWheel3D`, and a rename to
`taxi_wheel.glb` nests a wheel in a wheel. When geometry goes missing, check the instantiated tree.

---

## Project settings

`project.godot`, `export_presets.cfg` and the debug overlay — every pinned value and its reason —
are [`SETTINGS.md`](SETTINGS.md).

---

## Checks

Godot never signals failure through its exit code: a parse failure or promoted warning prints and
exits 0. `tools/check.sh` turns that output into an exit code. **Exit 0 means every step passed;
exit 1 means at least one printed `FAIL`.** Do not run the steps by hand and read the output.

Steps in run order. No Godot process may run before `--import`: a `class_name` resolves only from
the cache the import writes.

| Step | Covers | In CI |
|---|---|---|
| `instructions` | Root `CLAUDE.md` ≤ 16,000 characters | yes |
| `gdformat` | `gdformat --check game/`; 0 files checked is a failure | yes |
| `tuning` | Every `game/tuning/**/*.tres` and `game/scenes/**/*.tscn` has a non-empty sidecar `.md` unless `UNDOCUMENTED_OK` names it; no `;` line in a resource; no orphan sidecar or stale exemption | yes |
| `import` | `--headless --import`; builds `game/.godot/` | yes |
| `settings` | `verify_settings.gd`: the 21 warning promotions, pinned values, shader globals, the six `[importer_defaults]` keys | yes |
| `sidecars` | Every `*.glb.import` under `assets/generated/` and `assets/authored/` carries the pinned `meshes/*` keys. 0 sidecars passes (a clone has no city) | yes |
| `warnings` | `--check-only` per script, grepping `treated as error\|Parse Error`; the swept count must equal the script count | yes |
| Always tools | `verify_beam_budget`, `verify_vehicle`, `verify_mesh_contract`, `verify_hud`, `verify_input`, `verify_look`, `verify_authored`, `verify_menu`, `verify_day_cycle`, `verify_perf_recorder`. No built region needed | yes |
| `shaders` | `compile_shaders.gd`, windowed, once on `mobile` and once on `gl_compatibility`: every `.gdshader` under `res://` but under a `.gdignore`, a `VEHICLE_BATCHED` one twice, and no more than 13 varyings in any (`Q332`). `--headless` compiles no shader. No display: SKIP, said so | no |
| Region tools | Once per region in `regions.json` (`--region=`): `verify_city`, `verify_tiles`, `verify_road_surface`, `verify_road_graph`, `verify_city_streamer`, `verify_spawn`, `verify_landmarks`, `verify_fence`, `verify_tramway`, `verify_arrows`, `verify_boxjunctions`, `verify_crossings`, `verify_stopmarks`, `verify_roadtext`, `verify_stops`, `verify_railings`, `verify_signs`, `verify_roadmarks`, `verify_lamps`, `verify_fares`, `verify_water`, `verify_parked`, `verify_trees`, `verify_planters`, `verify_paths`, `verify_backdrop`, `verify_signals`, `verify_traffic`, `verify_trams` | no |
| `verify_traffic [joined]` | Each `--part=` once more with every listed region resident, no `--region=` (`Q289`); only with two or more regions | no |
| `verify_boot` | `main.tscn` booted headless on every listed region, once: the cover lifts, PLAY is tapped through the setup page to a shift, and the taxi covers ground under the throttle (`Q324`) | no |
| `verify_autopilot` | `main.tscn` booted with `--autopilot=lap`, traffic and trams off, on a fixed 60 Hz step: one whole lap inside 410 s, with no reset and no fall (`Q328`) | no |
| `verify_join` | The runtime merge of every synced region, folded in `regions.json`'s order, against `pipeline/join.py`; a three-graph fold first (`Q311`), then SKIPs on one region | no |

- `VERIFY_GENERATED=0` skips the last four rows and says so (CI sets it).
- `VERIFY_TRAFFIC=0` skips `verify_traffic` alone, each region and joined, and says so twice: a
  `SKIP` line and the run's last line. It is for iterating on work away from the traffic, about
  50 s against 3 min (`Q324`). **Work is marked done on the full run.**
- `CHECK_JOBS` (default: cores, capped at 8) pools the sweep and the region tools; `CHECK_JOBS=1` is
  serial. `verify_road_graph` runs first and alone (`CLOCKED_TOOLS`): it gates on microsecond budgets.
- A Godot step fails on a non-zero exit or on `Parse Error|SCRIPT ERROR|Failed to load
  script|Failed to compile|SHADER ERROR` in its output.
- `verify_road_graph` and `verify_join` need `reachability.json` beside each graph
  (`etl/out/<region>/`, `etl/out/<a>+<b>/`), written by `tools/reachability.py --region <r>
  [--graph-dir <dir>] --json`. Missing or stale FAILs, naming the command. After moving a region,
  rebuild the join (`python -m pipeline.join`) first.

Traps:

- A verify tool that hangs is usually a parse error: `_init` never runs, `quit()` is never called.
  Give scripted Godot runs a watchdog; `check.sh` limits each of its runs to `GODOT_TIMEOUT`
  (900 s) and FAILs one that reaches it. Tools extend `game/tools/verify_tool.gd` by path (`_expect`,
  `_fail`, `_report`, `_finish`, `_start_watchdog`); the per-layer tools run through `verify_layer.gd`.
- Verify tools `preload` every dependency and never name a `class_name` global: on a fresh clone the
  global cache does not exist, the tool fails to parse, and Godot exits 0.
- Autoloads register on the first frame; a tool that loads a scene awaits `process_frame` first.
- A verify tool proves an asset is correct, not that it renders (`Q73`). A new layer needs its node
  in `scenes/region.tscn` (`verify_city.gd` holds the `layer` ids both ways) and a frame looked at.
- A shader that compiles can still draw wrong: a shader change owes a render of every layer that
  shares it. The `shaders` step only proves it compiles.
- Exports are byte-deterministic given a clean `project.godot`. Bundle size is measured from a PCK,
  never summed from source files.

### Grading tools

`tools/battery.py <trigger> --region <r> --before <checkout root> [--jobs 4]` runs a trigger's
graders on this checkout and on a before build, saves outputs under `build/battery/` and writes a
diff per item. `--list` prints the table. **Its exit code says every item ran, never that a number
held.** Both sides are graded by this checkout's tools unless `--tools-from side`.

Triggers: `arrows`, `backdrop`, `boxjunctions`, `busroutes`, `carve`, `collider`, `crossings`, `fence`,
`lamps`, `lanes`, `off-grade`, `parked`, `paths`, `planters`, `q19`, `railings`, `region`, `roadmarks`, `roadtext`, `signs`,
`stopmarks`, `stops`, `surface-region`, `width`. Not in the table: anything needing a frame, a
drive, a sweep of a free value, or `tools/skidpad.sh`.

Graders read back what shipped and share no code with the pipeline:

- `deck_error.py` (`Q20`), `overhang.py` (`Q22`/`Q23`), `ground_clearance.py` (`Q18`/`Q24`),
  `paint_clearance.py` (`Q92`), `lane_paint.py` (`Q113`/`Q114`; reads the synced bundle),
  `cap_pavement.py` (`P3-31`; grades, never gates), `kerbside_error.py` (`Q54`; reads the ETL out
  tree).
- `carriageway_occupancy.py` (`Q19`) gates and fails today; `clearance_reconcile.py` ratchets it
  against `clearance.py`'s own number (`Q51`).
- `narrowing.py` prices a lower `surface.floor_default_m` by importing `pipeline.clearance` whole;
  it refuses to print unless its baseline reproduces `clearance.json` edge for edge.
- Shared code is `tools/_lib/` (`bundle`, `ribbon`, `streets`). Graders read tiles through
  `gltf.read_render`, which drops helper primitives; reading the file whole counts walls twice.

### GDScript warnings

`[debug]` promotes 21 warnings to errors (level 2, the only level that reaches stdout). Three
default to error in 4.7, so the writer omits them; `verify_settings.gd` names all 21. Never edit
the list down to match a regression (`Q72`).

The enforced list is `verify_settings.gd`'s `PROMOTED`. Not enforced: `inferred_declaration` (`:=` is
static typing); the `unsafe_*` family and `return_value_discarded` (generated JSON arrives as
`Variant`).

### GDScript formatting

`gdformat` (from `gdtoolkit`, the `dev` extra in `etl/pyproject.toml`); its default line length of
100 matches `ruff`. `gdlint` is not wired in: it cannot check static typing.

### CI

`.github/workflows/ci.yml`, on push to `main` and every PR: `ruff check .`, `ruff format --check .`
(repo root) and `pytest` (in `etl/`) on Python 3.11 and 3.13; and `tools/check.sh` on Godot
`4.8-stable` with `VERIFY_GENERATED=0`. Checkout needs `lfs: true`. CI never runs the ETL (a
~320 MB government download).

---

## Repo layout

```
CLAUDE.md, .claude/rules/   agent instructions; change-scoped checklists
docs/
etl/config/hong_kong/       the tunable city facts, a block a file
etl/pipeline/               __main__.py (STAGES, NEEDS), config.py + config_blocks/ (the only route
                            config takes in), hongkong.py (Q100), one <stage>.py per stage, and
                            shared modules (crs, gdb, gltf, mesh, placements, drawnroad, …)
etl/sources/, etl/out/      downloads and output, gitignored
etl/tests/
game/scenes/                main.tscn, city_drive.tscn, region.tscn, vehicle/, world/ (rigs), dev/
game/scripts/               main.gd, core/ city/ level/ vehicle/ traffic/ fares/ input/ ui/ camera/
                            world/ dev/
game/assets/                generated/ (gitignored), authored/ (committed, LFS), shaders/
game/tuning/                .tres + sidecar .md; cars/, systems/
game/tools/                 import script, verify tools, mesh_contract.gd
tools/                      check.sh, battery.py, sync_generated.sh, export.sh, ios.sh, skidpad.sh,
                            graders, make_* asset scripts; _lib/ is what graders share
fastlane/                   the App Store and Google Play listings
site/                       the landing page (Nuxt, static, GitHub Pages; `Q334`): the only Node here
```

Stage order (`STAGES` in `pipeline/__main__.py`): `fetch`, `podiums`, `basemap`, `buildings`, `landmarks`, `roads`, `carve`,
`region`, `surface`, `press`, `clearance`, `fence`, `fares`, `tramway`, `arrows`, `boxjunctions`,
`crossings`, `stopmarks`, `roadtext`, `roadmarks`, `railings`, `signs`, `lamps`, `trees`, `signals`,
`tramlines`,
`busroutes`, `parked`, `stops`, `planters`, `paths`, `signboards`, `direction_signs`, `backdrop`,
`export`.

`scenes/dev/` and `scripts/dev/` are not shipped. A fresh clone boots to an empty world with a
`push_warning`, because the level needs the gitignored `assets/generated/`.

---

## Data contract

The interface between ETL and game — every document, its schema version, writer and reader — is
[`CONTRACT.md`](CONTRACT.md). Read it before changing what either side writes or reads.

---

## Coordinates

| Item | Value |
|---|---|
| Source CRS | HK1980 Grid, EPSG:2326; vertical datum HKPD |
| Game space | Local metres, Y-up, origin at the region's NW corner |

```
game_x =  (easting   - origin_easting)
game_y =  (elevation - origin_elevation)
game_z = -(northing  - origin_northing)
```

- `etl/pipeline/hongkong.py` is the only module that states EPSG:2326 (`Q100`); `crs.py` takes the
  codes as arguments. `CityManifest.to_grid` is the inverse.
- The negation on `z` is forced: east is `+X`, so north is `−Z`. Flip it and the city is mirrored.
- Origin easting is floored and northing ceiled, so offsets are non-negative and tile row 0 is north.
- `fetch.py` downloads every sheet that intersects the region; clip to the region before indexing.

### Two frames, and why

Each region is authored in its own frame (small numbers: float32 spacing at 38 km is ~3.9 mm
against a 50 mm suspension sag). `city_space = region_local + city_offset`, anchored on the city's
declared `bounds`.

- `CityRegions` places each synced region at `city_offset − city_offset(frame)`, the frame being
  the first region in `regions.json`. A region loaded alone can ignore `city_offset`.
- A city's `bounds` must not change once a `city.json` has shipped. `config.py` checks every region
  lies inside them.

---

## Runtime systems

`main.tscn` is `Main` with `World` (instances `city_drive.tscn`) and `GUI` (`Hud`, `StartMenu`).
`Main` parks the level under the start menu and resumes it on `started`. `city_drive.tscn` holds
`Regions`, `Lighting`, `DayClock`, `Taxi` (`taxi_tyre.tscn`), `Signals` / `Heads`, `Traffic`,
`Trams`, `Fares` (`Readout`, `Hire`), `Horn`, `Sounds`, `FareGuide`, `CameraRig`, `Attract`.
`region.tscn` holds one region's layer nodes, `Landmarks`, `Fence`, `Parked`.

| System | Responsibility |
|---|---|
| `CityRegions`, `CityStreamer` | One `region.tscn` per synced region; tiles and road chunks loaded by distance to their `aabb`, off the main thread (`tuning/streaming.tres`) |
| `RoadGraph`, `road_join.gd` | Nearest edge, lane centre, widths and the two bars; resident regions merged rule for rule with `pipeline/join.py`. Refuses off-grade edges (`Q13`); expresses passability, never enforces it |
| `RoadRouter` | Directed-edge search with one-way, turn bans and a bar: `Profile.legal()` (traffic) and `Profile.player()` (rules free, car bar). `prepare` a destination, then `route` is a lookup. `.claude/rules/router.md` |
| `RoadSpawn`, `DriveLevel` | The start line: first run at fare node `f_004` (`RoadSpawn.DEFAULT_FARE_ID`), later runs short of another pickup (`Q227`). Nearside lane, never the centreline; `Pose.blocked` fails a start in a wall (`Q52`) |
| `VehicleController`, `TyreVehicleController` | `VehicleBody3D` with arcade overrides and the per-wheel tyre model (`tyre.tres`, `tuning/cars/`, `tuning/systems/`). `Pushable` bodies exchange momentum (`Q180`). `.claude/rules/handling.md` |
| `LightingRig`, `DayClock` | Environment, sun, exposure and the `cycle` it blends through (`day_to_night.tres`, `Q160`) |
| `SignalController`, `SignalHeads` | Each junction's stages on the physics clock (`signal_plan.tres`); `state_of(edge, along)` is the one read; counts the player's reds, never docks |
| `TrafficSystem`, `TramSystem` | Kinematic traffic on the router's legal arcs, fleet by the game hour (`traffic.tres`, `Q186`), buses on `BusRoutes`; trams on `tram_lines.json` (`trams.tres`). A kind's batch draws only the cars the camera or their shadows can see (`Q286`). `.claude/rules/signals.md`, `busroutes.md`, `trams.md` |
| `ParkedLayer` | The parked roster by the hour, re-stood only out of view (`Q161`) |
| `FareSystem` | The fare loop (`fares.tres`); `FareMeter` charges TD's tariff (`tariff.tres`); `SkillTracker`, `NearMiss`, `StyleCombo` (`skills.tres`); `SessionTally`. `.claude/rules/fares.md` |
| `Hud`, `StartMenu` | Speed, street plate, wrong-way sign, minimap, meter, tip clock, callout, `TouchSticks`, `PauseButton`; menu pages from `menu.tres` and `menu_text.json`, `LoadingCover`, `ShaderWarmup`, `LedgerCard`. `.claude/rules/hud.md` |
| `Analytics` | Anonymous events to PostHog through the vendored `addons/posthog/` (`PostHog` autoload, `analytics.tres`, `Q256`). Started by `Main` on a player's run only; never in an editor build without `--analytics=on`. Events: the SDK's `Application Installed` / `Updated` / `Opened` / `Backgrounded`; `menu_ready` (`boot_ms`, `warmup_ms`); `run_started` (`run_id`, `mode`, `continued`, `language`, `camera`, `frame_cap`, `window_w`, `window_h`, `scale_3d`, `refresh_hz`, `touch`, and on touch `steering`, `wheel`, `anchor`, `steer_side`, `control_size`), `fare_delivered` / `fare_bailed` (`run_id`, `kind`, `fare_s`, `banked_hkd`, `tip_hkd`, `skills`), `run_ended` (`run_id`, `mode`, `finished`, `total_hkd`, `deliveries`, `bails`, `new_best`, `driven_s`, `pauses`, `resets`, and `fps_p50` / `fps_p05` / `frames` off `FrameTally`, `Q326`), `run_frames` as the app leaves the screen (`run_id`, `fps_p50`, `fps_p05`, `frames`, `Q339`). `$app_build` is `game/build_stamp.json`, written by `ios.sh` / `export.sh` for an export (`Q278`). No profiles, no flags, no exceptions, IP discarded server-side. `Settings.analytics_on` is the PRIVACY switch |
| Audio | No director: `TaxiAudio`, `TaxiHorn`, `TaxiDoor`, `TaxiHire`, the tram bell and traffic horns play their own. `DriveMusic` plays the driving music, by the rig's hour and the combo's count (`Q246`). Buses `SFX`, `Engine`, `Cabin`, `Music` under `Master` with a compressor (`default_bus_layout.tres`). `.claude/rules/audio.md` |

Rules:

- `scripts/core/` holds pure logic: no `Node` inheritance, no rendering calls.
- Tuning profiles declare no `@export` defaults; a zero is a missing key and the system goes inert,
  naming the file and field (`TuningTable`).
- Platform branching is the `.mobile` / `.web` setting suffixes plus `Handset` (below).
- A vehicle's drive layout is scene data (`VehicleWheel3D.use_as_traction` per wheel). The drift's
  axle is derived from chassis geometry (`VehicleController._group_axles`), not wheel role.

Each `game/tools/verify_*.gd` states what it checks in its header. `verify_vehicle` sees no frame,
so cannot tell a shader compiled. `bench_traffic.gd` measures a traffic tick and is not run by
`check.sh`. `--perf-log=<s>` writes a row per frame to `user://perf.csv` in any build.
`--autopilot=lap` has `Autopilot` drive a fixed lap through `InputRouter` (`Q328`), so two frame
logs are of one drive, and `--autopilot=fares` has it work the fare loop; `tools/ios.sh perf` runs the lap on a handset with
the frame log on. A test driver, never the traffic's.

---

## Input architecture

One action set; no gameplay script knows which scheme is live.

| Action | Type | Keyboard | Gamepad | Touch |
|---|---|---|---|---|
| `steer` | `float` −1…1 | `A`/`D`, ←/→ | Left stick X | steering thumb, horizontal from where it landed |
| `accelerate` | `float` 0…1 | `W`, ↑ | RT | drive thumb, above origin |
| `brake_reverse` | `float` 0…1 | `S`, ↓ | LT | drive thumb, below origin |
| `handbrake` | `bool` | `Space` | A / Cross | the pad beside the pedals (`Q291`) |
| `look_back` | `bool` | `C`, or `Q` + `E` | B / Circle, right stick down | a look drag pulled down (`Q320`) |
| `look_yaw_deg` | `float`, degrees right | `Q` / `E` | Right stick X | a drag from the column between the zones; a desk's left mouse button; the handset's turn (`Q321`) |
| `look_pitch_deg` | `float`, degrees up | — | — | the handset's tip alone (`Q321`) |
| `horn` | `bool` | `H` | X / Square | none yet (`Q178`) |

- Touch values are merged in `InputRouter`, never fed through the action map, whose 0.2 deadzone
  would eat the first fifth of the travel.
- Touch overrides the action map per axis; it does not replace it. Scripted drives run on
  `Input.action_press`.
- `InputRouter` samples in `_physics_process`.

### The three schemes

**Keyboard** is digital. Its steering is ramped in the input layer (`InputRouter.steer_for`,
`keyboard_steer.tres`, `Q210`), so the car's own rack is the same for every method. Input assists
are per input method; drive assists are per car, tuned against a linear input.

**Gamepad** is analog on steer and both triggers, so `handbrake` stays a `bool`.

**Touch** is two relative thumbs: the landing point is the origin (`Q83`). `TouchSticks` draws a
hint for each (`Q204`). `ControlOptions` picks the steering thumb's side (`--touch-side=`, default
from the saved option), the response (`--touch-steer=`, `touch.tres`'s `steer_curve`, `Q220`) and
whether the controls stand still (`--touch-anchor=relative|fixed`, default fixed, `Q239`) and
whether the wheel is spun or slid (`--touch-wheel=spin|slide`, default spin, `Q251`).

- `handbrake` is a pad beside the pedals, slid onto by the driving thumb or held by a second
  finger (`Q291`); the held offset on the steering thumb's vertical axis (`Q83`) was not built.
- Zone geometry is `tuning/hud_layout.tres` through `HudLayout`'s placer, shared with the HUD so
  both resolve in one frame with one safe-area inset. `touch_zone_*` is where taps are detected and
  the HUD may overlap it; `thumb_rest_*` is what a fingertip covers and the HUD may not (`Q80`).
  The zones sit on their own `CanvasLayer`, so `--hud=off` keeps the steering.

---

## Performance budget

| Metric | Mobile | Desktop |
|---|---|---|
| Target | 60 fps @ 1080p | 60 fps @ 1440p |
| Draw calls | < 150 | < 400 |
| Visible triangles | < 300k | < 1M |
| Texture memory | < 128 MB | < 512 MB |
| Bundle size | < 200 MB (iOS cellular threshold) | no hard limit |
| Shadows | Two directional cascades at 100 m | Two at 400 m |

Device floor: iOS A13; Android Adreno 618 tier, Vulkan 1.1, 4 GB RAM. Android constrains the budget.

One content tier ships. Phone exceptions: `Handset.is_phone` (app or browser) pulls the sun's
shadow reach to the rig's `phone_shadow_max_distance_m` (`LightingRig.fit_shadow`) and hides SAVE
IMAGE; `Handset.is_app` draws the 3D scene at 0.75 of the window (`LightingRig.fit_scale`, `Q236`).
Shadows switched off looked flat and blown out; a cheaper tier needs the ambient re-tuned, not the
shadow removed.

What buys the budget: one merged mesh per tile; ETL-generated LOD tiers; repeated objects as a
library under a `MultiMesh` per `prop_cells.tres` cell (`Q115`); occluders.

---

## Build pipeline

```sh
python -m pipeline --region wan_chai                # etl/, repo-root .venv; every stage
python -m pipeline --region wan_chai --from roads   # resume mid-chain
python -m pipeline --region wan_chai --jobs 4       # stages side by side, same bytes
python -m pipeline.buildings --region wan_chai      # one stage alone
python -m pipeline.export --region wan_chai --check # the cross-document checks alone
tools/sync_generated.sh wan_chai causeway_bay central   # → game/assets/generated/ + regions.json
godot --headless --path game --import && tools/check.sh
tools/export.sh [macos|web|android|ios]             # default: macos + web
tools/android.sh [<version code>]                   # signed AAB for Play; keystore from GODOT_ANDROID_KEYSTORE_RELEASE_*
```

- The chain calls each stage's own `main`, so full and partial builds cannot drift. `fetch` is the
  only stage that touches the network; `--force` belongs to it and is refused with a `--from` that
  skips it.
- `--jobs N` starts a stage when the stages `NEEDS` names for it are done; a new stage needs a row.
  No stage reads another region's output.
- `gdb.read_layer` caches clipped reads under `etl/.cache/layers/` (`HK_TAXI_LAYER_CACHE=0` off).
- `export` validates across documents (a fare node naming a missing edge, a tile never written).
- `sync_generated.sh` copies exactly what `city.json` names (`python -m pipeline.export … --list`).
  **The argument list is the resident list**: it is written to `regions.json`, the first region is
  the frame, and anything else under `assets/generated/` is deleted. Always pass every region.
  Every other region whose far version is built (`python -m pipeline.backdrop --built`) goes with
  it as `far`: `backdrop.glb` and `backdrop.json` alone (`Q249`). A `far_only` region
  (`tsim_sha_tsui`) is built by `python -m pipeline --region tsim_sha_tsui`, which runs `fetch` and
  `backdrop` only.
- `IOS_TEAM_ID=<team> tools/ios.sh device` puts a Release build on a handset; `… testflight
  [<build number>]` archives and uploads. It exports with a window, refuses an unbaked PCK, and
  flattens the icon's alpha in the build copy. An upload is tagged `testflight/<version>-<build>` on
  the commit the export began from, and pushed; `fastlane tag_released` tags each version live on
  the App Store `v<version>` on its build's commit. Builds before the script tagged were tagged by
  hand, each message saying how its commit was picked.
- Both store scripts fill a signing variable the environment has not set from `fastlane/.env`
  (ignored by git; `tools/local_env.sh`), so `IOS_TEAM_ID` and the keystore's path and alias can
  live there. The keystore password need not: with `ANDROID_KEYSTORE_KEYCHAIN_ITEM` naming a
  macOS Keychain generic password's service, `tools/android.sh` reads it from there.
- `fastlane/` is the App Store listing: `fastlane metadata` uploads the per-locale text and the
  screenshots `tools/store_screenshots.sh` takes; `fastlane submit` sends the version to review.
  Both want an App Store Connect API key in the environment (the `Fastfile`'s header). The
  description carries the data credit verbatim (hard rule 6).
  Both send a copy of `fastlane/metadata/` (`build/appstore/metadata`) whose release notes leave
  out each line that opens `Android:`: the notes are written once for both stores, and App Review
  refuses a listing that names another platform. Play's notes keep the line.
- The Play listing is the same text: `fastlane android metadata` takes the name and description
  from `fastlane/metadata/`, the short description from `fastlane/play/`, the 16:9 phone
  screenshots and the feature graphic (`tools/feature_graphic.py`, the title over a HUD-less
  frame) from `fastlane/screenshots_play/`, and the game's icon at 512 px. It wants a service
  account's key in `SUPPLY_JSON_KEY`. `fastlane android internal` sends `tools/android.sh`'s bundle
  to the internal track with the same key, each locale's `release_notes.txt` as its notes when it
  fits Play's 500 characters (one that does not goes up with none); `status:draft` while Play
  still holds the app as a draft, which refuses a completed release. An upload is tagged
  `play/<version>-<version code>` by hand on the commit the bundle was built from, and pushed.
- `fastlane android promote code:<version code>` copies that bundle from the internal track to
  the closed test (`alpha`; `to:<track>` for another) with the release notes as they stand.
  `fastlane ios submit build:<number> replace:true` withdraws a version still waiting for review,
  sends the text again and submits it with that build; it gives up the version's place in the
  queue.

### Looking at it

| Scene | For |
|---|---|
| `scenes/main.tscn` | Drive |
| `scenes/dev/city_preview.tscn` | Fly around; every tile at one tier, not a performance measurement |
| `scenes/dev/asset_viewer.tscn` | One `.glb` named by `--asset=`; needs no built region |
| `scenes/dev/icon_render.tscn` | Renders the app icon's taxi layer, then quits; `tools/make_icon.py` composes the rest |
| `scenes/dev/skidpad.tscn`, `greybox.tscn` | The handling pad (`tools/skidpad.sh`, fixed-step and deterministic); the grey-box circuit |

- The spawn passes no heading: `nearest_edge` then takes the edge's vertex order, the legal
  direction.
- The fallback `Transform3D` literal in `city_drive.tscn` is a trap: the 12-float constructor fills
  `Basis` rows, while forward is `-basis.z`, a column. Use `RoadSpawn.basis_facing`. Eyeball check:
  the harbour is north.
- The flyovers cannot be driven onto (`Q13`). Level −1 runs under the terrain (`Q21`), but for
  the bores open at both ends, which are driven (`Q351`).

---

## Constraints

1. No runtime network calls, except `Analytics`' anonymous events to PostHog (`Q256`). Nothing
   waits on them and a player can switch them off.
2. No engine-specific formats out of the ETL: glTF, PNG and JSON only.
3. Hong Kong facts live in `etl/config/hong_kong/` or `etl/pipeline/hongkong.py`, one home each
   (`Q100`).
4. Tuning values live in `game/tuning/`, never as constants in scripts.
