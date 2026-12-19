"""City config loading tests: the building blocks (style, materials, palette, podiums, landmarks).

`test_config.py` holds the other blocks and says what these tests are for.
"""

from __future__ import annotations

import re
from typing import Any

import pytest
import yaml

from pipeline.config import (
    CONFIG_PATH,
    SurfaceClass,
    load_config,
)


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
