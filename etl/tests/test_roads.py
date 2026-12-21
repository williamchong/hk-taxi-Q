"""Road graph construction (`P1-3`).

The unit tests cover the four source quirks that shaped the stage — endpoints
that agree only once rounded, features that leave the region, geometry densified
to a fraction of a millimetre, and a null sentinel written four different ways.
The integration test then builds a whole graph from a synthetic geodatabase, so
the wiring between them is exercised rather than assumed.
"""

from __future__ import annotations

import itertools
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import pytest

from pipeline.config import (
    BACKWARD,
    BOTH,
    FORWARD,
    DeckSampling,
    GroundProfile,
    SourceLayer,
    StreetClass,
    load_config,
)
from pipeline.gltf import MeshData
from pipeline.roads import (
    ROADGRAPH_SCHEMA,
    Edge,
    _bridge_uncovered,
    _Counts,
    _Deck,
    _deck_heights,
    _edge_document,
    _follow_ground,
    _land_on_street,
    _Landing,
    _levels_at_node,
    _lifted_heights,
    _middle_of,
    _node_heights,
    _ramp_ends,
    _StreetIndex,
    _structure_bounded,
    build_region,
    clean_text,
    clip,
    parse_speed_limit,
    published_lanes_forward,
    resample,
    resample_anchored,
    simplify,
    simplify_mask,
    street_code_text,
)
from pipeline.terrain import HeightField
from tests.helpers import (
    NULL_SENTINELS,
    build_pair_graphs,
    soup,
)


class TestSimplify:
    def test_collinear_vertices_are_dropped(self) -> None:
        line = np.array([(x, 0.0) for x in range(20)], dtype=np.float64)
        np.testing.assert_array_equal(simplify(line, 0.2), np.array([(0.0, 0.0), (19.0, 0.0)]))

    def test_no_vertex_moves_further_than_the_tolerance(self) -> None:
        """Douglas-Peucker's guarantee, and the reason the tolerance can be
        stated in metres in city config rather than tuned by eye."""
        rng = np.random.default_rng(7)
        line = np.column_stack([np.arange(400.0), rng.normal(0.0, 1.5, 400)])
        kept = simplify(line, 0.25)

        assert len(kept) < len(line)
        for point in line:
            starts, ends = kept[:-1], kept[1:]
            spans = ends - starts
            travel = np.clip(((point - starts) * spans).sum(axis=1) / (spans**2).sum(axis=1), 0, 1)
            closest = np.linalg.norm(point - (starts + travel[:, None] * spans), axis=1).min()
            assert closest <= 0.25 + 1e-9

    def test_endpoints_are_never_moved(self) -> None:
        """What makes it safe to simplify before snapping: the coordinates two
        edges meet at are exactly the ones this cannot touch."""
        line = np.array([(0.0, 0.0), (5.0, 0.001), (10.0, 0.0)])
        kept = simplify(line, 1.0)

        np.testing.assert_array_equal(kept[0], line[0])
        np.testing.assert_array_equal(kept[-1], line[-1])

    def test_a_closed_loop_keeps_its_shape(self) -> None:
        """A roundabout drawn as one feature starts and ends at the same point,
        so there is no chord to measure against and the naive implementation
        collapses it to nothing."""
        angles = np.linspace(0.0, 2.0 * np.pi, 33)
        loop = np.column_stack([20.0 * np.cos(angles), 20.0 * np.sin(angles)])

        kept = simplify(loop, 0.5)
        assert len(kept) > 8
        assert np.linalg.norm(kept, axis=1).min() > 15.0

    def test_a_heavily_densified_line_does_not_exhaust_the_stack(self) -> None:
        """One centreline in Wan Chai carries 54,330 vertices over 51.7 m. A
        recursive implementation is a stack overflow on exactly that input."""
        line = np.column_stack([np.linspace(0.0, 50.0, 60_000), np.zeros(60_000)])
        assert len(simplify(line, 0.2)) == 2

    def test_a_zero_tolerance_changes_nothing(self) -> None:
        line = np.array([(0.0, 0.0), (1.0, 0.0), (2.0, 0.0)])
        np.testing.assert_array_equal(simplify(line, 0.0), line)


class TestClip:
    HIGH = (100.0, 100.0)

    def test_a_line_wholly_inside_is_returned_unchanged(self) -> None:
        line = np.array([(10.0, 10.0), (20.0, 30.0)])
        runs = clip(line, self.HIGH, min_length_m=2.0)

        assert len(runs) == 1
        np.testing.assert_array_equal(runs[0], line)

    def test_a_line_leaving_the_region_is_cut_at_the_boundary(self) -> None:
        runs = clip(np.array([(50.0, 50.0), (150.0, 50.0)]), self.HIGH, min_length_m=2.0)

        assert len(runs) == 1
        np.testing.assert_allclose(runs[0], [(50.0, 50.0), (100.0, 50.0)])

    def test_a_line_that_leaves_and_returns_becomes_two_runs(self) -> None:
        """One source feature, two drivable stretches, and no edge joining them
        through ground the player cannot reach."""
        line = np.array([(50.0, 50.0), (150.0, 50.0), (150.0, 20.0), (50.0, 20.0)])
        runs = clip(line, self.HIGH, min_length_m=2.0)

        assert len(runs) == 2
        np.testing.assert_allclose(runs[0][-1], (100.0, 50.0))
        np.testing.assert_allclose(runs[1][0], (100.0, 20.0))

    def test_a_line_wholly_outside_produces_nothing(self) -> None:
        """The geodatabase filters on bounding box, so a long feature can be
        selected without ever entering the region."""
        assert clip(np.array([(200.0, 200.0), (300.0, 300.0)]), self.HIGH, min_length_m=2.0) == []

    def test_a_low_corner_below_the_origin_keeps_a_line_that_crosses_it(self) -> None:
        """`P5-7e`: a west or north neighbour lies at negative coordinates, so
        the box must open below `(0, 0)`; the default is the old clip exactly."""
        line = np.array([(-50.0, 50.0), (50.0, 50.0)])

        (kept,) = clip(line, self.HIGH, low=(-100.0, 0.0), min_length_m=2.0)
        np.testing.assert_array_equal(kept, line)
        (cut,) = clip(line, self.HIGH, min_length_m=2.0)
        np.testing.assert_allclose(cut, [(0.0, 50.0), (50.0, 50.0)])

    def test_a_stub_shorter_than_the_minimum_is_dropped(self) -> None:
        line = np.array([(99.0, 150.0), (99.0, 99.5), (150.0, 99.5)])
        assert clip(line, self.HIGH, min_length_m=2.0) == []

    def test_a_line_along_the_boundary_is_kept(self) -> None:
        """Parallel to an edge is the case Liang-Barsky divides by zero on."""
        line = np.array([(0.0, 10.0), (0.0, 90.0)])
        runs = clip(line, self.HIGH, min_length_m=2.0)

        assert len(runs) == 1
        np.testing.assert_allclose(runs[0], line)


class TestAttributes:
    @pytest.mark.parametrize("value", [*NULL_SENTINELS, None, "", "   "])
    def test_every_spelling_of_the_null_sentinel_reads_as_none(self, value) -> None:
        """The Chinese name field writes it with full-width digits and an
        en-dash. Comparing the raw string catches one of the four."""
        assert clean_text(value, ("-99",)) is None

    def test_a_real_name_survives_normalisation(self) -> None:
        assert clean_text("HENNESSY ROAD", ("-99",)) == "HENNESSY ROAD"
        assert clean_text("軒尼詩道", ("-99",)) == "軒尼詩道"

    def test_a_name_that_merely_contains_the_sentinel_is_kept(self) -> None:
        assert clean_text("ROUTE -99A", ("-99",)) == "ROUTE -99A"

    def test_full_width_brackets_are_not_flattened_to_ascii(self) -> None:
        """NFKC folds the sentinel's full-width digits, and would fold these
        too — but they are correct typography in Chinese, and `P1-5`'s fare
        node names go on a bilingual HUD. So the value is NFC and only the
        sentinel comparison is NFKC."""
        assert clean_text("金鐘港鐵站（1）", ("-99",)) == "金鐘港鐵站（1）"  # noqa: RUF001

    def test_a_name_wrapped_across_lines_becomes_one_line(self) -> None:
        """The taxi datasets wrap long place names; 31 of the territory's 793
        points carry a newline inside the name."""
        assert clean_text("Hennessy Road \noutside  Ying King", ()) == (
            "Hennessy Road outside Ying King"
        )

    @pytest.mark.parametrize(
        ("value", "expected"), [("70 km/h", 70), ("80km/h", 80), ("50", 50), (None, 50), ("", 50)]
    )
    def test_speed_limits_parse_out_of_their_units(self, value, expected) -> None:
        assert parse_speed_limit(value, 50) == expected


class TestLanes:
    def test_the_fastest_matching_rule_wins(self, hong_kong) -> None:
        roads = hong_kong.roads
        assert roads.lanes_for(50) == roads.lanes_default
        assert roads.lanes_for(70) == 3
        assert roads.lanes_for(80) == 3


# --------------------------------------------------------------------------
# End to end
# --------------------------------------------------------------------------


def _graph(tmp_path: Path) -> dict:
    return json.loads((tmp_path / "out" / "middle" / "roadgraph.json").read_text())


