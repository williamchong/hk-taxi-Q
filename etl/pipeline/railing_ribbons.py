"""The published railing lines, and each one registered against the road it lines.

`read_lines` reads the publisher's lines into `Ribbon`s and `ribbons` stations
them on the drawn road's kerbs; `railings.py` assigns and draws them.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from pipeline import gdb
from pipeline.config import Config, GameTransform, Railings
from pipeline.drawnroad import Ribbon as Road
from pipeline.fetch import source_reads
from pipeline.kerbside import NEARSIDE, OFFSIDE
from pipeline.polyline import plan_lengths, plan_lengths_2d
from pipeline.railing_report import RailingReport
from pipeline.surface import (
    dedupe,
    mitres,
    trim,
)

# What `ELEVATION` says when a feature is at grade — the same column, on the
# same geodatabase, that `arrows.py` and `boxjunctions.py` read, and the same
# reading: the column is a structure identifier (`A01`, `A03`) and null is the
# ground. 1,737 of the region's 1,753 railings are null and 16 carry `A01`.
#
# ⚠️ Not config, for `arrows._AT_GRADE`'s stated reason: it is the source's own
# encoding of "no structure", not a threshold anyone may tune.
#
# Public where its two siblings are private, because `tools/railing_error.py`
# has to admit the same features this stage does to grade it, and the
# alternative is a second copy of the publisher's encoding in a file whose
# whole job is to disagree with this one.
AT_GRADE = ("", "none", "null", "<na>")


@dataclass(frozen=True)
class Ribbon:
    """One edge's drawn ribbon, as this stage needs to walk its kerb.

    ⚠️ **Reconstructed with `surface.py`'s own functions, from `surface.py`'s
    own published widths and trims** — `trim`, `dedupe` and `mitres`, in the
    order `surface._shape` calls them. Not re-derived: a second expression for
    the drawn kerb would be a second join in `Q56`'s sense. ⚠️ `boundary`, that
    function's fourth step, is the one left out, and `_sides` says why.
    """

    # The trimmed centreline, `(n, 5)` as `(x, y, z, near kerb, off kerb)` — the
    # two kerbs SIGNED from the centreline, nearside positive, so the road is
    # `[off, near]` and on a symmetric one `off == -near`.
    # 🔴 **The ROAD's running kerb line (`drawnroad.Ribbon.kerb_at`), never
    # `±half` about the centreline (`P3-35d`, `Q133`)**: a level-0 ribbon's rail
    # is its territory, a SHARE (`Q57`), and against the kerb line 16.2% / 10.0%
    # of panels stood in the road. Stationed at the published vertices AND the
    # region's dense kerb stations — a straight street is two vertices, both in
    # junction mouths, and its kerb is not the line between them.
    points: np.ndarray
    # The middle of the road, `(n, 2)` in plan: what a fence FACES. The
    # centreline is not it — on a road lying wholly to one side of its
    # centreline both kerbs are on that side, and the fence between them and
    # the centreline would face away from the traffic.
    middle: np.ndarray
    # The standing line for each class and side, `(n, 2)` in plan — the drawn
    # carriageway edge pushed out by that class's `outset_m`, so the furniture
    # stands behind the kerb strip rather than on the lane. Keyed
    # `[class id][side]`: the classes may stand at different outsets, and
    # precomputing each is three cheap offsets against a per-station
    # recomputation in the inner loop.
    fence: dict[str, dict[str, np.ndarray]]
    # Cumulative plan distance along `points`. **Ribbon metres**: zero is the
    # trimmed start, which is the frame `kerb_hidden_m` is published in.
    along: np.ndarray
    # Ribbon-metre ranges where that side draws no kerb, straight off
    # `roadsurface.json`.
    hidden: dict[str, list[list[float]]]
    trim_start_m: float

    @property
    def length_m(self) -> float:
        return float(self.along[-1])


def read_lines(
    city: Config,
    spec: Railings,
    region_id: str,
    transform: GameTransform,
    report: RailingReport,
    *,
    sources_root: Path | None,
) -> list[tuple[np.ndarray, str]]:
    """Every published railing this city draws, in game plan space.

    Everything refused here is refused on what the *publisher* says — a code
    outside the whitelist, a feature on a structure, an empty line — and each
    refusal is counted rather than logged (`Q58`). The refused metres are keyed
    by code because that is what makes the whitelist reviewable: nothing in the
    bundle says what `CBARRIER` is, so the honest form of the decision to leave
    it out is a published figure for what leaving it out costs.
    """
    reads = source_reads(city, spec, region_id, root=sources_root)

    lines: list[tuple[np.ndarray, str]] = []
    for path, member in reads:
        layer = gdb.read_layer(
            path,
            spec.layer.layer,
            columns=spec.layer.columns,
            bbox=city.projected_bounds(region_id).bbox,
            zip_member=member,
            expect_crs=city.projected_crs,
        )
        types = layer.column(spec.layer.field("line_type"))
        levels = layer.column(spec.layer.field("level"))
        owners, parts = gdb.polylines(layer)
        report.features += len(layer.fids)

        for owner, points in zip(owners, parts, strict=True):
            report.parts += 1
            source = np.asarray(points, dtype=np.float64)
            if len(source) < 2 or not np.isfinite(source[:, :2]).all():
                report.empty_geometry += 1
                continue
            # In the source's own easting/northing, before the game
            # transform: a translation and a Z flip preserve length, and
            # measuring here keeps `source_m` comparable with the figures
            # `DATA_SOURCES.md` quotes for the layer.
            length_m = float(plan_lengths_2d(source[:, :2])[-1])
            report.source_m += length_m

            code = str(types[owner])
            klass = spec.class_of(code)
            if klass is None:
                report.not_drawn_line_type += 1
                report.refused_m[code] = report.refused_m.get(code, 0.0) + length_m
                continue
            if str(levels[owner]).strip().lower() not in AT_GRADE:
                # On a structure. `Q13` keeps the elevated network closed to
                # driving and `Q15` is the level-0 snap every dTAD consumer
                # owes: the nearest level-0 kerb to a parapet on a flyover
                # belongs to the street underneath it.
                report.on_structure += 1
                report.on_structure_m += length_m
                continue

            game_x, _, game_z = transform.to_game(source[:, 0], source[:, 1])
            lines.append((np.column_stack([game_x, game_z]), code))
            # Counted per class and summed by `RailingReport.read`. Its whole
            # job is to be compared with that class's `drawn_m`:
            # `samples_unassigned` is shared and cannot be attributed, so a class
            # that reads well and draws nothing is only visible as the gap
            # between these two numbers.
            counters = report.klass(klass.id)
            counters.read += 1
            counters.read_m += length_m
    return lines


# `Ribbon.points`' two kerb columns.
_NEAR, _OFF = 3, 4


def _sides(shaped: np.ndarray, offsets: np.ndarray, outset_m: float) -> dict[str, np.ndarray]:
    """One class's standing line on both sides of a road.

    Each kerb pushed OUTWARD by the class's outset: further nearside of the near
    kerb, further offside of the off one.

    🔴 **The plain offset, and deliberately not `surface.boundary`'s**
    (`P3-35d5`). That one holds the inside rail still through a corner tighter
    than the road is wide, because a carriageway POLYGON must not cross itself.
    A fence is a line that samples are stood on by station, and has nothing to
    cross: a railing hugging the inside kerb of such a corner projects onto the
    centreline where the two offset lines meet, and the plain offset stands it
    there. Held, every station for a kerb's width past the corner stands on one
    point — Causeway Bay `e10`, an 87° corner with 8 m of road inside it, read
    3.84 m from the railing TD published and reads 3.07 plain. Where the line
    does run backwards the fold rule (`_unfold`) answers for its facing.
    """
    centre = shaped[:, [0, 2]]
    return {
        NEARSIDE: centre + offsets * (shaped[:, _NEAR] + outset_m)[:, None],
        OFFSIDE: centre + offsets * (shaped[:, _OFF] - outset_m)[:, None],
    }


def _own_places(along: np.ndarray, kerb: np.ndarray, min_gap_m: float) -> np.ndarray:
    """The kerb stations that are their own place on the centreline (`P3-35d5`).

    🔴 **A kerb station and a published vertex are often the same place and not
    the same float.** Causeway Bay `e10` had the two 0.000217 m apart — above
    `dedupe`'s bar, so the step survived — and `surface.boundary`'s backward
    test read -0.001848 across it, a sign decided by rounding. The hold it
    triggers is sticky: 8.6 m of fence stood on one point, 5.53 m from the
    railing TD published, and 467 of that region's 498 holds fired on a step
    under a centimetre.

    The published vertex wins, because it is the geometry; then greedy from the
    first, as `_distinct` is. `min_station_gap_m` is that function's bar and is
    used here for its own reason — two stations at one place — one stage earlier.
    """
    kerb = np.unique(kerb)
    after = np.clip(np.searchsorted(along, kerb), 1, len(along) - 1)
    clear = np.minimum(np.abs(kerb - along[after - 1]), np.abs(along[after] - kerb))
    kept: list[float] = []
    for station in kerb[clear >= min_gap_m]:
        if not kept or station - kept[-1] >= min_gap_m:
            kept.append(float(station))
    return np.asarray(kept, dtype=np.float64)


def _stationed(points: np.ndarray, road: Road, min_gap_m: float) -> np.ndarray:
    """A published polyline as `Ribbon.points`' five columns, densely stationed.

    The published vertices, plus the stations the road's kerb line is read at
    (`Road.kerb_at_t`) that are a place of their own (`_own_places`) — none
    where no region is built, and `kerb_at` then answers with the drawn ribbon,
    `offset ± half`.
    """
    along = plan_lengths(points)
    total = float(along[-1])
    at = along
    if road.kerb_at_t is not None:
        at = np.union1d(along, _own_places(along, road.kerb_at_t * total, min_gap_m))
    kerbs = np.array([road.kerb_at(float(t)) for t in at / total])
    return np.column_stack(
        [
            *(np.interp(at, along, column) for column in points.T),
            kerbs[:, 0] + kerbs[:, 1],
            kerbs[:, 0] - kerbs[:, 1],
        ]
    )


def ribbons(
    graph: dict, surface: dict, spec: Railings, roads: dict[int, Road]
) -> dict[int, Ribbon]:
    """The road of every level-0 edge, keyed by edge id, as a fence stands on it.

    Level 0 only, the restriction every snap in the pipeline makes (`Q15`).
    `roads` is `drawnroad`'s reading of the same two documents — the one door
    (`Q133`) — and `surface` is read here for the two things that reader does
    not carry, the trims' ribbon frame and `kerb_hidden_m`.
    """
    drawn = {int(entry["edge"]): entry for entry in surface["carriageway"]}
    built: dict[int, Ribbon] = {}
    for edge in graph["edges"]:
        road = roads.get(int(edge["id"]))
        entry = drawn.get(int(edge["id"]))
        if road is None or entry is None:
            # `drawnroad.ribbons` refuses what this used to: an off-grade edge,
            # one that drew nothing, and a width list that does not match the
            # polyline it was measured on. It shows up as a railing that found
            # no kerb rather than as a fence in the wrong place.
            continue
        points = np.asarray(edge["polyline"], dtype=np.float64)
        trim_start_m, trim_end_m = (entry.get("trim_m") or [0.0, 0.0])[:2]
        # `surface._shape`'s own three lines, on `surface._prepare`'s own column
        # layout: the kerbs travel as extra columns so `trim` gives the two cut
        # stations their own instead of a neighbour's.
        stationed = _stationed(points, road, spec.min_station_gap_m)
        shaped = dedupe(trim(stationed, trim_start_m, trim_end_m))
        if len(shaped) < 2:
            continue
        offsets = mitres(shaped)
        built[int(edge["id"])] = Ribbon(
            points=shaped,
            middle=shaped[:, [0, 2]]
            + offsets * (0.5 * (shaped[:, _NEAR] + shaped[:, _OFF]))[:, None],
            fence={klass.id: _sides(shaped, offsets, klass.outset_m) for klass in spec.classes},
            along=plan_lengths(shaped),
            hidden=entry.get("kerb_hidden_m") or {},
            trim_start_m=float(trim_start_m),
        )
    return built


def _kerbs_at(ribbon: Ribbon, along_m: float) -> tuple[float, float]:
    """The road's `(near, off)` kerbs at one ribbon distance, signed from the
    centreline with the nearside positive.

    The same centreline a sample's own offset is measured from — so the
    difference between a kerb plus `outset_m` and that offset *is* the lateral
    move, and `shift_m` needs no second geometry to find it.
    """
    return (
        float(np.interp(along_m, ribbon.along, ribbon.points[:, _NEAR])),
        float(np.interp(along_m, ribbon.along, ribbon.points[:, _OFF])),
    )


def _station(ribbon: Ribbon, klass_id: str, side: str, at_m: float) -> tuple[np.ndarray, float]:
    """The standing point and deck height at one ribbon distance, as `((x, z), y)`.

    ⚠️ Interpolated in the **centreline's** parameter, not the fence line's.
    The ribbon is quads between consecutive offset vertices, so a point at
    fraction `t` along a centreline segment maps to fraction `t` along that
    quad's outer edge — the two parameterisations differ in length on a bend and
    agree exactly on where the edge is, which is the thing being drawn.
    """
    rail = ribbon.fence[klass_id][side]
    index = int(np.clip(np.searchsorted(ribbon.along, at_m) - 1, 0, len(ribbon.along) - 2))
    span = ribbon.along[index + 1] - ribbon.along[index]
    fraction = 0.0 if span <= 0.0 else float((at_m - ribbon.along[index]) / span)
    fraction = min(max(fraction, 0.0), 1.0)
    plan = rail[index] + fraction * (rail[index + 1] - rail[index])
    height = ribbon.points[index, 1] + fraction * (
        ribbon.points[index + 1, 1] - ribbon.points[index, 1]
    )
    return plan, float(height)
