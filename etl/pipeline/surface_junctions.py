"""Edge ends at a node: trims, stubs and clusters, then caps and corridors.

Moved verbatim out of `surface.py` (`Q319`), which still offers what others import from it.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from typing import NamedTuple

import numpy as np

from pipeline.config import RoadSurface
from pipeline.polyline import MIN_SEGMENT_M as _MIN_SEGMENT_M
from pipeline.polyline import mitres
from pipeline.surface_codec import _BEND_TURN_DEG, _INSERTED, _THROUGH_TURN_DEG, _WIDTH
from pipeline.surface_mesh import hull
from pipeline.surface_model import _Arm, _Edge, _End
from pipeline.surface_report import SurfaceReport


def _ends_by_node_and_level(
    published: list[dict], edges: list[_Edge]
) -> dict[tuple[int, int], list[_End]]:
    """Edge ends grouped by the node *and the level* they arrive on.

    The level is part of the key, which is the opposite of how `P1-3` keys
    nodes and is right for the opposite reason. A node exists so a flyover and
    the ramp under it stay one network; a junction cap is a piece of tarmac, and
    there is no tarmac between a street and the tunnel roof 8 m below it.
    """
    groups: dict[tuple[int, int], list[_End]] = defaultdict(list)
    for index, edge in enumerate(published):
        geometry = edges[index]
        if len(geometry.points) < 2:
            continue
        foreign = "foreign" in edge
        for node, at_start in ((edge["from"], True), (edge["to"], False)):
            groups[(node, geometry.level)].append(
                _End(edge=index, at_start=at_start, foreign=foreign)
            )
    return groups


def _landing_groups(ends: dict[tuple[int, int], list[_End]]) -> set[tuple[int, int]]:
    """The off-grade groups whose node a street also reaches (`P4-3`).

    Per-level capping is right where levels are separated, and since `P4-3`
    every *open* deck meeting a street meets it at the street's height:
    `roads._land_on_street` raises the street to the deck. There the deck is
    landing, and a cap of its own is the defect. At node 175, FLEMING ROAD,
    `e118` and `e208` were trimmed 3-4 m short for a level-1 cap that sat
    under their mouths, so a wheel stepped 0.27 m off each ribbon end onto the
    street below; at node 385 the level-1 cap of `e502` and `e574` reached down
    to 5.2 m beside a 7.7 m node, a 0.87 m step and a hole. Left long, as a lone
    arm already is, the decks run to the node and meet the street's junction.

    Level 1 and above only. A tunnel portal still steps 8 m, and its per-level
    split is the rule this module's docstring argues for. A closed stub
    (`clearance.stubs`) is still drawn, and lands nowhere useful either way.
    """
    return {(node, level) for node, level in ends if level > 0 and (node, 0) in ends}


def _assign_trims(
    ends: dict[tuple[int, int], list[_End]],
    edges: list[_Edge],
    style: RoadSurface,
    report: SurfaceReport,
) -> None:
    """Hold each ribbon back from the nodes where it meets another at its level.

    An end alone at its node and level is left long: there is nothing to join
    to, and trimming would leave the carriageway stopping short of the map edge
    or of the ramp it dead-ends against.

    ⚠️ The radius is the widest *end* at the node, not the widest edge. Those
    stopped being the same thing at `Q23`, and the end is the right one: the cap
    has to reach the mouth of each arm, and an arm's mouth is as wide as that
    arm is *there*. Taking the widest anywhere along a touchdown edge would trim
    every arm at that node back by the at-grade width of a road that arrives
    narrow.
    """
    for group in ends.values():
        if len(group) < 2:
            continue
        radius = style.junction_trim_factor * max(
            edges[end.edge].end_half_width_m(end.at_start) for end in group
        )
        for end in group:
            edge = edges[end.edge]
            ceiling = edge.length_m * style.junction_trim_max_fraction
            # The flare is this END's own, read off its territory (`Q129`): a
            # ribbon starts where its carriageway has settled, and the radius is
            # what is left for an edge with no territory to read.
            if end.at_start:
                reach = max(radius, edge.flare_start_m)
                edge.trim_start_m = min(reach, ceiling)
                edge.clamped_start = ceiling < reach
            else:
                reach = max(radius, edge.flare_end_m)
                edge.trim_end_m = min(reach, ceiling)
                edge.clamped_end = ceiling < reach
            clamped = ceiling < reach
            if end.foreign:
                continue
            report.trimmed_ends += 1
            if clamped:
                report.clamped_trims += 1


def _stub_clusters(
    ends: dict[tuple[int, int], list[_End]],
    edges: list[_Edge],
    report: SurfaceReport,
    *,
    owned: Callable[[int], bool],
) -> list[list[tuple[int, int]]]:
    """The `(node, level)` groups that one junction cap should close together.

    `P3-31`. Union-find over the stubs: each joins the two groups at its ends,
    and a component of two or more groups is a cluster. Same level only, which
    `_ends_by_node_and_level`'s key already enforces — a stub is one edge on one
    level, so it can only ever join two groups of that level. Groups no stub
    touches are returned as singletons, so the caller has one list to cap.

    🔴 **A stub joins two nodes THIS region owns, or it joins nothing.** The
    neighbour's build never sees an owned stub — it reads the run as a foreign
    mouth at most (`P5-7f`) — so it caps the far node on its own, per node,
    exactly as before `P3-31`. If this build clustered across the seam the two
    would either both draw that node's junction or neither would, depending on
    which node the cluster was named by; refusing the stub leaves the seam
    drawn as it was, one cap per node and no hole. A foreign stub is refused
    for the same reason from the other side. Every node of a cluster is
    therefore owned, and `build_region`'s ownership test on its lowest node is
    the same test every singleton gets.

    Sorted by lowest key, and each cluster sorted, so the caps are emitted in
    an order that does not depend on dictionary history.
    """
    keys_of_edge: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for key, group in ends.items():
        for end in group:
            if not end.foreign and edges[end.edge].is_stub and owned(key[0]):
                keys_of_edge[end.edge].append(key)
    # A stub with one end at an owned node and the other across the line has
    # gathered one key: it joins nothing, and it is not a stub of this region.
    keys_of_edge = {edge: keys for edge, keys in keys_of_edge.items() if len(keys) == 2}

    parent: dict[tuple[int, int], tuple[int, int]] = {}

    def find(key: tuple[int, int]) -> tuple[int, int]:
        while parent.setdefault(key, key) != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    for keys in keys_of_edge.values():
        # Both ends are in a group of two or more — a trim is only assigned
        # there — so a stub always has exactly two keys, one per end.
        first, second = keys
        parent[find(first)] = find(second)
    report.stub_edges += len(keys_of_edge)

    members: dict[tuple[int, int], list[tuple[int, int]]] = defaultdict(list)
    for key in ends:
        members[find(key)].append(key)
    clusters = sorted(sorted(keys) for keys in members.values())
    for keys in clusters:
        if len(keys) >= 2:
            report.clusters += 1
            report.cluster_nodes += len(keys)
    return clusters


def _through_corners(group: list[_End], edges: list[_Edge]) -> list[list[np.ndarray]]:
    """Mitred corners for every movement that runs *through* a node.

    The hull of the arm mouths alone is a chord across the turn, so at a bend it
    cuts the outside of the corner off and the road pinches to `cos(half the
    turn)` of its width — in the one place a car is already committed to it. The
    region's worst is BULLOCK LANE into CROSS LANE, where two 10.2 m arms meet
    at 62 degrees and leave a 7.1 m waist.

    Feeding the mitre apexes into the same hull repairs that without a second
    kind of cap. The hull can only grow, and where the two arms are collinear
    the apex lands on the boundary it already had — so a crossroads, where the
    through movements are straight, comes out byte for byte unchanged.

    Which movements qualify is the whole question, and it is not a tuning value:
    filling the corner between two arms of a real junction would pave the
    pavement, which is exactly what `hull` was chosen to avoid.

    One `(4, 3)` array per mitred movement, so the caller can both count them
    and `vstack` them without knowing how many points each carries.
    """
    arms: list[_Arm] = []
    for end in group:
        points = edges[end.edge].points
        # ⚠️ **The plan columns only, not the whole row.** `points` carries the
        # half-width, the inserted flag and the two deck rims besides x/y/z, and
        # the rims are `inf` wherever no deck was measured — so a row-wise
        # difference is `inf - inf` and lands a NaN in a variable this function
        # only ever wanted two components of.
        near, far = (1, 0) if end.at_start else (-1, -2)
        plan = points[near, [0, 2]] - points[far, [0, 2]]
        length = float(np.hypot(*plan))
        if length <= _MIN_SEGMENT_M:
            continue
        # Away from the node, whichever end of the polyline arrives on it.
        away = plan / length * (1.0 if end.at_start else -1.0)
        half_width_m = edges[end.edge].end_half_width_m(end.at_start)
        arms.append(_Arm(away, half_width_m, points[0 if end.at_start else -1, :3]))
    if len(arms) < 2:
        return []

    node = np.mean([arm.node for arm in arms], axis=0)
    limit = _BEND_TURN_DEG if len(arms) == 2 else _THROUGH_TURN_DEG
    movements: list[np.ndarray] = []
    for index, first in enumerate(arms):
        for second in arms[index + 1 :]:
            # A car arrives against `first.away` and leaves along `second.away`,
            # so the two arms read as one street exactly when they point apart.
            turn = np.degrees(np.arccos(np.clip(-float(first.away @ second.away), -1.0, 1.0)))
            if turn > limit:
                continue
            # The joint is an interior vertex of a polyline that happens to span
            # two edges, so `mitres` computes it rather than this function
            # holding a second opinion about where a mitre goes — and, more to
            # the point, a second copy of `polyline._MITRE_LIMIT`.
            apex = mitres(np.array([node + _out(first.away), node, node + _out(second.away)]))[1]
            # Both half-widths, because two arms of a movement may differ in
            # width and the mouth of each has to be reached.
            movements.append(
                np.array(
                    [
                        [node[0] + side[0], node[1], node[2] + side[1]]
                        for half in (first.half_width_m, second.half_width_m)
                        for side in (apex * half, -apex * half)
                    ]
                )
            )
    return movements


class _Section(NamedTuple):
    """An arm's cross-section beyond its splay: where the road runs straight."""

    centre: np.ndarray  # x/y/z
    axis: np.ndarray  # unit plan direction, away from the junction
    half_width_m: float


