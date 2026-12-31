"""The surface stage's ribbon geometry and its mesh assembly (`_Builder`).

Moved verbatim out of `surface.py` (`Q319`), which still offers what others import from it.
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np

from pipeline.buildings import Grid, tile_id
from pipeline.gltf import MeshData, normalise
from pipeline.mesh import select_triangles, weld
from pipeline.meshbuild import MIN_TWICE_AREA_M2
from pipeline.polyline import MIN_SEGMENT_M as _MIN_SEGMENT_M
from pipeline.surface_codec import SURFACE_MATERIAL

# --------------------------------------------------------------------------
# Ribbon geometry
# --------------------------------------------------------------------------


def _lift(plan: np.ndarray, points: np.ndarray, lift_m: float) -> np.ndarray:
    """A plan boundary put back on the ribbon's own heights."""
    return np.column_stack([plan[:, 0], points[:, 1] + lift_m, plan[:, 1]])


def _off_line(rail: np.ndarray) -> np.ndarray:
    """How far each station sits off the line between its two neighbours.

    Ends are infinite: a rail's first and last station have no pair to be
    between, and dropping either would shorten the rail. So is a station whose
    neighbours coincide — there is no line to be on.

    This is what makes the kerb thinning provable rather than assumed, and
    **the measurement is not a formality — it refuses 252 of Wan Chai's 1,041
    candidates.** In plan the algebra is exact: `_insert_stations` puts its
    stations *on* the polyline, and `mitres` puts each interior vertex on the
    intersection of the two neighbouring offset lines, so an interpolated
    station's boundary point lands on the straight offset line between its
    neighbours' — even under `Q23`'s varying half-width, since a linearly
    varying offset of a straight segment is still straight.

    ⚠️ **It is height that does not follow, and the reason is the mitre itself.**
    A mitred vertex is displaced *along* the segment as well as across it — that
    displacement is what closes the joint — so the rail's chord between two
    mitred neighbours spans a different stretch of the segment than the
    centreline does. Height is interpolated along the centreline. The two
    parameterisations therefore disagree, and an inserted station carries the
    difference: up to **87 mm** in this region, 12 mm at p99, against 0.16 mm of
    plan deviation outside the corners `boundary` had to hold still. Dropping
    such a station would leave the kerb at a height its own carriageway is not
    at — a step between two surfaces that are welded everywhere else, on a mesh
    that ships as one trimesh collider. So it is kept.
    """
    offset = np.full(len(rail), np.inf)
    if len(rail) < 3:
        return offset
    before, here, after = rail[:-2], rail[1:-1], rail[2:]
    span = after - before
    reach = here - before
    length_sq = (span * span).sum(axis=1)
    # ⚠️ Squared, so the bar is `_MIN_SEGMENT_M` **squared** — against the raw
    # constant this would be a 1 mm coincidence radius rather than a micron.
    # Named once and used for both the divide and the fallback: the `inf` is
    # only correct while the two ask the same question, and writing the
    # predicate twice is how that quietly stops being true.
    spans = length_sq > _MIN_SEGMENT_M**2
    along = np.divide((reach * span).sum(axis=1), length_sq, out=np.zeros(len(span)), where=spans)
    perpendicular = np.linalg.norm(reach - along[:, None] * span, axis=1)
    offset[1:-1] = np.where(spans, perpendicular, np.inf)
    return offset


# --------------------------------------------------------------------------
# Mesh assembly
# --------------------------------------------------------------------------


class _Marking(NamedTuple):
    """One piece of surface's `TEXCOORD_1`, constant across it.

    A pair rather than two parameters because it is one channel: `strip` already
    takes `across` as a pair for the same reason, and splitting a payload across
    the signature is how the two halves come to disagree.
    """

    code: float
    length_m: float

    def broadcast(self, count: int) -> np.ndarray:
        """One row per vertex, as a read-only view rather than a copy.

        `_rgba`'s trick, for `_rgba`'s reason — the value is constant across the
        piece, and `_Builder.build` materialises it in the one `vstack` that
        needs it.
        """
        return np.broadcast_to(np.array(self, dtype=np.float32), (count, 2))


