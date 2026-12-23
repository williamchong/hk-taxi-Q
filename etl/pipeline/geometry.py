"""Plan-polygon predicates shared across stages (`P3-7a`).

Hand-rolled on numpy rather than pulled in: the only candidate dependency is
shapely, and `pyproject.toml` already turned down geopandas for wanting pandas
to reach the numpy underneath — the same trade in miniature, made once in
`surface.py` and inherited here when the tower↔block join (`Q47`) needed the
same tests against the iB1000 rings.

Everything works on plan coordinates, shape `(n, 2)`, in whatever frame the
caller is consistent about. Rings follow `gdb.polygons`' convention: a polygon
is a list of `(n, 2)` rings, outer first, interior rings after.
"""

from __future__ import annotations

import numpy as np


def inside_polygon(points: np.ndarray, polygon: np.ndarray) -> np.ndarray:
    """Which plan points fall inside a plan polygon. Crossing number.

    Vectorised over the polygon's edges as well as its points, because this was
    the single most expensive thing the surface stage does — a Python loop here
    cost 2.2 s of a 2.5 s build.
    """
    if not len(points):
        return np.zeros(0, dtype=bool)
    x, z = points[:, 0][:, None], points[:, 1][:, None]
    ax, az = polygon[:, 0], polygon[:, 1]
    bx, bz = np.roll(ax, -1), np.roll(az, -1)
    # Only the edges some point's ray can straddle. An edge wholly above every
    # point, or wholly at-or-below every point, has `straddles` false in its
    # whole column, so dropping the column drops no crossing and the count is
    # the same integer. It is most of a long ring: the carriageway survey asks a
    # 16 m corridor against polygons a street long, and this test was 8.8 s of
    # the roads stage's 23.7 s before the columns went.
    low, high = points[:, 1].min(), points[:, 1].max()
    near = ~((np.minimum(az, bz) > high) | (np.maximum(az, bz) <= low))
    ax, az, bx, bz = ax[near], az[near], bx[near], bz[near]
    rise = bz - az
    straddles = (az > z) != (bz > z)
    # `x < ax + (bx - ax) * (z - az) / rise`, cross-multiplied. A horizontal edge
    # never straddles the ray, so `rise` is non-zero wherever the result is read
    # and the sign of it is all the division was contributing. Multiplying also
    # spares the region 476,000 `np.errstate` context managers, which were 15% of
    # the stage on their own, guarding a quotient that was masked away anyway.
    side = (x - ax) * rise - (bx - ax) * (z - az)
    crossings = straddles & np.where(rise > 0.0, side < 0.0, side > 0.0)
    return crossings.sum(axis=1) % 2 == 1


def inside_rings(points: np.ndarray, rings: list[np.ndarray]) -> np.ndarray:
    """Which plan points fall inside a polygon given as rings, holes excluded.

    `gdb.polygons` hands interior rings back and `inside_polygon` cannot know
    about them — a tower standing in a podium's courtyard is *outside* the
    podium, and testing only the outer ring would join the two anyway.
    """
    inside = inside_polygon(points, rings[0])
    for hole in rings[1:]:
        inside &= ~inside_polygon(points, hole)
    return inside


def orient(p: np.ndarray, q: np.ndarray, r: np.ndarray) -> np.ndarray:
    """Twice the signed area of `pqr` — the broadcast 2-D cross product.

    Written out because numpy 2.0 dropped 2-vector support from `np.cross`.
    """
    return (q[..., 0] - p[..., 0]) * (r[..., 1] - p[..., 1]) - (q[..., 1] - p[..., 1]) * (
        r[..., 0] - p[..., 0]
    )


def clip_half_plane(polygon: np.ndarray, normal: np.ndarray, bound: float) -> np.ndarray:
    """Sutherland-Hodgman against `dot(p, normal) <= bound`, convex in, convex out.

    Returns an empty `(0, 2)` when fewer than three corners survive. Written for
    `boxjunctions.hatch_polygons`' stripe fields and shared by
    `drawnsurface.DrawnSurface.split`, which cuts paint along the drawn surface's
    creases with the same clip — one copy, so the two cannot disagree about
    where a cut lands.
    """
    if len(polygon) == 0:
        return polygon
    distances = polygon @ normal - bound
    kept: list[np.ndarray] = []
    for index in range(len(polygon)):
        following = (index + 1) % len(polygon)
        here_in, next_in = distances[index] <= 0.0, distances[following] <= 0.0
        if here_in:
            kept.append(polygon[index])
        if here_in != next_in:
            span = distances[index] - distances[following]
            t = distances[index] / span if span != 0.0 else 0.0
            kept.append(polygon[index] + t * (polygon[following] - polygon[index]))
    return np.asarray(kept) if len(kept) >= 3 else np.empty((0, 2))


def edges_cross(a: np.ndarray, b: np.ndarray) -> bool:
    """Whether any edge of ring `a` properly crosses any edge of ring `b`.

    Proper crossings only — collinear overlap and shared endpoints do not
    count, which is what keeps two polygons abutting along a sheet cut from
    reading as overlapping. Touch semantics belong to `rings_overlap`'s
    `touch_m`, where the tolerance is explicit instead of an accident of
    floating-point collinearity.
    """
    a1, a2 = a[:, None, :], np.roll(a, -1, axis=0)[:, None, :]
    b1, b2 = b[None, :, :], np.roll(b, -1, axis=0)[None, :, :]
    d1, d2 = orient(a1, a2, b1), orient(a1, a2, b2)
    d3, d4 = orient(b1, b2, a1), orient(b1, b2, a2)
    return bool(((d1 * d2 < 0.0) & (d3 * d4 < 0.0)).any())