class TestJoin:
    """The cut on the graph rather than the rectangle (`P5-7e`, `Q116`).

    What would fail silently: a crossing run owned by both regions or neither,
    a foreign run drawn as if owned, a run's two copies whose ends do not
    coincide, and a turn resolved against the wrong edge once the id sequence
    has a gap in it — every one of those builds, writes and reads back.
    """

    def test_an_owned_run_past_the_reach_stops_the_build_and_names_the_reach(
        self, testville_pair
    ) -> None:
        """`Q312`. LONG is east's by its start and runs 329 m into middle: at the
        150 m the fixture once declared, 179 m of it stood where east had read no
        source, counted on one log line and published as if measured."""
        _, tmp_path = testville_pair
        path = tmp_path / "testville_pair.yaml"
        path.write_text(path.read_text().replace("reach_m: 350.0", "reach_m: 150.0"))
        short = load_config(path)
        with pytest.raises(ValueError, match=r"LONG runs 1\d\d\.\d m past .* to 3\d\d or more"):
            build_pair_graphs(short, tmp_path, regions=("east",))
        # The region that owns no long crossing run builds at the same reach.
        build_pair_graphs(short, tmp_path, regions=("middle",))

    def test_a_crossing_run_is_owned_by_its_travel_start_and_foreign_opposite(
        self, testville_pair
    ) -> None:
        city, tmp_path = testville_pair
        reports, _ = build_pair_graphs(city, tmp_path)
        middle, east = reports["middle"], reports["east"]

        assert {e.source_id for e in middle.edges} == {1, 4, 6, 7}
        assert {(e.source_id, e.foreign) for e in middle.foreign_edges} == {
            (2, "east"),
            (5, "east"),
        }
        # Source order was (900, 300) -> (1100, 100); BACKWARD reversed it, so
        # the run *starts* in east and east owns it. And source 5 is east's
        # by its start alone: three quarters of its length lies in middle.
        assert {e.source_id for e in east.edges} == {2, 3, 5}
        assert {(e.source_id, e.foreign) for e in east.foreign_edges} == {
            (1, "middle"),
            (6, "middle"),
            (7, "middle"),
        }
        # Read within the reach, never touching middle: dropped and counted.
        assert middle.margin_dropped == 1
        assert middle.owned_crossing == 3 and east.owned_crossing == 2

    def test_both_copies_of_a_run_end_at_the_same_place_in_the_city(self, testville_pair) -> None:
        """The whole point of the cut: the seam is a shared node, not two
        nodes 0.6 m apart on two clip lines (`Q116`)."""
        city, tmp_path = testville_pair
        reports, _ = build_pair_graphs(city, tmp_path)
        frames = {r: city.game_transform(r) for r in reports}

        def in_source(region: str, node: int) -> tuple[float, float]:
            x, _, z = reports[region].nodes[node].pos
            easting, northing, _ = frames[region].to_source(x, 0.0, z)
            return easting, northing

        by_identity = {
            region: {(e.source_id, e.run): e for e in (*report.edges, *report.foreign_edges)}
            for region, report in reports.items()
        }
        shared = by_identity["middle"].keys() & by_identity["east"].keys()
        assert {source for source, _ in shared} == {1, 2, 5, 6, 7}
        for key in shared:
            a, b = by_identity["middle"][key], by_identity["east"][key]
            for end in ("from_node", "to_node"):
                np.testing.assert_allclose(
                    in_source("middle", getattr(a, end)),
                    in_source("east", getattr(b, end)),
                    atol=1e-3,
                )
            np.testing.assert_allclose(
                np.asarray(a.polyline)[:, [0, 2]] + [frames["middle"].origin_easting, 0.0],
                np.asarray(b.polyline)[:, [0, 2]] + [frames["east"].origin_easting, 0.0],
                atol=1e-3,
            )

    def test_the_outer_strip_fallback_fires_only_at_the_floored_edge(self, testville_pair) -> None:
        """A run cut at the western outer edge starts on the floored strip,
        which lies in no geodetic box; the crossing runs on the internal line
        never reach the fallback. Whether the strip exists at all depends on
        the fraction the origin was floored by, so that is computed here rather
        than assumed."""
        city, tmp_path = testville_pair
        reports, _ = build_pair_graphs(city, tmp_path)
        strip_m = (
            city.projected_bounds("middle").min_easting
            - city.game_transform("middle").origin_easting
        )

        assert reports["middle"].owner_fallback == (1 if strip_m > 0.0 else 0)
        assert reports["east"].owner_fallback == 0
        assert {e.source_id for e in reports["middle"].edges if e.foreign is None} >= {4}

    def test_a_turn_is_published_by_the_region_owning_its_pivot(self, testville_pair) -> None:
        """Middle resolves the turn — both arms are its edges, one foreign —
        and hands it to east, whose copy names middle's road by its foreign id.
        The resolver indexes edges by id, so this is also the test that fails
        when the id sequence handed to it has a gap in it."""
        city, tmp_path = testville_pair
        reports, docs = build_pair_graphs(city, tmp_path)

        assert reports["middle"].turn_restrictions == []
        assert reports["middle"].turns_foreign_pivot == 1
        assert reports["east"].turns_foreign_pivot == 0
        (turn,) = docs["east"]["turn_restrictions"]
        foreign_ids = {e["id"] for e in docs["east"]["foreign_edges"]}
        owned_ids = {e["id"] for e in docs["east"]["edges"]}
        assert turn["from_edge"] in foreign_ids
        assert turn["to_edge"] in owned_ids
        # The pivot is where middle's road ends and east's begins: one node,
        # two edge ends, so an `endpoint` and a turn all the same.
        by_id = {e["id"]: e for e in (*docs["east"]["edges"], *docs["east"]["foreign_edges"])}
        assert turn["via_node"] == by_id[turn["from_edge"]]["to"] == by_id[turn["to_edge"]]["from"]

    def test_a_restriction_beside_a_foreign_road_is_not_painted_on_the_owned_one(
        self, testville_pair
    ) -> None:
        """The kerbside join is nearest-road. Past the line the nearest road is
        usually the neighbour's, so the foreign copy must be offered as a track
        or the sample lands on the nearest *owned* road 14 m away — a run on a
        kerb nothing was posted on, which renders as a perfectly good yellow
        line. The owner publishes it; here it is dropped."""
        city, tmp_path = testville_pair
        reports, _ = build_pair_graphs(city, tmp_path)
        by_source = {
            region: {e.source_id: e for e in report.edges} for region, report in reports.items()
        }

        assert by_source["middle"][6].kerbside == ()
        assert by_source["middle"][1].kerbside != ()
        assert by_source["east"][5].kerbside != ()

    def test_ids_keep_their_read_ordinal_and_the_lists_do_not_overlap(self, testville_pair) -> None:
        """A foreign run consumes an id and leaves a gap in `edges`, so `e207`
        still names what it named on the day the cut moved (`Q120`'s carve
        list); the alternative, renumbering, shifts every id after the first
        crossing. The document says which list a run is in, never a flag."""
        city, tmp_path = testville_pair
        _, docs = build_pair_graphs(city, tmp_path)
        middle = docs["middle"]

        owned = {e["id"] for e in middle["edges"]}
        foreign = {e["id"] for e in middle["foreign_edges"]}
        assert owned | foreign == set(range(len(owned) + len(foreign)))
        assert owned & foreign == set()
        assert all("foreign" not in e for e in middle["edges"])
        assert all(e["foreign"] == "east" for e in middle["foreign_edges"])
        assert middle["schema_version"] == ROADGRAPH_SCHEMA


class TestPublishedLanesForward:
    """`Q126`: the document's `lanes_forward` is total, and `null` exactly once."""

    @staticmethod
    def _edge(direction: str, lanes: int, lanes_forward: int | None = None) -> Edge:
        return Edge(
            id=1,
            source_id=1,
            from_node=0,
            to_node=1,
            polyline=[(0.0, 0.0, 0.0), (10.0, 0.0, 0.0)],
            on_structure=[False, False],
            structure_bounded=[False, False],
            direction=direction,
            lanes=lanes,
            lanes_forward=lanes_forward,
            width_m=6.4,
            speed_limit_kph=50,
            bus_lane=False,
            tram_tracks=False,
            elevation_level=0,
            road_name={"en": "TEST", "zh": ""},
        )

    def test_a_one_way_edge_owns_every_lane(self) -> None:
        assert published_lanes_forward(self._edge(FORWARD, 3)) == 3

    def test_an_even_two_way_count_nobody_split_is_half_and_half(self) -> None:
        """What every consumer assumed before the field existed, said out loud."""
        assert published_lanes_forward(self._edge(BOTH, 4)) == 2

    def test_an_odd_two_way_count_nobody_split_is_null(self) -> None:
        """🔴 The honest gap: which side the extra lane is on is not known, and
        the shader keeps the middle it always drew rather than a guess."""
        assert published_lanes_forward(self._edge(BOTH, 3)) is None

    def test_a_row_split_is_published_as_stated(self) -> None:
        assert published_lanes_forward(self._edge(BOTH, 3, lanes_forward=2)) == 2
        assert published_lanes_forward(self._edge(BOTH, 4, lanes_forward=3)) == 3

    def test_the_document_carries_it_on_every_edge(self) -> None:
        for edge, expected in (
            (self._edge(FORWARD, 2), 2),
            (self._edge(BOTH, 2), 1),
            (self._edge(BOTH, 3), None),
        ):
            assert _edge_document(edge)["lanes_forward"] == expected


