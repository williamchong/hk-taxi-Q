"""Shared mesh accumulators for the painted and furniture layers (`Q100`).

Two families, which between them were six byte-identical `polygon()` methods:

- `FlatBuilder` — horizontal paint (arrows, box junctions, road marks). One
  up-normal for the whole mesh, position and normal only. `CellBuilder` is the
  same accumulator cut into a mesh per plan cell, for a layer big enough that
  the engine has to be able to cull it (`P3-40`).
- `ColouredBuilder` — vertical furniture (signs, lamps). A normal per
  polygon, because everything faces a different sideways, and a `COLOR_0` per
  polygon, because a whole layer is one draw call.

⚠️ **Which channels a layer ships is a per-stage decision and stays recorded in
each stage**, beside the `.tres` and shader that read them — `arrows.py` refuses
`COLOR_0` for the same `Q54` bar under which `signs.py` requires it. What lives
here is only the accumulation arithmetic.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol

import numpy as np
import shapely

from pipeline.gltf import MeshData
from pipeline.mesh import select_triangles

log = logging.getLogger(__name__)

# Below this, twice a triangle's area means it has collapsed and it is dropped
# rather than shipped. Compared against *twice* the area, which is what the
# cross product's length gives — a square millimetre of road is not road, a
# collision shape built from degenerate triangles is a collision shape with
# holes in it, and a zero-area triangle has no normal for `facing_away` to
# grade, so it would sit in the count forever.
MIN_TWICE_AREA_M2 = 1e-6
# How near vertical a painted triangle may stand before it is dropped: the
# engine's own bar, `MeshContract.MIN_FACING_UP`, which refuses a layer holding
# one. Paint takes its host's height per vertex, so where the road surface
# steps — two roads on a hillside at two heights (`road_slabs.py`) — a piece
# lies down the face of the step. `central` is the first region to have any:
# three of its road marks, one down a 7 m face on Cotton Tree Drive (`Q346`).
# Judged on the magnitude, so a triangle wound to face the ground still ships
# and is still counted `inverted`.
MIN_FACING_UP = 0.1


class SliverReport(Protocol):
    """Any stage report that counts the slivers `FlatBuilder.build` drops."""

    slivers_dropped: int


class PolygonBuilder(Protocol):
    """Anything a painted stage lays a flat polygon into — `FlatBuilder`, or
    `CellBuilder` where the layer is cut into cells."""

    def polygon(self, plan: np.ndarray, height: np.ndarray) -> None: ...


class FlatBuilder:
    """Accumulates flat convex polygons into one mesh.

    Every polygon is horizontal and convex, so a fan from its first vertex
    triangulates it, and the normal is up.

    🔴 **That convexity is a PRECONDITION and this class does not test it**
    (`Q123`). The fan is valid only while the `0`-`2` diagonal stays inside the
    polygon, so on a quad it survives a reflex corner at `v0` or `v2` and folds
    at `v1` or `v3` — one triangle wound the wrong way, which `cull_back` draws
    as nothing. ⚠️ **Each caller owns its own producers**: `boxjunctions.py`'s
    mitred border quads can go reflex and `border_polygons` refuses those,
    counted; the arrows' glyphs and the road marks' bars are convex by
    construction. What holds the class open is that all three stages publish an
    `inverted` counter over the built mesh, so a fold is visible wherever this
    builder is used — provided somebody reads that region's manifest, which is
    the half of `Q123` no code closes.
    """

    def __init__(self, material: str) -> None:
        self._material = material
        self._positions: list[np.ndarray] = []
        self._triangles: list[np.ndarray] = []
        self._count = 0

    def polygon(self, plan: np.ndarray, height: np.ndarray) -> None:
        span = len(plan)
        if span < 3:
            return
        base = self._count
        fan = np.arange(1, span - 1)
        self._triangles.append(
            np.column_stack([np.zeros(len(fan), dtype=np.int64), fan, fan + 1]) + base
        )
        self._positions.append(np.column_stack([plan[:, 0], height, plan[:, 1]]))
        self._count += span

    def build(
        self,
        name: str,
        thin_bar_m: float = 0.0,
        report: SliverReport | None = None,
    ) -> MeshData | None:
        """The mesh, minus collapsed triangles and sub-lattice slivers.

        ⚠️ The sliver bar is judged **per triangle, not per polygon** — a convex
        quad wider than the bar can still fan into one sound triangle and one
        needle along its long diagonal, and the needle is what the import
        lattice flips. Judged per polygon first, 37 of the box junctions'
        survived to fail the engine-side check; per triangle, none do. At the
        default bar of zero nothing is a sliver and nothing is counted.
        """
        if not self._triangles:
            return None
        mesh = MeshData(
            name=name,
            positions=np.vstack(self._positions),
            normals=np.tile(np.array([0.0, 1.0, 0.0], dtype=np.float32), (self._count, 1)),
            triangles=np.vstack(self._triangles).astype(np.uint32),
            material=self._material,
        )
        cross = mesh.triangle_cross()
        twice_area = np.linalg.norm(cross, axis=1)
        thin = thin_in_plan(mesh.positions[mesh.triangles][:, :, [0, 2]], thin_bar_m)
        if report is not None:
            report.slivers_dropped = int(thin.sum())
        kept = (twice_area > MIN_TWICE_AREA_M2) & ~thin
        on_edge = kept & (np.abs(cross[:, 1]) < MIN_FACING_UP * twice_area)
        if on_edge.any():
            log.info("  %s: %d triangles down a step in the road dropped", name, int(on_edge.sum()))
        return select_triangles(mesh, kept & ~on_edge)


Cell = tuple[int, int]


class _Slivers:
    """A `SliverReport` of one cell's own, for `CellBuilder.build` to sum."""

    slivers_dropped: int = 0


