"""The region merge (`P5-7g`), a pair and then a fold of three (`Q311`).

What would fail silently: a seam node kept twice, so a route across the join
does not exist; a foreign copy merged beside the owner's, so a road is drawn
and routed twice; a turn whose foreign arm resolves to nothing; and the
second region's geometry landing in the wrong frame by a whole origin. Folding
a third region in: its road reaching into the second landing on a new node,
because the second's copy of it was dropped when the first pair merged.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from pipeline.join import JOIN_NAME, join_regions, merge
from pipeline.roads import ROADGRAPH_NAME
from tests.helpers import build_pair_graphs


def _pair(city, tmp_path: Path) -> tuple[dict, dict, np.ndarray]:
    _, docs = build_pair_graphs(city, tmp_path)
    own, other = city.game_transform("middle"), city.game_transform("east")
    delta = np.asarray(
        own.to_game(other.origin_easting, other.origin_northing, other.origin_elevation)
    )
    return docs["middle"], docs["east"], delta


class TestMerge:
    def test_every_run_appears_once_and_the_seam_nodes_are_shared(self, testville_pair) -> None:
        city, tmp_path = testville_pair
        a, b, delta = _pair(city, tmp_path)
        graph, _, report = merge(a, b, delta, regions=("middle", "east"))

        identities = [(e["source_id"], e["run"]) for e in graph["edges"]]
        assert len(identities) == len(set(identities)) == len(a["edges"]) + len(b["edges"])
        assert graph["foreign_edges"] == []
        assert report.foreign_matched == len(a["foreign_edges"]) + len(b["foreign_edges"])
        assert report.foreign_unmatched == 0
        # Every foreign copy names two seam nodes; a node shared by two copies
        # counts once, which is why this is `<=` and not `==`.
        assert 0 < report.nodes_unified <= 2 * report.foreign_matched
        assert report.nodes == len(a["nodes"]) + len(b["nodes"]) - report.nodes_unified
        ids = {n["id"] for n in graph["nodes"]}
        assert ids == set(range(report.nodes))
        assert all(e["from"] in ids and e["to"] in ids for e in graph["edges"])

    def test_the_second_region_is_moved_into_the_first_frame(self, testville_pair) -> None:
        """MAIN (middle's) ends where BACK (east's) begins; after the merge the
        two say so with one node and the same coordinates."""
        city, tmp_path = testville_pair
        a, b, delta = _pair(city, tmp_path)
        graph, _, _ = merge(a, b, delta, regions=("middle", "east"))
        by_source = {e["source_id"]: e for e in graph["edges"]}
        nodes = {n["id"]: np.asarray(n["pos"]) for n in graph["nodes"]}

        main, back = by_source[1], by_source[2]
        assert main["to"] == back["from"]
        np.testing.assert_allclose(main["polyline"][-1], back["polyline"][0], atol=1e-3)
        # BACK's copy in middle was at the same place, so nothing moved by an origin.
        copy = next(e for e in a["foreign_edges"] if e["source_id"] == 2)
        np.testing.assert_allclose(back["polyline"], copy["polyline"], atol=1e-3)
        assert nodes[main["to"]][0] == pytest.approx(main["polyline"][-1][0], abs=1e-3)

    def test_a_turn_across_the_seam_names_the_owner_copies(self, testville_pair) -> None:
        city, tmp_path = testville_pair
        a, b, delta = _pair(city, tmp_path)
        graph, _, report = merge(a, b, delta, regions=("middle", "east"))
        by_source = {e["source_id"]: e for e in graph["edges"]}

        assert report.turns == len(a["turn_restrictions"]) + len(b["turn_restrictions"]) == 1
        assert report.turns_dropped == 0
        (turn,) = graph["turn_restrictions"]
        assert turn["from_edge"] == by_source[1]["id"]
        assert turn["to_edge"] == by_source[2]["id"]
        assert turn["via_node"] == by_source[1]["to"]

    def test_a_run_owned_by_both_is_refused(self, testville_pair) -> None:
        city, tmp_path = testville_pair
        a, b, delta = _pair(city, tmp_path)
        b["edges"].append({**a["edges"][0], "id": 99})
        with pytest.raises(ValueError, match="owned by both"):
            merge(a, b, delta, regions=("middle", "east"))

    def test_without_the_foreign_lists_nothing_unifies_and_the_seam_is_two_nodes(
        self, testville_pair
    ) -> None:
        """The mutation: the identities are what name the seam. Strip them and
        the merge is two graphs side by side — every node kept, no node shared."""
        city, tmp_path = testville_pair
        a, b, delta = _pair(city, tmp_path)
        a["foreign_edges"], b["foreign_edges"] = [], []
        _, _, report = merge(a, b, delta, regions=("middle", "east"))

        assert report.nodes_unified == 0
        assert report.nodes == len(a["nodes"]) + len(b["nodes"])
        assert report.foreign_matched == 0

    def test_clearance_rows_follow_the_renumbered_ids(self, testville_pair) -> None:
        city, tmp_path = testville_pair
        a, b, delta = _pair(city, tmp_path)
        clearance = tuple(
            {
                "schema_version": 1,
                "region_id": r,
                "clearance": [{"edge": e["id"], "clear_width_m": [5.0]} for e in doc["edges"]],
            }
            for r, doc in (("middle", a), ("east", b))
        )
        graph, merged, report = merge(a, b, delta, regions=("middle", "east"), clearance=clearance)

        assert merged is not None
        assert {row["edge"] for row in merged["clearance"]} == {e["id"] for e in graph["edges"]}
        assert report.clearance_rows == len(graph["edges"])


def _node(id_: int, x: float) -> dict:
    return {"id": id_, "pos": [x, 0.0, 0.0], "kind": "endpoint"}


def _edge(id_: int, source: int, ends: tuple[int, int], xs: tuple[float, float], **more) -> dict:
    return {
        "id": id_,
        "source_id": source,
        "run": 0,
        "from": ends[0],
        "to": ends[1],
        "polyline": [[xs[0], 0.0, 0.0], [xs[1], 0.0, 0.0]],
        **more,
    }


def _graph(region: str, nodes: list, edges: list, foreign: list, turns: list) -> dict:
    return {
        "schema_version": 1,
        "city_id": "testville",
        "region_id": region,
        "nodes": nodes,
        "edges": edges,
        "foreign_edges": foreign,
        "turn_restrictions": turns,
    }


def _row_of_three() -> tuple[dict, dict, dict]:
    """`west`, `mid` and `far` in a row, each 1,000 m wide in its own frame.

    Road 1 is west's and ends 100 m into mid; road 2 is mid's, from there to
    100 m short of far; road 3 is FAR's and runs back across the line to meet
    road 2's end. So mid holds a copy of each neighbour's road, and a turn from
    its own road 2 into far's road 3."""
    west = _graph(
        "west", [_node(0, 900.0), _node(1, 1100.0)], [_edge(0, 1, (0, 1), (900.0, 1100.0))], [], []
    )
    mid = _graph(
        "mid",
        [_node(0, -100.0), _node(1, 100.0), _node(2, 900.0), _node(3, 1100.0)],
        [_edge(1, 2, (1, 2), (100.0, 900.0))],
        [
            _edge(0, 1, (0, 1), (-100.0, 100.0), foreign="west"),
            _edge(2, 3, (3, 2), (1100.0, 900.0), foreign="far"),
        ],
        [{"from_edge": 1, "via_node": 2, "to_edge": 2}],
    )
    far = _graph(
        "far", [_node(0, 100.0), _node(1, -100.0)], [_edge(0, 3, (0, 1), (100.0, -100.0))], [], []
    )
    return west, mid, far


