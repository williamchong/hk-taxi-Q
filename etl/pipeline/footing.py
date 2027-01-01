"""Stand a structure's wall on the road it hangs over (`Q358`), or on the
ground beside the road (`Q366`), and a building's the same (`Q367`).

The estate's structure is a shell, open underneath: a ramp's side wall ends at
the ground its modeller gave it, and nothing closes it below. Where the drawn
road runs under that foot the wall hangs in the air, with the street visible
through the gap: HARCOURT ROAD's ramp to COTTON TREE DRIVE stood 0.47 to 0.83 m
over the street beside it for its first 55 m, and 1.0 to 1.1 m further up.

🔴 **Inside the level-0 road's outline the road is the authority** (`press`'s
own rule). There the ground is the road's, and `press` may have just lowered it
from under the foot. Beside the road the foot is asked of the tile's own
ground, the highest under its middle and not over it, and only where
`ground_max_m` is given (`Q366`): the Golden Bauhinia's plinth is modelled
from 5.5 m over a square surveyed at 4.4 to 4.8.

⚠️ **Only a foot between `wall_min_m` and `footing_max_m` over the road, both
asked at its middle**, as is whether it is inside the outline: a foot is a
metre or two long, and one that straddles either line is stood whole or not
at all. Under
the first the kerb hides the gap, as it hides the sink's seam. Over the second
the structure is a deck on piers and the gap is the way under it: a skirt
there would wall the street in.

⚠️ **Beside the road a slab's edge is a foot too**: the lowest side of a top
or a rim that nothing shares or only a soffit does. The Golden Bauhinia's
plinth is a slab 7 m square with its soffit 5.5 m up and a top sloping from
6.0, 1.0 to 1.2 m in the air, and has no wall's open edge.

⚠️ **A foot is an OPEN edge**: the lowest side of a steep structure triangle
that no other structure triangle shares. A wall with a soffit or a lower
course joined to it is not asked, so a second run finds nothing: the skirt's
own foot stands on the road, or `sink_m` in the ground, which is not asked of
ground over it.

⚠️ **A building's foot is asked beside the road only, and from `facade_min_m`
up** (`Q367`): 39 of `central`'s are modelled a metre over the survey's ground,
1.18 m over the drawn one, most with no floor, so the street behind shows
under them. Lower, a building 0.2 m over its survey is a class of its own, 149
in Causeway Bay: from `wall_min_m` it stands 20.4 km of foot there against 4.6. A
building's feet are paired among buildings, a structure's among structure.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
import shapely

from pipeline.carve_prisms import _structure
from pipeline.config import SurfaceClass
from pipeline.facade import surface_classes
from pipeline.gltf import MeshData, normalise, triangle_cross
from pipeline.mesh import merge

if TYPE_CHECKING:
    from pipeline.press import Road

# A face steeper than this off the horizontal is a wall: its normal's vertical
# share, of a unit normal.
_WALL_NORMAL_Y = 0.3
# A face whose normal points this far down is a soffit.
_SOFFIT_NORMAL_Y = 0.7
# Two corners in one cell of this grid are one, when the sides of the shell are
# paired: the tiles are flat-shaded, so a corner is a vertex per face.
_WELD_M = 0.005
# A side shorter than this in plan is a sliver's, and one that climbs more
# than it runs is a wall's end, not its foot.
_SHORT_M = 0.05


@dataclass
class FootingReport:
    """What `stand` did, summed over the meshes it is handed."""

    # Plan metres of wall foot stood, on the road or beside it, and the tallest skirt.
    footing_m: float = 0.0
    tallest_m: float = 0.0
    # The share of `footing_m` stood on the ground beside the road (`Q366`).
    ground_m: float = 0.0
    # The share of `ground_m` that is a building's foot (`Q367`).
    facade_m: float = 0.0


def _ground_under(mesh: MeshData, points: np.ndarray) -> np.ndarray:
    """The highest of `mesh`'s ground under each point and not over it, NaN
    where the tile has none there."""
    under = np.full(len(points), np.nan)
    if mesh.uv2 is None or not len(points):
        return under
    classes = surface_classes(mesh.uv2)
    ground = classes[mesh.triangles].min(axis=1) == int(SurfaceClass.GROUND)
    corners = mesh.positions[mesh.triangles[ground]].astype(np.float64)
    plan = corners[:, :, [0, 2]]
    spread = plan[:, 1:] - plan[:, :1]
    flat = np.abs(spread[:, 0, 0] * spread[:, 1, 1] - spread[:, 0, 1] * spread[:, 1, 0]) > 1e-6
    corners, plan = corners[flat], plan[flat]
    if not len(corners):
        return under
    planes = np.linalg.solve(
        np.concatenate([plan, np.ones((len(plan), 3, 1))], axis=2), corners[:, :, 1][:, :, None]
    )[:, :, 0]
    tree = shapely.STRtree(shapely.polygons(plan))
    asked, found = tree.query(shapely.points(points[:, [0, 2]]), predicate="intersects")
    height = (
        planes[found, 0] * points[asked, 0] + planes[found, 1] * points[asked, 2] + planes[found, 2]
    )
    below = height <= points[asked, 1] + _WELD_M
    highest = np.full(len(points), -np.inf)
    np.maximum.at(highest, asked[below], height[below])
    return np.where(np.isinf(highest), np.nan, highest)


def _facade(mesh: MeshData) -> np.ndarray:
    """Which triangles are a building's, read off `TEXCOORD_1.x` as
    `_structure` reads a structure's."""
    if mesh.uv2 is None:
        return np.zeros(len(mesh.triangles), dtype=bool)
    classes = surface_classes(mesh.uv2)
    return classes[mesh.triangles].max(axis=1) == int(SurfaceClass.FACADE)


