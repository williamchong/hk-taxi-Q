# Plan — done tasks

The rows `PLAN.md` no longer carries: a task that is done and owes nothing, under the heading it
sat under there, moved verbatim (`Q319`). The task IDs are stable; a task's record is
`decisions/<ID>.md` or the `Q` named beside it. A task that closes moves here from `PLAN.md`.

## Phase 0 — Spikes and scaffolding

| ID | Task |
|---|---|
| `P0-1` | ✅ Source data granularity — per-sheet glTF, fully scriptable |
| `P0-2` | ✅ Z-value spike — Road Network v2 has no Z; `ELEVATION` encodes the level |
| `P0-3` | ✅ Godot 4.7 Mobile project; macOS, web and Android export |
| `P0-4` | ✅ `etl/` package, `hong_kong.yaml`, `crs.py` |
| `P0-5` | ✅ Grey-box vehicle — conditional pass, closed by `Q8` |

## Phase 1 — ETL vertical slice ✅

| ID | Task |
|---|---|
| `P1-1` | ✅ `fetch.py` — idempotent, sheets from the published index |
| `P1-2` | ✅ `buildings.py` — tile meshes, vertex colours, no textures |
| `P1-3` | ✅ `roads.py` → `roadgraph.json` (`Q12`) |
| `P1-4` | ✅ Ribbon mesh with kerbs and collision (`Q13`) |
| `P1-5` | ✅ `fares.py` → `fares.json` |
| `P1-6` | ✅ `export.py` — `city.json`, byte-reproducible |
| `P1-7` | ✅ Godot loads `city.json` |

## Phase 2 — Driving the real city

| ID | Task |
|---|---|
| `P2-1` | ✅ `CityStreamer` (`Q16`) |
| `P2-2` | ✅ `RoadGraph` runtime and debug overlay |
| `P2-3` | ✅ `VehicleController` on real geometry (drive model since `Q50`, `Q152`) |
| `P2-5` | ✅ Chase camera (`Q98`) |
| `P2-7` | ✅ Off-grade carriageway on its structure (`Q23`); sequenced before `P2-6` |

### Build `B2` — "It reads as Hong Kong"

| ID | Task |
|---|---|
| `P3-11` | ✅ Player taxi from `tools/make_vehicle.py` (`Q190`) |
| `P3-13` | ✅ Kerbside no-stopping from `NSR` (`Q54`, `Q56`) |
| `P3-14` | ✅ Tramway as published geometry, `tram.glb` (`Q58`) |
| `P3-15` | ✅ Turn arrows from `DTAD_RD_MARK_SYM_PT` (`Q59`, `Q93`) |
| `P3-16` | ✅ Traffic signs on TD's surveyed poles (`Q60`, `Q62`, `Q64`, `Q67`) |
| `P3-18` | ✅ Yellow box junctions (`Q54`, `Q92`) |
| `P3-19` | ✅ Railings, bollards, barriers (`Q60`, `Q61`) |
| `P3-20` | ✅ Sign text atlas — `TS101`, `TS102` (`Q63`, `Q65`, `Q68`) |
| `P3-22` | ✅ Shape-only direction signs (`Q66`, `Q67`) |
| `P3-23` | ✅ Stop and give-way lines, `roadmarks.glb` (`Q69`) |
| `P3-26` | ✅ Lamp posts from iB1000 (`Q82`, `Q199`) |

### The road after `P3-9a`