class TestBuildRegion:
    def test_it_writes_a_graph_matching_the_contract(self, testville) -> None:
        city, tmp_path = testville
        report = build_region(
            city, "middle", sources_root=tmp_path / "sources", out_root=tmp_path / "out"
        )
        document = _graph(tmp_path)

        assert document["schema_version"] == ROADGRAPH_SCHEMA
        assert len(document["edges"]) == len(report.edges) == 4
        assert {key for edge in document["edges"] for key in edge} == {
            "id",
            "source_id",
            "run",
            "from",
            "to",
            "polyline",
            "on_structure",
            "structure_bounded",
            "direction",
            "lanes",
            "lanes_source",
            "lanes_forward",
            "width_m",
            "width_source",
            "width_publisher",
            "width_confirmed_by",
            "offset_m",
            "offset_source",
            "deck_rim_m",
            "speed_limit_kph",
            "bus_lane",
            "tram_tracks",
            "elevation_level",
            "road_name",
            "street_class",
            "kerbside",
        }
        # Testville declares no street hierarchy, so nothing is classed.
        assert {edge["street_class"] for edge in document["edges"]} == {None}

    def test_on_structure_is_parallel_to_the_polyline(self, testville) -> None:
        """`surface.py` indexes one against the other to pick a per-station
        width (`Q23`), so a length that drifts is a silently wrong carriageway
        rather than an error. Nothing else in the document has this property,
        which is why it is asserted rather than assumed."""
        city, tmp_path = testville
        build_region(city, "middle", sources_root=tmp_path / "sources", out_root=tmp_path / "out")

        for edge in _graph(tmp_path)["edges"]:
            assert len(edge["on_structure"]) == len(edge["polyline"]), edge["id"]
            assert all(isinstance(flag, bool) for flag in edge["on_structure"])

    def test_shared_endpoints_become_one_node(self, testville) -> None:
        """Three centrelines meet at (300, 100). If they did not collapse onto
        one node, the junction would not exist and nothing could turn there."""
        city, tmp_path = testville
        report = build_region(
            city, "middle", sources_root=tmp_path / "sources", out_root=tmp_path / "out"
        )

        junctions = [node for node in report.nodes if node.kind == "junction"]
        assert len(junctions) == 1
        assert junctions[0].pos[0] == pytest.approx(300.0, abs=0.01)
        assert junctions[0].pos[2] == pytest.approx(100.0, abs=0.01)

    def test_a_flyover_still_joins_the_road_it_ramps_off(self, testville) -> None:
        """The level-1 edge shares its start with two level-0 edges. Keying
        nodes on the level as well as the position would sever it — which is
        what happens to Wan Chai's whole elevated network if you try."""
        city, tmp_path = testville
        report = build_region(
            city, "middle", sources_root=tmp_path / "sources", out_root=tmp_path / "out"
        )

        elevated = next(edge for edge in report.edges if edge.elevation_level == 1)
        ground = [edge for edge in report.edges if edge.elevation_level == 0]
        assert any(elevated.from_node in (edge.from_node, edge.to_node) for edge in ground)
        assert report.connectivity == 1.0

    def test_deck_height_comes_from_the_elevation_level(self, testville) -> None:
        city, tmp_path = testville
        report = build_region(
            city, "middle", sources_root=tmp_path / "sources", out_root=tmp_path / "out"
        )

        heights = {edge.elevation_level: edge.polyline[0][1] for edge in report.edges}
        assert heights[0] == pytest.approx(0.0)
        assert heights[1] == pytest.approx(6.0)

    def test_an_edge_leaving_the_region_is_cut_at_the_boundary(self, testville) -> None:
        city, tmp_path = testville
        report = build_region(
            city, "middle", sources_root=tmp_path / "sources", out_root=tmp_path / "out"
        )

        max_x = max(point[0] for edge in report.edges for point in edge.polyline)
        assert max_x < 1100.0
        assert max_x == pytest.approx(city.projected_bounds("middle").width_m, abs=1.0)

    def test_attributes_are_joined_from_their_own_layers(self, testville) -> None:
        city, tmp_path = testville
        report = build_region(
            city, "middle", sources_root=tmp_path / "sources", out_root=tmp_path / "out"
        )
        flyover = next(edge for edge in report.edges if edge.elevation_level == 1)
        street = next(
            edge
            for edge in report.edges
            if edge.road_name["en"] == "MAIN STREET" and edge.elevation_level == 0
        )

        assert flyover.speed_limit_kph == 70
        assert flyover.lanes == 3
        assert flyover.width_m == pytest.approx(9.6)
        assert flyover.bus_lane is False
        assert street.speed_limit_kph == 50
        assert street.lanes == 2
        assert street.bus_lane is True

    def test_names_are_bilingual_and_sentinels_become_null(self, testville) -> None:
        city, tmp_path = testville
        report = build_region(
            city, "middle", sources_root=tmp_path / "sources", out_root=tmp_path / "out"
        )
        names = [edge.road_name for edge in report.edges]

        assert {"en": "MAIN STREET", "zh": "大街"} in names
        assert {"en": None, "zh": None} in names

    def test_tram_streets_are_flagged_from_the_authored_list(self, testville) -> None:
        city, tmp_path = testville
        report = build_region(
            city, "middle", sources_root=tmp_path / "sources", out_root=tmp_path / "out"
        )

        assert [edge.road_name["en"] for edge in report.edges if edge.tram_tracks] == [
            "TRAM STREET"
        ]

    def test_a_turn_restriction_resolves_to_edges_and_the_node_between_them(
        self, testville
    ) -> None:
        city, tmp_path = testville
        report = build_region(
            city, "middle", sources_root=tmp_path / "sources", out_root=tmp_path / "out"
        )

        assert len(report.turn_restrictions) == 1
        turn = report.turn_restrictions[0]
        first, second = report.edges[turn.from_edge], report.edges[turn.to_edge]
        assert turn.via_node in (first.from_node, first.to_node)
        assert turn.via_node in (second.from_node, second.to_node)
        assert report.turns_unresolved == 0

    def test_a_one_way_direction_survives_into_the_output(self, testville) -> None:
        city, tmp_path = testville
        build_region(city, "middle", sources_root=tmp_path / "sources", out_root=tmp_path / "out")
        document = _graph(tmp_path)

        directions = sorted(edge["direction"] for edge in document["edges"])
        assert directions == ["both", "forward", "forward", "forward"]

    def test_a_backward_centreline_is_normalised_to_forward(self, testville) -> None:
        """🔴 **`BACKWARD` never reaches `roadgraph.json`**, and two instruments
        rely on it without saying so.

        A source that codes direction against its own digitisation is normalised
        away here by reversing the polyline, so the game never has to know the
        difference — `config.py` states it beside the constants and nothing
        pinned it. What rests on it: `carriageway_margin.py` asks "is this edge
        one-way?" as `== FORWARD` in one table and `not two_way` (i.e.
        `!= BOTH`) in another, and `pipeline/carriageway.py` refuses anything
        `!= FORWARD`. Those three agree **only** because a third value cannot
        arrive. Drop the reversal and the two carriageway surveys — whose
        agreement is the whole cross-check on the measured width (`Q95`) —
        silently diverge on the edges it would produce, one licensing widths the
        other refuses.
        """
        city, tmp_path = testville
        ahead = build_region(
            city, "middle", sources_root=tmp_path / "sources", out_root=tmp_path / "out"
        )
        reversed_city = _with_directions(city, {**city.roads.travel_directions, 3: BACKWARD})
        behind = build_region(
            reversed_city, "middle", sources_root=tmp_path / "sources", out_root=tmp_path / "out"
        )

        # The contract this test is named for: the word never appears, whatever
        # the source said. ⚠️ Implied by the multiset check below — `ahead` is
        # pinned to {both, forward x3} by
        # `test_a_one_way_direction_survives_into_the_output` — and kept anyway,
        # because it states the invariant the two carriageway surveys rely on
        # and fails with a message naming it.
        assert {edge.direction for edge in behind.edges} <= {BOTH, FORWARD}
        assert sorted(e.direction for e in behind.edges) == sorted(e.direction for e in ahead.edges)

        # …and it is a *reversal*, not a relabelling — otherwise every one-way
        # street would keep its direction word and run the wrong way.
        #
        # 🔴 **Paired by `source_id`, not pooled into one set.** A membership
        # test over all baseline polylines passes when the right geometries are
        # reversed and attached to the *wrong* edges, because a pooled set cannot
        # say which edge a polyline came from.
        ahead_by_source: dict[int, list[tuple]] = defaultdict(list)
        for edge in ahead.edges:
            ahead_by_source[edge.source_id].append(tuple(edge.polyline))

        checked = 0
        for edge in behind.edges:
            if edge.direction != FORWARD:
                continue
            assert tuple(reversed(edge.polyline)) in ahead_by_source[edge.source_id]
            checked += 1
        # ⚠️ **The guard counts the loop, not the baseline.** An earlier version
        # asserted the *baseline* comprehension was non-empty, which says nothing
        # about whether the loop above ran — it iterates `behind`. Pinning the
        # count against `ahead`'s own one-way total is what makes a vacuous pass
        # impossible.
        assert checked == sum(1 for edge in ahead.edges if edge.direction == FORWARD) > 0

    def test_positions_carry_no_negative_zero(self, testville) -> None:
        """A vertex clipped to the western edge lands on -0.0, which is legal
        JSON and a confusing thing to find in a file whose premise is that the
        region starts at zero."""
        city, tmp_path = testville
        build_region(city, "middle", sources_root=tmp_path / "sources", out_root=tmp_path / "out")

        raw = (tmp_path / "out" / "middle" / "roadgraph.json").read_text()
        assert "-0.0" not in raw

    def test_an_unmapped_travel_direction_is_an_error(self, testville, tmp_path) -> None:
        """A defaulted direction makes a one-way street two-way, which reads as
        plausible output and is a head-on collision in play."""
        city, sources = testville
        broken = {**city.roads.travel_directions}
        broken.pop(3)
        city = _with_directions(city, broken)

        with pytest.raises(KeyError, match="travel direction 3"):
            build_region(city, "middle", sources_root=sources / "sources", out_root=sources / "out")

    def test_a_missing_geodatabase_names_the_fetch_command(self, testville) -> None:
        city, tmp_path = testville
        with pytest.raises(FileNotFoundError, match=r"pipeline\.fetch"):
            build_region(city, "middle", sources_root=tmp_path / "empty", out_root=tmp_path / "out")


def _with_directions(city, directions):
    from dataclasses import replace

    return replace(city, roads=replace(city.roads, travel_directions=directions))


class TestEdgeIdentity:
    def test_edge_ids_are_dense_and_index_their_own_list(self) -> None:
        """`turn_restrictions` addresses edges by id, so the game can index the
        array directly only if the two agree."""
        edges = [
            Edge(
                id=index,
                source_id=index,
                from_node=index,
                to_node=index + 1,
                polyline=[(0.0, 0.0, 0.0), (1.0, 0.0, 0.0)],
                on_structure=[False, False],
                structure_bounded=[False, False],
                direction="both",
                lanes=2,
                width_m=6.4,
                speed_limit_kph=50,
                bus_lane=False,
                tram_tracks=False,
                elevation_level=0,
                road_name={"en": None, "zh": None},
            )
            for index in range(5)
        ]
        assert [edge.id for edge in edges] == list(range(len(edges)))


