"""Kerbs another ribbon buries: `_Occluders` and `_hide_buried_kerbs`.

Moved verbatim out of `surface.py` (`Q319`), which still offers what others import from it.
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np

from pipeline.geometry import inside_polygon
from pipeline.kerbside import NEARSIDE, OFFSIDE
from pipeline.polyline import plan_lengths, true_runs
from pipeline.surface_codec import _OVERLAP_CELL_M
from pipeline.surface_model import _Cap, _Edge
from pipeline.surface_report import SurfaceReport


def _cells(low: np.ndarray, high: np.ndarray, level: int) -> list[tuple[int, int, int]]:
    """Grid cells a plan bounding box touches, keyed by elevation level too.

    A flyover and the street under it share plan and nothing else, so the level
    belongs in the key: without it every deck would be asked to occlude the
    kerbs of the road it flies over.
    """
    lo = np.floor(low / _OVERLAP_CELL_M).astype(int)
    hi = np.floor(high / _OVERLAP_CELL_M).astype(int)
    return [(level, x, z) for x in range(lo[0], hi[0] + 1) for z in range(lo[1], hi[1] + 1)]


class _Occluders:
    """Every piece of road that might already cover a kerb, bucketed by plan cell.

    A uniform grid rather than a tree: the ribbons are all of a similar size and
    the region is small, so bucketing by bounding box is enough to turn an
    every-pair test into an every-neighbour one. Polygons are held by reference,
    and a cell holds keys rather than arrays so a candidate found through three
    shared cells is still only tested once.
    """

    def __init__(self) -> None:
        self._plans: list[np.ndarray] = []
        self._low: list[np.ndarray] = []
        self._high: list[np.ndarray] = []
        self._index: dict[tuple[int, int, int], list[int]] = defaultdict(list)

    def add(self, plan: np.ndarray, level: int) -> int:
        low, high = plan.min(axis=0), plan.max(axis=0)
        key = len(self._plans)
        self._plans.append(plan)
        self._low.append(low)
        self._high.append(high)
        for cell in _cells(low, high, level):
            self._index[cell].append(key)
        return key

    def cover(self, points: np.ndarray, level: int, *, ignoring: int) -> np.ndarray:
        """Which of these plan points some polygon other than `ignoring` contains.

        Cells come from the *query's* own box, not from whatever box `ignoring`
        was added with. The two differ by a kerb width here, and asking the
        wrong one would silently miss a neighbour lying just past the edge of
        the ribbon's own extent.
        """
        low, high = points.min(axis=0), points.max(axis=0)
        near = {key for cell in _cells(low, high, level) for key in self._index[cell]}
        near.discard(ignoring)

        covered = np.zeros(len(points), dtype=bool)
        for key in near:
            # Six comparisons, and on Wan Chai they reject 65% of the candidates
            # before the crossing-number sweep that would otherwise dominate.
            if (self._low[key] > high).any() or (self._high[key] < low).any():
                continue
            covered |= inside_polygon(points, self._plans[key])
        return covered


def _hide_buried_kerbs(edges: list[_Edge], caps: list[_Cap], report: SurfaceReport) -> None:
    """Drop the kerb wherever another piece of road has already covered it.

    Each edge is extruded on its own account, so an opposed carriageway pair
    gets four kerbs rather than two — and `hong_kong.yaml` picked its 1.6x
    widening *because* those pairs then overlap "into a single continuous
    surface". The tarmac merges; the kerbs come along uninvited and end up as a
    0.5 m strip of pale concrete standing 0.15 m proud in the middle of a road
    that looks like one road. 33 km of it in Wan Chai, most of it on GLOUCESTER,
    VICTORIA PARK, HENNESSY and LOCKHART. It is not cosmetic: the mesh ships as
    one trimesh collider, `handling.tres` allows 0.18 m of suspension travel,
    and the region's own kerb spends 83% of it in a single step.

    The test is the **outer** lip, not the kerb line: a kerb whose far edge is
    still inside a neighbour is wholly swallowed, while one the neighbour merely
    reaches into is a real boundary between two surfaces and stays. That is what
    keeps this from eating the kerb every time two ribbons touch at a junction.

    Nothing is deleted from the carriageway — only the kerb stops being drawn,
    so the road under it is unchanged and no collider gains a hole.
    """
    occluders = _Occluders()
    own: dict[int, int] = {}
    for position, edge in enumerate(edges):
        if edge.left is None or edge.right is None:
            continue
        own[position] = occluders.add(np.vstack([edge.left, edge.right[::-1]]), edge.level)
    for cap in caps:
        occluders.add(cap.ring[:, [0, 2]], cap.level)

    for position, edge in enumerate(edges):
        if position not in own or edge.territory:
            continue
        edge.kerb_left = _surviving_kerb(edge, edge.lip_left, occluders, own[position], report)
        edge.kerb_right = _surviving_kerb(edge, edge.lip_right, occluders, own[position], report)


def _surviving_kerb(
    edge: _Edge,
    lip: np.ndarray | None,
    occluders: _Occluders,
    key: int,
    report: SurfaceReport,
) -> np.ndarray | None:
    """One side's per-segment mask: whether that quad of kerb is still an edge."""
    if lip is None:
        return None
    # The middle of each quad the kerb is drawn as, not its stations. A station
    # sits exactly on a neighbour's boundary whenever two arms meet end-on at a
    # junction — every arm of a plain crossroads does — and a crossing-number
    # test counts a boundary point as inside. One such touch would take the
    # whole kerb of a two-station edge.
    middle = 0.5 * (lip[:-1] + lip[1:])
    buried = occluders.cover(middle, edge.level, ignoring=key)
    # Along the kerb, not along the centreline it was offset from: on a bend the
    # outer lip is the longer of the two, and the field is called kerb metres.
    report.buried_kerb_m += float(np.linalg.norm(np.diff(lip, axis=0), axis=1)[buried].sum())
    return ~buried