| ID | Task |
|---|---|
| `P3-28` | ✅ The carve — `INFRASTRUCTURE` cut to the surveyed span on the listed edges (`Q19`, `Q104`) |
| `P3-29` | ✅ The fence — `fits_car` beside `is_passable`, barrier props at the post-carve fence set (`Q19`) |
| `P3-29a` | ✅ Region-edge closure, `fence.clipped_within_m` (`Q143`) |
| `P3-30` | ✅ `tools/box_extent.py` (`Q104`) |
| `P3-31` | ✅ One cap per stub cluster, through corridors (`Q104`) |
| `P3-32` | ✅ Flank caps out to the paint edge (`Q92`); the carve-wall arm not taken |
| `P3-34` | ✅ Longitudinal lines from TD's survey (`Q132`): `P3-34a` sheets transcribed · `P3-34b` broken lines, `RM1002` / `RM1003` · `P3-34c` `draw_centre_line` off · `P3-34d` `draw_lane_lines` off |
| `P3-35` | ✅ The ETL after the region (`Q133`): `P3-35a` signal layer removed · `P3-35b` `tools/battery.py` · `P3-35c` region-path test · `P3-35d` `pipeline/drawnroad.py` · `P3-35d5` railings stations · `P3-35e` flanks deleted · `P3-35f` verbatim moves, `config_blocks/` · `P3-35g1` off-grade slide onto the deck · `P3-35g2` `crossings` stage · `P3-35g3` hatching · `P3-35h` `lane_centre` about the drawn road |
| `P3-36` | ✅ Turn arrows stand where TD surveyed them (`Q134`) |
| `P3-37` | ✅ TD's surveyed paint on the decks (`Q134`) |
| `P3-38` | ✅ What lies on the road casts no shadow (`Q135`) |
| `P3-39` | ✅ Street arrows' heights off the drawn road (`Q135`) |
| `P3-40` | ✅ `roadmarks.glb` a mesh per 300 m cell (`Q135`) |
| `P3-41` | ✅ `mong_kok` and `sha_tin` built with deck paint (`Q135`) |
| `P3-42` | ✅ `boxjunctions.glb` and `crossings.glb` per 300 m cell (`Q135`) |

### Build `B1` — "One fare"

| ID | Task |
|---|---|
| `P3-24` | ✅ HUD chassis (`Q79`, `Q80`) |
| `P3-25` | ✅ Wrong-way warning (`Q81`) |
| `P3-43` | ✅ `RoadRouter` (`Q137`) |
| `P3-1a` | ✅ `FareSystem` — TD's tariff on what was driven, the time left as a tip (`Q141`) |
| `P3-5a` | ✅ Minimal fare HUD (`Q142`) |

### Build `B3` — "The streets are alive"

| ID | Task |
|---|---|
| `P3-77` | ✅ Trees from HyD's and LCSD's inventories (`Q171`) |
| `P3-80` | ✅ The 成績表 saved as a picture (`Q188`) |
| `P3-3a` | ✅ Signalled junctions — `pipeline/signals.py` → `signals_plan.json` |
| `P3-3b` | ✅ Phase controller — `signal_controller.gd`, `signal_plan.tres`, `verify_signals` |
| `P3-3e` | ✅ The signal heads, lit by the controller (`Q173`) |

### Build `B4` — "It's a game"

| ID | Task |
|---|---|
| `P3-44` | ✅ Minimap (`Q136`) |
| `P3-45` | ✅ The harbour on the map and in the world (`Q140`). The Shing Mun channel waits on Sha Tin |
| `P3-46` | ✅ Route line on the minimap (`Q137` reversed) |
| `P3-47` | ✅ The parks painted on the ground (`Q144`) |
| `P3-52` | ✅ The tyre model, shipped as the game's car (`Q152`) |
| `P3-59` | ✅ The car's dials as its systems, `tuning/systems/` (`Q155`) |
| `P3-60` | ✅ The car as a spec sheet, `tuning/cars/` (`Q156`) |
| `P3-64` | ✅ The cel outline (`Q158`); its frame time owed to the handset |
| `P3-66` | ✅ A sign's post casts a shadow, its plates do not (`Q135`) |

### Phase 4 — The elevated network

| ID | Deliverable | Accept |
|---|---|---|
| `P4-1` | ✅ `RoadGraph` serves off-grade edges, open where `clearance.LEVELS` measures (`Q111`) | — |
| `P4-2` | ✅ Level-aware nearest-edge — `RoadGraph.nearest_edge` ranks the query's own level first (`P4-1`); fare points stay at grade (`Q15`) | Beside a deck a query resolves to the deck when it carries height and to the street when not |
| `P4-4` | ✅ Traffic across levels — extends `P3-3` | AI obeys direction and turn restrictions on ramps |

### Phase 5 — Content, and the modularisation that precedes it