def _far_section(end: _End, edges: list[_Edge], span_m: float) -> _Section | None:
    """One arm's cross-section at its first published vertex, if that vertex
    is within `span_m` of the node; None for a straight two-vertex arm.

    Road Network v2 attaches both carriageways of a dual carriageway to one
    node at each crossing, so each centreline turns 15-50 degrees into the
    node over its last vertex — 88 of the region's 228 bending cluster arms,
    at p50 10 m. The ribbon follows the turn and so do its kerbs, which is what
    drew Hennessy Road at Fleming Road as a bow-tie: two straight roads that
    meet the junction on the skew. The cross-section at the first vertex, with
    the axis of the segment *beyond* it, is where the arm is the road again.

    ⚠️ **`span_m` is derived, never authored**: the caller passes the
    distance between the two nodes plus both half-widths, so a first vertex
    further out than the cluster is wide is not a splay and the arm has no far
    section. Published vertices only — `_add_kerb_stations` inserts stations
    that are not turns.
    """
    edge = edges[end.edge]
    points = edge.points[edge.points[:, _INSERTED] == 0.0]
    if len(points) < 3:
        return None
    if not end.at_start:
        points = points[::-1]
    first = points[1, [0, 2]] - points[0, [0, 2]]
    if float(np.hypot(*first)) > span_m:
        return None
    beyond = points[2, [0, 2]] - points[1, [0, 2]]
    length = float(np.hypot(*beyond))
    if length <= _MIN_SEGMENT_M:
        return None
    return _Section(points[1, :3].copy(), beyond / length, float(points[1, _WIDTH]))


