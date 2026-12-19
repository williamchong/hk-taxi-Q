"""`fence:`.

One of `pipeline.config`'s blocks (`P3-35f`, `Q133`, `Q319`) — moved whole out of
`config_blocks/roads.py`, which re-exports every name here, as `pipeline.config` does.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pipeline.config_blocks.base import _elevation_level_int, _measures, _thresholds


@dataclass(frozen=True)
class Fence:
    """How `pipeline/fence.py` stands barriers at the mouths it closes (`P3-29`).

    ⚠️ **Both values are authored, and there is no sheet to cite.** Nothing
    published says where a road closure should be — the government draws the
    carriageway, not the works — so what these answer to is the acceptance
    criterion instead: *legible before it is hit at driving speed from every
    approach*.

    ⚠️ **Absent, no barrier is placed and the fenced set is still published**, so
    a build with no dressing is distinguishable from one whose fence found
    nothing to close. `Q19` forbids shipping the first: a refusal the player
    cannot see is the defect the fence exists to fix.
    """

    # How far into the closed street the barrier stands, measured from the node.
    # ⚠️ Not zero: a barrier *on* the node stands in the junction the street is
    # entered from and blocks every other arm of it.
    inset_m: float
    # Width of one standard barrier unit, spanned in a row across the mouth.
    # 🔴 **Must match `tools/make_barrier.py`'s `UNIT_WIDTH_M`**, which is the
    # width the committed prop is actually authored at — a mismatch tiles the
    # row at the wrong pitch and either gaps it or overlaps it, and both render
    # as a barrier. `etl/tests/test_fence.py` binds the two.
    unit_width_m: float
    # Elevation levels whose touchdowns onto the open network are closed
    # (`Q103`). Empty leaves them open, which is the pre-`Q103` behaviour.
    #
    # 🔴 **A SECOND POPULATION, and not a second bar** — `pipeline/fence.py`'s
    # module docstring carries the argument, and `hong_kong.yaml` carries it for
    # whoever sets the value. In short: these edges are closed because nothing
    # *grades* them, never because they are narrow, so they may never join
    # `fenced_edges`.
    #
    # ⚠️ **Level 0 is refused rather than ignored.** It names the open network
    # itself, so admitting it would fence every junction in the region — the
    # one value here whose mistake is catastrophic rather than inert.
    touchdown_levels: tuple[int, ...]
    # How near the region's own rectangle an open dead end must lie to be read
    # as a street the clip cut, and closed there (`Q143`). `None` closes none,
    # which is the pre-`Q143` build exactly.
    #
    # 🔴 **A THIRD POPULATION, and again not a bar.** These ends are neither
    # narrow nor ungraded: the road stops where the region does, and past the
    # line there is no tile to stand on. A node that any `foreign_edges` run
    # touches is the neighbour's way in and is never closed — that is what
    # "not yet connected to another region" means here, read off the graph.
    clipped_within_m: float | None


def _fence(body: Any, where: str) -> Fence | None:
    """The optional barrier-placement block (`P3-29`, `Q103`, `Q143`)."""
    if body is None:
        return None
    if not isinstance(body, dict):
        raise ValueError(f"{where} must be a mapping, got {body!r}")

    # Lifted out before `_thresholds`, which is a closed key set over *measures*
    # and would refuse a list. The closure still holds: anything else unknown
    # reaches `_thresholds` and is rejected there.
    levels = _touchdown_levels(body.get("touchdown_levels"), f"{where}:touchdown_levels")
    # Lifted out too, because it is optional and `_thresholds` requires every
    # name it is handed. Absent is a real state (nothing clipped is closed).
    within = _clipped_within(body.get("clipped_within_m"), where)
    lifted = ("touchdown_levels", "clipped_within_m")
    measures = {key: value for key, value in body.items() if key not in lifted}
    values = _thresholds(measures, where, positive=("inset_m", "unit_width_m"), signed=())
    return Fence(touchdown_levels=levels, clipped_within_m=within, **values)


def _clipped_within(body: Any, where: str) -> float | None:
    """The optional reach of the clipped-end closure (`Q143`).

    Zero is refused as degenerate rather than read as "off": the clip puts a
    node *on* the line to float epsilon, so a zero reach would close nothing
    and say it was on — and absent already means off.
    """
    if body is None:
        return None
    name = "clipped_within_m"
    return _measures({name: body}, where, (name,), positive=True)[name]


def _touchdown_levels(body: Any, where: str) -> tuple[int, ...]:
    """Which off-grade levels get their touchdowns closed (`Q103`).

    Absent is the pre-`Q103` state — nothing off-grade is closed — rather than a
    default, because closing a touchdown is a decision about what the slice
    ships and not a threshold to tune.
    """
    if body is None:
        return ()
    if not isinstance(body, list):
        raise ValueError(f"{where} must be a list of elevation levels, got {body!r}")
    if not body:
        # An empty list reads as "close nothing" and so does an absent key;
        # two spellings of one state is one of them meaning nothing.
        raise ValueError(f"{where} is empty; leave the key out instead")

    levels: list[int] = []
    for index, value in enumerate(body):
        value = _elevation_level_int(value, where, index)
        if value == 0:
            raise ValueError(
                f"{where} names level 0, which is the open network itself — "
                "closing its touchdowns would fence every junction in the region"
            )
        if value in levels:
            raise ValueError(f"{where} names level {value} twice")
        levels.append(value)
    return tuple(sorted(levels))
