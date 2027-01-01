# Rules — the trigger table, and what is measured shut

Each checklist is `.claude/rules/<name>.md` and loads itself when a file in its `paths:` is read.
This page is for the change that arrives another way — a shared helper, `config.py`, a constant —
and for anyone about to propose a rule the project already refused. `tools/battery.py --list`
carries the same triggers with their commands. `CLAUDE.md` carried both lists until `Q319`.

## Read the rule when the change touches

| Rule | Read it when the change touches |
|---|---|
| `facade` | Height ramp, façade survey, `facade_hue.strength`, `materials:` colours or `bounds:`, the rigs' `exposure_anchor`, the filler guard (`is_filler`, `MODAL_SHARE`, `MODAL_STRIDE`), the listed materials (`facade_materials.yaml`, `FacadeClass`, `facade.material_code`, the `listed_*` uniforms) |
| `handling` | `VehicleController`'s drive model, `HandlingProfile`, `handling.tres`, a car's own table (`CarSpec`, `tuning/cars/`), the pace (`pace.tres`), the car's systems (`tuning/systems/`), any drift dial — `tools/skidpad.sh` before and after |
| `lanes` | `lanes`, `lanes_source`, `LANE_FLOOR`, `_ROW_MIN`, `_deck_lane_ceiling`, the drawn ribbon's width |
| `carriageway` | `pipeline/carriageway.py`, `carriageway_area.py`, the `carriageway_survey` block, `width_m`, `surface.floor_*`, `lane_width_m`, `MIN_STATIONS` and the two-station / HyD-strip licences, `confirm_within_m`, `width_evidence.py`, a station normal, any centreline rule |
| `clearance` | `clearance.py`, `carriageway_occupancy.py`, `clearance.LEVELS`, `ALONG_M` and the resolution constants, `surface.floor_default_m` or any widening, a disagreement between the two corridor instruments |
| `region` | `pipeline/region.py`, `surface_region.py`, `tools/carriageway_region.py`, the `carriageway_region` block (`seam_m`, `rail_tolerance_m`, `rail_opening_m`), islands, `opened` / `flare_m`, the level-0 floors, any new reader of `half_width_m` at level 0 |
| `surface` | `surface.py`: `_read_offside` / `_opposed_gaps` / `opposed_pair_bearing_deg`, stubs, clusters, caps and corridors, `_clamped_rails` and `deck_rim_m`, **any tool that reconstructs the drawn ribbon** (`offset_m`), road-surface, deck-height or ground changes |
| `deck` | An off-grade ribbon (`floor_by_elevation_level`, `floor_on_structure_m`), `_deck_heights`, `_descend`, `_lifted_heights`, `touchdown_max_grade_pct`, `deck.steep_descents` |
| `ground_clearance` | `ground_clearance.py`'s structure half, `structure_class`, `BUMPER_LOW_M` / `BUMPER_HIGH_M`, anything that carves, `pipeline/press.py`, `pipeline/footing.py`, `pipeline/approach.py`, the `roads.approach` block, `buildings.ground_press`, `buildings.ground_sink_m`, a bore open at both ends (`through_bores.py`, `_grade_bores`, `bore_headroom_m`, `areas(mouths=)`) |
| `kerbside` | `pipeline/kerbside.py`, the `NSR` block, `painted_vehicle_types`, `kinds` |
| `tramway` | `pipeline/tramway.py`, the `tramway` block |
| `busroutes` | `pipeline/busroutes.py`, the `bus_routes` block, `tools/bus_legs.py`, `bus_routes.gd`, the routed fleet in `traffic_system.gd` (`buses`, `dwell_*`, `*_liveries`), `RoadRouter.goal_tree` |
| `trams` | `pipeline/tramlines.py`, `tramway.lines`, `tram_lines.gd`, `tram_system.gd`, `trams.tres`, `verify_trams.gd`, the bell (`make_tram_bell.py`) |
| `railings` | `pipeline/railings.py`, the `railings` block, `railings.gdshader`, a railing class's `.tres` |
| `signs` | `pipeline/signs.py`, `sign_glyphs.py`, `sign_text.py`, the `signs` block (`outset_m`, `max_shift_m`, `faces`, `faces_against_traffic`, `colours`, `text*`), the signs atlas, and the removed `P3-17` signal layer |
| `arrows` | `pipeline/arrows.py`, the `arrows` block, the glyph table, `marking_paint.gdshader` |
| `roadmarks` | `pipeline/roadmarks.py`, a bore's carried lines (`roadmark_bores.py`, `through_bores:`, `Q352`), the `road_marks` block (`more_layers`, `marks:`, `broken_line`, `divides_flows`, `axis` — `oblique` included — `chevron_width_m` / `chevron_turn_deg`, `opposed_join_mark`), `draw_lane_lines` / `draw_centre_line` / `draw_pair_join`, `marking_paint.gdshader` |
| `carve` | `pipeline/carve.py`, the `carve` block, which edges are carved |
| `crossings` | `pipeline/crossings.py`, the `crossings` block (`line_types`, `zebra`, `lift_m`, `max_stripe_width_m`), which paint a crossing takes |
| `stopmarks` | `pipeline/stopmarks.py`, the `stop_marks` block (`marks:`, `legend_stroke_m`, `symbols`, `turn_deg`), the stop and stand paint's glyphs |
| `roadtext` | `pipeline/roadtext.py`, the `road_text` block (`font_*`, `flatten_em`, `line_gap_em`, `refused`, `bearing_tolerance_deg`), the `noto_sans_hk` source, `verify_roadtext.gd` |
| `planters` | `pipeline/planters.py`, the `planters` block, `planters.tres`, `verify_planters.gd`, the carriageway region or the tiles' walls a bed is cut by |
| `stops` | `pipeline/stops.py`, the `stops` block (flags, the tram shelter), `verify_stops.gd`, where `bus_routes.json` / `fares.json` / `tram_lines.json` put a stop |
| `boxjunctions` | `pipeline/boxjunctions.py`, the `boxjunctions` block, the drawn ribbon's extent, any painted layer's height or `lift_m`, `DrawnSurface` |
| `hud` | `hud.gd`, `hud_layout.tres`, `hud_style.tres`, `wrong_way_monitor.gd`, `wrong_way.tres`, `street_plate.json`, the bundled font, any new region's street names, the start menu (`start_menu.gd`, `menu.tres`, `menu_text.json`, `settings.gd`, `main.gd`'s park / resume) |
| `lamps` | `pipeline/lamps.py`, the `lamps` block, a bore's lights (`borelights.py`, `bore_lights.gd`, `bore_pool.gdshader`, `Q352`) |
| `trees` | `pipeline/trees.py`, the `trees` block, `trees.tres`, the trunk colliders (`city_layer._stand_trunks`) |
| `fence` | `pipeline/fence.py`, the `clearance` or `fence` blocks (`clipped_within_m` included), `RoadGraph`'s car bar |
| `join` | `join.reach_m`, `Config.neighbours` / `read_*`, a region's `bounds`, who owns a crossing road |
| `fares` | `fare_system.gd`, `fare_meter.gd`, `fare.gd`, `tariff.tres` (TD's numbers, cited), `fares.tres` (ours), the pools, the allowance, the tip, `verify_fares.gd` |
| `router` | `road_router.gd`, `RoadGraph`'s `from` / `to` / turn bans / `plan_length_of`, `tools/reachability.py`, a profile's rules or bar, anything that consumes a route |
| `tiles` | Colliders (`collision_cell_m`, `_collider`, `_road_collider`) and occluders (`occluder_cell_m`, `use_occlusion_culling`), any tile reader |
| `parked` | `pipeline/parked.py`, the `parked` block, `tools/make_parked.py` and the committed `parked.glb`, `parked_layer.gd` / `parked_roster.gd`, `parked.tres`, `near_miss.gd` and the near-miss bars in `skills.tres` |
| `signals` | `pipeline/signals.py`, the `signals` block, `surface.py`'s `junctions` key, `roadmarks.transverse_host`, `signal_controller.gd` / `signal_plan.gd`, `signal_plan.tres`, `verify_signals.gd` |
| `traffic` | `traffic_system.gd`, `traffic_priority.gd`, `traffic.tres`, `verify_traffic.gd` |
| `audio` | `tools/make_vehicle_sounds.py`, `make_bgm.py` and the other sound scripts, the music (`music.tres`, `drive_music.gd`), `game/assets/authored/audio/`, `taxi_audio.gd` / `taxi_audio.tres`, the bus layout, any level or loop |
| `backdrop` | `pipeline/backdrop.py`, the `backdrop` block (`sea_reach_m`, `triangle_cap`, `min_height_m`, `ground_close_m`, `bands`), a `far_only` region, `backdrop.tres`, `far_view.tres`, `far_shore.gdshaderinc`, the drive camera's `far`, `verify_backdrop.gd`, `regions.json`'s `far` |
| `basemap` | `pipeline/basemap.py`, `pipeline/shore.py`, the `basemap` block (`seal_m`, `water_level_m`, `seabed_m`, `shoreline.hard_types`, `quay_material`, `land_*`, `water_material`, `park_material`), `shore.cut_sea` and `buildings.paint_parks`, `water.tres`, `harbour_land.tres`, the `Water` node |
| `paths` | `pipeline/paths.py`, the `paths` block (`widths_m`, `lift_m`, `sag_m`, `max_grade_pct`, `kerb_clear_m`), `materials.path_edging`, `paths.tres`, `verify_paths.gd`, the ground or the carriageway region a line is cut by |
| `signboards` | `pipeline/signboards.py`, `signboard_text.py`, the `signboards` block (`mounts`, `palette`, `facing_weight_m`, `road_base_m`, `text:`), `tools/signboard_colour.py`, `signboards*.gdshader` / `.tres`, `verify_signboards.gd`, the shipped walls a board snaps to |
| `direction_signs` | `pipeline/direction_signs.py`, the `direction_signs` block (`drawing_units_per_m`, the fill, `clearance_m`, `leg_*`, `deck_depth_m`), `direction_signs_face.tres`, `verify_direction_signs.gd`, the decks and the drawn asphalt a gantry stands by |

## Measured shut — do not re-propose

Each of these was built or measured and refused; the rule file and the `Q` hold the numbers. Several
read like inconsistencies and are not — "restoring consistency" is how most of them broke before.

- **No centreline-shift rule** (`Q19` candidate 1, refuted: clears 0 edges) — `carriageway`.
- **No junction-opening gate on the ray survey** (`Q127`), and **no polygonising the line
  publishers' kerbs** where HyD is silent (`Q129`: rails, not faces) — `carriageway`, `region`.
- **No area cap for islands, and `seam_m` is not raised to clear a pinch** (`Q131`) — `region`.
- **No angle-free opposed-pair rule** (mutual kerb burial, `Q117`), **no free search radius**
  (`Q72`), and **no kerb-line corner rule for caps** (`Q104`) — `surface`.
- **`draw_lane_lines`, `draw_centre_line` and `draw_pair_join` stay off** (`Q132`, `Q125`), and a
  longitudinal mark is **not sampled from its host's own edge** (`Q118`) — `roadmarks`.
- **No vertical term in the `clearance:` block** (`P3-29` built and withdrew it), and **`is_passable`
  and `fits_car` are two bars, never merged** (`Q19`) — `fence`.
- **The survey is not extended off-grade; a deck is a ceiling on `lanes` and paint, never a source of
  a count or a `width_m`** (`Q103`, `Q105`, `Q114`) — `deck`, `lanes`.
- **A territory is a share, never a `width_m`, a corridor or a carriageway** (`Q57`), and the kerb is
  **not** `roadsurface.json`'s per-vertex `corridor_*` (built, measured, withdrawn, `Q133`) —
  `region`, `surface`.
- **A burial is never answered by raising `lift_m`**, a residual never by widening a carve prism, a
  colour never by widening its `bounds:` — `boxjunctions`, `carve`, `facade`.
- **No `arms_against_kerb`, "placed minus drawn" or "stations on deck after the clamp" counter** —
  each reads 0 by construction (`Q72`, `Q58`). A counter is tested by whether a reachable
  configuration moves it; mutation-check it rather than reading its value.
- A fence has **no opacity dial**, and the signal layer comes back as a **port**, not a
  re-declared block (`Q77`) — `railings`, `signs`. (The unlit lantern left this list on the user's
  instruction: `Q160` lights it at night.)
- **Night is one rig blending, never two cross-fading, and `exposure_anchor` does not move with the
  hour** (`Q160`) — `facade`. A lit layer multiplies the rig's `night_lights`; nothing lights by day.
