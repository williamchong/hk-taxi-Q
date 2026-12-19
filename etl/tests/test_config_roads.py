"""City config loading tests: the road blocks.

The network, the floors, deck sampling, the ground profile, the carriageway
survey, the carve and the clearance.

`test_config.py` holds the other blocks and says what these tests are for.
"""

from __future__ import annotations

from typing import Any

import pytest

from pipeline.config import (
    load_config,
)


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
