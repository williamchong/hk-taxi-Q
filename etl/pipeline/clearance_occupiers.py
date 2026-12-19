"""The occupier pass of `clearance.py`: what solid geometry stands in the corridor.

`occupy` subdivides each occupier triangle by plan extent and marks the samples
of `clearance_corridor.Corridor` it blocks in the bumper band. `clearance.py`
reads the tiles and the landmarks and hands them here.
"""

from __future__ import annotations

from functools import lru_cache
from typing import NamedTuple

import numpy as np

from pipeline import gltf
from pipeline.clearance_corridor import (
    CELL_M,
    COARSE_M,
    MAX_SUBDIVISIONS,
    PIECE_BUDGET,
    SUBDIVIDE_M,
    Corridor,
    _Occupancy,
    _spread,
)

# --------------------------------------------------------------------------
# The occupiers: everything solid that is not the ground
# --------------------------------------------------------------------------


def wears(colours: np.ndarray, base: tuple[int, int, int], jitter: float) -> np.ndarray:
    """Which vertex colours could be `base` after `colour_for` jittered it.

    The inverse of `buildings.colour_for`'s single scale factor across all three
    channels: a jittered class occupies a ray from black through its base colour
    rather than one value, so each channel admits a factor in
    `[(c - 0.5) / base, (c + 0.5) / base]` and the class is whatever has a
    non-empty intersection inside the configured jitter.

    ⚠️ `tools/deck_error.py` has the same test and the two are deliberately not
    shared — that split is the whole reason the graders can disagree with the
    pipeline. This one is used for a single question, "is this the ground", and
    the tool's is used to attribute every class.
    """
    # ⚠️ **`P5-28c` halved this guard's margin across the whole palette and left
    # the one colour that reaches it comfortable.** Un-baking the exposure lifted
    # every authored colour by 1/0.520, so the brightest entry in `materials:`
    # went 157 → 211 against the 240.6 this admits at jitter 0.06 — 83 codes of
    # headroom down to 30. The only `base` passed here is the ground
    # (`concrete_paving`, 129, so 112 clear), which is why nothing moved. But a
    # brighter ground material or a raised jitter now **aborts this stage** and
    # the three graders that import it, rather than degrading — so read this as
    # a real cost of the un-bake, not a bound with room in it.
    channels = np.asarray(base, dtype=np.float64)
    if (channels <= 0.0).any() or (channels * (1.0 + jitter) > 255.0).any():
        raise SystemExit(
            f"colour {base} jitters past a channel limit, where `colour_for` clamps "
            "and this test stops being exact"
        )
    values = colours[:, :3].astype(np.float64)
    low = np.maximum(((values - 0.5) / channels).max(axis=1), 1.0 - jitter)
    high = np.minimum(((values + 0.5) / channels).min(axis=1), 1.0 + jitter)
    return low <= high


class _Steps(NamedTuple):
    """How finely each triangle splits, and how many the cap held back."""

    steps: np.ndarray
    clipped: int


def _plan_steps(corners: np.ndarray) -> _Steps:
    """How many ways each triangle must be split to get under `SUBDIVIDE_M`.

    Separate from `_subdivide` because the answer also sizes the work: `_batches`
    needs it before any piece exists.

    ⚠️ **Returns how many triangles the cap held back, because that is this
    stage's own over-blocking and nothing used to say so.** A triangle spanning
    more than `MAX_SUBDIVISIONS * SUBDIVIDE_M` = 16 m in plan keeps pieces wider
    than a cell, and `_emit` then rasterises each piece's plan box carrying the
    piece's *whole* height range — so a large sloped face blocks carriageway it
    is nowhere near. Hero meshes are where this bites, their triangles being the
    region's largest, and `Q51`'s one edge where this stage is the *more*
    pessimistic of the two instruments — `e702` EXPO DRIVE CENTRAL, 1.25 m here
    against the grader's 3.41 m — is `LANDMARK`-blocked. Counted, not fixed by
    raising the cap: the cap is what bounds `PIECE_BUDGET`'s worst case, and a
    number in the log is what lets the next reader tell a wall from a smear.
    """
    plan = corners[:, :, [0, 2]]
    span = plan.max(axis=1) - plan.min(axis=1)
    want = np.ceil(span.max(axis=1) / SUBDIVIDE_M)
    # Counted from what was *wanted*, not from the clipped result: a triangle
    # legitimately needing exactly `MAX_SUBDIVISIONS` is not one the cap held back.
    return _Steps(
        np.clip(want, 1, MAX_SUBDIVISIONS).astype(np.int64),
        int((want > MAX_SUBDIVISIONS).sum()),
    )


