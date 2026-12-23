"""Manifest assembly and cross-document validation (`P1-6`).

The assembly half is small enough to check by reading the output, so most of
this exercises `validate` — and it does so by building a *good* set first and
then breaking one thing, because that is how the failures actually happen. Each
one is a real sequence: re-run the road stage and every `nearest_edge` written
before it names a different street; build one region over another's output and
every document is individually fine.

`__main__` is tested with the stage table stubbed out. What is worth pinning
there is the ordering and the stop-on-failure, not that the stages work — they
have their own tests, and running them for real would make this the slowest
file in the suite by three orders of magnitude.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import ClassVar

import pytest

from pipeline.backdrop import BACKDROP_MANIFEST_NAME
from pipeline.boxjunctions import BOXJUNCTIONS_MANIFEST_NAME
from pipeline.buildings import BUILDINGS_MANIFEST_NAME
from pipeline.clearance import CLEARANCE_NAME
from pipeline.config import Landmark, Material, SourcePaint
from pipeline.crossings import CROSSINGS_MANIFEST_NAME
from pipeline.direction_signs import (
    DIRECTION_SIGNS_MANIFEST_NAME,
)
from pipeline.export import (
    CITY_NAME,
    CITY_SCHEMA,
    LANDMARKS_NAME,
    LANDMARKS_SCHEMA,
    OPTIONAL_ASSET_KEYS,
    _is_stub,
    build_region,
    read_manifest,
    shipped,
    validate,
)
from pipeline.fares import FARES_NAME
from pipeline.landmarks import ASSETS_NAME
from pipeline.paths import PATHS_MANIFEST_NAME
from pipeline.planters import PLANTERS_MANIFEST_NAME
from pipeline.roads import ROADGRAPH_NAME, ROADGRAPH_SCHEMA
from pipeline.roadtext import ROADTEXT_MANIFEST_NAME
from pipeline.signboards import SIGNBOARDS_MANIFEST_NAME
from pipeline.signs import SIGNS_MANIFEST_NAME
from pipeline.stopmarks import STOPMARKS_MANIFEST_NAME
from pipeline.stops import STOPS_MANIFEST_NAME
from pipeline.surface import SURFACE_DIR, SURFACE_MANIFEST_NAME
from tests.export_region import (
    _EDGE_ID,
    REGION,
    _Region,
)


@pytest.fixture
def region(tmp_path, testville_config):
    return _Region(testville_config, tmp_path / "out")


class TestAssembly:
    def test_writes_a_manifest_naming_every_shipped_document(self, region) -> None:
        report = region.build()
        manifest = region.manifest()

        assert manifest["schema_version"] == CITY_SCHEMA
        assert manifest["city_id"] == "hong_kong"
        assert manifest["region_id"] == REGION
        assert manifest["road_graph"] == ROADGRAPH_NAME
        assert manifest["road_surface"] == [
            {
                "id": "t_00_00",
                "file": f"{SURFACE_DIR}/t_00_00.glb",
                "aabb": [[-4.0, -1.0, -4.0], [150.0, 2.0, 104.0]],
            },
            {
                "id": "t_01_00",
                "file": f"{SURFACE_DIR}/t_01_00.glb",
                "aabb": [[150.0, -1.0, -4.0], [204.0, 2.0, 104.0]],
            },
        ]
        assert manifest["fares"] == FARES_NAME
        # `testville` declares no `bus_routes:` and its stands name no licence:
        # both keys still ship, so a reader never defaults them (`Q183`, `Q182`).
        assert manifest["bus_routes"] is None
        assert manifest["taxi_licences"] == {}
        assert report.tiles == 2
        assert report.lod_files == 3

    def test_tiles_carry_their_lod_paths_in_order(self, region) -> None:
        region.build()
        tile = region.manifest()["tiles"][0]

        assert tile["id"] == "t_00_00"
        assert tile["lods"] == ["tiles/t_00_00_lod0.glb", "tiles/t_00_00_lod1.glb"]

    def test_tiles_carry_the_occluder_per_tier_parallel_to_their_lods(self, region) -> None:
        """`P5-17` (`Q122`): the occluder is a per-tier decision, so `city.json`
        says per tier file whether it carries one — `verify_tiles.gd` asks for an
        occluder exactly there and refuses one anywhere else."""
        region.build()
        tiles = {tile["id"]: tile for tile in region.manifest()["tiles"]}

        assert tiles["t_00_00"]["occluder"] == [True, False]
        assert tiles["t_01_00"]["occluder"] == [False]
        for tile in tiles.values():
            assert len(tile["occluder"]) == len(tile["lods"])

    def test_the_intermediates_are_not_shipped(self, region) -> None:
        """`buildings.json` and `roadsurface.json` sit in the same directory and
        are not part of the contract. A build copies what the manifest names."""
        region.build()
        names = shipped(region.manifest())

        assert BUILDINGS_MANIFEST_NAME not in names
        assert SURFACE_MANIFEST_NAME not in names
        assert ASSETS_NAME not in names
        assert set(names) >= {
            ROADGRAPH_NAME,
            f"{SURFACE_DIR}/t_00_00.glb",
            f"{SURFACE_DIR}/t_01_00.glb",
            FARES_NAME,
        }

    def test_a_drawn_box_junction_asset_is_shipped_and_a_null_is_not(self, region) -> None:
        """The two halves of the optional-key contract (`P3-18`), in one place:
        a found-nothing manifest leaves `city.json`'s key null and the shipped
        list unchanged, and a drawn asset joins both — the same terms `tramway`
        and `arrows` ship under."""
        region.build()
        assert region.manifest()["boxjunctions"] is None
        assert "boxjunctions.glb" not in shipped(region.manifest())

        region.documents[BOXJUNCTIONS_MANIFEST_NAME]["asset"] = "boxjunctions.glb"
        (region.out_dir / "boxjunctions.glb").write_bytes(b"glb")
        region.build()
        assert region.manifest()["boxjunctions"] == "boxjunctions.glb"
        assert "boxjunctions.glb" in shipped(region.manifest())

    def test_a_drawn_crossing_asset_is_shipped_and_a_null_is_not(self, region) -> None:
        """The optional-key contract again, for `P3-35g2`'s `crossings.glb`."""
        region.build()
        assert region.manifest()["crossings"] is None
        assert "crossings.glb" not in shipped(region.manifest())

        region.documents[CROSSINGS_MANIFEST_NAME]["asset"] = "crossings.glb"
        (region.out_dir / "crossings.glb").write_bytes(b"glb")
        region.build()
        assert region.manifest()["crossings"] == "crossings.glb"
        assert "crossings.glb" in shipped(region.manifest())

    def test_drawn_stop_markings_are_shipped_and_a_null_is_not(self, region) -> None:
        """The optional-key contract again, for `P3-89`'s `stopmarks.glb`."""
        region.build()
        assert region.manifest()["stopmarks"] is None
        assert "stopmarks.glb" not in shipped(region.manifest())

        region.documents[STOPMARKS_MANIFEST_NAME]["asset"] = "stopmarks.glb"
        (region.out_dir / "stopmarks.glb").write_bytes(b"glb")
        region.build()
        assert region.manifest()["stopmarks"] == "stopmarks.glb"
        assert "stopmarks.glb" in shipped(region.manifest())

    def test_drawn_road_lettering_is_shipped_and_a_null_is_not(self, region) -> None:
        """The optional-key contract again, for `P3-21`'s `roadtext.glb`."""
        region.build()
        assert region.manifest()["roadtext"] is None
        assert "roadtext.glb" not in shipped(region.manifest())

        region.documents[ROADTEXT_MANIFEST_NAME]["asset"] = "roadtext.glb"
        (region.out_dir / "roadtext.glb").write_bytes(b"glb")
        region.build()
        assert region.manifest()["roadtext"] == "roadtext.glb"
        assert "roadtext.glb" in shipped(region.manifest())

    def test_built_planters_are_shipped(self, region) -> None:
        """The optional-key contract again, for `P3-98`'s `planters.glb`."""
        region.build()
        assert region.manifest()["planters"] is None

        region.documents[PLANTERS_MANIFEST_NAME]["asset"] = "planters.glb"
        (region.out_dir / "planters.glb").write_bytes(b"glb")
        region.build()
        assert region.manifest()["planters"] == "planters.glb"
        assert "planters.glb" in shipped(region.manifest())

    def test_built_paths_are_shipped(self, region) -> None:
        """The optional-key contract again, for `P3-101`'s `paths.glb`."""
        region.build()
        assert region.manifest()["paths"] is None

        region.documents[PATHS_MANIFEST_NAME]["asset"] = "paths.glb"
        (region.out_dir / "paths.glb").write_bytes(b"glb")
        region.build()
        assert region.manifest()["paths"] == "paths.glb"
        assert "paths.glb" in shipped(region.manifest())

    def test_built_direction_signs_are_shipped(self, region) -> None:
        """The optional-key contract again, for `P3-105`'s gantry boards."""
        region.build()
        assert region.manifest()["direction_signs"] is None
        assert region.manifest()["direction_signs_text_atlas"] is None
        document = region.documents[DIRECTION_SIGNS_MANIFEST_NAME]
        document["asset"] = "direction_signs.glb"
        document["text_atlas"] = "direction_signs_text.png"
        (region.out_dir / "direction_signs.glb").write_bytes(b"glb")
        (region.out_dir / "direction_signs_text.png").write_bytes(b"png")
        region.build()
        assert region.manifest()["direction_signs"] == "direction_signs.glb"
        assert region.manifest()["direction_signs_text_atlas"] == "direction_signs_text.png"
        assert {"direction_signs.glb", "direction_signs_text.png"} <= set(
            shipped(region.manifest())
        )

    def test_built_signboards_are_shipped(self, region) -> None:
        """The optional-key contract again, for `P3-103`'s `signboards.glb`."""
        region.build()
        assert region.manifest()["signboards"] is None

        region.documents[SIGNBOARDS_MANIFEST_NAME]["asset"] = "signboards.glb"
        (region.out_dir / "signboards.glb").write_bytes(b"glb")
        region.build()
        assert region.manifest()["signboards"] == "signboards.glb"
        assert "signboards.glb" in shipped(region.manifest())
        assert region.manifest()["signboards_text_atlas"] is None

        region.documents[SIGNBOARDS_MANIFEST_NAME]["text_atlas"] = "signboards_text.png"
        (region.out_dir / "signboards_text.png").write_bytes(b"png")
        region.build()
        assert region.manifest()["signboards_text_atlas"] == "signboards_text.png"
        assert "signboards_text.png" in shipped(region.manifest())

    def test_a_built_far_shore_is_shipped(self, region) -> None:
        """The optional-key contract again, for `P3-100`'s `backdrop.glb`."""
        region.build()
        assert region.manifest()["backdrop"] is None

        region.documents[BACKDROP_MANIFEST_NAME]["asset"] = "backdrop.glb"
        (region.out_dir / "backdrop.glb").write_bytes(b"glb")
        region.build()
        assert region.manifest()["backdrop"] == "backdrop.glb"
        assert "backdrop.glb" in shipped(region.manifest())

    def test_stood_stop_furniture_is_shipped_with_its_placements(self, region) -> None:
        """The optional-key contract for `P3-94`'s library and its document."""
        region.build()
        assert region.manifest()["stops"] is None
        assert region.manifest()["stops_placements"] is None

        region.documents[STOPS_MANIFEST_NAME].update(
            asset="stops.glb", placements_document="stops_placements.json"
        )
        (region.out_dir / "stops.glb").write_bytes(b"glb")
        (region.out_dir / "stops_placements.json").write_text("{}", encoding="utf-8")
        region.build()
        assert {"stops.glb", "stops_placements.json"} <= set(shipped(region.manifest()))

    def test_the_sign_atlas_is_shipped_independently_of_the_sign_mesh(self, region) -> None:
        """🔴 **The regression the sweep bug was** (`Q70`).

        `sync_generated.sh` deletes everything `city.json` does not name, so an
        atlas missing from `shipped()` is an atlas deleted on every sync — which
        is exactly what happened while the image rode inside `signs.glb` and the
        importer extracted it to a name the manifest had never heard of.

        ⚠️ **Asserted independently of `signs`**, because the pair being written
        together is what would hide the asymmetric case from the only list that
        could show it.
        """
        region.build()
        assert region.manifest()["signs_text_atlas"] is None
        assert "signs_text.png" not in shipped(region.manifest())

        region.documents[SIGNS_MANIFEST_NAME]["text_atlas"] = "signs_text.png"
        (region.out_dir / "signs_text.png").write_bytes(b"png")
        region.build()
        assert region.manifest()["signs_text_atlas"] == "signs_text.png"
        assert "signs_text.png" in shipped(region.manifest())

    def test_the_carriageway_widths_reach_the_manifest(self, region) -> None:
        """Carried, not recomputed. A second evaluation of `widen_for` in
        `export.py` would be a second thing to keep in step with the config."""
        region.build()
        surface = region.documents[SURFACE_MANIFEST_NAME]
        table = region.manifest()["carriageway"]
        assert [entry["offset_m"] for entry in table] == [
            entry["offset_m"] for entry in surface["carriageway"]
        ], "the drawn centre must survive the join, or the ribbon cannot be rebuilt"
        assert [entry["half_width_m"] for entry in table] == [
            entry["half_width_m"] for entry in surface["carriageway"]
        ]
        assert {entry["edge"] for entry in table} == {
            edge["id"] for edge in region.documents[ROADGRAPH_NAME]["edges"]
        }

    def test_the_clearances_join_the_widths_and_the_trims_travel(self, region) -> None:
        """`Q51`. Two stages measured this table and neither could have measured
        both, so the join is here. `trim_m` travels since `P3-3c` (schema 41):
        where a moving car's turn begins and ends."""
        region.build()
        clearance = region.documents[CLEARANCE_NAME]
        surface = {e["edge"]: e for e in region.documents[SURFACE_MANIFEST_NAME]["carriageway"]}
        table = {entry["edge"]: entry for entry in region.manifest()["carriageway"]}
        for entry in clearance["clearance"]:
            assert table[entry["edge"]]["clear_width_m"] == entry["clear_width_m"]
        for edge, entry in table.items():
            assert entry["trim_m"] == surface[edge]["trim_m"]
            assert isinstance(entry["stub"], bool)
        assert region.manifest()["lane_width_m"] == region.city.roads.lane_width_m

    def test_a_corridor_travels_with_where_it_is(self, region) -> None:
        """`P3-33e`. The corridor is not centred on the centreline, so its
        half-width alone is `Q106`'s defect handed to every grader of the
        shipped bundle — and an edge that publishes no corridor gains neither key."""
        surface = region.documents[SURFACE_MANIFEST_NAME]
        surface["carriageway"][0] |= {
            "lanes_painted": 2,
            "corridor_half_width_m": [8.0, 8.0],
            "corridor_offset_m": [1.5, -2.0],
        }
        region.build()
        territory, ribbon = region.manifest()["carriageway"]
        assert territory["corridor_half_width_m"] == [8.0, 8.0]
        assert territory["corridor_offset_m"] == [1.5, -2.0]
        assert "corridor_half_width_m" not in ribbon
        assert "corridor_offset_m" not in ribbon

    def test_a_clearance_out_of_step_with_the_widths_is_refused(self, region) -> None:
        """Not padded. `P2-2` falls back on a short half-width array because a
        lane centre off the tarmac is survivable; the station a missing
        clearance fails to describe is the one a router would call clear."""
        region.documents[CLEARANCE_NAME]["clearance"][0]["clear_width_m"] = [10.24]
        with pytest.raises(ValueError, match="different runs"):
            region.build()

    def test_the_origin_is_the_region_transform(self, region) -> None:
        region.build()
        transform = region.city.game_transform(REGION)

        assert region.manifest()["origin"] == {
            "easting": transform.origin_easting,
            "northing": transform.origin_northing,
            "elevation": transform.origin_elevation,
        }

    def test_bounds_cover_content_past_the_region(self, region) -> None:
        """The reason `bounds_game` is the union of the content rather than the
        region rectangle: a tile is allowed to overhang, and a consumer sizing
        anything off the rectangle would clip it."""
        region.build()
        bounds = region.manifest()["bounds_game"]

        assert region.far_x > region.city.region_high(REGION)[0]
        assert bounds["max"][0] == pytest.approx(region.far_x)

    def test_bounds_cover_the_road_surface_outside_the_tiles(self, region) -> None:
        region.build()
        bounds = region.manifest()["bounds_game"]

        assert bounds["min"][0] == pytest.approx(-4.0)
        assert bounds["min"][2] == pytest.approx(-4.0)

    def test_two_builds_of_the_same_inputs_are_identical(self, region) -> None:
        """With the stamp pinned, a diff between two builds means something."""
        region.build()
        first = (region.out_dir / CITY_NAME).read_bytes()
        region.build()

        assert (region.out_dir / CITY_NAME).read_bytes() == first