class TestClipGuards:
    """Cases the fast path used to answer differently from the slow one."""

    HIGH = (100.0, 100.0)

    def test_a_short_line_inside_the_region_is_dropped_like_a_short_stub(self) -> None:
        """The whole-array fast path applies the same minimum length as the
        walk. Two paths through one function must not carry two policies."""
        inside = np.array([(50.0, 50.0), (50.5, 50.0)])
        crossing = np.array([(99.5, 50.0), (150.0, 50.0)])

        assert clip(inside, self.HIGH, min_length_m=2.0) == []
        assert clip(crossing, self.HIGH, min_length_m=2.0) == []

    @pytest.mark.parametrize("points", [np.zeros((0, 2)), np.array([(10.0, 10.0)])])
    def test_geometry_too_short_to_be_a_road_yields_nothing(self, points) -> None:
        """A NULL or single-vertex geometry is legal in a geodatabase. Passed
        through, it reaches `polyline[0]` and `polyline[-1]` on the same vertex
        and builds a zero-length edge — or, when empty, an IndexError with no
        indication of which feature caused it."""
        assert clip(points, self.HIGH, min_length_m=2.0) == []

    def test_a_re_entry_within_one_segment_is_not_merged_by_a_loose_tolerance(self) -> None:
        """The join test is absolute metres. Through `np.allclose` the default
        `rtol=1e-5` widens it to ~15 mm at the far edge of a 1.5 km region, and
        two runs 10 mm apart merge into one segment crossing outside."""
        far = (1500.0, 1500.0)
        line = np.array([(1499.99, 700.0), (1600.0, 700.0), (1600.0, 700.01), (1499.99, 700.01)])
        runs = clip(line, far, min_length_m=0.0)

        assert len(runs) == 2


class TestSpeedLimitParsing:
    @pytest.mark.parametrize("value", ["Route 4, 70 km/h", "-70", "km/h"])
    def test_a_value_that_does_not_start_with_a_number_falls_back(self, value) -> None:
        """Unanchored, `Route 4, 70 km/h` reads as a 4 km/h speed limit."""
        assert parse_speed_limit(value, 50) == 50


class TestResample:
    """Stations added for `P2-7`'s deck sampling, without redrawing the road.

    The property that matters is not the spacing — it is that the line's plan
    shape is untouched. Restating a polyline at evenly spaced stations is the
    obvious implementation and it silently cuts every corner `simplify` just
    decided to keep, which no height measurement would ever reveal.
    """

    def test_every_original_vertex_survives_exactly(self) -> None:
        plan = np.array([[0.0, 0.0], [30.0, 0.0], [30.0, 7.0], [61.5, 7.0]])
        stationed = resample(plan, 10.0)

        for vertex in plan:
            assert any(np.array_equal(vertex, station) for station in stationed), vertex

    def test_no_station_gap_exceeds_the_spacing(self) -> None:
        plan = np.array([[0.0, 0.0], [71.5, 0.0], [71.5, 3.0]])
        steps = np.hypot(*np.diff(resample(plan, 10.0), axis=0).T)

        assert steps.max() <= 10.0 + 1e-9

    def test_a_corner_is_not_cut(self) -> None:
        """A right angle whose sides are shorter than the spacing. Resampling by
        arc length alone would return the two endpoints and a straight line
        between them, moving the road 7 m sideways."""
        plan = np.array([[0.0, 0.0], [7.0, 0.0], [7.0, 7.0]])
        np.testing.assert_array_equal(resample(plan, 10.0), plan)

    def test_a_line_already_dense_enough_is_returned_unchanged(self) -> None:
        plan = np.array([[0.0, 0.0], [4.0, 0.0], [8.0, 0.0]])
        assert resample(plan, 10.0) is plan

    @pytest.mark.parametrize("spacing", [0.0, -1.0])
    def test_a_spacing_that_asks_for_nothing_changes_nothing(self, spacing: float) -> None:
        """Zero would otherwise ask for infinitely many stations. `config.py`
        refuses it, so this is the second line of that defence rather than the
        first — but the caller is a loop over every edge in the region."""
        plan = np.array([[0.0, 0.0], [100.0, 0.0]])
        assert resample(plan, spacing) is plan

    def test_a_repeated_vertex_does_not_divide_by_zero(self) -> None:
        plan = np.array([[0.0, 0.0], [0.0, 0.0], [40.0, 0.0]])
        stationed = resample(plan, 10.0)

        assert np.isfinite(stationed).all()
        assert len(stationed) == 6

    def test_a_line_too_short_to_have_a_segment_is_left_alone(self) -> None:
        plan = np.array([[3.0, 4.0]])
        assert resample(plan, 10.0) is plan

    def test_the_anchors_point_at_the_original_vertices(self) -> None:
        """What `Q24` pins its thinning on. Derived from the same `pieces` the
        stations are, so the two cannot disagree — and asserted against the
        vertices themselves rather than against arithmetic, because a mistake
        here would silently let the thinning drop a source vertex."""
        plan = np.array([[0.0, 0.0], [30.0, 0.0], [30.0, 7.0], [61.5, 7.0]])
        stationed, anchors = resample_anchored(plan, 10.0)

        np.testing.assert_array_equal(stationed[anchors], plan)

    @pytest.mark.parametrize(
        "plan",
        [
            np.array([[0.0, 0.0], [4.0, 0.0], [8.0, 0.0]]),  # already dense enough
            np.array([[3.0, 4.0]]),  # too short to have a segment
        ],
    )
    def test_the_anchors_still_line_up_when_nothing_is_added(self, plan) -> None:
        """Both early returns have to keep the promise, and neither goes near
        the arithmetic that makes it true on the main path."""
        stationed, anchors = resample_anchored(plan, 10.0)
        np.testing.assert_array_equal(stationed[anchors], plan)


class TestSimplifyMask:
    """The selection `simplify` makes, exposed for `Q24` to apply elsewhere.

    It thins a *height profile* and applies the answer to the plan positions
    those heights came from, so it needs which vertices survived rather than the
    survivors themselves.
    """

    @pytest.mark.parametrize("tolerance", [0.0, 0.25, 1.0])
    def test_the_mask_selects_what_simplify_returns(self, tolerance: float) -> None:
        line = np.array([[0.0, 0.0], [5.0, 0.4], [10.0, 0.0], [15.0, 3.0], [20.0, 0.0]])
        np.testing.assert_array_equal(
            line[simplify_mask(line, tolerance)], simplify(line, tolerance)
        )

    def test_a_tolerance_of_zero_keeps_everything(self) -> None:
        line = np.array([[0.0, 0.0], [5.0, 0.4], [10.0, 0.0]])
        assert simplify_mask(line, 0.0).all()


class TestFollowGround:
    """`Q24`: at-grade stations dense enough to follow the ground under them.

    `simplify` keeps 2.0% of the source centreline vertices, so the road runs as
    a straight chord over ground that curves — and since `P3-10` drew and
    collided that ground, the chord is solid geometry standing in legal road.
    """

    PROFILE = GroundProfile(resample_m=10.0, tolerance_m=0.10)

    def _ground(self, heights: list[tuple[float, float]]) -> HeightField:
        """A corridor along +x whose height follows the given `(x, y)` profile."""
        return HeightField.from_meshes(
            [_ramp(x0, x1, y0, y1) for (x0, y0), (x1, y1) in itertools.pairwise(heights)]
        )

    def test_flat_ground_earns_no_new_station(self) -> None:
        """The whole reason thinning is worth its code: most of Wan Chai is
        flat, and densifying it would buy nothing but stations."""
        ground = self._ground([(-10.0, 4.0), (110.0, 4.0)])
        plan = np.array([[0.0, 0.0], [100.0, 0.0]])

        kept, _, _ = _follow_ground(plan, ground, self.PROFILE)
        np.testing.assert_array_equal(kept, plan)

    def test_a_crest_between_two_vertices_earns_stations(self) -> None:
        """The defect itself: the ground rises between the only two places the
        road asked about it, so the chord passes underneath."""
        ground = self._ground([(-10.0, 4.0), (50.0, 7.0), (110.0, 4.0)])
        plan = np.array([[0.0, 0.0], [100.0, 0.0]])

        kept, heights, _ = _follow_ground(plan, ground, self.PROFILE)
        assert len(kept) > len(plan)
        # And it followed the crest rather than merely adding stations along it.
        assert heights.max() > 6.5

    def test_the_original_vertices_always_survive(self) -> None:
        """`simplify` decided these are load-bearing *in plan*, and thinning a
        height profile must not overrule that. Guaranteed by construction —
        they are the endpoints of each thinned span — and asserted because the
        construction is the whole safety argument."""
        ground = self._ground([(-10.0, 4.0), (50.0, 4.02), (110.0, 4.0)])
        plan = np.array([[0.0, 0.0], [40.0, 0.0], [70.0, 0.0], [100.0, 0.0]])

        kept, _, _ = _follow_ground(plan, ground, self.PROFILE)
        for vertex in plan:
            assert any(np.array_equal(vertex, station) for station in kept), vertex

    def test_a_coarser_tolerance_keeps_fewer_stations(self) -> None:
        """A *curved* crest, not a ridge. A ridge is two straight ramps, and
        Douglas-Peucker describes it exactly with its apex at any tolerance
        below the rise — so a ridge fixture would pass this while measuring
        nothing. Real ground curves, which is why the tolerance is a dial."""
        arc = [(x, 4.0 + 3.0 * (1.0 - ((x - 50.0) / 60.0) ** 2)) for x in range(-10, 111, 5)]
        ground = self._ground(arc)
        plan = np.array([[0.0, 0.0], [100.0, 0.0]])

        fine, _, _ = _follow_ground(plan, ground, GroundProfile(resample_m=10.0, tolerance_m=0.02))
        coarse, _, _ = _follow_ground(plan, ground, GroundProfile(resample_m=10.0, tolerance_m=1.0))
        assert len(fine) > len(coarse)

    def test_it_reports_what_the_thinning_was_offered(self) -> None:
        """⚠️ The denominator, and the reason it is returned rather than derived.

        `len(kept) - len(plan)` is what *survived*; the stage's log needs what
        was *offered*, because that is the number `tolerance_m` moves and the
        two are the whole point of the thinning. On a flat street they are 0 and
        several — a report quoting only the first says nothing happened.
        """
        flat = self._ground([(-10.0, 4.0), (110.0, 4.0)])
        plan = np.array([[0.0, 0.0], [100.0, 0.0]])

        kept, _, offered = _follow_ground(plan, flat, self.PROFILE)
        assert offered > 0
        assert len(kept) == len(plan)

    def test_ground_with_no_terrain_under_it_keeps_only_its_ends(self) -> None:
        """A span the terrain does not cover has nothing to follow, and adding
        stations there would invent detail rather than measure it. The heights
        come back as NaN so `_from_terrain` can fill and count them."""
        ground = self._ground([(500.0, 4.0), (600.0, 4.0)])
        plan = np.array([[0.0, 0.0], [100.0, 0.0]])

        kept, heights, _ = _follow_ground(plan, ground, self.PROFILE)
        np.testing.assert_array_equal(kept, plan)
        assert not np.isfinite(heights).any()


