"""The lines of a bore open at both ends, carried in from its mouths (`Q352`).

TD surveys no line inside a bore: on `central` no run under any structure code
lies in one, and what falls in a bore's outline in plan is the street's on the
roof. A line the survey ends at a mouth is carried through the bore to the
line it ends at the other mouth. `roadmarks.py` calls this; the paint is
counted in its own report and merged in after the street's and the decks'.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import NamedTuple

import numpy as np

from pipeline import through_bores
from pipeline.config import RoadMarks
from pipeline.config_blocks.roadmarks import BoreLines, RoadMark
from pipeline.drawnsurface import DrawnSurface
from pipeline.gltf import MeshData
from pipeline.meshbuild import Cell, CellBuilder, PolygonBuilder
from pipeline.polyline import plan_lengths_2d
from pipeline.roadmark_bands import (
    ROADMARKS_MATERIAL,
    ROADMARKS_MESH_NAME,
    Marking,
    band_quads,
)

# The level every bore open at both ends is drawn at so far: `through_bores`
# admits any level under the street, and a bore at -2 would need its own.
BORE_LEVEL = -1


@dataclass
class BoreLineReport:
    """Lines carried through the bores, counted APART from the survey's: none
    of this enters `RoadMarkReport`'s partitions or `drawn_by_id` (`Q125`'s
    rule for the join)."""

    bores: int = 0
    mouths_with_line: int = 0
    lines: int = 0
    # Carried from one mouth alone: the other has no line to meet.
    one_ended: int = 0
    # Two mouths' lines of different marks, joined as the one that divides flows.
    marks_disagree: int = 0
    # Found by two bores side by side and drawn once.
    shared: int = 0
    drawn_m_by_id: dict[str, float] = field(default_factory=dict)
    pieces_in_bore: int = 0
    pieces_at_mouth: int = 0
    # Past a mouth and over nothing the street draws.
    pieces_refused: int = 0
    slivers_dropped: int = 0
    triangles: int = 0

    def document(self) -> dict:
        return {
            "bores": self.bores,
            "mouths_with_line": self.mouths_with_line,
            "lines": self.lines,
            "one_ended": self.one_ended,
            "marks_disagree": self.marks_disagree,
            "shared": self.shared,
            "drawn_m_by_id": {
                key: round(value, 3) for key, value in sorted(self.drawn_m_by_id.items())
            },
            "pieces_in_bore": self.pieces_in_bore,
            "pieces_at_mouth": self.pieces_at_mouth,
            "pieces_refused": self.pieces_refused,
            "slivers_dropped": self.slivers_dropped,
            "triangles": self.triangles,
        }


class _End(NamedTuple):
    """A surveyed line's end at a mouth."""

    marking: Marking
    # Which end of the marking's own line: 0 or -1.
    end: int
    point: np.ndarray
    # Metres across the bore from its middle, towards its second rail.
    lateral_m: float
    # Metres short of that mouth's station; negative is inside the bore.
    outside_m: float


class _Carried(NamedTuple):
    mark: RoadMark
    line: np.ndarray
    ends: tuple[_End | None, _End | None]
    # How far from the bore's middle it runs: the bore nearer the line draws it.
    off_centre_m: float


def _ends_at(
    centre: np.ndarray,
    across: np.ndarray,
    inward: np.ndarray,
    half_m: float,
    markings: Sequence[Marking],
    rule: BoreLines,
    tolerance_deg: float,
) -> list[_End]:
    """The surveyed lines that end at one mouth, one a place across it.

    A line counts where it runs along the bore's own axis, ends no further
    outside than `reach_m` nor further in than `inside_m`, and lies between the
    bore's rails. Two ends within `match_m` across are one place: the nearer
    the mouth is kept, and of two as near, the one that divides flows."""
    bar = np.cos(np.radians(tolerance_deg))
    found: list[_End] = []
    for marking in markings:
        if marking.mark.transverse or marking.mark.oblique or len(marking.line) < 2:
            continue
        for end, inner in ((0, 1), (-1, -2)):
            point = marking.line[end]
            offset = point - centre
            outside = -float(offset @ inward)
            lateral = float(offset @ across)
            heading = marking.line[inner] - point
            length = float(np.hypot(*heading))
            if length <= 0.0 or not -rule.inside_m <= outside <= rule.reach_m:
                continue
            # It leads away from the bore, along its axis.
            if abs(lateral) > half_m or -float(heading @ inward) < bar * length:
                continue
            found.append(_End(marking, end, point, lateral, outside))
    kept: list[_End] = []
    for candidate in sorted(found, key=lambda end: end.lateral_m):
        if kept and candidate.lateral_m - kept[-1].lateral_m <= rule.match_m:
            kept[-1] = _nearer(kept[-1], candidate, rule.match_m)
        else:
            kept.append(candidate)
    return kept


def _nearer(first: _End, second: _End, tie_m: float) -> _End:
    near, far = sorted((first, second), key=lambda end: abs(end.outside_m))
    if abs(far.outside_m) - abs(near.outside_m) > tie_m:
        return near
    return max((near, far), key=lambda end: end.marking.mark.divides_flows)


