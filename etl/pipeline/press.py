"""Press the ground under the drawn road, where it stands above it (`Q350`).

`roads.py` lays the level-0 carriageway at the terrain's height and `buildings`
drops the ground `ground_sink_m` under it, which holds while the road follows
the ground. It does not at a tunnel mouth, where the road descends into a
cutting the survey's ground covers as street, nor on a hillside, where the road
runs straight between stations and the hill bulges through it: the ground
stood up to 2.74 m over CONNAUGHT ROAD CENTRAL's underpass ramps, and the car
rode it as a crumpled crust above the asphalt.

🔴 **The road is the authority inside its own outline and nowhere else.** A
ground triangle is split along the outline of what `surface` drew at level 0,
and what lies inside is lowered to the road less the sink. What lies outside
keeps its height, so the pavement and the hillside beside the kerb do not move,
and where the two now differ by more than `wall_min_m` a wall is stood on the
cut, facing the road. A smaller step is the kerb's to hide, as the sink's seam
always was.

⚠️ **Only ground that reaches the road's surface is touched**, and it is asked
at the corners of the cut: ground whose every corner is under the road is left
exactly as `buildings` wrote it; pressing all of it was
run and cost 43% more tile vertices for nothing seen. A piece that reaches the road and
would still stand over it between its corners is cut finer (`ground_press.cell_m`, `Q360`):
its corners can rest on two roads at two heights with a third, lower, under its middle.

⚠️ **The finest tier and its collider are split; a coarser tier is pressed by
vertex.** Splitting the far tier too cost 17% of its vertices, for a kerb line
nobody is near enough to read.

⚠️ **Runs after `surface`**, the first stage that knows the drawn road's height,
and so re-emits tiles `buildings` and `carve` already wrote. A second run over
the same road is not quite a no-op: where the road itself steps, a piece cut
the first time is asked at other points and reads the lower road (25 triangles
on `central`, the deepest 0.71 m). A part under `_SLIVER_M2` is the first cut's
own leaving and is not cut again. ⚠️ A run after
the road has MOVED cannot raise what an earlier run pressed: rebuild from
`buildings` when the surface changes for keeps.
"""

from __future__ import annotations

import argparse
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import shapely
from shapely import STRtree

from pipeline import footing, through_bores
from pipeline.buildings import (
    BUILDINGS_MANIFEST_NAME,
    BUILDINGS_MANIFEST_SCHEMA,
    FACADE_MATERIAL,
    OBJECTS_KEY,
    stamp_along,
)
from pipeline.carve_tiles import _named, _retile_aabb
from pipeline.clearance_occupiers import lattice
from pipeline.config import Config, SurfaceClass, load_config
from pipeline.documents import read_document, write_document
from pipeline.drawnsurface import DrawnSurface
from pipeline.facade import surface_classes
from pipeline.gltf import MeshData, is_collider, is_occluder, partition, read_glb, write_glb
from pipeline.mesh import merge, select_triangles, weld
from pipeline.roads import ROADGRAPH_NAME, read_graph
from pipeline.surface_codec import SURFACE_MANIFEST_NAME, SURFACE_MANIFEST_SCHEMA

log = logging.getLogger(__name__)

# `buildings.json`'s record of this stage: what it pressed, tier 0's counts.
PRESSED_KEY = "ground_pressed"
# And of the bores it roofed (`Q351`): present once the tube stands.
BORES_KEY = "bores_roofed"
# A part of a tube smaller than this is a sliver a taper's cut left, not tube.
_TUBE_SLIVER_M2 = 0.5

# A plan area under this is a ground triangle standing on edge, or a sliver a
# cut left: neither has a height to press.
_MIN_AREA_M2 = 1e-5
# Shapely's snapping grid for the cuts, and the rounding the cut vertices take
# so that two pieces of one triangle weld.
_GRID_M = 1e-4
# A part of a triangle inside the outline under this is the grid's own sliver,
# left by an earlier cut, and is not pressed again.
_SLIVER_M2 = 1e-3
# A side of the cut shorter than this, or this near the triangle's own side, is
# not the outline's.
_SHORT_M = 1e-3
# The road's height is asked this far inside the cut, and this share of the way
# to a piece's centre: a point on the outline is on no road triangle reliably.
_INSIDE_M = 0.01
_TOWARD_CENTRE = 0.05
# The most cells along a piece's longest side where it is cut finer
# (`ground_press.cell_m`): a ground triangle a street long is cut at this many,
# its cells longer than `cell_m`.
_CELLS_MAX = 16
# Ground standing this far over the road between a piece's corners is cut
# finer: cutting for a millimetre cost `central` 6,400 vertices more at 2 m
# cells and moved no edge.
_PROUD_M = 0.05
# What a replacing triangle is: ground kept beside the road, ground pressed
# under it, the wall between them, or a bore's roof or side.
_KEPT, _PRESSED, _WALL, _ROOF, _SIDE = range(5)
# A side of a mouth's cap nearer the bore's end line than its axis is crossed.
_ACROSS = float(np.cos(np.radians(45.0)))
# A side of a bore's outline this near one of its mouth lines is the mouth.
_MOUTH_M = 0.02
# Structure is asked at points this far apart, and this far inside a bore's
# clear space, when it is cleared out of one.
_CLEAR_STEP_M = 0.5
_CLEAR_INSIDE_M = 0.05


