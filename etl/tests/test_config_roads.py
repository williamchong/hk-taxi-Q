"""City config loading tests: the road blocks.

The network, the floors, deck sampling and the ground profile. The carriageway
survey, the carve and the clearance each have their own `test_config_<block>.py`.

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

    def test_the_steep_descents_are_runs_by_region(self, hong_kong, rewrite) -> None:
        """`Q357`: a run, never an edge id, and nothing for a region not named."""
        deck = hong_kong.roads.deck
        assert deck is not None
        assert deck.steep_descents_for("central") == {(3359, 0)}
        assert deck.steep_descents_for("wan_chai") == frozenset()

        def drop(doc: dict[str, Any]) -> None:
            doc["roads"]["deck"].pop("steep_descents")

        absent = load_config(rewrite(drop)).roads.deck
        assert absent is not None and absent.steep_descents == {}

    @pytest.mark.parametrize(
        "value",
        [{}, [[3359, 0]], {"central": []}, {"central": [3359]}, {"central": [[3359, True]]}],
    )
    def test_a_malformed_steep_descent_is_rejected(self, rewrite, value: Any) -> None:
        def write(doc: dict[str, Any]) -> None:
            doc["roads"]["deck"]["steep_descents"] = value

        with pytest.raises(ValueError, match="steep_descents"):
            load_config(rewrite(write))

    def test_a_steep_descent_under_an_undeclared_region_is_rejected(self, rewrite) -> None:
        """The stage refuses an idle entry only in the region it builds, so a
        misspelt name is caught here or nowhere."""

        def write(doc: dict[str, Any]) -> None:
            doc["roads"]["deck"]["steep_descents"] = {"centrl": [[3359, 0]]}

        with pytest.raises(ValueError, match="'centrl', which is not a declared region"):
            load_config(rewrite(write))

    def test_a_steep_descent_named_twice_is_rejected(self, rewrite) -> None:
        def write(doc: dict[str, Any]) -> None:
            doc["roads"]["deck"]["steep_descents"] = {"central": [[3359, 0], [3359, 0]]}

        with pytest.raises(ValueError, match="names a run twice"):
            load_config(rewrite(write))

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


class TestApproach:
    """`Q359`'s config: how a tunnel's open approach is found in the ground."""

    def test_it_loads(self, hong_kong) -> None:
        spec = hong_kong.roads.approach
        assert spec is not None
        # The fence's row stands `inset_m` past the cut, and must stand before
        # the headwall.
        assert spec.barrier_room_m > hong_kong.fence.inset_m
        assert spec.min_open_m > 0.0 < spec.roof_rise_m

    def test_a_city_that_omits_it_leaves_every_bore_whole(self, rewrite) -> None:
        def drop(doc: dict[str, Any]) -> None:
            del doc["roads"]["approach"]

        assert load_config(rewrite(drop)).roads.approach is None

    def test_a_key_the_block_does_not_use_is_rejected(self, rewrite) -> None:
        def spare(doc: dict[str, Any]) -> None:
            doc["roads"]["approach"]["portal_m"] = 1.0

        with pytest.raises(ValueError, match="approach does not use portal_m"):
            load_config(rewrite(spare))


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


class TestPlayersAlone:
    """`Q376`, `Q379`: the streets published `closed` by hand."""

    def test_each_is_a_ramp_a_carve_opened(self, hong_kong) -> None:
        carved = {key for keys in hong_kong.carve.edges.values() for key in keys}
        assert hong_kong.roads.players_alone == {(1414, 0), (15733, 0)}
        assert hong_kong.roads.players_alone <= carved

    def test_a_city_that_omits_it_closes_none(self, rewrite) -> None:
        def drop(doc: dict[str, Any]) -> None:
            del doc["roads"]["players_alone"]

        assert load_config(rewrite(drop)).roads.players_alone == frozenset()