def _carried(
    rails: tuple[np.ndarray, np.ndarray], starts: list[_End], stops: list[_End], rule: BoreLines
) -> list[_Carried]:
    """Each line of a bore: its two mouths' ends paired by their place across,
    the offset run evenly from one to the other; an end with no partner holds
    its own offset to the far mouth."""
    first, second = rails
    middle = 0.5 * (first + second)
    across = second - first
    across /= np.hypot(across[:, 0], across[:, 1])[:, None]
    along = plan_lengths_2d(middle)
    share = along / along[-1]

    def run(start: _End | None, stop: _End | None) -> _Carried:
        given = [end for end in (start, stop) if end is not None]
        from_m, to_m = given[0].lateral_m, given[-1].lateral_m
        lateral = from_m + (to_m - from_m) * share
        points = middle + across * lateral[:, None]
        # A line that ends inside the bore is met where it ends.
        keep = np.ones(len(points), dtype=bool)
        if start is not None:
            keep &= along > -start.outside_m
        if stop is not None:
            keep &= along[-1] - along > -stop.outside_m
        line = [*([start.point] if start else []), *points[keep], *([stop.point] if stop else [])]
        marks = {end.marking.mark.id: end.marking.mark for end in given}
        mark = max(marks.values(), key=lambda entry: entry.divides_flows)
        off_centre = float(np.mean([abs(end.lateral_m) for end in given]))
        return _Carried(mark, np.asarray(line), (start, stop), off_centre)

    lines = []
    free = list(stops)
    for start in starts:
        partner = min(free, key=lambda end: abs(end.lateral_m - start.lateral_m), default=None)
        if partner is not None and abs(partner.lateral_m - start.lateral_m) <= rule.match_m:
            # By identity: two ends of one mark compare their lines, which do not.
            free = [end for end in free if end is not partner]
            lines.append(run(start, partner))
        else:
            lines.append(run(start, None))
    lines += [run(None, stop) for stop in free]
    return lines


def carried_lines(
    graph: dict,
    surface: dict,
    markings: Sequence[Marking],
    spec: RoadMarks,
    report: BoreLineReport,
) -> list[_Carried]:
    """Every line the bores open at both ends carry, each drawn once: two bores
    side by side both find the line between them, and the one it runs nearer
    the middle of keeps it."""
    rule = spec.through_bores
    wanted = through_bores.ids(graph)
    if rule is None or not wanted:
        return []
    candidates: list[_Carried] = []
    for ribbon in surface.get("ribbons", ()):
        if int(ribbon.get("edge", -1)) not in wanted:
            continue
        first, second = (np.asarray(rail, dtype=np.float64)[:, [0, 2]] for rail in ribbon["rails"])
        if len(first) < 2:
            continue
        report.bores += 1
        middle = 0.5 * (first + second)
        mouths = []
        for at, inner in ((0, 1), (-1, -2)):
            across = second[at] - first[at]
            width = float(np.hypot(*across))
            inward = middle[inner] - middle[at]
            mouths.append(
                _ends_at(
                    middle[at],
                    across / width,
                    inward / np.hypot(*inward),
                    0.5 * width,
                    markings,
                    rule,
                    spec.bearing_tolerance_deg,
                )
            )
        candidates += _carried((first, second), mouths[0], mouths[1], rule)
    used: set[tuple[int, int]] = set()
    lines = []
    # Both mouths before one, then the bore the line runs nearest the middle of.
    for line in sorted(candidates, key=lambda c: (None in c.ends, c.off_centre_m)):
        keys = {(id(end.marking), end.end) for end in line.ends if end is not None}
        if keys & used:
            report.shared += 1
            continue
        used |= keys
        lines.append(line)
    return lines


def draw_bores(
    graph: dict,
    surface: dict,
    street: DrawnSurface,
    markings: Sequence[Marking],
    spec: RoadMarks,
    report: BoreLineReport,
    thin_m: float,
) -> dict[Cell, MeshData]:
    """The bores' carried lines by `roadmarks.glb`'s cell, each piece stood on
    the bore's own floor, or past a mouth on the street's."""
    lines = carried_lines(graph, surface, markings, spec, report)
    if not lines:
        return {}
    floor = DrawnSurface.of(surface, level=BORE_LEVEL)
    builder = CellBuilder(ROADMARKS_MATERIAL, spec.cell_m)
    for line in lines:
        report.lines += 1
        given = [end for end in line.ends if end is not None]
        report.mouths_with_line += len(given)
        report.one_ended += int(len(given) == 1)
        report.marks_disagree += int(len({end.marking.mark.id for end in given}) > 1)
        piece = Marking(code=line.mark.id, mark=line.mark, line=line.line)
        metres = report.drawn_m_by_id
        metres[line.mark.id] = metres.get(line.mark.id, 0.0) + piece.length_m
        for quad in band_quads(piece, spec):
            _place_in_bore(builder, floor, street, quad, spec.lift_m, report, thin_m)
    meshes = builder.build(ROADMARKS_MESH_NAME, thin_m, report)
    report.triangles = sum(mesh.triangle_count for mesh in meshes.values())
    return meshes


def _place_in_bore(
    builder: PolygonBuilder,
    floor: DrawnSurface,
    street: DrawnSurface,
    quad: np.ndarray,
    lift_m: float,
    report: BoreLineReport,
    thin_m: float,
) -> None:
    """One band quad: what the bore's floor covers stands on it, and the rest,
    the metres between a mouth and the surveyed line's end, on the street."""
    for piece, centre, drawn_here in floor.sampled_pieces(quad, thin_m=thin_m):
        if all(floor.covers(float(px), float(pz), toward=centre) for px, pz in piece):
            builder.polygon(piece, np.asarray([s.height_m for s in drawn_here]) + lift_m)
            report.pieces_in_bore += 1
            continue
        for part, _, on_street in street.sampled_pieces(piece, thin_m=thin_m):
            if any(sample.over_void for sample in on_street):
                report.pieces_refused += 1
                continue
            builder.polygon(part, np.asarray([s.height_m for s in on_street]) + lift_m)
            report.pieces_at_mouth += 1