@dataclass
class PaintMeshReport:
    """The mesh half of a painted stage's report, which `cell_meshes` fills and
    `mesh_tail` writes — stopmarks, roadtext and crossings, each of which held a
    copy of both until 2026-11-22. `roadmarks` and `boxjunctions` count the same
    names off builders of their own and stay out."""

    slivers_dropped: int = 0
    import_quantum_m: float = 0.0
    # ⚠️ Must be 0 — `marking_paint.gdshader` is `cull_back`.
    inverted: int = 0
    inverted_area_m2: float = 0.0
    triangles: int = 0
    vertices: int = 0
    # The meshes the layer's `.glb` carries, one a kind a plan cell (`P3-42`),
    # and the largest of them.
    cells: int = 0
    cell_triangles_max: int = 0
    bytes: int = 0

    def mesh_tail(self) -> dict[str, int | float]:
        """The manifest's closing keys, in the order every painted stage writes."""
        return {
            "slivers_dropped": self.slivers_dropped,
            "import_quantum_m": self.import_quantum_m,
            "inverted": self.inverted,
            "inverted_area_m2": round(self.inverted_area_m2, 4),
            "triangles": self.triangles,
            "vertices": self.vertices,
            "cells": self.cells,
            "cell_triangles_max": self.cell_triangles_max,
            "bytes": self.bytes,
        }


