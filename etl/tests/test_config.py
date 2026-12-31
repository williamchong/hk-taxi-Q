"""City config loading tests.

These also serve as the check that `config/hong_kong/` stays consistent with
docs/DATA_SOURCES.md — a config that parses but describes the wrong place is
the expensive failure here, not a syntax error.
"""

from __future__ import annotations

from typing import Any

import pytest
import yaml

from pipeline.config import (
    CONFIG_PATH,
    SIDES,
    SUPPORTED_SCHEMA,
    _paged_source,
    load_config,
    read_document,
)


def test_hong_kong_loads(hong_kong) -> None:
    assert hong_kong.id == "hong_kong"
    assert hong_kong.projected_crs == "EPSG:2326"
    assert hong_kong.geodetic_crs == "EPSG:4326"
    assert hong_kong.sources


def test_wan_chai_region_matches_the_documented_corridor(hong_kong) -> None:
    bounds = hong_kong.projected_bounds("wan_chai")
    assert bounds.width_m == pytest.approx(1650.0, abs=50.0)
    assert bounds.height_m == pytest.approx(1440.0, abs=50.0)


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
    assert 0.0 < z < 2000.0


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
        hong_kong.region("kennedy_town")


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


class TestRegionJoin:
    """`Q116`'s neighbour rule and the widened read frames (`P5-7c`).

    The silent failure this block exists to catch is a read that widens on a
    side with no neighbour, or fails to widen on the side with one: both build,
    both publish, and only a far half measured against nothing shows it.
    """

    def test_neighbours_are_derived_from_shared_whole_edges(self, hong_kong) -> None:
        assert hong_kong.neighbours("wan_chai") == {"west": "central", "east": "causeway_bay"}
        assert hong_kong.neighbours("causeway_bay") == {"west": "wan_chai"}
        assert hong_kong.neighbours("central") == {"east": "wan_chai"}
        assert hong_kong.neighbours("mong_kok") == {}

    def test_the_reach_widens_only_the_shared_side(self, hong_kong) -> None:
        reach = hong_kong.join.reach_m
        assert hong_kong.read_reach("central") == {
            "west": 0.0,
            "east": reach,
            "south": 0.0,
            "north": 0.0,
        }
        assert hong_kong.read_reach("wan_chai") == {
            "west": reach,
            "east": reach,
            "south": 0.0,
            "north": 0.0,
        }
        assert hong_kong.read_reach("mong_kok") == dict.fromkeys(SIDES, 0.0)

        own, box = hong_kong.projected_bounds("central"), hong_kong.read_box("central")
        assert box.max_easting == pytest.approx(own.max_easting + reach)
        assert (box.min_easting, box.min_northing, box.max_northing) == (
            own.min_easting,
            own.min_northing,
            own.max_northing,
        )

        low, high = hong_kong.read_extent("causeway_bay")
        assert low == (-reach, 0.0)
        assert high == hong_kong.region_high("causeway_bay")

        lonlat = hong_kong.read_bounds("central")
        region = hong_kong.region("central").bounds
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
        (ce_low_in_wc, _) = hong_kong.rect_of("central", frame="wan_chai")
        (_, cb_high_in_wc) = hong_kong.rect_of("causeway_bay", frame="wan_chai")

        assert low == (ce_low_in_wc[0], 0.0)
        assert low[0] < 0.0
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
        assert city.neighbours("wan_chai") == {"west": "central", "east": "causeway_bay"}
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
                "south": 22.289,
                "north": 22.291,
            }

        city = load_config(rewrite(corner))
        assert city.neighbours("wan_chai") == {"west": "central"}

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
                "north": 22.289,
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


def test_a_directory_is_read_as_one_document(tmp_path) -> None:
    (tmp_path / "a.yaml").write_text("lamps: {height_m: 8}\n# a comment\n")
    (tmp_path / "b.yaml").write_text("trees: {}\nfence: 1\n")
    assert read_document(tmp_path) == {"lamps": {"height_m": 8}, "trees": {}, "fence": 1}


def test_a_block_two_files_declare_is_refused(tmp_path) -> None:
    """The later file winning would make the second copy silent (hard rule 3)."""
    (tmp_path / "a.yaml").write_text("lamps: {height_m: 8}\n")
    (tmp_path / "b.yaml").write_text("lamps: {height_m: 9}\n")
    with pytest.raises(ValueError, match=r"b\.yaml declares `lamps`, which .*a\.yaml already does"):
        read_document(tmp_path)


def test_a_file_that_is_not_a_mapping_is_refused(tmp_path) -> None:
    (tmp_path / "a.yaml").write_text("- lamps\n")
    for path in (tmp_path, tmp_path / "a.yaml"):
        with pytest.raises(ValueError, match=r"a\.yaml is not a YAML mapping"):
            read_document(path)


def test_the_city_keeps_one_block_a_file_but_the_two_that_gather() -> None:
    """A file is opened for its block, so a block is found by its file's name.

    `city.yaml` and `sources.yaml` gather the blocks too small to open alone.
    """
    gathered = {"city", "sources"}
    for part in sorted(CONFIG_PATH.glob("*.yaml")):
        keys = list(read_document(part))
        assert part.stem in gathered or keys == [part.stem], f"{part.name} declares {keys}"


def test_both_yaml_loaders_read_the_city_alike() -> None:
    """`read_document` takes libyaml's loader for its speed; a value the two
    loaders read differently would change with the machine the build ran on."""
    c_loader = getattr(yaml, "CSafeLoader", None)
    if c_loader is None:
        pytest.skip("this PyYAML carries no libyaml loader")
    for part in sorted(CONFIG_PATH.glob("*.yaml")):
        text = part.read_text(encoding="utf-8")
        slow = yaml.load(text, Loader=yaml.SafeLoader)
        fast = yaml.load(text, Loader=c_loader)
        assert repr(fast) == repr(slow), part.name