class TestLandmarks:
    """`landmarks.json` — assembly from config, and the two-way stem check.

    Neither side can see the mismatch alone: a config claiming a stem the
    building stage never saw is internally fine, and so is a `buildings.json`
    recording an exclusion no landmark owns. `validate` is the only place the
    two meet.
    """

    FOOTPRINT: ClassVar[list[list[float]]] = [[40.0, 0.0, 40.0], [60.0, 300.0, 60.0]]

    def hero(self, region, stems: tuple[str, ...] = ("hero_a",), *, excluded: bool = True):
        """Put one landmark on the region's config, standing at game (50, 50).

        `excluded` also writes the matching record into `buildings.json`, the
        way a real build would have; a test drops it to make the sides disagree.
        """
        easting, northing, _ = region.city.game_transform(REGION).to_source(50.0, 0.0, 50.0)
        landmark = Landmark(
            id="hero",
            asset="res://assets/authored/landmarks/hero.glb",
            easting=easting,
            northing=northing,
            elevation=0.0,
            rot_y_deg=45.0,
            name_en="Hero",
            name_zh="主角",
            replaces_source_ids=stems,
        )
        region.city = replace(region.city, landmarks=(landmark,))
        if excluded:
            region.documents[BUILDINGS_MANIFEST_NAME]["excluded"] = {
                stem: self.FOOTPRINT for stem in stems
            }
        return landmark

    def landmarks_document(self, region) -> dict:
        return json.loads((region.out_dir / LANDMARKS_NAME).read_text(encoding="utf-8"))

    def test_the_manifest_names_the_document_and_ships_it(self, region) -> None:
        region.build()
        manifest = region.manifest()
        assert manifest["landmarks"] == LANDMARKS_NAME
        assert LANDMARKS_NAME in shipped(manifest)
        assert (region.out_dir / LANDMARKS_NAME).exists()

    def test_a_city_without_landmarks_ships_an_empty_document(self, region) -> None:
        region.build()
        document = self.landmarks_document(region)
        assert document["schema_version"] == LANDMARKS_SCHEMA
        assert document["landmarks"] == []

    def test_positions_convert_to_game_space_and_the_bearing_passes_through(self, region) -> None:
        self.hero(region)
        region.build()
        [entry] = self.landmarks_document(region)["landmarks"]

        assert entry["id"] == "hero"
        assert entry["transform"]["pos"] == [50.0, 0.0, 50.0]
        assert entry["transform"]["rot_y_deg"] == 45.0
        assert entry["name"] == {"en": "Hero", "zh": "主角"}
        assert entry["excluded_bounds"] == self.FOOTPRINT
        assert entry["afloat"] is False

    def test_an_afloat_hull_ships_the_flag_at_its_elevation(self, region) -> None:
        """`Q254`: the runtime rocks what the document flags; the config has
        already put the hull's height at the water level."""
        landmark = replace(self.hero(region, ()), elevation=1.3, afloat=True)
        region.city = replace(region.city, landmarks=(landmark,))
        region.build()
        [entry] = self.landmarks_document(region)["landmarks"]
        assert entry["afloat"] is True
        assert entry["transform"]["pos"][1] == pytest.approx(1.3)

    def test_the_excluded_footprint_joins_bounds_game(self, region) -> None:
        """The hero stands where the excluded buildings stood, so the bounds
        must not shrink by the geometry the region still contains."""
        self.hero(region)
        region.build()
        assert region.manifest()["bounds_game"]["max"][1] == pytest.approx(300.0)

    def test_a_matched_pair_validates_clean(self, region) -> None:
        """Also the proof the committed `.glb` is never checked as a file —
        `res://` points into the game tree, which this out-tree lacks."""
        self.hero(region)
        region.build()
        assert region.check() == []

    def test_a_stem_never_excluded_is_flagged(self, region) -> None:
        self.hero(region, excluded=False)
        region.build()
        problems = region.check()
        assert any("never excluded" in problem for problem in problems)

    def test_an_authored_asset_replacing_nothing_ships_with_no_footprint(self, region) -> None:
        """The authored door's ordinary case (`P5-10`): a prop that claims no
        stems has no footprint, and that is not the stem mismatch `validate`
        reports — mutation: restore the `is None` branch to unconditional and
        this fails on "no excluded_bounds"."""
        self.hero(region, stems=(), excluded=False)
        region.build()
        [entry] = self.landmarks_document(region)["landmarks"]
        assert entry["replaces_source_ids"] == []
        assert entry["excluded_bounds"] is None
        assert region.check() == []

    def test_an_orphaned_exclusion_is_flagged(self, region) -> None:
        region.documents[BUILDINGS_MANIFEST_NAME]["excluded"] = {
            "orphan": [[0.0, 0.0, 0.0], [10.0, 10.0, 10.0]]
        }
        region.build()
        problems = region.check()
        assert any("belong to no landmark" in problem for problem in problems)

    def test_a_position_off_its_footprint_is_flagged(self, region) -> None:
        """The authored centroid should stand on what it replaced — a config
        pasted from the wrong building fails here, not in a drive."""
        self.hero(region)
        region.documents[BUILDINGS_MANIFEST_NAME]["excluded"]["hero_a"] = [
            [150.0, 0.0, 100.0],
            [170.0, 300.0, 120.0],
        ]
        region.build()
        problems = region.check()
        assert any("off the footprint" in problem for problem in problems)

    # -- mesh-sourced heroes (`P3-6` amendment) ----------------------------

    PAINT: ClassVar[SourcePaint] = SourcePaint(
        wall=Material("wall", (134, 128, 119), 42.0, "test", (41.0, 43.0)),
        ribbon=Material("ribbon", (61, 72, 83), 12.0, "test", (11.0, 13.0)),
        roof=Material("roof", (90, 96, 99), 22.0, "test", (21.0, 23.0)),
        base=Material("base", (114, 110, 102), 30.0, "test", (29.0, 31.0)),
        ribbon_first_m=15.0,
        ribbon_pitch_m=4.8,
        ribbon_thickness_m=1.5,
        ribbon_count=10,
        base_below_m=8.0,
    )

    def mesh_hero(self, region, *, built: bool = True):
        """A `source_paint` hero, with its built model and assets record.

        `built` also writes the `.glb` and the `landmark_assets.json` entry
        the landmarks stage would have; a test drops it to make the manifest
        claim a model nothing built.
        """
        landmark = self.hero(region)
        landmark = replace(
            landmark,
            asset="res://assets/generated/landmarks/hero.glb",
            rot_y_deg=0.0,
            source_paint=self.PAINT,
            triangle_budget=120_000,
        )
        region.city = replace(region.city, landmarks=(landmark,))
        if built:
            (region.out_dir / "landmarks").mkdir(exist_ok=True)
            (region.out_dir / "landmarks" / "hero.glb").write_bytes(b"glb")
            region.documents[ASSETS_NAME]["assets"] = [
                {
                    "id": "hero",
                    "path": "landmarks/hero.glb",
                    "triangles": 99_577,
                    "bytes": 3,
                    "stems": ["hero_a"],
                }
            ]
        return landmark

    def test_a_mesh_sourced_hero_ships_its_model(self, region) -> None:
        self.mesh_hero(region)
        region.build()
        manifest = region.manifest()

        assert manifest["landmark_assets"] == ["landmarks/hero.glb"]
        assert "landmarks/hero.glb" in shipped(manifest)
        assert region.check() == []

    def test_the_entry_carries_its_triangle_budget(self, region) -> None:
        """The in-engine verifier reads the ceiling from the entry it grades —
        config data, not a constant it could drift from."""
        self.mesh_hero(region)
        region.build()
        [entry] = self.landmarks_document(region)["landmarks"]
        assert entry["triangle_budget"] == 120_000

    def test_a_missing_built_model_is_flagged(self, region) -> None:
        """Unlike the authored heroes, the built ones are files this out-tree
        must contain — `shipped()` lists them and `_check_files` stats them."""
        self.mesh_hero(region)
        region.build()
        (region.out_dir / "landmarks" / "hero.glb").unlink()
        problems = region.check()
        assert any("landmarks/hero.glb" in p and "does not exist" in p for p in problems)

    def test_a_model_built_after_the_manifest_is_flagged(self, region) -> None:
        """A stale manifest names yesterday's asset set; the assets document
        is the side a rebuild moves first."""
        self.mesh_hero(region, built=False)
        region.build()
        (region.out_dir / "landmarks").mkdir(exist_ok=True)
        (region.out_dir / "landmarks" / "hero.glb").write_bytes(b"glb")
        region.documents[ASSETS_NAME]["assets"] = [
            {
                "id": "hero",
                "path": "landmarks/hero.glb",
                "triangles": 1,
                "bytes": 3,
                "stems": ["hero_a"],
            }
        ]
        problems = region.check()
        assert any("not in city.json's landmark_assets" in p for p in problems)

    def test_an_asset_disagreeing_with_its_built_model_is_flagged(self, region) -> None:
        self.mesh_hero(region)
        region.build()
        document = self.landmarks_document(region)
        document["landmarks"][0]["asset"] = "res://assets/authored/landmarks/hero.glb"
        (region.out_dir / LANDMARKS_NAME).write_text(json.dumps(document), encoding="utf-8")
        problems = validate(region.city, REGION, out_root=region.out_root)
        assert any("does not match its built model" in p for p in problems)