class _Builder:
    """Accumulates triangle strips and fans into one vertex-coloured mesh.

    Vertices are shared along a strip and never between strips. That is what
    keeps the road smooth along its length and hard-edged where the carriageway
    meets the kerb riser — the same flat-shaded treatment the buildings get,
    applied where it means something.
    """

    def __init__(self, grid: Grid | None = None) -> None:
        self._positions: list[np.ndarray] = []
        self._normals: list[np.ndarray] = []
        self._colours: list[np.ndarray] = []
        self._uvs: list[np.ndarray] = []
        self._uv2: list[np.ndarray] = []
        self._triangles: list[np.ndarray] = []
        # One tile key per triangle, decided as the triangle is emitted (`P5-6`):
        # a strip's quad by the plan centre of its two stations, so the cut
        # between two chunks falls exactly at a station; a cap by its centroid,
        # so a junction goes whole to one chunk. Deciding it here rather than
        # partitioning the finished mesh by triangle centroid is what makes both
        # of those true — `buildings.assign` splits by centroid and would put a
        # cap's fan across two tiles.
        self._keys: list[np.ndarray] = []
        # One flag per triangle, beside its key: whether it is in the collider.
        # A kerb's outer face is drawn and not driven against (`Q362`).
        self._solid: list[np.ndarray] = []
        self._grid = grid
        # The mesh `build` returned, and the tile key and the solid flag of each
        # triangle it kept, aligned. `chunk` reads them, so the two cannot drift apart the way a
        # mesh passed back in beside a stored key array could.
        self._built: tuple[MeshData, np.ndarray, np.ndarray] | None = None
        self._count = 0

    def _tile_keys(self, x: np.ndarray, z: np.ndarray) -> np.ndarray:
        """Tile key for plan points — `row * columns + column`, or 0 with no grid.

        Clipped into the region first, because `Grid.index` assumes a point
        already inside and clamps the far side only: a widened ribbon along the
        region's west or north edge runs a few metres into negative plan
        coordinates, and `//` alone would hand those to tile -1.
        """
        if self._grid is None:
            return np.zeros(len(x), dtype=np.int64)
        grid = self._grid
        ix, iz = grid.index(np.clip(x, 0.0, grid.max_x), np.clip(z, 0.0, grid.max_z))
        return iz.astype(np.int64) * grid.columns + ix.astype(np.int64)

    def strip(
        self,
        left: np.ndarray,
        right: np.ndarray,
        *,
        colour: tuple[int, int, int],
        along: np.ndarray,
        across: tuple[float, float],
        marking: _Marking,
        alpha: tuple[np.ndarray, np.ndarray] | None = None,
        solid: bool = True,
    ) -> None:
        """A quad strip between two rails, wound so its face points out of it.

        `across` is the pair of U coordinates for the two rails, in lane widths;
        `along` is V, in metres. `docs/ART_DESIGN.md` puts lane markings in a
        shader driven by these rather than in a texture atlas, so U is a lane
        coordinate — an integer U is a lane boundary whatever the widening did
        to the metres.

        `marking` is `TEXCOORD_1`, which is what makes those readable — see the
        codec constants at the top of this module, including why it carries a
        length rather than the distance the consumer actually wants.

        `alpha` is one byte per station of each rail, in the order the rails are
        given, and it is `COLOR_0.a` — where `P3-13` writes how far along the
        edge a kerbside restriction runs. Optional because most strips have
        nothing to say there and an opaque road is what alpha meant before.

        ⚠️ **The channel is per rail, and that is the whole reason it fits.**
        The two kerbs of a road are the two rails of this strip, so a value that
        varies across the carriageway *is* a value per side — no second
        attribute, and no bytes the mesh was not already carrying.
        """
        span = len(left)
        if span < 2:
            return

        base = self._count
        index = np.arange(span - 1)
        self._triangles.append(
            np.concatenate(
                [
                    np.column_stack([index, index + 1, index + span]),
                    np.column_stack([index + 1, index + span + 1, index + span]),
                ]
            )
            + base
        )
        # One facing for the whole strip width: the two rails differ only by the
        # mitre, and a strip is a flat piece of road, kerb face or lip.
        facing = _rail_normals(left, right)
        # Both triangles of a quad take the quad's key, in the order the two
        # triangle blocks above were appended.
        centre = (left[:-1] + left[1:] + right[:-1] + right[1:]) / 4.0
        quad_keys = self._tile_keys(centre[:, 0], centre[:, 2])
        self._keys.append(np.concatenate([quad_keys, quad_keys]))
        self._solid.append(np.full(2 * len(quad_keys), solid))
        self._positions.append(np.vstack([left, right]))
        self._normals.append(np.vstack([facing, facing]))
        self._colours.append(
            _rgba(colour, 2 * span, np.concatenate(alpha) if alpha is not None else None)
        )
        self._uvs.append(
            np.column_stack([np.repeat(across, span), np.concatenate([along, along])]).astype(
                np.float32
            )
        )
        self._uv2.append(marking.broadcast(2 * span))
        self._count += 2 * span

    def fan(self, ring: np.ndarray, *, colour: tuple[int, int, int], marking: _Marking) -> None:
        """A convex polygon as a fan from its centroid, facing up."""
        if len(ring) < 3:
            return
        if _shoelace(ring) > 0.0:
            ring = ring[::-1]

        base = self._count
        index = np.arange(len(ring))
        self._triangles.append(
            np.column_stack(
                [
                    np.full(len(ring), base + len(ring)),
                    index + base,
                    (index + 1) % len(ring) + base,
                ]
            )
        )
        centroid = ring.mean(axis=0)
        self._keys.append(np.repeat(self._tile_keys(centroid[[0]], centroid[[2]]), len(ring)))
        self._solid.append(np.ones(len(ring), dtype=bool))
        self._positions.append(np.vstack([ring, centroid]))
        self._normals.append(np.tile([0.0, 1.0, 0.0], (len(ring) + 1, 1)))
        self._colours.append(_rgba(colour, len(ring) + 1))
        # A junction is not a length of lane, so it carries no marking
        # coordinate. Box junctions come from a mask keyed on the node, not
        # from these — see `docs/ART_DESIGN.md`.
        self._uvs.append(np.zeros((len(ring) + 1, 2), dtype=np.float32))
        # ⚠️ Which is why `TEXCOORD_1` exists rather than the consumer reading
        # the zeros above as "cap": U = 0 *is* the nearside kerb line, so a
        # kerbside double yellow drawn as `U < eps` would flood every junction.
        # `(0, 0)` is an in-range value here, not a sentinel. What the cap
        # carries in `TEXCOORD_1` is the caller's to say.
        self._uv2.append(marking.broadcast(len(ring) + 1))
        self._count += len(ring) + 1

    def triangles(
        self, corners: np.ndarray, *, colour: tuple[int, int, int], marking: _Marking
    ) -> None:
        """Loose triangles, `(n, 3, 3)`, already wound to face up (`P3-33c`).

        What `fan` is for a convex ring, for a surface that is not one: the
        level-0 carriageway outside every ribbon is a polygon with holes and
        reflex corners, triangulated upstream. No lane coordinate, for `fan`'s
        reason — it is no length of lane. ⚠️ Keyed per TRIANGLE where a fan goes
        whole to one chunk: an area spans a junction and the street either side
        of it, and a chunk cut through it is a partition like any other.
        """
        if not len(corners):
            return
        count = 3 * len(corners)
        self._triangles.append(np.arange(count).reshape(-1, 3) + self._count)
        centre = corners.mean(axis=1)
        self._keys.append(self._tile_keys(centre[:, 0], centre[:, 2]))
        self._solid.append(np.ones(len(corners), dtype=bool))
        self._positions.append(corners.reshape(-1, 3))
        self._normals.append(np.tile([0.0, 1.0, 0.0], (count, 1)))
        self._colours.append(_rgba(colour, count))
        self._uvs.append(np.zeros((count, 2), dtype=np.float32))
        self._uv2.append(marking.broadcast(count))
        self._count += count

    def build(self, name: str) -> MeshData:
        """The accumulated geometry, minus the triangles that collapsed.

        A boundary held still at a tight corner leaves a quad with two corners
        in the same place. It draws as nothing and it has no normal, so it is
        dropped here rather than shipped into a collision shape.
        """
        if self._built is not None:
            raise ValueError(f"'{name}': already built — a builder is used once")
        if not self._triangles:
            raise ValueError(f"'{name}': nothing to write — the graph produced no ribbon")
        mesh = MeshData(
            name=name,
            positions=np.vstack(self._positions),
            normals=np.vstack(self._normals).astype(np.float32),
            triangles=np.vstack(self._triangles).astype(np.uint32),
            colours=np.vstack(self._colours),
            uvs=np.vstack(self._uvs),
            uv2=np.vstack(self._uv2),
            material=SURFACE_MATERIAL,
        )
        twice_area = np.linalg.norm(mesh.triangle_cross(), axis=1)
        keep = twice_area > MIN_TWICE_AREA_M2
        kept = select_triangles(mesh, keep)
        if kept is None:
            raise ValueError(f"'{name}': every triangle collapsed")
        # Each quad and fan is laid with its own corners; `weld` shares the
        # ones that agree in every attribute, losslessly.
        kept = weld(kept)
        # Aligned with `kept.triangles`: `select_triangles` and `weld` keep
        # triangle order, and only the first drops any, the ones masked out.
        self._built = (kept, np.concatenate(self._keys)[keep], np.concatenate(self._solid)[keep])
        return kept

    def chunk(self) -> list[tuple[str, MeshData]]:
        """The mesh `build` returned, cut into one mesh per tile.

        A partition by triangle, so nothing is cut and nothing moves: every
        chunk triangle is a triangle of `mesh` with the same three positions,
        normals, colours and both `TEXCOORD`s, and two chunks that share a
        station share its vertex *positions* exactly — `select_triangles`'s own
        guarantee, and the seam gap of 0.000 m `P5-6` is accepted on. What the
        cut costs is the duplicated station vertices, which the caller counts.

        Tile-id order, so a rerun writes the same files in the same order.
        """
        if self._built is None:
            raise ValueError("chunk() before build(): nothing has been built yet")
        mesh, keys, _ = self._built
        if self._grid is None:
            return [(tile_id(0, 0), mesh)]
        pieces: list[tuple[str, MeshData]] = []
        for key in np.unique(keys):
            piece = select_triangles(mesh, keys == key)
            if piece is None:
                continue
            ix, iz = int(key % self._grid.columns), int(key // self._grid.columns)
            pieces.append((tile_id(ix, iz), piece))
        # Tile-id order rather than key order: the keys are row-major and the
        # ids are column-major, and the manifest's readers sort by id.
        pieces.sort(key=lambda piece: piece[0])
        return pieces

    def solid(self) -> dict[str, np.ndarray]:
        """Per chunk of `chunk`, which of its triangles the collider takes, in
        the chunk's own triangle order."""
        if self._built is None:
            raise ValueError("solid() before build(): nothing has been built yet")
        _, keys, solid = self._built
        if self._grid is None:
            return {tile_id(0, 0): solid}
        columns = self._grid.columns
        return {
            tile_id(int(key % columns), int(key // columns)): solid[keys == key]
            for key in np.unique(keys)
        }


def _rail_normals(left: np.ndarray, right: np.ndarray) -> np.ndarray:
    """Per-vertex normal of a strip, from its own along and across directions.

    Derived rather than assumed, so one routine serves the flat carriageway, the
    vertical kerb riser and the lip between them.
    """
    along = np.empty_like(left)
    along[:-1] = left[1:] - left[:-1]
    along[-1] = along[-2]
    normals = np.cross(along, right - left)
    length = np.linalg.norm(normals, axis=1, keepdims=True)
    # A rail pair that meets — a zero-width strip — has no facing to compute,
    # and `normalise` leaves those rows at zero rather than at a direction.
    return np.where(length > _MIN_SEGMENT_M, normalise(normals), [0.0, 1.0, 0.0])


def _rgba(colour: tuple[int, int, int], count: int, alpha: np.ndarray | None = None) -> np.ndarray:
    """One RGBA row per vertex, as a read-only view rather than a copy.

    `_Builder.build` materialises it in the one `vstack` that needs it — the
    same reasoning as `buildings.colour_for`.

    ⚠️ **Alpha is a payload, not opacity, and only on the carriageway.** Since
    `P3-13` it says where a kerbside restriction runs (`Q54`); everywhere else
    it is the opaque 255 it always was, which the markings shader never reads
    because it only looks at alpha inside the carriageway class. The broadcast
    view is kept for that case — it is the common one, and it is free.

    ⚠️ **`road_markings.gdshader` hoists the sRGB conversion into a `flat`
    varying on the strength of this function broadcasting one colour per
    strip.** That argument covers `rgb` and says so; alpha varying per vertex
    does not touch it, and must not be folded into the same varying.
    """
    if alpha is None:
        return np.broadcast_to(np.array([*colour, 255], dtype=np.uint8), (count, 4))
    rows = np.empty((count, 4), dtype=np.uint8)
    rows[:, :3] = colour
    rows[:, 3] = alpha
    return rows


def _shoelace(ring: np.ndarray) -> float:
    """Twice the signed plan area. Negative is a face pointing up (+Y)."""
    x, z = ring[:, 0], ring[:, 2]
    return float(np.dot(x, np.roll(z, -1)) - np.dot(np.roll(x, -1), z))


def hull(points: np.ndarray) -> np.ndarray:
    """Convex hull of a junction's ribbon ends, in plan, as (k, 3) in order.

    Andrew's monotone chain. The hull is the right shape for a junction cap
    because its boundary passes through every incoming ribbon's two end corners:
    the cap therefore meets each carriageway along its full width, with no gap,
    and stops at the kerb line rather than spilling into the corner between two
    streets — which is pavement, not road.

    Y comes along for the ride, so a cap on sloping ground follows it.
    """
    order = np.lexsort((points[:, 2], points[:, 0]))
    ordered = points[order]
    if len(ordered) < 3:
        return ordered

    def chain(rows: np.ndarray) -> list[np.ndarray]:
        built: list[np.ndarray] = []
        for point in rows:
            while len(built) >= 2 and _turn(built[-2], built[-1], point) <= 0.0:
                built.pop()
            built.append(point)
        return built

    lower, upper = chain(ordered), chain(ordered[::-1])
    return np.array(lower[:-1] + upper[:-1])


def _turn(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    return float((b[0] - a[0]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[0] - a[0]))
