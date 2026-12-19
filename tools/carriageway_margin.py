"""How far the drawn carriageway sits from the edge the city publishes (`Q57`, `Q19`).

`Q19` spent months recording that the carriageway width "no source publishes",
and `Q57` found it published twice over in files already on disk. What `Q57`
did not do is read them repeatably: its probe cast a perpendicular from each
centreline station to the first margin each side, and its own record says twice
that the number is not shippable — *"the perpendicular escapes through junction
mouths and crosses both halves of a dual carriageway, so it over-reads at the
top of the distribution. Anyone building on this owes a real cross-section, not
this number."* This is that cross-section.

**The headline is near-side overhang, not measured width**, and that is the
whole answer to the objection above:

    overhang_m = drawn half-width - distance to the nearest published edge

The far ray is exactly what a junction mouth and a dual carriageway corrupt —
it escapes across an open mouth, or crosses a median and lands on the far
kerb of the other carriageway. The near ray is short, and it lands on the kerb
the ribbon is actually about to cross. Dropping the far side removes the
confound rather than documenting it again, and it *raises* coverage, because a
station needs one hit instead of two. Both distances are still reported, so a
width is derivable; only the headline declines to depend on the weak half.

**And since `Q95` the far ray is read too, because TD published the bound it
was missing.** The Transport Planning & Design Manual Vol 2 Ch 3 says the widest
urban carriageway in Hong Kong is 13.5 m, 15.8 m on a tight curve and ~16.5 m
with a parking strip — so a two-sided ray above that has crossed a median, a
tram reserve or a junction mouth, which is a *citable* refusal rather than the
suspicion that kept the far side unread. The bounds live in the city file under
hard rule 3; the second city has its own manual.

🔴 **The ceiling is a plausibility bound and NOT a confound filter, and the
difference is most of the network.** 621 of the region's 737 level-0 edges are
one-way, and Hong Kong runs those as opposed pairs — so the centreline sits
inside one carriageway and the ray legitimately spans both. Two carriageways
summing to 13 m are a legal four-lane single carriageway and pass 16.5 m
cleanly. What separates them is `off_centre`, because the near ray is then short
and the far one long. ⚠️ **So the one-way number is reported as a kerb-to-kerb
span and never as a carriageway width**; the two coincide only on the 34
two-way edges.

⚠️ **The span is cap-sensitive where the overhang headline is not, so quote its
cap.** Measured over `--max-ray-m` 10 / 15 / 20 / 25: coverage 54.7 / 70.4 /
78.4 / 81.8%, and the non-junction p50 drifts 7.40 / 8.18 / 8.93 / 9.15 m.
✅ **The measurement saturates at the 15 m default** — kept spans peak there at
8,204 and *fall* to 8,162 by 25 m, published edges 343 → 336, because above the
default the extra stations are refusals. That is why there is one cap and not
two: a second flag would advertise a sensitivity the kept population does not
have, and casting a second pair of rays for the width would re-open the very
failure `_Index.cast_both` exists to close.

**Two publishers, and the second one is not belt-and-braces.** `Q57` traced four
wrong "no source publishes that" claims to a single mechanism: a fact measured
properly against one dataset, then generalised to the estate. An instrument that
read one margin layer and called the result "the width" would be that same step
in a new place. So `carriageway_survey.edges` is a list, the report says which
publisher answered each station, and where they disagree the disagreement is the
finding rather than an error in either.

| | Traffic Aids Drawings | iB1000 |
|---|---|---|
| Draws | TD's painted `RM1108`/`RM1109` edge | LandsD's surveyed `RM` margin |
| Truth | cartographic — what is painted | topographic — where the edge is |
| Grade | a relative-level code, domain undecoded | the `RMU` complement only |
| In region | 745 segments | 29,018 segments |

⚠️ **This grades rather than checks**, the rule CLAUDE.md already records for
`kerbside_source_audit.py`. It exits 0 whatever it finds. A widening gap is a
finding to go and look at, never a bar to retune against — and there is a
specific reason not to gate this one yet, recorded under "the open question".

⚠️ **It is not a fifth bundle grader.** `deck_error`, `overhang`,
`ground_clearance` and `carriageway_occupancy` take their truth from the shipped
bundle, so a pipeline that is confidently wrong is agreed with. This takes its
truth from outside, as `kerbside_source_audit.py` does — the difference from
that one is that it shares no code with what it grades, where the audit
deliberately runs the pipeline's own join. In exchange it inherits the
publishers' registration error and their 2D projection, which the four do not.

**The open question this was built to settle, and did not.** `Q19` finds that 12
of its 14 `BUILDING` failures are edges under 20 m, and `Q57` concludes the
building half fails *because* the width is invented. Measured, short edges are
the **least** overhung part of the network, not the most — and the reason turns
out to be that this method barely reaches them. Of the four `BUILDING` edges
`Q19` names, two return **no station at all** and two return **one**, whose
nearest published kerb is 8-10 m away on a 7-11 m street: a ray leaving through
the junction mouth and finding the far side of the crossing.

⚠️ **So read the coverage column before any figure beside it.** The network
answer is solid — 92.3% of level-0 stations, and the ribbon crosses the
published kerb at three quarters of them. The `Q19` answer is *absence of
evidence*, and the report is built to show that rather than to average it away:
`--junction-m` prints the same population junctions-in and junctions-out, and
below twice that radius an edge has no non-junction station at all, so the short
band empties outright and the tool says so in words. It is not a knob to turn
until the answer agrees with the record.

What this implies for the sequel is in `Q19`: a fix for the building half has to
work on stubs an 8 m ray cannot cross, which points at counting lanes *between*
two published edges (`Q57` follow-on 1) rather than casting to the nearest one.

⚠️ **What the width half does NOT reproduce, and that is a finding rather than a
bar to tune.** `Q94` published three roads measured by a scratch script whose
commit touched only the docs. Walked here at its stated 4 m stations and 12 m
junction exclusion, the **p10 reproduces to 0.03 m on all three** — so the rays,
the walk and the exclusion are the same instrument — while `HENNESSY ROAD`
reproduces on every percentile (7.81 / 11.55 / 23.18 against 7.80 / 11.54 /
23.17) only at a ray cap of **25 m or more**, which its prose never states.
`STEWART ROAD` and `CANAL ROAD EAST` reproduce at no cap, and `STEWART ROAD` is
cap-*insensitive* — 22 stations reading 16.67 m from 15 m to 40 m. So the
record's stated method does not determine the record's numbers, which is the
argument for this code existing rather than a reason to make it agree.

Run:  .venv/bin/python tools/carriageway_margin.py --region wan_chai
"""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "etl"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _lib.margin import (  # noqa: E402, F401
    _AGREEING_STATIONS,
    _AGREEMENT_PERCENTILE,
    _BASES,
    _CROSSINGS,
    _INDEX_CELL_M,
    BASIS_DECOMPOSED,
    BASIS_TWO_WAY,
    BASIS_UNCROSSED,
    CROSSED,
    ROW_SOURCES,
    UNCROSSED,
    UNRESOLVED,
    EdgeWidth,
    LaneVerdict,
    Openings,
    Report,
    Station,
    _away_from_junction,
    _candidate,
    _dominant,
    _heading_away,
    _Index,
    _outline,
    _pair_up,
    _partner_at,
    _percentiles,
    _segments,
    _share_over,
    _share_under,
    _sides,
    edge_widths,
    graph_edges,
    lane_bracket,
    lane_verdict,
    mouth_noise,
    nearest_published,
    opposed_offset_deg,
    published_edges,
    shipped_rows,
    survey,
    width_published,
)
from _lib.margin_report import (  # noqa: E402, F401
    _BANDS,
    _GAIN_BANDS,
    _NODE_BANDS,
    _OFF_CENTRE_BANDS,
    _WORST,
    _authored_gap,
    _render_crossing,
    _render_mouths,
    _render_pairs,
    _render_width,
    render,
    write_widths,
)
from pipeline.config import (  # noqa: E402
    load_config,
)

