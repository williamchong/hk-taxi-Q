"""City config loading tests: the carriageway survey.

`test_config.py` holds the other blocks and says what these tests are for.
"""

from __future__ import annotations

from typing import Any

import pytest

from pipeline.config import load_config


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