class TestAThirdRegion:
    def _fold(self, west: dict, mid: dict, far: dict):
        pair, _, first = merge(west, mid, np.array([1000.0, 0.0, 0.0]), regions=("west", "mid"))
        graph, _, second = merge(
            pair, far, np.array([2000.0, 0.0, 0.0]), regions=("west", "mid", "far")
        )
        return pair, first, graph, second

    def test_a_copy_whose_owner_is_not_in_the_merge_is_carried(self) -> None:
        pair, first, _, _ = self._fold(*_row_of_three())
        assert first.foreign_matched == 1 and first.foreign_unmatched == 0
        assert first.foreign_kept == 1
        (copy,) = pair["foreign_edges"]
        assert copy["foreign"] == "far" and copy["source_id"] == 3
        # In merged ids and the frame's metres, beside no owned id.
        assert copy["id"] not in {e["id"] for e in pair["edges"]}
        assert copy["polyline"] == [[2100.0, 0.0, 0.0], [1900.0, 0.0, 0.0]]
        assert copy["to"] == next(e for e in pair["edges"] if e["source_id"] == 2)["to"]
        # The turn into it survives the first fold, naming the carried copy.
        assert pair["turn_restrictions"][0]["to_edge"] == copy["id"]
        assert first.turns_dropped == 0

    def test_the_third_region_lands_on_the_nodes_the_copy_stood_on(self) -> None:
        _, _, graph, report = self._fold(*_row_of_three())
        by_source = {e["source_id"]: e for e in graph["edges"]}
        assert graph["foreign_edges"] == [] and report.foreign_kept == 0
        assert report.foreign_matched == 1 and report.foreign_unmatched == 0
        # Four places, four nodes: the seam at 1,900 m is one node, not two.
        assert report.nodes == 4
        assert by_source[2]["to"] == by_source[3]["to"]
        assert graph["turn_restrictions"] == [
            {
                "from_edge": by_source[2]["id"],
                "via_node": by_source[2]["to"],
                "to_edge": by_source[3]["id"],
            }
        ]

    def test_dropped_instead_the_seam_is_two_nodes(self) -> None:
        """The mutation, and the merge as it was while it took a pair: without
        mid's copy of far's road nothing names the node far's road ends on."""
        west, mid, far = _row_of_three()
        mid["foreign_edges"] = [c for c in mid["foreign_edges"] if c["foreign"] != "far"]
        _, _, graph, report = self._fold(west, mid, far)
        by_source = {e["source_id"]: e for e in graph["edges"]}
        assert report.nodes == 6
        assert by_source[2]["to"] != by_source[3]["to"]

    def test_one_outside_run_copied_by_both_is_carried_once(self) -> None:
        """A road of a region not in the merge that reaches into both: the two
        copies end on the owner's same nodes, so they name a seam."""
        west, mid, _ = _row_of_three()
        west["nodes"] += [_node(2, 950.0), _node(3, 1050.0)]
        west["foreign_edges"] = [_edge(1, 9, (2, 3), (950.0, 1050.0), foreign="south")]
        mid["nodes"] += [_node(4, -50.0), _node(5, 50.0)]
        mid["foreign_edges"].append(_edge(3, 9, (4, 5), (-50.0, 50.0), foreign="south"))
        pair, _, report = merge(west, mid, np.array([1000.0, 0.0, 0.0]), regions=("west", "mid"))
        assert report.foreign_kept == 2
        assert sorted(c["source_id"] for c in pair["foreign_edges"]) == [3, 9]
        assert report.nodes == len(west["nodes"]) + len(mid["nodes"]) - 4


class TestJoinRegions:
    def test_it_writes_the_pair_under_its_own_directory(self, testville_pair) -> None:
        city, tmp_path = testville_pair
        _pair(city, tmp_path)
        report = join_regions(city, ["middle", "east"], out_root=tmp_path / "out")

        out = tmp_path / "out" / "middle+east"
        graph = json.loads((out / ROADGRAPH_NAME).read_text())
        assert graph["region_id"] == "middle+east" and graph["frame"] == "middle"
        assert len(graph["edges"]) == report.edges
        assert (
            json.loads((out / JOIN_NAME).read_text())["foreign_matched"] == report.foreign_matched
        )

    def test_two_regions_that_share_no_edge_are_refused(self, testville_pair) -> None:
        city, tmp_path = testville_pair
        with pytest.raises(SystemExit, match="share no whole edge"):
            join_regions(city, ["middle", "middle"], out_root=tmp_path / "out")
