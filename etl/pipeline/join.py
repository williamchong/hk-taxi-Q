"""Merge neighbouring regions' road graphs into one (`P5-7g`, `Q116`).

Each region publishes the runs it owns under `edges` and the neighbour's runs
that reach into it under `foreign_edges` (`P5-7e`), so a pair of built regions
carries every crossing road twice — once measured, once as a placeholder. The
merge keeps the owner's copy, drops the foreign one where its owner is in the
merge (it is carried otherwise, see below), and uses the pair to name
the nodes the two graphs share: a foreign copy's `from` and `to` are the very
nodes the owner's copy ends at, so the seam nodes are identified by
`(source_id, run)` and never by a distance tolerance.

The merged graph is in the FIRST region's frame — the second region's
positions are shifted by the difference of the two `city_offset`s, which is
exact in float because both origins are whole metres (`Q7`) — and its edge
ids are the first region's own followed by the second's renumbered, so a
consumer that already reads one region reads the pair unchanged.

🔴 **This is the reference `P5-9`'s GDScript merge is tested against, and what
`tools/reachability.py --graph-dir` runs across the pair.** It measures nothing
itself; the counters it publishes are about the identities — a foreign copy
whose run the owner does not publish, or a run both regions claim — because
those are the two ways two builds can disagree about one road, and neither is
visible from inside either build.

**More than two regions are folded in one at a time** (`Q311`): the merged
graph is `a` for the next region. So a foreign copy whose owner is not yet in
the merge is KEPT under `foreign_edges`, in merged ids and the frame's
coordinates, and is matched when its owner arrives. Dropped — as it was while
the merge was a pair's — the owner's run later lands on a second node where the
copy's end already stood, and no route crosses that seam.
"""

from __future__ import annotations

import argparse
import json
import logging
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from pipeline.clearance import CLEARANCE_NAME
from pipeline.config import Config, load_config
from pipeline.documents import round_position, write_document
from pipeline.roads import ENDPOINT, JUNCTION, ROADGRAPH_NAME, ROADGRAPH_SCHEMA, read_graph

log = logging.getLogger(__name__)

JOIN_NAME = "join.json"

Identity = tuple[int, int]


@dataclass
class JoinReport:
    """What the merge did, and the two ways two builds can disagree."""

    frame: str
    regions: tuple[str, ...]
    owned_a: int
    owned_b: int
    # Foreign copies whose run the other region publishes as its own — every
    # one is a seam node named by identity — and those it does not, which is
    # the two builds numbering a feature's runs differently (`join_seam.py`
    # reads the same counter off the shipped pair).
    foreign_matched: int = 0
    foreign_unmatched: int = 0
    # Foreign copies whose owner is none of `regions`, carried in the merged
    # graph for a later fold. 0 for a pair with no third neighbour.
    foreign_kept: int = 0
    nodes: int = 0
    nodes_unified: int = 0
    edges: int = 0
    turns: int = 0
    # A turn naming an arm the merged graph has no edge for: a foreign copy
    # left unmatched, or a turn on a run only one build read.
    turns_dropped: int = 0
    clearance_rows: int = 0


def identity(edge: dict[str, Any]) -> Identity:
    return (int(edge["source_id"]), int(edge["run"]))