def _batches(steps: np.ndarray) -> list[tuple[int, int]]:
    """Runs of triangles whose pieces together stay under `PIECE_BUDGET`.

    Contiguous slices rather than a re-ordering, so the arrays stay views and a
    batch costs nothing to take. A single triangle can never exceed the budget on
    its own — `MAX_SUBDIVISIONS` caps it at 1,024 pieces.
    """
    load = np.cumsum(steps**2)
    if not len(load) or load[-1] <= PIECE_BUDGET:
        return [(0, len(steps))]
    marks = np.arange(PIECE_BUDGET, int(load[-1]) + PIECE_BUDGET, PIECE_BUDGET)
    ends = np.unique(np.clip(np.searchsorted(load, marks) + 1, 1, len(steps)))
    return list(zip(np.concatenate([[0], ends[:-1]]), ends, strict=True))


def _subdivide(corners: np.ndarray, steps: np.ndarray) -> np.ndarray:
    """Triangles split until each is at most `SUBDIVIDE_M` across in plan.

    `corners` is `(m, 3, 3)`. Returns `(k, 3, 3)`, `k >= m`. Split by *plan*
    extent — see the module header for why area would be the wrong measure.
    """
    pieces: list[np.ndarray] = []
    for step in np.unique(steps):
        chosen = corners[steps == step]
        if step == 1:
            pieces.append(chosen)
            continue
        # One barycentric lattice serves the whole group, which is what keeps
        # this a handful of array operations rather than a loop over triangles.
        weights = _lattice(int(step))
        # (group, cell, corner) x (corner, xyz) -> (group, cell, xyz), then the
        # three corners of each cell are already the three lattice rows.
        #
        # `optimize=True` is not a micro-tune: without it `einsum` runs its own
        # naive C loop, and with it the contraction goes through `tensordot` and
        # so through BLAS. 41.8 ms -> 1.2 ms on one group of 500 at 32 steps, and
        # this was 30% of the whole stage.
        points = np.einsum("kj,mjc->mkc", weights, chosen, optimize=True)
        pieces.append(points.reshape(-1, 3, 3))
    return np.concatenate(pieces) if pieces else corners[:0]


@lru_cache(maxsize=MAX_SUBDIVISIONS + 1)
def _lattice(step: int) -> np.ndarray:
    """Barycentric weights for the corners of every cell of a subdivided triangle.

    Returns `(3 * cells, 3)` reshaped by the caller into `(cells, 3, 3)` corner
    weights: `step ** 2` cells, upward and downward pointing.

    Cached, because there are only `MAX_SUBDIVISIONS` of these in the whole run
    and this was rebuilding them per mesh — 1,649 calls and 1.75 M `_weights`
    calls over one region, for 32 distinct answers. The result is read-only by
    convention: `einsum` never writes to it.
    """
    rows: list[tuple[float, float, float]] = []
    scale = 1.0 / step
    for i in range(step):
        for j in range(step - i):
            a = (i * scale, j * scale)
            rows.extend(
                [
                    _weights(a[0], a[1]),
                    _weights(a[0] + scale, a[1]),
                    _weights(a[0], a[1] + scale),
                ]
            )
            if i + j < step - 1:
                rows.extend(
                    [
                        _weights(a[0] + scale, a[1]),
                        _weights(a[0] + scale, a[1] + scale),
                        _weights(a[0], a[1] + scale),
                    ]
                )
    return np.asarray(rows, dtype=np.float64)


