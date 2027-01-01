# region.tscn

One region's content, placed once per synced region by `CityRegions` (`P5-9c`), which sets each
node's `region` before it enters the tree. Everything is authored in the region's frame, so the
one translation on the region node places it. Both `city_drive.tscn` and `city_preview.tscn`
instance this, so `verify_city.gd` holds this file against `generated_layer.gd`'s table.

No tiles here: the drive streams them (`CityStreamer`) and the preview loads every one
(`tile_preview.gd`), so `CityRegions` adds them as the first child.

A layer whose region publishes nothing for it stays empty. Each `city_layer.gd` node prints its
collider count: none of the generated meshes carries a collider (`Q74`); what collides is listed
below.

- `Water`: the basemap's sea as one flat mesh at mean sea level (`water.glb`). No collider: a car
  that leaves the quay lands on the sunk ground under the plane (`pipeline/buildings.py` sinks
  terrain inside the sea to `basemap.seabed_m`) and `drive_level.gd` pulls it back to the nearest
  road (`drown_depth_m`).
- `Tramway` (`P3-14`): a separate mesh at the position iB1000 publishes, which `Q58` measured is
  not on the drawn carriageway. No collider: a 30 mm rail is a kerb with no point.
- `Arrows` (`P3-15`): one draw call per glyph, stood by `arrows_placements.json` (`P5-4`).
  Separate geometry because drawn on the surface they would sit under `road_markings.tres`'s
  junction fade. No collider: a step every vehicle crosses at speed. The same holds for the three
  paint layers below.
- `BoxJunctions` (`P3-18`): the published yellow boxes, drawn over the junction caps.
- `Crossings` (`P3-35g2`): pedestrian-crossing stripes, one mesh per paint (signal yellow, zebra
  white).
- `RoadMarks` (`P3-23`): the published line marks. Lifted 16 mm, a millimetre over the arrows.
- `PaintMerge` (`Q285`): joins the paint layers above whose cell meshes share a material and a
  cell, one draw where there were up to three (`GeneratedLayer.merges`). After the paint nodes on
  purpose: it reads them once they are built, so it must be ready after them.
- `Railings` (`P3-19`): one panel per class tiled by `railings_placements.json` (`P5-5`), standing
  on the kerb the ribbon drew. `collides = true` (`Q159`, the user's call): a box body per panel,
  the panel's own extent, so a bumper stops flat. `false` is the off switch. `breakaway = true`
  (`Q373`, the user's ask): a panel of the pedestrian railing hit at `break_kph` or more falls
  flat, and the `barriers` and `bollards` classes stay walls, having no row in `breakaway.tres`'
  `panels_kg`. Off, every panel is the wall it was.
- `Lamps` (`P3-26`): the published lamp posts on the drawn kerb. `posts = true` (`Q191`, the
  user's call): an upright cylinder up each column (`PropBatch.post_of`), nothing for the arm or
  lantern, one static body per plan cell. `false` is the off switch. `breakaway = true` (`Q288`,
  the user's ask): a hit at `breakaway.tres`' `break_kph` or more knocks a column down, its pool
  of light with it, and the lantern goes out as it falls. Off, every column is the wall it was.
- `Trees` (`P3-77`, `Q171`): HyD's and LCSD's inventories as four library kinds scaled to each
  tree's height. `trunks = true` (the user's call): a cylinder of the trunk's radius up to the
  crown's base, one static body per plan cell holding a shape per tree. Never a body per tree:
  Jolt's `max_bodies` is 10,240 and the railings hold most of it. `collides` stays off: its box is
  the whole tree, crown included.
- `Signs` (`P3-16`): the published signs on the poles TD surveyed. `posts = true` (`Q191`): a
  cylinder up every `pole` placement, none under a face. Not in `prop_cells.tres`, so one body a
  region. `breakaway = true` (`Q288`): a pole breaks as a column does, and its faces, joined to it
  by plan position, fall with it.
- `Backdrop` (`P3-100`, `Q249`): the region's far version — its skyline, its ground and the water
  round it, two draws — what another region sees of it. Past the camera's far plane by its
  material and skipped nearer than the plane (`tuning/backdrop.md`), so the node lifts the
  engine's cull off it and hides it itself past `far_view.tres`'s reach. `CityRegions` stands this
  node alone for a region synced for its far version only. No body, no shadow.
- `Planters` (`P3-98`, `Q247`): HyD's roadside planter walls and the beds they close, one merged
  mesh. The one layer here whose `.glb` brings its own body: `planters_collision-colonly`, the
  walls alone, so a car hits a planter and passes through nothing but the hedge above it. No
  export flag: the collider is the asset's, not the placer's.
- `Paths` (`P3-101`, `Q250`): the topographic map's pavement margins and footpaths as ribbons on
  the ground, a mesh a 300 m cell. No body and no shadow, on the road paint's terms.
- `Signboards` (`P3-103`, `Q260`): the Buildings Department's signboards, boxes on the walls the
  tiles draw, a mesh a 300 m cell. No body; they cast shadows.
- `Stops` (`P3-94`, `Q242`): the authored flags and tram shelters at published stops.
  `posts = true`: a cylinder up every `pole` and every shelter post (`tram_post`), none under a
  flag or a shelter's roof. Not in `prop_cells.tres`.
- `Landmarks` (`landmarks.gd`, `P3-6`): the authored heroes from `landmarks.json`. Beside the
  tiles, not streamed: a hero is always resident.
- `Fence` (`fence.gd`, `P3-29`): the barriers from `fence.json`. Not optional: `RoadGraph.fits_car`
  refuses some drivable edges, and `Q19` forbids a refusal the player cannot see. The barrier
  collides.
- `Parked` (`parked_layer.gd`, `P3-73`, `Q161`): the vehicles `parked_placements.json` stands from
  the authored `assets/authored/vehicles/parked.glb`, by the rig's clock hour (`parked.md`). Not a
  `city_layer` row: its library is committed, and it re-stands hidden cells as the hour moves. A
  box body per vehicle (`PropBatch.bodies`): a parked bus the car drives through is an invisible
  refusal, and the near miss (`P3-2a`) reads bodies.