def edge_distances(points: np.ndarray, ring: np.ndarray, *, closed: bool = True) -> np.ndarray:
    """Each point's distance to the nearest edge of the ring, shape `(n,)`.

    The per-point form exists for depth tests: a point *inside* a ring at
    distance `d` from its boundary is at least `d` deep, which is how the join
    tells genuine overlap from survey misregistration at a shared wall.

    `closed=False` treats the vertices as an open polyline instead — no chord
    from the last back to the first. A ring's closing edge is real geometry; on
    a road centreline it is a shortcut across the whole street, and every
    distance measured against it would be wrong by however far the road bends.
    """
    a = ring if closed else ring[:-1]
    b = np.roll(ring, -1, axis=0) if closed else ring[1:]
    ab = b - a
    length_sq = (ab**2).sum(axis=1)
    # A degenerate zero-length edge contributes its endpoint: `t` clamps to 0.
    length_sq[length_sq == 0.0] = 1.0
    ap = points[:, None, :] - a[None, :, :]
    t = np.clip((ap * ab[None, :, :]).sum(axis=2) / length_sq[None, :], 0.0, 1.0)
    nearest = a[None, :, :] + t[:, :, None] * ab[None, :, :]
    return np.sqrt(((points[:, None, :] - nearest) ** 2).sum(axis=2)).min(axis=1)


def gap_between(points: np.ndarray, ring: np.ndarray) -> float:
    """Smallest distance from any of the points to any edge of the ring."""
    return float(edge_distances(points, ring).min())


def rings_overlap(a: list[np.ndarray], b: list[np.ndarray], *, touch_m: float) -> bool:
    """Whether two polygons share interior, or come strictly closer than `touch_m`.

    Three tests, cheapest first: a vertex of one inside the other (holes
    respected), a proper edge crossing between the outer rings, and finally the
    ε-touch — a tower drawn flush against its podium block shares an edge with
    it, which proper crossing does not see. What is promised: interior overlap
    is True, a gap of `touch_m` or more is False. Exact boundary contact at
    `touch_m = 0.0` is *unspecified* — a vertex lying on the other ring
    classifies arbitrarily under the crossing number's strict inequalities —
    so callers that care about contact pass a positive tolerance, as the join
    does. The one blind spot left open is a crossing region that falls
    entirely inside an interior ring, which no source polygon this serves has
    produced.
    """
    if inside_rings(a[0], b).any() or inside_rings(b[0], a).any():
        return True
    if edges_cross(a[0], b[0]):
        return True
    return gap_between(a[0], b[0]) < touch_m or gap_between(b[0], a[0]) < touch_m


def points_in_triangles(points: np.ndarray, corners: np.ndarray) -> np.ndarray:
    """Which plan points fall inside any of the plan triangles.

    `corners` is `(m, 3, 2)`. Sign tests against all three edges, either
    winding accepted — mesh triangles arrive projected from 3-D, where plan
    winding is an artefact of which way the face happened to lean. Degenerate
    slivers have a zero cross product somewhere and accept only their own
    boundary, which the strict inequalities then reject.
    """
    p = points[:, None, :]
    a, b, c = corners[None, :, 0, :], corners[None, :, 1, :], corners[None, :, 2, :]
    d1, d2, d3 = orient(a, b, p), orient(b, c, p), orient(c, a, p)
    inside = ((d1 > 0.0) & (d2 > 0.0) & (d3 > 0.0)) | ((d1 < 0.0) & (d2 < 0.0) & (d3 < 0.0))
    return inside.any(axis=1)


def ccw(points: list[tuple[float, float]] | np.ndarray) -> np.ndarray:
    """The polygon, wound counter-clockwise.

    Winding is corrected rather than hand-kept per shape: a turn head is the
    mirror of its opposite, so half of them come out reversed from the same
    expression, and a reversed one renders as **nothing** under `cull_back`
    rather than as anything a frame would show (`Q58`).
    """
    ring = np.asarray(points, dtype=np.float64)
    shifted = np.roll(ring, -1, axis=0)
    twice_area = float(np.sum(ring[:, 0] * shifted[:, 1] - shifted[:, 0] * ring[:, 1]))
    return ring if twice_area > 0.0 else ring[::-1]


def twice_area(ring: np.ndarray) -> float:
    """Shoelace sum in `(x, -z)` — positive when the ring faces `+Y`."""
    shifted = np.roll(ring, -1, axis=0)
    return float(np.sum(shifted[:, 0] * ring[:, 1] - ring[:, 0] * shifted[:, 1]))


def wound_up(ring: np.ndarray) -> np.ndarray:
    """The ring, wound so a fan from it faces `+Y`.

    Corrected rather than trusted per feature, for `ccw`'s reason: WKB
    fixes outer-ring orientation only per its own convention, and a reversed
    ring renders as **nothing** under `cull_back` rather than as anything a
    frame would show. One definition (`Q100`): `boxjunctions.py` and
    `roadmarks.py` each carried a byte-identical copy.
    """
    return ring if twice_area(ring) > 0.0 else ring[::-1]
