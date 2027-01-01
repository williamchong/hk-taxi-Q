# Data contract

The interface between ETL and game. Change both sides together and bump `schema_version` where a
consumer would be wrong to keep its old interpretation, not wherever bytes change. Positions are
game-space metres. Each reader holds a `SCHEMA_VERSION` constant matching the writer's.

| Document | Schema | Writer | Reader |
|---|---|---|---|
| `city.json` | 57 | `export.py` `CITY_SCHEMA` | `scripts/city/city_manifest.gd` |
| `roadgraph.json` | 15 | `roads.py` | `generated_road_graph.gd`, `road_graph.gd` |
| `fares.json` | 1 | `fares.py` | `generated_fares.gd` |
| `landmarks.json` | 2 | `export.py` (`export_shipped.py` `LANDMARKS_SCHEMA`) | `generated_landmarks.gd` |
| `fence.json` | 3 | `fence.py` | `generated_fence.gd` |
| `basemap.json` | 3 | `basemap.py` | `generated_basemap.gd`; `shore.py` and `buildings.py` in the ETL |
| `*_placements.json` | 1 | `placements.py` | `generated_placements.gd` |
| `signals_plan.json` | 1 | `signals.py` | `scripts/traffic/signal_plan.gd` |
| `tram_lines.json` | 1 | `tramlines.py` | `scripts/traffic/tram_lines.gd` |
| `bus_routes.json` | 1 | `busroutes.py` | `scripts/traffic/bus_routes.gd` |
| `regions.json` | 1 | `tools/sync_generated.sh` | `generated_regions.gd`; `far` lists the regions synced for their far version alone |
| `backdrop.json` | 2 | `backdrop.py` | `city_regions.gd`, for a region in `regions.json`'s `far`: its `city_offset` |

Not part of the contract: `roadsurface.json`, `carriageway_region.json`, `podiums.json` and the
per-stage reports (`buildings.json`, `clearance.json`, `signs.json`, …). The game reads none, and
`sync_generated.sh` copies only what the manifest names.

## `city.json` — manifest

```json
{
  "schema_version": 57, "city_id": "hong_kong", "region_id": "wan_chai",
  "source_crs": "EPSG:2326",
  "origin": { "easting": 835765.0, "northing": 816125.0, "elevation": 0.0 },
  "city_offset": [38379.0, 0.0, 32826.0],
  "bounds_game": { "min": [-32.0, -13.049, -73.571], "max": [1704.698, 378.532, 923.142] },
  "tile_size_m": 150,
  "tiles": [{ "id": "t_00_00", "lods": ["tiles/t_00_00_lod0.glb", "tiles/t_00_00_lod1.glb"],
              "aabb": [[8.37, 4.9, -16.6], [167.6, 70.8, 165.3]], "occluder": [true, true] }],
  "road_surface": [{ "id": "t_00_00", "file": "roads/t_00_00.glb", "aabb": [[], []] }],
  "carriageway": [{ "edge": 651, "half_width_m": [5.12, 4.32], "clear_width_m": [-1.0, 8.5],
                    "corridor_half_width_m": [7.4, 7.1], "corridor_offset_m": [2.1, 1.8],
                    "lanes_painted": 2, "trim_m": [5.4, 6.1], "stub": false }],
  "lane_width_m": 3.2, "car_width_m": 1.695,
  "landmark_assets": ["landmarks/hkcec.glb"], "taxi_licences": {},
  "road_graph": "roadgraph.json", "tramway": "tram.glb", "...": "one key per document or asset",
  "etl_version": "0.1.0", "generated_utc": "..."
}
```

- Required: `DOCUMENT_KEYS` (`road_graph`, `fares`, `landmarks`, `fence`, `basemap`) plus `tiles`,
  `road_surface`, `landmark_assets`, `bounds_game`. `fence` and `basemap` are written on every run;
  an empty document means nothing to draw, a missing one means the stage never ran.
- `OPTIONAL_ASSET_KEYS`, each nullable: `tramway`, `arrows`, `arrows_placements`, `boxjunctions`,
  `crossings`, `stopmarks`, `roadtext`, `stops`, `stops_placements`, `planters`, `paths`, `backdrop`, `lamps`, `lamps_placements`, `railings`, `railings_placements`, `signs`,
  `signs_text_atlas`, `signs_placements`, `roadmarks`, `water`, `parked_placements`, `trees`,
  `trees_placements`, `signals_plan`, `signal_heads_placements`, `tram_lines`, `bus_routes`,
  `signboards`, `signboards_text_atlas`, `direction_signs`, `direction_signs_text_atlas`. Null
  where the estate publishes no such layer or every feature failed the join; a stage names its
  asset from what it drew. `city_manifest.gd`'s `shipped()` mirrors the list in order.
