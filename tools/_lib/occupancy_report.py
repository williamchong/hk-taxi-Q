"""How `carriageway_occupancy.py` prints what it measured.

The verdict per edge, the corridor and off-grade tables, the occupier
listing, and the refusal of a bundle the probe cannot read. Nothing here
measures; `_lib/occupancy.py` does.
"""

from __future__ import annotations

import logging
from collections import Counter
from typing import Any

import numpy as np

from _lib.occupancy import (
    _DECK_SOURCE,
    BUILDING,
    BUMPER_HIGH_M,
    BUMPER_LOW_M,
    LANDMARK,
    Lattice,
    Occupied,
    Survey,
    _closest_approach,
    _covers_centreline,
    _levels_label,
    _profile_runs,
    _standing_runs,
    occupier_walk,
)
from _lib.streets import edges_label

log = logging.getLogger(__name__)


def plan_lengths(graph: dict[str, Any]) -> dict[int, float]:
    """Each edge's drawn length in plan, from the polyline the walk itself follows.

    Plan rather than 3D, and the difference is not academic on a flyover: every
    other figure this tool publishes is a plan measurement, and mixing a slope
    length into the partition below would make the structure half — which is
    where the gradients are — read longer than it is for the wrong reason.
    """
    lengths: dict[int, float] = {}
    for edge in graph["edges"]:
        polyline = np.asarray(edge["polyline"], dtype=np.float64)
        if len(polyline) < 2:
            continue
        steps = np.diff(polyline[:, [0, 2]], axis=0)
        lengths[int(edge["id"])] = float(np.hypot(steps[:, 0], steps[:, 1]).sum())
    return lengths


def _side(offset_m: float) -> str:
    """The side a cell sits on, or that it has none.

    ⚠️ `Q19` reads the **sign** of this column to tell a whole-layer registration
    shift from fifteen unrelated sites, so a cross-section that is symmetric
    about its centreline has to say so rather than be assigned a side by the
    order the walk happened to visit cells in.
    """
    return "either side" if not np.isfinite(offset_m) else f"at {offset_m:+.2f} m"


def _median_and_min(values: list[float]) -> tuple[float, float]:
    """Median and minimum, or NaN for an empty group rather than a crash."""
    if not values:
        return float("nan"), float("nan")
    return float(np.median(values)), min(values)


def split_by_level(
    below_bar: list[tuple[int, float]], levels: dict[int, int]
) -> tuple[list[tuple[int, float]], list[tuple[int, float]]]:
    """The failing rows split into the population that is gated and the one that
    is only reported.

    🔴 **Two populations, and they are never pooled** (`Q57`). Level 0 is what
    the acceptance bars were written against and is what `main` gates on; an
    off-grade edge is a deck, not a street, and is *graded* — the same call
    `paint_clearance.py` makes for the tramway, and for the same reason a figure
    read against a bar it was not written for is one population's number on
    another's.

    ⚠️ **Lifted out of `main` so the partition can be tested without a bundle.**
    It is the one place a widened walk could reach the gate, and its mutations
    all leave every counter closing. `TestSplitByLevel` enumerates them.

    `levels` is `Survey.corridor_level`, and it is **indexed rather than
    `.get`**: every key here was put in `corridor_m` by the same `close_station`
    that set the level, so a missing one is an inconsistency to hear about
    rather than one to default into the gated population.
    """
    starved: list[tuple[int, float]] = []
    off_grade: list[tuple[int, float]] = []
    for row in below_bar:
        (starved if levels[row[0]] == 0 else off_grade).append(row)
    return starved, off_grade


