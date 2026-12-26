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
exactly as `buildings` wrote it, a bulge between its corners with it; pressing all of it was
run and cost 43% more tile vertices for nothing seen.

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
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import shapely
from shapely import STRtree

from pipeline.buildings import (
    BUILDINGS_MANIFEST_NAME,
    BUILDINGS_MANIFEST_SCHEMA,
    FACADE_MATERIAL,
    OBJECTS_KEY,
    stamp_along,
)
from pipeline.carve_tiles import _named, _retile_aabb
from pipeline.config import Config, SurfaceClass, load_config
from pipeline.documents import read_document, write_document
from pipeline.drawnsurface import DrawnSurface
from pipeline.gltf import MeshData, is_collider, partition, read_glb, write_glb
from pipeline.mesh import merge, select_triangles, weld
from pipeline.surface_codec import SURFACE_MANIFEST_NAME, SURFACE_MANIFEST_SCHEMA

log = logging.getLogger(__name__)

# `buildings.json`'s record of this stage: what it pressed, tier 0's counts.
PRESSED_KEY = "ground_pressed"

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
# What a replacing triangle is: ground kept beside the road, ground pressed
# under it, or the wall between them.
_KEPT, _PRESSED, _WALL = range(3)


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


@dataclass
class PressReport:
    triangles_pressed: int = 0
    vertices_pressed: int = 0
    wall_m: float = 0.0
    deepest_m: float = 0.0
    vertices_before: int = 0
    vertices_after: int = 0
    tiles_written: list[str] = field(default_factory=list)


def _ground(mesh: MeshData) -> np.ndarray:
    """Which triangles are the ground's, read off `TEXCOORD_1.x` as the carve reads structure."""
    if mesh.uv2 is None:
        return np.zeros(len(mesh.triangles), dtype=bool)
    classes = np.floor(mesh.uv2[:, 0]).astype(int)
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

    def built(self) -> MeshData:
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
        normals = np.where(kind == _WALL, face[:, None, :], smooth)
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
                colours=first(mesh.colours),
                uvs=uvs,
                uv2=first(mesh.uv2),
            )
        )


def press_split(
    mesh: MeshData, road: Road, sink_m: float, wall_min_m: float, report: PressReport | None = None
) -> MeshData | None:
    """`mesh` with its proud ground cut along the road's outline and pressed
    under it, or `None` where none stands proud."""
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
        points = np.concatenate(within)
        weights = _weights(corners, points)
        heights = weights @ own
        # Asked a little inside its own piece: a point on the outline is on no
        # road triangle's side reliably.
        centres = np.repeat(np.array(within).mean(axis=1), 3, axis=0)
        over = road.height_inside(points + (centres - points) * _TOWARD_CENTRE)
        if not (heights > np.where(np.isnan(over), np.inf, over)).any():
            continue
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
                if (top - foot).max() < wall_min_m:
                    continue
                # Facing the road.
                order = [0, 2, 1] if road_on_left else [0, 1, 2]
                for which, levels in (
                    ((0, 1, 1), (top[0], top[1], foot[1])),
                    ((0, 1, 0), (top[0], foot[1], foot[0])),
                ):
                    pieces.add(triangle, at[list(which)][order], np.array(levels)[order], _WALL)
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


def _press_tile(out_dir: Path, tile: dict, road: Road, city: Config, report: PressReport) -> None:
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
            if split:
                return press_split(
                    mesh, road, style.ground_sink_m, style.ground_press.wall_min_m, counted
                )
            return press_vertices(mesh, road, style.ground_sink_m, counted)

        render = pressed(source, report, tier == 0)
        # The collider with it, or the car still rides what is no longer drawn.
        colliders = [
            pressed(helper, None, True) if is_collider(helper) else None for helper in helpers
        ]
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
    for tile in manifest["tiles"]:
        _press_tile(out_dir, tile, road, city, report)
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
    if report.tiles_written:
        # Summed over runs: one after a rebuild starts from a manifest
        # `buildings` wrote without the key.
        before = manifest.get(PRESSED_KEY, {})
        manifest[PRESSED_KEY] = {
            "triangles": before.get("triangles", 0) + report.triangles_pressed,
            "wall_m": round(before.get("wall_m", 0.0) + report.wall_m, 1),
            "deepest_m": round(max(before.get("deepest_m", 0.0), report.deepest_m), 3),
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