- `taxi_licences` (`Q183`): each taxi licence's mesh in `parked.glb` to its share of the region's
  taxis; `{}` where no stand lies in the region. Never null.
- The game finds its files through the manifest only: an exported `res://` is a PCK that
  `DirAccess.get_files_at` will not enumerate.
- `bounds_game` is the union of the content, not the region rectangle (Wan Chai: 1650 × 1440 m
  declared since `Q360`, 2505 × 1598 m drawn with its neighbours' roads).
- `generated_utc` is the only field that differs between two builds of identical inputs.

`carriageway[]` — one row per edge, one value per station of that edge's `roadgraph.json` polyline.

- `half_width_m` is the drawn half-width, which the game cannot derive. It can equal `width_m / 2`
  (`Q95`): assert "not narrower", never "wider". `verify_road_graph.gd` treats a missing table as
  an error.
- A level-0 row is the edge's territory, its share of a carriageway several centrelines may share,
  not the road kerb to kerb (`Q129`). Those rows also carry `corridor_half_width_m` (half the
  kerb-to-kerb corridor `clear_width_m` is measured across), `corridor_offset_m` (that corridor's
  centre off the centreline, up to 7.71 m) and `lanes_painted`. `clear_width_m` can exceed
  `2 × half_width_m` there. Off-grade rows publish no corridor; `RoadGraph.corridor_half_width_of`
  falls back to the ribbon.
- `clear_width_m` (`Q51`): the widest continuous gap at that cross-section between 0.30 m and
  2.00 m above the deck. `-1.0` means no cross-section judged, never zero.
- `lane_width_m` and `car_width_m` are two bars over `clear_width_m`, never merged (`Q19`): traffic
  is routed on the first (`RoadGraph.is_passable`), the player is fenced at the second
  (`RoadGraph.fits_car`). `car_width_m` is null where no `clearance:` block is declared.
- `trim_m` is `[start, end]`, where each end's ribbon meets its junction cap. `stub` is true where
  both ends lie in one junction cluster; the traffic turns mouth to mouth and never drives a stub.
- Lane lines along a road are geometry in `roadmarks.glb`; `road_markings.tres` draws neither lane
  dashes nor a centre line (`Q132`). The two halves ship together.

### Tiles

`lods` is nearest-first, one file per tier of `buildings.lod_cell_sizes_m` (`[1.5, 4.0]`), with
per-class overrides in `class_lod_cell_sizes_m`. Classes are collapsed separately then merged: one
mesh, one material, one draw call, no texture.

- The ground is decimated before it is tiled (`Q25`); cutting first tears it.
- `tiles[].aabb` is the union of the tiers shipped and can exceed the tile (buildings are assigned
  whole, by centre). Cull and stream by `aabb`, never grid position.
- `game/tools/mesh_contract.gd` walks every shader uniform and fails on any `Texture`; a data map
  sampled by world position is an amendment to this contract.

| Attribute | Meaning |
|---|---|
| `COLOR_0.rgb` | Albedo, sRGB-encoded `uint8`; every consumer linearises it. Not one colour per object: a surveyed building's bands carry their own hue (`Q197`) |
| `COLOR_0.a` | The podium line (`Q195`), constant per source object: codes 1–254 are metres above the object's base in 0.5 m steps (`buildings.PODIUM_STEP_M`); 255 is no line, and the shader reads 0 as no line too. Not opacity: enabling transparency on a tile renders lined buildings see-through |
| `TEXCOORD_0.x` | Metres along the wall, by the world axis the normal picks (`buildings.along_m`) |
| `TEXCOORD_0.y` | Metres above that source object's own base |
| `TEXCOORD_1.x` | `floor()` is `SurfaceClass + 8 × material`: the class in the low three bits (0 façade, 1 ground, 2 structure), and above it a listed façade's material (`Q371`, `facade.material_code`): `FacadeClass` in two bits (1 glass, 2 metal), then `whole`. 0 off the list. `fract()` a per-object phase in 1/256 steps |
| `TEXCOORD_1.y` | The object row: an integer indexing the mesh `extras` table |
| Mesh `extras` | `{"objects": [{"id", "class", "aabb"}, …]}`, one row per source object in the tier. Read by `building_index.gd` (`object_at`); `ROW_SLACK_M` is 8 m. Custom `_` vertex attributes are dropped by the importer |
| Material name | `city_facade` → `tuning/city_facade.tres`. The name is the contract; `generated_scene_import.gd` dispatches on it |

- ETL material name, import script and shader must agree; a broken link fails silently to flat
  vertex colour. Codec constants are contract, never in the city yaml.
- `meshes/light_baking = 2` makes the importer overwrite `TEXCOORD_1` with its own UV2; tiles ship
  `= 1`. `verify_tiles.gd` asserts both.

**Collider.** Only tier 0 collides, through its own primitive `<tile_id>_collision-colonly`,
imported as a mesh-less `StaticBody3D`. Decimated at `buildings.collision_cell_m` (1.5 m, equal to
tier 0 today). Every class collides, the ground included; `buildings.ground_sink_m` (0.20) drops the
ground under the kerb, and `press` lowers what still stands above the level-0 road and walls the
cut (`Q350`; `buildings.json` `ground_pressed`), stands a structure wall that hangs up to
`ground_press.footing_max_m` over that road on it (`Q358`) and one up to `footing_ground_m` over the
ground beside it on that (`Q366`), a building's wall from `footing_facade_min_m` up the same (`Q367`), and stands a roof and walls round a bore open at
both ends (`Q351`; `bores_roofed`). Helper primitives (collider, occluder, the road chunk's collider) ship
`POSITION`, indices and `TEXCOORD_1` and no `NORMAL`.

**Occluder.** A tier may ship `<tile_id>_occluder-occonly` → `OccluderInstance3D`.
`buildings.occluder_cell_m` is a list parallel to the tiers (`[4.0, 4.0]`; `null` for none), built
from `occluder_classes` (`BUILDING`, `INFRASTRUCTURE`). `city.json`'s `occluder` is parallel to
`lods`. It costs +10.3% of PCK and culls per instance (tile, road chunk, `MultiMesh`); handset CPU
cost is unmeasured (`Q122`).

The carve (`P3-28`, `P3-51`) cuts the render mesh, collider and occluder alike.

**Colour.** `COLOR_0` is sRGB and every consumer linearises it (`Q27`): each shader takes
`vertex_srgb_to_linear` from `assets/shaders/colour.gdshaderinc`, and `generated_scene_import.gd`
sets the `BaseMaterial3D` flags for anything that names no shader. Skipping it gives a pale city
with no error; measure with `tools/frame_stats.py`. A layer is a parameterisation, not a shader
(`Q71`): arrows, boxes and road marks share `marking_paint.gdshader`; railing classes share
`railings.gdshader`; lamps ride `signs.gdshader`.

## `roadgraph.json` — drivable network

```json
{
  "schema_version": 15,
  "nodes": [{ "id": 1, "pos": [120.5, 4.0, 300.2], "kind": "junction" }],
  "edges": [{
    "id": 1, "source_id": 4021, "run": 0, "from": 1, "to": 2,
    "polyline": [[120.5, 4.0, 300.2], [180.0, 4.1, 305.0]],
    "on_structure": [false, false], "structure_bounded": [false, false],
    "direction": "both", "lanes": 3, "lanes_source": "measured", "lanes_forward": 2,
    "width_m": 11.0, "width_source": "two_way_span",
    "width_publisher": "hyd_pavement+ib1000", "width_confirmed_by": "",
    "speed_limit_kph": 50, "bus_lane": false, "tram_tracks": false, "elevation_level": 0,
    "road_name": { "en": "Gloucester Road", "zh": "告士打道" }, "street_class": "main",
    "kerbside": [{ "side": "near", "from_m": 12.4, "to_m": 88.1, "kind": "double" }]
  }],
  "foreign_edges": [{ "id": 7, "source_id": 5310, "run": 0, "foreign": "causeway_bay" }],
  "turn_restrictions": [{ "from_edge": 1, "via_node": 2, "to_edge": 5 }]
}
```

| Field | Meaning |
|---|---|
| `id`, `source_id`, `run` | `id` is a per-region ordinal with gaps: never index `edges` by position. `(source_id, run)` is the identity across regions (`Q116`). A tunnel's open approach is a second edge of its feature, at level 0, on a run past the ones the clip made (`Q359`) |
| `closed` | Present and `true` on a street that ends at a barrier, a tunnel's open approach (`Q359`), or one `roads.players_alone` lists (`Q376`): drawn, collided and found under the player (`is_drivable`), and routable (`is_routable`) to the player's guide alone, so to no traffic; the ETL gives it no parked vehicle, fare or bus route. Absent otherwise |
| `direction` | `both` or `forward` only; the polyline runs the legal way |
| `turn_restrictions` | Edge `id`s; an arm may name a `foreign_edges` entry |
| `speed_limit_kph` | `SPEED_LIMIT` joined on `ROUTE_ID`, else the city default |
| `bus_lane`, `tram_tracks` | `BUS_ONLY_LANE` join; `tram_tracks` is a hand-authored street list in config |
| `lanes`, `lanes_source` | Bracketed off the measured width against a 3.0–3.65 m lane, never divided by `lane_width_m` (`Q94`). Sources: `measured`, `arrows`, `arrows_unmeasured` (`Q130`), `deck_capped`, `authored`. Can be 1 (`Q114`); the driving-line floor is `RoadGraph.LANE_FLOOR`. Moves no geometry. `.claude/rules/lanes.md` |
| `lanes_forward` | Lanes carrying the edge's own direction (`Q126`): `lanes` on a one-way; on a two-way the split a row of arrows states, half where even and unstated, `null` where odd and unsplit |
| `width_m`, `width_source`, `width_publisher`, `width_confirmed_by` | The street, never the ribbon (`Q95`, `Q128`). `width_m != lanes × lane_width_m`. Treat the source set as open. `width_publisher` is the set of publishers used, joined on `+`. `.claude/rules/carriageway.md` |
| `elevation_level` | An ordinal (−1/0/1), never a height |
| `polyline`, `pos` | `y` from ground level; an off-grade edge's `y` is sampled from the sheets' structure, ramped down where it stops short (`Q90`) |
| `on_structure` | Per vertex: that station's height came from sampled structure |
| `structure_bounded` | Per vertex: structure stands beside the carriageway. Not derivable from `on_structure` |
| `road_name` | `STREET_ENAME` / `STREET_CNAME`; either may be null |
| `street_class` | `main`, `minor` or null, from iB1000 `StreetCentreLines`; the minimap's main roads |
| `kerbside` | No-stopping runs per kerb (`Q54`): `side` `near` (`U = 0`) or `off`; `from_m` / `to_m` along this polyline, so a consumer on the trimmed ribbon subtracts the start trim; `kind` `double` (24 h) or `single`. Ordered and disjoint per side |
| `foreign_edges` | Neighbour-owned runs with `foreign: <owner>` and the authored width; drawn by nothing. A crossing feature is owned by the region whose `bounds` contain its travel-start vertex. `nodes` includes their far ends. A merged graph carries the copies whose owner is not yet in the merge (`Q311`) |

- Nodes form where centrelines share an endpoint, never where they cross in plan. `kind` is
  `junction` at degree ≥ 3, else `endpoint`.
- Geometry is clipped to the region and its declared neighbours (`Config.clip_extent`); `bounds` do
  not move (`Q10`).

## `roads/<tile>.glb` — the drivable surface

One mesh per tile of the building grid, built by `surface.py`, streamed by `aabb` like a tile.
`pipeline.surface.read_surface` merges the chunks back for graders.

| Property | Value |
|---|---|
| Meshes | `road_surface` (one draw call) and `road_surface_collision-colonly` (the ribbon's triangles, kerb riser included; kerbs are mountable) |
| Attributes | `POSITION`, `NORMAL`, `COLOR_0`, `TEXCOORD_0`, `TEXCOORD_1`; no texture |
| `TEXCOORD_0` | U is a lane coordinate, 0 at the nearside kerb line and `lanes` at the offside; V is metres along. Caps carry `(0, 0)` |
| `TEXCOORD_1.x` | Packed marking state, constant per edge: `class + 4·lanes + 64·direction + 256·bus_lane + 512·tram_tracks + 1024·offside_kerb + 2048·centre + 131072·kerb_near + 524288·kerb_off + 2097152·lanes_forward`. `class`: 0 carriageway, 1 kerb, 2 cap. `lanes` 1–15. `direction`: 1 both, 2 forward. `centre` (6 bits): sixteenths of a lane beyond the centreline where an opposed pair's flows meet, 0 = not a pair. `kerb_*` (2 bits): 0 absent, 1 unrestricted, 2 single, 3 double. `lanes_forward` (2 bits): 0 = not said. **The channel is full** (max 2²³ − 1, the limit of exact float32 rounding); the next field needs another channel |
| `TEXCOORD_1.y` | The edge's drawn length in metres after trims; caps 0.0 |
| `COLOR_0.a` | Where the kerbside restriction applies: 0 or 255 per rail; not opacity |
| Material name | `road_markings` → `tuning/road_markings.tres` |

- The codec is mirrored as `MARKING_*` in `etl/pipeline/surface.py`,
  `assets/shaders/road_markings.gdshader` and `game/tools/verify_road_surface.gd`; this table is the
  tiebreak.
- Nearside is left of travel. `etl/tests/test_kerbside.py` asserts the sign.
- `TEXCOORD_0` cannot be drawn on alone: kerbs run past both ends of the lane range and a cap's
  `(0, 0)` is in range; read `class` and `lanes`. A U-lane is `2·half_width / lanes` on the ground.
- A junction cap is the convex hull of its arms' corners, per level; one cap may close a cluster of
  nodes joined by stubs. A cap overlaps its arms (p90 1.17 m); the shader's 6 m junction fade hides
  it, which is why painted layers are their own meshes (`Q53`).
- An owned run's far half past the region join rides in the last column's chunk, so a chunk `aabb`
  can reach past the region.

`roadsurface.json` (schema 12, ETL-only) carries what only `surface.py` knows, for stages drawn on
the road: `ribbons` (each strip's rails as drawn), `caps`, `carriageway[].kerb_hidden_m`,
`opposed_pairs`, `junctions` / `clusters`, `corridor_*`, `lanes_painted`, `areas`, `join`,
`cut_vertices`, `trim_m`. `drawnroad.py` and `DrawnSurface` are the readers.

## `fares.json` — pickup and dropoff nodes

`{schema_version: 1, city_id, region_id, nodes: [...], street: [...]}`. A node is `{id, pos, kind,
stand_category, name: {en, zh}, nearest_edge, edge_t, pickup, dropoff, place: {en, zh}}`; a street
spot is `{id, pos, kind: "street", nearest_edge, edge_t, side, pickup, dropoff, place}`.

- `kind` is `taxi_stand`, `pudo`, `poi` or `station_exit`; `stand_category` is null unless `taxi_stand`.
- `pos` is the kerbside where the passenger stands. The taxi stops at `nearest_edge`, `edge_t`
  (fraction of plan length). The snap considers level-0 edges only (`Q15`).
- `place` (`Q142`): the named building nearest `pos` within `fares.places.max_distance_m`; null
  where none. The HUD leads with it; `name` is the publisher's description of the kerb.
- `poi` is TD's tram stops: `name` null in both languages, `pickup` and `dropoff` both false.
- `station_exit` (`Q268`) is an MTR exit, named by its station and letter; `place` is the same
  name, and it is a drop-off only. Appended after the published points.
  It alone carries `exit: {station, letter}` (`Q269`): the table row's `en` and the publisher's
  letter or null, which `stops.py` letters the exit's sign from.
- Honour `pickup`: a quarter of published PUDO points are drop-off only.
- `street`: a kerb a passenger flags a cab at, every `fares.street.spacing_m` along a level-0 edge
  clear of junctions, no-stopping runs and bus lanes, beside a named building (`place` never null).
  Kept apart from `nodes` so stages reading published points never meet one.

## `fence.json` — where the player is fenced

`{schema_version: 3, city_id, region_id, asset, barriers: [{edge, node, position, facing}], …}`.
`asset` is the committed barrier prop; `barriers` close edges `fits_car` refuses, touchdowns and the
region's line. The other keys are the stage's counters. `Fence` stands them as one `MultiMesh`.
`.claude/rules/fence.md`.

## `tram_lines.json` — the tracks a tram runs (`Q176`)

`{schema_version: 1, city_id, region_id, tracks: [{id, points, next, open_start, open_end,
stops: [{id, s_m}], signals: [{edge, along, s_m}]}]}`.

`points` run in travel order. `next` is the tracks a tram may join, by index. `open_*` means the
track reaches the region's rectangle: the runtime joins it to a resident neighbour's, else a tram
appears or leaves there. `stops` and `signals` are metres along the track; a `signals` entry past
the length stands in the chord to `next`. `edge` is the region's own id, re-keyed through
`RoadGraph.edge_id_in`.

## `bus_routes.json` — the stops a bus or green minibus keeps to (`Q182`)

`{schema_version: 1, city_id, region_id, service_day, routes: [{key, route_id, bound, kind, name,
operator, per_hour (24 counts), stops: [{seq, stop_id, plan: [x, z], edge, t, along, side}]}]}`.

One row per route direction with a departure on `service_day`, holding only the stops inside this
region in `seq` order. `per_hour` is departures from the terminus per hour. `edge` is the region's
own id, or −1 where no road lies within `max_snap_m`; `side` is +1 nearside, −1 offside.
`BusRoutes` re-keys `edge`, joins the regions' rows by `key` and cuts a route where a `seq` is
missing. The path between stops is not here: `RoadRouter.goal_tree` finds it.

## `signals_plan.json` — the signalled junctions (`Q173`)

`{schema_version: 1, city_id, region_id, junctions: [{id, nodes, pos, stop_lines, heads, stages,
crossing, approaches: [{edge, along, stop_m, heading_deg, stage}]}]}`.

- `id` is the junction's lowest node id in its own region; `nodes` its stub cluster.
- `stop_lines` and `heads` are the two witnesses that signalled it; the engine reads neither.
- An approach is a level-0 edge entering from outside. `stop_m` is plan distance from the edge's
  start to its stop bar or crossing, else its drawn mouth, never past the mouth. `heading_deg`: 0
  is −z.
- `stage` is authored (`signals.axis_tolerance_deg`). `crossing` is true where every approach
  shares one axis; the controller then runs an all-red stage.
- Null in the manifest where the city declares no `signals:` block or stages nothing.

## Placements documents

A library `.glb` holds one mesh per kind, drawn at the origin; `<layer>_placements.json` stands
them. Entries are `{mesh, transform: {pos, rot_y_deg}}` (compass bearing) plus per-layer keys. The
game draws one `MultiMesh` per library mesh per `prop_cells.tres` cell (`Q115`). Shape, rounding
and writer are `pipeline/placements.py`'s.

| Document | Library | Extra keys |
|---|---|---|
| `arrows_placements.json` | `arrows.glb`, one glyph per `RM` code | `pitch_deg` |
| `signs_placements.json` | `signs.glb`: a mesh per face variant (mirrored boards are their own mesh), a unit `pole`, a `signs_text_<code>` quad per lettered code | `scale` (never negative) |
| `lamps_placements.json` | `lamps.glb`, one mesh per drawn kind; `rot_y_deg` is the arm's bearing | Top-level `pools` (`Q344`): the stands of refused columns, same entry shape with an optional `scale`, lit as a pool and never drawn. Top-level `bore_lights` (`Q352`), only where the region has a bore open at both ends: each light as `[x, y, z]`, a fitting's underside; no schema bump, a reader without it hangs none |
| `railings_placements.json` | `railings.glb`, one unit panel per class (`railings`, `bollards`, `barriers`) | `pitch_deg` |
| `trees_placements.json` | `trees.glb`: `broadleaf`, `palm`, `fan_palm`, `conifer` | `scale` (3 axes), `tint`, and a `trunks` table (radius and bare-trunk height per kind) |
| `parked_placements.json` | Committed `res://assets/authored/vehicles/parked.glb` (`tools/make_parked.py`) | `kind`, `source`, `hours` (`[from_h, to_h]` or null), `chance`, `edge` |
| `signal_heads_placements.json` | Committed `res://assets/authored/signals/heads.glb` (`tools/make_signal_heads.py`) | `junction`, `edge`, `along`, `stage`, `primary` |

The last two libraries are not in the bundle; the document's `library` names the `res://` path.
`SignalHeads` refuses an entry the plan does not hold at that junction and stage.

## Drawn layers

Every layer: no texture, and no collider in the `.glb` (a rail or a stop line would be a kerb with
no visible cause; the verify tool fails on one). Colliders are the placer's, set on the layer's
node in `region.tscn`: railings a box per placement (`collides`, `Q159`), lamp and sign posts
(`posts`, `Q191`), tree trunks. What lies on the road casts no shadow; of a sign only the pole does
(`GeneratedLayer.casts_shadow` / `shadow_meshes`). Each stage's rules are in its
`.claude/rules/<name>.md`; each stage's report (`<stage>.json`) is ETL-only.

| Asset | Material name → `.tres` | Attributes | Notes |
|---|---|---|---|
| `tram.glb` | `tramway` | `COLOR_0`; `TEXCOORD_0` (fraction across, metres along); `TEXCOORD_1` (class 0 bed / 1 rail, metres along) | A mesh per 300 m cell, `tramway_c<col>_r<row>` (`Q284`). Geometry, not ribbon paint: the rails are mostly off the ribbon (`Q58`). Cut at the region's rectangle. `TEXCOORD_1.y` duplicates `TEXCOORD_0.y` on purpose |
| `arrows.glb` | `arrows` | `POSITION`, `NORMAL` only | Rigid glyphs at `arrows.lift_m` 0.015. Colour lives in the `.tres` (`Q53`) |
| `boxjunctions.glb` | `boxjunctions` | `POSITION`, `NORMAL` | A mesh per 300 m cell; hatch at `lift_m` 0.012, border `border_lift_m` above |
| `crossings.glb` | `crossings_signal` (→ `boxjunctions.tres`), `crossings_zebra` (→ `roadmarks.tres`) | `POSITION`, `NORMAL` | A mesh per paint per 300 m cell, `<kind>_c<col>_r<row>`; `lift_m` 0.010, the lowest paint |
| `stopmarks.glb` | `stopmarks_white` (→ `roadmarks.tres`), `stopmarks_yellow` (→ `boxjunctions.tres`) | `POSITION`, `NORMAL` | Bus stop, stand and tram stop boxes and their legends (`Q242`), a mesh per paint per 300 m cell; `lift_m` 0.013 |
| `roadtext.glb` | `roadtext_white` (→ `roadmarks.tres`) | `POSITION`, `NORMAL` | TD's road lettering (`CENTRAL 中區`, `Q262`), Noto Sans HK's glyphs stretched into each filed rectangle, a mesh per 300 m cell; `lift_m` 0.013 |
| `stops.glb` | `signs` | `COLOR_0` | Authored flags and tram shelters at published stops (`Q242`), a library stood by `stops_placements.json`: `pole` (unit, scaled), `bus_stop`, `minibus_stop`, `tram_shelter` (the roof), `tram_post`. `pole` and `tram_post` take a collider |
| `roadmarks.glb` | `roadmarks` | `POSITION`, `NORMAL` | Stop, give-way and longitudinal lines (`Q132`), a mesh per 300 m cell, `lift_m` 0.016 (above the arrows on purpose). A transverse line's host is the road it crosses, not the nearest (`Q69`). The lines carried through a bore open at both ends are merged in last, counted in `roadmarks.json`'s `bores` block, which only such a region publishes (`Q352`) |
| `railings.glb` | the class id (mesh name and material name at once, `Q61`) | `TEXCOORD_0`: metres along the panel, metres above the deck | `cull_disabled`, so winding decides lighting; `facing_away` must be 0. Position is registered onto the drawn kerb (`Q60`) |
| `signs.glb` | `signs`; lettering on `signs_text` | `COLOR_0` (four-colour livery) | Position from the pole layer, facing derived per post then turned per plate (`Q62`, `Q72`). `cull_back`, each plate drawn twice. The lettering atlas ships as `signs_text.png` (`signs_text_atlas`), never embedded (`Q70`) |
| `lamps.glb` | `lamps` (on `signs.gdshader`) | `COLOR_0` | Registered outward onto the kerb, refused inside any ribbon (`Q78`). The lantern lights at night (`Q160`), with a pool under it (`lamp_pools.gd`) |
| `trees.glb` | `trees` (on `vertex_albedo.gdshader`) | `COLOR_0` | HyD and LCSD inventories only (`Q171`); refused in the carriageway, off the ground or under a deck |
| `planters.glb` | `planters` (on `vertex_albedo.gdshader`) | `COLOR_0` | HyD's planter walls and the beds they close (`Q247`), one merged mesh. Carries `planters_collision-colonly`, the walls alone — the one generated layer after the road with a body of its own |
| `paths.glb` | `paths` (on `vertex_albedo.gdshader`) | `COLOR_0` | iB1000 `CartoPedLine` pavement margins and footpaths as ribbons `lift_m` over the LOD0 ground (`Q250`), a mesh a 300 m cell. Cut back off the carriageway region, out of the sea and off ground steeper than `max_grade_pct`. No collider, no shadow |
| `water.glb` | `sea_water` → `water.tres`; the land on `harbour_land` → `harbour_land.tres` | `COLOR_0` | Mesh `water`: `basemap.json`'s `water` as one flat mesh at `water_level_m`, facing +Y. Mesh `harbour_land` (`Q250`), where the frame holds any: the land beside the sea that no region's tiles draw, flat at `land_level_m` with a face to `seabed_m` under its sea edge |
| `backdrop.glb` | `backdrop` → `backdrop.tres`; the far sea on `sea_water` → `water.tres` | `COLOR_0`; alpha 0 marks the far sea | The region's far version (`Q249`): mesh `backdrop` is its skyline on its ground, `backdrop_sea` the water round it (absent where there is none). Both stand past the camera's far plane and are drawn by `far_shore.gdshaderinc`'s depth squeeze, the skyline skipped nearer than the plane; no collider, no shadow. Every region ships one; a far-only region ships it with `backdrop.json` alone |

- `PaintMerge` joins the cell meshes of the layers `GeneratedLayer.merges` names that share a
  material and a cell into one mesh at load (`Q285`): `roadmarks.tres` and `boxjunctions.tres`
  each draw once a cell. Each `.glb` ships as above.
- Winding decides visibility under `cull_back`. Godot winds front faces clockwise and glTF
  counter-clockwise, so the engine-side and ETL-side tests have opposite signs, each pinned by a
  known triangle: `verify_mesh_contract.gd`'s `_check_winding` and `test_lamps.py`.
- The engine re-quantises an imported mesh to a 16-bit lattice over its own AABB; a triangle
  thinner than the lattice can flip and be culled. Stages shipping thin geometry drop slivers under
  two lattice cells (`boxjunctions.json`'s `slivers_dropped`, `import_quantum_m`).

## `basemap.json` — the harbour and the parks

`{schema_version: 3, city_id, region_id, water, parks, asset, water_level_m, shoreline, report}`.

- `water`, `parks`: triangles `[x0, z0, x1, z1, x2, z2]` in the region's plan metres, no winding.
  Sea is the frame cut along iB1000 `Shoreline`, sealed at `basemap.seal_m`; the sheets publish no
  sea polygon. Parks are iB1000 `Site` open-space codes, less the sea.
- `asset` is null where the frame held no sea. `water_level_m` is +1.3 mPD.
- `shoreline` (schema 3, `Q250`): `{hard, soft}`, the published lines as `[x0, z0, x1, z1, ...]`
  in plan metres — `hard` the types in `shoreline.hard_types` (sea wall, breakwater), `soft` the
  rest (high-water mark).
- The stage runs before `buildings`, which cuts the decimated ground along `water`'s edge
  (`shore.cut_sea`, `Q140`, `Q250`): the sea side drops to `basemap.seabed_m` (−3.0), and where
  the nearer `shoreline` line is `hard` a vertical face joins it to the land. The face is ground:
  part of the tile and of its collider, and its sheet's row in the object table has a box grown
  to hold it.
- Frames overlap across regions; the minimap draws each resident region's ground at its offset.

## `landmarks.json` — hero building placement

`{schema_version: 2, city_id, region_id, landmarks: [{id, asset, transform: {pos, rot_y_deg},
name: {en, zh}, replaces_source_ids, excluded_bounds, triangle_budget, afloat}]}`.

Written by `export.py` from the config's `landmarks:` block; placed by `scripts/city/landmarks.gd`.

- `replaces_source_ids`: building stems the ETL excludes from the tiles. `export.py --check` holds
  the set equal to what the building stage dropped.
- `excluded_bounds`: the AABB union of the excluded meshes; null where no stem was claimed.
- `transform.pos.y` is the base elevation; models are footprint-centred with `y = 0` at the base.
  `rot_y_deg` is a compass bearing; `generated_landmarks.gd::placement_of` is the one conversion.
- `triangle_budget`: 8,000 by default; a mesh-sourced hero pins its measured count.
- `afloat` (`Q254`): a hull moored at a pier, authored with no elevation. `pos.y` is
  `basemap.water_level_m`, the hull at rest; `landmarks.gd` stands a `moored.gd` node there and
  rocks the model under it on `tuning/moored.tres`. Still schema 2: a reader that ignores the flag
  places the hull right, only still.
- Two kinds, separated by licence (`LICENSING.md`). An authored hero (`central_plaza.glb`) is
  committed under `game/assets/authored/landmarks/` (CC BY-SA 4.0) and never in `shipped()`. A
  mesh-sourced hero (HKCEC) is the government mesh repainted by `pipeline/landmarks.py`: gitignored,
  listed under `landmark_assets`, `rot_y_deg` 0.

**The authored door** (`Q121`). The `landmarks:` block is how a DCC-authored `.glb` enters: metres,
Y-up, footprint-centred; Godot's node suffixes are honoured (`-col`); a material name in
`generated_scene_import.gd::SHADERS` takes that layer's `.tres`, any other keeps its PBR material; a
packed image is extracted on first import and committed with its `.import`. `verify_authored.gd`
grades it against `assets/authored/fixtures/dcc_roundtrip.glb` (`tools/make_dcc_fixture.py`).

**The vehicle door** (`Q124`). A car's shader payload is carried as material names, stamped at
import (`generated_scene_import.gd::vehicle_body`); `tools/make_vehicle.py` emits the same names.

- Slots: `vehicle_paint`, `_glass`, `_trim`, `_cabin`, `_cabin_dim`, `_plate` (`Q327`), `_lamp`, and
  `vehicle_lamp_{brake,reverse,indicator_left,indicator_right,sidelamp,headlamp,roofsign}`. The
  importer stamps `UV = (circuit, marker)` and merges all slots into one `vehicle_body` surface on
  `tuning/vehicle_body.tres`. An unknown `vehicle_…` slot is refused.
- The slot's base colour is baked into `COLOR_0` as sRGB. `COLOR_0.a` is a relief code (`Q232`),
  moved to `UV.y`'s fraction; 255 is flat.
- One object, origin at the ground centre, nose toward −z, no vertex shared between parts.
- A `MultiMesh` car carries its state in `INSTANCE_CUSTOM`: livery in `rgb`; `a` bit 0 apply
  livery, bit 1 running, bit 2 braking (`VehicleBodyBatch`).