class CellBuilder:
    """`FlatBuilder`, cut into one mesh per plan cell so the engine can cull it
    (`P3-40`, `Q135`).

    🔴 **A region-wide paint mesh is one AABB, and the engine draws all of it
    from anywhere inside it** — measured on the throttle route, `roadmarks.glb`
    cost 72,356 triangles a pass at every sample while the rest of the frame
    swung by 120k. One `.glb` carrying a mesh per cell imports as a
    `MeshInstance3D` per cell, each with its own box, so frustum and occlusion
    culling reach it with no new file, manifest path or streamer.

    ⚠️ **A polygon goes WHOLE to the cell its centroid is in and no vertex
    moves** — `surface._Builder.chunk`'s rule (`P5-6`) — so the cells' union is
    the uncut mesh triangle for triangle, which is the inertness proof. A cell's
    box therefore overhangs its square by at most one placed piece.
    ⚠️ **`slivers_dropped` is the SUM over the cells, written once**:
    `FlatBuilder.build` assigns the count rather than adding to it, and a
    sliver is judged per triangle, so the sum is the uncut mesh's own count.
    `cell_m` of zero or less is one cell, which is the uncut mesh.
    """

    def __init__(self, material: str, cell_m: float) -> None:
        self._material = material
        self._cell_m = cell_m
        self._cells: dict[Cell, FlatBuilder] = {}

    def polygon(self, plan: np.ndarray, height: np.ndarray) -> None:
        if len(plan) < 3:
            return
        cell = cell_of(*plan.mean(axis=0), self._cell_m)
        if cell not in self._cells:
            self._cells[cell] = FlatBuilder(self._material)
        self._cells[cell].polygon(plan, height)

    def build(
        self,
        name: str,
        thin_bar_m: float = 0.0,
        report: SliverReport | None = None,
    ) -> dict[Cell, MeshData]:
        """Each cell's mesh by its `(column, row)`, named `cell_name(name, cell)`;
        a cell whose every triangle was dropped is absent."""
        meshes: dict[Cell, MeshData] = {}
        dropped = 0
        for cell in sorted(self._cells):
            slivers = _Slivers()
            mesh = self._cells[cell].build(cell_name(name, cell), thin_bar_m, slivers)
            dropped += slivers.slivers_dropped
            if mesh is not None:
                meshes[cell] = mesh
        if report is not None:
            report.slivers_dropped = dropped
        return meshes


def cell_of(x: float, z: float, cell_m: float) -> Cell:
    """The plan cell a point falls in, or `(0, 0)` at a `cell_m` of zero, which is
    one mesh. A piece goes whole to the cell of its middle."""
    if cell_m <= 0.0:
        return (0, 0)
    return (int(np.floor(x / cell_m)), int(np.floor(z / cell_m)))


def cell_name(name: str, cell: Cell) -> str:
    """A cell's mesh name. No `-col` or any other suffix the importer acts on."""
    return f"{name}_c{cell[0]}_r{cell[1]}"


def thin_in_plan(corners: np.ndarray, thin_m: float) -> np.ndarray:
    """Which of `(n, 3, 2)` plan triangles are thinner than `thin_m`: plan
    twice-area over the longest plan side — twice the width, for a rectangle —
    against the lattice bar `boxjunctions._import_quantum_m` explains. The one
    copy of the test, asked by `FlatBuilder.build` of what it built and by
    `drawnsurface.DrawnSurface.split` of a fan it has not built yet, so a cut the
    builder would then throw away is refused by the same arithmetic."""
    first, second = corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
    twice_area = np.abs(first[:, 0] * second[:, 1] - first[:, 1] * second[:, 0])
    sides = np.roll(corners, -1, axis=1) - corners
    longest = np.linalg.norm(sides, axis=2).max(axis=1)
    return twice_area < thin_m * np.where(longest > 0.0, longest, 1.0)


class ColouredBuilder:
    """Accumulates flat convex polygons, each with its own colour and normal."""

    def __init__(self, material: str) -> None:
        self._material = material
        self._positions: list[np.ndarray] = []
        self._normals: list[np.ndarray] = []
        self._colours: list[np.ndarray] = []
        self._triangles: list[np.ndarray] = []
        self._count = 0

    def polygon(
        self,
        points: np.ndarray,
        normal: np.ndarray,
        colour: tuple[int, int, int],
        alpha: int = 255,
    ) -> None:
        """One convex polygon in world space, already wound to face `normal`.

        `alpha` rides `COLOR_0`'s fourth byte. Every shader here is opaque, so
        it is a free marker rather than an opacity: 255 is "nothing to say", and
        `lamps.py` ships 0 on a lantern's luminous faces (`Q160`).
        """
        span = len(points)
        if span < 3:
            return
        base = self._count
        fan = np.arange(1, span - 1)
        self._triangles.append(
            np.column_stack([np.zeros(len(fan), dtype=np.int64), fan, fan + 1]) + base
        )
        self._positions.append(points)
        self._normals.append(np.tile(normal.astype(np.float32), (span, 1)))
        self._colours.append(np.tile(np.array([*colour, alpha], dtype=np.uint8), (span, 1)))
        self._count += span

    def build(self, name: str) -> MeshData | None:
        if not self._triangles:
            return None
        mesh = MeshData(
            name=name,
            positions=np.vstack(self._positions),
            normals=np.vstack(self._normals),
            triangles=np.vstack(self._triangles).astype(np.uint32),
            colours=np.vstack(self._colours),
            material=self._material,
        )
        twice_area = np.linalg.norm(mesh.triangle_cross(), axis=1)
        return select_triangles(mesh, twice_area > MIN_TWICE_AREA_M2)