def _through_corridors(
    groups: list[list[_End]], edges: list[_Edge], report: SurfaceReport
) -> list[np.ndarray]:
    """The straight corridors across a cluster, one convex quad each (`P3-31`).

    Two arms at different nodes whose far axes point at each other within
    `_THROUGH_TURN_DEG`, and whose far sections overlap laterally, are one
    street crossing the junction: the quad between their two sections is
    carriageway however the centrelines splayed to reach their nodes. A quad
    per pair, **unioned with the cluster cap and never hulled into it** — a
    hull of cap and corridor would sweep the pavement corner between the
    corridor's far end and the next arm's mouth, which is exactly what
    `hull` was chosen to avoid.

    The lateral test is the two half-widths: the far axes must run over each
    other's section, which is what makes a carriageway and its opposed twin
    both qualify (they overlap) and two parallel side streets 14 m apart not.
    Both sections must lie on the junction side of each other, or two arms
    leaving the cluster the same way would corridor across everything between.
    """
    arms = [(group, end) for group in groups for end in group if not edges[end.edge].is_stub]
    nodes = {
        id(group): np.mean(
            [edges[end.edge].points[0 if end.at_start else -1, [0, 2]] for end in group], axis=0
        )
        for group in groups
    }
    quads: list[np.ndarray] = []
    limit = np.cos(np.radians(_THROUGH_TURN_DEG))
    for index, (group_a, end_a) in enumerate(arms):
        for group_b, end_b in arms[index + 1 :]:
            if group_a is group_b:
                continue
            node_a, node_b = nodes[id(group_a)], nodes[id(group_b)]
            half_a = edges[end_a.edge].end_half_width_m(end_a.at_start)
            half_b = edges[end_b.edge].end_half_width_m(end_b.at_start)
            span = float(np.hypot(*(node_a - node_b))) + half_a + half_b
            first = _far_section(end_a, edges, span)
            second = _far_section(end_b, edges, span)
            if first is None or second is None:
                continue
            # Through: arriving along `first.axis` reversed, leaving along
            # `second.axis`; both sections on the junction side of the other.
            if float(-first.axis @ second.axis) < limit:
                continue
            between = second.centre[[0, 2]] - first.centre[[0, 2]]
            if float(between @ first.axis) > 0.0 or float(-between @ second.axis) > 0.0:
                continue
            reach = first.half_width_m + second.half_width_m
            across_a = abs(float(between[0] * first.axis[1] - between[1] * first.axis[0]))
            across_b = abs(float(between[0] * second.axis[1] - between[1] * second.axis[0]))
            if across_a > reach or across_b > reach:
                continue
            corners = []
            for section in (first, second):
                side = np.array([-section.axis[1], 0.0, section.axis[0]]) * section.half_width_m
                corners.append(section.centre + side)
                corners.append(section.centre - side)
            quad = hull(np.vstack(corners))
            if len(quad) >= 3:
                quads.append(quad)
    report.corridors += len(quads)
    return quads


