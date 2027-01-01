---
name: add-region
description: Add a new region to hk-taxi-Q, or audit an existing one for steps that were skipped. Use when asked to add, extend, build or ship a new region or district, to make a far-only region drivable, or when a region looks different from Wan Chai (grey buildings, no carve, missing stations) and the cause may be a hand-run step nobody ran for it.
---

# Adding a region

`python -m pipeline --region <r>` builds a region from the config alone, and that is why steps get
missed: everything below is a hand-run input, a region-keyed list or a ratchet the pipeline builds
happily without. Causeway Bay was added on 2026-09-07 (`Q120`) and shipped until 2026-12-22 with
47 of its 546 buildings surveyed for colour, because the photo sheets are the one building input
`fetch` does not download.

Read the `join` rule first (`.claude/rules/join.md`); it loads with `city.yaml`.

## 1. Declare and build

- `etl/config/hong_kong/city.yaml` `regions:` — `bounds`, `tile_size_m`, a comment on why this box.
  A neighbour shares a whole edge exactly (`114.188`); a 2×2 block is not supported. `far_only:
  true` ships the skyline alone and stops here after step 6.
- `cd etl && ../.venv/bin/python -m pipeline --region <r> --jobs 4` — `fetch` pulls every sheet
  and territory-wide source the box touches.
- An owned run past the read box stops `roads` and names the `join.reach_m` it needs (`Q312`).

- **Moving a bound of a region already driven** (`Q360`): neighbours share a whole edge, so
  they move together. A north or west move shifts every game coordinate: the `--camera`,
  `--look` and `--spawn-at` points the rules, skills and media scripts cite, and
  `verify_traffic`'s `RING_JUNCTION` / `ROUTED_JUNCTION` ids. Edge and node ids renumber;
  config names a road by `[source_id, run]`. Build one region at a time: two fetches race on
  the shared sheets.

## 2. Hand-run inputs — `fetch` does not do these

Each writes under gitignored `etl/sources/` and the build falls back without a word when one is
missing. Do all four before judging a frame.

| Input | Steps | Proof it reached the region |
|---|---|---|
| Façade colour (`Q37`) | Download the textured sheet for every sheet in the region's `buildings` list to `etl/sources/individualised/<sheet>.zip`: the URL is the sheet's `Format_glTF` in `etl/sources/buildings/index.geojson` with `/GLTF0/` → `/GLTF/` (0.6 to 9 GB a sheet; never write the key into a committed file). Build `podiums` for the region first. Copy `facade_lab*.json` to `etl/sources/facade_colour/superseded/<label>/`. Then `tools/facade_survey.py <new sheets> --merge --regions <every driven region>` — `--merge` keeps the sheets surveyed before. Rebuild with `python -m pipeline --region <r> --from buildings --jobs 4` (the carve and everything after read the tiles), join and sync. | The buildings stage's `facade hue: BUILDING n of m surveyed` line, and `hue_surveyed` in `buildings.json`. Rows of older sheets must not move. Then the `facade` rule: `ring_weights.py`, `facade_chroma.py` into `docs/ART_DESIGN.md`. |
| Signboard colour (`Q260`) | `tools/signboard_colour.py --regions <every driven region>`, then rebuild `signboards`. | `signboards.json`'s `colour_surveyed` against `drawn`. |
| Façade materials (`Q371`) | Which towers are glass or metal is a hand-confirmed list, `etl/config/hong_kong/facade_materials.yaml`, and a new region adds none by itself. Paste `tools/facade_materials.py`'s `OVERPASS_QUERY` into Overpass with the region's `south,west,north,east`, save the answer to `etl/sources/osm_buildings/buildings.json`, run `tools/facade_materials.py --regions <r> --osm <that file>`. Add only the rows somebody is sure of (`source: osm`), and any tower you know that OSM misses (`source: hand`); strike podiums, mixed stone-and-glass and anything unnamed. Rebuild `--from buildings`. | `buildings.json`'s `facade_materials.stems`, and `tools/facade_materials.py --check` exits 0. A tower past 400 m is its region's far version and stays flat. |
| Traffic census (`Q186`, `Q198`) | Add TD's counting stations and detectors inside the new bounds to `traffic_census.yaml`, run `tools/traffic_census.py`, paste its tables into `traffic.tres`. | The tool's station list names the new ones. |

After any of the three surveys: `tools/survey_fingerprint.py --write`, and commit `etl/survey_fingerprints.json`
with the change (`Q342`). The tables stay out of git; the record is how git knows one moved, and
`check.sh` fails until it is written.

## 3. Region-keyed config

- `carve.yaml` `edges.<r>` — a region absent carves nothing. Run `tools/carriageway_occupancy.py
  --region <r>` and take the list from it (`carve` rule); edges are `[source_id, run]`, never ids.
- `fares.yaml` `stations.table` and `signs.yaml` `colours.mtr_*` — every MTR station within
  `reach_m` of the box. The build stops on an exit with no station, or two.
- `landmarks.yaml` — a building the survey's hue cannot carry (the Central Library's stone and
  glass) needs its own entry with `source_paint`, as HKCEC has.

## 4. Region-keyed ratchets

A grader with no number for the region refuses or passes blind. Read the tool's output, then add:

- `tools/clearance_reconcile.py` `EXPECT[<r>]`
- `tools/road_slabs.py` `EXPECT[<r>]`

`grep -rn '"causeway_bay"' tools etl/pipeline` finds any added since.

## 5. Grade it

- `tools/battery.py --list`, then each trigger with `--region <r>`; with no before side the
  reports are the baseline. The ones that gate: `carriageway_occupancy`, `clearance_reconcile`,
  `road_slabs`, `reachability.py --refuse`.
- `tools/resident_budget.py --region <r>`: the worst camera against the 300k-triangle budget
  (`Q120`; Mong Kok reads 184%).

## 6. Join, sync, check

```bash
cd etl
../.venv/bin/python -m pipeline.join --region-a <frame> --region-b <r>   # --then <c> for a third
cd ..
.venv/bin/python tools/join_seam.py --region-a <neighbour> --region-b <r>
tools/sync_generated.sh <every resident region, frame first>   # a region left off is refused
tools/check.sh
```

Then drive it: a fare spawn in the new region, the seam crossed both ways, and a frame of its
tallest street by day. Bundle size is measured from a PCK.

A frame shot straight after a sync can be Godot's cached import: the re-surveyed Causeway Bay
came out grey and pixel-identical until `godot --headless --path game --import` ran. Compare the
`distinct colours` figure `drive.sh` prints (195 before, 238 after) before reading a frame.

## 7. Record

`docs/PROGRESS.md` (the region's counters, what is owed), a `docs/decisions/<ID>.md` for any call
made, `tools/decisions_index.py`. `traffic_census.yaml`'s and `fares.yaml`'s comments name the
regions they cover: correct them.

## Auditing a region already built

Run the proofs in step 2's right-hand column and the greps in steps 3 and 4 against it. A count
far under Wan Chai's share is a skipped step until a record says otherwise.