class TestNodeHeights:
    """One height per node, chosen rather than inherited from iteration order.

    Before `P2-7` a node took the height of whichever edge the source listed
    first. That was invisible while every edge at a level shared one flat
    offset; it stops being invisible the moment two ends are sampled
    independently, which is exactly what this task made happen.
    """

    def _edge(self, edge_id: int, level: int, nodes: tuple[int, int], y: float) -> Edge:
        return Edge(
            id=edge_id,
            source_id=edge_id,
            from_node=nodes[0],
            to_node=nodes[1],
            polyline=[(0.0, y, 0.0), (10.0, y, 0.0)],
            on_structure=[False, False],
            structure_bounded=[False, False],
            direction="forward",
            lanes=2,
            width_m=6.0,
            speed_limit_kph=50,
            bus_lane=False,
            tram_tracks=False,
            elevation_level=level,
            road_name={"en": None, "zh": None},
        )

    def test_a_flyover_node_takes_the_at_grade_height(self) -> None:
        """`Q13`'s shape: a ramp touching down, level 1 meeting level 0. The
        junction belongs on the street, not six metres above it."""
        edges = [self._edge(0, 1, (0, 1), 10.5), self._edge(1, 0, (1, 2), 4.2)]
        assert _node_heights(3, edges)[1] == pytest.approx(4.2)

    def test_a_tunnel_portal_takes_the_at_grade_height_too(self) -> None:
        """The other direction, which a plain minimum would get wrong: level -1
        is further from grade than level 0, so the portal stays on the street."""
        edges = [self._edge(0, -1, (0, 1), -3.8), self._edge(1, 0, (1, 2), 4.2)]
        assert _node_heights(3, edges)[1] == pytest.approx(4.2)

    def test_the_highest_end_at_the_chosen_level_wins(self) -> None:
        """`HeightField.sample`'s rule, for its reason: where a surface is
        multi-valued at a point the drivable face is the top, and a node below a
        ribbon end is a node inside the road."""
        edges = [self._edge(0, 0, (0, 1), 4.20), self._edge(1, 0, (1, 2), 4.26)]
        assert _node_heights(3, edges)[1] == pytest.approx(4.26)

    def test_the_answer_does_not_depend_on_the_order_the_edges_arrive_in(self) -> None:
        edges = [
            self._edge(0, 1, (0, 1), 10.5),
            self._edge(1, 0, (1, 2), 4.2),
            self._edge(2, 0, (1, 3), 4.1),
        ]
        assert _node_heights(4, edges) == _node_heights(4, list(reversed(edges)))

    def test_a_node_reached_only_off_grade_keeps_its_own_level(self) -> None:
        """Nearest to grade among the levels *present*, not a preference for
        zero — an elevated node with no at-grade edge belongs on the deck."""
        edges = [self._edge(0, 1, (0, 1), 10.5), self._edge(1, 1, (1, 2), 10.6)]
        assert _node_heights(3, edges)[1] == pytest.approx(10.6)


# --------------------------------------------------------------------------
# Deck sampling
# --------------------------------------------------------------------------

THRESHOLDS = DeckSampling(
    resample_m=10.0,
    slab_gap_m=3.0,
    max_below_terrain_m=1.0,
    at_grade_m=0.30,
    touchdown_max_grade_pct=10.0,
    clearance_m=0.0,
    # `Q19`'s lateral probe. The height tests above share this fixture and none
    # of them build a wall, so these values are inert for every one of them —
    # which is the point: a probe that moved a height test would be reaching
    # into the wrong question.
    bound_reach_m=6.5,
    bound_step_m=0.25,
    bound_low_m=0.30,
    bound_high_m=2.50,
)


def _mesh(triangles: list[list[tuple[float, float, float]]]) -> MeshData:
    return soup(triangles, name="fixture")


def _ramp(x0: float, x1: float, y0: float, y1: float) -> MeshData:
    """One upward face spanning `x0`-`x1` across the corridor, climbing `y0`-`y1`."""
    return _mesh(
        [
            [(x0, y0, -20.0), (x1, y1, -20.0), (x0, y0, 20.0)],
            [(x1, y1, -20.0), (x1, y1, 20.0), (x0, y0, 20.0)],
        ]
    )


def _sheet(x0: float, x1: float, y0: float, y1: float) -> list[MeshData]:
    """A slab spanning `x0`-`x1` across the corridor, climbing `y0` to `y1`.

    Returned as two faces, because a real deck is a closed volume and answering
    twice is the whole reason `slab_gap_m` exists — a single-surface fixture
    would pass while testing none of the clustering.
    """
    top = _ramp(x0, x1, y0, y1)
    return [top, top.translated((0.0, -1.5, 0.0))]


def _deck(*meshes: MeshData) -> _Deck:
    return _Deck(
        field=HeightField.from_meshes(list(meshes)), thresholds=THRESHOLDS, level_zero_m=0.0
    )


def _straight(x_end: float, step: float = 10.0) -> np.ndarray:
    stations = np.arange(0.0, x_end + step / 2, step)
    return np.column_stack([stations, np.zeros(len(stations))])


class TestDeckHeights:
    """The off-grade sampler, which carries the task's central decision.

    Callable in isolation only since it stopped writing into a `RoadReport`,
    which is why it had no direct test until it had one.
    """

    def test_the_deck_wins_over_the_level_offset(self) -> None:
        plan = _straight(40.0)
        terrain = np.zeros(len(plan))
        deck = _deck(*_sheet(-5.0, 45.0, 5.0, 5.0))

        y, on_structure = _deck_heights(
            deck, plan, terrain, terrain + 6.0, (False, False), _Counts()
        )
        np.testing.assert_allclose(y, 5.0)
        assert on_structure.all(), "and every station says so, for `Q23`"

    def test_a_hole_in_the_structure_is_bridged_from_either_side(self) -> None:
        """The defect that made the first run look right and measure wrong.
        `INFRASTRUCTURE` stops being modelled where a ramp reaches grade, so at
        9 of `Q13`'s nodes the query returns nothing *at the node*. Dropping
        those stations to the flat offset rebuilds the cliff being removed."""
        plan = _straight(40.0)
        terrain = np.zeros(len(plan))
        # Structure over 0-10 and 30-40; nothing at all across the middle.
        deck = _deck(*_sheet(-1.0, 10.0, 4.0, 4.0), *_sheet(30.0, 41.0, 4.0, 4.0))

        counts = _Counts()
        y, on_structure = _deck_heights(deck, plan, terrain, terrain + 6.0, (False, False), counts)

        assert counts.sampled == 4, "the four covered stations"
        np.testing.assert_allclose(y, 4.0), "and the gap holds the deck, not +6"
        assert on_structure.all(), (
            "a bridged station is on the deck — that is what the bridging claims, "
            "and `Q23` must not narrow it back to bare ground"
        )

    def test_an_edge_the_structure_never_covers_keeps_the_flat_offset(self) -> None:
        """`ISLAND EASTERN CORRIDOR`'s stub — the case the offset is right for,
        and the reason the fallback is not simply deleted."""
        plan = _straight(40.0)
        terrain = np.zeros(len(plan))
        deck = _deck(*_sheet(500.0, 520.0, 4.0, 4.0))

        counts = _Counts()
        y, on_structure = _deck_heights(deck, plan, terrain, terrain + 6.0, (False, False), counts)

        assert counts.sampled == 0
        np.testing.assert_allclose(y, 6.0)
        assert not on_structure.any(), "the flat offset is not a deck"
        assert counts.uncovered, "and it is flagged for `_bridge_uncovered`"

    def test_structure_under_the_terrain_is_refused(self) -> None:
        """A deck cannot sit below the ground under it. `e425` samples 8.2 m
        under; the next lowest in the region is 0.54 m under, so the threshold
        sits in a 7.6 m gap rather than on a guess."""
        plan = _straight(20.0)
        terrain = np.zeros(len(plan))
        deck = _deck(*_sheet(-5.0, 25.0, -8.0, -8.0))

        counts = _Counts()
        y, on_structure = _deck_heights(deck, plan, terrain, terrain + 6.0, (False, False), counts)

        assert counts.gated == len(plan)
        assert counts.sampled == 0
        np.testing.assert_allclose(y, 6.0)
        assert not on_structure.any()

    def test_a_sample_grazing_grade_from_below_is_kept(self) -> None:
        """The other side of that threshold: real ramp ends sample fractionally
        under the terrain, and 0.54 m of that is genuine rather than an error."""
        plan = _straight(20.0)
        terrain = np.zeros(len(plan))
        deck = _deck(*_sheet(-5.0, 25.0, -0.54, -0.54))

        counts = _Counts()
        _deck_heights(deck, plan, terrain, terrain + 6.0, (False, False), counts)
        assert counts.gated == 0