def _cross(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


@dataclass(frozen=True)
class Road:
    """The level-0 road `surface` drew: its outline, and its height anywhere in it."""

    outline: Any
    _tree: STRtree
    _planes: np.ndarray
    _floors: np.ndarray
    _reach_m: float

    @classmethod
    def of(cls, triangles: np.ndarray, close_gap_m: float, tolerance_m: float = 0.0) -> Road:
        plan = triangles[:, :, [0, 2]]
        kept = np.abs(_cross(plan[:, 1] - plan[:, 0], plan[:, 2] - plan[:, 0])) > _MIN_AREA_M2
        triangles, plan = triangles[kept], plan[kept]
        polygons = shapely.polygons(plan)
        # A ribbon and the area beside it meet along a hairline no car sees and
        # every cut would follow: closed, or the wall runs along each of them.
        # Then thinned: a rail has a vertex a station, and every one the cut
        # keeps is a vertex in each ground triangle it crosses.
        outline = (
            shapely.union_all(shapely.set_precision(polygons, _GRID_M))
            .buffer(close_gap_m, join_style="mitre")
            .buffer(-close_gap_m, join_style="mitre")
            .simplify(tolerance_m)
        )
        shapely.prepare(outline)
        corners = np.concatenate([plan, np.ones((len(plan), 3, 1))], axis=2)
        planes = np.linalg.solve(corners, triangles[:, :, 1][:, :, None])[:, :, 0]
        floors = triangles[:, :, 1].min(axis=1)
        return cls(outline, STRtree(polygons), planes, floors, 2.0 * close_gap_m + tolerance_m)

    def height(self, points: np.ndarray) -> np.ndarray:
        """The LOWEST road over each plan point, NaN where none is drawn: a
        cap lies over its arms, and the ground goes under both."""
        heights = np.full(len(points), np.inf)
        asked, found = self._tree.query(shapely.points(points), predicate="intersects")
        planes = self._planes[found]
        np.minimum.at(
            heights,
            asked,
            planes[:, 0] * points[asked, 0] + planes[:, 1] * points[asked, 1] + planes[:, 2],
        )
        heights[np.isinf(heights)] = np.nan
        return heights

    def lowest_near(self, plan: np.ndarray) -> np.ndarray:
        """The lowest corner of any road triangle within `_reach_m` of each plan
        triangle's box, `inf` where none is: what no ground under it can be
        proud of, a gap's nearest triangle included."""
        low, high = plan.min(axis=1) - self._reach_m, plan.max(axis=1) + self._reach_m
        asked, found = self._tree.query(shapely.box(low[:, 0], low[:, 1], high[:, 0], high[:, 1]))
        lowest = np.full(len(plan), np.inf)
        np.minimum.at(lowest, asked, self._floors[found])
        return lowest

    def height_inside(self, points: np.ndarray) -> np.ndarray:
        """`height` for points inside the outline, where a point over no road
        triangle is in a gap the outline closed and takes the nearest one's
        height at its nearest point: left at its own, the ground stood proud
        in every such gap (2.85 m on CONVENTION AVENUE)."""
        heights = self.height(points)
        gap = np.flatnonzero(np.isnan(heights))
        if len(gap):
            asked = shapely.points(points[gap])
            nearest = self._tree.nearest(asked)
            lines = shapely.shortest_line(asked, self._tree.geometries[nearest])
            at = shapely.get_coordinates(lines)[1::2]
            planes = self._planes[nearest]
            heights[gap] = planes[:, 0] * at[:, 0] + planes[:, 1] * at[:, 1] + planes[:, 2]
        return heights


@dataclass(frozen=True)
class Tube:
    """The bores open at both ends (`Q351`): the plan they cover, their floor
    anywhere in it, and the two lines each is entered across.

    `outline` is the floors as drawn and `reach` the same with the
    junction's cap at each mouth (`_mouth_cap`), or run on
    `through_bores.MOUTH_REACH_M`, level, past a mouth that has none, with
    `mouths` the sides a car crosses. The road's outline is thinned and
    closed before the ground is cut along it, so the cut at a mouth stands a
    little off the bore's first station: the roof is stood over the reach, or
    a strip of bank is left across the way in."""

    edges: tuple[int, ...]
    outline: Any
    reach: Any
    mouths: Any
    headroom_m: float
    # The colour of the roof and the sides, or `None` for the ground's own
    # over them.
    lining: tuple[int, int, int] | None
    _tree: STRtree
    _planes: np.ndarray

    @classmethod
    def of(
        cls,
        graph: dict,
        surface: dict,
        headroom_m: float,
        close_gap_m: float = 0.0,
        lining: tuple[int, int, int] | None = None,
        taper_m: float = 0.0,
    ) -> Tube | None:
        """The through bores of `graph` as `surface` drew their floors, or
        `None` where the region has none. A gap in their outline narrower than
        twice `close_gap_m` is closed, as the road's is: two bores side by side
        overlap along a hairline, and a wall stood down each side of it, across
        the lanes. Where a ramp is drawn narrower than its bore the tube's side
        runs in to the ramp's corner over the bore's last `taper_m`: left
        square, the step faced a car that had followed the wall."""
        wanted = through_bores.ids(graph)
        nodes = {int(edge["id"]): (edge["from"], edge["to"]) for edge in graph["edges"]}
        level = {int(edge["id"]): int(edge["elevation_level"]) for edge in graph["edges"]}
        floors: list[np.ndarray] = []
        own: list[np.ndarray] = []
        mouths = []
        # Each node's ribbon ends, a rail pair apiece: the bores' and the streets'.
        bore_ends: dict[Any, list[np.ndarray]] = defaultdict(list)
        street_ends: dict[Any, list[np.ndarray]] = defaultdict(list)
        # Each bore corner's own rail, walked back from it, in `bore_ends`' order.
        rails: dict[Any, list[np.ndarray]] = defaultdict(list)
        bores: list[tuple[int, np.ndarray, np.ndarray]] = []
        for ribbon in surface.get("ribbons", ()):
            edge = int(ribbon.get("edge", -1))
            if edge not in nodes or (edge not in wanted and level[edge] != 0):
                continue
            first, second = (np.asarray(rail, dtype=np.float64) for rail in ribbon["rails"])
            if len(first) < 2:
                continue
            ends = bore_ends if edge in wanted else street_ends
            for node, at in zip(nodes[edge], (0, -1), strict=True):
                ends[node].append(np.array([first[at], second[at]]))
                if edge in wanted:
                    rails[node] += [rail[:: 1 if at == 0 else -1] for rail in (first, second)]
            if edge in wanted:
                bores.append((edge, first, second))
        if not bores:
            return None
        capped = set()
        tapers = []
        for group in _sharing_a_portal(bore_ends, street_ends):
            cap, open_sides, narrowed = _mouth_cap(
                [pair for node in group for pair in bore_ends[node]],
                [pair for node in group for pair in street_ends.get(node, [])],
            )
            if len(cap):
                capped.update(group)
                floors.append(cap)
                mouths += open_sides
                walked = [rail for node in group for rail in rails[node]]
                if taper_m > 0.0:
                    tapers += [
                        _taper(walked[corner], street, taper_m)
                        for corner, street in narrowed
                        if _inside(walked[corner], walked[corner ^ 1][0], street)
                    ]
        for edge, first, second in bores:
            own.append(_strip(first, second))
            # A mouth with no cap is reached past instead: one wall line a
            # mouth, or the two meet in a notch a car scraping the side stops on.
            past = tuple(node not in capped for node in nodes[edge])
            first, second = _reaching_past(first, past), _reaching_past(second, past)
            mouths += [(first[0], second[0]), (first[-1], second[-1])]
            floors.append(_strip(first, second))
        triangles = np.concatenate(floors)
        plan = triangles[:, :, [0, 2]]
        corners = np.concatenate([plan, np.ones((len(plan), 3, 1))], axis=2)

        def union(faces: np.ndarray) -> Any:
            area = (
                shapely.union_all(
                    shapely.set_precision(shapely.polygons(faces[:, :, [0, 2]]), _GRID_M)
                )
                .buffer(close_gap_m, join_style="mitre")
                .buffer(-close_gap_m, join_style="mitre")
            )
            return area

        outline, reach = union(np.concatenate(own)), union(triangles)
        # A rail between two bores side by side is no wall of the tube: a wedge
        # there stood a pillar's edge in the open way.
        tapers = [wedge for wedge, back in tapers if reach.boundary.distance(back) < _GRID_M * 10]
        if tapers:
            reach = shapely.difference(reach, shapely.union_all(tapers), grid_size=_GRID_M)
            # The wedge's line and the cap's own side part by a hair past the corner.
            reach = shapely.union_all(
                [
                    part
                    for part in shapely.get_parts(shapely.get_parts(reach))
                    if part.area > _TUBE_SLIVER_M2
                ]
            )
        shapely.prepare(outline)
        shapely.prepare(reach)
        return cls(
            edges=tuple(sorted(wanted)),
            outline=outline,
            reach=reach,
            mouths=shapely.multilinestrings(
                [[start[[0, 2]], end[[0, 2]]] for start, end in mouths]
            ),
            headroom_m=headroom_m,
            lining=lining,
            _tree=STRtree(shapely.polygons(plan)),
            _planes=np.linalg.solve(corners, triangles[:, :, 1][:, :, None])[:, :, 0],
        )

    def floor(self, points: np.ndarray) -> np.ndarray:
        """The lowest bore floor over each plan point, NaN where none runs."""
        heights = np.full(len(points), np.inf)
        asked, found = self._tree.query(shapely.points(points), predicate="intersects")
        planes = self._planes[found]
        np.minimum.at(
            heights,
            asked,
            planes[:, 0] * points[asked, 0] + planes[:, 1] * points[asked, 1] + planes[:, 2],
        )
        heights[np.isinf(heights)] = np.nan
        return heights

    def lintel(self, ends: np.ndarray, top: np.ndarray, foot: np.ndarray) -> np.ndarray:
        """`foot`, the bottom of a wall the cut stands from `ends`, raised to
        the bore's roof where the wall would stand across a mouth: the way in
        stays open and what is left above it is the portal's face."""
        if not shapely.contains_xy(self.reach, *ends.mean(axis=0)):
            return foot
        roof = self.floor(ends) + self.headroom_m
        return np.where(np.isnan(roof), foot, np.minimum(top, np.maximum(foot, roof)))


def _sharing_a_portal(
    bores: dict[Any, list[np.ndarray]], streets: dict[Any, list[np.ndarray]]
) -> list[list[Any]]:
    """The bores' end nodes, grouped where their caps overlap: two bores side
    by side end at two nodes and one portal (`e358` and `e360`), and a cap
    apiece stood a wall between their lanes."""
    hulls = {
        node: shapely.convex_hull(
            shapely.multipoints(np.concatenate([*pairs, *streets.get(node, [])])[:, [0, 2]])
        )
        for node, pairs in bores.items()
    }
    groups: list[list[Any]] = []
    for node, hull in hulls.items():
        joined = [group for group in groups if any(hull.intersects(hulls[n]) for n in group)]
        groups = [group for group in groups if group not in joined]
        groups.append([n for group in joined for n in group] + [node])
    return groups


def _inside(rail: np.ndarray, opposite: np.ndarray, point: np.ndarray) -> bool:
    """Whether a point lies on the side of a rail's end its opposite corner is
    on, and nearer the rail's end than that corner: where the cap is a sliver,
    its crossed sides join a bore's corner to the ramp's far one."""
    along = (rail[1] - rail[0])[[0, 2]]

    def side(other: np.ndarray) -> float:
        to = (other - rail[0])[[0, 2]]
        return float(along[0] * to[1] - along[1] * to[0])

    def gap(corner: np.ndarray) -> float:
        return float(np.hypot(*(point - corner)[[0, 2]]))

    return side(point) * side(opposite) > 0.0 and gap(rail[0]) < gap(opposite)


def _taper(rail: np.ndarray, street: np.ndarray, length_m: float) -> tuple[Any, Any]:
    """The wedge between a bore's rail, walked back `length_m` from its end,
    and the line from there to the narrower ramp's corner; and where on the
    rail it starts."""
    plan = rail[:, [0, 2]]
    along = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(plan, axis=0).T))])
    reach = min(length_m, float(along[-1]))
    kept = plan[along < reach]
    back = [np.interp(reach, along, plan[:, 0]), np.interp(reach, along, plan[:, 1])]
    wedge = shapely.make_valid(shapely.Polygon([street[[0, 2]], *kept, back]))
    return wedge, shapely.Point(back)


