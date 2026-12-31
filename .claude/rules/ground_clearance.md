---
paths:
  - "tools/ground_clearance.py"
  - "etl/pipeline/press.py"
  - "etl/tests/test_press.py"
  - "etl/pipeline/footing.py"
  - "etl/tests/test_footing.py"
  - "etl/pipeline/through_bores.py"
  - "etl/tests/test_through_bores.py"
  - "etl/pipeline/approach.py"
  - "etl/tests/test_approach.py"
  - "etl/tests/test_ground_clearance.py"
---

# ground_clearance.py's structure half — before marking work done

- **`structure_above`, `Structure`, `--structure-within-m`, `buildings.structure_class`,
  `BUMPER_LOW_M`/`BUMPER_HIGH_M`, or anything that carves**: `tools/ground_clearance.py
  --generated <dir>`; paste the band table, the section-share line and the per-edge band table,
  before and after (`Q19`).
- **`pipeline/press.py`, `buildings.ground_press`, `buildings.ground_sink_m`** (`Q350`): the same
  tool on every resident region, before and after — the two share lines, the edges past
  suspension travel, the worst edges — plus the stage's own line (finest-tier vertices, wall
  metres), a frame at a tunnel mouth and a drive down a ramp. It re-emits tiles, so it owes
  `clearance` and `verify_tiles` too. A piece that would stand over the road between its corners
  is cut into `cell_m` cells, and one over a step in the road goes under the lower (`Q360`:
  a ramp in a cutting inside one outline; `central` at 2, 3 and 4 m cells reads the same 29
  edges for +3.9, +1.8 and +1.1 % vertices). Measured shut: pressing ground already under the road
  (+43 % vertices), and cutting along the outline unclosed (82 km of wall). A run after the road
  moved cannot raise what was pressed: rebuild from `buildings`.
- **`pipeline/footing.py`, `ground_press.footing_max_m`** (`Q358`): the press stage's `structure
  walls stood on the road` line on every resident region, the list of files that moved against
  the build before (finest-tier tiles and the two manifests, nothing else), and a side frame of
  a ramp wall, HARCOURT ROAD's `e531` first. Beside the road a foot is stood on the tile's own
  ground up to `footing_ground_m`, a slab's edge included (`Q366`): owes a frame of the Golden
  Bauhinia's base from EXPO DRIVE EAST, and `planters` moves with it. A building's foot from
  `footing_facade_min_m` up is stood there too (`Q367`): owes the line's building metres, a
  frame from the ground of the kiosk at 834649 E 815986 N in `central`, and the two station
  exit signs and the signboards that hang on a wall it reached (`stops`, `signboards`).
  Measured shut: standing buildings from `wall_min_m` (20.4 km of foot in Causeway Bay against 4.6, for its
  0.40 m class). A foot is an open edge, so
  a plan coordinate that rounds apart from its wall's leaves the skirt's top open and a second
  run stands it again: `test_a_second_run_finds_nothing`.
- **A bore open at both ends** (`pipeline/through_bores.py`, `Tube`, `_grade_bores`,
  `ground_press.bore_headroom_m`
  and `bore_taper_m`, `surface_region.areas(mouths=)`; `Q351`): the roads and press
  stages' `bores open at both ends` lines, `clearance.json`'s width on each bore, the `carve`,
  `off-grade` and `fence` batteries, and a drive through every bore at full throttle
  with no steering, traffic off and then on — a car scraping the side is what finds a notch,
  and traffic is what puts it against the wall. Each of these stopped it
  dead: a wall the cut stood across a mouth, a mouth both reached past and capped, a cap apiece
  for two bores at one portal, a ramp drawn narrower than its bore (`bore_taper_m`), and a taper
  cut off the rails between two bores side by side. The exception is by edge: `clearance.LEVELS` and
  `fence.touchdown_levels` do not move, and a tool walking one level passes `bores=False`.
- **A tunnel's open approach** (`pipeline/approach.py`, the `roads.approach` block; `Q359`): the
  roads stage's `tunnel approaches cut off their bore` line on every resident region, the list
  of edges that moved in `roadgraph.json` on BOTH regions a cut road crosses (same cut, same
  heights; `join`'s `foreign copies ... 0 unmatched`), `fence.json`'s row at the cut, the
  `off-grade`, `carve` and `fence` batteries, a frame down the cutting and a drive into the
  barrier. The street is a new id at the END of `edges` and a run past the clip's; the bore
  keeps its id. The street is `closed`: drawn, collided and found under the player, and given to no router
  profile but the player's, nor to `parked`, `fares`, `busroutes` or `reachability.py`, so its own region's seeded
  drives do not move. A mouth is asked of the plan, never of the kept edges: the street at it can be
  wholly the neighbour's. `barrier_room_m` must stay over `fence.inset_m`, or the row stands
  inside the headwall (`test_it_loads`).
- Structure is a second class over the same walk and is never pooled with the ground (`Q57`):
  proud ground is the sink's problem (`Q24`), proud structure is a wall in the carriageway. Only
  the ground half gates; `--accept-share` and `--accept-edges-over-travel` do not apply to
  structure.
- `structure_above` takes the lowest face strictly above the road. The terrain rule (nearest
  height) reads a flyover's deck top as +13.27 m proud on 210 of 737 edges. Nearest and highest
  both delete the finding; both have a mutation-checked test.
- Absence is the normal answer (92.8% of cells have no structure), so there is no coverage gate.
- The band is the finding. Anything past `BUMPER_LOW_M` is already `carriageway_occupancy`'s
  population; do not sum the two.
- Sweep `--structure-within-m`: the band is flat over 0.50–8.00 m while the row above it runs
  382 → 21,289.
- A carve moves structure to the carriageway edge, which is what this measures.
- `optional_structure_faces` degrades to an empty index so this half cannot abort the ground gate
  on a region with no `structure_class`. Do not replace it with a direct `structure_faces` call.
- `Structure.observe` owns the four-way decode and `check` grades it; keep the decode out of
  `survey`'s loop.
- `BUMPER_*` are imported from `pipeline.clearance` on purpose; no second import follows.