def _edge_verdict(
    found: Survey,
    edge_id: int,
    name: str,
    length_m: float,
    *,
    note: str = "",
) -> None:
    """One edge's station profile and its centreline verdict.

    Shared by both reports below, and **this is presentation sharing, not the
    kind `Q57` forbids**: it pools no number, no denominator and no bar — every
    line it prints is about the single edge it was handed. The two callers keep
    their own populations, headers and framing, which is where the separation
    has to live.

    ⚠️ Trimmed stations are absent from the profile rather than recorded as
    clear — `corridor_profile`'s own declaration says so — so a short profile on
    a long edge is a junction trim, not a short street. `n` beside the length is
    what makes that visible instead of leaving it to be assumed.
    """
    profile = found.corridor_profile[edge_id]
    log.info(
        "    e%-5d %-28s %6.1f m over %3d judged stations%s",
        edge_id,
        name[:28],
        length_m,
        len(profile),
        note,
    )
    log.info(
        "      profile  %s",
        " · ".join(
            f"{clear:.1f}" + (f" x{count}" if count > 1 else "")
            for clear, count in _profile_runs(profile)
        ),
    )
    centre = found.corridor_centre.get(edge_id)
    if centre is None:
        log.info("      centre   no judged cell at the binding station")
    elif centre.occupier is None:
        log.info(
            "      centre   clear at offset %+.2f m; nearest occupier %.2f m away, %s",
            centre.centre_offset_m,
            centre.to_occupier_m,
            _side(centre.occupier_offset_m),
        )
    elif not np.isfinite(centre.to_clear_m):
        log.info(
            "      centre   %s at offset %+.2f m; the whole cross-section is blocked",
            centre.occupier,
            centre.centre_offset_m,
        )
    else:
        log.info(
            "      centre   %s at offset %+.2f m; first clear cell %.2f m away, %s",
            centre.occupier,
            centre.centre_offset_m,
            centre.to_clear_m,
            _side(centre.clear_offset_m),
        )


def _width_note(edge: dict[str, Any]) -> str:
    """The published width and what licensed it, as `_edge_verdict`'s trailer.

    Extracted on `_verdict_legend`'s own argument, one line later: it was
    byte-identical in two callers and a third was about to copy it again. A
    reworded note over an unchanged format is the drift that costs a reader the
    comparison between two reports of the same edge.
    """
    return f"  ·  {edge['width_source']} width {float(edge['width_m']):.2f} m"


def _verdict_legend() -> None:
    """The two lines that say how to read `_edge_verdict`'s output.

    Beside the printer they describe, because they were byte-identical in both
    reports and a reworded legend over an unchanged format is the drift that
    costs a reader the table.
    """
    log.info("    profile is every judged station's clear run in walk order, run-length encoded;")
    log.info("    'centre' is what stood on the centreline at the binding station, and its way out")


def _resolution_note(index_cell_m: float, spacing_m: float) -> None:
    """Both reports' closing line: every metre above is a bound, and how loose.

    Each caller keeps its own comment saying why it restates this; what they
    share is the sentence, which was duplicated verbatim down to its arguments.
    """
    log.info(
        "    widths are lower bounds at the %.2f m plan bin; the walk pitch is %.2f m",
        index_cell_m,
        spacing_m,
    )


def _blocker_split(found: Survey, rows: list[tuple[int, float]], structure_class: str) -> None:
    """What stood in one population's edges, tallied at their binding stations.

    ⚠️ Counted from `corridor_blockers`, so this is **the grader's own**
    population. `Q19` published a `1 LANDMARK` here that belongs to
    `tools/narrowing.py`'s — a different population, whose `e702` this grader
    passes at 3.41 m. An empty class is printed as 0 rather than omitted, or the
    next reader fills the gap from whichever table is to hand.

    Shared on `_edge_verdict`'s argument rather than `Q57`'s: it pools nothing
    between the two callers, it is handed one population at a time, and the
    three class names defaulting to 0 are the part most likely to drift if a
    fourth class is added to one report and not the other.
    """
    tally = Counter(" + ".join(found.corridor_blockers[edge_id]) for edge_id, _ in rows)
    for name in (BUILDING, LANDMARK, structure_class):
        tally.setdefault(name, 0)
    log.info(
        "    split     %s",
        " · ".join(f"{count} {name}" for name, count in sorted(tally.items())),
    )