class TestBridgeUncovered:
    """An off-grade edge with no structure under it, between two measured roads.

    `TAI HANG ROAD`'s `e57` in Causeway Bay: labelled level 1, nothing under it,
    and drawn on the +6.0 m offset between a flyover end at 12.0 m and the street
    at 13.3 m, a slab floating 4-6 m above both.
    """

    def _edge(self, edge_id: int, nodes: tuple[int, int], ys: list[float], level: int) -> Edge:
        xs = np.linspace(0.0, 30.0, len(ys)) + 100.0 * edge_id
        return Edge(
            id=edge_id,
            source_id=edge_id,
            from_node=nodes[0],
            to_node=nodes[1],
            polyline=[(float(x), y, 0.0) for x, y in zip(xs, ys, strict=True)],
            on_structure=[False] * len(ys),
            structure_bounded=[False] * len(ys),
            direction="forward",
            lanes=2,
            width_m=6.4,
            speed_limit_kph=50,
            bus_lane=False,
            tram_tracks=False,
            elevation_level=level,
            road_name={"en": None, "zh": None},
        )

    def _deck(self) -> _Deck:
        return _deck(*_sheet(5000.0, 5020.0, 4.0, 4.0))

    def test_a_link_between_two_measured_roads_is_drawn_between_them(self) -> None:
        edges = [
            self._edge(0, (0, 1), [12.0, 12.0], level=1),
            self._edge(1, (1, 2), [17.7, 18.5, 19.3, 19.3], level=1),
            self._edge(2, (2, 3), [13.3, 14.0], level=0),
        ]
        assert list(_bridge_uncovered(edges, {1}, self._deck())) == [1]
        np.testing.assert_allclose(
            [p[1] for p in edges[1].polyline], [12.0, 12.433, 12.867, 13.3], atol=1e-3
        )
        assert [p[0] for p in edges[1].polyline] == pytest.approx([100.0, 110.0, 120.0, 130.0])

    def test_an_edge_open_at_one_end_keeps_the_offset(self) -> None:
        """`ISLAND EASTERN CORRIDOR`'s stub: nothing measured at its far end."""
        edges = [
            self._edge(0, (0, 1), [12.0, 13.0], level=1),
            self._edge(1, (1, 2), [5.5, 5.5], level=0),
        ]
        assert _bridge_uncovered(edges, {0}, self._deck()) == {}
        assert [p[1] for p in edges[0].polyline] == [12.0, 13.0]

    def test_another_uncovered_edge_is_not_a_target(self) -> None:
        """`e57` and `e59` share node 69; each must land on the street there,
        not on the other's offset."""
        edges = [
            self._edge(0, (0, 1), [12.0, 12.0], level=1),
            self._edge(1, (1, 2), [18.0, 19.3], level=1),
            self._edge(2, (3, 2), [17.0, 19.3], level=1),
        ]
        assert _bridge_uncovered(edges, {1, 2}, self._deck()) == {}
        assert [p[1] for p in edges[1].polyline] == [18.0, 19.3]

    def test_a_grade_no_road_climbs_is_refused(self) -> None:
        edges = [
            self._edge(0, (0, 1), [2.0, 2.0], level=0),
            self._edge(1, (1, 2), [8.0, 8.0], level=1),
            self._edge(2, (2, 3), [12.0, 12.0], level=0),
        ]
        assert _bridge_uncovered(edges, {1}, self._deck()) == {}
        assert [p[1] for p in edges[1].polyline] == [8.0, 8.0]


class TestLandOnStreet:
    """`P4-3`: a street end raised to meet a deck that stops above it.

    MARSH ROAD at node 269: `e248`'s deck ends at 4.10 m, `e466`'s street starts
    at 3.44 m. The street rises to the deck and falls at the cap until it meets
    its own profile.
    """

    _edge = TestBridgeUncovered._edge
    _deck = TestBridgeUncovered._deck

    def test_the_street_rises_to_the_deck_and_falls_at_the_cap(self) -> None:
        edges = [
            self._edge(0, (0, 1), [5.0, 4.1], level=1),
            # 30 m, flat at 3.44 from the node to its far end.
            self._edge(1, (1, 2), [3.44, 3.44], level=0),
        ]
        landing = _land_on_street(edges, set(), self._deck())
        assert list(landing.landed) == [1]
        ends, lift_m, _ = landing.landed[1]
        assert (ends, lift_m) == (1, pytest.approx(0.66))
        points = np.asarray(edges[1].polyline)
        # Lifted to the deck at the node, one vertex inserted where a 10% fall
        # meets the street: 0.66 m / 0.10 = 6.6 m along.
        np.testing.assert_allclose(points[:, 1], [4.1, 3.44, 3.44], atol=1e-9)
        np.testing.assert_allclose(points[:, 0], [100.0, 106.6, 130.0], atol=1e-9)
        assert edges[1].on_structure == [False, False, False]
        assert len(edges[1].structure_bounded) == 3

    def test_a_vertex_inside_the_run_is_moved_onto_it(self) -> None:
        edges = [
            self._edge(0, (0, 1), [4.1, 4.1], level=1),
            # Vertices every 10 m, the street climbing 1% away from the node.
            self._edge(1, (1, 2), [3.44, 3.54, 3.64, 3.74], level=0),
        ]
        _land_on_street(edges, set(), self._deck())
        points = np.asarray(edges[1].polyline)
        # The fall closes on a 1% climb at 11%: 0.66 / 0.11 = 6 m, before the
        # first original vertex, which stays where it was.
        np.testing.assert_allclose(points[:, 0], [100.0, 106.0, 110.0, 120.0, 130.0], atol=1e-9)
        np.testing.assert_allclose(points[:, 1], [4.1, 3.5, 3.54, 3.64, 3.74], atol=1e-9)

    def test_both_ends_of_the_far_node_stay_put(self) -> None:
        """Every level-0 end at the node rises, and nothing at their far ends moves."""
        edges = [
            self._edge(0, (0, 1), [4.5, 4.5], level=1),
            self._edge(1, (1, 2), [4.0, 4.0], level=0),
            self._edge(2, (3, 1), [4.0, 4.0], level=0),
        ]
        landing = _land_on_street(edges, set(), self._deck())
        assert sorted(landing.landed) == [1, 2]
        assert edges[1].polyline[0][1] == pytest.approx(4.5)
        assert edges[2].polyline[-1][1] == pytest.approx(4.5)
        assert edges[1].polyline[-1][1] == edges[2].polyline[0][1] == 4.0

    def test_a_run_that_cannot_land_inside_its_edge_is_refused(self) -> None:
        """6 m at 10% needs 60 m; the edge is 30 m, and its far node must not move."""
        edges = [
            self._edge(0, (0, 1), [11.5, 11.5], level=1),
            self._edge(1, (1, 2), [5.5, 5.5], level=0),
        ]
        landing = _land_on_street(edges, set(), self._deck())
        assert landing.landed == {}
        assert landing.unlanded == [1]
        assert [p[1] for p in edges[1].polyline] == [5.5, 5.5]

    def test_a_closed_stub_is_never_a_target(self) -> None:
        """`ISLAND EASTERN CORRIDOR`'s `e425`, 6 m over Victoria Park Road."""
        edges = [
            self._edge(0, (0, 1), [11.5, 11.5], level=1),
            self._edge(1, (1, 2), [5.5, 5.5], level=0),
        ]
        landing = _land_on_street(edges, {0}, self._deck())
        assert landing == _Landing(landed={}, unlanded=[])

    def test_a_deck_below_the_street_is_not_landed_on(self) -> None:
        """`e365` at node 30 sits under its street; `_descend` owns that sign."""
        edges = [
            self._edge(0, (0, 1), [3.0, 3.0], level=1),
            self._edge(1, (1, 2), [3.4, 3.4], level=0),
        ]
        assert _land_on_street(edges, set(), self._deck()) == _Landing(landed={}, unlanded=[])
        assert [p[1] for p in edges[1].polyline] == [3.4, 3.4]