class TestShippedList:
    """`--list`, which `tools/sync_generated.sh` copies from (`P1-7`).

    The sync script exists so the game's asset directory is the manifest's
    contents and nothing else. What makes that true is that the list comes from
    here rather than from a directory listing on either side.
    """

    def test_every_named_file_is_listed_and_exists(self, region) -> None:
        region.build()
        names = shipped(read_manifest(region.city, REGION, out_root=region.out_root))

        assert names
        for name in names:
            assert (region.out_dir / name).exists(), name

    def test_the_manifest_is_not_in_its_own_list(self, region) -> None:
        """A caller syncing a region copies this plus `city.json`. Listing the
        manifest inside itself would also change the shipped-file count the
        build reports."""
        region.build()

        assert CITY_NAME not in shipped(
            read_manifest(region.city, REGION, out_root=region.out_root)
        )

    def test_a_stale_manifest_is_refused_rather_than_listed(self, region) -> None:
        """The copy must not be the one thing that reads a mismatched schema
        happily — it is the step that puts files in front of the engine."""
        region.build()
        manifest = region.manifest()
        manifest["schema_version"] = CITY_SCHEMA + 1
        (region.out_dir / CITY_NAME).write_text(json.dumps(manifest), encoding="utf-8")

        with pytest.raises(ValueError, match=r"python -m pipeline\.export"):
            read_manifest(region.city, REGION, out_root=region.out_root)