def _mouth_cap(
    bores: list[np.ndarray], streets: list[np.ndarray]
) -> tuple[np.ndarray, list[tuple[np.ndarray, np.ndarray]], list[tuple[int, np.ndarray]]]:
    """The ground between a bore's end and the ribbons that lead into it, as
    triangles, and the sides of it a car crosses.

    A ribbon is trimmed back from its node, so between a bore's last station
    and the ramps' first lies the junction's cap, metres of it. Where the roof
    reaches over that cap (node 367: the street's own carriageway runs over
    the ramps' first 6 m) it is tube like the rest, or the ground pressed under
    the ramp and the ground kept under the street meet in a bank across the
    way out. A side that runs along the bore is the tube's wall; one that runs
    across it is open, whichever ribbons' corners it joins: a ramp drawn
    narrower than its bore puts a side from the bore's corner to the ramp's
    straight across the lane."""
    if not streets:
        return np.empty((0, 3, 3)), [], []
    points = np.concatenate([*bores, *streets])
    ring = np.asarray(shapely.convex_hull(shapely.multipoints(points[:, [0, 2]])).exterior.coords)
    if len(ring) < 4:
        return np.empty((0, 3, 3)), [], []
    nearest = np.linalg.norm(ring[:-1, None] - points[None, :, [0, 2]], axis=2).argmin(axis=1)
    corners = points[nearest]
    cap = np.stack(
        [np.broadcast_to(corners[0], corners[1:-1].shape), corners[1:-1], corners[2:]], axis=1
    )
    # Across the way is the bores' own end line, the first's sense for all.
    ends = np.array([pair[1, [0, 2]] - pair[0, [0, 2]] for pair in bores])
    ends[ends @ ends[0] < 0.0] *= -1.0
    across = ends.sum(axis=0) / np.hypot(*ends.sum(axis=0))
    count = len(corners)
    open_sides = []
    # A crossed side from a bore's corner to a street's: the ramp is the
    # narrower there, by the corner's index among the bores' and the street's.
    narrowed = []
    for at in range(count):
        other = (at + 1) % count
        side = (corners[other] - corners[at])[[0, 2]]
        if abs(side @ across) <= _ACROSS * np.hypot(*side):
            continue
        open_sides.append((corners[at], corners[other]))
        for bore, street in ((at, other), (other, at)):
            if nearest[bore] < 2 * len(bores) <= nearest[street]:
                narrowed.append((int(nearest[bore]), corners[street]))
    return cap, open_sides, narrowed


