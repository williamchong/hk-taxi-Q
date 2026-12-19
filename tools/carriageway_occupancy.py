"""Whether solid geometry stands in the drawn carriageway (`Q19`).

The fourth sibling of `deck_error.py`, `overhang.py` and `ground_clearance.py`,
and the only one that asks a question about the *player's* path rather than
about the road's own shape. `deck_error` asks how far an elevated road sits from
the deck under it; `overhang` asks whether there is a deck under it at all;
`ground_clearance` asks whether the ground stands in it. This asks the one none
of them reach — **is anything standing in the road at bumper height?**

It exists because collision shipped. Before that, geometry crossing the
carriageway was a drawing defect; since then it is **invisible wall on roads the
graph calls legal**, and `RoadGraph` has no idea any of it is there. `P3-3`'s
traffic routes on those edges, so every blocked lane is a car driving into a
building — the reason `Q19` names `P3-3` as its owner and asks for a tool that
fails the build.

Two occupier classes, and they do not share a fix:

- **`INFRASTRUCTURE`** — a genuine defect, and the half that shrank with `Q20`.
- **Buildings** — ⚠️ **written here as the half this project *chose*, and that
  is now known to be false.** The reading was that the widening's 1.6x eats
  the pavement and then the ground-floor frontage, so the blockage lives in the
  widened fringe and is a playability trade rather than a bug. `Q19`'s
  2026-08-19 re-measurement killed it twice over: three `BUILDING` edges read
  **0.00 m**, the same stations read 0.00-0.49 m *inside the un-widened width*
  as well, and `tools/narrowing.py` swept every factor `GAME_DESIGN.md` allows
  without clearing one edge. The obstruction is in the real street, so this half
  is not a trade anybody made and narrowing is not its fix.

Which leaves the question this tool now has to answer rather than assume:
**what is actually standing there.** The corridor listing therefore reports
every failing edge — never the tightest handful, which is how the sentence
above survived as long as it did — with its blocker and the shape of the
blockage along the edge.

⚠️ **Ground is not an occupier and is excluded by name.** Terrain standing in
the carriageway is `Q24`, it is `ground_clearance.py`'s to grade, and counting
it here would double-report one defect under two questions.

**What "occupied" means, and the trap in the obvious alternative.** A cell is
occupied when class geometry has *surface* in the band 0.3-2.0 m above the drawn
road. Surfaces, not volumes, and not bounding boxes:

- ⚠️ A first measurement for `Q19` marked each triangle's **bounding box** and
  read **13.71%**; sampling the actual surfaces cut it to a third. A box around
  a sloped flyover soffit covers carriageway the soffit is nowhere near.
- ⚠️ **A vertical ray cannot find a wall.** A wall is a vertical face, so it
  projects to a line in plan and a point-in-plan test hits it with probability
  zero — which is why `Faces.heights_at` cannot be reused here however much it
  looks like the right query. It is built for "what height is drawn here", and
  that question only has an answer for near-horizontal faces.
- The consequence, stated rather than hidden: the *interior* of a building
  footprint reads as clear, because an extruded building has no floor and its
  roof is far above the band. That is the right model for what a car meets — it
  collides with the wall at the perimeter and never reaches the middle — and the
  clear-corridor criterion below is what actually catches a blocked lane.

**The gate that matters is per-edge, not the region share.** A share tells
`P3-3` nothing: `RoadGraph` routes on edges, and what strands a traffic car is
one blocked edge rather than an average. Scattered occupancy a car can weave
through and a wall straight across the road are the same percentage. So the
criterion is a **clear corridor at least one lane wide**, `lane_width_m` from
the city config, held continuously along every drivable level-0 edge.

Region shares are gated too, but as a ratchet against `Q19`'s own published
figures rather than as the headline. Those numbers were fixed before this
grader existed — `Q47`'s precedent for a bar the instrument cannot have been
tuned to.

⚠️ **Off-grade carriageway is reported and never gated.** `Q21` has not decided
whether level -1 should be drawn at all and Phase 4 owns it; failing the build
over a decision nobody has made would be this tool inventing policy.

Nothing here is shared with the code it grades — same argument as
`deck_error.py`'s docstring, same table. The occupiers come from the **shipped
tiles**, found by vertex colour, and the road from the **shipped `roads.glb`**
rather than from the graph the ETL wrote.

Run:  .venv/bin/python tools/carriageway_occupancy.py

⚠️ **`--corridor-report` is where `Q19`'s argument now lives.** The listing above
says which edges fail and what is standing in them; the report says what the
blockage is *shaped* like along the edge, and whether the occupier is on the
**centreline** — which is the question that refused every width fix, because
`lanes`, `width_m` and the carriageway floor all move the ribbon's edges and none of
them moves its centreline. Both measurements were computed by this tool from the
day it shipped and thrown away unprinted, so `Q19` reversed itself three times
on scratch scripts that were never committed (`Q37`'s debt, `Q55`'s). It is
opt-in and the default listing is unchanged by it: nothing here gates.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "etl"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _lib.bundle import (  # noqa: E402
    bundle_arguments,
    drawn_surface,
    load_bundle,
    log_bundle,
)
from _lib.occupancy import (  # noqa: E402, F401
    _CORRIDOR_MEASURED,
    _DECK_SOURCE,
    ACROSS_M,
    BUILDING,
    BUMPER_HIGH_M,
    BUMPER_LOW_M,
    COARSE_CELL_M,
    CORRIDOR_LEVELS,
    INDEX_CELL_M,
    LANDMARK,
    SAMPLE_M,
    SPACING_M,
    Centreline,
    Lattice,
    Occupied,
    Standing,
    Survey,
    _barycentric,
    _centreline_verdict,
    _clear_run,
    _closest_approach,
    _covers_centreline,
    _levels_label,
    _profile_runs,
    _stand_on_own_road,
    _standing_runs,
    _starved_shape,
    _touches_band,
    _trimmed,
    band_map,
    class_predicates,
    index_classes,
    index_corners,
    landmark_occupiers,
    occupier_walk,
    occupiers,
    survey,
    survey_both,
    walk_carriageway,
)
from _lib.occupancy_report import (  # noqa: E402, F401
    _blocker_split,
    _centreline_summary,
    _edge_verdict,
    _median_and_min,
    _resolution_note,
    _side,
    _verdict_legend,
    _width_note,
    corridor_report,
    occupier_report,
    off_grade_report,
    plan_lengths,
    refuse_unprobeable,
    split_by_level,
)
from _lib.streets import edges_argument, road_names  # noqa: E402
from pipeline.config import load_config  # noqa: E402

log = logging.getLogger(__name__)


def _levels_argument(text: str) -> tuple[int, ...]:
    """`--levels 0,1` as a tuple, refusing what would measure nothing.

    ⚠️ **Negative levels are refused, and not because they are uninteresting.**
    `walk_carriageway` skips them, and pulling them in would add their area to
    `drawn_share`'s denominator — which is `sum(area_m2.values())` across every
    level — so the two *gated* level-0 bars would read looser for no reason but
    a choice of divisor. That is the move `drawn_share`'s own docstring exists
    to refuse. Measuring under the terrain needs the denominator separated from
    the walked population first, which is a change to a gated instrument and
    wants its own argument; `Q21` owns the question meanwhile.
    """
    levels: list[int] = []
    for piece in text.split(","):
        piece = piece.strip()
        if not piece:
            # This is also what catches `--levels ""`: `"".split(",")` is `[""]`,
            # so an empty set never survives to be checked for afterwards. An
            # empty one would judge no corridor and then report that every edge
            # keeps a lane clear — the empty set reading as agreement, which is
            # the trap `pipeline/clearance.py` refuses at the sibling flag.
            raise argparse.ArgumentTypeError("--levels takes comma-separated integers")
        try:
            level = int(piece)
        except ValueError:
            raise argparse.ArgumentTypeError(f"--levels: '{piece}' is not an integer") from None
        if level < 0:
            raise argparse.ArgumentTypeError(
                f"--levels: {level} is below the terrain, which this tool's walk does not "
                "cover and whose area would move the gated shares' denominator — see "
                "_levels_argument"
            )
        if level not in levels:
            levels.append(level)
    if 0 not in levels:
        # 🔴 **The flag is strictly ADDITIVE, and this is why.** The corridor
        # gate reads the level-0 rows alone — an off-grade edge is graded and
        # never gated (`Q57`) — so a set that omits 0 leaves that gate with an
        # empty population and it passes for having stopped looking. Measured,
        # not argued: `--levels 1` on this bundle printed "Within the accepted
        # bounds." while 21 level-0 edges were starved. That is the empty set
        # reading as agreement again, reachable past the unmapped-level guard
        # because level 1 *is* mapped, and `deck_error`'s fourth defect is the
        # same shape — a denominator that shrinks when the thing it measures
        # breaks. Widening the corridor is a measurement; narrowing it below
        # what the bars were written against is a way to get a green run.
        raise argparse.ArgumentTypeError(
            "--levels must include 0: the corridor gate is written against level 0 and "
            "judges nothing without it, so omitting it would pass by not looking"
        )
    return tuple(sorted(levels))


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(
        parents=[bundle_arguments()],
        description="Whether solid geometry stands in the drawn carriageway (Q19).",
    )
    parser.add_argument(
        "--spacing-m", type=float, default=SPACING_M, help="station spacing along an edge"
    )
    parser.add_argument(
        "--across-m", type=float, default=ACROSS_M, help="cell width across the ribbon"
    )
    parser.add_argument(
        "--index-cell-m",
        type=float,
        default=INDEX_CELL_M,
        # A sweep knob, not a tuning knob. The shipped default stays coarse for
        # the reason the constant's comment gives; this exists so the gap against
        # `clearance.py` can be *priced* — see `Q51` — rather than argued about.
        help="plan cell the occupier index bins at (the dominant error term)",
    )
    parser.add_argument(
        "--sample-m",
        type=float,
        default=SAMPLE_M,
        # Fine enough that a wall crossing one `--across-m` cell puts several
        # samples in the 1.7 m band, coarse enough that the lowest storey of the
        # region is a few million points rather than a few hundred million.
        help="how densely each occupier triangle's surface is sampled",
    )
    parser.add_argument(
        "--corridor-report",
        action="store_true",
        # Opt-in, and the default listing above is untouched by it. `Q19`'s
        # history is a record of readers diffing that table across dates, and
        # this prints a block per failing edge. `facade_survey.py`'s
        # `--filler-report` is the precedent — `Q55`'s sweep, in the tool it
        # grades, behind a flag.
        help="print Q19's corridor profile and centreline query per failing edge",
    )
    parser.add_argument(
        "--levels",
        type=_levels_argument,
        default=CORRIDOR_LEVELS,
        # The corridor half only, and report-only off the default: an off-grade
        # edge is graded, never gated, for the reason the gate block below
        # gives. `pipeline/clearance.py`'s `--levels` is the same knob at the
        # other instrument and `Q51`'s ratchet is why they move together.
        help=(
            "comma-separated elevation levels to judge a corridor on "
            "(default: 0,1 — the levels the bundle publishes; only 0 is gated)"
        ),
    )
    parser.add_argument(
        "--probe-edges",
        type=edges_argument,
        default=(),
        # Named edges, never a filter over a population this tool decided: see
        # `occupier_report`, which says in red why a third report gets its own
        # function rather than a section inside either of the two above.
        help=(
            "comma-separated edge ids to walk station by station, reporting what stands "
            "in each cross-section and how high (default: none)"
        ),
    )
    parser.add_argument(
        "--accept-building-share",
        type=float,
        default=0.0172,
        # `Q19`'s own published figure, fixed before this grader existed.
        # `Q47`'s precedent: a bar the instrument cannot have been tuned to,
        # because it predates the instrument.
        help="fail above this share of level-0 carriageway area occupied by buildings",
    )
    parser.add_argument(
        "--accept-infrastructure-share",
        type=float,
        default=0.0160,
        help="fail above this share of level-0 carriageway area occupied by structure",
    )
    parser.add_argument(
        "--accept-corridor-lanes",
        type=float,
        default=1.0,
        # In lanes rather than metres so the criterion travels to the next city
        # with its own `lane_width_m`, and so the number reads as the thing it
        # means: a car needs a lane.
        help="every drivable level-0 edge must keep this many lanes clear",
    )
    parser.add_argument(
        "--accept-coverage",
        type=float,
        default=0.90,
        # `deck_error`'s fourth defect, refused here by construction: a tool
        # whose denominator shrinks when the thing it measures breaks will
        # report a pass for having stopped looking.
        help="fail below this share of asked cells actually measured",
    )
    args = parser.parse_args(argv)

    city = load_config()

    unmapped = sorted(set(args.levels) - set(city.elevation_levels))
    if unmapped:
        # 🔴 **An unmapped level judges no edge and then reports a clear region.**
        # Every counter closes, the corridor listing is empty and the run ends
        # "every drivable level-0 edge keeps a lane clear" — the empty set
        # reading as agreement. `pipeline/clearance.py` refuses this at the
        # sibling flag and the trap is the same one here.
        raise SystemExit(
            f"--levels names level {_levels_label(tuple(unmapped))}, which "
            f"{city.name}'s elevation_levels does not map "
            f"({_levels_label(tuple(sorted(city.elevation_levels)))})"
        )
    manifest, tiles = load_bundle(args.generated, args.lod)

    # ⚠️ Named by the config, never guessed from `class_materials`' iteration
    # order. `terrain_class` is a **required** field (`pipeline/config.py`) and
    # `ground_clearance.py` reads it directly; picking "the first non-structure
    # key" instead is dict-order-dependent and yields nothing at all for a city
    # whose terrain takes height-banded colours rather than a flat material.
    ground_class = city.buildings.terrain_class

    log_bundle(manifest, args.lod)
    log.info("carriageway occupancy, lod %d", args.lod)
    log.info(
        "  occupied means class surface %.2f-%.2f m above the drawn road, "
        "binned in %.2f m plan cells",
        BUMPER_LOW_M,
        BUMPER_HIGH_M,
        args.index_cell_m,
    )

    # Read once, used by everything below: the graph feeds the walk and the
    # street names, and the road mesh index feeds the walk alone. Both were
    # rebuilt per pass before the walk was unified.
    graph = json.loads((args.generated / manifest["road_graph"]).read_text())
    # Before the walk, so a mistyped edge id costs a second rather than the run.
    refuse_unprobeable(graph, args.probe_edges, args.levels)
    drawn = drawn_surface(args.generated, manifest)

    # The walk sizes the question — where is carriageway, and at what height
    # could it be occupied — and *records* it, so the occupier index is pruned
    # to exactly the cells the survey will go on to ask about.
    lattice, across = (
        walk_carriageway(
            graph,
            manifest,
            drawn,
            spacing_m=args.spacing_m,
            across_m=args.across_m,
            attribute_within_m=args.attribute_within_m,
            corridor=corridor,
        )
        for corridor in (False, True)
    )
    if not lattice.drawn.any():
        raise SystemExit(
            "no drawn carriageway could be found — is the road mesh present, and does "
            "city.json still name it?"
        )
    bands = band_map(lattice, across)
    structure_class = class_predicates(city)[0]

    log.info("")
    log.info("  indexing occupier surfaces near the carriageway:")
    classes = index_classes(
        city,
        args.generated,
        manifest,
        tiles,
        bands,
        sample_m=args.sample_m,
        cell_m=args.index_cell_m,
    )
    for name, index in classes.items():
        log.info(
            "    %-16s %7d of %7d triangles reach the band, %9d surface samples",
            name,
            index.triangles_kept,
            index.triangles_seen,
            index.samples,
        )
    log.info("    %-16s excluded — that is Q24, and ground_clearance.py grades it", ground_class)

    found = survey_both(lattice, across, classes, corridor_levels=args.levels)

    lane_m = float(city.roads.lane_width_m)
    corridor_bar_m = lane_m * args.accept_corridor_lanes
    # Both derived from `graph` once and handed to both reports, rather than
    # each rebuilding its own: `road_names` was already hoisted, and a second
    # report made `plan_lengths` the odd one out.
    names = road_names(graph)
    lengths = plan_lengths(graph)

    log.info("")
    log.info("  share of ALL drawn carriageway with geometry standing in it — Q19's frame,")
    # A single `%`, not `%%`: this call passes no arguments, so `logging` does
    # no substitution and `%%` would reach the reader verbatim. And it says
    # which denominator these share rather than what they sum to — `Q19`'s
    # 5.17% was a sum over a population that has since had HKCEC moved to
    # `landmarks.json` and `Q19`'s own carve taken out of it.
    log.info("  so these share the denominator behind its 5.17% headline; the gates read them:")
    drawn_total = sum(found.area_m2.values())
    running = 0.0
    for level in sorted(found.area_m2):
        parts = " · ".join(
            f"{name} {100.0 * found.drawn_share(level, name):6.3f}%" for name in sorted(classes)
        )
        subtotal = sum(found.drawn_share(level, name) for name in classes)
        running += subtotal
        log.info(
            "    level %+d   %s   = %6.3f%%   (%.0f m2 drawn, %.1f%% of all)",
            level,
            parts,
            100.0 * subtotal,
            found.area_m2[level],
            100.0 * found.area_m2[level] / drawn_total,
        )
    log.info("    %-56s   total %6.3f%%", "", 100.0 * running)
    if any(level != 0 for level in found.area_m2):
        log.info("    level +1 and above is reported, never gated — Q21/Q22 and Phase 4 own it")

    log.info("")
    log.info("  the same, against each level's own area — informative, never gated:")
    for level in sorted(found.area_m2):
        parts = " · ".join(
            f"{name} {100.0 * found.share(level, name):6.3f}%" for name in sorted(classes)
        )
        log.info("    level %+d   %s", level, parts)

    log.info("")
    log.info(
        "  narrowest clear corridor per drivable edge on level(s) %s, against %.2f m (%.1f lane):",
        _levels_label(args.levels),
        corridor_bar_m,
        args.accept_corridor_lanes,
    )
    log.info("    'authored' is the same station measured inside the un-widened width")
    # ⚠️ Every width below is a *lower bound*, and the two resolutions say how
    # loose a bound. `cell` is the plan bin, which blocks in full on one sample
    # and so smears a wall by up to a cell either side; `step` is the across
    # spacing, which is what the width is counted in. `Q51`'s 26-against-21 was
    # measured to the first of these — quoting a width without them reads as a
    # measurement when it is an upper bound on the blockage.
    log.info(
        "    each width is an integer number of 'step' cells and a LOWER bound: "
        "the %.2f m plan bin blocks in full on one sample",
        args.index_cell_m,
    )
    # ⚠️ **Every failing edge, not the tightest handful.** This listing was
    # capped at eight, and `Q19` then spent two corrections on a population it
    # could only ever see the top of — "the building half is uniformly mild" was
    # a reading of the first rows of this table, and it was false. The fix
    # families the entry now needs cannot be told apart from a sample.
    below_bar = sorted(
        ((edge_id, clear) for edge_id, clear in found.corridor_m.items() if clear < corridor_bar_m),
        key=lambda item: item[1],
    )
    # 🔴 **Two populations, and they are never pooled** (`Q57`) — see
    # `split_by_level`, which is a named function rather than four lines here so
    # that the one place a widened walk could reach the gate has tests.
    starved, off_grade = split_by_level(below_bar, found.corridor_level)
    # `starved` is how much of the edge is below the bar and `worst run` is the
    # longest unbroken stretch of it — the pair that separates `Q19`'s two fix
    # families. A wall crossing the street blocks a metre or two and clears
    # again, and the road passes under a building the source extruded shut; a
    # frontage standing in the carriageway blocks a continuous run. They do not
    # share a fix, and the corridor figure alone cannot tell them apart.
    log.info(
        "    %-6s %3s %7s %9s %6s  %-22s %8s %9s  %-18s  %s",
        "edge",
        "lvl",
        "clear",
        "authored",
        "step",
        "blocked by",
        "starved",
        "worst run",
        "station",
        "road",
    )
    for edge_id, clear in below_bar:
        x, z = found.corridor_at[edge_id]
        starved_m, worst_run_m = _starved_shape(
            found.corridor_profile[edge_id], corridor_bar_m, lattice.spacing_m
        )
        log.info(
            "    e%-5d %+3d %7.2f %9.2f %6.2f  %-22s %6.0f m %7.0f m  (%7.1f, %7.1f)  %s",
            edge_id,
            found.corridor_level[edge_id],
            clear,
            found.corridor_authored_m.get(edge_id, float("nan")),
            found.corridor_span_m.get(edge_id, float("nan")),
            "+".join(found.corridor_blockers[edge_id]),
            starved_m,
            worst_run_m,
            x,
            z,
            names.get(edge_id, "unnamed"),
        )
    if not starved:
        log.info("    every drivable level-0 edge keeps a lane clear")
    off_grade_levels = tuple(level for level in args.levels if level != 0)
    if off_grade_levels:
        # 🔴 **Asked of the LEVELS WALKED, never of whether they are the
        # default.** Written as `args.levels != CORRIDOR_LEVELS` this line said
        # nothing on a default run — which was right while the default was
        # level 0 alone and became exactly backwards the moment it was not,
        # silencing the warning on every run that now carries off-grade rows.
        # Said out loud rather than left to the `lvl` column, because the whole
        # risk of a widened run is a reader carrying an off-grade figure to a
        # level-0 bar.
        # ⚠️ **Not "of those"**: the line above it prints only when level 0 is
        # clean, so with the default now `(0, 1)` a bundle starved off-grade and
        # clear at grade would hang the phrase on nothing.
        log.info(
            "    %d edges below the bar are off-grade (level %s) — REPORTED, never gated: "
            "only level 0 is judged against --accept-corridor-lanes",
            len(off_grade),
            _levels_label(off_grade_levels),
        )
    log.info(
        "    %d edges judged from %d stations; %d stations too trimmed to judge",
        len(found.corridor_m),
        found.corridor_stations,
        found.corridor_skipped,
    )

    if args.corridor_report:
        corridor_report(
            found,
            lengths,
            names,
            # 🔴 **`starved`, not `below_bar`** — `Q19`'s report is a level-0
            # question end to end: its header says "starved edges", its length
            # line says "all judged level-0", and its building/structure split
            # is `Q19`'s own two fix families. Handing it the widened population
            # pools the two (`Q57`) and makes three of its labels false.
            starved,
            spacing_m=args.spacing_m,
            index_cell_m=args.index_cell_m,
            structure_class=structure_class,
        )
        # Its own function and its own population, for the reason that one
        # states in red. ⚠️ **It goes quiet on an empty population and not on a
        # flag** — `off_grade_report` returns early when nothing off-grade was
        # judged — which is what let the default move under it without this
        # call site changing.
        off_grade_report(
            found,
            graph,
            lengths,
            names,
            off_grade,
            spacing_m=args.spacing_m,
            index_cell_m=args.index_cell_m,
            structure_class=structure_class,
        )

    # Independent of `--corridor-report`: that flag prints `Q19`'s two reports
    # over populations this tool chose, and this one answers for edges the
    # reader named. Gating it behind that would make a diagnostic depend on a
    # listing it has nothing to do with.
    occupier_report(
        found,
        across,
        classes,
        graph,
        lengths,
        names,
        args.probe_edges,
        levels=args.levels,
        spacing_m=args.spacing_m,
        index_cell_m=args.index_cell_m,
    )

    log.info("")
    log.info(
        "  %d cells asked, %d measured (%.1f%%), %d with no road drawn",
        found.asked,
        found.measured,
        100.0 * found.coverage,
        found.no_road,
    )

    problems = []
    if starved:
        named = ", ".join(
            f"e{edge_id} {clear:.2f} m ({names.get(edge_id, 'unnamed')})"
            for edge_id, clear in starved[:6]
        )
        rest = len(starved) - 6
        problems.append(
            f"{len(starved)} drivable level-0 edges keep less than {corridor_bar_m:.2f} m "
            f"clear — a traffic car cannot pass: {named}"
            + (f", and {rest} more listed above" if rest > 0 else "")
        )
    # ⚠️ Buildings and landmarks are gated **together** against the one building
    # bar. `Q19` measured 1.72% while HKCEC was still a tile; `P3-6` moved it to
    # `landmarks.json` afterwards. Scoring the two separately would compare a
    # 2026-08 figure against a bundle that has since had its largest roadside
    # building taken out of the population, and the bar would silently loosen.
    for names_gated, bar in (
        ((BUILDING, LANDMARK), args.accept_building_share),
        ((structure_class,), args.accept_infrastructure_share),
    ):
        share = sum(found.drawn_share(0, name) for name in names_gated)
        if share > bar:
            problems.append(
                f"{100.0 * share:.3f}% of all drawn carriageway has {'+'.join(names_gated)} "
                f"standing in it at grade, against {100.0 * bar:.3f}%"
            )
    if found.coverage < args.accept_coverage:
        problems.append(
            f"only {100.0 * found.coverage:.1f}% of asked cells could be measured, against "
            f"{100.0 * args.accept_coverage:.1f}% — the rest is not evidence of anything"
        )

    if problems:
        log.error("")
        for problem in problems:
            log.error("  FAIL  %s", problem)
        return 1

    log.info("")
    log.info("  Within the accepted bounds.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
