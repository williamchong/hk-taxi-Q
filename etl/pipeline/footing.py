"""Stand a structure's wall on the road it hangs over (`Q358`).

The estate's structure is a shell, open underneath: a ramp's side wall ends at
the ground its modeller gave it, and nothing closes it below. Where the drawn
road runs under that foot the wall hangs in the air, with the street visible
through the gap: HARCOURT ROAD's ramp to COTTON TREE DRIVE stood 0.47 to 0.83 m
over the street beside it for its first 55 m, and 1.0 to 1.1 m further up.

🔴 **Only inside the level-0 road's outline, where the road is the authority**
(`press`'s own rule). There the ground is the road's, and `press` may have just
lowered it from under the foot. Beside the road the survey's ground is the only
ground there is, and a foot over it is not this stage's to judge.

⚠️ **Only a foot between `wall_min_m` and `footing_max_m` over the road, both
asked at its middle**, as is whether it is inside the outline: a foot is a
metre or two long, and one that straddles either line is stood whole or not
at all. Under
the first the kerb hides the gap, as it hides the sink's seam. Over the second
the structure is a deck on piers and the gap is the way under it: a skirt
there would wall the street in.

⚠️ **A foot is an OPEN edge**: the lowest side of a steep structure triangle
that no other structure triangle shares. A wall with a soffit or a lower
course joined to it is not asked, so a second run finds nothing: the skirt's
own foot stands on the road.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
import shapely

from pipeline.carve_prisms import _structure
from pipeline.gltf import MeshData, normalise, triangle_cross
from pipeline.mesh import merge

if TYPE_CHECKING:
    from pipeline.press import Road

# A face steeper than this off the horizontal is a wall: its normal's vertical
# share, of a unit normal.
_WALL_NORMAL_Y = 0.3
# Two corners in one cell of this grid are one, when the sides of the shell are
# paired: the tiles are flat-shaded, so a corner is a vertex per face.
_WELD_M = 0.005
# A side shorter than this in plan is a sliver's, and one that climbs more
# than it runs is a wall's end, not its foot.
_SHORT_M = 0.05


@dataclass
class FootingReport:
    """What `stand` did, summed over the meshes it is handed."""

    # Plan metres of wall foot stood on the road, and the tallest skirt.
    footing_m: float = 0.0
    tallest_m: float = 0.0


def _open_feet(mesh: MeshData, structure: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Each open foot as `(triangle, side)`: the lowest side of a steep
    structure triangle that no other structure triangle shares."""
    triangles = mesh.triangles[structure]
    points = mesh.positions[triangles].astype(np.float64)
    _, corner = np.unique(
        np.round(points.reshape(-1, 3) / _WELD_M).astype(np.int64), axis=0, return_inverse=True
    )
    welded = corner.reshape(-1, 3)
    sides = np.stack([welded, np.roll(welded, -1, axis=1)], axis=2)
    keys = np.sort(sides.reshape(-1, 2), axis=1)
    _, slot, shared = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
    is_open = (shared[slot.reshape(-1)] == 1).reshape(-1, 3)

    face = triangle_cross(mesh.positions, triangles)
    length = np.linalg.norm(face, axis=1)
    steep = (length > 1e-12) & (np.abs(face[:, 1]) < _WALL_NORMAL_Y * np.maximum(length, 1e-12))

    start, end = points, np.roll(points, -1, axis=1)
    apex = np.roll(points, -2, axis=1)
    run = np.hypot(end[:, :, 0] - start[:, :, 0], end[:, :, 2] - start[:, :, 2])
    rise = np.abs(end[:, :, 1] - start[:, :, 1])
    lowest = apex[:, :, 1] >= np.maximum(start[:, :, 1], end[:, :, 1]) - 1e-4
    feet = is_open & steep[:, None] & lowest & (run > _SHORT_M) & (rise <= run)
    which, side = np.nonzero(feet)
    return np.flatnonzero(structure)[which], side


def stand(
    mesh: MeshData,
    road: Road,
    sink_m: float,
    wall_min_m: float,
    footing_max_m: float,
    report: FootingReport | None = None,
) -> MeshData | None:
    """`mesh` with each structure wall foot that hangs over `road` carried
    down to the road less the sink, or `None` where none does."""
    structure = _structure(mesh)
    if not structure.any():
        return None
    triangle, side = _open_feet(mesh, structure)
    if not len(triangle):
        return None
    first = mesh.triangles[triangle, side]
    second = mesh.triangles[triangle, (side + 1) % 3]
    ends = np.stack([mesh.positions[first], mesh.positions[second]], axis=1).astype(np.float64)
    middle = ends.mean(axis=1)
    inside = shapely.contains(road.outline, shapely.points(middle[:, [0, 2]]))
    if not inside.any():
        return None
    triangle, first, second, ends, middle = (
        each[inside] for each in (triangle, first, second, ends, middle)
    )
    # Asked at the foot's middle: an end on the outline is on no road triangle
    # reliably, and a foot is short beside the grade it stands over.
    under = road.height_inside(middle[:, [0, 2]])
    gap = middle[:, 1] - under
    hanging = (gap >= wall_min_m) & (gap <= footing_max_m)
    if not hanging.any():
        return None
    triangle, first, second, ends, under = (
        each[hanging] for each in (triangle, first, second, ends, under)
    )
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
        report.footing_m += float(np.hypot(*(ends[:, 1] - ends[:, 0])[:, [0, 2]].T).sum())
        report.tallest_m = max(report.tallest_m, float((ends[:, :, 1] - foot).max()))
    return merge([mesh, skirt], name=mesh.name)