def corridor_report(
    found: Survey,
    lengths: dict[int, float],
    names: dict[int, str],
    starved: list[tuple[int, float]],
    *,
    spacing_m: float,
    index_cell_m: float,
    structure_class: str,
) -> None:
    """`Q19`'s two decisive measurements, printed from the walk that already ran.

    Both were computed by scratch scripts that were never committed, which is
    `Q37`'s debt and `Q55`'s opened a third time — and this time under a finding
    the entry has reversed three times. The corridor profile is the shape that
    refuted "the ribbon is drawn wider than the gap it runs through"; the
    centreline query is what refused every remaining width candidate, because no
    width rule moves a centreline.

    ⚠️ **Reporting only.** Nothing here is gated, nothing here is measured that
    the default listing does not already measure, and the default listing is
    unchanged by design — this reads `Survey` and prints. `starved` is the
    listing's own population rather than a second selection over the same
    dictionary, so the two can never come to disagree about which edges fail.
    """
    log.info("")
    log.info(
        "  Q19 corridor report — %d starved edges, reporting only, nothing gated", len(starved)
    )

    _blocker_split(found, starved, structure_class)

    # The two halves separate by length, and `Q19` had that as a tendency when
    # it is a partition. Grouped by whether a *building* stands in the edge at
    # all, so the one mixed edge is counted with the half it belongs to rather
    # than dropped between the two.
    building_half = [
        edge_id
        for edge_id, _ in starved
        if {BUILDING, LANDMARK} & set(found.corridor_blockers[edge_id])
    ]
    structure_half = [edge_id for edge_id, _ in starved if edge_id not in set(building_half)]
    for label, group in (("building", building_half), ("structure", structure_half)):
        metres = [lengths[edge_id] for edge_id in group if edge_id in lengths]
        median, shortest = _median_and_min(metres)
        tightest = min(group, key=lambda e: lengths.get(e, float("inf")), default=None)
        log.info(
            "    length    %-9s half  n %2d  p50 %6.1f m  %2d under 20 m  min %5.1f m (e%s)",
            label,
            len(group),
            median,
            sum(1 for value in metres if value < 20.0),
            shortest,
            tightest,
        )
    # ⚠️ **Filtered to level 0, because the two halves above are.** `starved` is
    # the level-0 population by construction, so pooling every walked level into
    # the denominator they are read against compares `Q19`'s two fix families to
    # a population that contains decks (`Q57`). Under `--levels 0,1` this read
    # `n 782` beneath a label saying "all judged level-0"; it is 737.
    judged = [
        lengths[edge_id]
        for edge_id, level in found.corridor_level.items()
        if level == 0 and edge_id in lengths
    ]
    log.info(
        "    length    all judged level-0  n %3d  p50 %6.1f m   — what the two read against",
        len(judged),
        _median_and_min(judged)[0],
    )

    log.info("")
    _verdict_legend()
    for edge_id, _ in starved:
        _edge_verdict(
            found, edge_id, names.get(edge_id, "unnamed"), lengths.get(edge_id, float("nan"))
        )

    log.info("")
    _centreline_summary(found, building_half, "building")
    _centreline_summary(found, structure_half, "structure")
    log.info("    no width rule reaches a centreline: lanes, width_m and the floor all move")
    log.info("    the ribbon's edges, which is why narrowing.py clears nothing at any factor")
    # ⚠️ Stated here rather than left to the reader: every metre above is a
    # bound. The widths are lower bounds at the plan bin (see INDEX_CELL_M) and
    # the extents are upper bounds at the walk pitch (see `_starved_shape`).
    _resolution_note(index_cell_m, spacing_m)


def _centreline_summary(found: Survey, group: list[int], label: str) -> None:
    """How many of one half are condemned on the centreline itself, and by what."""
    judged = [
        centre for edge_id in group if (centre := found.corridor_centre.get(edge_id)) is not None
    ]
    on_centreline = [centre for centre in judged if centre.occupier is not None]
    by_class = Counter(centre.occupier for centre in on_centreline)
    escaped = [f"{centre.to_occupier_m:.2f} m" for centre in judged if centre.occupier is None]
    log.info(
        "    centreline  %-9s half  occupied at the binding station on %2d of %2d  (%s)",
        label,
        len(on_centreline),
        len(judged),
        " · ".join(f"{count} {name}" for name, count in sorted(by_class.items())) or "none",
    )
    if escaped:
        # ⚠️ The exceptions are load-bearing, not a footnote. A centreline clear
        # by half a cell is not evidence for a width fix — it is the same defect
        # one bin over — and printing the margin is what stops it reading as a
        # clearance.
        log.info(
            "                %-9s       clear at the centre on %d, occupier %s away",
            "",
            len(escaped),
            " and ".join(escaped),
        )


