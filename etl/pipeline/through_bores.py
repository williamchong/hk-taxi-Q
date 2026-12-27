"""Which roads below ground are open at both ends (`Q351`).

A level -1 edge is a bore. Most stop at the region's edge or run on into a
tunnel this bundle holds one mouth of, and stay shut (`Q21`). One whose two
nodes are each met by a level-0 edge has both its openings in the region: the
street leads down into it and up out of it, so it is drawn as a tunnel a car
can drive through.

The rule is the graph's alone, so every stage asks it the same way: `roads`
of its edges before the document exists, and the stages after it of the
document.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

# How far past each mouth a bore is taken to reach, in metres: `press` stands
# the tube's roof that far over the ramp where the mouth has no junction cap
# to stand it over, and `surface` draws no area kerb within it. The road's
# outline is thinned and closed before the ground is cut along it, and R's
# boundary crosses the lanes at a portal, so both sit a little off the bore's
# first station.
MOUTH_REACH_M = 1.0


def through(spans: Sequence[tuple[int, int, int]]) -> list[int]:
    """The index of each `(level, from node, to node)` span below ground whose
    two nodes are each an end of a level-0 span."""
    at_grade = {node for level, start, end in spans if level == 0 for node in (start, end)}
    return [
        index
        for index, (level, start, end) in enumerate(spans)
        if level < 0 and start in at_grade and end in at_grade
    ]


def _span(edge: Mapping[str, Any]) -> tuple[int, int, int]:
    return (int(edge["elevation_level"]), int(edge["from"]), int(edge["to"]))


def ids(graph: Mapping[str, Any]) -> set[int]:
    """The ids of the region's own through bores, as `roadgraph.json`
    publishes them. A neighbour's road at a mouth counts as the street; a
    neighbour's bore is the neighbour's to draw. A hand-built graph whose
    edges carry no nodes has no bore to open."""
    owned: list[Mapping[str, Any]] = list(graph["edges"])
    if not all("from" in edge and "to" in edge for edge in owned):
        return set()
    every = [*owned, *graph.get("foreign_edges", [])]
    return {int(owned[i]["id"]) for i in through([_span(edge) for edge in every]) if i < len(owned)}