def _record_hidden_kerbs(published: list[dict], edges: list[_Edge], report: SurfaceReport) -> None:
    """Where each ribbon draws no kerb, in ribbon metres, per side (`P3-19`).

    `_hide_buried_kerbs` already decides this — per quad, against every other
    ribbon and cap in the region — and until now only the *total* survived, as
    `buried_kerb_m`. `P3-19` needs the positions: a pedestrian railing joined
    to a kerb that is buried under the opposing carriageway is a fence drawn
    down the middle of merged tarmac, and **11.1% of the region's railing
    metres join to exactly that**.

    ⚠️ **Published rather than recomputed downstream**, the rule `arrows.py`
    states for the drawn half-width: coverage is a question about every other
    ribbon *and* about the junction caps, and a second implementation of it in
    another stage would disagree near the caps and tell nobody which answer was
    right (`Q56`).

    ⚠️ **Ribbon metres, not published-polyline metres.** Zero is the trimmed
    start, because that is the frame the mask itself lives in — a consumer
    holding a distance along `roadgraph.json`'s polyline subtracts `trim_m[0]`.
    Edges that draw nothing, and sides that are wholly drawn, are simply absent.
    """
    for entry, edge in zip(published, edges, strict=True):
        if edge.ribbon is None or len(edge.ribbon) < 2:
            continue
        along = plan_lengths(edge.ribbon)
        hidden = {
            side: [
                # `stop` is exclusive, the half-open station range `_runs`
                # publishes and `_draw_edge` slices with.
                [round(float(along[start]), 3), round(float(along[stop - 1]), 3)]
                for start, stop in _runs(~mask)
            ]
            for side, mask in ((NEARSIDE, edge.kerb_left), (OFFSIDE, edge.kerb_right))
            if mask is not None
        }
        # Only the edges with something to say. A side that is wholly drawn
        # contributes an empty list and a whole edge of them contributes
        # nothing, which keeps this out of the 737 entries it has no news for.
        if any(hidden.values()):
            report.kerb_hidden_m[int(entry["id"])] = {
                side: ranges for side, ranges in hidden.items() if ranges
            }


def _runs(keep: np.ndarray) -> list[tuple[int, int]]:
    """Station ranges for each run of consecutive kept segments.

    `keep` carries one flag per quad, so a run of `n` of them is a strip over
    `n + 1` stations and can never be too short to draw. A kerb that survives in
    pieces is drawn as pieces: the cut ends leave the riser open, which is
    invisible and unreachable, since whatever buried the kerb still lies over it.
    """
    return [(start, stop + 1) for start, stop in true_runs(keep)]
