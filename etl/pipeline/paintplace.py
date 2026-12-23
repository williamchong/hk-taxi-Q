"""What the paint layers share: a published point in game plan, a published
bearing, and a polygon laid on the drawn road (`Q345`).

Moved verbatim out of `boxjunctions.py` (`place`, there `_place`),
`crossings.py` (`plan_of`, there `_plan`) and `stopmarks.py` (`bearing_of`,
there `_bearing`), which `crossings`, `stopmarks` and `roadtext` each imported
from the stage that happened to write it first. One copy, as before, and no
stage imports another for it.
"""

from __future__ import annotations

from typing import Protocol

import numpy as np

from pipeline.config import GameTransform
from pipeline.drawnsurface import DrawnSurface
from pipeline.meshbuild import PolygonBuilder


class PlaceCounters(Protocol):
    """What `place` books on a layer's report: `BoxJunctionReport` says what each
    counter can see."""

    polygons_placed: int
    polygons_split: int
    pieces_placed: int
    vertices_drawn: int
    vertices_over_cap: int
    over_cap_rise_m: list[float]
    vertices_over_void: int
    void_reach_m: list[float]


def plan_of(transform: GameTransform, points: np.ndarray) -> np.ndarray:
    x, _, z = transform.to_game(points[:, 0], points[:, 1])
    return np.column_stack([x, z])


def bearing_of(value: object) -> float | None:
    """A published angle, or None where it is null or not a number."""
    try:
        bearing = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return bearing if np.isfinite(bearing) else None


def place(
    builder: PolygonBuilder,
    drawn: DrawnSurface,
    polygon: np.ndarray,
    lift_m: float,
    report: PlaceCounters,
    thin_m: float = 0.0,
) -> list[float]:
    """One polygon onto the road under it, each vertex at its own drawn height.

    Returns the road heights so the caller can publish their spread. The
    polygon goes down as one or more convex pieces, cut where the road folds.
    ⚠️ The join is per vertex on purpose — the opposite of `arrows._draw`'s
    host-edge interpolation, for the reason `boxjunctions.py`'s docstring gives: a box
    spans several arms and has no host, so the query *is* the primary join
    rather than a second opinion about one.

    🔴 **`DrawnSurface.height_at` since `Q92`, where this took
    `blended_height`.** The blend was a model of the road; this is the road.
    Measured on the shipped bundle before the change, **2,161 of 9,315 box
    triangles (23.2%) stood below the surface they were painted on**, p90 0.126 m
    against a `lift_m` of 0.012 — the blend follows the arms' centrelines down
    while the junction cap stays on its own fan, and the paint sinks into the
    difference. Nothing in this stage could see it: the mesh is complete in plan
    and wrong in Y, which is the projection `Q91` closed on.

    🔴 **The counters recorded here are the ones that can see the caps stop being
    read** — see `BoxJunctionReport`. There is deliberately **no** counter for
    "placed height minus drawn height": that is `lift_m` by construction, no
    reachable configuration makes it anything else, and it is `Q72`'s tautology
    exactly.
    """
    # 🔴 **Cut along the road's creases first, so that no piece spans a fold**
    # (`Q92`'s chord residue). A vertex on the road is not enough: a flat piece
    # across a fan spoke or a station line chords under it however right its
    # corners are — 10-12 mm at BULLOCK LANE's cap on the shipped bundle. A
    # piece that crosses no crease lies within one cap triangle and one strip
    # triangle, and the higher of two planes is convex, so it stands on or
    # above the road everywhere. `DrawnSurface.split` has the argument.
    sampled = drawn.sampled_pieces(polygon, thin_m=thin_m)
    report.polygons_placed += 1
    report.polygons_split += int(len(sampled) > 1)
    heights: list[float] = []
    for piece, _, drawn_here in sampled:
        report.pieces_placed += 1
        piece_heights = [here.height_m for here in drawn_here]
        for here in drawn_here:
            report.vertices_drawn += 1
            if here.cap_m is not None:
                report.vertices_over_cap += 1
                # Over the strip the cap overlaps, where there is one: a cap
                # over the void between two arms has no ribbon to stand above.
                if here.ribbon_m is not None:
                    report.over_cap_rise_m.append(here.cap_m - here.ribbon_m)
            if here.over_void:
                report.vertices_over_void += 1
                report.void_reach_m.append(here.reach_m)
        builder.polygon(piece, np.asarray(piece_heights) + lift_m)
        heights.extend(piece_heights)
    return heights
