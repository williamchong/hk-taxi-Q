"""The pools of light under lamp columns the lamps stage refused (`Q344`).

A refusal is about where a COLUMN may stand; the light was going with it. Each
entry here is the stand the column would have had, so the game hangs the pool
off the same lantern and draws nothing.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Protocol

import numpy as np

from pipeline.config import Lamps
from pipeline.placements import Placement, placement
from pipeline.polyline import bearing_deg
from pipeline.trees import Faces

# `lamps_placements.json`'s own key beside `placements`; `lamp_pools.gd`'s
# `POOLS_KEY` is the reader.
POOLS_KEY = "pools"


@dataclass(frozen=True)
class Unstood:
    """A refused column's stand, kept for its pool of light.

    Where each comes from, in `lamps.build_region`: `over_shift` at the point
    surveyed (the move was the refusal, not the place); `in_carriageway` at the
    registered one; `under_structure` there too, at the `height_m` that fits, so
    the street is lit and not the deck over it; `too_far` on `open_ground`, its
    arm toward the nearest street. `height_m` is `None` for a full column.
    """

    kind: str
    x: float
    z: float
    y: float
    arm: np.ndarray
    height_m: float | None = None


def open_ground(ground: Faces, structure: Faces, x: float, z: float) -> float | None:
    """The drawn ground's height at a point nothing is drawn over, or `None`.

    For a lamp with no host edge to take a height from: under a roof or a deck
    the height is a guess, and the pool would light a wall from inside.
    """
    floor = ground.heights(x, z)
    if not len(floor) or np.any(structure.heights(x, z) > floor.max()):
        return None
    return float(floor.max())


class Column(Protocol):
    """A column's stand, drawn (`lamps._Placed`) or not (`Unstood`)."""

    kind: str
    x: float
    z: float
    y: float
    arm: np.ndarray
    height_m: float | None


def stand(post: Column, column_height_m: float) -> Placement:
    """Where a column stands, or would have; `scale` only on one stood shorter.

    One statement for the columns and the pools, so a pool hangs where its
    column's lantern would have.
    """
    short = post.height_m is not None and 0.0 < post.height_m < column_height_m
    return placement(
        post.kind,
        (post.x, post.y, post.z),
        bearing_deg(post.arm),
        scale=(1.0, (post.height_m or 0.0) / column_height_m, 1.0) if short else None,
    )


def under_soffit(post: Unstood, structure: Faces, spec: Lamps) -> Unstood:
    """`post` at the height that fits under what is drawn over it.

    The refusals before `lamps.build_region`'s own soffit test never met it, and
    a full-height pool under a flyover would light the deck from above.
    """
    if post.height_m is not None:
        return post
    over = structure.heights(post.x, post.z)
    low, high = post.y + spec.overhead_clear_m, post.y + spec.column_height_m
    inside = over[(over > low) & (over < high)]
    if not len(inside):
        return post
    return replace(post, height_m=float(inside.min()) - post.y - spec.soffit_gap_m)


def stands(
    unlit: list[Unstood], columns: Sequence[Column], structure: Faces, spec: Lamps
) -> tuple[list[Placement], int]:
    """The pools' stands, and how many were dropped as already lit.

    `columns` are the columns that stand. A pool within `spec.merge_m` of one,
    or of an earlier pool, is dropped. So is one of a kind no column was drawn
    in: the pool hangs off the library mesh's lantern.
    """
    drawn_kinds = {column.kind for column in columns}
    lit = [(column.x, column.z) for column in columns]
    pools: list[Placement] = []
    merged = 0
    for post in unlit:
        if post.kind not in drawn_kinds:
            continue
        if any(math.hypot(x - post.x, z - post.z) <= spec.merge_m for x, z in lit):
            merged += 1
            continue
        lit.append((post.x, post.z))
        pools.append(stand(under_soffit(post, structure, spec), spec.column_height_m))
    return pools, merged
