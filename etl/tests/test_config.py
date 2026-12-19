"""City config loading tests.

These also serve as the check that `hong_kong.yaml` stays consistent with
docs/DATA_SOURCES.md — a config that parses but describes the wrong place is
the expensive failure here, not a syntax error.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml

from pipeline.config import (
    CONFIG_PATH,
    SIDES,
    SUPPORTED_SCHEMA,
    SurfaceClass,
    _paged_source,
    load_config,
)


@pytest.fixture
def rewrite(tmp_path: Path):
    """Load the real config, mutate it, and write it somewhere disposable.

    Mutating the real file beats a hand-written fixture: a stub would drift out
    of step with the schema and keep passing while the real config broke.

    The certs directory is mirrored beside the relocated yaml because the real
    config spans both: `extra_cas` paths resolve against the yaml's own
    directory, and a relocation that dropped them would fail the load for
    every test here, whatever it was actually testing.
    """

    def _rewrite(mutate) -> Path:
        document = yaml.safe_load((CONFIG_PATH).read_text(encoding="utf-8"))
        mutate(document)
        path = tmp_path / "hong_kong.yaml"
        path.write_text(yaml.safe_dump(document), encoding="utf-8")
        certs = CONFIG_PATH.parent / "certs"
        if certs.is_dir():
            shutil.copytree(certs, tmp_path / "certs", dirs_exist_ok=True)
        return path

    return _rewrite


def test_hong_kong_loads(hong_kong) -> None:
    assert hong_kong.id == "hong_kong"
    assert hong_kong.projected_crs == "EPSG:2326"
    assert hong_kong.geodetic_crs == "EPSG:4326"
    assert hong_kong.sources


def test_wan_chai_region_matches_the_documented_corridor(hong_kong) -> None:
    bounds = hong_kong.projected_bounds("wan_chai")
    assert bounds.width_m == pytest.approx(1650.0, abs=50.0)
    assert bounds.height_m == pytest.approx(900.0, abs=50.0)


def test_game_transform_puts_the_region_next_to_the_origin(hong_kong) -> None:
    """Large absolute coordinates cost float precision in the engine, which is
    the reason for a local origin at all.

    Checks the corner furthest from the origin — the south-east one, since the
    origin sits north-west (Q7) — because that is where any drift shows up.
    """
    transform = hong_kong.game_transform("wan_chai")
    bounds = hong_kong.projected_bounds("wan_chai")
    x, _, z = transform.to_game(bounds.max_easting, bounds.min_northing)
    assert 0.0 < x < 2000.0
    assert 0.0 < z < 1000.0


class TestCityOffset:
    """Q10: regions keep local origins, and carry their offset in a shared frame."""

    def test_offset_reconciles_the_region_and_city_frames_exactly(self, hong_kong) -> None:
        """The property the whole scheme rests on: a region-local position plus
        its offset is the city-space position, for every point.

        Exact rather than approximate — both legs are pure translation, so any
        drift here would mean an arithmetic error, not float noise.
        """
        region = hong_kong.game_transform("wan_chai")
        city = hong_kong.city_transform()
        offset = hong_kong.city_offset("wan_chai")
        bounds = hong_kong.projected_bounds("wan_chai")

        corners = [
            (bounds.min_easting, bounds.max_northing),
            (bounds.max_easting, bounds.min_northing),
            (836000.0, 815900.0),
        ]
        for easting, northing in corners:
            local = region.to_game(easting, northing, 12.5)
            in_city = city.to_game(easting, northing, 12.5)
            assert tuple(local[i] + offset[i] for i in range(3)) == pytest.approx(in_city)

    def test_offset_is_non_negative(self, hong_kong) -> None:
        """City origin is the city's NW corner, so every region lies east and
        south of it. A negative component means a region outside the city."""
        x, _, z = hong_kong.city_offset("wan_chai")
        assert x >= 0.0
        assert z >= 0.0

    def test_region_frame_stays_local(self, hong_kong) -> None:
        """The reason for keeping a per-region origin at all: the geometry the
        player drives through must stay near zero, where float32 is precise.

        Wan Chai sits ~38 km out in city space, where float32 resolves to ~4 mm.
        """
        bounds = hong_kong.projected_bounds("wan_chai")
        region = hong_kong.game_transform("wan_chai")
        far_corner = region.to_game(bounds.max_easting, bounds.min_northing)
        assert max(abs(v) for v in far_corner) < 2000.0

        city = hong_kong.city_transform()
        assert city.to_game(bounds.max_easting, bounds.min_northing)[0] > 30_000.0

    def test_city_origin_does_not_move_when_a_region_is_added(self, rewrite) -> None:
        """The stability requirement, stated as a test.

        A frame derived from the regions defined so far would shift each time one
        was added, silently relocating every region already published against the
        old value. Anchoring on declared city bounds is what prevents that.
        """
        before = load_config().city_transform()

        def add_region(doc: dict[str, Any]) -> None:
            doc["regions"]["sham_shui_po"] = {
                "name": "Sham Shui Po",
                "bounds": {"west": 114.155, "east": 114.167, "south": 22.326, "north": 22.334},
                "tile_size_m": 150.0,
            }

        after = load_config(rewrite(add_region)).city_transform()
        assert after == before

    def test_region_outside_the_city_bounds_is_rejected(self, rewrite) -> None:
        """It would still produce coordinates — just with a negative offset,
        placing the region north or west of the frame everything else uses."""

        def move_region_out(doc: dict[str, Any]) -> None:
            doc["regions"]["wan_chai"]["bounds"]["east"] = 120.0

        with pytest.raises(ValueError, match="outside the city bounds"):
            load_config(rewrite(move_region_out))


def test_missing_city_bounds_is_rejected(rewrite) -> None:
    root = rewrite(lambda doc: doc.pop("bounds"))
    with pytest.raises(ValueError, match="bounds"):
        load_config(root)


class TestBuildingStyle:
    """P1-2's palette and LOD tiers are tuning data, so they are validated here
    rather than trusted at the point of use."""

    def test_it_loads(self, hong_kong) -> None:
        style = hong_kong.buildings
        assert "BUILDING" in style.classes
        assert style.height_bands[-1].up_to_m == float("inf")
        # Finest first. Not "the first is 0.0" — an exact-weld tier is a
        # shipping decision, and Wan Chai stopped shipping one when `P2-1`'s
        # review found LOD1 indistinguishable at closest range.
        assert style.lod_cell_sizes_m[0] == min(style.lod_cell_sizes_m)

    def test_the_ground_is_tiled_without_jitter_and_with_a_sink(self, hong_kong) -> None:
        """`P3-10` put the terrain class in `classes`, which `P1-2` had kept it
        out of because the LandsD terrain ships a 45-megapixel JPEG per sheet.
        The rule it was protecting is unchanged and lives in `verify_tiles.gd` —
        the tile output carries no textures — and `buildings._ground` is what
        keeps it true. What this asserts is the two settings the ground cannot
        be tiled *correctly* without: no jitter, because it arrives as a handful
        of sheet-sized meshes rather than one mesh per object, and a sink,
        because `roads.py` lays the level-0 carriageway coplanar with it."""
        style = hong_kong.buildings
        assert style.terrain_class in style.classes
        assert style.jitter_for(style.terrain_class) == 0.0
        assert style.jitter_for("BUILDING") > 0.0
        assert style.ground_sink_m > 0.0

    def test_structure_is_a_building_class(self, hong_kong) -> None:
        """The mirror of the rule above, and for the opposite reason. `P2-7`
        lays the off-grade carriageway on this class and is accepted against the
        *shipped* tiles, so structure the ETL alone can see would put the road
        in the right place relative to nothing the player ever meets."""
        assert hong_kong.buildings.structure_class in hong_kong.buildings.classes

    def test_surface_class_reads_the_palette_rather_than_a_new_key(self, hong_kong) -> None:
        """`P3-7`'s per-vertex marker is derived, not configured — hard rule 3.
        The distinction the shader needs is one the palette has always drawn: a
        class with a flat `class_materials` entry is a thing whose colour does not
        depend on how tall it is, which is exactly the set with no floors to
        band. A second city gets the right answer from its own palette."""
        style = hong_kong.buildings

        assert style.surface_class("BUILDING") == SurfaceClass.FACADE
        assert style.surface_class(style.terrain_class) == SurfaceClass.GROUND
        assert style.surface_class(style.structure_class) == SurfaceClass.STRUCTURE

    def test_an_unknown_class_bands_like_a_building(self, hong_kong) -> None:
        """`FACADE` is the fallback rather than a listed case, and that is the
        safe direction: a new massing class reads as a building until someone
        gives it a flat colour, and one that must not be banded announces itself
        by needing a colour that height cannot supply."""
        assert hong_kong.buildings.surface_class("VEGETATION") == SurfaceClass.FACADE

    def test_a_structure_class_that_is_never_tiled_is_rejected(self, rewrite) -> None:
        # A name that is not in `classes` rather than the terrain class, which
        # used to stand in for one and has been tiled since `P3-10`.
        def use_untiled(doc: dict[str, Any]) -> None:
            doc["buildings"]["structure_class"] = "VEGETATION"

        with pytest.raises(ValueError, match="which is not in classes"):
            load_config(rewrite(use_untiled))

    def test_unordered_height_bands_are_rejected(self, rewrite) -> None:
        """`colour_for` returns the first band a height fits, so an out-of-order
        table silently paints towers with the shophouse colour."""

        def shuffle(doc: dict[str, Any]) -> None:
            doc["buildings"]["material_assignment"]["unsurveyed"]["by_height"].reverse()

        with pytest.raises(ValueError, match="ascending"):
            load_config(rewrite(shuffle))

    def test_a_closed_last_band_is_rejected(self, rewrite) -> None:
        """Without an open-ended band there is no colour for a building taller
        than the table — and those are what a Hong Kong skyline is read by."""

        def close_it(doc: dict[str, Any]) -> None:
            doc["buildings"]["material_assignment"]["unsurveyed"]["by_height"][-1]["up_to_m"] = (
                500.0
            )

        with pytest.raises(ValueError, match=r"\.inf"):
            load_config(rewrite(close_it))

    def test_a_malformed_colour_is_rejected(self, rewrite) -> None:
        def break_colour(doc: dict[str, Any]) -> None:
            doc["materials"]["render_warm"]["colour"] = "beige"

        with pytest.raises(ValueError, match="#rrggbb"):
            load_config(rewrite(break_colour))

    def test_lod_cell_sizes_must_coarsen(self, rewrite) -> None:
        def invert(doc: dict[str, Any]) -> None:
            doc["buildings"]["lod_cell_sizes_m"] = [4.0, 1.5, 0.0]

        with pytest.raises(ValueError, match="coarsest last"):
            load_config(rewrite(invert))

    def test_a_class_may_override_the_lod_cell_sizes(self, hong_kong) -> None:
        """Infrastructure is thinner than the cell that decimates a building, so
        one cell size for both folds a flyover deck into a sliver (`P2-1`)."""
        style = hong_kong.buildings
        assert style.cell_size_m("INFRASTRUCTURE", 1) < style.cell_size_m("BUILDING", 1)
        assert style.cell_size_m("BUILDING", 1) == style.lod_cell_sizes_m[1]

    def test_an_unoverridden_class_takes_the_default_table(self, hong_kong) -> None:
        style = hong_kong.buildings
        for level in range(len(style.lod_cell_sizes_m)):
            assert style.cell_size_m("BUILDING", level) == style.lod_cell_sizes_m[level]

    def test_class_lod_override_must_name_a_real_class(self, rewrite) -> None:
        """The same trap as `class_materials`: a misspelling parses, loads, and
        silently overrides nothing."""

        def misspell(doc: dict[str, Any]) -> None:
            doc["buildings"]["class_lod_cell_sizes_m"] = {"INFRASTRUCTUR": [0.0, 0.5, 1.0]}

        with pytest.raises(ValueError, match="not in classes"):
            load_config(rewrite(misspell))

    def test_class_lod_override_must_match_the_tier_count(self, rewrite) -> None:
        """A short table index-errors partway through a build, after the
        expensive read; a long one describes tiers that never exist."""

        def truncate(doc: dict[str, Any]) -> None:
            # One short of whatever the city declares, so the test cannot go
            # vacuous the next time the tier count changes.
            short = doc["buildings"]["lod_cell_sizes_m"][:-1]
            doc["buildings"]["class_lod_cell_sizes_m"] = {"INFRASTRUCTURE": short}

        with pytest.raises(ValueError, match="tiers"):
            load_config(rewrite(truncate))

    def test_class_lod_override_must_coarsen(self, rewrite) -> None:
        def invert(doc: dict[str, Any]) -> None:
            doc["buildings"]["class_lod_cell_sizes_m"] = {"INFRASTRUCTURE": [1.0, 0.5, 0.0]}

        with pytest.raises(ValueError, match="coarsest last"):
            load_config(rewrite(invert))

    def test_the_collision_cell_is_stated_per_class_like_the_tiers(self, hong_kong) -> None:
        """`P5-12`: the collider's cell is its own value, and the shipped one
        equals the finest tier's for every class — by value, not by reference,
        which the sibling test in `test_buildings.py` mutates to prove."""
        style = hong_kong.buildings
        assert style.collision_cell_size_m("BUILDING") == style.collision_cell_m
        assert style.collision_cell_size_m("INFRASTRUCTURE") < style.collision_cell_m
        for class_id in style.classes:
            assert style.collision_cell_size_m(class_id) == style.cell_size_m(class_id, 0)

    def test_the_occluder_cell_is_stated_per_class_like_the_collider(self, hong_kong) -> None:
        """`P5-13`: the occluder's cell is its own value, and the shipped one
        equals the coarsest tier's for every occluder class — by value, not by
        reference, so the tier-1 collapse the occluder is today is a choice a
        sweep can move. Buildings and structure, no ground."""
        style = hong_kong.buildings
        coarsest = len(style.lod_cell_sizes_m) - 1
        assert len(style.occluder_cell_m) == len(style.lod_cell_sizes_m)
        for level in style.occluder_tiers():
            cell = style.occluder_cell_m[level]
            assert style.occluder_cell_size_m("BUILDING", level) == cell
            assert style.occluder_cell_size_m("INFRASTRUCTURE", level) < cell
        assert style.terrain_class not in style.occluder_classes
        assert set(style.occluder_classes) <= set(style.classes)
        for class_id in style.occluder_classes:
            assert style.occluder_cell_size_m(class_id, coarsest) == style.cell_size_m(
                class_id, coarsest
            )

    def test_the_occluder_cell_is_required_and_not_negative(self, rewrite) -> None:
        def drop(doc: dict[str, Any]) -> None:
            del doc["buildings"]["occluder_cell_m"]

        def negate(doc: dict[str, Any]) -> None:
            doc["buildings"]["occluder_cell_m"] = [-1.0, 4.0]

        def misspell(doc: dict[str, Any]) -> None:
            doc["buildings"]["class_occluder_cell_m"] = {"INFRA": 1.0}

        with pytest.raises(ValueError, match="occluder_cell_m"):
            load_config(rewrite(drop))
        with pytest.raises(ValueError, match="not be negative"):
            load_config(rewrite(negate))
        with pytest.raises(ValueError, match="not in classes"):
            load_config(rewrite(misspell))

    def test_the_occluder_policy_is_one_entry_per_tier_and_null_means_none(self, rewrite) -> None:
        """`P5-17` (`Q122`): the list is per tier, `null` is a tier with no
        occluder, and a scalar or a list of the wrong length is refused — the
        list exists so a reader can see which tiers pay, and a broadcast scalar
        would hide that again."""

        def scalar(doc: dict[str, Any]) -> None:
            doc["buildings"]["occluder_cell_m"] = 4.0

        def short(doc: dict[str, Any]) -> None:
            doc["buildings"]["occluder_cell_m"] = [4.0]

        def near_only(doc: dict[str, Any]) -> None:
            doc["buildings"]["occluder_cell_m"] = [4.0, None]

        def none_at_all(doc: dict[str, Any]) -> None:
            doc["buildings"]["occluder_cell_m"] = [None, None]

        with pytest.raises(ValueError, match="one cell per tier"):
            load_config(rewrite(scalar))
        with pytest.raises(ValueError, match="lod_cell_sizes_m has 2"):
            load_config(rewrite(short))
        style = load_config(rewrite(near_only)).buildings
        assert style.occluder_cell_m == (4.0, None)
        assert style.occluder_tiers() == (0,)
        assert style.occluder_cell_size_m("BUILDING", 1) is None
        assert style.occluder_cell_size_m("INFRASTRUCTURE", 0) == 1.0
        bare = load_config(rewrite(none_at_all)).buildings
        assert bare.occluder_tiers() == ()

    def test_occluder_classes_must_name_real_classes(self, rewrite) -> None:
        def misspell(doc: dict[str, Any]) -> None:
            doc["buildings"]["occluder_classes"] = ["BUILDINGS"]

        with pytest.raises(ValueError, match="not in classes"):
            load_config(rewrite(misspell))

    def test_the_collision_cell_is_required(self, rewrite) -> None:
        def drop(doc: dict[str, Any]) -> None:
            del doc["buildings"]["collision_cell_m"]

        with pytest.raises(ValueError, match="collision_cell_m"):
            load_config(rewrite(drop))

    def test_a_negative_collision_cell_is_rejected(self, rewrite) -> None:
        def negate(doc: dict[str, Any]) -> None:
            doc["buildings"]["collision_cell_m"] = -1.0

        with pytest.raises(ValueError, match="negative"):
            load_config(rewrite(negate))

    def test_class_collision_override_must_name_a_real_class(self, rewrite) -> None:
        def misspell(doc: dict[str, Any]) -> None:
            doc["buildings"]["class_collision_cell_m"] = {"INFRASTRUCTUR": 0.5}

        with pytest.raises(ValueError, match="not in classes"):
            load_config(rewrite(misspell))

    def test_jitter_outside_zero_to_one_is_rejected(self, rewrite) -> None:
        def overdo_it(doc: dict[str, Any]) -> None:
            doc["buildings"]["colour_jitter"] = 1.5

        with pytest.raises(ValueError, match="colour_jitter"):
            load_config(rewrite(overdo_it))

    def test_a_class_jitter_wins_over_the_default(self, hong_kong) -> None:
        style = hong_kong.buildings
        assert style.jitter_for(style.terrain_class) == 0.0
        assert style.jitter_for("BUILDING") == style.colour_jitter

    def test_class_jitter_override_must_name_a_real_class(self, rewrite) -> None:
        """The same trap as `class_materials` and `class_lod_cell_sizes_m`: a
        misspelling parses, loads, and silently overrides nothing — and the
        symptom here is the ground rendering in six shades, which reads as a
        source defect rather than as a typo."""

        def misspell(doc: dict[str, Any]) -> None:
            doc["buildings"]["class_colour_jitter"] = {"TERRAIN(TP)": 0.0}

        with pytest.raises(ValueError, match="not in classes"):
            load_config(rewrite(misspell))

    @pytest.mark.parametrize("value", [1.5, -0.1, float("nan"), float("inf")])
    def test_class_jitter_outside_zero_to_one_is_rejected(self, rewrite, value) -> None:
        """The same range as the default, through the same helper.

        `.nan` and `.inf` are in here for `P2-7`'s reason rather than for
        completeness: YAML 1.1 resolves both, and a NaN passes every sign test
        then makes every comparison it feeds silently false. `0.0 <= value`
        happens to reject it, which is the property worth pinning down."""

        def overdo_it(doc: dict[str, Any]) -> None:
            doc["buildings"]["class_colour_jitter"] = {"BUILDING": value}

        with pytest.raises(ValueError, match=r"class_colour_jitter\.BUILDING"):
            load_config(rewrite(overdo_it))

    @pytest.mark.parametrize("value", [-0.1, 99.0, float("nan"), float("inf")])
    def test_facade_hue_strength_outside_its_bound_is_rejected(self, rewrite, value) -> None:
        """⚠️ The ceiling exists to make this test two-sided, and that is the
        whole point of it. A one-sided `< 0.0` guard admits `.nan` and `.inf`,
        and a NaN strength reaches `np.clip(np.round(nan)).astype(np.uint8)`,
        which miscolours every surveyed building without raising anything."""

        def overdo_it(doc: dict[str, Any]) -> None:
            doc["buildings"]["facade_hue"]["strength"] = value

        with pytest.raises(ValueError, match=r"facade_hue\.strength"):
            load_config(rewrite(overdo_it))

    @pytest.mark.parametrize("value", [-0.1, 1.1, float("nan"), float("inf")])
    def test_facade_hue_vegetation_max_outside_its_bound_is_rejected(self, rewrite, value) -> None:
        """A fraction, so the ceiling is 1.0 rather than a taste limit — and it
        is two-sided for the same NaN reason as `strength` above."""

        def overdo_it(doc: dict[str, Any]) -> None:
            doc["buildings"]["facade_hue"]["vegetation_max"] = value

        with pytest.raises(ValueError, match=r"facade_hue\.vegetation_max"):
            load_config(rewrite(overdo_it))

    @pytest.mark.parametrize("value", [-0.1, 1.5])
    def test_facade_hue_band_lightness_outside_its_bound_is_rejected(self, rewrite, value) -> None:
        """`Q240`: a share of a measured step, so 0 to 1 and never an amplifier."""

        def overdo_it(doc: dict[str, Any]) -> None:
            doc["buildings"]["facade_hue"]["band_lightness"] = value

        with pytest.raises(ValueError, match=r"facade_hue\.band_lightness"):
            load_config(rewrite(overdo_it))

    def test_facade_hue_needs_a_source(self, rewrite) -> None:
        """`strength` alone colours nothing, so the pair is refused rather than
        silently ignored."""

        def drop_source(doc: dict[str, Any]) -> None:
            del doc["buildings"]["facade_hue"]["source"]

        with pytest.raises(ValueError, match="source"):
            load_config(rewrite(drop_source))

    @pytest.mark.parametrize("block", [{"grammar": "facade_grammar.json"}, {}, None])
    def test_a_retired_facade_survey_block_is_refused_rather_than_ignored(
        self, rewrite, block
    ) -> None:
        """`Q102`. The vision reader this block configured is gone, and so is
        the `TEXCOORD_1` payload it fed, so there is nothing left for the keys
        to name. Refusing is the point: silently ignoring a stale block in a
        clone's config would be a no-op nobody sees.

        ⚠️ **Parametrised over the null spelling deliberately.** A bare
        `facade_survey:` parses as `None`, so a truthiness test would wave
        through the one form a half-deleted block most likely leaves behind —
        which is the no-op this refusal exists to prevent, not an edge case.
        """

        def restore_block(doc: dict[str, Any]) -> None:
            doc["buildings"]["facade_survey"] = block

        with pytest.raises(ValueError, match="facade_survey is retired"):
            load_config(rewrite(restore_block))

    @pytest.mark.parametrize("spoil", ["drop", "zero"])
    def test_tiling_the_ground_without_a_sink_is_rejected(self, rewrite, spoil) -> None:
        """The silent failure this check exists for: `roads.py` lays the level-0
        carriageway at `terrain + 0.0`, so a tiled ground with no sink is
        coplanar with the road by construction and z-fights the length of the
        network. That reads as a rendering bug, not as a missing key.

        ⚠️ **An explicit `0.0` is the case worth parametrising for.** The first
        version of this check tested whether the *key* was present, which reads
        as equivalent and is not: `_measures` admits zero, so `ground_sink_m:
        0.0` loaded happily into exactly the coplanar state the message
        describes. Missing and zero have to arrive at the same error."""

        def spoil_it(doc: dict[str, Any]) -> None:
            if spoil == "drop":
                del doc["buildings"]["ground_sink_m"]
            else:
                doc["buildings"]["ground_sink_m"] = 0.0

        with pytest.raises(ValueError, match="ground_sink_m"):
            load_config(rewrite(spoil_it))

    def test_a_sink_without_a_tiled_ground_is_allowed(self, rewrite) -> None:
        """One direction only, on `structure_class`'s precedent. A city that
        samples the ground for road heights without drawing it has correct
        output, and refusing its unused key would reject it for nothing."""

        def stop_tiling_it(doc: dict[str, Any]) -> None:
            terrain = doc["buildings"]["terrain_class"]
            doc["buildings"]["classes"] = [
                name for name in doc["buildings"]["classes"] if name != terrain
            ]
            for table in (
                "class_materials",
                "class_colour_jitter",
                "class_lod_cell_sizes_m",
                "class_collision_cell_m",
            ):
                doc["buildings"][table].pop(terrain, None)
            # `concrete_paving` stays declared: until `P3-101` the ground was its
            # only reference and dropping the class stranded it
            # (`_check_every_material_is_used`); the basemap's `land_material`
            # wears it now.

        city = load_config(rewrite(stop_tiling_it))
        assert city.buildings.terrain_class not in city.buildings.classes

    @pytest.mark.parametrize("value", [-0.1, float("nan"), float("inf")])
    def test_an_unusable_ground_sink_is_rejected(self, rewrite, value) -> None:
        def spoil_it(doc: dict[str, Any]) -> None:
            doc["buildings"]["ground_sink_m"] = value

        with pytest.raises(ValueError, match="ground_sink_m"):
            load_config(rewrite(spoil_it))

    def test_missing_buildings_block_is_rejected(self, rewrite) -> None:
        with pytest.raises(ValueError, match="buildings"):
            load_config(rewrite(lambda doc: doc.pop("buildings")))

    def test_colour_comes_from_the_band_a_height_falls_in(self, hong_kong) -> None:
        style = hong_kong.buildings
        assert style.colour_for("BUILDING", 5.0) == style.height_bands[0].material.colour
        assert style.colour_for("BUILDING", 1_000.0) == style.height_bands[-1].material.colour

    def test_a_class_material_wins_over_the_bands(self, hong_kong) -> None:
        style = hong_kong.buildings
        flat = style.class_materials["INFRASTRUCTURE"]
        assert style.material_for("INFRASTRUCTURE", 5.0) is flat
        assert style.material_for("INFRASTRUCTURE", 200.0) is flat
        assert style.colour_for("INFRASTRUCTURE", 200.0) == flat.colour


def test_elevation_levels_map_grade_separation_to_deck_heights(hong_kong) -> None:
    assert hong_kong.deck_height_m(0) == 0.0
    assert hong_kong.deck_height_m(2) > hong_kong.deck_height_m(1) > hong_kong.deck_height_m(0)
    assert hong_kong.deck_height_m(-1) < 0.0


def test_unmapped_elevation_level_raises(hong_kong) -> None:
    """A tunnel dragged to 0.0 by a default would invent a junction with the
    road above it — silently, and only visible when traffic drives through a
    wall."""
    with pytest.raises(KeyError, match="ELEVATION 7"):
        hong_kong.deck_height_m(7)


def test_unknown_region_names_the_known_ones(hong_kong) -> None:
    with pytest.raises(KeyError, match="wan_chai"):
        hong_kong.region("central")


def test_schema_version_mismatch_is_rejected(rewrite) -> None:
    root = rewrite(lambda doc: doc.__setitem__("schema_version", SUPPORTED_SCHEMA + 1))
    with pytest.raises(ValueError, match="schema_version"):
        load_config(root)


def test_string_keyed_elevation_levels_are_rejected(rewrite) -> None:
    """YAML resolves bare -1 to an int and quoted "-1" to a str. The quoted form
    parses fine and produces a map no ELEVATION lookup can ever hit."""

    def quote_keys(doc: dict[str, Any]) -> None:
        doc["elevation_levels"] = {str(k): v for k, v in doc["elevation_levels"].items()}

    with pytest.raises(ValueError, match="not an integer"):
        load_config(rewrite(quote_keys))


def test_boolean_elevation_level_keys_are_rejected(rewrite) -> None:
    """PyYAML implements YAML 1.1, where a bare `on`/`off`/`yes`/`no` key
    resolves to a bool — and bool subclasses int, so a plain integer check waves
    it through. `off:` would then land on level 0, silently redefining the ground
    every road in the region sits on.

    Level 1 is removed first only because True == 1 as a dict key, so the two
    would collapse in the fixture before the loader ever saw them.
    """

    def add_bool_key(doc: dict[str, Any]) -> None:
        levels = {k: v for k, v in doc["elevation_levels"].items() if k != 1}
        levels[True] = 6.0
        doc["elevation_levels"] = levels

    with pytest.raises(ValueError, match="not an integer"):
        load_config(rewrite(add_bool_key))


def test_missing_ground_level_is_rejected(rewrite) -> None:
    root = rewrite(lambda doc: doc["elevation_levels"].pop(0))
    with pytest.raises(ValueError, match="level 0"):
        load_config(root)


class TestRoadNetwork:
    """The `roads:` block is mostly the publisher's schema rather than tuning,
    and a wrong column name there produces an attribute that is uniformly null
    rather than an error — so it is checked at load."""

    def test_the_shipped_mapping_matches_the_published_data_specification(self, hong_kong) -> None:
        roads = hong_kong.roads
        assert roads.centrelines.layer == "CENTERLINE"
        assert roads.centrelines.field("travel_direction") == "TRAVEL_DIRECTION"
        assert roads.turns.field("first_end") == "EDGE1END"
        # 1 = both ways, 3 = the digitised direction only, per the spec.
        assert roads.travel_directions == {1: "both", 3: "forward"}
        assert roads.source in hong_kong.sources

    def test_columns_are_deduplicated(self, hong_kong) -> None:
        """Two roles may name one column; reading it twice is an OGR error."""
        columns = hong_kong.roads.speed_limits.columns
        assert len(columns) == len(set(columns))

    def test_a_layer_missing_a_role_is_rejected(self, rewrite) -> None:
        def drop_direction(doc: dict[str, Any]) -> None:
            doc["roads"]["centrelines"]["fields"].pop("travel_direction")

        with pytest.raises(ValueError, match="travel_direction"):
            load_config(rewrite(drop_direction))

    def test_an_unknown_direction_word_is_rejected(self, rewrite) -> None:
        """`roadgraph.json` has a closed vocabulary. A typo here would ship a
        direction the game has no branch for."""

        def misspell(doc: dict[str, Any]) -> None:
            doc["roads"]["travel_directions"][3] = "one-way"

        with pytest.raises(ValueError, match="expected one of"):
            load_config(rewrite(misspell))

    def test_boolean_travel_direction_keys_are_rejected(self, rewrite) -> None:
        """The YAML 1.1 trap again: a bare `on:` key resolves to True, and
        True == 1 as a dict key, so it would silently redefine two-way."""

        def add_bool_key(doc: dict[str, Any]) -> None:
            codes = {k: v for k, v in doc["roads"]["travel_directions"].items() if k != 1}
            codes[True] = "forward"
            doc["roads"]["travel_directions"] = codes

        with pytest.raises(ValueError, match="not an integer"):
            load_config(rewrite(add_bool_key))

    def test_a_source_the_city_does_not_publish_is_rejected(self, rewrite) -> None:
        def rename(doc: dict[str, Any]) -> None:
            doc["roads"]["source"] = "not_fetched"

        with pytest.raises(ValueError, match="not in sources"):
            load_config(rewrite(rename))

    def test_a_negative_simplify_tolerance_is_rejected(self, rewrite) -> None:
        def invert(doc: dict[str, Any]) -> None:
            doc["roads"]["simplify_tolerance_m"] = -1.0

        with pytest.raises(ValueError, match="simplify_tolerance_m"):
            load_config(rewrite(invert))

    def test_an_unknown_ground_source_is_rejected(self, rewrite) -> None:
        def mistype(doc: dict[str, Any]) -> None:
            doc["roads"]["ground"] = "sea level"

        with pytest.raises(ValueError, match="expected one of terrain, datum"):
            load_config(rewrite(mistype))

    def test_a_missing_roads_block_is_rejected(self, rewrite) -> None:
        with pytest.raises(ValueError, match="'roads'"):
            load_config(rewrite(lambda doc: doc.pop("roads")))

    def test_a_negative_kerb_is_rejected(self, rewrite) -> None:
        """A negative kerb turns the lip inside out, inverting its winding so it
        renders as a hole — plausible-looking output, which is why the loader
        refuses it rather than leaving it to be noticed in the engine."""

        def invert(doc: dict[str, Any]) -> None:
            doc["roads"]["surface"]["kerb_height_m"] = -0.15

        with pytest.raises(ValueError, match="kerb_height_m must not be negative"):
            load_config(rewrite(invert))


def _floored(surface):
    """The shipped surface with `Q95`'s floors put back on it.

    `P3-33c` took both to 0.0 on the user's call, which leaves every test below
    that pins the floor MECHANISM — the precedence, the fall-through, the
    inertness on 6.4 m — comparing 0.0 with 0.0. The mechanism is still shipped
    and still read (`_WIDTH`, the junction trim, a run past its rectangle), so it
    is pinned on the values it was tuned at rather than dropped.
    """
    from dataclasses import replace

    return replace(surface, floor_default_m=10.24, floor_by_min_speed_limit_kph={70: 12.48})


class TestCarriagewayFloor:
    """Which floor an edge takes, and which rule wins when two of them match.

    The precedence is the part worth pinning. Nothing downstream would fail
    loudly if the tables were consulted in the other order — an expressway
    flyover would simply be lifted to a 12.48 m floor and hang over its parapet,
    which is the defect `floor_by_elevation_level` exists to remove and which
    reads as ordinary road until someone drives it.

    🔴 **These were widening *factors* until `Q95`.** The values below are the
    metres the old multipliers drew — 6.4 x 1.6 = 10.24, 9.6 x 1.3 = 12.48 — so
    the precedence they pin is the same precedence, restated in the units the
    rule now works in.
    """

    def test_an_at_grade_road_takes_the_speed_rule(self, hong_kong) -> None:
        """🔴 **Both read 0.0 since `P3-33c` (`Q129`), on the user's call**: a
        level-0 ribbon's rails are its territory, so the floor no longer sets a
        drawn width and was taken off. ⚠️ That makes the two precedence tests
        below VACUOUS against the shipped config — 0.0 beats 0.0 — so the
        precedence itself is pinned on a synthetic surface in
        `test_the_level_rule_beats_the_speed_rule_on_any_values`. 10.24 and 12.48
        are the values to come back to."""
        surface = hong_kong.roads.surface
        assert surface.floor_for(50, elevation_level=0) == 0.0
        assert surface.floor_for(70, elevation_level=0) == 0.0

    def test_the_level_rule_beats_the_speed_rule_on_any_values(self, hong_kong) -> None:
        from dataclasses import replace

        surface = replace(
            hong_kong.roads.surface,
            floor_default_m=10.24,
            floor_by_min_speed_limit_kph={70: 12.48},
        )
        assert surface.floor_for(50, elevation_level=0) == 10.24
        assert surface.floor_for(70, elevation_level=0) == 12.48
        assert surface.floor_for(70, elevation_level=1) == 0.0

    def test_structure_is_drawn_at_its_authored_width(self, hong_kong) -> None:
        """0.0 means "no floor, draw it at its own width" — the ribbon has to
        stay on the deck `P2-7` put it on."""
        assert hong_kong.roads.surface.floor_for(50, elevation_level=1) == 0.0

    def test_the_level_rule_beats_a_speed_rule_that_also_matches(self, hong_kong) -> None:
        """The Wan Chai Interchange is both: signed at 70 and up on structure.
        A combined or speed-first reading would lift it to a 12.48 m floor."""
        assert hong_kong.roads.surface.floor_for(70, elevation_level=1) == 0.0

    def test_a_tunnel_is_drawn_at_its_authored_width(self, hong_kong) -> None:
        """🔴 **This test used to pin the opposite, and the reason it gave was
        refuted rather than outvoted.**

        It read: *"Level -1 is deliberately unconfigured. A tunnel has no deck
        to overhang, so there is no measured defect to fix."* The first sentence
        is about **overhang** and the defect is **intrusion** — a bore has no
        deck to hang over and it does have walls to hang into. Measured
        2026-09-02 with the clearance walk opened off-grade: `e489`
        CENTRAL-WAN CHAI BYPASS TUNNEL kept **0.25 m** clear of a 10.24 m
        ribbon, and **6.40 m** after. Every one of the 15 is now clear of its
        own bore.

        `Config.floor_for`'s docstring had already claimed this behaviour —
        "leaves levels 1 and -1 exactly as `P2-7` measured them" — while -1 fell
        through to `floor_default_m`, so the code and its own account of itself
        disagreed for as long as this stood.
        """
        surface = hong_kong.roads.surface
        assert surface.floor_by_elevation_level[-1] == 0.0
        assert surface.floor_for(70, elevation_level=-1) == 0.0

    def test_a_level_with_no_rule_falls_through_to_the_speed_rule(self, hong_kong) -> None:
        """Level 2 is declared in `elevation_levels` and no edge in the region
        uses it, so it is deliberately unconfigured — this file's floors are all
        measured and there is nothing to measure. A second deck arriving is what
        should add the rule, with a number behind it."""
        surface = _floored(hong_kong.roads.surface)
        assert 2 not in surface.floor_by_elevation_level
        assert surface.floor_for(70, elevation_level=2) == 12.48

    def test_a_level_zero_station_on_structure_takes_the_authored_width(self, hong_kong) -> None:
        """`Q23`. The edge is level 0 and signed at 50, so both at-grade rules
        match — and the station is still standing on a ramp deck."""
        surface = _floored(hong_kong.roads.surface)
        assert surface.floor_for(50, elevation_level=0, on_structure=True) == 0.0
        assert surface.floor_for(50, elevation_level=0, on_structure=False) == 10.24

    def test_the_level_rule_still_beats_the_station(self, hong_kong) -> None:
        """Ordering, and it is load bearing. `ISLAND EASTERN CORRIDOR`'s stub is
        level 1 with no structure found anywhere under it, so it takes the flat
        offset and reports every station as *off* structure. If the station won,
        that edge would go back to a 12.48 m floor and hang over a deck that is
        not there.
        """
        surface = hong_kong.roads.surface
        assert surface.floor_for(70, elevation_level=1, on_structure=False) == 0.0

    def test_a_station_off_structure_is_the_default(self, hong_kong) -> None:
        """A city with no deck sampling publishes `on_structure` false
        everywhere, and must be drawn exactly as it was before `Q23`."""
        surface = hong_kong.roads.surface
        assert surface.floor_for(50, elevation_level=0) == surface.floor_for(
            50, elevation_level=0, on_structure=False
        )

    def test_the_floor_is_inert_on_the_width_the_multiplier_was_tuned_against(
        self, hong_kong
    ) -> None:
        """🔴 **The ratchet on the whole of `Q95`'s widening change.** The floor
        replaced a multiplier and was set to what that multiplier drew, so on an
        authored `lanes x lane_width_m` width it must produce the identical
        number — which is what confines the re-baseline to the streets the survey
        found wider than it."""
        roads = hong_kong.roads
        authored = roads.lanes_default * roads.lane_width_m
        assert authored == 6.4
        assert _floored(roads.surface).drawn_width_m(authored, 50, elevation_level=0) == 10.24
        # …and the expressway's own rule, against its own authored width.
        assert _floored(roads.surface).drawn_width_m(9.6, 70, elevation_level=0) == 12.48

    def test_a_road_wider_than_its_floor_is_drawn_at_its_own_width(self, hong_kong) -> None:
        """The point of a floor rather than a multiplier (`Q95`): a measured
        14.81 m carriageway is drawn at 14.81, not at 14.81 x anything. A
        multiplier scales the streets that need the help least."""
        surface = hong_kong.roads.surface
        assert surface.drawn_width_m(14.81, 50, elevation_level=0) == 14.81
        # …and on structure, where there is no floor at all, the road is its own
        # width however narrow it is.
        assert surface.drawn_width_m(6.4, 50, elevation_level=0, on_structure=True) == 6.4

    @pytest.mark.parametrize("table", ["floor_by_min_speed_limit_kph", "floor_by_elevation_level"])
    def test_a_negative_floor_is_rejected_in_either_table(self, rewrite, table: str) -> None:
        """A negative floor is meaningless rather than merely aggressive — `max`
        would ignore it — so it is refused instead of silently doing nothing.

        ⚠️ **Zero is legal here and 1.0 was the bar before `Q95`.** The old guard
        refused anything under 1.0 because narrowing a road was a typo; a floor
        of 0.0 is the meaningful statement "draw it at its own width", which is
        what the deck rules now say."""

        def narrow(doc: dict[str, Any]) -> None:
            doc["roads"]["surface"][table] = {1: -0.9}

        with pytest.raises(ValueError, match=r"carriageway floor -0\.9 m is below zero"):
            load_config(rewrite(narrow))

    def test_a_zero_floor_is_accepted_because_it_is_what_a_deck_asks_for(self, rewrite) -> None:
        """The mirror of the test above, and the reason the bar moved from 1.0 to
        0.0. Refusing zero would make the deck rules unexpressible."""

        def flat(doc: dict[str, Any]) -> None:
            doc["roads"]["surface"]["floor_default_m"] = 0.0

        city = load_config(rewrite(flat))
        assert city.roads.surface.drawn_width_m(6.4, 50, elevation_level=0) == 6.4

    @pytest.mark.parametrize("key", [True, False, "1"])
    def test_a_key_that_is_not_a_plain_integer_is_rejected(self, rewrite, key) -> None:
        """PyYAML is YAML 1.1, where bare `on`/`off`/`yes`/`no` are booleans, and
        `bool` subclasses `int` — so `off: 0.0` becomes level **0** and drops
        every at-grade road in the region to its authored width. The output
        loads and renders; only the road is wrong. `elevation_levels` refuses
        the same spellings, and these two tables are keyed on the same domain."""

        def odd_key(doc: dict[str, Any]) -> None:
            doc["roads"]["surface"]["floor_by_elevation_level"] = {key: 0.0}

        with pytest.raises(ValueError, match="is not an integer"):
            load_config(rewrite(odd_key))

    def test_a_rule_for_a_level_the_city_never_maps_is_rejected(self, rewrite) -> None:
        """Inert rather than wrong, which is why it needs saying: the rule can
        never fire, so the ribbon keeps its at-grade width and the output looks
        like a city that never asked for the rule at all."""

        def unmapped(doc: dict[str, Any]) -> None:
            doc["roads"]["surface"]["floor_by_elevation_level"] = {7: 0.0}

        with pytest.raises(ValueError, match="elevation_levels does not map"):
            load_config(rewrite(unmapped))

    def test_a_city_that_declares_no_level_table_floors_everything_alike(self, rewrite) -> None:
        """The pre-fix behaviour stays reachable, and the table stays optional
        for the second city, which may not have structure at all."""

        def drop(doc: dict[str, Any]) -> None:
            doc["roads"]["surface"].pop("floor_by_elevation_level")

        city = load_config(rewrite(drop))
        assert city.roads.surface.floor_by_elevation_level == {}
        assert _floored(city.roads.surface).floor_for(70, elevation_level=1) == 12.48

    def test_the_structure_floor_is_guarded_like_the_tables(self, rewrite) -> None:
        """It is a floor and shares their bottom. Checked separately because it
        is a scalar rather than a table, so the loop that guards the tables would
        not have reached it."""

        def narrow(doc: dict[str, Any]) -> None:
            doc["roads"]["surface"]["floor_on_structure_m"] = -0.9

        with pytest.raises(ValueError, match=r"carriageway floor -0\.9 m is below zero"):
            load_config(rewrite(narrow))

    def test_a_negative_taper_is_rejected(self, rewrite) -> None:
        """It would run the blend backwards and widen the road onto the deck —
        the defect being fixed, arriving through its own fix."""

        def backwards(doc: dict[str, Any]) -> None:
            doc["roads"]["surface"]["structure_taper_m"] = -5.0

        with pytest.raises(ValueError, match="structure_taper_m"):
            load_config(rewrite(backwards))


class TestDeckSampling:
    """`roads.deck` is optional, and every way it can be present but unusable is
    refused at load rather than ignored.

    The failure it guards against is not a crash: a block that parses and is
    never read leaves the carriageway on the flat `elevation_levels` offset, so
    the output looks exactly like a city that never asked for deck sampling at
    all. That is the shape of config error that survives review."""

    def test_the_shipped_thresholds_stay_inside_their_measured_margins(self, hong_kong) -> None:
        """Bounds rather than the shipped literals, because these are tuning
        values and `P2-7` may well retune them.

        Each bound is the margin the city file's own comment argues from, so
        this fails when a retune breaks the reasoning and stays quiet when it
        does not — which a pinned literal has backwards."""
        deck = hong_kong.roads.deck
        assert deck is not None

        # Between the widest gap measured across one deck and the narrowest
        # between two stacked ones. Outside it, the query either splits a single
        # deck in two or merges a flyover into the road beneath it.
        assert 2.57 < deck.slab_gap_m < 3.36
        # Between the lowest genuine ramp touchdown and the ISLAND EASTERN
        # CORRIDOR samples the gate exists to reject.
        assert 0.543 < deck.max_below_terrain_m < 8.181
        # Above the sampling wobble that makes the lift profiles non-monotone,
        # and well inside the 0.5 m acceptance it is the residual step for.
        assert 0.2 <= deck.at_grade_m < 0.5
        # No margin to state: this one is set by the single 71.5 m vertex gap it
        # exists to break up, so all that can be said is that it does.
        assert 0.0 < deck.resample_m < 71.5

    def test_a_city_that_declares_no_block_samples_no_deck(self, rewrite) -> None:
        """The pre-`P2-7` behaviour has to stay reachable: a city whose sources
        carry no structure can only use the flat offset."""

        def drop(doc: dict[str, Any]) -> None:
            doc["roads"].pop("deck")

        city = load_config(rewrite(drop))
        assert city.roads.deck is None

    @pytest.mark.parametrize("key", ["resample_m", "slab_gap_m"])
    def test_a_non_positive_span_is_rejected(self, rewrite, key: str) -> None:
        """Zero is degenerate for both: a spacing of zero asks for infinitely
        many stations, and a slab gap of zero makes every distinct height its
        own slab, which defeats the clustering the query is built on."""

        def zero(doc: dict[str, Any]) -> None:
            doc["roads"]["deck"][key] = 0.0

        with pytest.raises(ValueError, match=f"{key} must be positive"):
            load_config(rewrite(zero))

    @pytest.mark.parametrize("key", ["max_below_terrain_m", "at_grade_m"])
    def test_a_negative_tolerance_is_rejected(self, rewrite, key: str) -> None:
        """Zero is a coherent if strict choice for these two, so only the sign
        is checked — a negative one inverts the comparison it feeds."""

        def invert(doc: dict[str, Any]) -> None:
            doc["roads"]["deck"][key] = -1.0

        with pytest.raises(ValueError, match=f"{key} must not be negative"):
            load_config(rewrite(invert))

    def test_deck_sampling_without_terrain_ground_is_rejected(self, rewrite) -> None:
        """Both the gate and the fallback are measured against the ground mesh,
        so under `datum` the block could never run."""

        def to_datum(doc: dict[str, Any]) -> None:
            doc["roads"]["ground"] = "datum"

        with pytest.raises(ValueError, match="deck needs ground 'terrain'"):
            load_config(rewrite(to_datum))

    def test_deck_sampling_without_a_structure_class_is_rejected(self, rewrite) -> None:
        """The thresholds live under `roads:` and the geometry they apply to is
        named under `buildings:`, each following its own precedent. Nothing but
        this check stops a city declaring one half and not the other."""

        def drop_class(doc: dict[str, Any]) -> None:
            doc["buildings"].pop("structure_class")

        with pytest.raises(ValueError, match="structure_class names none"):
            load_config(rewrite(drop_class))

    def test_an_empty_block_is_rejected_rather_than_read_as_absent(self, rewrite) -> None:
        """`deck:` with nothing under it parses as None, and would otherwise be
        indistinguishable from a city that never asked for deck sampling — the
        precise failure this class exists to refuse. Omitting the key is already
        how a city says that, so the empty spelling can only be a mistake."""

        def empty(doc: dict[str, Any]) -> None:
            doc["roads"]["deck"] = None

        with pytest.raises(ValueError, match="deck is empty"):
            load_config(rewrite(empty))

    def test_a_block_that_is_not_a_mapping_is_rejected(self, rewrite) -> None:
        def scalar(doc: dict[str, Any]) -> None:
            doc["roads"]["deck"] = 5

        with pytest.raises(ValueError, match="must be a mapping"):
            load_config(rewrite(scalar))

    @pytest.mark.parametrize("key", ["resample_m", "slab_gap_m", "max_below_terrain_m"])
    def test_a_non_finite_threshold_is_rejected(self, rewrite, key: str) -> None:
        """The one bad value that never announces itself. YAML 1.1 resolves
        `.nan`, it passes every sign check, and downstream it makes each
        comparison it feeds false without ever raising — so the edge falls back
        silently and the output looks like a city with no deck sampling."""

        def not_a_number(doc: dict[str, Any]) -> None:
            doc["roads"]["deck"][key] = float("nan")

        with pytest.raises(ValueError, match=f"{key} must be a finite number"):
            load_config(rewrite(not_a_number))

    def test_an_unbounded_slab_gap_is_rejected(self, rewrite) -> None:
        """`.inf` merges every stacked structure into one slab, and the measured
        margin here is only 0.79 m wide to begin with."""

        def unbounded(doc: dict[str, Any]) -> None:
            doc["roads"]["deck"]["slab_gap_m"] = float("inf")

        with pytest.raises(ValueError, match="slab_gap_m must be a finite number"):
            load_config(rewrite(unbounded))

    def test_a_threshold_that_is_not_a_number_names_where_it_came_from(self, rewrite) -> None:
        """`float()` on its own reports the bad value and not its key, which in a
        config of forty-odd numbers is most of the answer."""

        def text(doc: dict[str, Any]) -> None:
            doc["roads"]["deck"]["resample_m"] = "ten"

        with pytest.raises(ValueError, match="deck:resample_m is 'ten'"):
            load_config(rewrite(text))

    def test_a_key_the_block_does_not_use_is_rejected(self, rewrite) -> None:
        """Misspelling one of the four is already caught by its absence, but
        adding a fifth on top of them is not — it would parse, load, and tune
        nothing. Same trap `class_materials` refuses, on a closed key set."""

        def extra(doc: dict[str, Any]) -> None:
            doc["roads"]["deck"]["max_above_terrain_m"] = 99.0

        with pytest.raises(ValueError, match="does not use max_above_terrain_m"):
            load_config(rewrite(extra))


class TestGroundProfile:
    """`Q24`'s config: how closely an at-grade road follows the ground.

    The guards are `deck:`'s, through the same helper, and that sharing is
    exactly what these pin down. A copied set of checks is a set that drifts,
    and the one that drifts is the one that quietly stops catching anything.
    """

    def test_it_loads(self, hong_kong) -> None:
        profile = hong_kong.roads.ground_profile
        assert profile is not None
        assert profile.resample_m > 0.0
        # Half the sink, so a station kept at this tolerance cannot poke through
        # the carriageway on its own.
        assert 0.0 < profile.tolerance_m <= hong_kong.buildings.ground_sink_m / 2.0

    def test_a_city_that_omits_it_samples_only_its_plan_vertices(self, rewrite) -> None:
        """Optional, like `deck:`. Omitting it is how a city asks for what
        shipped before there was drawn ground to disagree with."""

        def drop(doc: dict[str, Any]) -> None:
            del doc["roads"]["ground_profile"]

        assert load_config(rewrite(drop)).roads.ground_profile is None

    def test_following_the_ground_without_terrain_ground_is_rejected(self, rewrite) -> None:
        """There is nothing to follow under `datum`, so the block could never
        run — and a silently inert block is the kind that survives review."""

        def to_datum(doc: dict[str, Any]) -> None:
            doc["roads"]["ground"] = "datum"
            del doc["roads"]["deck"]

        with pytest.raises(ValueError, match="ground_profile needs ground 'terrain'"):
            load_config(rewrite(to_datum))

    def test_an_empty_block_is_rejected_rather_than_read_as_absent(self, rewrite) -> None:
        def empty(doc: dict[str, Any]) -> None:
            doc["roads"]["ground_profile"] = None

        with pytest.raises(ValueError, match="ground_profile is empty"):
            load_config(rewrite(empty))

    def test_a_block_that_is_not_a_mapping_is_rejected(self, rewrite) -> None:
        def scalar(doc: dict[str, Any]) -> None:
            doc["roads"]["ground_profile"] = 10.0

        with pytest.raises(ValueError, match="ground_profile must be a mapping"):
            load_config(rewrite(scalar))

    def test_a_key_the_block_does_not_use_is_rejected(self, rewrite) -> None:
        def extra(doc: dict[str, Any]) -> None:
            doc["roads"]["ground_profile"]["tolerance_mm"] = 100.0

        with pytest.raises(ValueError, match="does not use tolerance_mm"):
            load_config(rewrite(extra))

    @pytest.mark.parametrize("value", [0.0, -1.0, float("nan"), float("inf")])
    def test_an_unusable_spacing_is_rejected(self, rewrite, value: float) -> None:
        """Zero asks `resample` for infinitely many stations, and `.nan` makes
        every comparison it feeds false without ever raising."""

        def spoil(doc: dict[str, Any]) -> None:
            doc["roads"]["ground_profile"]["resample_m"] = value

        with pytest.raises(ValueError, match="resample_m"):
            load_config(rewrite(spoil))

    @pytest.mark.parametrize("value", [-1.0, float("nan"), float("inf")])
    def test_an_unusable_tolerance_is_rejected(self, rewrite, value: float) -> None:
        """Zero is allowed here and nowhere in this list: it keeps every station
        the resample inserted, which is the un-thinned behaviour the measured
        table compares against."""

        def spoil(doc: dict[str, Any]) -> None:
            doc["roads"]["ground_profile"]["tolerance_m"] = value

        with pytest.raises(ValueError, match="tolerance_m"):
            load_config(rewrite(spoil))


class TestFares:
    """`P1-5`'s config, and the two ways its category table can be wrong."""

    def test_the_shipped_groups_cover_every_published_dataset(self, hong_kong) -> None:
        groups = {group.kind: group for group in hong_kong.fares.groups}

        assert set(groups) == {"taxi_stand", "pudo", "poi"}
        assert groups["taxi_stand"].source == "taxi_stands"
        assert groups["pudo"].source == "taxi_pudo"
        # `poi` was in the contract from the start with nothing producing one;
        # `P3-14`'s tram stops are the first, and they arrived as a config block
        # and no code path, which is what that vocabulary was reserved for.
        assert groups["poi"].source == "tram_stops"
        # The property names are the Transport Department's, and this is the
        # test that notices if a republish renames one.
        assert groups["taxi_stand"].field("name_zh") == "Location_TC"

    def test_a_source_publishing_no_names_declares_none(self, hong_kong) -> None:
        """⚠️ TD's tram stops carry `OBJECTID`, `STOP_ID` and a revision date —
        no name in either language, across all 117 territory-wide features. The
        name roles are optional for exactly this, and the alternative was
        shipping `"99101"` as a place name."""
        stops = next(g for g in hong_kong.fares.groups if g.kind == "poi")

        assert stops.optional_field("name_en") is None
        assert stops.optional_field("name_zh") is None

    def test_a_required_role_may_not_be_read_as_optional(self, hong_kong) -> None:
        """`category` decides what a node *is*; returning None for it silently
        would file every feature under nothing."""
        stops = next(g for g in hong_kong.fares.groups if g.kind == "poi")

        with pytest.raises(KeyError, match="category"):
            stops.optional_field("category")

    def test_a_tram_stop_is_neither_a_pickup_nor_a_dropoff(self, hong_kong) -> None:
        """`FareCategory` defaults both to true, which is right for a stand and
        wrong here — a tram stop is somewhere a *tram* stops."""
        stops = next(g for g in hong_kong.fares.groups if g.kind == "poi")
        rule = stops.categorise("99101")

        assert rule.id == "tram_stop"
        assert not rule.pickup
        assert not rule.dropoff

    def test_every_published_category_spelling_is_matched(self, hong_kong) -> None:
        """The sixteen distinct `Status_EN` values in the territory, surveyed
        in docs/DATA_SOURCES.md. The region only ever exercises two of them, so
        without this the other fourteen are untested until a build fails."""
        stands = next(g for g in hong_kong.fares.groups if g.kind == "taxi_stand")
        expected = {
            "Urban Taxi Stand": "urban",
            "Both of Urban and NT Taxi Stand": "urban_and_nt",
            "NT Taxi Stand": "nt",
            "Cross Harbour Taxi Stand": "cross_harbour",
            "Lantau Taxi Stand": "lantau",
            "Cross Harbour Taxi Stand\n(2200-0700 daily)": "cross_harbour",
            "Cross Harbour Taxi Stand\n(0000-0500 on Sat & Sun)": "cross_harbour",
            "Urban Taxi Stand\n(0000-0500 on Sat & Sun)": "urban",
            "Urban Taxi Stand\n(0700-1000 daily)": "urban",
            "Urban Taxi Stand\n(0700-1900 daily)": "urban",
            "Cross Harbour Taxi Stand\n(1200-0600 daily)": "cross_harbour",
            "Urban Taxi Stand (0700-1000; 1600-1900 daily)": "urban",
            "Urban and Cross Harbour Taxi Stands": "cross_harbour",
            "Urban and NT Taxi Stand": "urban_and_nt",
            "NT Taxi Stand\n(2300-0630 daily)": "nt",
            "Urban Taxi Stand\n(2300-0630 daily)": "urban",
        }
        assert {text: stands.categorise(text).id for text in expected} == expected

    def test_a_drop_off_point_is_not_a_pick_up_point(self, hong_kong) -> None:
        points = next(g for g in hong_kong.fares.groups if g.kind == "pudo")

        assert (points.categorise("Taxi DF").pickup, points.categorise("Taxi DF").dropoff) == (
            False,
            True,
        )
        assert points.categorise("Taxi PU/DF").pickup

    def test_a_rule_an_earlier_one_shadows_is_rejected(self, rewrite) -> None:
        """Ordering is load-bearing and silent when wrong: `DF` before `PU/DF`
        files every pick-up point as drop-off only, and the output still looks
        complete."""

        def reverse(doc: dict[str, Any]) -> None:
            group = next(g for g in doc["fares"]["groups"] if g["kind"] == "pudo")
            group["categories"] = list(reversed(group["categories"]))

        with pytest.raises(ValueError, match="can therefore never be reached"):
            load_config(rewrite(reverse))

    def test_an_unmatched_category_names_the_rules_it_tried(self, hong_kong) -> None:
        stands = next(g for g in hong_kong.fares.groups if g.kind == "taxi_stand")

        with pytest.raises(KeyError, match="Cross Harbour"):
            stands.categorise("Hovercraft Stand")

    def test_an_unknown_kind_is_rejected(self, rewrite) -> None:
        def mistype(doc: dict[str, Any]) -> None:
            doc["fares"]["groups"][0]["kind"] = "bus_stop"

        with pytest.raises(ValueError, match="expected one of taxi_stand, pudo, poi"):
            load_config(rewrite(mistype))

    def test_a_source_the_city_does_not_publish_is_rejected(self, rewrite) -> None:
        def rename(doc: dict[str, Any]) -> None:
            doc["fares"]["groups"][0]["source"] = "not_fetched"

        with pytest.raises(ValueError, match="not in sources"):
            load_config(rewrite(rename))

    def test_a_non_positive_snap_limit_is_rejected(self, rewrite) -> None:
        def zero(doc: dict[str, Any]) -> None:
            doc["fares"]["max_snap_m"] = 0.0

        with pytest.raises(ValueError, match="max_snap_m"):
            load_config(rewrite(zero))

    def test_a_missing_fares_block_is_rejected(self, rewrite) -> None:
        with pytest.raises(ValueError, match="'fares'"):
            load_config(rewrite(lambda doc: doc.pop("fares")))

    def test_a_station_exit_is_named_by_its_station_and_letter(self, hong_kong) -> None:
        """`Q268`: the layer gives the letter, the table the station."""
        spec = hong_kong.fares.stations
        station = next(row for row in spec.table if row.en == "Causeway Bay")

        assert spec.name(station, "F1") == {
            "en": "Causeway Bay Station Exit F1",
            "zh": "銅鑼灣站F1出口",
        }
        assert spec.name(station, None) == {"en": "Causeway Bay Station", "zh": "銅鑼灣站"}
        assert (spec.pickup, spec.dropoff) == (False, True)

    def test_a_name_form_missing_its_placeholder_is_rejected(self, rewrite) -> None:
        """A lettered name without `{exit}` gives every exit of a station one name."""

        def drop(doc: dict[str, Any]) -> None:
            doc["fares"]["stations"]["names"]["lettered"]["en"] = "{station} Station"

        with pytest.raises(ValueError, match="must use exactly"):
            load_config(rewrite(drop))

    def test_an_empty_station_table_is_rejected(self, rewrite) -> None:
        def empty(doc: dict[str, Any]) -> None:
            doc["fares"]["stations"]["table"] = []

        with pytest.raises(ValueError, match="table is empty"):
            load_config(rewrite(empty))