def _open_feet(mesh: MeshData, own: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Each foot as `(triangle, side, slab)`, of `own`, one class's triangles:
    the lowest side of a steep one that no other of them shares, or, `slab`,
    of a top or a rim that none shares or only a soffit does."""
    triangles = mesh.triangles[own]
    points = mesh.positions[triangles].astype(np.float64)
    _, corner = np.unique(
        np.round(points.reshape(-1, 3) / _WELD_M).astype(np.int64), axis=0, return_inverse=True
    )
    welded = corner.reshape(-1, 3)
    sides = np.stack([welded, np.roll(welded, -1, axis=1)], axis=2)
    keys = np.sort(sides.reshape(-1, 2), axis=1)
    _, slot, shared = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
    slot = slot.reshape(-1)
    is_open = (shared[slot] == 1).reshape(-1, 3)

    face = triangle_cross(mesh.positions, triangles)
    length = np.linalg.norm(face, axis=1)
    steep = (length > 1e-12) & (np.abs(face[:, 1]) < _WALL_NORMAL_Y * np.maximum(length, 1e-12))
    # The two sides of an edge two triangles share lie side by side once
    # sorted by edge, so each one's partner is its neighbour there.
    order = np.argsort(slot, kind="stable")
    paired = order[shared[slot[order]] == 2].reshape(-1, 2)
    partner = np.full(len(slot), -1)
    partner[paired[:, 0]], partner[paired[:, 1]] = paired[:, 1] // 3, paired[:, 0] // 3
    soffit = face[:, 1] < -_SOFFIT_NORMAL_Y * np.maximum(length, 1e-12)
    on_soffit = ((partner >= 0) & soffit[partner]).reshape(-1, 3)

    start, end = points, np.roll(points, -1, axis=1)
    apex = np.roll(points, -2, axis=1)
    run = np.hypot(end[:, :, 0] - start[:, :, 0], end[:, :, 2] - start[:, :, 2])
    rise = np.abs(end[:, :, 1] - start[:, :, 1])
    lowest = apex[:, :, 1] >= np.maximum(start[:, :, 1], end[:, :, 1]) - 1e-4
    wall = is_open & steep[:, None]
    # A slab's top may meet its soffit in a knife edge, with no wall between,
    # or end over it where the two are cut apart.
    slab = (is_open | on_soffit) & (steep | (face[:, 1] > 0.0))[:, None] & ~wall
    feet = (wall | slab) & lowest & (run > _SHORT_M) & (rise <= run)
    which, side = np.nonzero(feet)
    return np.flatnonzero(own)[which], side, slab[which, side]


def stand(
    mesh: MeshData,
    road: Road,
    sink_m: float,
    wall_min_m: float,
    footing_max_m: float,
    report: FootingReport | None = None,
    ground_max_m: float | None = None,
    facade_min_m: float | None = None,
) -> MeshData | None:
    """`mesh` with each structure wall foot that hangs over `road` carried
    down to the road less the sink, or `None` where none does. With
    `ground_max_m`, a foot beside the road and no more than that over the
    tile's own ground is carried down to it the same way, and with
    `facade_min_m` a building's foot at least that far over it too."""
    structure = _structure(mesh)
    asked = [structure]
    if ground_max_m is not None and facade_min_m is not None:
        asked.append(_facade(mesh))
    feet = [_open_feet(mesh, each) for each in asked if each.any()]
    if not feet:
        return None
    triangle, side, closed = (np.concatenate(each) for each in zip(*feet, strict=True))
    if not len(triangle):
        return None
    building = ~structure[triangle]
    first = mesh.triangles[triangle, side]
    second = mesh.triangles[triangle, (side + 1) % 3]
    ends = np.stack([mesh.positions[first], mesh.positions[second]], axis=1).astype(np.float64)
    middle = ends.mean(axis=1)
    inside = shapely.contains(road.outline, shapely.points(middle[:, [0, 2]]))
    if ground_max_m is None and not inside.any():
        return None
    # Asked at the foot's middle: an end on the outline is on no road triangle
    # reliably, and a foot is short beside the grade it stands over.
    under = np.full(len(middle), np.nan)
    if inside.any():
        under[inside] = road.height_inside(middle[inside][:, [0, 2]])
    if ground_max_m is not None:
        under[~inside] = _ground_under(mesh, middle[~inside])
    # A slab's rim is stood only beside the road: over it the rim is a deck's,
    # and `Q358`'s feet are as they were.
    # A building's foot is stood there alone as well: over the road the gap
    # under one is an arcade's or a carve's.
    under[inside & (closed | building)] = np.nan
    gap = middle[:, 1] - under
    least = np.where(building, facade_min_m or 0.0, wall_min_m)
    hanging = (gap >= least) & (gap <= np.where(inside, footing_max_m, ground_max_m or 0.0))
    if not hanging.any():
        return None
    triangle, first, second, ends, under, inside, closed, building = (
        each[hanging] for each in (triangle, first, second, ends, under, inside, closed, building)
    )
    if not inside.all():
        # The survey's ground slopes where a road's is a plane a triangle: a
        # foot stood on its middle's alone leaves its downhill end in the air.
        beside = ends[~inside]
        lower = np.stack([_ground_under(mesh, beside[:, 0]), _ground_under(mesh, beside[:, 1])])
        # An end past the ground's edge reads what lies below it, the sea bed
        # at a quay: a skirt 8 m tall in Causeway Bay.
        lower[under[~inside] - lower > ground_max_m] = np.nan
        under[~inside] = np.fmin(under[~inside], np.fmin(*lower))
    foot = np.minimum(ends[:, :, 1], (under - sink_m)[:, None])

    # A skirt is its wall carried down: each new vertex is the foot's own with
    # a new height, so it keeps the wall's face, colour, class and object row.
    count = len(triangle)
    source = np.concatenate([first, second, second, first])
    positions = mesh.positions[source].astype(np.float64)
    # Only the height is new, and only it is rounded: a plan coordinate moved
    # by a rounding no longer pairs with the wall's, and the foot stays open.
    positions[2 * count : 3 * count, 1] = np.round(foot[:, 1], 4)
    positions[3 * count :, 1] = np.round(foot[:, 0], 4)
    face = normalise(triangle_cross(mesh.positions, mesh.triangles[triangle]))
    # A slab's rim may be its sloping top's edge: its skirt faces the way the
    # top leans, level.
    level = face[closed] * (1.0, 0.0, 1.0)
    leans = np.linalg.norm(level, axis=1) > 1e-6
    face[np.flatnonzero(closed)[leans]] = normalise(level[leans])
    index = np.arange(count)
    # The foot runs first to second along the wall's own winding with the wall
    # above it, so the skirt below it winds the other way round the same face.
    quads = np.concatenate(
        [
            np.stack([index, index + 3 * count, index + count], axis=1),
            np.stack([index + count, index + 3 * count, index + 2 * count], axis=1),
        ]
    ).astype(mesh.triangles.dtype)

    def carried(values: np.ndarray | None) -> np.ndarray | None:
        return None if values is None else values[source]

    skirt = MeshData(
        name=mesh.name,
        positions=positions.astype(mesh.positions.dtype),
        normals=np.tile(np.round(face, 3), (4, 1)).astype(np.float32),
        triangles=quads,
        colours=carried(mesh.colours),
        uvs=carried(mesh.uvs),
        uv2=carried(mesh.uv2),
    )
    if report is not None:
        run = np.hypot(*(ends[:, 1] - ends[:, 0])[:, [0, 2]].T)
        report.footing_m += float(run.sum())
        report.ground_m += float(run[~inside].sum())
        report.facade_m += float(run[building].sum())
        report.tallest_m = max(report.tallest_m, float((ends[:, :, 1] - foot).max()))
    return merge([mesh, skirt], name=mesh.name)
