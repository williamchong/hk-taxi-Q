"""A written region for the export tests: every stage output `export.py` reads.

`_Region` builds a good set on disk so a test can break one thing in it.
`test_export.py` holds the fixture that makes one; this is not a test module, so
its names are imported and never the fixture.
"""

from __future__ import annotations

import json
from pathlib import Path

from pipeline.arrows import ARROWS_MANIFEST_NAME, ARROWS_MANIFEST_SCHEMA
from pipeline.backdrop import BACKDROP_MANIFEST_NAME, BACKDROP_MANIFEST_SCHEMA
from pipeline.basemap import BASEMAP_NAME, BASEMAP_SCHEMA
from pipeline.boxjunctions import BOXJUNCTIONS_MANIFEST_NAME, BOXJUNCTIONS_MANIFEST_SCHEMA
from pipeline.buildings import BUILDINGS_MANIFEST_NAME, BUILDINGS_MANIFEST_SCHEMA
from pipeline.busroutes import BUSROUTES_MANIFEST_NAME, BUSROUTES_MANIFEST_SCHEMA
from pipeline.clearance import CLEARANCE_NAME, CLEARANCE_SCHEMA
from pipeline.crossings import CROSSINGS_MANIFEST_NAME, CROSSINGS_MANIFEST_SCHEMA
from pipeline.direction_signs import DIRECTION_SIGNS_MANIFEST_NAME, DIRECTION_SIGNS_MANIFEST_SCHEMA
from pipeline.export import CITY_NAME, build_region, validate
from pipeline.fares import FARES_NAME, FARES_SCHEMA
from pipeline.fence import FENCE_NAME, FENCE_SCHEMA
from pipeline.lamps import LAMPS_MANIFEST_NAME, LAMPS_MANIFEST_SCHEMA
from pipeline.landmarks import ASSETS_NAME, ASSETS_SCHEMA
from pipeline.parked import PARKED_MANIFEST_NAME, PARKED_MANIFEST_SCHEMA
from pipeline.paths import PATHS_MANIFEST_NAME, PATHS_MANIFEST_SCHEMA
from pipeline.planters import PLANTERS_MANIFEST_NAME, PLANTERS_MANIFEST_SCHEMA
from pipeline.railings import RAILINGS_MANIFEST_NAME, RAILINGS_MANIFEST_SCHEMA
from pipeline.roadmarks import ROADMARKS_MANIFEST_NAME, ROADMARKS_MANIFEST_SCHEMA
from pipeline.roads import ROADGRAPH_NAME, ROADGRAPH_SCHEMA
from pipeline.roadtext import ROADTEXT_MANIFEST_NAME, ROADTEXT_MANIFEST_SCHEMA
from pipeline.signals import SIGNALS_MANIFEST_NAME, SIGNALS_MANIFEST_SCHEMA
from pipeline.signboards import SIGNBOARDS_MANIFEST_NAME, SIGNBOARDS_MANIFEST_SCHEMA
from pipeline.signs import SIGNS_MANIFEST_NAME, SIGNS_MANIFEST_SCHEMA
from pipeline.stopmarks import STOPMARKS_MANIFEST_NAME, STOPMARKS_MANIFEST_SCHEMA
from pipeline.stops import STOPS_MANIFEST_NAME, STOPS_MANIFEST_SCHEMA
from pipeline.surface import SURFACE_DIR, SURFACE_MANIFEST_NAME, SURFACE_MANIFEST_SCHEMA
from pipeline.tramlines import TRAMLINES_MANIFEST_NAME, TRAMLINES_MANIFEST_SCHEMA
from pipeline.tramway import TRAMWAY_MANIFEST_NAME, TRAMWAY_MANIFEST_SCHEMA
from pipeline.trees import TREES_MANIFEST_NAME, TREES_MANIFEST_SCHEMA

REGION = "middle"

# A fixed stamp, so two builds of the same inputs are byte-identical and a diff
# between them means something. `generated_utc` is the only field that would
# otherwise change on every run.
STAMP = "2026-07-31T00:00:00Z"

_EDGE_ID = 40