def off_grade_report(
    found: Survey,
    graph: dict[str, Any],
    lengths: dict[int, float],
    names: dict[int, str],
    off_grade: list[tuple[int, float]],
    *,
    spacing_m: float,
    index_cell_m: float,
    structure_class: str,
) -> None:
    """The same per-station diagnosis for the edges that are graded, not gated.

    🔴 **A separate function, not a second section inside `corridor_report`.**
    That one's header says "starved edges", its length line says "all judged
    level-0" and its halves are `Q19`'s two level-0 fix families; handing it
    this population makes three of its labels false, which is why `main`'s call
    site says so in red. Keeping the two apart *structurally* is what stops the
    next edit re-merging them on the grounds that they print similar lines
    (`Q57`) — a deck's parapet is neither a shopfront in the carriageway nor a
    wall across it, and none of the three share a fix.

    ⚠️ **Reporting only, and there is deliberately no bar here.** An off-grade
    ribbon is `Q21`/`Q22`'s and `P4-1`'s; a figure from it read against
    `--accept-corridor-lanes` would be one population's number on another's.
    """
    if not off_grade:
        return
    # Indexed by id and read by field name, `centreline_error.py`'s shape. Every
    # id below came from `corridor_level`, which was built from these same
    # edges, so a miss is `split_by_level`'s "inconsistency to hear about"
    # rather than something to default past — and `load_bundle` refuses a
    # bundle whose schema could be missing the fields.
    published = {int(edge["id"]): edge for edge in graph["edges"]}
    # ⚠️ The levels that actually carry a failing row, which is **not** what
    # `main`'s line above spells: that one names the levels that were *asked
    # for*. `--levels 0,1,2` with failures on 1 alone prints both, honestly, and
    # this prints the one. Two different statements, deliberately.
    levels = tuple(sorted({found.corridor_level[edge_id] for edge_id, _ in off_grade}))

    log.info("")
    log.info(
        "  off-grade corridor report — %d edges below the lane bar on level %s, "
        "reporting only, nothing gated",
        len(off_grade),
        _levels_label(levels),
    )

    # Over **this** population, never the level-0 one.
    _blocker_split(found, off_grade, structure_class)

    # 🔴 What makes this population a different question from `Q19`'s. `Q103`
    # gave 36 of 45 level-1 edges a width from their own deck **and** a signed
    # offset onto its centre, so a residual on one of these is not the
    # registration that fix already made — it is something inside the deck's own
    # span, and a parapet stands on the deck.
    from_deck = sum(
        1 for edge_id, _ in off_grade if published[edge_id]["width_source"] == _DECK_SOURCE
    )
    centred_on_deck = sum(
        1 for edge_id, _ in off_grade if published[edge_id]["offset_source"] == _DECK_SOURCE
    )
    log.info(
        "    source    %d of %d width_source=deck · %d of %d offset_source=deck — Q103 already "
        "drew these at their deck's span and centred them on it",
        from_deck,
        len(off_grade),
        centred_on_deck,
        len(off_grade),
    )

    # ⚠️ **The listing's `authored` column carries no information here, and this
    # counter is what says so rather than a comment.** `floor_by_elevation_level`
    # gives an off-grade ribbon no widening, so the drawn half-width *is* half
    # the published width and the authored reading can only reproduce the clear
    # one. It is not asserted by construction — a level gaining a floor would
    # move this count, which is the test a counter here has to pass (`Q72`).
    degenerate = sum(
        1 for edge_id, clear in off_grade if abs(found.corridor_authored_m[edge_id] - clear) < 1e-9
    )
    log.info(
        "    authored  %d of %d rows read authored == clear, so the listing's authored column "
        "says nothing on this population and is not repeated below",
        degenerate,
        len(off_grade),
    )

    # Read against the edges at these levels, never against the 737 level-0 ones
    # `corridor_report` uses — that pooling is the defect the level filter there
    # exists to prevent, arriving from the other side.
    judged = [
        lengths[edge_id]
        for edge_id, level in found.corridor_level.items()
        if level in levels and edge_id in lengths
    ]
    log.info(
        "    length    all judged level %-6s n %3d  p50 %6.1f m   — what these read against",
        _levels_label(levels),
        len(judged),
        _median_and_min(judged)[0],
    )

    log.info("")
    _verdict_legend()
    for edge_id, _ in off_grade:
        edge = published[edge_id]
        _edge_verdict(
            found,
            edge_id,
            names.get(edge_id, "unnamed"),
            lengths.get(edge_id, float("nan")),
            note=_width_note(edge),
        )

    log.info("")
    # Restated rather than inherited from the block above by adjacency: these
    # are the same two resolutions, and a reader who scrolled to this section
    # has not necessarily read that one.
    _resolution_note(index_cell_m, spacing_m)
    log.info("    no bar is applied above — P4-1 owns what an off-grade corridor has to clear")