def _weights(u: float, v: float) -> tuple[float, float, float]:
    return (1.0 - u - v, u, v)


def _cell(values: np.ndarray) -> np.ndarray:
    return np.floor(values / CELL_M).astype(np.int64)


def _key(cx: np.ndarray, cz: np.ndarray) -> np.ndarray:
    """One integer per plan cell. The region is ~1.7 km, so the stride is ample."""
    return cx * 100_000 + cz


class _Sections:
    """The cross-section samples, indexed by plan cell for the occupier sweep."""

    def __init__(self, corridor: Corridor) -> None:
        self.band_low, self.band_high = corridor.band()
        keys = _key(_cell(corridor.x), _cell(corridor.z))
        self.order = np.argsort(keys, kind="stable")
        sorted_keys = keys[self.order]
        self.unique, starts, counts = np.unique(sorted_keys, return_index=True, return_counts=True)
        self.starts = starts
        self.counts = counts
        self.depth = int(counts.max())
        self.low_x, self.high_x = float(corridor.x.min()), float(corridor.x.max())
        self.low_z, self.high_z = float(corridor.z.min()), float(corridor.z.max())
        self.low_y = float(self.band_low.min())
        self.high_y = float(self.band_high.max())
        self.blocked = np.zeros(len(corridor), dtype=bool)

        # A coarse map of where any carriageway is, as a summed-area table, so
        # the prune below can ask "does this triangle's plan box touch any road"
        # in constant time per triangle rather than by rasterising it.
        #
        # ⚠️ Built from the very samples the survey then consumes, and that is
        # structural rather than tidy. `Q19` records a prune whose superset
        # property had decayed into a convention: derive this grid from anything
        # else — the graph, the surface mesh, a bounding box — and a change to
        # the walk silently prunes away carriageway the survey still asks about,
        # and every one of those samples reads clear.
        self.coarse_x = np.floor(corridor.x / COARSE_M).astype(np.int64)
        self.coarse_z = np.floor(corridor.z / COARSE_M).astype(np.int64)
        self.origin_x = int(self.coarse_x.min())
        self.origin_z = int(self.coarse_z.min())
        columns = int(self.coarse_x.max()) - self.origin_x + 1
        rows = int(self.coarse_z.max()) - self.origin_z + 1
        grid = np.zeros((columns, rows), dtype=np.int32)
        grid[self.coarse_x - self.origin_x, self.coarse_z - self.origin_z] = 1
        self.integral = np.pad(grid.cumsum(axis=0).cumsum(axis=1), ((1, 0), (1, 0)))
        self.columns = columns
        self.rows = rows

    def near(self, plan_low: np.ndarray, plan_high: np.ndarray) -> np.ndarray:
        """Which plan boxes cover at least one coarse cell holding carriageway.

        A box test, so it admits triangles that only *nearly* touch a road — the
        direction that costs time rather than answers.
        """
        low_x = np.clip(
            np.floor(plan_low[:, 0] / COARSE_M).astype(np.int64) - self.origin_x, 0, self.columns
        )
        low_z = np.clip(
            np.floor(plan_low[:, 1] / COARSE_M).astype(np.int64) - self.origin_z, 0, self.rows
        )
        high_x = np.clip(
            np.floor(plan_high[:, 0] / COARSE_M).astype(np.int64) - self.origin_x + 1,
            0,
            self.columns,
        )
        high_z = np.clip(
            np.floor(plan_high[:, 1] / COARSE_M).astype(np.int64) - self.origin_z + 1, 0, self.rows
        )
        covered = (
            self.integral[high_x, high_z]
            - self.integral[low_x, high_z]
            - self.integral[high_x, low_z]
            + self.integral[low_x, low_z]
        )
        return covered > 0

    def mark(self, keys: np.ndarray, low: np.ndarray, high: np.ndarray) -> None:
        """Block every sample in `keys`' cells that these height ranges reach."""
        slot = np.searchsorted(self.unique, keys)
        np.clip(slot, 0, len(self.unique) - 1, out=slot)
        hit = self.unique[slot] == keys
        if not hit.any():
            return
        slot, low, high = slot[hit], low[hit], high[hit]
        # One vectorised pass per occupancy depth rather than a loop over cells:
        # a cell holds a handful of samples, so this is a handful of sweeps over
        # the whole record set instead of a Python iteration per record.
        for step in range(self.depth):
            live = step < self.counts[slot]
            if not live.any():
                break
            index = self.order[self.starts[slot[live]] + step]
            reaches = (low[live] <= self.band_high[index]) & (high[live] >= self.band_low[index])
            self.blocked[index[reaches]] = True