class TestDescend:
    """`Q90`'s half: the deck ramped down to the street it stops short of.

    Every fixture here is a *leading* hole with structure further along, which
    is what `INFRASTRUCTURE` does at a real touchdown — it is the case
    `TestDeckHeights` covers only as an interior gap, where the clamp is not
    reachable.
    """

    def _run(
        self, deck: _Deck, plan: np.ndarray, ends: tuple[bool, bool]
    ) -> tuple[np.ndarray, np.ndarray, _Counts]:
        terrain = np.zeros(len(plan))
        counts = _Counts()
        y, on_structure = _deck_heights(deck, plan, terrain, terrain + 6.0, ends, counts)
        return y, on_structure, counts

    def test_a_hole_at_the_node_ramps_to_grade_instead_of_clamping(self) -> None:
        """The defect the user drove to: 24 m of ribbon held level in the air
        over the street, because `np.interp` clamps outside its range."""
        plan = _straight(40.0)
        deck = _deck(*_sheet(20.0, 45.0, 2.0, 2.0))

        y, on_structure, counts = self._run(deck, plan, (True, False))

        assert counts.ends_descended == 1 and counts.ends_over_grade == 0
        assert y[0] == pytest.approx(0.0), "the node meets the street it lands on"
        assert y[2] == pytest.approx(2.0), "and the deck is untouched from its first sample"
        np.testing.assert_allclose(y[:3], [0.0, 1.0, 2.0], err_msg="linear over the hole")
        assert list(on_structure) == [False, False, True, True, True], (
            "a ramped station is not standing on structure, whatever the deck beside it says"
        )

    def test_a_grade_no_road_climbs_is_refused_and_still_counted(self) -> None:
        """`MARSH ROAD`'s `e248`: 0.66 m to lose over 1.9 m of hole. Left
        standing, because a grade like that says the missing metres were never
        a ramp."""
        plan = _straight(40.0)
        deck = _deck(*_sheet(9.0, 45.0, 8.0, 8.0))

        y, on_structure, counts = self._run(deck, plan, (True, False))

        assert counts.ends_descended == 0 and counts.ends_over_grade == 1
        assert y[0] == pytest.approx(8.0), "the clamp stands where the ramp is refused"
        assert on_structure.all(), "and a clamped station still claims the deck"

    def test_the_distribution_is_recorded_over_refusals_as_well_as_keeps(self) -> None:
        """`Q58`'s trap. Appended below the guard, `touchdown_grade_pct` would
        be confined to the cap by construction and would report a clean sweep
        whatever the data did — so `n` has to exceed what was descended."""
        plan = _straight(40.0)
        deck = _deck(*_sheet(9.0, 45.0, 8.0, 8.0))

        _, _, counts = self._run(deck, plan, (True, False))

        assert len(counts.touchdown_grade_pct) == 1
        assert counts.touchdown_grade_pct[0] > THRESHOLDS.touchdown_max_grade_pct, (
            "the refused grade is in the distribution, not filtered out of it"
        )
        assert len(counts.touchdown_grade_pct) == (
            counts.ends_descended + counts.ends_over_grade
        ), "and the two counters partition it"

    def test_an_end_at_no_mixed_node_is_left_alone(self) -> None:
        """The precondition is topological. A hole at an end that meets no other
        level is a clipped region boundary, and there is no street there to
        descend to."""
        plan = _straight(40.0)
        deck = _deck(*_sheet(20.0, 45.0, 2.0, 2.0))

        y, on_structure, counts = self._run(deck, plan, (False, False))

        assert counts.ends_descended == 0 and not counts.touchdown_grade_pct
        np.testing.assert_allclose(y, 2.0, err_msg="clamped, as before `Q90`")
        assert on_structure.all()

    def test_both_ends_descend_independently(self) -> None:
        plan = _straight(60.0)
        deck = _deck(*_sheet(18.0, 42.0, 1.5, 1.5))

        y, on_structure, counts = self._run(deck, plan, (True, True))

        assert counts.ends_descended == 2
        assert y[0] == pytest.approx(0.0) and y[-1] == pytest.approx(0.0)
        assert y[3] == pytest.approx(1.5), "the deck between them is untouched"
        assert not on_structure[0] and not on_structure[-1] and on_structure[3]

    def test_a_node_with_no_terrain_under_it_is_left_clamped_and_counted(self) -> None:
        """There is no height to descend *to*. ⚠️ It is **counted** rather than
        silent: a refusal outside the distribution is what held the partition
        identity true by never reaching the list, which is the exact failure the
        other two counters are written against."""
        plan = _straight(40.0)
        terrain = np.zeros(len(plan))
        terrain[0] = np.nan
        deck = _deck(*_sheet(20.0, 45.0, 2.0, 2.0))

        counts = _Counts()
        y, on_structure = _deck_heights(
            deck, plan, terrain, np.full(len(plan), 6.0), (True, False), counts
        )

        assert counts.ends_descended == 0 and counts.ends_over_grade == 0
        assert counts.ends_no_target == 1
        assert not counts.touchdown_grade_pct, (
            "an end with no terrain has no grade, and inventing one would poison "
            "the distribution the other two counters are graded on"
        )
        assert y[0] == pytest.approx(2.0) and on_structure.all()

    def test_the_descent_lands_on_the_city_level_zero_rather_than_on_zero(self) -> None:
        """A city that puts level 0 anywhere but zero would otherwise land its
        ramps that far off the street they meet — `_lifted_heights`' own
        reasoning, at the other end of the same ramp."""
        plan = _straight(40.0)
        deck = _Deck(
            field=HeightField.from_meshes(list(_sheet(20.0, 45.0, 2.0, 2.0))),
            thresholds=THRESHOLDS,
            level_zero_m=0.5,
        )

        y, _, counts = self._run(deck, plan, (True, False))

        assert counts.ends_descended == 1
        assert y[0] == pytest.approx(0.5)