def merge(
    a: dict[str, Any],
    b: dict[str, Any],
    delta: np.ndarray,
    *,
    regions: tuple[str, ...],
    clearance: tuple[dict[str, Any], dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], dict[str, Any] | None, JoinReport]:
    """`a` and `b` as one graph in `a`'s frame; `delta` moves `b` into it.

    `regions` is every region of `a` — one, or the members of an earlier merge —
    and then `b`."""
    a_owned = {identity(edge): edge for edge in a["edges"]}
    b_owned = {identity(edge): edge for edge in b["edges"]}

    def split(copies: list[dict[str, Any]]) -> tuple[dict[Identity, Any], dict[Identity, Any]]:
        """Foreign copies by identity: those a region of this merge owns, and
        those owned outside it, which are carried rather than matched."""
        inside: dict[Identity, Any] = {}
        outside: dict[Identity, Any] = {}
        for copy in copies:
            (inside if copy.get("foreign") in regions else outside)[identity(copy)] = copy
        return inside, outside

    a_foreign, a_outside = split(a.get("foreign_edges", []))
    b_foreign, b_outside = split(b.get("foreign_edges", []))
    # A run both regions claim is the ownership rule disagreeing with itself,
    # and is refused rather than counted, because a merge cannot pick.
    both = a_owned.keys() & b_owned.keys()
    if both:
        raise ValueError(
            f"{len(both)} runs are owned by both {'+'.join(regions[:-1])} and {regions[-1]}: "
            f"{sorted(both)[:5]}"
        )
    report = JoinReport(
        frame=regions[0], regions=regions, owned_a=len(a_owned), owned_b=len(b_owned)
    )

    # Which merged node each node of `b` is: seeded here with the seam nodes,
    # wherever a run's two copies say so, and completed below with a new id
    # for every other node of `b` — so by the edge loop it is a total map.
    node_of_b: dict[int, int] = {}

    def unify(b_node: int, a_node: int) -> None:
        if node_of_b.setdefault(b_node, a_node) != a_node:
            raise ValueError(
                f"node {b_node} of {regions[-1]} is named as two nodes of "
                f"{'+'.join(regions[:-1])}: "
                f"{node_of_b[b_node]} and {a_node}"
            )

    # Edge ids `a`'s foreign copies carry, to the merged id of the owner's copy —
    # and the same the other way — so a turn naming a foreign arm resolves.
    alias_a: dict[int, int] = {}
    alias_b: dict[int, int] = {}
    # `a`'s carried copies keep their ids beside its owned edges', and `b`'s
    # take new ones after its owned edges' — so a pair, which carries none, is
    # numbered exactly as it was.
    edge_of_a = {int(edge["id"]): int(edge["id"]) for edge in (*a["edges"], *a_outside.values())}
    edge_of_b: dict[int, int] = {}
    next_id = max(edge_of_a, default=-1) + 1
    for edge in b["edges"]:
        edge_of_b[int(edge["id"])] = next_id
        next_id += 1
    carried_b: list[dict[str, Any]] = []
    for key, copy in b_outside.items():
        twin = a_outside.get(key)
        if twin is None:
            edge_of_b[int(copy["id"])] = next_id
            next_id += 1
            carried_b.append(copy)
        else:
            # One outside run reaching into both: its two copies end on the
            # owner's same two nodes, so they name a seam as a matched pair does.
            edge_of_b[int(copy["id"])] = int(twin["id"])

    for key, copy in a_foreign.items():
        owner = b_owned.get(key)
        if owner is None:
            report.foreign_unmatched += 1
            continue
        report.foreign_matched += 1
        unify(int(owner["from"]), int(copy["from"]))
        unify(int(owner["to"]), int(copy["to"]))
        alias_a[int(copy["id"])] = edge_of_b[int(owner["id"])]
    for key, copy in b_foreign.items():
        owner = a_owned.get(key)
        if owner is None:
            report.foreign_unmatched += 1
            continue
        report.foreign_matched += 1
        unify(int(copy["from"]), int(owner["from"]))
        unify(int(copy["to"]), int(owner["to"]))
        alias_b[int(copy["id"])] = int(owner["id"])
    for key, copy in b_outside.items():
        twin = a_outside.get(key)
        if twin is not None:
            unify(int(copy["from"]), int(twin["from"]))
            unify(int(copy["to"]), int(twin["to"]))
    report.nodes_unified = len(node_of_b)

    nodes = [dict(node) for node in a["nodes"]]
    for node in b["nodes"]:
        b_id = int(node["id"])
        if b_id in node_of_b:
            continue
        node_of_b[b_id] = len(nodes)
        nodes.append(
            {
                "id": len(nodes),
                "pos": round_position(np.asarray(node["pos"], dtype=float) + delta),
                "kind": node["kind"],
            }
        )

    def moved(edge: dict[str, Any]) -> dict[str, Any]:
        return {
            **edge,
            "id": edge_of_b[int(edge["id"])],
            "from": node_of_b[int(edge["from"])],
            "to": node_of_b[int(edge["to"])],
            "polyline": [
                round_position(np.asarray(point, dtype=float) + delta) for point in edge["polyline"]
            ],
        }

    edges = [dict(edge) for edge in a["edges"]] + [moved(edge) for edge in b["edges"]]
    carried = [dict(copy) for copy in a_outside.values()] + [moved(copy) for copy in carried_b]
    report.foreign_kept = len(carried)
    _rekind(nodes, [*edges, *carried])

    turns = _remap_turns(a["turn_restrictions"], edge_of_a, alias_a, {}, report)
    turns += _remap_turns(b["turn_restrictions"], edge_of_b, alias_b, node_of_b, report)

    graph = {
        "schema_version": ROADGRAPH_SCHEMA,
        "city_id": a["city_id"],
        "region_id": "+".join(regions),
        "frame": regions[0],
        "nodes": nodes,
        "edges": edges,
        "foreign_edges": carried,
        "turn_restrictions": turns,
    }
    report.nodes, report.edges, report.turns = len(nodes), len(edges), len(turns)

    merged_clearance = None
    if clearance is not None:
        rows = list(clearance[0]["clearance"])
        owned_b = {int(edge["id"]) for edge in b["edges"]}
        for row in clearance[1]["clearance"]:
            if int(row["edge"]) in owned_b:
                rows.append({**row, "edge": edge_of_b[int(row["edge"])]})
        merged_clearance = {**clearance[0], "region_id": graph["region_id"], "clearance": rows}
        report.clearance_rows = len(rows)
    return graph, merged_clearance, report