class _Region:
    """A complete, valid set of stage outputs, ready to be broken.

    Documents live in memory and are rewritten by `save`, so a test can reach
    into one, change a single field, and rebuild or revalidate around it.
    """

    def __init__(self, city, out_root: Path) -> None:
        self.city = city
        self.out_root = out_root
        self.out_dir = city.out_dir(REGION, out_root)
        (self.out_dir / "tiles").mkdir(parents=True)

        # The second tile deliberately reaches past the region's east edge, the
        # way a building assigned to a tile whole overhangs it. `bounds_game`
        # has to cover it — see `test_bounds_cover_content_past_the_region`.
        self.far_x = city.region_high(REGION)[0] + 40.0
        self.documents: dict[str, dict] = {
            BUILDINGS_MANIFEST_NAME: {
                "schema_version": BUILDINGS_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "tile_size_m": 150.0,
                "grid": {"columns": 2, "rows": 1},
                "lod_cell_sizes_m": [0.0, 1.5],
                "tiles": [
                    {
                        "id": "t_00_00",
                        "ix": 0,
                        "iz": 0,
                        "aabb": [[0.0, 0.0, 0.0], [150.0, 40.0, 150.0]],
                        "lods": [
                            {
                                "path": "tiles/t_00_00_lod0.glb",
                                "triangles": 12,
                                "bytes": 3,
                                "occluder": True,
                            },
                            {
                                "path": "tiles/t_00_00_lod1.glb",
                                "triangles": 6,
                                "bytes": 3,
                                "occluder": False,
                            },
                        ],
                    },
                    {
                        "id": "t_01_00",
                        "ix": 1,
                        "iz": 0,
                        "aabb": [[150.0, 0.0, 0.0], [self.far_x, 90.0, 150.0]],
                        "lods": [
                            {
                                "path": "tiles/t_01_00_lod0.glb",
                                "triangles": 12,
                                "bytes": 3,
                                "occluder": False,
                            }
                        ],
                    },
                ],
            },
            SURFACE_MANIFEST_NAME: {
                "schema_version": SURFACE_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "mesh_name": "road_surface",
                "triangles": 24,
                "vertices": 48,
                "cut_vertices": 6,
                "bytes": 6,
                "aabb": [[-4.0, -1.0, -4.0], [204.0, 2.0, 104.0]],
                # One chunk per tile the road touches (`P5-6`); `city.json`
                # carries `id`, `file` and `aabb` of each and nothing else.
                "chunks": [
                    {
                        "id": "t_00_00",
                        "file": f"{SURFACE_DIR}/t_00_00.glb",
                        "triangles": 12,
                        "vertices": 27,
                        "bytes": 3,
                        "aabb": [[-4.0, -1.0, -4.0], [150.0, 2.0, 104.0]],
                    },
                    {
                        "id": "t_01_00",
                        "file": f"{SURFACE_DIR}/t_01_00.glb",
                        "triangles": 12,
                        "vertices": 27,
                        "bytes": 3,
                        "aabb": [[150.0, -1.0, -4.0], [204.0, 2.0, 104.0]],
                    },
                ],
                # The junction clusters `stub` is read against (`P3-3c`).
                "junctions": [],
                # The drawn half-width per edge, which `export.py` carries into
                # `city.json` so the game can place a car in the nearside lane.
                "carriageway": [
                    {
                        "edge": _EDGE_ID,
                        "half_width_m": [5.12, 5.12],
                        # ⚠️ Asymmetric on purpose: a ribbon centred on its
                        # centreline is the value a dropped field would fake, so
                        # a fixture at zero could not tell the two apart
                        # (`Q107`).
                        "offset_m": [0.0, 0.25],
                        "trim_m": [0.0, 0.0],
                    },
                    {
                        "edge": _EDGE_ID + 1,
                        "half_width_m": [5.12, 5.12],
                        "offset_m": [0.0, 0.0],
                        "trim_m": [0.0, 0.0],
                    },
                ],
            },
            CLEARANCE_NAME: {
                "schema_version": CLEARANCE_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "bumper_band_m": [0.3, 2.0],
                "resolution_m": 0.25,
                # One clear width per station, alongside the drawn half-width
                # above. `export.py` joins the two; neither stage could have
                # measured both.
                "clearance": [
                    {"edge": _EDGE_ID, "clear_width_m": [10.24, 10.24]},
                    {"edge": _EDGE_ID + 1, "clear_width_m": [10.24, 2.0]},
                ],
            },
            # Written on every run, on `fence`'s terms.
            BASEMAP_NAME: {
                "schema_version": BASEMAP_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "water": [],
                "parks": [],
                "asset": None,
                "water_level_m": 1.3,
                "shoreline": {"hard": [], "soft": []},
            },
            FENCE_NAME: {
                "schema_version": FENCE_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                # `P3-29` writes this document on every run, so the fixture
                # carries it unconditionally too: an absent file means the stage
                # never ran, which is a different state from a fence with
                # nothing to close.
                "asset": "res://assets/authored/barriers/barrier.glb",
                "fenced_edges": [],
                "components": 0,
                "mouths": 0,
                "ends_behind_another_fence": 0,
                "ends_with_no_way_in": 0,
                "mouths_no_width": 0,
                "span_m": [],
                "barriers": [],
            },
            ROADGRAPH_NAME: {
                "schema_version": ROADGRAPH_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "nodes": [
                    {"id": 0, "pos": [0.0, 0.0, 0.0], "kind": "endpoint"},
                    {"id": 1, "pos": [100.0, 0.0, 0.0], "kind": "junction"},
                    {"id": 2, "pos": [200.0, 0.0, 100.0], "kind": "endpoint"},
                ],
                "edges": [
                    # `elevation_level` is written here because `roads.py` writes
                    # it on every real edge and `_check_fares` reads it strictly.
                    # The fixture omitted it until `Q15`, which is not a shape any
                    # published roadgraph has.
                    {
                        "id": _EDGE_ID,
                        "from": 0,
                        "to": 1,
                        "polyline": [[0.0, 0.0, 0.0], [100.0, 0.0, 0.0]],
                        "elevation_level": 0,
                    },
                    {
                        "id": _EDGE_ID + 1,
                        "from": 1,
                        "to": 2,
                        "polyline": [[100.0, 0.0, 0.0], [200.0, 0.0, 100.0]],
                        "elevation_level": 0,
                    },
                ],
                "turn_restrictions": [
                    {"from_edge": _EDGE_ID, "via_node": 1, "to_edge": _EDGE_ID + 1}
                ],
            },
            FARES_NAME: {
                "schema_version": FARES_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "nodes": [
                    {
                        "id": "f_001",
                        "pos": [50.0, 0.0, 4.0],
                        "kind": "taxi_stand",
                        "stand_category": "urban",
                        "name": {"en": "Middle", "zh": "中"},
                        "nearest_edge": _EDGE_ID,
                        "edge_t": 0.5,
                        "pickup": True,
                        "dropoff": True,
                    }
                ],
            },
            # Written whether or not the city has a tramway, for the same
            # reason `ASSETS_NAME` is: export's input read is unconditional, and
            # a stage that found nothing still has to say so. `testville`
            # declares no `tramway:` block, so this is the found-nothing shape —
            # a null asset, which must leave `city.json`'s key null and the
            # shipped list unchanged.
            TRAMWAY_MANIFEST_NAME: {
                "schema_version": TRAMWAY_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "asset": None,
                "rails": 0,
                "tracks": 0,
            },
            # Same shape and same reason as the tramway above: `testville`
            # declares no `arrows:` block, so the stage found nothing and says
            # so, and `city.json`'s key must come out null with the shipped list
            # unchanged.
            ARROWS_MANIFEST_NAME: {
                "schema_version": ARROWS_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "asset": None,
                "placements_document": None,
                "symbols": 0,
                "drawn": 0,
            },
            # Same shape and same reason again: `testville` declares no
            # `boxjunctions:` block, so the stage found nothing and says so.
            BOXJUNCTIONS_MANIFEST_NAME: {
                "schema_version": BOXJUNCTIONS_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "asset": None,
                "boxes": 0,
                "drawn": 0,
            },
            # And a fifth: no `crossings:` block either (`P3-35g2`).
            CROSSINGS_MANIFEST_NAME: {
                "schema_version": CROSSINGS_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "asset": None,
                "features": 0,
                "drawn": 0,
            },
            # And no `stop_marks:` block (`P3-89`).
            STOPMARKS_MANIFEST_NAME: {
                "schema_version": STOPMARKS_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "asset": None,
                "features": 0,
                "drawn": 0,
            },
            # And no `road_text:` block (`P3-21`).
            ROADTEXT_MANIFEST_NAME: {
                "schema_version": ROADTEXT_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "asset": None,
                "features": 0,
                "drawn": 0,
            },
            # And no `stops:` block (`P3-94`).
            STOPS_MANIFEST_NAME: {
                "schema_version": STOPS_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "asset": None,
                "placements_document": None,
            },
            # And no `planters:` block (`P3-98`).
            PLANTERS_MANIFEST_NAME: {
                "schema_version": PLANTERS_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "asset": None,
            },
            # And no `paths:` block (`P3-101`).
            PATHS_MANIFEST_NAME: {
                "schema_version": PATHS_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "asset": None,
            },
            # And no `signboards:` block (`P3-103`).
            SIGNBOARDS_MANIFEST_NAME: {
                "schema_version": SIGNBOARDS_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "asset": None,
                "text_atlas": None,
            },
            # And no `direction_signs:` block (`P3-105`).
            DIRECTION_SIGNS_MANIFEST_NAME: {
                "schema_version": DIRECTION_SIGNS_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "asset": None,
                "text_atlas": None,
            },
            # And no `backdrop:` block (`P3-100`).
            BACKDROP_MANIFEST_NAME: {
                "schema_version": BACKDROP_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "asset": None,
            },
            # Same shape and same reason a fourth time: `testville` declares no
            # `road_marks:` block, so the stage found nothing and says so.
            ROADMARKS_MANIFEST_NAME: {
                "schema_version": ROADMARKS_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "asset": None,
                "parts": 0,
                "drawn": 0,
            },
            # Same shape and same reason a fifth time: `testville` declares no
            # `railings:` block, so the stage found nothing and says so.
            RAILINGS_MANIFEST_NAME: {
                "schema_version": RAILINGS_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "asset": None,
                "placements_document": None,
                "features": 0,
                "drawn_m": 0.0,
            },
            # Same shape and same reason a fifth time: `testville` declares no
            # `signs:` block, so the stage found nothing and says so.
            SIGNS_MANIFEST_NAME: {
                "schema_version": SIGNS_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "asset": None,
                "signs": 0,
                "drawn": 0,
                # `Q70`: a region that drew no signs baked no lettering either,
                # so the atlas is null on the same terms `asset` is.
                "text_atlas": None,
                "placements_document": None,
            },
            # Same shape and same reason a sixth time: `testville` declares no
            # `lamps:` block, so the stage found nothing and says so.
            LAMPS_MANIFEST_NAME: {
                "schema_version": LAMPS_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "asset": None,
                "placements_document": None,
                "features": 0,
                "drawn": 0,
            },
            # Same shape a seventh time: `testville` declares no `parked:`
            # block, so the stage placed nothing and says so.
            PARKED_MANIFEST_NAME: {
                "schema_version": PARKED_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "placements_document": None,
                "library": None,
                "placed": 0,
                "taxi_licences": {},
            },
            # And an eighth: `testville` declares no `trees:` block.
            TREES_MANIFEST_NAME: {
                "schema_version": TREES_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "asset": None,
                "placements_document": None,
                "drawn": 0,
            },
            # And a ninth: `testville` declares no `signals:` block.
            SIGNALS_MANIFEST_NAME: {
                "schema_version": SIGNALS_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "plan_document": None,
                "heads_document": None,
                "staged": 0,
            },
            # And a tenth: `testville` draws no tram line.
            TRAMLINES_MANIFEST_NAME: {
                "schema_version": TRAMLINES_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "document": None,
            },
            # And an eleventh: no bus route stops in `testville`.
            BUSROUTES_MANIFEST_NAME: {
                "schema_version": BUSROUTES_MANIFEST_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "document": None,
            },
            # Written even when empty by the landmarks stage, so export's
            # input read is unconditional.
            ASSETS_NAME: {
                "schema_version": ASSETS_SCHEMA,
                "city_id": city.id,
                "region_id": REGION,
                "assets": [],
            },
        }

        (self.out_dir / SURFACE_DIR).mkdir()
        for chunk in self.documents[SURFACE_MANIFEST_NAME]["chunks"]:
            (self.out_dir / chunk["file"]).write_bytes(b"glb")
        for tile in self.documents[BUILDINGS_MANIFEST_NAME]["tiles"]:
            for lod in tile["lods"]:
                (self.out_dir / lod["path"]).write_bytes(b"glb")
        self.save()

    def save(self) -> None:
        for name, document in self.documents.items():
            (self.out_dir / name).write_text(json.dumps(document), encoding="utf-8")

    def build(self, **kwargs):
        self.save()
        kwargs.setdefault("generated_utc", STAMP)
        return build_region(self.city, REGION, out_root=self.out_root, **kwargs)

    def check(self) -> list[str]:
        self.save()
        return validate(self.city, REGION, out_root=self.out_root)

    def manifest(self) -> dict:
        return json.loads((self.out_dir / CITY_NAME).read_text(encoding="utf-8"))