def _emit(sections: _Sections, corners: np.ndarray) -> None:
    """Record every plan cell each piece covers, with the piece's height range."""
    plan = corners[:, :, [0, 2]]
    low = plan.min(axis=1)
    high = plan.max(axis=1)
    cx0, cz0 = _cell(low[:, 0]), _cell(low[:, 1])
    cx1, cz1 = _cell(high[:, 0]), _cell(high[:, 1])

    across = (cx1 - cx0 + 1).astype(np.int64)
    down = (cz1 - cz0 + 1).astype(np.int64)
    cells = across * down
    # Rasterised in full rather than by the box's four corners: the subdivision
    # cap can leave a piece wider than a cell, and a corner-only emission would
    # then step straight over the cells in between — under-reporting blockage,
    # which is the direction that fails silently.
    piece, within = _spread(cells)
    stride = across[piece]
    keys = _key(cx0[piece] + within % stride, cz0[piece] + within // stride)
    heights = corners[:, :, 1]
    sections.mark(keys, heights.min(axis=1)[piece], heights.max(axis=1)[piece])


def occupy(
    sections: _Sections, meshes: list[gltf.MeshData], ground: tuple, jitter: float
) -> _Occupancy:
    """Block every cross-section sample an occupier's geometry stands over."""
    triangles = pieces = clipped = 0
    for mesh in meshes:
        corners = mesh.positions[mesh.triangles]
        if mesh.colours is not None:
            # The ground is excluded because it is `Q24`'s question, graded by
            # `tools/ground_clearance.py` — a road that follows a cross-slope
            # would otherwise read as a road with a wall down one side. A
            # triangle counts as ground only when all three of its vertices do,
            # so the seam between the ground and anything standing on it stays
            # with the thing standing on it.
            is_ground = wears(mesh.colours, ground, jitter)
            corners = corners[~is_ground[mesh.triangles].all(axis=1)]

        # Two prunes. A triangle wholly above or below every band in the region
        # cannot reach any sample, and neither can one whose plan box covers no
        # carriageway. The height test is applied first — it is a comparison
        # against two scalars where the other is four gathers — but both read
        # the same plan box, so it saves work rather than building.
        plan_low = corners[:, :, [0, 2]].min(axis=1)
        plan_high = corners[:, :, [0, 2]].max(axis=1)
        height = corners[:, :, 1]
        near = (height.max(axis=1) >= sections.low_y) & (height.min(axis=1) <= sections.high_y)
        near[near] = sections.near(plan_low[near], plan_high[near])
        corners = corners[near]
        if not len(corners):
            continue
        triangles += len(corners)

        # In batches, so one hero mesh cannot decide the pipeline's peak memory.
        steps, held = _plan_steps(corners)
        clipped += held
        for start, end in _batches(steps):
            split = _subdivide(corners[start:end], steps[start:end])
            pieces += len(split)
            _emit(sections, split)
    return _Occupancy(triangles, pieces, clipped)