class TestMaterialAssignment:
    """`Q34`'s `surveyed:` block — the rings and sectors, and their totality.

    The shape is chosen so it cannot fail to cover a building: rings reuse the
    height ramp's ascending-and-`.inf` rule, sectors partition the circle. These
    are the tests that the loader actually refuses the ways it could stop being
    total, because a gap would show as a crash mid-build, after the expensive
    source read.
    """

    def test_it_loads(self, hong_kong) -> None:
        rings = hong_kong.buildings.material_assignment.rings
        assert rings
        assert rings[-1].up_to_chroma == float("inf")

    def test_the_surveyed_block_is_optional(self, rewrite) -> None:
        """⚠️ The contract. A clone without the 4.9 GB survey must still build,
        and it builds the city the height ramp describes."""

        def drop(doc: dict[str, Any]) -> None:
            del doc["buildings"]["material_assignment"]["surveyed"]

        city = load_config(rewrite(drop))
        assert city.buildings.material_assignment.rings == ()
        # Nothing else had to move, and that is worth asserting rather than
        # assuming: every material the draw names is also named by the ramp, so
        # deleting the draw strands none of them. An earlier version of this test
        # appended two junk bands to keep them referenced, on a guess that was
        # simply wrong — and the junk bands silently repainted every tower.
        assert set(city.materials) == set(load_config().materials)

    def test_unordered_rings_are_rejected(self, rewrite) -> None:
        def invert(doc: dict[str, Any]) -> None:
            doc["buildings"]["material_assignment"]["surveyed"]["rings"].reverse()

        with pytest.raises(ValueError, match="ascending up_to_chroma"):
            load_config(rewrite(invert))

    def test_a_closed_last_ring_is_rejected(self, rewrite) -> None:
        """Chroma has no ceiling, so a bounded last ring leaves the most
        colourful buildings in the region with no rule at all."""

        def close_it(doc: dict[str, Any]) -> None:
            doc["buildings"]["material_assignment"]["surveyed"]["rings"][-1]["up_to_chroma"] = 40.0

        with pytest.raises(ValueError, match=r"\.inf"):
            load_config(rewrite(close_it))

    def test_a_ring_with_both_weights_and_sectors_is_rejected(self, rewrite) -> None:
        """Either would be silently dead. Refused rather than resolved by
        precedence, which would make which one wins a thing to remember."""

        def both(doc: dict[str, Any]) -> None:
            ring = doc["buildings"]["material_assignment"]["surveyed"]["rings"][-1]
            ring["weights"] = {"panel_grey": 1.0}

        with pytest.raises(ValueError, match="exactly one of"):
            load_config(rewrite(both))

    def test_a_ring_with_neither_is_rejected(self, rewrite) -> None:
        def neither(doc: dict[str, Any]) -> None:
            del doc["buildings"]["material_assignment"]["surveyed"]["rings"][0]["weights"]

        with pytest.raises(ValueError, match="exactly one of"):
            load_config(rewrite(neither))

    def test_unordered_sectors_are_rejected(self, rewrite) -> None:
        """The wrap only covers the circle if the boundaries ascend."""

        def invert(doc: dict[str, Any]) -> None:
            doc["buildings"]["material_assignment"]["surveyed"]["rings"][-1]["sectors"].reverse()

        with pytest.raises(ValueError, match="ascending from_deg"):
            load_config(rewrite(invert))

    @pytest.mark.parametrize(("index", "angle"), [(0, -10.0), (-1, 360.0), (-1, 400.0)])
    def test_a_sector_boundary_off_the_circle_is_rejected(self, rewrite, index, angle) -> None:
        """Moved at the end that keeps the list ascending, so this reaches the
        range check rather than tripping the ordering one on the way."""

        def move(doc: dict[str, Any]) -> None:
            doc["buildings"]["material_assignment"]["surveyed"]["rings"][-1]["sectors"][index][
                "from_deg"
            ] = angle

        with pytest.raises(ValueError, match=r"\[0, 360\)"):
            load_config(rewrite(move))

    def test_every_bin_expects_the_reflectance_the_ramp_already_gave_it(self, hong_kong) -> None:
        """⚠️ **The mitigation that makes this change gradeable**, asserted so it
        cannot quietly stop being true.

        The draw is meant to change *which* material a building gets, not how
        light the city is — otherwise a before/after frame shows a level change
        and the hue structure it was built for is unreadable underneath. Every
        bin's weights are authored so its expected reflectance matches what the
        height ramp handed that same population, which is possible only because
        height and hue are near-independent — the finding behind `Q34`.

        ⚠️ **What this actually compares is the bin against the ramp's *unweighted*
        band mean, not against the population it was authored from.** The real
        property — each bin matching the mean reflectance the ramp handed the
        buildings that fall in it — needs the 2,171-row survey, which is a 4.9 GB
        gitignored read this suite must run without. So the bound is loose on
        purpose and means less than the paragraph above: it catches a bin
        re-weighted toward one end of the palette, and nothing finer. **Do not
        tighten it expecting it to mean more** — re-derive against the survey
        instead, the way the shipped weights were.
        """
        ramp = hong_kong.buildings.material_assignment.by_height
        ramp_mean = sum(band.material.reflectance for band in ramp) / len(ramp)

        for ring in hong_kong.buildings.material_assignment.rings:
            draws = [ring.draw] if ring.draw is not None else [s.draw for s in ring.sectors]
            for draw in draws:
                lower = 0.0
                expected = 0.0
                for material, bound in zip(draw.materials, draw.bounds, strict=True):
                    expected += material.reflectance * (bound - lower)
                    lower = bound
                assert expected == pytest.approx(ramp_mean, abs=3.0)


