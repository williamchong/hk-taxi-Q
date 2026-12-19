---
paths:
  - "tools/lane_paint.py"
  - "etl/tests/test_lane_paint.py"
  - "etl/pipeline/carriageway.py"
  - "game/scripts/city/road_graph.gd"
  - "game/assets/shaders/road_markings.gdshader"
---

# Lane counts and the painted lane — before marking work done

- **Anything that moves `lanes`, `lanes_source`, `LANE_FLOOR`, `_ROW_MIN`, `_deck_lane_ceiling` or
  the drawn ribbon's width**: `tools/battery.py lanes --region <r> --before <root>`
  (`lane_paint.py --sweep`). It asks whether the strip the markings shader paints is wide enough
  to be a lane — a quotient neither `carriageway.py` nor `surface.py` can see (`Q114`). It reads
  the synced bundle, grades and exits 0.
  - The bar is config (`--min-lane-m`, default TPDM's 3.00 m from `width_bounds.lane_m`): quote it
    and sweep it.
  - Edges, vertices and metres are three readings. Its distribution is min/p1/p10/p50 on purpose,
    and its verdict has three states.
- The floor under `lanes` is `LANE_FLOOR` in `RoadGraph.lane_offset`, not in the ETL: the driving
  line needs two, but `road_markings.gdshader` cuts the ribbon into `lanes` strips and a floored
  count paints a lane that is not there. `_ROW_MIN` is not tied to it — at 1, a single arrow
  becomes a lane count.
- Off-grade the deck is a ceiling on `lanes`, never a source (`Q107`, `Q114`): the rule only
  lowers. Edges authored below their ceiling do not move.
- A lane count moves no geometry: `roads.glb` is byte-identical but for
  `TEXCOORD_0`/`TEXCOORD_1`, and `carriageway[]`, `roadsurface.json`, `clearance.json` and the
  tiles are byte-identical. `arrows_placements.json` may move, so the arrows' counters are owed.
- Evidence is a frame: force a re-import and shoot until a hash repeats, each side.
- Measured shut (`Q127`, `P3-35g4`): no lane count off TD's lane lines. From the centreline it
  agrees 24%; hosted on the edge's own ribbon (`width_evidence.hosted_count`) 79% / 69% against
  `measured` and 85% / 88% against `arrows`, short of the high-80s bar set beforehand. Do not
  sweep its rail clearance to reach the bar (`Q72`). Reading the disagreeing edges one by one is
  what would reopen it.

## `lanes` — what the number is

- **`lanes`** (`Q94`): bracketed off the width against TPDM 4.3.9.8's 3.0–3.65 m lane, **never**
  divided by `lane_width_m` (the instrument would agree with the constant under test).
  Ambiguous edges keep the authored count; `lanes_source` says which. ⚠️ A lane count moves no
  geometry — only the `TEXCOORD_0` lane coordinate and the arrow slots.
- **`lanes` can be 1** (`Q114`) with no floor under it here; `lanes_source` has `deck_capped`,
  not `floored`. The floor a one-lane road needs lives in `RoadGraph.lane_offset`.
- **`arrows_unmeasured`** (`Q130`, schema 15): on an authored width, a row of ≥2 arrows abreast
  RAISES the count, never lowers it. Kept out of `CarriagewayReport.lanes`;
  `verify_road_graph.gd` requires the authored width beside it.
- **`lanes_forward`** (`Q126`, schema 13): a row of turn arrows on a two-way edge is read by
  direction, and the shader draws the centre line at `U = lanes_forward`. Above the narrowed
  bracket only — the row is a lower bound. `null` on an odd two-way count nothing split.
  ⚠️ **The codec is full**: the next field needs another channel. Both row readers
  (`carriageway._row_reading`, `arrows._row_reading`) restate the rule;
  `lanes_split_disagreement` is their diff.
