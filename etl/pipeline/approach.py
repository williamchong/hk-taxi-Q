"""A tunnel's open approach, cut off the bore and drawn as the street it is (`Q359`).

The publisher marks a tunnel feature below ground for its whole length, the
cutting that leads down to its portal included. A bore the region holds one
mouth of stays shut (`Q21`) and rides the level's flat offset under the
terrain, so over an open cutting the road was drawn 8 m under the cutting's
own floor: the survey's ground shows a trench off the street with no road in
it, and a car that drives in is in a pit.

The survey says where the roof begins. Walking in from the mouth, the ground
is the cutting's floor until it stands up the headwall, a rise no road makes
in one station. The run is cut a little short of that foot: what is before
the cut is a street at grade, drawn, measured and driven as one, and what is
after it is the bore, which keeps its level and is closed by the fence at the
cut as at any other tunnel end. The street leads only to that row, so it is
published `closed`: the player drives it and no traffic is sent down it. The
bore's first metres, between the cut and the headwall, are open ground too
and follow it, so the fence's row stands on the floor in front of the wall
and never inside it.

A bore whose roof begins at its mouth has no approach: CROSS HARBOUR TUNNEL's
ground stands 5.3 m up one station in. Nor has one the survey shows no cutting
for, the Central-Wan Chai Bypass's two other ends.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, NamedTuple

import numpy as np

from pipeline.polyline import plan_lengths_2d
from pipeline.road_model import _Pending, resample

if TYPE_CHECKING:
    from pipeline.config_blocks.roads import Approach
    from pipeline.terrain import HeightField


class Cut(NamedTuple):
    """One run cut at its portal, both parts walking in from the mouth: the
    street as far as the cut, the bore from it, and how much of the bore's
    start is open ground in front of the headwall."""

    street: np.ndarray
    bore: np.ndarray
    open_m: float


def open_reach(plan: np.ndarray, ground: HeightField, spec: Approach) -> float | None:
    """How far along `plan`, from its first vertex, the ground is an open
    cutting's floor: the distance to the foot of the first headwall, or `None`
    where the ground never stands up one or the survey has a hole before it."""
    dense = resample(plan, spec.resample_m)
    y = ground.sample(dense[:, 0], dense[:, 1])
    along = plan_lengths_2d(dense)
    if not np.isfinite(y[0]):
        return None
    for at in range(1, len(dense)):
        if not np.isfinite(y[at]):
            return None
        # Over two stations' length, since a station can land on the wall's
        # own face; by length, since the line's own vertices stand closer.
        back = int(np.searchsorted(along, along[at] - 2.0 * spec.resample_m))
        if y[at] - y[min(back, at - 1) : at].min() < spec.roof_rise_m:
            continue
        foot = at - 1
        while foot > 0 and y[foot] > y[foot - 1]:
            foot -= 1
        return float(along[foot])
    return None


def cut(plan: np.ndarray, ground: HeightField, spec: Approach) -> Cut | None:
    """`plan`, walking in from a mouth, cut where its open approach ends."""
    reach = open_reach(plan, ground, spec)
    if reach is None or reach - spec.barrier_room_m < spec.min_open_m:
        return None
    street, rest = _split(plan, reach - spec.barrier_room_m)
    # A vertex at the headwall's foot, so the bore turns down under the roof
    # there and not from the cut.
    foot, under = _split(rest, spec.barrier_room_m)
    # Measured, since `_split` takes a vertex a millimetre off for the foot.
    return Cut(street, np.vstack([foot, under[1:]]), float(plan_lengths_2d(foot)[-1]))


def _split(plan: np.ndarray, at_m: float) -> tuple[np.ndarray, np.ndarray]:
    """`plan` as two lines meeting at `at_m` along it, strictly inside it."""
    along = plan_lengths_2d(plan)
    # On a vertex within a millimetre of the cut, so no part gains a second
    # vertex beside one it has.
    near = int(np.abs(along - at_m).argmin())
    if abs(along[near] - at_m) < 1e-3:
        return plan[: near + 1], plan[near:]
    after = int(np.searchsorted(along, at_m))
    share = (at_m - along[after - 1]) / (along[after] - along[after - 1])
    point = plan[after - 1] + share * (plan[after] - plan[after - 1])
    return np.vstack([plan[:after], point]), np.vstack([point, plan[after:]])


def follow_floor(
    polyline: list[tuple[float, float, float]],
    ground: HeightField,
    *,
    at_start: bool,
    open_m: float,
    lift_m: float,
) -> list[tuple[float, float, float]]:
    """A bore's polyline with the stations of its open start on the ground.

    `at_start` says which end the cut is at. A station the survey has no
    ground under keeps the level's offset.
    """
    line = polyline if at_start else polyline[::-1]
    plan = np.asarray(line)[:, [0, 2]]
    # A hair over, so the vertex `cut` stood at the foot is taken.
    count = int((plan_lengths_2d(plan) <= open_m + 1e-6).sum())
    floor = ground.sample(plan[:count, 0], plan[:count, 1])
    out = [
        (x, float(height) + lift_m, z) if np.isfinite(height) else (x, y, z)
        for (x, y, z), height in zip(line[:count], floor, strict=True)
    ] + line[count:]
    return out if at_start else out[::-1]


@dataclass
class Opened:
    """What `cut_off` did: the id of each street it cut off a bore, and for
    each bore cut, which end the cut is at and how much of it is open."""

    streets: list[int] = field(default_factory=list)
    bores: dict[int, tuple[bool, float]] = field(default_factory=dict)


def cut_off(
    pending: list[_Pending],
    ground: HeightField,
    spec: Approach,
    *,
    at_grade: Callable[[np.ndarray], bool],
    node_for: Callable[[np.ndarray], int],
    foreign_of: Callable[[np.ndarray], str | None],
    runs_of: Mapping[int, int],
) -> Opened:
    """Cut the open approach off every road below ground that has one.

    Edits `pending` in place. A bore keeps its id, its run and the far part of
    its line, and ends at a new node at the cut. The street is appended, so no
    other edge's id moves; it is a second run of the same feature, numbered
    past the runs the clip made of it (`runs_of`), which two regions reading
    one feature count alike.

    `at_grade` says whether a street ends at a point. It is asked of the plan
    and not of `pending`, because the street at a mouth across the line is
    wholly the neighbour's and was never kept, and both regions must cut the
    road they share at the same place. A bore with a street at both ends is
    `Q351`'s and is left whole. `foreign_of` names the neighbour a part
    starting at a point is owned by, or `None` for this region.
    """
    opened = Opened()
    for index in range(len(pending)):
        edge, plan = pending[index].edge, pending[index].plan
        at_start, at_end = at_grade(plan[0]), at_grade(plan[-1])
        if edge.elevation_level >= 0 or at_start == at_end:
            continue
        found = cut(plan if at_start else plan[::-1], ground, spec)
        if found is None:
            continue
        street = found.street if at_start else found.street[::-1]
        bore = found.bore if at_start else found.bore[::-1]
        portal = node_for(found.bore[0])
        bore_nodes = (portal, edge.to_node) if at_start else (edge.from_node, portal)
        street_nodes = (edge.from_node, portal) if at_start else (portal, edge.to_node)
        pending[index] = _Pending(
            edge=replace(
                edge,
                foreign=foreign_of(bore[0]),
                from_node=bore_nodes[0],
                to_node=bore_nodes[1],
            ),
            plan=bore,
        )
        opened.streets.append(len(pending))
        opened.bores[edge.id] = (at_start, found.open_m)
        pending.append(
            _Pending(
                edge=replace(
                    edge,
                    id=len(pending),
                    run=runs_of[edge.source_id] + edge.run,
                    elevation_level=0,
                    closed=True,
                    foreign=foreign_of(street[0]),
                    from_node=street_nodes[0],
                    to_node=street_nodes[1],
                ),
                plan=street,
            )
        )
    return opened