class TestLiftedHeights:
    """The level-0 half, which nobody had seen until the nodes were classified."""

    def _lift(self, deck: _Deck, plan: np.ndarray, ends: tuple[bool, bool]) -> tuple:
        terrain = np.zeros(len(plan))
        counts = _Counts()
        y, on_structure = _lifted_heights(deck, plan, terrain, terrain.copy(), ends, counts)
        return y, on_structure, counts

    def test_an_edge_leaving_a_mixed_node_climbs_onto_its_ramp(self) -> None:
        plan = _straight(40.0)
        # A ramp descending 3 m over the first 30 m, then flat at grade.
        deck = _deck(*_sheet(0.0, 30.0, 3.0, 0.0), *_sheet(30.0, 41.0, 0.0, 0.0))

        y, on_structure, counts = self._lift(deck, plan, (True, False))

        assert counts.ends_lifted == 1
        assert y[0] == pytest.approx(3.0)
        assert y[-1] == pytest.approx(0.0)
        assert (np.diff(y) <= 1e-9).all(), "the lift descends to grade and stays there"
        assert on_structure[0] and not on_structure[-1], (
            "`Q23`: the lifted end is on the ramp and the far end is not, "
            "which is the whole reason width cannot be an edge attribute"
        )

    def test_the_walk_stops_where_the_structure_reaches_the_ground(self) -> None:
        """`at_grade_m` is a tolerance, not a boundary — the residual step it
        leaves behind is what bounds the value."""
        plan = _straight(40.0)
        deck = _deck(*_sheet(0.0, 10.0, 2.0, 0.0), *_sheet(10.0, 41.0, 0.0, 0.0))

        y, on_structure, _ = self._lift(deck, plan, (True, False))
        assert y[0] == pytest.approx(2.0)
        np.testing.assert_allclose(y[1:], 0.0)
        assert list(on_structure) == [True] + [False] * (len(y) - 1), (
            "the flag stops exactly where the walk does"
        )

    def test_the_walk_carries_on_past_a_touch_of_the_ground(self) -> None:
        """`Q336`: the ground under a ramp is modelled up to its deck part of the
        way down, and a ribbon dropped to it there lies under the deck beyond."""
        plan = _straight(40.0)
        deck = _deck(
            *_sheet(-1.0, 5.0, 2.0, 2.0),
            *_sheet(5.0, 15.0, 0.1, 0.1),
            *_sheet(15.0, 25.0, 1.0, 1.0),
            *_sheet(25.0, 41.0, 0.0, 0.0),
        )

        y, on_structure, counts = self._lift(deck, plan, (True, False))

        assert counts.ends_lifted == 1 and counts.ends_carried_on == 1
        np.testing.assert_allclose(y, [2.0, 0.1, 1.0, 0.0, 0.0])
        assert list(on_structure) == [True, True, True, False, False]
        assert counts.ends_let_down == 0, "the structure reaches the ground itself"

    def test_a_structure_that_stops_in_the_air_is_let_down_at_the_touchdown_grade(
        self,
    ) -> None:
        """`Q336`: the last metres of a ramp are not modelled, and the ribbon
        stepped off the lip in one station."""
        plan = _straight(40.0)
        deck = _deck(*_sheet(-1.0, 15.0, 3.0, 3.0))

        y, on_structure, counts = self._lift(deck, plan, (True, False))

        assert counts.ends_let_down == 1 and counts.ends_carried_on == 0
        np.testing.assert_allclose(y, [3.0, 3.0, 2.0, 1.0, 0.0])
        assert list(on_structure) == [True, True, False, False, False], (
            "the fall is road with no structure under it, so it is drawn as a street"
        )

    def test_a_slab_under_the_ground_mid_run_is_drawn_as_the_street_it_is(self) -> None:
        plan = _straight(40.0)
        deck = _deck(
            *_sheet(-1.0, 5.0, 2.0, 2.0),
            *_sheet(5.0, 15.0, -0.5, -0.5),
            *_sheet(15.0, 25.0, 1.0, 1.0),
            *_sheet(25.0, 41.0, 0.0, 0.0),
        )

        y, on_structure, _ = self._lift(deck, plan, (True, False))

        np.testing.assert_allclose(y, [2.0, 0.0, 1.0, 0.0, 0.0])
        assert list(on_structure) == [True, False, True, False, False]

    def test_a_fall_that_cannot_land_inside_the_edge_is_refused(self) -> None:
        """Let down anyway it would end in the air at the far node and open
        the step there."""
        plan = _straight(40.0)
        deck = _deck(*_sheet(-1.0, 15.0, 6.0, 6.0))

        y, _, counts = self._lift(deck, plan, (True, False))

        assert counts.ends_let_down == 0 and counts.ends_not_let_down == 1
        np.testing.assert_allclose(y, [6.0, 6.0, 0.0, 0.0, 0.0])

    def test_an_edge_meeting_no_mixed_node_is_left_alone(self) -> None:
        """The rule is topological. Structure overhead is not this edge's ramp,
        and a height threshold was measured and rejected for saying otherwise."""
        plan = _straight(40.0)
        deck = _deck(*_sheet(-1.0, 41.0, 3.0, 3.0))

        y, on_structure, counts = self._lift(deck, plan, (False, False))

        assert counts.ends_lifted == 0
        np.testing.assert_allclose(y, 0.0)
        assert not on_structure.any(), "structure overhead is not structure underfoot"

    def test_an_end_already_at_grade_is_not_counted_as_lifted(self) -> None:
        plan = _straight(40.0)
        deck = _deck(*_sheet(-1.0, 41.0, 0.1, 0.1))

        _, _, counts = self._lift(deck, plan, (True, True))
        assert counts.ends_lifted == 0

    def test_an_edge_mixed_at_both_ends_is_walked_from_both(self) -> None:
        plan = _straight(40.0)
        # High at both ends, at grade across the middle. The joins sit between
        # stations rather than on one: where two slabs meet, their four faces
        # cluster into a single slab and the fixture would test nothing.
        deck = _deck(
            *_sheet(0.0, 5.0, 2.0, 2.0),
            *_sheet(5.0, 35.0, 0.0, 0.0),
            *_sheet(35.0, 41.0, 2.0, 2.0),
        )

        y, on_structure, counts = self._lift(deck, plan, (True, True))

        assert counts.ends_lifted == 2
        assert y[0] == pytest.approx(2.0)
        assert y[-1] == pytest.approx(2.0)
        assert on_structure[0] and on_structure[-1] and not on_structure[len(y) // 2]


def _edge_at_level(level: int, from_node: int, to_node: int) -> Edge:
    return Edge(
        id=0,
        source_id=0,
        from_node=from_node,
        to_node=to_node,
        polyline=[],
        on_structure=[],
        structure_bounded=[],
        direction="forward",
        lanes=2,
        width_m=6.0,
        speed_limit_kph=50,
        bus_lane=False,
        tram_tracks=False,
        elevation_level=level,
        road_name={"en": None, "zh": None},
    )


class TestStructureBounded:
    """`Q19`'s lateral probe: is there a wall beside this station?

    Every case here builds geometry the *height* samplers would answer
    differently about, because the whole reason this flag exists is that
    `on_structure` — height provenance — cannot see a walled ramp sampled off
    the terrain.
    """

    # A straight run down the middle of the corridor at a constant height, which
    # is what an at-grade approach ramp looks like to this query.
    PLAN = np.array([[float(step) * 5.0, 0.0] for step in range(6)])
    Y = np.full(6, 4.0)

    def _wall(self, offset: float, top: float) -> MeshData:
        """A parapet cap: a narrow horizontal face at `offset` across, `top` high.

        Horizontal on purpose. `HeightField.from_meshes` drops near-vertical
        triangles outright, so a fixture built as a wall's *side* would test
        nothing — it would be absent from the index and the probe would
        correctly report no wall for the wrong reason.
        """
        return _mesh(
            [
                [(-10.0, top, offset), (40.0, top, offset), (-10.0, top, offset + 0.4)],
                [(40.0, top, offset), (40.0, top, offset + 0.4), (-10.0, top, offset + 0.4)],
            ]
        )

    def test_a_parapet_beside_the_road_bounds_every_station(self) -> None:
        bounded = _structure_bounded(_deck(self._wall(3.0, 5.5)), self.PLAN, self.Y)
        assert bounded.all()

    def test_a_wall_beyond_the_reach_bounds_nothing(self) -> None:
        """`bound_reach_m` is 6.5, so the far side of the next street is not this
        carriageway's wall."""
        bounded = _structure_bounded(_deck(self._wall(9.0, 5.5)), self.PLAN, self.Y)
        assert not bounded.any()

    def test_a_flyover_overhead_bounds_nothing(self) -> None:
        """🔴 The defect that would render perfectly. `sample_lowest_above`
        returns a slab *top*, so a viaduct crossing above answers with its deck
        several metres up — outside `bound_high_m`. If this ever starts passing
        by accident, every ordinary street under a flyover is drawn narrow."""
        bounded = _structure_bounded(_deck(self._wall(3.0, 11.0)), self.PLAN, self.Y)
        assert not bounded.any()

    def test_structure_at_the_ribbons_own_height_bounds_nothing(self) -> None:
        """🔴 `Q23`'s refusal, held by construction rather than by a rule that
        has to remember it. An abutment a road rests *on* answers at the
        ribbon's own height, and that entry measured this population and
        concluded "a street on an abutment is a street"."""
        bounded = _structure_bounded(_deck(self._wall(3.0, 4.1)), self.PLAN, self.Y)
        assert not bounded.any()

    def test_it_is_reachable_at_zero_and_at_every_station(self) -> None:
        """The mutation check `Q72` requires of any counter. A flag that cannot
        be moved by a reachable configuration certifies nothing — which is how
        a whole region's NO ENTRY signs were passed while every one faced the
        wrong way."""
        empty = _structure_bounded(_deck(self._wall(3.0, 40.0)), self.PLAN, self.Y)
        full = _structure_bounded(_deck(self._wall(3.0, 5.5)), self.PLAN, self.Y)

        assert not empty.any()
        assert full.all()

    def test_a_city_that_samples_no_structure_bounds_nothing(self) -> None:
        """`deck` is None for a city that declares no structure class, and the
        flag then means "nothing known" rather than raising."""
        assert not _structure_bounded(None, self.PLAN, self.Y).any()

    def test_the_centreline_itself_is_never_probed(self) -> None:
        """A station is bounded by what stands *beside* it. Probing offset zero
        would find the road's own deck on every off-grade edge in the region and
        report the entire elevated network as walled."""
        under_the_road = _mesh(
            [
                [(-10.0, 4.6, -0.2), (40.0, 4.6, -0.2), (-10.0, 4.6, 0.2)],
                [(40.0, 4.6, -0.2), (40.0, 4.6, 0.2), (-10.0, 4.6, 0.2)],
            ]
        )
        assert not _structure_bounded(_deck(under_the_road), self.PLAN, self.Y).any()


class TestLevelsAtNode:
    """Which levels meet at a node, and the two different questions asked of it.

    `_lifted_heights` asks whether *another* level is here; `_descend` asks
    whether **level 0** is, because it descends to the street. A single "mixed"
    flag answered both while every mixed node in the region happened to be
    `(-1, 0)` or `(0, 1)`.
    """

    def test_a_node_two_levels_reach_is_found(self) -> None:
        edges = [
            Edge(
                id=0,
                source_id=0,
                from_node=0,
                to_node=1,
                polyline=[],
                on_structure=[],
                structure_bounded=[],
                direction="forward",
                lanes=2,
                width_m=6.0,
                speed_limit_kph=50,
                bus_lane=False,
                tram_tracks=False,
                elevation_level=1,
                road_name={"en": None, "zh": None},
            ),
            Edge(
                id=1,
                source_id=1,
                from_node=1,
                to_node=2,
                polyline=[],
                on_structure=[],
                structure_bounded=[],
                direction="forward",
                lanes=2,
                width_m=6.0,
                speed_limit_kph=50,
                bus_lane=False,
                tram_tracks=False,
                elevation_level=0,
                road_name={"en": None, "zh": None},
            ),
        ]
        levels = _levels_at_node(edges)
        assert {node for node, found in levels.items() if len(found) > 1} == {1}
        assert levels == {0: {1}, 1: {1, 0}, 2: {0}}

    def test_an_off_grade_end_descends_only_where_level_zero_meets_it(self) -> None:
        """The descent target is the street, so a node without one has nothing
        to land on. `elevation_levels` declares a level 2, and a `(1, 2)` node
        would otherwise send a descent to a street that is not there — the case
        a "mixed" flag could not tell apart."""
        levels = {0: {1}, 1: {1, 2}, 2: {2}}
        elevated = _edge_at_level(1, 0, 1)

        assert _ramp_ends(elevated, levels) == (False, False), (
            "level 1 meeting level 2 is mixed, and is still no street to descend to"
        )
        assert _ramp_ends(elevated, {0: {1}, 1: {1, 0}, 2: {0}}) == (False, True)

    def test_a_level_zero_end_lifts_wherever_another_level_meets_it(self) -> None:
        at_grade = _edge_at_level(0, 0, 1)
        assert _ramp_ends(at_grade, {0: {0}, 1: {0, 1}}) == (False, True)
        assert _ramp_ends(at_grade, {0: {0}, 1: {0}}) == (False, False)

    def test_a_tunnel_takes_neither(self) -> None:
        """`Q21`: a portal is a mixed node with no structure under it to find,
        and excluding level -1 is what keeps `_lifted_heights` off it."""
        tunnel = _edge_at_level(-1, 0, 1)
        assert _ramp_ends(tunnel, {0: {-1, 0}, 1: {-1, 0}}) == (False, False)


class TestStreetClass:
    """The published street hierarchy, joined by code and placed by distance."""

    def test_the_two_publishers_spellings_meet_as_one_key(self) -> None:
        assert street_code_text(10181.0) == street_code_text("10181") == "10181"
        assert street_code_text(np.float64(10181.0)) == "10181"
        assert street_code_text(float("nan")) is None
        assert street_code_text(None) is None
        assert street_code_text("  ") is None

    def test_the_middle_is_by_length_not_by_vertex(self) -> None:
        run = np.array([[0.0, 0.0], [10.0, 0.0], [10.0, 30.0]])
        assert np.allclose(_middle_of(run), [10.0, 10.0])
        assert np.allclose(_middle_of(np.array([[0.0, 0.0], [4.0, 0.0]])), [2.0, 0.0])

    @staticmethod
    def _index() -> _StreetIndex:
        spec = StreetClass(
            source="topography",
            member="{tile}/{tile}.gdb",
            layer=SourceLayer(layer="StreetCentreLines", fields={}),
            classes={"MAR": "main", "SER": "minor"},
            max_distance_m=30.0,
        )
        # One code carrying two types, as Canal Road East does: main to the
        # west of x=100, minor to the east.
        return _StreetIndex(
            spec=spec,
            segments={
                "1": (
                    np.array([[0.0, 0.0], [100.0, 0.0]]),
                    np.array([[100.0, 0.0], [200.0, 0.0]]),
                    ["main", "minor"],
                )
            },
        )

    def test_a_code_with_two_types_takes_its_nearest_segment(self) -> None:
        index = self._index()
        assert index.class_of("1", np.array([[10.0, 5.0], [60.0, 5.0]])) == "main"
        assert index.class_of("1", np.array([[150.0, 5.0], [190.0, 5.0]])) == "minor"

    def test_a_segment_out_of_reach_or_another_code_classes_nothing(self) -> None:
        index = self._index()
        assert index.class_of("1", np.array([[10.0, 40.0], [60.0, 40.0]])) is None
        assert index.class_of("2", np.array([[10.0, 5.0], [60.0, 5.0]])) is None