def _out(plan: np.ndarray) -> np.ndarray:
    """A plan direction as an x/y/z step, flat, for handing to a 3D routine."""
    return np.array([plan[0], 0.0, plan[1]])


def _cap_ring(
    groups: list[list[_End]], edges: list[_Edge], report: SurfaceReport
) -> np.ndarray | None:
    """The junction polygon closing one node — or one cluster of nodes — at one level.

    Built from the two carriageway corners each ribbon presents to the node, so
    the cap meets every arm along that arm's full width — plus, since the
    junction pinch was reported from the driver's seat, the mitre apex of every
    movement that runs through rather than turning off. `_through_corners` has
    the argument; here it is enough that both kinds of point go into one hull,
    so there is still exactly one cap and one way of building it.

    ⚠️ It **overlaps** those arms rather than abutting them, wherever they stop
    at different distances from the node — which they do whenever
    `junction_trim_max_fraction` holds a short edge back, 210 of the region's
    1,398 trimmed ends. An arm's mouth is then inside the hull and the cap
    re-covers ribbon that already exists: measured at 6,051 m2 of 52,985 m2 of
    cap area. Harmless today, because cap and carriageway are the same colour at
    the same height in the same material, so the coplanar pair cannot be told
    apart. It stops being harmless when `docs/ART_DESIGN.md`'s markings shader
    lands, since a cap carries no lane coordinate and the ribbon under it does.
    Fixing it properly means a non-convex cap — the union boundary rather than
    the hull — which is polygon clipping, and is not worth building blind.

    A group of one is a
    ribbon with nothing to join to — a map edge, or a ramp dead-ending against a
    deck it cannot reach — and gets no cap and no trim.

    🔴 **A cluster of groups is one cap (`P3-31`), and the stubs joining them
    contribute no corners.** A stub's mouths lie *inside* the junction — each
    is a clamped trim, short of where the cap needs to reach — and a hull
    over them is the per-node cap that left the median void. The hull is over
    the corners of every other arm in the cluster, and the stubs keep their
    trimmed ribbons under it: the same colour at the same height in the same
    material as the cap, so the coplanar pair cannot be told apart, and their
    kerbs are hidden by `_hide_buried_kerbs` like any kerb under a cap. Their
    lane lines cannot show through either: a stub keeps at most 30% of its
    length as ribbon, under 5 m on this region, and `road_markings.gdshader`
    fades every line within 6 m of a ribbon end.

    ⚠️ **Outside a cluster this is byte for byte the per-node cap**, by
    construction rather than by a branch: a stub's ends both lie in groups the
    stub joins, so a group no stub touches has no stub ends to skip. The
    fallback to every corner is for a cluster with fewer than three non-stub
    corners — two nodes joined by a stub and nothing else, which no source
    draws but a fixture might.
    """
    if sum(len(group) for group in groups) < 2:
        return None
    ends = [end for group in groups for end in group]
    corners = _corners([end for end in ends if not edges[end.edge].is_stub], edges)
    if len(corners) < 3:
        corners = _corners(ends, edges)
    if len(corners) < 3:
        return None
    through = [apex for group in groups for apex in _through_corners(group, edges)]
    report.through_movements += len(through)
    ring = hull(np.vstack(corners + through))
    return ring if len(ring) >= 3 else None


def _corners(ends: list[_End], edges: list[_Edge]) -> list[np.ndarray]:
    """The two carriageway corners each of these ends presents to its node."""
    return [
        corner
        for end in ends
        for on_left in (True, False)
        if (corner := edges[end.edge].corner(end.at_start, on_left=on_left)) is not None
    ]