def _remap_turns(
    turns: list[dict[str, Any]],
    renumbered: dict[int, int],
    alias: dict[int, int],
    node_of: dict[int, int],
    report: JoinReport,
) -> list[dict[str, int]]:
    """One region's turns in merged ids: an owned arm through `renumbered`, a
    foreign arm through `alias`, the pivot through `node_of` (empty for the
    region whose nodes are the merged nodes). An arm in neither map is a foreign
    copy the other region never published as its own, and the turn is dropped
    and counted rather than published against nothing."""
    kept: list[dict[str, int]] = []
    for turn in turns:
        arms = [
            renumbered.get(int(turn[k]), alias.get(int(turn[k]))) for k in ("from_edge", "to_edge")
        ]
        if None in arms:
            report.turns_dropped += 1
            continue
        via = int(turn["via_node"])
        kept.append({"from_edge": arms[0], "via_node": node_of.get(via, via), "to_edge": arms[1]})
    return kept


def _rekind(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> None:
    """`junction` at three or more edge ends, `endpoint` otherwise — `roads.py`'s
    rule, re-applied because a seam node has arms from both regions now. Over
    the carried copies too, as `roads.py` counts a region's own foreign runs."""
    degree = [0] * len(nodes)
    for edge in edges:
        degree[int(edge["from"])] += 1
        degree[int(edge["to"])] += 1
    for node in nodes:
        node["kind"] = JUNCTION if degree[int(node["id"])] >= 3 else ENDPOINT


# The counters that are per fold, summed so a disagreement in an early fold is
# not hidden by a clean last one. The rest describe the graph so far.
_SUMMED = ("foreign_matched", "foreign_unmatched", "nodes_unified", "turns_dropped")


def join_regions(city: Config, regions: Sequence[str], out_root: Path | None = None) -> JoinReport:
    """Merge built regions, folding each into the first's frame in the order
    given, and write the result under `<out>/<a>+<b>[+<c>...]/`."""
    if len(regions) < 2:
        raise SystemExit("a join takes two regions or more")
    # Before anything is read: a wrong list is a wrong command, not a missing build.
    for index, region in enumerate(regions[1:], start=1):
        members = regions[:index]
        if region in members or not set(city.neighbours(region).values()) & set(members):
            raise SystemExit(
                f"{region} and {' + '.join(members)} share no whole edge in their declared bounds"
            )

    def read(region: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
        out_dir = city.out_dir(region, out_root)
        graph = read_graph(out_dir / ROADGRAPH_NAME, city.id, region)
        clearance_path = out_dir / CLEARANCE_NAME
        clearance = (
            json.loads(clearance_path.read_text(encoding="utf-8"))
            if clearance_path.exists()
            else None
        )
        return graph, clearance

    frame = regions[0]
    graph, clearance = read(frame)
    report: JoinReport | None = None
    for index, region in enumerate(regions[1:], start=1):
        members = tuple(regions[:index])
        other, other_clearance = read(region)
        # The region's origin in the frame, through the one translation the
        # codebase keeps (`GameTransform.to_game`), so the sign on z cannot be
        # restated.
        delta = np.asarray(city.frame_offset(region, frame=frame), dtype=float)
        pair = (
            (clearance, other_clearance)
            if clearance is not None and other_clearance is not None
            else None
        )
        graph, clearance, step = merge(
            graph, other, delta, regions=(*members, region), clearance=pair
        )
        if report is not None:
            for key in _SUMMED:
                setattr(step, key, getattr(step, key) + getattr(report, key))
        report = step
    assert report is not None

    out_dir = city.out_dir(graph["region_id"], out_root)
    write_document(out_dir / ROADGRAPH_NAME, graph)
    if clearance is not None:
        write_document(out_dir / CLEARANCE_NAME, clearance)
    write_document(out_dir / JOIN_NAME, {"schema_version": 1, **asdict(report)})
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--region-a", required=True)
    parser.add_argument("--region-b", required=True)
    parser.add_argument(
        "--then",
        action="append",
        default=[],
        metavar="REGION",
        help="a further region to fold in, repeatable; each must neighbour one before it",
    )
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    regions = [args.region_a, args.region_b, *args.then]
    report = join_regions(load_config(), regions, args.out)
    log.info(
        "%s in %s's frame: %d + %d owned edges → %d edges over %d nodes (%d unified), "
        "%d turns (%d dropped); foreign copies %d matched, %d unmatched, %d kept for a region "
        "not in the merge; %d clearance rows",
        " + ".join(report.regions),
        report.frame,
        report.owned_a,
        report.owned_b,
        report.edges,
        report.nodes,
        report.nodes_unified,
        report.turns,
        report.turns_dropped,
        report.foreign_matched,
        report.foreign_unmatched,
        report.foreign_kept,
        report.clearance_rows,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