def import_quantum_m(points: np.ndarray) -> float:
    """The plan pitch Godot's importer would quantise a region-spanning mesh to.

    `span / 65535` — the 16-bit lattice the scene importer used to compress
    vertex positions onto, about **17 mm** for Wan Chai. ✅ `Q82` turned
    `meshes/force_disable_compression` on project-wide, so the lattice no longer
    exists at import; the callers keep their guards anyway, and say why. Derived
    from the features' own extent rather than authored, because the pitch is a
    property of the region's size, not a number anyone should tune.
    """
    if len(points) == 0:
        return 0.0
    spans = points.max(axis=0) - points.min(axis=0)
    return float(spans.max()) / 65535.0


_UP = np.array([0.0, 1.0, 0.0])


def face(
    builder: ColouredBuilder,
    points: np.ndarray,
    colour: tuple[int, int, int],
    outward: np.ndarray,
    alpha: int = 255,
) -> None:
    """A convex polygon, wound so its front faces `outward`."""
    normal = np.cross(points[1] - points[0], points[2] - points[0])
    if float(normal @ outward) < 0.0:
        points, normal = points[::-1], -normal
    length = float(np.linalg.norm(normal))
    if length <= 0.0:
        return
    builder.polygon(points, normal / length, colour, alpha)


def polygons_of(shape) -> list[shapely.Polygon]:
    """Every polygon in `shape`, however deeply a collection nests it."""
    if shape.geom_type == "Polygon":
        return [] if shape.is_empty else [shape]
    return [part for inner in getattr(shape, "geoms", ()) for part in polygons_of(inner)]


def prism(
    builder: ColouredBuilder,
    polygon: shapely.Polygon,
    floor_of: Callable[[np.ndarray], np.ndarray],
    drop_m: float,
    rise_m: float,
    side: tuple[int, int, int],
    top: tuple[int, int, int],
) -> None:
    """`polygon` stood from `drop_m` under `floor_of(points)` to `rise_m` over it."""
    polygon = shapely.geometry.polygon.orient(polygon, 1.0)
    for ring in (polygon.exterior, *polygon.interiors):
        plan = np.asarray(ring.coords)[:, :2]
        floor = floor_of(plan)
        feet, tops = floor - drop_m, floor + rise_m
        for row in range(len(plan) - 1):
            (x0, z0), (x1, z1) = plan[row], plan[row + 1]
            if abs(x1 - x0) + abs(z1 - z0) < 1e-6:
                continue
            quad = np.array(
                [
                    [x0, feet[row], z0],
                    [x1, feet[row + 1], z1],
                    [x1, tops[row + 1], z1],
                    [x0, tops[row], z0],
                ]
            )
            outward = np.array([z1 - z0, 0.0, -(x1 - x0)])
            if feet[row] == feet[row + 1] and tops[row] == tops[row + 1]:
                face(builder, quad, side, outward)
            else:
                # Two triangles: the four corners are not coplanar on a slope.
                face(builder, quad[[0, 1, 2]], side, outward)
                face(builder, quad[[0, 2, 3]], side, outward)
    for triangle in polygons_of(shapely.constrained_delaunay_triangles(polygon)):
        plan = np.asarray(triangle.exterior.coords)[:3, :2]
        heights = floor_of(plan) + rise_m
        face(builder, np.column_stack([plan[:, 0], heights, plan[:, 1]]), top, _UP)