class TestStaleInputs:
    def test_a_missing_intermediate_names_the_command_that_writes_it(self, region) -> None:
        (region.out_dir / SURFACE_MANIFEST_NAME).unlink()

        with pytest.raises(FileNotFoundError, match=r"python -m pipeline\.surface"):
            build_region(region.city, REGION, out_root=region.out_root)

    def test_a_schema_from_the_future_is_refused(self, region) -> None:
        region.documents[ROADGRAPH_NAME]["schema_version"] = ROADGRAPH_SCHEMA + 1

        with pytest.raises(ValueError, match=r"python -m pipeline\.roads"):
            region.build()


class TestValidation:
    def test_a_complete_set_has_no_problems(self, region) -> None:
        region.build()

        assert region.check() == []

    def test_a_tile_whose_mesh_never_got_written(self, region) -> None:
        region.build()
        (region.out_dir / "tiles" / "t_01_00_lod0.glb").unlink()

        assert region.check() == ["city.json names tiles/t_01_00_lod0.glb, which does not exist"]

    def test_an_empty_asset_counts_as_missing(self, region) -> None:
        region.build()
        (region.out_dir / SURFACE_DIR / "t_01_00.glb").write_bytes(b"")

        assert region.check() == [f"{SURFACE_DIR}/t_01_00.glb is empty"]

    def test_a_fare_node_naming_an_edge_the_graph_lost(self, region) -> None:
        """Re-running the road stage renumbers edges. Every `nearest_edge`
        written before it then names a different street, or none at all."""
        region.build()
        region.documents[FARES_NAME]["nodes"][0]["nearest_edge"] = 999

        assert region.check() == [
            "1 fare nodes name an edge roadgraph.json does not have: ['f_001']"
        ]

    def test_a_street_spot_naming_an_edge_the_graph_lost(self, region) -> None:
        """A street spot names its edge the way a node does, and goes stale the
        same way."""
        region.build()
        node = dict(region.documents[FARES_NAME]["nodes"][0])
        region.documents[FARES_NAME]["street"] = [{**node, "id": "s_0001", "nearest_edge": 999}]

        assert region.check() == [
            "1 fare nodes name an edge roadgraph.json does not have: ['s_0001']"
        ]

    def test_an_edge_t_off_the_end_of_its_edge(self, region) -> None:
        region.build()
        region.documents[FARES_NAME]["nodes"][0]["edge_t"] = 1.5

        assert region.check() == ["1 fare nodes have an edge_t outside [0, 1]: ['f_001']"]

    def test_a_fare_node_hosted_by_an_off_grade_edge(self, region) -> None:
        """`Q15`, and it is a staleness check rather than a graph one.

        `fares.py` cannot write this any more, so what reaches here is a
        `fares.json` built before that restriction and left in the output
        directory through a `--from` rebuild — the case the unit tests cannot
        see, because they grade the code, and `off_grade_nearer` cannot either,
        because a skipped stage prints nothing.
        """
        region.build()
        region.documents[ROADGRAPH_NAME]["edges"][0]["elevation_level"] = 1

        assert region.check() == [
            "1 fare nodes name an off-grade edge, so their height came off a deck "
            "or a tunnel rather than the street (`Q15`): ['f_001']"
        ]

    def test_a_document_left_over_from_another_region(self, region) -> None:
        """Each document is perfectly valid on its own. Only the set is wrong."""
        region.build()
        region.documents[ROADGRAPH_NAME]["region_id"] = "elsewhere"

        assert region.check() == [
            "roadgraph.json is for hong_kong/elsewhere, city.json for hong_kong/middle"
        ]

    def test_an_edge_with_no_node_at_its_end(self, region) -> None:
        region.build()
        region.documents[ROADGRAPH_NAME]["edges"][0]["to"] = 77

        assert region.check() == [f"1 edges reference a node that does not exist: [{_EDGE_ID}]"]

    def test_a_turn_restriction_pointing_at_nothing(self, region) -> None:
        region.build()
        region.documents[ROADGRAPH_NAME]["turn_restrictions"][0]["to_edge"] = 900

        assert region.check() == ["1 turn restrictions reference something that does not exist"]

    def test_a_manifest_left_over_from_a_smaller_build(self, region) -> None:
        """The failure `bounds_game` has: a manifest from a previous run is
        still schema-valid and describes a region that no longer exists."""
        region.build()
        manifest = region.manifest()
        manifest["bounds_game"] = {"min": [0.0, 0.0, 0.0], "max": [10.0, 10.0, 10.0]}
        (region.out_dir / CITY_NAME).write_text(json.dumps(manifest), encoding="utf-8")

        problems = region.check()

        assert len(problems) == 4
        assert all("outside bounds_game" in problem for problem in problems)

    def test_a_tile_the_manifest_forgot(self, region) -> None:
        """A stale manifest is self-consistent by definition — its tile list and
        its bounds were written together. Only `buildings.json` can say a tile
        is missing from it."""
        region.build()
        manifest = region.manifest()
        del manifest["tiles"][1]
        (region.out_dir / CITY_NAME).write_text(json.dumps(manifest), encoding="utf-8")

        assert region.check() == ["1 tiles in buildings.json are not in city.json: ['t_01_00']"]

    def test_a_tile_the_building_stage_never_built(self, region) -> None:
        region.build()
        manifest = region.manifest()
        manifest["tiles"][1]["id"] = "t_09_09"
        (region.out_dir / CITY_NAME).write_text(json.dumps(manifest), encoding="utf-8")

        assert region.check() == [
            "1 tiles in buildings.json are not in city.json: ['t_01_00']",
            "1 tiles in city.json were not built by buildings.json: ['t_09_09']",
        ]

    def test_two_tiles_with_the_same_id(self, region) -> None:
        region.build()
        manifest = region.manifest()
        manifest["tiles"][1]["id"] = manifest["tiles"][0]["id"]
        (region.out_dir / CITY_NAME).write_text(json.dumps(manifest), encoding="utf-8")

        assert "two tiles share the id t_00_00" in region.check()