| ID | Task |
|---|---|
| `P5-1` | ✅ `generated_layer.gd` and `layer_preview.gd` replace the per-layer scripts (`Q115`) |
| `P5-2` | ✅ Signs as a face library + placements (`Q115`) |
| `P5-3` | ✅ Lamps as one prop + placements (`Q115`) |
| `P5-4` | ✅ Arrows as a glyph library + placements (`Q115`) |
| `P5-5` | ✅ Railings, bollards, barriers tiled from one unit per class (`Q115`) |
| `P5-6` | ✅ Roads chunked by tile under `roads/` (`Q120`) |
| `P5-7` | ✅ The region join (`Q116`, `Q120`): `P5-7a` the `Q19` battery on `causeway_bay` · `P5-7b` `tools/join_seam.py` · `P5-7c` `join.reach_m` · `P5-7d` the reach fetched · `P5-7e` the cut, `foreign_edges` · `P5-7f` boundary caps · `P5-7g` `pipeline/join.py` |
| `P5-9` | ✅ Two regions resident: `P5-9a` `resident_budget.py --pair` · `P5-9b` `sync_generated.sh`, `regions.json` · `P5-9c` `region.tscn` + `CityRegions` · `P5-9d` `road_join.gd`, `verify_join.gd` · `P5-9g` drive determinism |

### Phase 5b — The asset seam (`Q121`)

| ID | Task |
|---|---|
| `P5-10` | ✅ The authored door — `landmarks:` generalised, `verify_authored.gd` (`Q121`) |
| `P5-11` | ✅ Tile identity and channel contract, `pick_building(ray)` (`Q121`) |
| `P5-12` | ✅ Colliders on `-colonly` nodes, `buildings.collision_cell_m` (`Q121`) |
| `P5-13` | ✅ `-occonly` occluder per tile; importer LODs off (`Q121`, `Q122`) |
| `P5-15` | ✅ `verify_road_graph.gd`'s lane-centre check fixed (`Q122`) |
| `P5-16` | ✅ `check.sh` `sidecars` step (`Q122`) |
| `P5-17` | ✅ `buildings.occluder_cell_m` per tier; `[4.0, 4.0]` ships, the far tier's cost is the user's call (`Q122`) |
| `P5-18` | ✅ `tools/resident_budget.py` (`Q122`, `Q120`) |
| `P5-19` | ✅ Box-junction convexity guard (`Q123`) |

### Phase 5c — The collaborator seam (`Q124`)

| ID | Task |
|---|---|
| `P5-20` | ✅ `sidecars` step walks the authored `.glb.import` files (`Q124`) |
| `P5-21` | ✅ First editor save committed alone; typed node exports migrated (`Q124`, `Q119`) |
| `P5-22` | ✅ `scenes/dev/asset_viewer.tscn`, `--asset=` (`Q124`) |
| `P5-23` | ✅ Vehicle contract as material names (`Q124`) |
| `P5-24` | ✅ `main.gd` wires the HUD its vehicle; no `find_children` (`Q124`) |
| `P5-25` | ✅ `scripts/core/cmdline.gd` (`Q124`) |
| `P5-26` | ✅ `wrong_way.tres`, `street_tracker.tres` (`Q124`, `Q81`) |
| `P5-27` | ✅ Git LFS for `*.glb`, `*.png`, `*.ttf` (`Q124`) |
| `P5-28` | ✅ The exposure anchor un-baked (`Q38`): `P5-28a` `render_cool` · `P5-28b` the `exposure_anchor` global · `P5-28c` colours at reflectance level · `P5-28d` `facade_hue.strength` 3.0 |

## Done on `PROGRESS.md`'s task board

The board's own done lists, moved verbatim.

- ✅ `P0-1`, `P0-2`, `P0-3`, `P0-4`, `P0-5` (`a`–`d`), `P1-1`–`P1-7`, `P2-1`–`P2-3`, `P2-5`, `P2-7`.
  `P1-2t` superseded by `P3-10`.
- ✅ `P3-11`, `P3-11d`, `P3-13`, `P3-16`, `P3-18`–`P3-20`, `P3-22`, `P3-23`, `P3-26`, `P3-28`–`P3-31`
  (`P3-29a` included), `P3-34`, `P3-36`–`P3-42`, `P3-66`, `P3-77`.
- ✅ `P3-24`, `P3-25`, `P3-43`, `P3-1a`, `P3-5a`, `P3-44`–`P3-47`, `P3-52`, `P3-59`, `P3-60`, `P3-64`,
  `P3-80`, `P3-3e`. Owed on them: the `B1` drive; a press of SAVE RESULT on the web build; the
  minimap's web clip frame; the outline's handset frame time.
- ✅ `P5-1`–`P5-7`, `P5-9a`–`d`, `f`, `g`, `P5-10`–`P5-13`, `P5-15`–`P5-28`. `P5-9e` 🚫 shared
  libraries (+3 to +11 draw calls at the seam). Owed: the drive across the seam (`P5-9f`).