def strut(
    builder: ColouredBuilder,
    start: np.ndarray,
    end: np.ndarray,
    ring: np.ndarray,
    colour: tuple[int, int, int],
    *,
    cap_end: bool,
    seed: np.ndarray,
) -> None:
    """A closed prism between two points in world space, of `ring`'s section.

    `ring` is counter-clockwise in its own `(u, v)` (`signs.disc`), and it is laid
    in a frame with `u x v == axis`, so every side quad faces out and the cap at
    `end` faces along the axis whatever the strut's lean. A sign pole is this
    upright, a lamp column too, and a bracket arm the same lying over.

    ⚠️ **Never reverse the ring.** A pole that maps the ring straight onto world
    `(X, Z)` mirrors it and has to; this frame does not, and the lamps' first
    build copied a pole's reversal and shipped 25,116 of 35,880 triangles facing
    away. `facing_away` caught it before anybody looked.

    `seed` orients the ring — which of its corners faces which way — and is
    load-bearing: a lamp column passes its arm, so a library column stood at its
    arm's bearing has the merged build's corners (`Q115`). An upright strut
    seeded `-Z` lays `u` on world `X`.

    No cap at `start`, ever: a pole and a column meet the footway there, and an
    arm is buried in its column.
    """
    axis = end - start
    length = float(np.linalg.norm(axis))
    if length <= 0.0:
        return
    axis = axis / length
    # Any vector not parallel to the axis gives a frame. An arm seeds from up
    # and one steeper than ~63° would be nearly parallel to it, so the fallback
    # is picked against the axis rather than hoped for.
    if abs(float(np.dot(seed, axis))) > 0.9:
        seed = np.array([1.0, 0.0, 0.0])
    u = np.cross(seed, axis)
    u = u / float(np.linalg.norm(u))
    v = np.cross(axis, u)

    offsets = [a * u + b * v for a, b in ring]
    for index, o0 in enumerate(offsets):
        o1 = offsets[(index + 1) % len(offsets)]
        outward = o0 + o1
        span = float(np.linalg.norm(outward))
        if span <= 0.0:
            continue
        builder.polygon(
            np.vstack([start + o0, start + o1, end + o1, end + o0]), outward / span, colour
        )
    if cap_end:
        builder.polygon(np.vstack([end + o for o in offsets]), axis, colour)


def downward_facing(mesh: MeshData) -> tuple[int, float]:
    """How many triangles face downward, and how much ground they cover.

    A road triangle that points at the sky's opposite is a fold: it renders as a
    hole under back-face culling and it is invisible to a one-sided collider. A
    kerb riser is vertical and legitimately faces sideways, which is why the
    test is well below horizontal rather than at it.
    """
    cross = mesh.triangle_cross()
    twice_area = np.linalg.norm(cross, axis=1)
    facing = cross[:, 1] / np.where(twice_area > 0.0, twice_area, 1.0)
    inverted = facing < -0.1
    return int(inverted.sum()), float(0.5 * twice_area[inverted].sum())


def cell_meshes(
    builders: Mapping[str, CellBuilder],
    thin_m: float,
    report: PaintMeshReport,
    finish: Callable[[MeshData], MeshData] | None = None,
) -> list[MeshData]:
    """What a painted layer's `.glb` carries: a mesh a kind a plan cell, so the
    engine can cull it (`P3-42`, `Q135`), kinds in `builders`' order and cells
    sorted, with the report's mesh half summed over them. `finish`, where given,
    is applied to each mesh before it is counted.

    🔴 **Each kind's slivers are built into a report of its own and summed**:
    `CellBuilder.build` ASSIGNS `slivers_dropped`, as `FlatBuilder.build` does,
    so handed the stage's report the second kind overwrites the first's.
    """
    meshes = []
    for kind, builder in builders.items():
        slivers = _Slivers()
        cells = builder.build(kind, thin_m, slivers)
        report.slivers_dropped += slivers.slivers_dropped
        for cell in sorted(cells):
            mesh = cells[cell] if finish is None else finish(cells[cell])
            inverted, inverted_m2 = downward_facing(mesh)
            report.inverted += inverted
            report.inverted_area_m2 += inverted_m2
            report.triangles += mesh.triangle_count
            report.vertices += len(mesh.positions)
            meshes.append(mesh)
    if meshes:
        report.cells = len(meshes)
        report.cell_triangles_max = max(mesh.triangle_count for mesh in meshes)
    return meshes