def _strip(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    """The triangles between two rails, two a station."""
    return np.concatenate(
        [
            np.stack([first[:-1], second[:-1], second[1:]], axis=1),
            np.stack([first[:-1], second[1:], first[1:]], axis=1),
        ]
    )


def _reaching_past(rail: np.ndarray, ends: tuple[bool, ...]) -> np.ndarray:
    """A rail run on `through_bores.MOUTH_REACH_M` past each of `ends`, level."""

    def past(end: np.ndarray, inner: np.ndarray) -> np.ndarray:
        away = end[[0, 2]] - inner[[0, 2]]
        away = away / max(float(np.hypot(*away)), 1e-9) * through_bores.MOUTH_REACH_M
        return np.array([end[0] + away[0], end[1], end[2] + away[1]])

    return np.vstack(
        [
            *([past(rail[0], rail[1])] if ends[0] else []),
            rail,
            *([past(rail[-1], rail[-2])] if ends[1] else []),
        ]
    )


@dataclass
class PressReport:
    triangles_pressed: int = 0
    vertices_pressed: int = 0
    wall_m: float = 0.0
    deepest_m: float = 0.0
    vertices_before: int = 0
    vertices_after: int = 0
    tiles_written: list[str] = field(default_factory=list)
    # `Q351`'s, a bore open at both ends: structure taken out of its clear
    # space, the roof and walls stood in it, the ramp's own ground at its ends
    # that takes no roof, and ground hanging in the clear space lifted to it.
    bore_triangles_cleared: int = 0
    # The occluders' triangles cleared the same way, every tier.
    bore_occluder_cleared: int = 0
    bore_roof_m2: float = 0.0
    bore_wall_m: float = 0.0
    bore_unroofed_m2: float = 0.0
    bore_lifted_m2: float = 0.0
    # Structure wall feet stood on the road they hung over (`Q358`), tier 0.
    footing: footing.FootingReport = field(default_factory=footing.FootingReport)


def _ground(mesh: MeshData) -> np.ndarray:
    """Which triangles are the ground's, read off `TEXCOORD_1.x` as the carve reads structure."""
    if mesh.uv2 is None:
        return np.zeros(len(mesh.triangles), dtype=bool)
    classes = surface_classes(mesh.uv2)
    return classes[mesh.triangles].min(axis=1) == int(SurfaceClass.GROUND)


def _weights(corners: np.ndarray, points: np.ndarray) -> np.ndarray:
    """Each plan point as weights over a triangle's three corners."""
    first, second, third = corners
    solved = np.linalg.solve(np.array([second - first, third - first]).T, (points - first).T).T
    return np.column_stack([1.0 - solved.sum(axis=1), solved])


def _triangles_of(polygon: Any) -> list[np.ndarray]:
    found = []
    for part in shapely.get_parts(polygon):
        if part.geom_type != "Polygon" or part.area < _MIN_AREA_M2:
            continue
        for triangle in shapely.get_parts(shapely.constrained_delaunay_triangles(part)):
            corners = np.asarray(triangle.exterior.coords)[:3]
            if abs(_cross(corners[1] - corners[0], corners[2] - corners[0])) > _MIN_AREA_M2 / 100:
                found.append(corners)
    return found


def _within_its_row(
    mesh: MeshData, source: np.ndarray, positions: np.ndarray, nearest: np.ndarray
) -> np.ndarray:
    """`nearest`, but for a vertex its nearest corner's object does not reach in
    plan: there the corner of its triangle whose object comes closest. Two
    survey sheets meet along a line, and a triangle welded across it is cut
    metres past the sheet its nearest corner belongs to."""
    rows = np.round(mesh.uv2[:, 1]).astype(int)
    plan = mesh.positions[:, [0, 2]]
    low = np.full((rows.max() + 1, 2), np.inf)
    high = np.full((rows.max() + 1, 2), -np.inf)
    np.minimum.at(low, rows, plan)
    np.maximum.at(high, rows, plan)

    def outside(corner: np.ndarray) -> np.ndarray:
        at, row = positions[:, [0, 2]], rows[corner]
        return np.maximum(low[row] - at, at - high[row]).clip(min=0.0).max(axis=1)

    corners = np.repeat(source, 3, axis=0)
    reach = np.stack([outside(corners[:, corner]) for corner in range(3)], axis=1)
    best = corners[np.arange(len(corners)), reach.argmin(axis=1)]
    return np.where(outside(nearest) > 0.0, best, nearest)


def _rings(inside: Any) -> list[tuple[np.ndarray, bool]]:
    """Each ring of the pressed part with whether the part lies on its left: an
    island's ring is walled as the kerb's is, the road on its other side."""
    rings = []
    for part in shapely.get_parts(inside):
        if part.geom_type != "Polygon" or part.area < _MIN_AREA_M2:
            continue
        rings.append((np.asarray(part.exterior.coords), part.exterior.is_ccw))
        rings += [(np.asarray(hole.coords), not hole.is_ccw) for hole in part.interiors]
    return rings


def _wound(piece: np.ndarray, facing: float, start: int) -> np.ndarray:
    """A piece's three corner indices from `start`, wound the way its source faces."""
    order = np.arange(start, start + 3)
    flipped = _cross(piece[1] - piece[0], piece[2] - piece[0]) * facing < 0
    return order[[0, 2, 1]] if flipped else order


def _cut_finer(
    within: list[np.ndarray],
    corners: np.ndarray,
    own: np.ndarray,
    road: Road,
    sink_m: float,
    cell_m: float,
) -> list[np.ndarray]:
    """`within` with each piece that would stand over the road between its
    corners cut into cells `cell_m` a side, `_CELLS_MAX` a side at most
    (`Q360`). A piece is pressed at its corners, and one whose corners rest on
    two roads at two heights spans the lower: a ramp in a cutting between
    higher roads, inside one outline, kept wedges of ground on its lanes."""
    finer: list[np.ndarray] = []
    for piece in within:
        sides = np.linalg.norm(piece - np.roll(piece, -1, axis=0), axis=1)
        count = min(int(np.ceil(sides.max() / cell_m)), _CELLS_MAX)
        if count < 2:
            finer.append(piece)
            continue
        grid = lattice(count)
        points = grid @ piece
        centre = piece.mean(axis=0)
        over = road.height_inside(points + (centre - points) * _TOWARD_CENTRE)
        ends = road.height_inside(piece + (centre - piece) * _TOWARD_CENTRE)
        pressed = np.minimum(_weights(corners, piece) @ own, ends - sink_m)
        proud = (grid @ pressed > over + _PROUD_M).any()
        finer += list(points.reshape(-1, 3, 2)) if proud else [piece]
    return finer


class _Pieces:
    """The triangles that replace the pressed ones, as weights over their sources."""

    def __init__(self, mesh: MeshData) -> None:
        self.mesh = mesh
        self.source: list[np.ndarray] = []
        self.weights: list[np.ndarray] = []
        self.heights: list[np.ndarray] = []
        self.kind: list[int] = []

    def add(self, triangle: int, weights: np.ndarray, heights: np.ndarray, kind: int) -> None:
        self.source.append(self.mesh.triangles[triangle])
        self.weights.append(weights)
        self.heights.append(heights)
        self.kind.append(kind)

    def wall(
        self,
        triangle: int,
        at: np.ndarray,
        top: np.ndarray,
        foot: np.ndarray,
        faces_left: bool,
        kind: int = _WALL,
    ) -> None:
        """The two triangles of a wall from `foot` up to `top` over a side
        whose ends weigh `at`, facing the side's left or its right."""
        order = [0, 2, 1] if faces_left else [0, 1, 2]
        for which, levels in (
            ((0, 1, 1), (top[0], top[1], foot[1])),
            ((0, 1, 0), (top[0], foot[1], foot[0])),
        ):
            self.add(triangle, at[list(which)][order], np.array(levels)[order], kind)

    def __len__(self) -> int:
        return len(self.source)

    def built(self, lining: tuple[int, int, int] | None = None) -> MeshData:
        """The pieces as a mesh. A bore's roof and sides take `lining` where
        one is given: under a park the ground that lends them is grass."""
        mesh = self.mesh
        source, weights = np.array(self.source), np.array(self.weights)
        count = len(source)

        def mixed(values: np.ndarray) -> np.ndarray:
            return np.einsum("tcs,tsk->tck", weights, values[source].astype(np.float64))

        positions = mixed(mesh.positions)
        positions[:, :, 1] = np.array(self.heights)
        positions = np.round(positions.reshape(-1, 3), 4)
        corners = positions.reshape(-1, 3, 3)
        face = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        length = np.linalg.norm(face, axis=1, keepdims=True)
        face = np.where(length > 1e-12, face / np.maximum(length, 1e-12), [0.0, 1.0, 0.0])
        smooth = mixed(mesh.normals)
        smooth /= np.maximum(np.linalg.norm(smooth, axis=2, keepdims=True), 1e-9)
        # The ground kept is smooth-shaded and stays so, a wall is its own
        # face, and what is pressed lies under the road and faces up: one
        # normal there is what lets its vertices be shared.
        kind = np.array(self.kind)[:, None, None]
        normals = np.where(kind == _KEPT, smooth, face[:, None, :])
        normals = np.where(kind == _PRESSED, [0.0, 1.0, 0.0], normals)

        # The class, the object row and the colour are not mixed: each vertex
        # takes its nearest source corner's whole. A ground triangle welded
        # across two objects carries two rows, and a row between them, or one
        # whose box the vertex stands outside, is one `verify_tiles` refuses.
        nearest = np.take_along_axis(source, weights.argmax(axis=2), axis=1).reshape(-1)
        if mesh.uv2 is not None:
            nearest = _within_its_row(mesh, source, positions, nearest)

        def first(values: np.ndarray | None) -> np.ndarray | None:
            return None if values is None else values[nearest]

        colours = first(mesh.colours)
        if colours is not None and lining is not None:
            lined = np.repeat(np.isin(self.kind, (_ROOF, _SIDE)), 3)
            colours[lined, :3] = lining

        uvs = None
        if mesh.uvs is not None:
            # `.x` is restamped from the vertex that ships (`stamp_along`); left
            # mixed it differs on every piece and nothing welds.
            uvs = np.round(mixed(mesh.uvs).reshape(-1, 2), 3).astype(mesh.uvs.dtype)
            uvs[:, 0] = 0.0
        return weld(
            MeshData(
                name=mesh.name,
                positions=positions,
                normals=np.round(normals.reshape(-1, 3), 3).astype(np.float32),
                triangles=np.arange(count * 3).reshape(-1, 3)[length[:, 0] > 1e-12],
                colours=colours,
                uvs=uvs,
                uv2=first(mesh.uv2),
            )
        )


def press_split(
    mesh: MeshData,
    road: Road,
    sink_m: float,
    wall_min_m: float,
    report: PressReport | None = None,
    tube: Tube | None = None,
    cell_m: float = 0.0,
) -> MeshData | None:
    """`mesh` with its proud ground cut along the road's outline and pressed
    under it, or `None` where none stands proud. With `cell_m`, a piece that
    would stand over the road between its corners is cut that fine first, and
    one over a step in the road goes under the lower."""
    plan = mesh.positions[mesh.triangles][:, :, [0, 2]]
    flat = np.abs(_cross(plan[:, 1] - plan[:, 0], plan[:, 2] - plan[:, 0])) > _MIN_AREA_M2
    candidates = np.flatnonzero(_ground(mesh) & flat)
    if not len(candidates):
        return None
    # Most ground lies under its road: refused on heights alone, before the
    # outline is asked. No corner reaches the lowest road near it.
    tops = mesh.positions[mesh.triangles[candidates], 1].max(axis=1)
    candidates = candidates[tops > road.lowest_near(plan[candidates]) - _SHORT_M]
    if not len(candidates):
        return None
    footprints = shapely.polygons(plan[candidates])
    touching = shapely.intersects(road.outline, footprints)
    candidates, footprints = candidates[touching], footprints[touching]
    whole = shapely.contains_properly(road.outline, footprints)

    pieces = _Pieces(mesh)
    pressed: list[int] = []
    for triangle, footprint, inside_whole in zip(candidates, footprints, whole, strict=True):
        corners = plan[triangle]
        own = mesh.positions[mesh.triangles[triangle], 1]
        inside = (
            footprint
            if inside_whole
            else shapely.intersection(footprint, road.outline, grid_size=_GRID_M)
        )
        within = _triangles_of(inside)
        if not within or inside.area < _SLIVER_M2:
            continue
        if cell_m > 0.0:
            within = _cut_finer(within, corners, own, road, sink_m, cell_m)
        points = np.concatenate(within)
        weights = _weights(corners, points)
        heights = weights @ own
        # Asked a little inside its own piece: a point on the outline is on no
        # road triangle's side reliably.
        centres = np.repeat(np.array(within).mean(axis=1), 3, axis=0)
        over = road.height_inside(points + (centres - points) * _TOWARD_CENTRE)
        if not (heights > np.where(np.isnan(over), np.inf, over)).any():
            continue
        if cell_m > 0.0:
            # Over a step in the road a cell takes the lower road's height at
            # every corner: left sloping between the two, it stands over the
            # lower. A cell and no longer piece, which a street's own slope
            # would take metres under its road.
            shapes = np.array(within)
            short = np.linalg.norm(shapes - np.roll(shapes, -1, axis=1), axis=2).max(axis=1)
            rows = over.reshape(-1, 3)
            stepped = (short <= cell_m) & (np.ptp(rows, axis=1) > wall_min_m)
            over = np.where(stepped[:, None], rows.min(axis=1, keepdims=True), rows).reshape(-1)
        target = np.where(np.isnan(over), heights, np.minimum(heights, over - sink_m))
        pressed.append(int(triangle))
        facing = _cross(corners[1] - corners[0], corners[2] - corners[0])

        for index, piece in enumerate(within):
            order = _wound(piece, facing, 3 * index)
            pieces.add(triangle, weights[order], target[order], _PRESSED)
        if report is not None:
            report.deepest_m = max(report.deepest_m, float((heights - target).max()))
        if inside_whole:
            continue

        for piece in _triangles_of(shapely.difference(footprint, road.outline, grid_size=_GRID_M)):
            kept = _weights(corners, piece)
            kept = kept[_wound(piece, facing, 0)]
            pieces.add(triangle, kept, kept @ own, _KEPT)

        # The wall: each side of the inside part that is the outline's and not
        # the triangle's own.
        rim = shapely.LinearRing(corners)
        for ring, road_on_left in _rings(inside):
            for start, end in pairwise(ring):
                length = float(np.hypot(*(end - start)))
                if length < _SHORT_M or rim.distance(shapely.Point((start + end) / 2)) < _SHORT_M:
                    continue
                ends = np.array([start, end])
                at = _weights(corners, ends)
                top = at @ own
                # The road's height a step in from the cut, on the road's side.
                left = np.array([start[1] - end[1], end[0] - start[0]]) / length
                step = left * (_INSIDE_M if road_on_left else -_INSIDE_M)
                under = road.height_inside(ends + step + (ends[::-1] - ends) * _TOWARD_CENTRE)
                foot = np.where(np.isnan(under), top, np.minimum(top, under - sink_m))
                if tube is not None:
                    foot = tube.lintel(ends, top, foot)
                if (top - foot).max() < wall_min_m:
                    continue
                # Facing the road.
                pieces.wall(triangle, at, top, foot, road_on_left)
                if report is not None:
                    report.wall_m += length

    if not pressed:
        return None
    if report is not None:
        report.triangles_pressed += len(pressed)
    keep = np.ones(len(mesh.triangles), dtype=bool)
    keep[pressed] = False
    parts = [part for part in (select_triangles(mesh, keep), pieces.built()) if part is not None]
    return merge(parts, name=mesh.name)


def clear_bores(mesh: MeshData, tube: Tube, report: PressReport | None = None) -> MeshData | None:
    """`mesh` less every triangle that is not ground and reaches into a bore's
    clear space, or `None` where none does: LUNG WO ROAD's bores are modelled
    as a box whose floor slab stands up to 0.6 m over the grade at each mouth.

    Whole triangles, asked at points `_CLEAR_STEP_M` apart: what is left of a
    slab is behind the bore's own walls, and a cut would only tidy what nobody
    sees."""
    corners = mesh.positions[mesh.triangles].astype(np.float64)
    low, high = corners[:, :, [0, 2]].min(axis=1), corners[:, :, [0, 2]].max(axis=1)
    boxes = shapely.box(low[:, 0], low[:, 1], high[:, 0], high[:, 1])
    near = shapely.intersects(tube.outline, boxes)
    remove = np.zeros(len(mesh.triangles), dtype=bool)
    space = tube.outline.buffer(-_CLEAR_INSIDE_M)
    for triangle in np.flatnonzero(near & ~_ground(mesh)):
        a, b, c = corners[triangle]
        longest = max(np.linalg.norm(b - a), np.linalg.norm(c - b), np.linalg.norm(a - c))
        steps = int(np.clip(np.ceil(longest / _CLEAR_STEP_M), 1, 64))
        u, v = np.meshgrid(np.arange(steps + 1), np.arange(steps + 1))
        inside = (u + v) <= steps
        u, v = u[inside] / steps, v[inside] / steps
        points = a + u[:, None] * (b - a) + v[:, None] * (c - a)
        floor = tube.floor(points[:, [0, 2]])
        clear = (points[:, 1] > floor + _CLEAR_INSIDE_M) & (
            points[:, 1] < floor + tube.headroom_m - _CLEAR_INSIDE_M
        )
        if clear.any() and shapely.contains_xy(space, points[clear, 0], points[clear, 2]).any():
            remove[triangle] = True
    if not remove.any():
        return None
    if report is not None:
        report.bore_triangles_cleared += int(remove.sum())
    return select_triangles(mesh, ~remove)


def roof_bores(
    mesh: MeshData,
    tube: Tube,
    sink_m: float,
    clear_m: float = _SHORT_M,
    report: PressReport | None = None,
) -> MeshData | None:
    """`mesh` with a roof and two walls stood in every bore under its ground,
    or `None` where no ground lies over one.

    The ground over a bore is the street on top of it and is not moved. Each
    ground triangle over one lends the part of itself inside the bore's reach
    twice more: laid level at the floor plus the headroom and facing down, and
    as a wall down each side of the outline that is not a mouth, from the roof
    to the floor less the sink. They are the ground's own vertices' colour and
    row, as the wall of a cutting is.

    Ground that hangs in the clear space is cut along the outline and lifted
    to the roof: the survey drapes the street down into a cutting as a bank,
    and LUNG WO ROAD's stood across both mouths of both its bores. Ground at
    the floor or under it is the ramp's own, which the press has opened to the
    sky, and lends nothing: that is where the tube ends. `clear_m` is how far
    over the floor ground may stand and still be the ramp's: past a mouth the
    floor is read level and the ramp has begun to climb."""
    plan = mesh.positions[mesh.triangles][:, :, [0, 2]]
    flat = np.abs(_cross(plan[:, 1] - plan[:, 0], plan[:, 2] - plan[:, 0])) > _MIN_AREA_M2
    candidates = np.flatnonzero(_ground(mesh) & flat)
    if not len(candidates):
        return None
    footprints = shapely.polygons(plan[candidates])
    touching = shapely.intersects(tube.reach, footprints)
    pieces = _Pieces(mesh)
    lifted: list[int] = []
    for triangle, footprint in zip(candidates[touching], footprints[touching], strict=True):
        corners = plan[triangle]
        own = mesh.positions[mesh.triangles[triangle], 1]
        inside = shapely.intersection(footprint, tube.reach, grid_size=_GRID_M)
        within = _triangles_of(inside)
        if not within or inside.area < _SLIVER_M2:
            continue
        points = np.concatenate(within)
        weights = _weights(corners, points)
        heights = weights @ own
        centres = np.repeat(np.array(within).mean(axis=1), 3, axis=0)
        floor = tube.floor(points + (centres - points) * _TOWARD_CENTRE)
        if np.isnan(floor).any() or (heights <= floor + clear_m).all():
            if report is not None:
                report.bore_unroofed_m2 += float(inside.area)
            continue
        roof = floor + tube.headroom_m
        facing = _cross(corners[1] - corners[0], corners[2] - corners[0])
        hangs = bool((heights < roof).any())
        for index, piece in enumerate(within):
            order = _wound(piece, -facing, 3 * index)
            pieces.add(triangle, weights[order], roof[order], _ROOF)
            if hangs:
                order = _wound(piece, facing, 3 * index)
                pieces.add(triangle, weights[order], np.maximum(heights, roof)[order], _KEPT)
        if hangs:
            lifted.append(int(triangle))
            outside = shapely.difference(footprint, tube.reach, grid_size=_GRID_M)
            for piece in _triangles_of(outside):
                kept = _weights(corners, piece)
                kept = kept[_wound(piece, facing, 0)]
                pieces.add(triangle, kept, kept @ own, _KEPT)
        if report is not None:
            report.bore_roof_m2 += float(inside.area)
            report.bore_lifted_m2 += float(inside.area) if hangs else 0.0

        rim = shapely.LinearRing(corners)
        for ring, bore_on_left in _rings(inside):
            for start, end in pairwise(ring):
                length = float(np.hypot(*(end - start)))
                middle = shapely.Point((start + end) / 2)
                if (
                    length < _SHORT_M
                    or rim.distance(middle) < _SHORT_M
                    or tube.mouths.distance(middle) < _MOUTH_M
                ):
                    continue
                ends = np.array([start, end])
                left = np.array([start[1] - end[1], end[0] - start[0]]) / length
                step = left * (_INSIDE_M if bore_on_left else -_INSIDE_M)
                foot = tube.floor(ends + step + (ends[::-1] - ends) * _TOWARD_CENTRE)
                if np.isnan(foot).any():
                    continue
                pieces.wall(
                    triangle,
                    _weights(corners, ends),
                    foot + tube.headroom_m,
                    foot - sink_m,
                    bore_on_left,
                    _SIDE,
                )
                if report is not None:
                    report.bore_wall_m += length
    if not len(pieces):
        return None
    keep = np.ones(len(mesh.triangles), dtype=bool)
    keep[lifted] = False
    lined = pieces.built(tube.lining)
    parts = [part for part in (select_triangles(mesh, keep), lined) if part is not None]
    return merge(parts, name=mesh.name)


def press_vertices(
    mesh: MeshData, road: Road, sink_m: float, report: PressReport | None = None
) -> MeshData | None:
    """`mesh` with each proud ground vertex inside the outline lowered where it
    stands, no triangle cut: the coarser tiers' share."""
    ground = np.unique(mesh.triangles[_ground(mesh)])
    if not len(ground):
        return None
    plan = mesh.positions[ground][:, [0, 2]]
    inside = shapely.contains(road.outline, shapely.points(plan))
    over = np.full(len(ground), np.inf)
    over[inside] = road.height_inside(plan[inside])
    proud = mesh.positions[ground, 1] > over
    if not proud.any():
        return None
    positions = mesh.positions.copy()
    positions[ground[proud], 1] = over[proud] - sink_m
    if report is not None:
        report.vertices_pressed += int(proud.sum())
    return MeshData(
        name=mesh.name,
        positions=positions,
        normals=mesh.normals,
        triangles=mesh.triangles,
        colours=mesh.colours,
        uvs=mesh.uvs,
        uv2=mesh.uv2,
    )


def _press_tile(
    out_dir: Path,
    tile: dict,
    road: Road,
    city: Config,
    report: PressReport,
    tube: Tube | None = None,
    roofed: bool = False,
) -> None:
    style = city.buildings
    boxes: list = []
    rewritten = False
    for tier, lod in enumerate(tile["lods"]):
        path = out_dir / lod["path"]
        drawn, helpers = partition(read_glb(path))
        if len(drawn) != 1:
            raise ValueError(f"{lod['path']} holds {len(drawn)} render primitives, expected one")
        source = drawn[0]
        boxes.append(source.aabb())
        if tier == 0:
            report.vertices_before += len(source.positions)

        def pressed(mesh: MeshData, counted: PressReport | None, split: bool) -> MeshData | None:
            if not split:
                return press_vertices(mesh, road, style.ground_sink_m, counted)
            # A bore is cleared first, so nothing the cut stands is cleared
            # with it, and roofed last, over ground the press has finished with.
            sink_m, wall_min_m = style.ground_sink_m, style.ground_press.wall_min_m
            done = mesh
            if tube is not None:
                done = clear_bores(done, tube, counted) or done
            done = (
                press_split(
                    done, road, sink_m, wall_min_m, counted, tube, style.ground_press.cell_m
                )
                or done
            )
            if tube is not None and not roofed:
                done = roof_bores(done, tube, sink_m, wall_min_m, counted) or done
            # Last, over ground the press has finished with: a wall whose foot
            # the press left in the air is stood on the road (`Q358`).
            reach_m = style.ground_press.footing_max_m
            if reach_m is not None:
                stood = counted.footing if counted is not None else None
                beside_m = style.ground_press.footing_ground_m
                facade_m = style.ground_press.footing_facade_min_m
                done = (
                    footing.stand(
                        done, road, sink_m, wall_min_m, reach_m, stood, beside_m, facade_m
                    )
                    or done
                )
            return None if done is mesh else done

        render = pressed(source, report, tier == 0)

        def reworked(helper: MeshData) -> MeshData | None:
            # The collider with the render, or the car still rides what is no
            # longer drawn.
            if is_collider(helper):
                return pressed(helper, None, True)
            # And the occluder out of a bore's clear space (`Q352`): LUNG WO
            # ROAD's slab stood 0.85 m into the way, over the bumper camera's eye.
            if tube is not None and is_occluder(helper):
                cleared = clear_bores(helper, tube)
                if cleared is not None:
                    report.bore_occluder_cleared += helper.triangle_count - cleared.triangle_count
                return cleared
            return None

        colliders = [reworked(helper) for helper in helpers]
        if render is None and all(each is None for each in colliders):
            if tier == 0:
                report.vertices_after += len(source.positions)
            continue

        # As the carve re-emits: `merge` drops the name, the material and the
        # object table, `read_glb` reads no material back, and `TEXCOORD_0.x` is
        # a function of the vertex.
        shipped = _named(source, source.name, FACADE_MATERIAL, source.extras)
        if render is not None:
            shipped = stamp_along(
                _named(render, source.name, FACADE_MATERIAL, _reaching(source.extras, render))
            )
        written = [shipped]
        for helper, collider in zip(helpers, colliders, strict=True):
            mesh = (
                helper
                if collider is None
                else _named(collider, helper.name, None, _reaching(helper.extras, collider))
            )
            written.append(mesh)
            if is_collider(mesh):
                lod["collision_triangles"] = mesh.triangle_count
                lod["collision_vertices"] = len(mesh.positions)
            elif is_occluder(mesh):
                lod["occluder_triangles"] = mesh.triangle_count
                lod["occluder_vertices"] = len(mesh.positions)
        lod["bytes"] = write_glb(path, written)
        lod["triangles"] = shipped.triangle_count
        lod["vertices"] = len(shipped.positions)
        boxes[-1] = shipped.aabb()
        rewritten = True
        report.tiles_written.append(lod["path"])
        if tier == 0:
            report.vertices_after += len(shipped.positions)
    if rewritten:
        _retile_aabb(tile, boxes)


def _reaching(extras: dict | None, mesh: MeshData) -> dict | None:
    """The object table with each row's box grown to the vertices it now has:
    the ground went down, and a box is a statement about what ships."""
    if not extras or OBJECTS_KEY not in extras or mesh.uv2 is None:
        return extras
    rows = np.round(mesh.uv2[:, 1]).astype(int)
    objects = [dict(row) for row in extras[OBJECTS_KEY]]
    low = np.full((len(objects), 3), np.inf)
    high = np.full((len(objects), 3), -np.inf)
    np.minimum.at(low, rows, mesh.positions)
    np.maximum.at(high, rows, mesh.positions)
    for index in np.unique(rows):
        was_low, was_high = objects[index]["aabb"]
        objects[index]["aabb"] = [
            np.minimum(was_low, low[index]).round(3).tolist(),
            np.maximum(was_high, high[index]).round(3).tolist(),
        ]
    return {**extras, OBJECTS_KEY: objects}


def build_region(city: Config, region_id: str, *, out_root: Path | None = None) -> PressReport:
    """Press every tile's ground under the level-0 road, and re-emit what moved."""
    out_dir = city.out_dir(region_id, out_root)
    report = PressReport()
    spec = city.buildings.ground_press
    if spec is None:
        log.info("  no ground press configured; the tiles are unchanged")
        return report
    manifest = read_document(
        out_dir / BUILDINGS_MANIFEST_NAME,
        BUILDINGS_MANIFEST_SCHEMA,
        f"python -m pipeline --region {region_id} --from buildings",
    )
    surface = read_document(
        out_dir / SURFACE_MANIFEST_NAME,
        SURFACE_MANIFEST_SCHEMA,
        f"python -m pipeline --region {region_id} --from surface",
    )
    road = Road.of(
        DrawnSurface.of(surface, level=0).triangles, spec.close_gap_m, spec.outline_tolerance_m
    )
    tube = None
    if spec.bore_headroom_m is not None:
        graph = read_graph(out_dir / ROADGRAPH_NAME, city.id, region_id)
        paving = city.buildings.class_materials[city.buildings.terrain_class].colour
        tube = Tube.of(
            graph, surface, spec.bore_headroom_m, spec.close_gap_m, paving, spec.bore_taper_m
        )
    # A second run would stand a second roof under the first: the ground over
    # a bore is still there to lend it.
    roofed = bool(manifest.get(BORES_KEY))
    for tile in manifest["tiles"]:
        _press_tile(out_dir, tile, road, city, report, tube, roofed)
    if tube is not None:
        log.info(
            "  %d bores open at both ends (Q351): %d structure triangles cleared out of them "
            "and %d of the occluders'; %s",
            len(tube.edges),
            report.bore_triangles_cleared,
            report.bore_occluder_cleared,
            "roofed by an earlier run, rebuild from buildings to move the tube"
            if roofed
            else (
                f"{report.bore_roof_m2:.0f} m2 of roof at {tube.headroom_m:.2f} m and "
                f"{report.bore_wall_m:.0f} m of wall stood in them, "
                f"{report.bore_lifted_m2:.0f} m2 of ground hanging in them lifted to the roof, "
                f"{report.bore_unroofed_m2:.0f} m2 at their ends left open over the ramp's ground"
            ),
        )
    log.info(
        "  ground pressed under the level-0 road: %d triangles cut and lowered on the finest "
        "tier, the deepest %.2f m, %.0f m of wall stood on the cut where it drops over %.2f m; "
        "%d vertices lowered on the coarser tiers; %d tier files re-emitted, the finest tier "
        "%d -> %d vertices (%+.1f%%)",
        report.triangles_pressed,
        report.deepest_m,
        report.wall_m,
        spec.wall_min_m,
        report.vertices_pressed,
        len(report.tiles_written),
        report.vertices_before,
        report.vertices_after,
        100.0 * (report.vertices_after / max(report.vertices_before, 1) - 1.0),
    )
    if spec.footing_max_m is not None:
        log.info(
            "  structure walls stood on what they hung over (Q358): %.0f m of foot between "
            "%.2f and %.2f m up, the tallest skirt %.2f m; %.0f m of it on the ground beside "
            "the road, up to %s m (Q366), %.0f m of that a building's, from %s m up (Q367)",
            report.footing.footing_m,
            spec.wall_min_m,
            spec.footing_max_m,
            report.footing.tallest_m,
            report.footing.ground_m,
            spec.footing_ground_m,
            report.footing.facade_m,
            spec.footing_facade_min_m,
        )
    if report.tiles_written:
        # Summed over runs: one after a rebuild starts from a manifest
        # `buildings` wrote without the key.
        before = manifest.get(PRESSED_KEY, {})
        manifest[PRESSED_KEY] = {
            "triangles": before.get("triangles", 0) + report.triangles_pressed,
            "wall_m": round(before.get("wall_m", 0.0) + report.wall_m, 1),
            "deepest_m": round(max(before.get("deepest_m", 0.0), report.deepest_m), 3),
        }
        if tube is not None and not roofed and report.bore_roof_m2:
            manifest[BORES_KEY] = {
                "edges": list(tube.edges),
                "headroom_m": tube.headroom_m,
                "roof_m2": round(report.bore_roof_m2, 1),
                "wall_m": round(report.bore_wall_m, 1),
            }
        write_document(out_dir / BUILDINGS_MANIFEST_NAME, manifest)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--region", required=True)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    city = load_config()
    log.info("%s / %s", city.name, city.region(args.region).name)
    build_region(city, args.region)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