def _darkened(hex_colour: str) -> str:
    """One authored colour, three-quarters as bright, as `#rrggbb`.

    Deliberately arithmetic on the 8-bit codes and not a linear-light rescale:
    what the test below needs is a colour that has *moved*, and borrowing
    `srgb_to_linear` would need its inverse written out here — a second copy of
    the encode curve in the one file whose subject is that curve having copies
    (`Q27`).
    """
    red, green, blue = (int(hex_colour[i : i + 2], 16) for i in (1, 3, 5))
    return f"#{int(red * 0.75):02x}{int(green * 0.75):02x}{int(blue * 0.75):02x}"


class TestPaletteExposure:
    """`Q33` — every colour IS its declared reflectance, checked at load.

    ⚠️ **What guarantees the rule changed with `Q34`, and these tests changed
    with it.** The rule used to earn its keep by being *cross-section*: the
    colours lived in two unrelated dataclasses and `235aa4f` re-exposed one and
    not the other, so the tests that mattered reproduced that — a change applied
    to `buildings:` while `roads:` was not in the diff.

    There is now one section. `_check_reflectance` is total because the **table**
    is, which is stronger, and which moves the load-bearing test to
    `test_no_colour_escapes_the_materials_table` below: that is what now holds
    the property this class used to hold.
    """

    def test_the_pre_rule_kerb_is_now_rejected(self, rewrite) -> None:
        """The exact colour that drifted, against the material it claims.

        `#9a968d` is weathered concrete asserting 58.9% albedo. Before the rule
        this loaded, built and shipped.
        """

        def restore(doc: dict[str, Any]) -> None:
            doc["materials"]["concrete_kerb"]["colour"] = "#9a968d"

        with pytest.raises(ValueError, match=r"materials\.concrete_kerb"):
            load_config(rewrite(restore))

    def test_re_exposing_only_some_materials_is_rejected(self, rewrite) -> None:
        """`235aa4f` in the only miniature still available, which is the point.

        ⚠️ **The miniature had to be rewritten for `P5-28c` and it caught the
        commit either way.** Re-exposing the city used to mean moving
        `exposure_anchor` and moving every colour with it; that commit did the
        first half and only part of the second, because `roads:` was not in the
        diff. There is no anchor in this file to move any more — the exposure is
        the lighting rig's, and the rig multiplies the whole frame or none of it,
        so *the defect is no longer expressible from here*. What is still
        expressible is the half that did the damage: colours darkened in place
        while two were left behind. That is what this writes.

        ⚠️ **It is now caught on a material it moved rather than on the two it
        missed**, which is a better error and a weaker test — the round trip
        names the first colour whose luminance stopped matching its reflectance,
        and it would say the same about a single mistyped hex. The structural
        defence is that there is one place to change and no anchor beside it,
        not that this test is hard to pass.
        """

        def re_expose(doc: dict[str, Any]) -> None:
            for name, entry in doc["materials"].items():
                if name not in ("asphalt_aged", "concrete_kerb"):
                    entry["colour"] = _darkened(entry["colour"])

        with pytest.raises(ValueError, match=r"materials\.\w+ is #"):
            load_config(rewrite(re_expose))

    def test_a_reference_to_an_undeclared_material_is_rejected(self, rewrite) -> None:
        """The forward direction of the join. A name with no entry would
        otherwise be a colour that does not exist, discovered at use."""

        def dangle(doc: dict[str, Any]) -> None:
            doc["buildings"]["material_assignment"]["unsurveyed"]["by_height"][0]["material"] = (
                "renderr_warm"
            )

        with pytest.raises(ValueError, match="which materials: does not declare"):
            load_config(rewrite(dangle))

    def test_a_material_nothing_references_is_rejected(self, rewrite) -> None:
        """The reverse direction, inherited from the `class_reflectance` stray
        check this replaces.

        An entry that colours nothing parses, loads and is silently inert — and
        worse than merely inert, because `_check_reflectance` reads the whole table:
        it would be a colour validated as though it ships.
        """

        def stray(doc: dict[str, Any]) -> None:
            doc["materials"]["roof_felt"] = {
                "colour": "#3a3a38",
                "reflectance": 8.0,
                "source": "test",
                "bounds": [5, 15],
            }

        with pytest.raises(ValueError, match="roof_felt, which nothing references"):
            load_config(rewrite(stray))

    def test_a_material_without_a_source_is_rejected(self, rewrite) -> None:
        """Unvalidated but required. The point is that somebody had to type an
        answer — an unsourced albedo is how the palette drifted before `Q33`."""

        def drop(doc: dict[str, Any]) -> None:
            del doc["materials"]["concrete_paving"]["source"]

        with pytest.raises(ValueError, match="source"):
            load_config(rewrite(drop))

    def test_a_colour_moved_with_its_reflectance_is_rejected_by_its_bounds(self, rewrite) -> None:
        """🔴 **The one mutation the round trip cannot see, and the reason
        `bounds` is required** (`P5-28c`).

        With the exposure un-baked, `luminance(colour)` *is* `reflectance` by
        construction, so moving a colour and its declared reflectance together
        satisfies the round trip perfectly. That is not a hypothetical edit — it
        is exactly what "brighten the kerb a bit" looks like when the author does
        the arithmetic honestly. `bounds` is the third thing: the numeric half of
        the `source` the entry already had to write in prose.

        Concrete at 45% is the pre-`Q33` kerb's claim in a new place.
        """

        def brighten(doc: dict[str, Any]) -> None:
            doc["materials"]["concrete_kerb"]["colour"] = "#c0bcae"
            doc["materials"]["concrete_kerb"]["reflectance"] = 45.0

        with pytest.raises(ValueError, match=r"outside the 20\.0-30\.0% its own source names"):
            load_config(rewrite(brighten))

    def test_a_material_without_bounds_is_rejected(self, rewrite) -> None:
        """Required, with no default. A default would be a range this project
        chose for a material it has never looked up, and the entry would then
        pass a check nobody performed."""

        def drop(doc: dict[str, Any]) -> None:
            del doc["materials"]["asphalt_aged"]["bounds"]

        with pytest.raises(ValueError, match="bounds"):
            load_config(rewrite(drop))

    @pytest.mark.parametrize("value", [0.0, -1.0, 101.0])
    def test_an_impossible_reflectance_is_rejected(self, rewrite, value) -> None:
        def spoil(doc: dict[str, Any]) -> None:
            doc["materials"]["asphalt_aged"]["reflectance"] = value

        with pytest.raises(ValueError, match="reflectance"):
            load_config(rewrite(spoil))

    def test_no_colour_escapes_the_materials_table(self) -> None:
        """⚠️ **The check `_check_reflectance` now depends on and cannot make.**

        This is what carries `235aa4f`'s lesson. That commit re-exposed the
        colours in `buildings:` and missed the two in `roads:` — not by argument,
        but because `roads:` was not in the diff. `Q33` answered it with a
        cross-section loop; `Q34` answered it structurally, by leaving exactly one
        place a colour may be written. The loop is now total *because the table
        is*, which is a stronger guarantee resting on a weaker foundation: it
        holds only while nothing authors a colour anywhere else.

        Nothing in `config.py` can enforce that — a second `_parse_hex` call on a
        new key would be perfectly well-formed. So it is asserted here, against
        the shipped document, on the shape of the value rather than on any list of
        known keys. A new palette key added outside `materials:` fails this test
        the day it is written.

        ⚠️ **`signs.colours` is the one exemption, and it was argued rather than
        taken** (`P3-16`). The rule's foundation is `_check_reflectance`, which
        grades authored albedo against measured reflectance for **building
        cladding under Hong Kong daylight**. A sign's livery is not cladding and
        has no reflectance to grade: it is a printed specification, and TD prints
        it. `Q53` met the same problem with road paint and answered it by moving
        the value out of this file entirely, into `road_markings.tres`.

        ⚠️ **That answer does not transfer here, and the reason is the mesh.**
        Road paint is one colour and `arrows.glb` carries no `COLOR_0`, so a
        `.tres` can hold it. A sign plate is four colours inside a single draw
        call, so the colour has to ride the vertex — which means the ETL must
        know it, which means it must be in this file. Pushing the values into
        `signs.tres` and shipping indices instead would split the livery in two:
        `faces:` would name "red" here while the value lived in Godot. It is a
        **city** fact besides — a second city prints its own signs — which hard
        rule 3 puts in config by definition.

        So the exemption is narrow, by prefix, and deliberately not a general
        escape: any *other* new key authoring a colour still fails.

        ⚠️ **`signals.heads.drawing.colours` is the same argument at a second
        layer** (`P3-17`'s `.signals.colours.` until `P3-35a` removed the stage,
        restored by its port, `P3-3e`): a head is four colours in one draw call,
        and a lens's glass is a lamp's specification, not a reflectance.

        ⚠️ **`signboards.palette` is the same argument at a third layer**
        (`P3-103`): a board's ground is a printed or lit face, every board is
        its own colour inside one draw call, and the palette is only the
        fallback for a board the photo survey could not measure. Its lettering's
        `text.inks` are the same: paint on a board, picked for contrast.
        """
        document = yaml.safe_load((CONFIG_PATH).read_text(encoding="utf-8"))
        declared = {entry["colour"] for entry in document["materials"].values()}

        def hex_colours(node: Any, path: str):
            if isinstance(node, dict):
                for key, value in node.items():
                    yield from hex_colours(value, f"{path}.{key}")
            elif isinstance(node, list):
                for index, value in enumerate(node):
                    yield from hex_colours(value, f"{path}[{index}]")
            elif isinstance(node, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", node):
                yield path, node

        outside = {
            path: value
            for path, value in hex_colours(document, "")
            if not any(
                path.startswith(prefix)
                for prefix in (
                    ".materials.",
                    ".signs.colours.",
                    ".signals.heads.drawing.colours.",
                    ".signboards.palette[",
                    ".signboards.text.inks[",
                )
            )
        }
        assert not outside, (
            f"colour(s) authored outside materials: {outside}. Every colour the city "
            "ships is declared in materials: — see _check_reflectance."
        )
        # And the table is not merely where they are written, but where they all
        # are: nine distinct colours, none of them repeated under two names.
        assert len(declared) == len(document["materials"])


class TestPodiums:
    """The `podiums:` block — Q47's building-block layer, and its `tile_suffix`."""

    def test_the_real_config_declares_the_block_layer(self, hong_kong) -> None:
        assert hong_kong.podiums is not None
        assert hong_kong.podiums.source in hong_kong.tiled_sources
        blocks = hong_kong.podiums.blocks
        assert blocks.field("base_level") in blocks.columns

    def test_the_block_is_optional(self, rewrite) -> None:
        """A city without a topographic source builds as before — the same
        defaulted-is-the-contract rule as the survey tables."""
        city = load_config(rewrite(lambda doc: doc.pop("podiums")))
        assert city.podiums is None

    def test_a_source_that_is_not_tiled_is_rejected(self, rewrite) -> None:
        """The block reads per-sheet zips, so a fixed-URL source cannot serve
        it — naming one is a config error, caught at load."""

        def rename(doc: dict[str, Any]) -> None:
            doc["podiums"]["source"] = "road_network_gdb"

        with pytest.raises(ValueError, match="not in tiled_sources"):
            load_config(rewrite(rename))

    @pytest.mark.parametrize("member", ["{sheet}/{sheet}.gdb", "{tile/{tile}.gdb"])
    def test_a_member_with_a_bad_placeholder_is_rejected(self, rewrite, member: str) -> None:
        """A `{sheet}` typo or an unclosed brace would otherwise fail at first
        read, per sheet, rather than once at load."""

        def mistype(doc: dict[str, Any]) -> None:
            doc["podiums"]["member"] = member

        with pytest.raises(ValueError, match="placeholder"):
            load_config(rewrite(mistype))

    @pytest.mark.parametrize("bar", [-1.0, float("nan"), float("inf")])
    def test_a_tower_bar_outside_the_codec_is_rejected(self, rewrite, bar: float) -> None:
        """`min_tower_above_m` gates which podium lines ship (`Q195`): below
        zero it would ship a line above the roof, and a NaN would pass a
        one-sided test and ship no line at all."""

        def set_bar(doc: dict[str, Any]) -> None:
            doc["podiums"]["min_tower_above_m"] = bar

        with pytest.raises(ValueError, match="min_tower_above_m"):
            load_config(rewrite(set_bar))

    def test_a_missing_role_is_rejected(self, rewrite) -> None:
        def drop(doc: dict[str, Any]) -> None:
            del doc["podiums"]["blocks"]["fields"]["roof_level"]

        with pytest.raises(ValueError, match="roof_level"):
            load_config(rewrite(drop))

    def test_a_missing_code_role_is_rejected(self, rewrite) -> None:
        """The join asks for the tower and podium domain values by role, so a
        config that names only one fails at load, not at first join."""

        def drop(doc: dict[str, Any]) -> None:
            del doc["podiums"]["codes"]["podium"]

        with pytest.raises(ValueError, match="codes is missing podium"):
            load_config(rewrite(drop))

    def test_the_real_config_maps_both_code_roles(self, hong_kong) -> None:
        assert hong_kong.podiums.code("tower") != hong_kong.podiums.code("podium")


class TestLandmarks:
    """The `landmarks:` block — P3-6's hero placements.

    Stem *format* is deliberately not validated (an id's shape is a publisher's
    spelling, hard rule 3); a typo'd stem is `export.validate`'s catch. What
    load does refuse is everything that is wrong before any data is read.
    """

    def test_the_real_config_places_the_first_two_heroes(self, hong_kong) -> None:
        by_id = {landmark.id: landmark for landmark in hong_kong.landmarks}
        assert set(by_id) >= {"hkcec", "central_plaza"}
        for landmark in by_id.values():
            # A moored hull stands beside the city replacing nothing (`Q254`).
            assert landmark.replaces_source_ids or landmark.afloat, landmark.id

        # Central Plaza stays an authored, committed model.
        assert by_id["central_plaza"].asset.startswith("res://assets/authored/landmarks/")
        assert by_id["central_plaza"].source_paint is None

        # HKCEC is mesh-sourced (`P3-6` amendment): its model is generated
        # output, keeps the source orientation, and carries its own budget.
        hkcec = by_id["hkcec"]
        assert hkcec.asset == "res://assets/generated/landmarks/hkcec.glb"
        assert hkcec.rot_y_deg == 0.0
        assert hkcec.triangle_budget > 8000
        paint = hkcec.source_paint
        assert paint is not None
        assert {m.name for m in (paint.wall, paint.ribbon, paint.roof, paint.base)} == {
            "panel_pale",
            "curtain_glass",
            "roof_grey",
            "concrete_pale",
        }
        assert paint.ribbon_count == 10

    def test_the_block_is_optional(self, rewrite) -> None:
        def drop(doc: dict[str, Any]) -> None:
            doc.pop("landmarks")
            # The paint surfaces' only referent is the block being dropped, and
            # a material nothing references is refused — that refusal has its
            # own test; this one is about the landmarks block.
            for name in ("panel_pale", "roof_grey", "curtain_glass", "concrete_pale"):
                del doc["materials"][name]

        city = load_config(rewrite(drop))
        assert city.landmarks == ()

    def test_a_reused_id_is_rejected(self, rewrite) -> None:
        def duplicate(doc: dict[str, Any]) -> None:
            doc["landmarks"].append(dict(doc["landmarks"][0]))

        with pytest.raises(ValueError, match="reuses id"):
            load_config(rewrite(duplicate))

    def test_a_stem_claimed_twice_is_rejected(self, rewrite) -> None:
        """Two heroes over one building would fail export's set-equality check
        with a report pointing regions away from the config mistake."""

        def share(doc: dict[str, Any]) -> None:
            doc["landmarks"][1]["replaces_source_ids"] = list(
                doc["landmarks"][0]["replaces_source_ids"]
            )

        with pytest.raises(ValueError, match="already claimed"):
            load_config(rewrite(share))

    def test_a_mesh_sourced_hero_must_name_its_stems(self, rewrite) -> None:
        """The stage extracts the model *from* the stems, so an empty list is a
        model with no source. [0] is HKCEC, the mesh-sourced kind."""

        def strip(doc: dict[str, Any]) -> None:
            doc["landmarks"][0]["replaces_source_ids"] = []

        with pytest.raises(ValueError, match="mesh-sourced"):
            load_config(rewrite(strip))

    def test_an_authored_asset_may_replace_nothing(self, rewrite) -> None:
        """The authored door's ordinary case (`P5-10`): a prop stands beside
        the city and excludes no building. [1] is Central Plaza, the authored
        kind; the key may be empty or absent."""

        def strip(doc: dict[str, Any]) -> None:
            doc["landmarks"][1]["replaces_source_ids"] = []

        def drop(doc: dict[str, Any]) -> None:
            del doc["landmarks"][1]["replaces_source_ids"]

        for mutate in (strip, drop):
            by_id = {entry.id: entry for entry in load_config(rewrite(mutate)).landmarks}
            assert by_id["central_plaza"].replaces_source_ids == ()

    def test_the_ferry_floats_at_the_basemap_water_level(self, hong_kong) -> None:
        """`Q254`: an `afloat` hull's height is the water's, never a second number."""
        ferry = {landmark.id: landmark for landmark in hong_kong.landmarks}["star_ferry"]
        assert ferry.afloat
        assert hong_kong.basemap is not None
        assert ferry.elevation == hong_kong.basemap.water_level_m
        assert ferry.replaces_source_ids == ()

    @staticmethod
    def _ferry(doc: dict[str, Any]) -> dict[str, Any]:
        return next(entry for entry in doc["landmarks"] if entry["id"] == "star_ferry")

    def test_an_afloat_hull_follows_the_water_level(self, rewrite) -> None:
        def lower(doc: dict[str, Any]) -> None:
            doc["basemap"]["water_level_m"] = 0.25

        ferry = {entry.id: entry for entry in load_config(rewrite(lower)).landmarks}["star_ferry"]
        assert ferry.elevation == 0.25

    def test_an_afloat_hull_with_an_elevation_is_rejected(self, rewrite) -> None:
        def author(doc: dict[str, Any]) -> None:
            self._ferry(doc)["pos"]["elevation"] = 1.3

        with pytest.raises(ValueError, match="water_level_m"):
            load_config(rewrite(author))

    def test_an_afloat_flag_that_is_not_a_boolean_is_rejected(self, rewrite) -> None:
        def slip(doc: dict[str, Any]) -> None:
            self._ferry(doc)["afloat"] = "yes"

        with pytest.raises(ValueError, match="afloat"):
            load_config(rewrite(slip))

    def test_a_mesh_sourced_hero_cannot_float(self, rewrite) -> None:
        def sink(doc: dict[str, Any]) -> None:
            doc["landmarks"][0]["afloat"] = True
            del doc["landmarks"][0]["pos"]["elevation"]

        with pytest.raises(ValueError, match="cannot be afloat"):
            load_config(rewrite(sink))

    def test_an_afloat_hull_without_a_basemap_is_rejected(self, rewrite) -> None:
        def without(doc: dict[str, Any]) -> None:
            doc.pop("basemap")

        with pytest.raises(ValueError, match="needs a basemap"):
            load_config(rewrite(without))

    def test_a_replacement_list_that_is_not_a_list_is_rejected(self, rewrite) -> None:
        """Only an absent key defaults to empty; a falsy slip like `0` or
        `false` is still the wrong shape and must not read as "replaces nothing"."""

        def slip(doc: dict[str, Any]) -> None:
            doc["landmarks"][1]["replaces_source_ids"] = 0

        with pytest.raises(ValueError, match="list of stems"):
            load_config(rewrite(slip))

    def test_an_authored_asset_outside_the_authored_directory_is_rejected(self, rewrite) -> None:
        def relocate(doc: dict[str, Any]) -> None:
            # [1] is Central Plaza — the authored mode; [0] is mesh-sourced.
            doc["landmarks"][1]["asset"] = "res://assets/generated/central_plaza.glb"

        with pytest.raises(ValueError, match="authored/landmarks"):
            load_config(rewrite(relocate))

    def test_a_mesh_sourced_asset_must_be_its_derived_path(self, rewrite) -> None:
        """The stage writes `landmarks/<id>.glb`; any other asset spelling
        would ship a model the manifest points past."""

        def relocate(doc: dict[str, Any]) -> None:
            doc["landmarks"][0]["asset"] = "res://assets/authored/landmarks/hkcec.glb"

        with pytest.raises(ValueError, match="repainted source mesh"):
            load_config(rewrite(relocate))

    def test_a_mesh_sourced_bearing_is_rejected(self, rewrite) -> None:
        """The extracted mesh keeps its source orientation — a bearing on top
        would rotate it twice."""

        def rotate(doc: dict[str, Any]) -> None:
            doc["landmarks"][0]["rot_y_deg"] = 6.4

        with pytest.raises(ValueError, match="source orientation"):
            load_config(rewrite(rotate))

    def test_a_paint_material_missing_from_the_table_is_rejected(self, rewrite) -> None:
        """Paint surfaces resolve through the materials table — the invariant
        that no colour is authored anywhere else in the file."""

        def mistype(doc: dict[str, Any]) -> None:
            doc["landmarks"][0]["source_paint"]["materials"]["roof"] = "roof_gray"

        with pytest.raises(ValueError, match="materials: does not declare"):
            load_config(rewrite(mistype))

    def test_a_non_positive_triangle_budget_is_rejected(self, rewrite) -> None:
        def zero(doc: dict[str, Any]) -> None:
            doc["landmarks"][0]["triangle_budget"] = 0

        with pytest.raises(ValueError, match="positive integer"):
            load_config(rewrite(zero))

    def test_an_out_of_range_normal_threshold_is_rejected(self, rewrite) -> None:
        """Above 1 nothing ever matches and the whole mesh silently paints as
        wall — the quiet failure, refused loudly at load."""

        def overshoot(doc: dict[str, Any]) -> None:
            doc["landmarks"][0]["source_paint"]["roof_normal_y"] = 1.5

        with pytest.raises(ValueError, match="within"):
            load_config(rewrite(overshoot))

    def test_an_out_of_range_crease_is_rejected(self, rewrite) -> None:
        """At 180 growth crosses every edge and the first seed's surface
        floods the whole mesh."""

        def flood(doc: dict[str, Any]) -> None:
            doc["landmarks"][0]["source_paint"]["crease_deg"] = 180.0

        with pytest.raises(ValueError, match="crease_deg"):
            load_config(rewrite(flood))

    def test_a_non_boolean_reference_flag_is_rejected(self, rewrite) -> None:
        def mistype(doc: dict[str, Any]) -> None:
            doc["landmarks"][0]["source_paint"]["reference_texture"] = "yes"

        with pytest.raises(ValueError, match="reference_texture"):
            load_config(rewrite(mistype))

    def test_the_real_config_references_the_photo(self, hong_kong) -> None:
        paint = {landmark.id: landmark for landmark in hong_kong.landmarks}["hkcec"].source_paint
        assert paint.reference_texture is True
        assert 0.0 < paint.veto_ratio <= 1.0
        assert 0.0 < paint.crease_deg < 180.0

    def test_a_position_inside_no_region_is_rejected(self, rewrite) -> None:
        """Excluded wherever its sheets are read, shipped nowhere — a hole with
        no hero over it, refused at load rather than found in a build."""

        def strand(doc: dict[str, Any]) -> None:
            doc["landmarks"][0]["pos"]["easting"] = 800000.0

        with pytest.raises(ValueError, match="inside no declared region"):
            load_config(rewrite(strand))

    def test_a_missing_display_name_is_rejected(self, rewrite) -> None:
        def drop(doc: dict[str, Any]) -> None:
            del doc["landmarks"][0]["name"]["zh"]

        with pytest.raises(ValueError, match="zh"):
            load_config(rewrite(drop))

    def test_the_tile_suffix_is_parsed_onto_the_source(self, hong_kong) -> None:
        assert hong_kong.tiled_sources["topography"].tile_suffix == ".zip"
        assert hong_kong.tiled_sources["buildings"].tile_suffix is None

    def test_a_tile_suffix_without_a_dot_is_rejected(self, rewrite) -> None:
        def mistype(doc: dict[str, Any]) -> None:
            doc["tiled_sources"]["topography"]["tile_suffix"] = "zip"

        with pytest.raises(ValueError, match="tile_suffix"):
            load_config(rewrite(mistype))


class TestExtraCas:
    """`extra_cas:` — committed intermediates that complete a publisher's chain."""

    def test_paths_resolve_against_the_config_directory_and_exist(self, hong_kong) -> None:
        assert hong_kong.extra_cas
        for certificate in hong_kong.extra_cas:
            assert certificate.is_absolute()
            assert certificate.is_file()

    def test_the_key_is_optional(self, rewrite) -> None:
        city = load_config(rewrite(lambda doc: doc.pop("extra_cas")))
        assert city.extra_cas == ()

    def test_a_missing_certificate_is_rejected_at_load(self, rewrite) -> None:
        """Silently falling back to the default store would re-surface the
        publisher's broken chain as a mid-run download failure instead."""

        def mistype(doc: dict[str, Any]) -> None:
            doc["extra_cas"] = ["../certs/nonexistent.pem"]

        with pytest.raises(ValueError, match="does not exist"):
            load_config(rewrite(mistype))


class TestKerbsideRestrictions:
    """The `NSR` block (`P3-13`). Every guard here refuses a config that loads —
    a block that paints nothing, or a kind the surface stage has no case for,
    would otherwise surface as a quiet absence of yellow lines."""

    def test_hong_kong_declares_one(self, hong_kong) -> None:
        kerbside = hong_kong.roads.kerbside
        assert kerbside is not None
        # "All motor vehicles" and "Others" are painted lines (`Q56` measured
        # 93.9% of the latter carrying one in the drawings). The class-specific
        # codes stay out — not because they are signs, which the drawings
        # disproved, but because this codec cannot say *which* class.
        assert kerbside.painted_vehicle_types == frozenset({1, 5})
        assert not kerbside.painted_vehicle_types & {2, 3, 4}
        # 24 hours is a double yellow; every posted-hours code is a single.
        assert kerbside.kind_for(1) == "double"
        assert {kerbside.kind_for(code) for code in (2, 3, 4, 5)} == {"single"}

    def test_the_street_class_joins_on_a_declared_street_code(self, rewrite, hong_kong) -> None:
        """The hierarchy is read off the published domain, and a class with no
        key to join on is refused at load rather than classing nothing."""
        spec = hong_kong.roads.street_class
        assert spec.class_of("MAR") == "main" and spec.class_of("SER") == "minor"
        assert spec.class_of("ZZZ") is None

        def unkeyed(doc: dict[str, Any]) -> None:
            doc["roads"]["centrelines"]["fields"].pop("street_code")

        with pytest.raises(ValueError, match="declares no street_code"):
            load_config(rewrite(unkeyed))

        def doubled(doc: dict[str, Any]) -> None:
            doc["roads"]["street_class"]["classes"]["minor"].append("MAR")

        with pytest.raises(ValueError, match="in two classes"):
            load_config(rewrite(doubled))

    def test_the_block_is_optional(self, rewrite) -> None:
        """A city whose sources carry no such layer draws no kerbside line,
        which is the honest answer rather than the invented one."""
        city = load_config(rewrite(lambda doc: doc["roads"].pop("kerbside_restrictions")))
        assert city.roads.kerbside is None

    def test_an_unmapped_time_zone_raises_rather_than_defaulting(self, hong_kong) -> None:
        """These datasets are republished twice a year. A new code filed under a
        fallback would paint the wrong line everywhere it appeared."""
        with pytest.raises(KeyError, match="does not map to a kind"):
            hong_kong.roads.kerbside.kind_for(9)

    def test_an_empty_vehicle_type_list_is_rejected(self, rewrite) -> None:
        def empty(doc: dict[str, Any]) -> None:
            doc["roads"]["kerbside_restrictions"]["painted_vehicle_types"] = []

        with pytest.raises(ValueError, match="would paint nothing"):
            load_config(rewrite(empty))

    def test_a_kind_outside_the_vocabulary_is_rejected(self, rewrite) -> None:
        def invent(doc: dict[str, Any]) -> None:
            doc["roads"]["kerbside_restrictions"]["kinds"][1] = "triple"

        with pytest.raises(ValueError, match="expected one of"):
            load_config(rewrite(invent))

    def test_a_minimum_run_below_the_sampling_pitch_is_rejected(self, rewrite) -> None:
        """It could reject nothing: the shortest run the sampler can produce is
        one cell, so a minimum under that is a dial connected to nothing."""

        def blunt(doc: dict[str, Any]) -> None:
            doc["roads"]["kerbside_restrictions"]["min_run_m"] = 0.5

        with pytest.raises(ValueError, match="would reject nothing"):
            load_config(rewrite(blunt))


class TestKerbsideAudit:
    """The second-source block (`Q56`). Nothing in `pipeline/` reads it, and it
    is checked at load anyway — the alternative is a grader that dies on a typo
    after reading a 218 MB geodatabase."""

    def test_hong_kong_declares_one(self, hong_kong) -> None:
        audit = hong_kong.roads.kerbside.audit
        assert audit is not None
        assert audit.layer.layer == "DTAD_RST_ZONE_LINE"
        assert audit.layer.field("line_type") == "LINETYPE"
        # The Transport Department's own marking codes, from the index plan in
        # the drawings' dataspec: RM1040 is "no stopping at any time" drawn as
        # two continuous lines, RM1041 "no stopping part time" as one.
        assert audit.kinds == {"RM1040": "double", "RM1041": "single"}

    def test_it_names_a_source_that_exists(self, hong_kong) -> None:
        """A typo here would surface as a missing file after a build's work."""
        assert hong_kong.roads.kerbside.audit.source in hong_kong.sources

    def test_an_unfetchable_source_is_rejected(self, rewrite) -> None:
        def rename(doc: dict[str, Any]) -> None:
            doc["roads"]["kerbside_restrictions"]["audit"]["source"] = "no_such_source"

        with pytest.raises(ValueError, match="which is not in sources"):
            load_config(rewrite(rename))

    def test_the_block_is_optional(self, rewrite) -> None:
        """A city with one source and no way to check it says so by leaving the
        block out, rather than by an audit that grades a source against itself."""
        city = load_config(
            rewrite(lambda doc: doc["roads"]["kerbside_restrictions"].pop("audit")),
        )
        assert city.roads.kerbside is not None
        assert city.roads.kerbside.audit is None

    def test_a_kind_outside_the_vocabulary_is_rejected(self, rewrite) -> None:
        """The audit reaches a kind by its own route, so its vocabulary has to be
        checked on its own rather than inherited from the block it grades."""

        def invent(doc: dict[str, Any]) -> None:
            doc["roads"]["kerbside_restrictions"]["audit"]["kinds"]["RM1040"] = "triple"

        with pytest.raises(ValueError, match="expected one of"):
            load_config(rewrite(invent))

    def test_an_empty_kind_table_is_rejected(self, rewrite) -> None:
        """It would map every marking code to nothing, grade the whole region as
        unmapped, and report the two sources in perfect disagreement."""

        def empty(doc: dict[str, Any]) -> None:
            doc["roads"]["kerbside_restrictions"]["audit"]["kinds"] = {}

        with pytest.raises(ValueError, match="grade every metre unknown"):
            load_config(rewrite(empty))


class TestPagedSources:
    """`Q94`'s third source kind: a publisher that serves records a page at a time.

    Checked at load for `_tile_member`'s reason — a malformed template would
    otherwise surface on the first of twenty-two requests, deep into a 163 MB
    fetch.
    """

    @staticmethod
    def _body(**overrides):
        body = {
            "url": "https://example/q?offset={offset}&count={count}",
            "page_size": 3000,
            "max_pages": 60,
            "filename": "INV_PG.geojson",
        }
        return {**body, **overrides}

    def test_hong_kong_declares_the_pavement_polygon_source(self, hong_kong) -> None:
        source = hong_kong.paged_sources["pavement_polygon"]

        assert source.page_size == 3000
        assert source.filename == "INV_PG.geojson"
        # 🔴 The filename is what `carriageway_survey.edges[].layer` has to spell:
        # `pyogrio` names a GeoJSON layer after the stem.
        assert source.filename.startswith("INV_PG")
        assert "pavement_polygon" in hong_kong.source_ids

    def test_a_template_missing_a_placeholder_is_refused(self) -> None:
        with pytest.raises(ValueError, match=r"has no \{count\}"):
            _paged_source("s", self._body(url="https://example/q?offset={offset}"), "w")

    def test_a_template_carrying_a_THIRD_placeholder_is_refused(self) -> None:
        """⚠️ What a substring check misses, and why this mirrors `_tile_member`.

        `{bogus}` contains both required placeholders and still cannot be
        formatted, so a search-based check passes it at load and it fails on the
        first request instead."""
        with pytest.raises(ValueError, match="allows only"):
            _paged_source("s", self._body(url="https://e/q?o={offset}&c={count}&z={bogus}"), "w")

    def test_a_filename_that_could_escape_the_sources_tree_is_refused(self) -> None:
        """The same rule as `fetch._safe_segment`'s, null byte included."""
        for bad in ("../out.json", "a/b.json", "..", "a\x00b"):
            with pytest.raises(ValueError, match="not a plain filename"):
                _paged_source("s", self._body(filename=bad), "w")

    def test_a_page_size_or_ceiling_that_walks_nowhere_is_refused(self) -> None:
        with pytest.raises(ValueError, match="asks for nothing"):
            _paged_source("s", self._body(page_size=0), "w")
        with pytest.raises(ValueError, match="walks nowhere"):
            _paged_source("s", self._body(max_pages=0), "w")


class TestCarriagewaySurvey:
    """The published-carriageway-edge block (`Q57`). Nothing in `pipeline/` reads it, and it is
    validated at load anyway — the alternative is an instrument that dies on a
    typo after reading a 218 MB geodatabase and six map sheets."""

    def test_hong_kong_declares_all_three_publishers(self, hong_kong) -> None:
        survey = hong_kong.carriageway_survey
        assert survey is not None
        assert [edge.name for edge in survey.edges] == ["traffic_aids", "ib1000", "hyd_pavement"]

    def test_the_drawings_lead_because_they_draw_the_carriageway(self, hong_kong) -> None:
        """Order is preference. TD paints the edge of the carriageway; iB1000's
        margin is a topographic line that may follow a kerb, a wall or a lot
        boundary, and is the fallback for its density rather than its meaning."""
        first = hong_kong.carriageway_survey.edges[0]

        assert first.layer.layer == "DTAD_RD_MARK_LINE"
        assert first.codes == ("RM1108", "RM1109")
        assert not first.tiled

    def test_the_topographic_source_is_read_per_sheet(self, hong_kong) -> None:
        second = hong_kong.carriageway_survey.edges[1]

        assert second.tiled
        assert second.member == "{tile}/{tile}.gdb"
        assert second.codes == ("RM",)

    def test_the_maintained_surface_comes_last_and_is_read_as_an_AREA(self, hong_kong) -> None:
        """`Q94`. 🔴 **Last on purpose, though it is the most authoritative of the
        three.** Every width `Q95` published was measured against the two line
        publishers; putting HyD ahead of them re-baselines the lot in the commit
        that introduces it — measured, and it moved `e503` STEWART ROAD 10.536 ->
        10.462 m and *lost* `e119` TONNOCHY ROAD's published 16.25 m outright.

        ⚠️ **Third does not mean "only where the others are silent".** The
        publisher loop runs per station, so this one still joins the sample of an
        already-licensed edge wherever the other two failed to span a station —
        33 new edges and 50 refined, p50 0.019 m. What third guarantees is that
        it never overrides a station they answered."""
        third = hong_kong.carriageway_survey.edges[2]

        assert third.geometry == "area"
        assert third.source == "pavement_polygon"
        assert third.codes == ("1",)
        # The two line publishers are unchanged, which is the claim that matters.
        assert [edge.geometry for edge in hong_kong.carriageway_survey.edges[:2]] == [
            "line",
            "line",
        ]

    def test_off_grade_is_stated_as_an_exclusion(self, hong_kong) -> None:
        """⚠️ The regression this pins. At-grade is the *unmarked* case in both
        files — a null relative level in the drawings, the plain `RM` code in
        iB1000 — so it cannot be spelt as a list of included values. `Q57`
        measured that `A01`, the drawings' commonest relative level, sits within
        8 m of a level-1 edge 93% of the time: it is the elevated network, and
        an inclusion filter built on "commonest must mean normal" would have
        kept exactly the wrong 57% of the layer."""
        drawings, topographic, maintained = hong_kong.carriageway_survey.edges

        # `A02` is Mong Kok's and Sha Tin's, measured the same way (`Q313`).
        assert drawings.off_grade_codes == ("A01", "A02", "A03")
        assert drawings.elevation_field == "ELEVATION"
        # iB1000 has no level column at all, so its under-deck margin is
        # excluded by carrying a code (`RMU`) that `codes` does not list —
        # the omission is the filter, and there is nothing to declare.
        assert topographic.elevation_field is None
        assert topographic.off_grade_codes == ()
        assert "RMU" not in topographic.codes
        # ⚠️ **HyD is the exception that could have been written the other way**
        # and deliberately is not: its `LVL` domain is published and complete, so
        # ground level *could* be an inclusion. Stating it as an exclusion keeps
        # all three publishers reading the same way (`Q94`).
        assert maintained.elevation_field == "LVL"
        assert maintained.off_grade_codes == ("1", "2", "3", "-1", "-2", "-3")
        assert "0" not in maintained.off_grade_codes
        assert maintained.at_grade_codes == ("0",)

    def test_a_level_nobody_measured_is_refused_and_named(self, hong_kong) -> None:
        """`Q313`. An exclusion read `A02` as the street's kerb for as long as
        the only region built had none: 83 flyover edge lines in Mong Kok."""
        drawings, _, maintained = hong_kong.carriageway_survey.edges

        assert [drawings.at_grade(level) for level in (None, "", "A01", "A02")] == [
            True,
            True,
            False,
            False,
        ]
        with pytest.raises(ValueError, match="level 'A04' is in neither"):
            drawings.at_grade("A04")
        assert maintained.at_grade("0") and not maintained.at_grade("-1")
        with pytest.raises(ValueError, match="level '4' is in neither"):
            maintained.at_grade("4")

    def test_every_named_source_can_be_fetched(self, hong_kong) -> None:
        """A typo would surface as a missing file after a build's worth of work."""
        for edge in hong_kong.carriageway_survey.edges:
            # ⚠️ Three kinds since `Q94`: a paged source assembles into one file
            # and is read exactly as a plain one, so it resolves the same way.
            known = (
                hong_kong.tiled_sources
                if edge.tiled
                else {**hong_kong.sources, **hong_kong.paged_sources}
            )
            assert edge.source in known

    def test_the_block_is_optional(self, rewrite) -> None:
        """A city with no published carriageway edge says so by leaving the
        block out, and is then honestly unmeasurable rather than measured
        against an invented width."""
        cities = rewrite(lambda doc: doc.pop("carriageway_survey"))
        city = load_config(cities)

        assert city.carriageway_survey is None

    def test_an_unknown_key_in_the_block_is_refused(self, rewrite) -> None:
        """🔴 Closed since `Q128` put the first key a BUILD reads in this block.
        Before that a typo cost a report; now an unrecognised key would leave the
        strip confirmation at its default and publish a different city with every
        counter closing."""
        cities = rewrite(lambda doc: doc["carriageway_survey"].update({"confirm_with_in_m": 1.0}))

        with pytest.raises(ValueError, match="unknown keys"):
            load_config(cities)

    def test_the_confirmation_tolerance_is_optional(self, rewrite) -> None:
        """Absent means the strip does not publish, rather than publishing at
        some default: `Q127` swept it and found a trade curve, not a plateau."""
        cities = rewrite(lambda doc: doc["carriageway_survey"].pop("confirm_within_m"))

        assert load_config(cities).carriageway_survey.confirm_within_m is None

    def test_a_confirmation_tolerance_of_zero_is_refused(self, rewrite) -> None:
        """Zero confirms nothing while reading as a declared intent to."""
        cities = rewrite(lambda doc: doc["carriageway_survey"].update({"confirm_within_m": 0.0}))

        with pytest.raises(ValueError, match="must be positive"):
            load_config(cities)

    def test_the_area_publisher_is_read_off_the_declared_specs(self, hong_kong) -> None:
        """A `hyd_strip` width publishes this name into `width_publisher`, which
        `verify_road_graph.gd` requires non-empty — and a literal here would be a
        second copy of a name hard rule 3 keeps in the city file."""
        assert hong_kong.carriageway_survey.area_publisher == "hyd_pavement"

    def test_the_lane_lines_are_a_separate_list_from_the_edges(self, hong_kong) -> None:
        """`Q127`. A lane line cast at as a carriageway edge stops a ray one lane
        in, so the two lists must never share an entry — and `edges` must still
        be exactly the three publishers the build reads."""
        survey = hong_kong.carriageway_survey
        lane_codes = {code for entry in survey.lane_lines for code in entry.codes}

        assert lane_codes
        assert not lane_codes & {code for entry in survey.edges for code in entry.codes}
        assert [entry.name for entry in survey.edges] == [
            "traffic_aids",
            "ib1000",
            "hyd_pavement",
        ]

    def test_lane_lines_refuse_an_area(self, rewrite) -> None:
        def area(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["lane_lines"][0]["geometry"] = "area"

        with pytest.raises(ValueError, match="a lane line is a line"):
            load_config(rewrite(area))

    def test_empty_lane_lines_are_refused_and_absent_ones_are_not(self, rewrite) -> None:
        def empty(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["lane_lines"] = []

        with pytest.raises(ValueError, match="leave the key out"):
            load_config(rewrite(empty))

        city = load_config(rewrite(lambda doc: doc["carriageway_survey"].pop("lane_lines")))
        assert city.carriageway_survey.lane_lines == ()

    def test_the_manual_bounds_load(self, rewrite) -> None:
        """`Q95`. Hard rule 3 keeps them in the city file — the second city has
        its own design manual — and hard rule 4 keeps them out of the tool."""
        bounds = load_config().carriageway_survey.width_bounds

        assert (bounds.max_m, bounds.min_m, bounds.hard_min_m) == (16.5, 7.3, 3.0)
        assert bounds.lane_m == (3.0, 3.65)
        # The decomposition's three. `dual_max_m` is Table 3.4.2.1's dual
        # column and deliberately not the single column `max_m` reads.
        assert (bounds.dual_max_m, bounds.median_max_m) == (14.6, 5.5)
        # …and the same column's other end, which is what says whether a span
        # crossed a median at all. A distributor's two-lane dual carriageway.
        assert bounds.dual_min_m == 6.75
        assert bounds.pair_bearing_tolerance_deg == 30.0

    def test_a_dual_ceiling_at_or_above_the_span_ceiling_is_rejected(self, rewrite) -> None:
        """One carriageway of a pair is part of a span, so its ceiling has to sit
        under the span's. Equal or above, the tighter dual column — the entire
        reason for reading a second column — stops applying and the decomposed
        half is bounded by nothing the whole was not already bounded by."""

        def wide(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["width_bounds"]["dual_max_m"] = 16.5

        with pytest.raises(ValueError, match="hard_min_m < dual_max_m < max_m"):
            load_config(rewrite(wide))

    def test_a_dual_floor_outside_its_own_column_is_rejected(self, rewrite) -> None:
        """The crossing rule reads the dual column's two ends as brackets around
        an undecided band. At or below `hard_min_m` the band is empty and every
        span reads as uncrossed; at or above `dual_max_m` the narrowest
        carriageway of a pair would be wider than the widest and nothing could
        read as crossed. Either way a state becomes unreachable and the rule has
        stopped classifying while still printing a table."""

        def wide(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["width_bounds"]["dual_min_m"] = 14.6

        with pytest.raises(ValueError, match="hard_min_m < dual_min_m < dual_max_m"):
            load_config(rewrite(wide))

    def test_a_separator_wider_than_the_span_is_rejected(self, rewrite) -> None:
        """The residual is what is left of the span after both carriageways, so a
        bound above the span's own ceiling bounds nothing."""

        def wide(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["width_bounds"]["median_max_m"] = 16.5

        with pytest.raises(ValueError, match="cannot be wider than the span"):
            load_config(rewrite(wide))

    def test_a_pairing_tolerance_at_ninety_is_rejected(self, rewrite) -> None:
        """At 90 a perpendicular centreline reads as opposed, so a side street
        meeting a main road becomes its own carriageway's partner — the match the
        bar exists to refuse. `_roadmarks` refuses its own tolerance at 90 for
        the mirror-image reason."""

        def flat(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["width_bounds"]["pair_bearing_tolerance_deg"] = 90.0

        with pytest.raises(ValueError, match="perpendicular centreline"):
            load_config(rewrite(flat))

    def test_the_bounds_are_optional(self, rewrite) -> None:
        """A city whose manual nobody has transcribed reports the near-side
        overhang only, which is the honest answer rather than a default."""

        def drop(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"].pop("width_bounds")

        city = load_config(rewrite(drop))

        assert city.carriageway_survey.width_bounds is None

    def test_bounds_out_of_order_are_rejected(self, rewrite) -> None:
        """An inverted pair loads cleanly and produces a report in which every
        station is refused, or none is — and both read as a finding about the
        city rather than about the config."""

        def inverted(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["width_bounds"]["min_m"] = 20.0

        with pytest.raises(ValueError, match="hard_min_m < min_m < max_m"):
            load_config(rewrite(inverted))

    def test_a_lane_range_that_is_not_ascending_is_rejected(self, rewrite) -> None:
        def backwards(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["width_bounds"]["lane_m"] = [3.65, 3.0]

        with pytest.raises(ValueError, match="ascending and positive"):
            load_config(rewrite(backwards))

    def test_an_infinite_lane_width_is_rejected(self, rewrite) -> None:
        """YAML 1.1 resolves `.inf`, and this file relies on that for
        `height_bands`' open last band. Here it loads cleanly past an ascending
        check — `3.0 < inf` is true — and then gives `lane_bracket` a zero lower
        bound against a real upper one, publishing an inverted bracket with no
        error. `_measures` covers the three metre figures; the pair needs the
        same rule applied by hand."""

        def unbounded(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["width_bounds"]["lane_m"] = [3.0, float("inf")]

        with pytest.raises(ValueError, match="finite and positive"):
            load_config(rewrite(unbounded))

    def test_a_lane_floor_above_the_hard_minimum_is_rejected(self, rewrite) -> None:
        """The two would then disagree about what one lane is, and a width the
        hard minimum keeps would bracket to no lanes at all."""

        def wide(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["width_bounds"]["lane_m"] = [4.0, 5.0]

        with pytest.raises(ValueError, match="bracket to no lanes"):
            load_config(rewrite(wide))

    def test_an_empty_edge_list_is_rejected(self, rewrite) -> None:
        """It would report total coverage of nothing, which reads as agreement."""

        def empty(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["edges"] = []

        with pytest.raises(ValueError, match="is empty"):
            load_config(rewrite(empty))

    def test_repeated_names_are_rejected(self, rewrite) -> None:
        """The report is keyed by name, so a duplicate merges two publishers into
        one column and hides the disagreement that is the reason for reading
        more than one of them."""

        def collide(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["edges"][1]["name"] = doc["carriageway_survey"]["edges"][0][
                "name"
            ]

        with pytest.raises(ValueError, match="repeated names"):
            load_config(rewrite(collide))

    def test_an_empty_code_list_is_rejected(self, rewrite) -> None:
        """It would match no feature and report the source as carrying nothing,
        which is indistinguishable from a publisher having dropped the layer."""

        def empty(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["edges"][0]["codes"] = []

        with pytest.raises(ValueError, match="codes is empty"):
            load_config(rewrite(empty))

    def test_an_unfetchable_plain_source_is_rejected(self, rewrite) -> None:
        def rename(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["edges"][0]["source"] = "no_such_source"

        with pytest.raises(ValueError, match="which is not in sources"):
            load_config(rewrite(rename))

    def test_an_unfetchable_tiled_source_is_rejected(self, rewrite) -> None:
        """The per-sheet entry is checked against `tiled_sources`, not `sources`
        — naming a plain source there would fetch one file and read it as six."""

        def rename(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["edges"][1]["source"] = "road_network_gdb"

        with pytest.raises(ValueError, match="which is not in tiled_sources"):
            load_config(rewrite(rename))

    def test_a_lamp_source_the_city_does_not_publish_is_rejected(self, rewrite) -> None:
        """`lamps` and `parked.bays` were never on the hand-kept list of
        checked blocks, so a typo in either loaded and failed stages later."""

        def rename(doc: dict[str, Any]) -> None:
            doc["lamps"]["source"] = "no_such_source"

        with pytest.raises(ValueError, match=r"lamps\.source names 'no_such_source'"):
            load_config(rewrite(rename))

    def test_a_bay_source_the_city_does_not_publish_is_rejected(self, rewrite) -> None:
        def rename(doc: dict[str, Any]) -> None:
            doc["parked"]["bays"]["source"] = "no_such_source"

        with pytest.raises(ValueError, match=r"parked\.bays\.source names 'no_such_source'"):
            load_config(rewrite(rename))

    def test_a_basemap_source_the_city_does_not_publish_is_rejected(self, rewrite) -> None:
        def rename(doc: dict[str, Any]) -> None:
            doc["basemap"]["source"] = "no_such_source"

        with pytest.raises(ValueError, match=r"basemap\.source names 'no_such_source'"):
            load_config(rewrite(rename))

    def test_a_malformed_member_placeholder_is_rejected(self, rewrite) -> None:
        """Otherwise it surfaces at first read, once per sheet, rather than at
        load — the same reason `podiums.member` is checked here."""

        def broken(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["edges"][1]["member"] = "{sheet}/{sheet}.gdb"

        with pytest.raises(ValueError, match="placeholder"):
            load_config(rewrite(broken))

    def test_off_grade_codes_without_a_column_to_read_them_from_is_rejected(self, rewrite) -> None:
        """⚠️ It would load, filter nothing, and publish a level-0 figure computed
        over the flyovers too — inert config that still prints a plausible
        number, which is the failure `_sampling_block` refuses for."""

        def orphan(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["edges"][1]["off_grade_codes"] = ["RMU"]

        with pytest.raises(ValueError, match="no 'elevation' role"):
            load_config(rewrite(orphan))

    def test_a_missing_edge_type_role_is_rejected(self, rewrite) -> None:
        def drop(doc: dict[str, Any]) -> None:
            doc["carriageway_survey"]["edges"][0]["fields"].pop("edge_type")

        with pytest.raises(ValueError, match="missing edge_type"):
            load_config(rewrite(drop))


class TestCarve:
    """🔴 An edge id is a read ORDINAL, so the list names each road by the
    `(source_id, run)` its edge publishes (`Q314`) and is keyed by region."""

    def test_the_shipped_list_belongs_to_wan_chai_alone(self, hong_kong) -> None:
        """`Q19`'s population came from running `carriageway_occupancy` over
        `wan_chai`. Nobody has run it on the other three regions, so they have no
        list — which is a measurement not yet taken, never an omission."""
        assert hong_kong.carve is not None
        # e233, e55, e485, e788, e398, e256, e327, e99 and e207 as built today.
        assert hong_kong.carve.edges_for("wan_chai") == (
            (2783, 0),
            (614, 0),
            (21182, 0),
            (35582, 0),
            (15827, 0),
            (3142, 0),
            (12873, 0),
            (1134, 0),
            (2198, 0),
        )
        for region_id in ("causeway_bay", "sha_tin", "mong_kok"):
            assert hong_kong.carve.edges_for(region_id) == ()

    def test_the_parapet_band_is_shipped_over_the_listed_ramps_alone(self, hong_kong) -> None:
        """`P3-51`, `Q147`: no level and no on-structure station — the band's
        population is the carve's own `edges`. `[1]` / `true` is the switch
        that made every flyover jumpable, and the user withdrew it."""
        band = hong_kong.carve.parapets
        assert band is not None
        assert band.levels == ()
        assert band.on_structure is False
        assert band.reach_m == pytest.approx(1.5)
        assert band.wall_tolerance_m == pytest.approx(0.3)
        assert band.wall_max_m == pytest.approx(2.5)
        assert band.face_above_m == pytest.approx(0.0)

    def test_a_wall_max_under_the_tolerance_is_refused(self, rewrite) -> None:
        """Nothing would be a parapet: every cap is above the tolerance and
        every wall's top is above the max."""

        def inverted(doc: dict[str, Any]) -> None:
            doc["carve"]["parapets"]["wall_max_m"] = 0.2

        with pytest.raises(ValueError, match="wall_max_m must be above"):
            load_config(rewrite(inverted))

    def test_the_flyover_switch_still_parses(self, rewrite) -> None:
        """The wider call is reopened by config, never re-derived: a level and
        the on-structure runs load as the population they name."""

        def flyovers(doc: dict[str, Any]) -> None:
            doc["carve"]["parapets"]["levels"] = [1]
            doc["carve"]["parapets"]["on_structure"] = True

        band = load_config(rewrite(flyovers)).carve.parapets
        assert band.levels == (1,)
        assert band.on_structure is True

    def test_a_zero_reach_is_refused(self, rewrite) -> None:
        def flat(doc: dict[str, Any]) -> None:
            doc["carve"]["parapets"]["reach_m"] = 0.0

        with pytest.raises(ValueError, match="reach_m must be positive"):
            load_config(rewrite(flat))

    def test_an_undeclared_region_carves_nothing_rather_than_raising(self, hong_kong) -> None:
        """The accessor's whole job. A region absent from the block is a region
        with nothing to cut, so it must answer empty and let the stage no-op —
        a lookup failure here would make every unmeasured region a build error."""
        assert hong_kong.carve is not None
        assert hong_kong.carve.edges_for("kennedy_town") == ()

    def test_a_region_nobody_declares_is_refused_at_load(self, rewrite) -> None:
        """🔴 The gain in moving the check this early. An edge id can only be
        caught at stage 6 of 19, against a graph, and then only when it happens
        to fall outside that region's range — `mong_kok` resolves 7 of `wan_chai`'s
        8. A region *name* is checkable here, with nothing built."""

        def stray(doc: dict[str, Any]) -> None:
            doc["carve"]["edges"]["kowloon_tong"] = [[1, 0], [2, 0]]

        with pytest.raises(ValueError, match="not a declared region"):
            load_config(rewrite(stray))

    def test_a_bare_list_is_refused(self, rewrite) -> None:
        """The pre-`P5-7` shape. It loaded, and it named ARGYLE STREET in
        `mong_kok` — so it must fail rather than be read as some default
        region's list.

        ⚠️ **Refused as the wrong shape and never as "empty"**: a stale branch
        carries eight real ids here, and a migration told its list is empty
        goes looking for the wrong thing."""

        def flatten(doc: dict[str, Any]) -> None:
            doc["carve"]["edges"] = [[2783, 0], [614, 0]]

        with pytest.raises(ValueError, match="must be a mapping of region id"):
            load_config(rewrite(flatten))

    def test_a_region_mapped_to_nothing_is_refused(self, rewrite) -> None:
        """One level down from the empty-block rule, and for its reason: a region
        declaring no edges reports a clean run over nothing, which reads like
        success. Leave the region out and it says the same thing honestly."""

        def empty(doc: dict[str, Any]) -> None:
            doc["carve"]["edges"]["causeway_bay"] = []

        with pytest.raises(ValueError, match="causeway_bay is empty"):
            load_config(rewrite(empty))

    def test_a_repeated_run_within_one_region_is_refused(self, rewrite) -> None:
        """Two prisms over one edge would double every metre it reports."""

        def twice(doc: dict[str, Any]) -> None:
            doc["carve"]["edges"]["wan_chai"] = [[2783, 0], [2783, 0]]

        with pytest.raises(ValueError, match="repeats a run"):
            load_config(rewrite(twice))

    def test_an_edge_id_is_refused_and_told_what_to_write(self, rewrite) -> None:
        """The shape the list had while it held ids (`Q314`): a stale branch
        carries nine bare integers, and read as source ids they would name nine
        other centrelines."""

        def ids(doc: dict[str, Any]) -> None:
            doc["carve"]["edges"]["wan_chai"] = [233, 55]

        with pytest.raises(ValueError, match=r"is 233, expected \[source_id, run\]"):
            load_config(rewrite(ids))

    def test_a_second_region_takes_its_own_runs(self, rewrite) -> None:
        def shared(doc: dict[str, Any]) -> None:
            doc["carve"]["edges"]["causeway_bay"] = [[41, 0], [41, 1]]

        city = load_config(rewrite(shared))
        assert city.carve is not None
        assert city.carve.edges_for("causeway_bay") == ((41, 0), (41, 1))
        assert (614, 0) in city.carve.edges_for("wan_chai")

    def test_the_measures_stay_city_wide(self, hong_kong) -> None:
        """🔴 Only the population is per-region; the bars are Hong Kong's.
        `headroom_m` is the territory's vehicular-underpass headroom, so a
        per-region copy would be the duplication hard rule 3 forbids."""
        assert hong_kong.carve is not None
        assert hong_kong.carve.headroom_m == 5.1
        # A region maps to runs and nothing else. Were it a mapping, a bar
        # could be set per region and `headroom_m` would stop being one number.
        assert all(isinstance(ids, tuple) for ids in hong_kong.carve.edges.values())


class TestClearance:
    """`P3-29`'s player bar: the car's own width, beside the lane the router uses."""

    def test_the_shipped_bar_is_the_car_and_not_the_lane(self, hong_kong) -> None:
        """The two must never converge. `Q19` ruled the player fence is set at the
        car; re-pointing `RoadGraph.is_passable` at this value would send traffic
        down `e207`'s 1.95 m, which is why they are two numbers and not one."""
        assert hong_kong.clearance is not None
        assert hong_kong.clearance.car_width_m == 1.695  # a Crown Comfort, Q153
        assert hong_kong.clearance.car_width_m < hong_kong.roads.lane_width_m

    def test_the_block_is_optional(self, rewrite) -> None:
        """Absent, nothing is fenced and the bundle is byte-identical — the same
        shape `carve` has, and how a fence is proved to move only what it claims."""

        def drop(doc: dict[str, Any]) -> None:
            doc.pop("clearance")

        assert load_config(rewrite(drop)).clearance is None

    def test_a_vertical_bar_added_here_is_rejected(self, rewrite) -> None:
        """🔴 The ratchet on `Q19`'s withdrawn vertical term, and the reason this
        block goes through `_thresholds` rather than `_measures`.

        `Q19` prescribed a `suspension_travel_m` beside the width; `P3-29` built
        it, measured it and withdrew it — it fences three climbing edges whose
        ribbon merely disagrees with the deck it rests on, and misses `e99`, the
        edge it was prescribed for. Re-added here it would parse, load and tune
        nothing while reading as configured, which is exactly how the argument
        would be lost rather than re-opened."""

        def revive(doc: dict[str, Any]) -> None:
            doc["clearance"]["suspension_travel_m"] = 0.18

        with pytest.raises(ValueError, match="does not use suspension_travel_m"):
            load_config(rewrite(revive))

    def test_a_bar_of_zero_is_rejected(self, rewrite) -> None:
        """Zero is degenerate rather than merely strict here: every edge would
        clear it, the fence would be empty, and a build with no fence at all
        reads exactly like a build whose fence found nothing to do."""

        def flatten(doc: dict[str, Any]) -> None:
            doc["clearance"]["car_width_m"] = 0.0

        with pytest.raises(ValueError, match="car_width_m"):
            load_config(rewrite(flatten))


class TestRegionJoin:
    """`Q116`'s neighbour rule and the widened read frames (`P5-7c`).

    The silent failure this block exists to catch is a read that widens on a
    side with no neighbour, or fails to widen on the side with one: both build,
    both publish, and only a far half measured against nothing shows it.
    """

    def test_neighbours_are_derived_from_shared_whole_edges(self, hong_kong) -> None:
        assert hong_kong.neighbours("wan_chai") == {"east": "causeway_bay"}
        assert hong_kong.neighbours("causeway_bay") == {"west": "wan_chai"}
        assert hong_kong.neighbours("mong_kok") == {}

    def test_the_reach_widens_only_the_shared_side(self, hong_kong) -> None:
        reach = hong_kong.join.reach_m
        assert hong_kong.read_reach("wan_chai") == {
            "west": 0.0,
            "east": reach,
            "south": 0.0,
            "north": 0.0,
        }
        assert hong_kong.read_reach("mong_kok") == dict.fromkeys(SIDES, 0.0)

        own, box = hong_kong.projected_bounds("wan_chai"), hong_kong.read_box("wan_chai")
        assert box.max_easting == pytest.approx(own.max_easting + reach)
        assert (box.min_easting, box.min_northing, box.max_northing) == (
            own.min_easting,
            own.min_northing,
            own.max_northing,
        )

        low, high = hong_kong.read_extent("causeway_bay")
        assert low == (-reach, 0.0)
        assert high == hong_kong.region_high("causeway_bay")

        lonlat = hong_kong.read_bounds("wan_chai")
        region = hong_kong.region("wan_chai").bounds
        assert lonlat.east > region.east
        assert (lonlat.west, lonlat.south, lonlat.north) == (
            region.west,
            region.south,
            region.north,
        )

    def test_the_clip_box_extends_along_the_shared_axis_only(self, hong_kong) -> None:
        """`P5-7e`: the union of two rectangles across the shared axis moved
        45 of Wan Chai's own outer-edge cuts by centimetres of meridian
        convergence, so the box widens only toward the neighbour."""
        wc_high = hong_kong.region_high("wan_chai")
        (low, high) = hong_kong.clip_extent("wan_chai")
        (_, cb_high_in_wc) = hong_kong.rect_of("causeway_bay", frame="wan_chai")

        assert low == (0.0, 0.0)
        assert high == (cb_high_in_wc[0], wc_high[1])
        assert high[0] > wc_high[0]

        cb_high = hong_kong.region_high("causeway_bay")
        (low, high) = hong_kong.clip_extent("causeway_bay")
        (wc_low_in_cb, _) = hong_kong.rect_of("wan_chai", frame="causeway_bay")
        assert low == (wc_low_in_cb[0], 0.0)
        assert low[0] < 0.0
        assert high == cb_high

        assert hong_kong.clip_extent("mong_kok") == ((0.0, 0.0), hong_kong.region_high("mong_kok"))

    def test_the_frame_offset_is_the_city_offset_difference_and_antisymmetric(
        self, hong_kong
    ) -> None:
        """`P5-9a`: the one delta `join.py` and the resident budget's pair mode
        both move a region by. Whole metres, so exact, and each side's view of
        the other is the negation of its own."""
        there = hong_kong.frame_offset("causeway_bay", frame="wan_chai")
        back = hong_kong.frame_offset("wan_chai", frame="causeway_bay")
        assert there == (1649.0, 0.0, 0.0)
        assert back == (-1649.0, 0.0, 0.0)
        assert hong_kong.frame_offset("wan_chai", frame="wan_chai") == (0.0, 0.0, 0.0)
        assert hong_kong.rect_of("causeway_bay", frame="wan_chai")[0] == (there[0], there[2])

    def test_a_region_with_no_neighbour_reads_its_own_frame(self, hong_kong) -> None:
        """The inertness proof in code form: `mong_kok` reads what it always read."""
        assert hong_kong.read_box("mong_kok") == hong_kong.projected_bounds("mong_kok")
        assert hong_kong.read_bounds("mong_kok") == hong_kong.region("mong_kok").bounds
        assert hong_kong.read_extent("mong_kok") == ((0.0, 0.0), hong_kong.region_high("mong_kok"))

    def test_without_a_join_block_nothing_widens(self, rewrite) -> None:
        def drop(doc: dict[str, Any]) -> None:
            del doc["join"]

        city = load_config(rewrite(drop))
        assert city.join is None
        assert city.neighbours("wan_chai") == {"east": "causeway_bay"}
        assert city.read_box("wan_chai") == city.projected_bounds("wan_chai")

    def test_overlapping_regions_are_rejected(self, rewrite) -> None:
        def overlap(doc: dict[str, Any]) -> None:
            doc["regions"]["causeway_bay"]["bounds"]["west"] = 114.187

        with pytest.raises(ValueError, match="overlap"):
            load_config(rewrite(overlap))

    def test_a_partial_shared_edge_is_rejected(self, rewrite) -> None:
        """Touching along part of an edge is neither disjoint nor a neighbour:
        the union of the two rectangles is not a rectangle, which is the shape
        `roads.clip` cuts to."""

        def shorten(doc: dict[str, Any]) -> None:
            doc["regions"]["causeway_bay"]["bounds"]["north"] = 22.283

        with pytest.raises(ValueError, match="part of an edge"):
            load_config(rewrite(shorten))

    def test_a_corner_contact_is_not_a_neighbour_and_is_allowed(self, rewrite) -> None:
        def corner(doc: dict[str, Any]) -> None:
            doc["regions"]["causeway_bay"]["bounds"] = {
                "west": 114.188,
                "east": 114.204,
                "south": 22.284,
                "north": 22.290,
            }

        city = load_config(rewrite(corner))
        assert city.neighbours("wan_chai") == {}

    def test_a_zero_reach_is_rejected(self, rewrite) -> None:
        def zero(doc: dict[str, Any]) -> None:
            doc["join"]["reach_m"] = 0.0

        with pytest.raises(ValueError, match="reach_m"):
            load_config(rewrite(zero))


class TestEveryKeyIsRead:
    """A key nothing reads is a setting that tunes nothing (`P3-35f`, `Q133`)."""

    def test_the_shipped_config_declares_nothing_unread(self, hong_kong) -> None:
        """Loading IS the assertion: `load_config` refuses an unread key."""
        assert hong_kong.lamps is not None

    def test_a_spare_key_beside_a_blocks_measurements_is_refused(self, rewrite) -> None:
        """`lamps:` reads its lengths with `_measures`, beside roles and a layer, so
        `_thresholds`' closed-key check could never be asked of it."""

        def mutate(document) -> None:
            document["lamps"]["column_hieght_m"] = 9.0

        with pytest.raises(ValueError, match=r"keys nothing reads: .*lamps:column_hieght_m"):
            load_config(rewrite(mutate))

    def test_a_misspelt_key_deep_in_a_list_is_named_where_it_is(self, rewrite) -> None:
        def mutate(document) -> None:
            document["railings"]["classes"][0]["outsett_m"] = 0.3

        with pytest.raises(ValueError, match=r"railings:classes\[0\]:outsett_m"):
            load_config(rewrite(mutate))


def _drop_afloat(doc: dict[str, Any]) -> None:
    """Remove every `afloat` landmark, which a city without a basemap refuses."""
    doc["landmarks"] = [entry for entry in doc["landmarks"] if not entry.get("afloat")]


class TestBasemapBlock:
    def test_a_reach_past_the_fetch_is_refused(self, rewrite) -> None:
        def far(doc: dict[str, Any]) -> None:
            doc["basemap"]["reach_m"] = 5000.0

        with pytest.raises(ValueError, match="fetches only"):
            load_config(rewrite(far))

    def test_the_block_is_optional(self, rewrite) -> None:
        """Dropped together with the water's material: a city that draws no
        harbour declares no colour for one (`_check_every_material_is_used`)."""

        def without(doc: dict[str, Any]) -> None:
            doc.pop("basemap")
            # The far version stands on the basemap's water (`P3-100`), and a
            # far-only region is nothing without it.
            doc.pop("backdrop")
            doc["regions"].pop("tsim_sha_tsui")
            doc["materials"].pop("sea_water")
            doc["materials"].pop("park_grass")
            # A moored hull floats on that water (`Q254`).
            _drop_afloat(doc)

        assert load_config(rewrite(without)).basemap is None

    def test_a_far_shore_without_the_basemap_is_refused(self, rewrite) -> None:
        def without(doc: dict[str, Any]) -> None:
            doc.pop("basemap")
            doc["materials"].pop("sea_water")
            doc["materials"].pop("park_grass")
            _drop_afloat(doc)

        with pytest.raises(ValueError, match="backdrop needs a basemap"):
            load_config(rewrite(without))

    def test_a_far_only_region_without_a_backdrop_is_refused(self, rewrite) -> None:
        """It would ship nothing at all (`Q249`)."""

        def without(doc: dict[str, Any]) -> None:
            doc.pop("backdrop")

        with pytest.raises(ValueError, match="tsim_sha_tsui are far_only"):
            load_config(rewrite(without))

    def test_a_far_only_neighbour_is_refused(self, rewrite) -> None:
        """A neighbour is driven into across the shared edge, and a far-only
        region has no roads to drive into."""

        def beside(doc: dict[str, Any]) -> None:
            doc["regions"]["tsim_sha_tsui"]["bounds"] = {
                "west": 114.204,
                "east": 114.220,
                "south": 22.276,
                "north": 22.284,
            }

        with pytest.raises(ValueError, match="far_only and shares an edge with causeway_bay"):
            load_config(rewrite(beside))

    def test_a_far_only_region_is_no_driven_region_and_no_neighbour(self, hong_kong) -> None:
        region = hong_kong.region("tsim_sha_tsui")
        assert region.far_only and region.tile_size_m == 0.0
        assert "tsim_sha_tsui" not in hong_kong.drivable_regions
        assert set(hong_kong.drivable_regions) == set(hong_kong.regions) - {"tsim_sha_tsui"}

    def test_far_only_must_be_a_flag(self, rewrite) -> None:
        def stringy(doc: dict[str, Any]) -> None:
            doc["regions"]["tsim_sha_tsui"]["far_only"] = "yes"

        with pytest.raises(ValueError, match="far_only must be true or false"):
            load_config(rewrite(stringy))

    def test_the_water_is_a_material_and_sits_at_sea_level(self, hong_kong) -> None:
        """The world's water (2026-09-25): its colour comes from `materials:`
        like every other, and it is drawn at mean sea level on the Principal
        Datum — a fact, not a dial."""
        assert hong_kong.basemap.water_material is hong_kong.materials["sea_water"]
        assert hong_kong.basemap.water_level_m == 1.3
        assert hong_kong.basemap.seabed_m < hong_kong.basemap.water_level_m

    def test_the_parks_are_a_material(self, hong_kong) -> None:
        """The parks in the world (2026-09-25): the green the tile stage paints
        comes from `materials:`, graded by the palette rule like the rest."""
        assert hong_kong.basemap.park_material is hong_kong.materials["park_grass"]

    def test_a_seabed_above_the_water_is_refused(self, rewrite) -> None:
        def raised(doc: dict[str, Any]) -> None:
            doc["basemap"]["seabed_m"] = doc["basemap"]["water_level_m"]

        with pytest.raises(ValueError, match="not under water_level_m"):
            load_config(rewrite(raised))

    def test_a_built_shoreline_is_one_that_bounds_the_sea(self, hong_kong, rewrite) -> None:
        """The quay (`P3-101`): which published types are cut to a face is a
        subset of those the sea is cut from, and the face has a material."""
        basemap = hong_kong.basemap
        assert basemap.hard_shoreline_types < basemap.shoreline_types
        assert basemap.quay_material is hong_kong.materials["concrete_sooty"]

        def stray(doc: dict[str, Any]) -> None:
            doc["basemap"]["shoreline"]["hard_types"] = ["SWA", "PIER"]

        with pytest.raises(ValueError, match="hard_types names"):
            load_config(rewrite(stray))

    def test_an_undeclared_water_material_is_refused(self, rewrite) -> None:
        def stray(doc: dict[str, Any]) -> None:
            doc["basemap"]["water_material"] = "sea_watter"

        with pytest.raises(ValueError, match="basemap:water_material names material"):
            load_config(rewrite(stray))

    def test_an_undeclared_park_material_is_refused(self, rewrite) -> None:
        def stray(doc: dict[str, Any]) -> None:
            doc["basemap"]["park_material"] = "park_grasss"

        with pytest.raises(ValueError, match="basemap:park_material names material"):
            load_config(rewrite(stray))


class TestFetchMargin:
    def test_the_topography_is_fetched_past_the_map_reach(self, hong_kong) -> None:
        assert hong_kong.tiled_sources["topography"].fetch_margin_m >= hong_kong.basemap.reach_m
        assert hong_kong.tiled_sources["buildings"].fetch_margin_m == 0.0

    def test_the_margin_widens_the_read_bounds_on_every_side(self, hong_kong) -> None:
        read = hong_kong.read_bounds("wan_chai")
        past = hong_kong.bounds_past("wan_chai", 320.0)
        assert past.west < read.west and past.east > read.east
        assert past.south < read.south and past.north > read.north
        assert hong_kong.bounds_past("wan_chai", 0.0) == read

    def test_a_negative_margin_is_refused(self, rewrite) -> None:
        def negative(doc) -> None:
            doc["tiled_sources"]["topography"]["fetch_margin_m"] = -1.0

        with pytest.raises(ValueError, match="fetch_margin_m"):
            load_config(rewrite(negative))