log = logging.getLogger("carriageway_margin")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--region", required=True)
    parser.add_argument(
        "--spacing-m", type=float, default=4.0, help="station spacing along an edge"
    )
    parser.add_argument(
        "--max-ray-m",
        type=float,
        default=15.0,
        # A cap rather than unbounded, because an uncapped perpendicular finds
        # *something* eventually and calls it a kerb. Swept in the report a
        # reader pastes, per `Q51`'s lesson about a headline that turns out to
        # be a function of one constant.
        help="how far a perpendicular may travel before the station is unmeasurable",
    )
    parser.add_argument(
        "--junction-m",
        type=float,
        default=12.0,
        help="stations this close to a graph node are reported separately (see the docstring)",
    )
    parser.add_argument(
        "--max-width-m",
        type=float,
        # Defaults to the city's own `width_bounds.max_m`. A flag as well as a
        # config value because the counter has to be shown reachable at zero —
        # a ceiling nothing can move is not measuring anything (`Q72`).
        help="override the city's carriageway ceiling; above it a ray has crossed something",
    )
    parser.add_argument(
        "--pair-bearing-deg",
        type=float,
        # 🔴 The pairing rule's only free value, so it gets a flag for the reason
        # `--max-width-m` has one: it must be swept from the command line rather
        # than by editing the city file in a shell loop. `skidpad.sh` grew its
        # `--sweep` after exactly that loop blanked the field it was sweeping and
        # published a table of all-zero rows that read like a finding.
        help="override how far off anti-parallel two centrelines may run and still pair",
    )
    parser.add_argument(
        "--dual-min-m",
        type=float,
        # 🔴 The crossing rule's lower bracket gets a flag for `--max-width-m`'s
        # reason: a counter that classifies has to be shown reachable at BOTH
        # ends, and the only honest way to show it is from the command line
        # (`Q72`). Lowered to `hard_min_m` nothing is uncrossed; raised to
        # `dual_max_m` nothing is crossed.
        help="override the narrowest opposed carriageway; below it a span never crossed a median",
    )
    parser.add_argument(
        "--mouth-corner-m",
        default="0,2,4,6,8",
        # `Q127`. How far past a side street's own half-width its opening is taken
        # to reach, for the kerb's corner radius. A comma list because it is a
        # sweep and never a setting: the survey is not moved by this tool, and
        # a value quoted from one row would be `Q72`'s free radius.
        help="comma list of corner allowances the junction-opening section is printed at",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="also write the per-edge rows to carriageway_width.json under the region's out dir",
    )
    parser.add_argument("--sources-root", type=Path, help="override etl/sources")
    parser.add_argument("--out-root", type=Path, help="override etl/out")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    city = load_config()
    survey_spec = city.carriageway_survey
    bounds = survey_spec.width_bounds if survey_spec is not None else None
    if args.max_width_m is not None:
        if bounds is None:
            # Everywhere else this tool is loud about a configuration it cannot
            # measure. Accepting an override for a section it will not print
            # would be the one quiet failure in it.
            raise SystemExit(
                f"--max-width-m has nothing to override: city '{city.id}' declares no "
                "carriageway_survey.width_bounds, so no span is graded."
            )
        bounds = replace(bounds, max_m=args.max_width_m)
        if not bounds.hard_min_m < bounds.dual_max_m < bounds.max_m:
            # `_width_bounds` enforces this ordering and `replace` goes round it.
            # Left unchecked, `--max-width-m 10` keeps `dual_max_m` at 14.6 and
            # the half of a pair is then bounded *looser* than the span that
            # contains it — which retires the whole reason for reading TD's dual
            # column instead of the single one.
            raise SystemExit(
                f"--max-width-m {args.max_width_m} leaves dual_max_m {bounds.dual_max_m} outside "
                f"(hard_min_m {bounds.hard_min_m}, max_m {args.max_width_m}) — a carriageway of a "
                "pair would be bounded looser than the span it sits in."
            )
    if args.json and bounds is None:
        # Up here with the other two rather than beside the write, so a city with
        # no bounds fails before the region is walked instead of after the whole
        # report has printed.
        raise SystemExit(
            f"--json has nothing to write: city '{city.id}' declares no "
            "carriageway_survey.width_bounds, so there are no per-edge rows."
        )
    if args.pair_bearing_deg is not None:
        if bounds is None:
            raise SystemExit(
                f"--pair-bearing-deg has nothing to override: city '{city.id}' declares no "
                "carriageway_survey.width_bounds, so no span is split."
            )
        if not 0.0 < args.pair_bearing_deg < 90.0:
            # The config guard, repeated because an override goes round it. At 90
            # a perpendicular side street reads as an opposed carriageway, which
            # is the match the bar exists to refuse; at or below 0 nothing pairs
            # and the sweep would report an empty table as a finding.
            raise SystemExit(
                f"--pair-bearing-deg {args.pair_bearing_deg} must lie in (0, 90): at 90 a "
                "perpendicular centreline reads as an opposed carriageway, and at 0 nothing "
                "pairs and the sweep reports an empty table as a finding."
            )
        bounds = replace(bounds, pair_bearing_tolerance_deg=args.pair_bearing_deg)
    if args.dual_min_m is not None:
        if bounds is None:
            raise SystemExit(
                f"--dual-min-m has nothing to override: city '{city.id}' declares no "
                "carriageway_survey.width_bounds, so no span is classified."
            )
        # The config guard, repeated because `replace` goes round it — the same
        # move `--max-width-m` makes. ⚠️ Inclusive at both ends here, unlike the
        # config's strict ordering: sweeping TO a collapsed band is exactly how
        # the three states are shown reachable, and refusing the endpoints would
        # make the mutation check the tool asks for impossible to run.
        if not bounds.hard_min_m <= args.dual_min_m <= bounds.dual_max_m:
            raise SystemExit(
                f"--dual-min-m {args.dual_min_m} must lie within "
                f"[{bounds.hard_min_m}, {bounds.dual_max_m}] — below the floor no span could "
                "cross a median, and above the dual ceiling the narrowest carriageway of a pair "
                "would be wider than the widest."
            )
        bounds = replace(bounds, dual_min_m=args.dual_min_m)
    if bounds is not None and 2.0 * args.max_ray_m <= bounds.max_m:
        # 🔴 The `drawn_gauge_m` trap, reachable from the command line. Two rays
        # capped at `max_ray_m` cannot sum past twice it, so a small enough cap
        # makes the ceiling unreachable and the report announces a clean sweep
        # that the cap manufactured rather than the city earned.
        raise SystemExit(
            f"--max-ray-m {args.max_ray_m:.1f} caps a span at {2 * args.max_ray_m:.1f} m, which "
            f"cannot reach the {bounds.max_m:.1f} m ceiling — every span would be kept by "
            "construction. Raise the ray or lower the ceiling."
        )
    corners = [float(value) for value in args.mouth_corner_m.split(",") if value.strip()]
    if not corners or any(corner < 0.0 for corner in corners):
        # Negative shrinks an opening below the side street's own width, which
        # admits the mouth the section exists to find.
        raise SystemExit(f"--mouth-corner-m {args.mouth_corner_m!r} needs non-negative metres")
    report = survey(
        city,
        args.region,
        spacing_m=args.spacing_m,
        max_ray_m=args.max_ray_m,
        junction_m=args.junction_m,
        sources_root=args.sources_root,
        out_root=args.out_root,
        continuation_deg=bounds.pair_bearing_tolerance_deg if bounds is not None else None,
    )
    if not report.stations:
        raise SystemExit(
            "no station could be measured — is the region built and are the sources fetched?"
        )
    # ⚠️ Computed once and handed to both readers. Printing one table and
    # writing another from a second call would let the two drift — `_candidate`
    # and `_dominant` both break ties on `Counter` insertion order, so agreement
    # today is a property of the input rather than of the code.
    rows = shipped_rows(report, bounds) if bounds is not None else None
    print(
        render(
            report,
            spacing_m=args.spacing_m,
            max_ray_m=args.max_ray_m,
            junction_m=args.junction_m,
            bounds=bounds,
            rows=rows,
        )
    )
    if bounds is not None:
        # Printed after `render`, never inside it, so every table above stays
        # byte-identical to a run without this section — the inertness proof.
        print(
            "\n".join(
                _render_mouths(
                    report,
                    bounds,
                    junction_m=args.junction_m,
                    corners=corners,
                    # The rows `render` printed, not a second survey of one report.
                    shipped=rows if rows is not None else shipped_rows(report, bounds),
                )
            )
        )
    if args.json and rows is not None:
        destination = city.out_dir(args.region, args.out_root) / "carriageway_width.json"
        log.info(
            "%d edge rows -> %s (gitignored; re-run to rebuild)",
            write_widths(rows, report, bounds, destination),
            destination,
        )
    # Grades, never checks. See the docstring, and CLAUDE.md's rule for the
    # sibling this follows.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