def refuse_unprobeable(
    graph: dict[str, Any], edges: tuple[int, ...], levels: tuple[int, ...]
) -> None:
    """Refuse a `--probe-edges` id that could never print a row.

    🔴 **Refused, never skipped.** An edge with nothing to print leaves a report
    silent about it, and silence here reads as "nothing is standing there" — the
    empty set as agreement, the trap `--levels` is refused for at the flag.

    ⚠️ **Called from `main` before the walk, not from `occupier_report` after
    it.** Both checks need only the graph, and left at the report they cost a
    mistyped id the whole 28-second walk and index before saying so. The
    unmapped-`--levels` refusal is hoisted to just after `load_config` for the
    same reason, and this is that shape at the next argument. The one check that
    genuinely needs the survey stays behind.
    """
    published = {int(edge["id"]): edge for edge in graph["edges"]}
    missing = [edge_id for edge_id in edges if edge_id not in published]
    if missing:
        raise SystemExit(
            f"--probe-edges names {edges_label(tuple(missing))}, which this region's "
            "road graph does not carry"
        )
    unjudged = [
        edge_id for edge_id in edges if int(published[edge_id]["elevation_level"]) not in levels
    ]
    if unjudged:
        raise SystemExit(
            f"--probe-edges names {edges_label(tuple(unjudged))}, whose level --levels "
            f"{_levels_label(levels)} does not judge — the walk would print stations with no "
            "corridor to explain them"
        )