class TestStub:
    """`stub` (`P3-3c`): road inside one junction cluster, crossed and never driven."""

    def test_both_ends_in_one_cluster_is_a_stub(self) -> None:
        assert _is_stub((1, 2), {1: 0, 2: 0})

    def test_ends_in_two_clusters_or_one_outside_are_not(self) -> None:
        assert not _is_stub((1, 2), {1: 0, 2: 1})
        assert not _is_stub((1, 3), {1: 0, 2: 0})
        assert not _is_stub((3, 4), {})

    def test_an_edge_the_graph_does_not_hold_is_not(self) -> None:
        assert not _is_stub(None, {1: 0})


def test_the_game_reads_the_same_optional_keys_in_the_same_order() -> None:
    """`CityManifest.OPTIONAL_ASSET_KEYS` mirrors `OPTIONAL_ASSET_KEYS`: a key one
    side lacks is an asset the game never loads, or one it lists and never ships."""
    source = (Path(__file__).parents[2] / "game/scripts/city/city_manifest.gd").read_text()
    table = source.split("const OPTIONAL_ASSET_KEYS: PackedStringArray = [", 1)[1]
    # Each key's note sits above it as a comment, and a note may hold a bracket.
    rows = [line.strip() for line in table.split("\n]", 1)[0].splitlines()]
    game = [row.strip(",").strip('"') for row in rows if row and not row.startswith("#")]
    assert game == list(OPTIONAL_ASSET_KEYS)