def occupier_report(
    found: Survey,
    lattice: Lattice,
    classes: dict[str, Occupied],
    graph: dict[str, Any],
    lengths: dict[int, float],
    names: dict[int, str],
    edges: tuple[int, ...],
    *,
    levels: tuple[int, ...],
    spacing_m: float,
    index_cell_m: float,
) -> None:
    """What is standing on a named edge, station by station, across and in height.

    🔴 **A third report and its own function, on the two above's argument one
    level down.** Those answer a question about a *population* the tool decided —
    `corridor_report` the gated one, `off_grade_report` the graded one — and each
    prints one verdict per edge. This answers a question about the **stations of
    edges the reader named on the command line**, and prints many rows per edge.
    Folding it into either would give that one a population nobody measured
    (`Q57`), so the edges arrive through a flag and never through a filter.

    🔴 **Why it exists.** `Q103` diagnosed four blocked level-1 edges down to
    their binding station and stopped: *"the mechanism is not measured and is not
    guessed here"*. Every column it had was in **plan** — a corridor width, a
    centreline offset, a class — and the four candidate mechanisms it could not
    separate (a pier, a merge artefact, an adjacent deck, headroom) differ in
    **height** and in how the blockage **moves along the edge**. Both are read
    here, and `Q19`'s `e489` is the standing reminder that a horizontal
    instrument reports a headroom defect as 0.00 m of width and looks right.

    ⚠️ **Reporting only, and there is no bar** — the same last line both reports
    above carry. Nothing here is gated, nothing here is published, and an edge
    named on the command line is not a population anything could be graded
    against.
    """
    if not edges:
        return
    # Indexed rather than `.get`, because `refuse_unprobeable` has already run
    # against this same graph in `main` — a miss here is an inconsistency to
    # hear about, which is the call `split_by_level` makes.
    published = {int(edge["id"]): edge for edge in graph["edges"]}
    # ⚠️ A *third* reason an edge can have nothing to print, and not the same as
    # either above: its level was asked for and every station was still too
    # trimmed to judge, so `survey` recorded no profile and `_edge_verdict`
    # would raise on the lookup rather than say so. Short edges inside a
    # junction reach this.
    unprofiled = [edge_id for edge_id in edges if edge_id not in found.corridor_profile]
    if unprofiled:
        raise SystemExit(
            f"--probe-edges names {edges_label(tuple(unprofiled))}, which has no judged "
            "station — every cross-section was too trimmed for a corridor, so there is "
            "nothing for this walk to be read against"
        )

    log.info("")
    log.info(
        "  occupier walk — %d edge(s) named on the command line, reporting only, nothing gated",
        len(edges),
    )
    log.info("    across  the occupied stretches of each cross-section, signed off the centreline;")
    log.info("            the gaps between them are the clear runs the profile above measures")
    log.info(
        "    base    lowest surface over the drawn road — an UPPER bound, so <= %.2f m proves "
        "geometry reaches the road and refutes headroom",
        BUMPER_LOW_M,
    )
    log.info(
        "    top     highest surface over it — a LOWER bound: anything wholly above %.2f m was "
        "pruned before this could see it",
        BUMPER_HIGH_M,
    )
    # The rows below are `_edge_verdict`'s, so this report owes its legend too.
    # It exists precisely so the format cannot be described differently in one
    # caller than another, and a caller printing the format with no legend at
    # all is that drift one step further.
    _verdict_legend()

    for edge_id in edges:
        edge = published[edge_id]
        log.info("")
        _edge_verdict(
            found,
            edge_id,
            names.get(edge_id, "unnamed"),
            lengths.get(edge_id, float("nan")),
            note=_width_note(edge),
        )
        walk = occupier_walk(lattice, classes, edge_id)
        # 🔴 **Every counter below reads `judged`, and the set is taken ONCE.**
        # A trimmed cross-section can still have found an occupier —
        # `occupier_walk` records what it saw rather than blanking it — so a
        # counter over the whole walk books a station as occupied and unjudged
        # at once: `e257` read "occupier at 241 of 266 walked stations, 1 too
        # trimmed", with that station inside the 241. ⚠️ **Fixed at one counter
        # and not the two beneath it first**, which left the two lines printing
        # `of 265` and `of 266` for one walk with nothing saying why, and let
        # the second claim a crossing at a station the run table prints as not
        # judged. One list is what stops the next counter arriving without it.
        judged = [station for station in walk if not station.trimmed]
        occupied = sum(1 for station in judged if station.occupier is not None)
        log.info(
            "      occupier at %d of %d judged stations, %d clear, %d too trimmed to judge",
            occupied,
            len(judged),
            len(judged) - occupied,
            len(walk) - len(judged),
        )
        # 🔴 **`Centreline` answers this at ONE station and that is what made
        # `Q103`'s population split 2-2.** Over the whole walk it is a different
        # statement: an occupier that only ever stands at the rims is a parapet,
        # and one that reaches the middle somewhere along the edge is a parapet
        # the ribbon **crosses**. Those want opposite fixes and one station
        # cannot tell them apart.
        #
        # ⚠️ Reachable at 0 on real data — `e257` and `e450` read it — which is
        # the test a counter here has to pass (`Q72`), and it is why the pair is
        # printed rather than asserted.
        crossed = sum(1 for station in judged if _covers_centreline(station))
        approach = _closest_approach(judged)
        log.info(
            "      centreline occupied at %d of %d judged stations; the occupier comes within "
            "%s of it",
            crossed,
            len(judged),
            "no distance — nothing stands on this edge"
            if not np.isfinite(approach)
            else f"{approach:.2f} m",
        )
        log.info("      %-11s %-30s %7s %7s  %s", "stations", "across", "base", "top", "standing")
        first = 0
        for station, count in _standing_runs(walk):
            # Not `span`: everywhere else in this module that word is a cell's
            # across-width in metres (`lattice.span`, `corridor_span_m`).
            rows = f"{first}" if count == 1 else f"{first}-{first + count - 1}"
            first += count
            if station.trimmed:
                log.info(
                    "      %-11s %s", rows, "not judged — too little road drawn at these stations"
                )
                continue
            if station.occupier is None:
                log.info("      %-11s %s", rows, "clear across the whole drawn width")
                continue
            log.info(
                "      %-11s %-30s %+7.2f %+7.2f  %s",
                rows,
                " · ".join(f"{low:+.2f}..{high:+.2f}" for low, high in station.bands),
                station.base_m,
                station.top_m,
                station.occupier,
            )

    log.info("")
    # Both sentences, because this report prints both axes: `_resolution_note`
    # bounds the `profile` widths it inherits from `_edge_verdict` — the same
    # two resolutions the other reports close on, restated for a reader who
    # scrolled straight here — and the line under it is about the across axis
    # this report adds, which neither of them prints.
    _resolution_note(index_cell_m, spacing_m)
    log.info(
        "    each occupied stretch is quantised to the walk's own across cell and smeared by "
        "up to that same plan bin, either side"
    )
    log.info("    no bar is applied above — this names a mechanism, it does not price a fix")
