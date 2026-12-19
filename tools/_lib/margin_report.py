"""How `carriageway_margin.py` prints what it measured, and the rows it writes.

The summary, the width, pair, crossing and mouth tables, and
`carriageway_width.json`. Nothing here measures; `_lib/margin.py` does.
"""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path

from pipeline.config import (
    BOTH,
    FORWARD,
    WidthBounds,
)

from _lib.margin import (
    _BASES,
    _CROSSINGS,
    UNCROSSED,
    UNRESOLVED,
    EdgeWidth,
    Report,
    Station,
    _away_from_junction,
    _dominant,
    _percentiles,
    _share_over,
    _share_under,
    edge_widths,
    lane_verdict,
    mouth_noise,
    shipped_rows,
)

# Per-edge rows in the listing. `Q19` was corrected twice for reasoning about a
# population it could only see the top of, so this caps the *listing* only: every
# distribution above it is the whole population.
_WORST = 15

# Edge-length bands for the short-stub question. The middle bound is the graph's
# own median edge length as `Q19` publishes it, so the bands are the record's
# own split rather than a new one invented here.
_BANDS = ((0.0, 20.0, "< 20 m"), (20.0, 47.3, "20-47.3 m"), (47.3, float("inf"), ">= 47.3 m"))

# How far off the middle of its own span a centreline may sit, in quarters.
# `off_centre` is a ratio bounded at 1.0 by construction — a centreline on
# one edge of its own span — so the last band closes just above it rather
# than at `inf`, and a NaN from a zero-width span falls out of every band.
_OFF_CENTRE_BANDS = ((0.0, 0.10), (0.10, 0.25), (0.25, 0.50), (0.50, 1.01))


def render(
    report: Report,
    *,
    spacing_m: float,
    max_ray_m: float,
    junction_m: float,
    bounds: WidthBounds | None,
    rows: list[EdgeWidth] | None = None,
) -> str:
    lines: list[str] = []
    lines.append("published carriageway edge, segments read in region:")
    for name, count in report.segments.items():
        lines.append(f"  {name:<16} {count:>8,}")
    lines.append("")
    lines.append(
        f"  {report.measured:,} stations measured on {len(report.edges_measured)} of "
        f"{report.edges_walked} level-0 edges; {report.unmeasured:,} found no published edge "
        f"within {max_ray_m:.1f} m ({report.coverage:.1%} coverage, {spacing_m:.1f} m spacing)"
    )
    if report.agreement:
        spread = _percentiles(report.agreement, (50, 90))
        lines.append(
            f"  both sources answered {len(report.agreement):,} stations; "
            f"they disagree by p50 {spread[0]:.2f} m, p90 {spread[1]:.2f} m"
        )

    lines.append("")
    lines.append("overhang = drawn half-width - nearest published edge; positive crosses the kerb")
    lines.append(
        f"  {'population':<22} {'n':>8} {'p50':>8} {'p75':>8} {'p90':>8} {'> 0':>7} {'> 1 m':>7}"
    )
    away_stations = [s for s in report.stations if not s.near_junction]
    at_junction = [s for s in report.stations if s.near_junction]
    for label, population in (
        ("all stations", report.stations),
        (f"junctions dropped ({junction_m:.0f} m)", away_stations),
        ("junctions only", at_junction),
    ):
        values = [s.overhang_m for s in population]
        if not values:
            lines.append(f"  {label:<22} {0:>8}")
            continue
        p50, p75, p90 = _percentiles(values, (50, 75, 90))
        past = _share_over(values, 0.0)
        past_metre = _share_over(values, 1.0)
        lines.append(
            f"  {label:<22} {len(values):>8,} {p50:>8.2f} {p75:>8.2f} {p90:>8.2f} "
            f"{past:>6.1%} {past_metre:>6.1%}"
        )

    # The short-stub question, which is the reason this tool exists. Reported
    # twice over, because dropping junction stations does not isolate the
    # artefact on this population — it deletes it. See the note below the table.
    lines.append("")
    lines.append("by edge length — Q19's building half is 12 of 14 under 20 m:")
    lines.append(
        f"  {'band':<12} {'stations':>9} {'p50':>7} {'p90':>7} {'> 1 m':>7}   "
        f"{'no-jct n':>9} {'p50':>7} {'p90':>7} {'> 1 m':>7}"
    )
    everywhere: dict[int, list[float]] = defaultdict(list)
    away: dict[int, list[float]] = defaultdict(list)
    for station in report.stations:
        everywhere[station.edge].append(station.overhang_m)
        if not station.near_junction:
            away[station.edge].append(station.overhang_m)

    def _band(source: dict[int, list[float]], low: float, high: float) -> list[float]:
        return [
            value
            for edge_id, values in source.items()
            if low <= report.lengths.get(edge_id, 0.0) < high
            for value in values
        ]

    starved_band = False
    for low, high, label in _BANDS:
        row = f"  {label:<12}"
        for source in (everywhere, away):
            flat = _band(source, low, high)
            if not flat:
                starved_band = True
                row += f" {0:>9} {'-':>7} {'-':>7} {'-':>7}  "
                continue
            p50, p90 = _percentiles(flat, (50, 90))
            past_metre = _share_over(flat, 1.0)
            row += f" {len(flat):>9,} {p50:>7.2f} {p90:>7.2f} {past_metre:>6.1%}  "
        lines.append(row.rstrip())
    if starved_band:
        # Not a gap in the data. An edge shorter than twice `--junction-m` has
        # no station that is not junction-adjacent, so the exclusion empties
        # the band by construction — which is the answer to the question this
        # table was built to ask, rather than a failure to answer it.
        lines.append(
            f"  ⚠️ a band is empty on the right: below {2 * junction_m:.0f} m an edge has no "
            f"station further than {junction_m:.0f} m from a node, so 'short edge' and "
            "'junction' are the same population here and cannot be separated this way"
        )

    lines.append("")
    lines.append(f"worst {_WORST} edges by p90 overhang, junction stations dropped:")
    lines.append(
        f"  {'edge':>6} {'len m':>7} {'n':>5} {'p90':>7} {'worst':>7}  {'source':<12} road"
    )
    ranked = sorted(
        (
            (edge_id, _percentiles(values, (90,))[0], values)
            for edge_id, values in away.items()
            if len(values) >= 3
        ),
        key=lambda item: -item[1],
    )
    answered: dict[int, list[str]] = defaultdict(list)
    for station in report.stations:
        answered[station.edge].append(station.source)
    for edge_id, p90, values in ranked[:_WORST]:
        source = _dominant(answered[edge_id])
        lines.append(
            f"  {edge_id:>6} {report.lengths.get(edge_id, 0.0):>7.1f} {len(values):>5} "
            f"{p90:>7.2f} {max(values):>7.2f}  {source:<12} "
            f"{report.names.get(edge_id, 'unnamed')}"
        )
    if bounds is not None:
        lines.extend(
            _render_width(
                report,
                bounds,
                max_ray_m=max_ray_m,
                rows=shipped_rows(report, bounds) if rows is None else rows,
            )
        )
    return "\n".join(lines)


def _render_width(
    report: Report, bounds: WidthBounds, *, max_ray_m: float, rows: list[EdgeWidth]
) -> list[str]:
    """The two-sided half (`Q95`), appended below the overhang report.

    Not behind a flag. CLAUDE.md already requires this tool's table pasted for a
    `lane_width_m` or carriageway-floor change, and behind a flag the pasted table
    would silently omit the one section that grades exactly those values.
    """
    spans = report.spans
    # 🔴 The bounds are applied HERE and never in `survey`. `report.spans` is
    # the unfiltered population, so `n` and the keeps are two views of one
    # list and cannot drift to opposite sides of a guard.
    over_ceiling = sum(1 for s in spans if s.width_m > bounds.max_m)
    under_floor = sum(1 for s in spans if s.width_m < bounds.hard_min_m)
    kept = len(spans) - over_ceiling - under_floor

    lines = ["", "measured span = BOTH published edges at one station, from ONE publisher"]
    lines.append(
        f"  {len(spans):,} of {report.stations_walked:,} stations were spanned "
        f"({report.width_coverage:.1%}, {max_ray_m:.1f} m ray), against "
        f"{report.measured:,} answered on the near side"
    )
    by_publisher = Counter(station.width_source for station in spans)
    spanned = ", ".join(f"{name} {count:,}" for name, count in by_publisher.most_common())
    lines.append(f"  spanned by: {spanned or 'nobody'}")
    if report.width_agreement:
        spread = _percentiles(report.width_agreement, (50, 90))
        lines.append(
            f"  both spanned {len(report.width_agreement):,} stations, disagreeing by p50 "
            f"{spread[0]:.2f} m, p90 {spread[1]:.2f} m — ⚠️ far fewer than the "
            f"{len(report.agreement):,} above, so the near side's cross-check does NOT carry over"
        )
    lines.append(f"  {report.width_no_span:,} stations no publisher spanned")

    lines.append("")
    lines.append(
        f"station span, recorded over the REFUSALS too — n {len(spans):,} exceeds the "
        f"{kept:,} kept, and max must exceed {bounds.max_m:.1f} m"
    )
    lines.append(
        f"  {'population':<24} {'n':>7} {'p50':>7} {'p90':>7} {'max':>7} "
        f"{'> ' + format(bounds.max_m, '.1f'):>8} {'< ' + format(bounds.min_m, '.1f'):>8}"
    )
    away = [s for s in spans if not s.near_junction]
    for label, population in (
        ("all spanned", spans),
        ("  direction both", [s for s in spans if report.directions.get(s.edge) == BOTH]),
        (
            "  direction forward",
            [s for s in spans if report.directions.get(s.edge) == FORWARD],
        ),
        ("junctions dropped", away),
        ("junctions only", [s for s in spans if s.near_junction]),
    ):
        values = [s.width_m for s in population]
        if not values:
            lines.append(f"  {label:<24} {0:>7}")
            continue
        p50, p90 = _percentiles(values, (50, 90))
        lines.append(
            f"  {label:<24} {len(values):>7,} {p50:>7.2f} {p90:>7.2f} {max(values):>7.2f} "
            f"{_share_over(values, bounds.max_m):>7.1%} {_share_under(values, bounds.min_m):>7.1%}"
        )
    lines.append(
        f"  refused: {over_ceiling:,} over {bounds.max_m:.1f} m, "
        f"{under_floor:,} under one through lane ({bounds.hard_min_m:.1f} m); kept {kept:,}"
    )

    # 🔴 The confounder the ceiling cannot see. Kept its own table because the
    # one-way population is most of the network and its number is not a
    # carriageway width.
    lines.append("")
    lines.append(
        "off-centre = |near - far| / span; a centreline inside ONE carriageway of an opposed pair"
    )
    lines.append(f"  {'band':<12} {'n':>7} {'span p50':>9} {'> ' + format(bounds.max_m, '.1f'):>8}")
    for low, high in _OFF_CENTRE_BANDS:
        values = [s.width_m for s in away if low <= s.off_centre < high]
        if not values:
            lines.append(f"  {f'{low:.2f}-{high:.2f}':<12} {0:>7}")
            continue
        lines.append(
            f"  {f'{low:.2f}-{high:.2f}':<12} {len(values):>7,} "
            f"{_percentiles(values, (50,))[0]:>9.2f} {_share_over(values, bounds.max_m):>7.1%}"
        )

    published = [row for row in rows if not row.refused]
    lines.append("")
    lines.append("per edge: median over non-junction spanned stations, n >= 3, THEN the refusal")
    lines.append(
        f"  {len(rows)} edges have a median; {len(rows) - len(published)} refused on it; "
        f"{len(published)} published"
    )
    for label, want in (
        ("two-way — a carriageway width", BOTH),
        ("one-way — a KERB-TO-KERB SPAN", FORWARD),
    ):
        values = [row.median_m for row in published if report.directions.get(row.edge) == want]
        if not values:
            continue
        p50, p90 = _percentiles(values, (50, 90))
        lines.append(f"  {label:<32} {len(values):>4} edges  p50 {p50:>6.2f}  p90 {p90:>6.2f}")
    if published:
        lines.append(_authored_gap([(row.edge, row.median_m) for row in published], report, "  "))
        below = [row.median_m for row in published]
        lines.append(
            f"  below TD's {bounds.min_m:.1f} m two-lane minimum: "
            f"{sum(1 for m in below if m < bounds.min_m)} of {len(below)} — "
            "reported, never refused (3.4.2.2)"
        )

    lines.extend(_render_pairs(rows, report, bounds))
    lines.extend(_render_crossing(rows, report, bounds))

    lines.append("")
    lines.append(
        f"lanes = span / a TPDM through lane, {bounds.lane_m[0]:.2f}-{bounds.lane_m[1]:.2f} m "
        "(4.3.9.8) — never / lane_width_m"
    )
    verdict = lane_verdict(published, report, bounds)
    lines.append(
        f"  the graph's lanes fall outside the bracket on {verdict.outside} of {len(published)} "
        f"({verdict.too_few} too few, {verdict.too_many} too many); "
        f"ambiguous on {verdict.ambiguous}"
    )
    lines.append(
        f"  ⚠️ NOT one population: {verdict.measured_disagreeing} of "
        f"{verdict.measured_total} PIPELINE-measured counts disagree with this survey's own "
        "bracket — two independent rays over one street, and a rise is where to go and look"
    )
    if verdict.floored_total:
        lines.append(
            f"     {verdict.floored_total} more are floored, which sit above their bracket BY "
            "CONSTRUCTION and are not disagreement — a pre-schema-11 bundle, since `Q114` "
            "removed the floor"
        )
    lines.append(
        "     the remaining rows are authored, and those are the invented count `Q19` has "
        "been narrowing"
    )
    lines.append(
        f"  3.4.2.7 findings — two-way, unambiguously odd, >= 3 lanes: {len(verdict.findings)}"
    )
    for edge_id, median in verdict.findings[:_WORST]:
        lines.append(f"    {edge_id:>6} {median:>7.2f} m  {report.names.get(edge_id, 'unnamed')}")

    lines.append("")
    lines.append(
        f"widest {_WORST} PUBLISHED edges by median span, junction stations dropped "
        f"({len(rows) - len(published)} refused rows not listed; they rank above every row here)"
    )
    lines.append(
        f"  {'edge':>6} {'n':>5} {'span':>7} {'refus':>6} {'offctr':>7} {'dir':<8} "
        f"{'source':<12} road"
    )
    # ⚠️ Published rows only. Ranked over everything, this listing is fifteen
    # escapes: a ray through a junction mouth is wider than any road, so the
    # refusals sweep the top and a reader never sees a street. `refused_share`
    # stays as a column because a kept edge can still be part escape.
    for row in published[:_WORST]:
        lines.append(
            f"  {row.edge:>6} {row.n:>5} {row.median_m:>7.2f} {row.refused_share:>5.0%} "
            f"{row.off_centre:>7.2f} {report.directions.get(row.edge, '?'):<8} "
            f"{row.source:<12} {report.names.get(row.edge, 'unnamed')}"
        )
    return lines


def _render_pairs(rows: list[EdgeWidth], report: Report, bounds: WidthBounds) -> list[str]:
    """The decomposition: a one-way span split back into two carriageways.

    🔴 **A third table with different rules, and it must not be pooled into the
    one above.** That one publishes a *span* on a one-way edge and says so; this
    one publishes a *width*, on the far smaller population where a partner was
    found on both sides. Averaging the two would restate `Q57`'s own
    generalisation — a property established on one population and quoted for
    another — which is the error the span table was careful about.
    """
    # ⚠️ **`== FORWARD` here and `not two_way` in `_render_crossing` are the same
    # test only because `BACKWARD` never reaches `roadgraph.json`** — `roads.py`
    # normalises it away by reversing the polyline. Were a third value to arrive,
    # this table would exclude those edges and that one would include them, and
    # `pipeline/carriageway.py` would refuse them outright. Pinned by
    # `test_a_backward_centreline_is_normalised_to_forward`.
    one_way = [row for row in rows if report.directions.get(row.edge) == FORWARD]
    # ⚠️ **Counted over `one_way`, not over every row, or the funnel lies.**
    # `_candidate` never looks at direction, so a two-way edge with an
    # anti-parallel neighbour votes and then cannot possibly be found back —
    # `_pair_up` gates on `(FORWARD, FORWARD)`. Counted over all rows, the drop
    # from voted to mutual conflates "the neighbour did not vote back" with "the
    # edge was two-way all along", which is the one thing this line reports.
    voted = [row for row in one_way if row.candidate is not None]
    mutual = [row for row in rows if row.partner is not None]
    decomposed = [row for row in rows if row.decomposed]

    lines = ["", "pairs: a one-way span split in two, own = 2 x the near ray, resolved both ways"]
    lines.append(
        f"  {len(one_way)} of {len(rows)} edges with a median are one-way; "
        f"{len(voted)} found a centreline within {bounds.pair_bearing_tolerance_deg:.0f} deg "
        f"of anti-parallel inside the ray cap; {len(mutual)} were found back"
    )
    if not mutual:
        lines.append("  no mutual pair — nothing to decompose")
        return lines

    residuals = [row.median_gap_m for row in mutual]
    negative = sum(1 for value in residuals if value < 0.0)
    p50, p90, top = _percentiles(residuals, (50, 90, 100))
    lines.append(
        f"  residual = span - both carriageways, over the {len(mutual)} mutual rows "
        f"(n exceeds the {len(decomposed)} read)"
    )
    lines.append(f"    p50 {p50:>6.2f}  p90 {p90:>6.2f}  max {top:>6.2f}")
    # 🔴 The reachable failure. The parts cannot exceed the whole, so a negative
    # residual is `own = 2 x near` failing on that pair rather than a wide road.
    lines.append(f"    negative — the split failing, not a finding about the city: {negative}")
    lines.append(
        f"    over {bounds.median_max_m:.1f} m, TD's widest transcribed separator (3.4.2.3): "
        f"{sum(1 for value in residuals if value > bounds.median_max_m)} — reported, never refused"
    )
    lines.append(
        f"    half outside TD's dual column ({bounds.hard_min_m:.1f}-{bounds.dual_max_m:.1f} m, "
        f"Table 3.4.2.1): {sum(1 for row in mutual if row.own_refused)}"
    )

    # 🔴 **What the negatives ARE, rather than only how many.** A residual near
    # minus the partner's own half is a span that never crossed the median: the
    # ray stopped at the far kerb of the edge's own carriageway, so `span` is
    # already one carriageway and there is nothing to split. That reads directly
    # off `off_centre`, which is why it is reported as the two populations'
    # distributions rather than as a new threshold — LOCKHART ROAD's three
    # shared-endpoint pairs all land here.
    for label, group in (
        ("refused", [row for row in mutual if row.median_gap_m < 0.0]),
        ("read", decomposed),
    ):
        if not group:
            continue
        centres = _percentiles([row.off_centre for row in group], (50, 90))
        lines.append(
            f"    off-centre of the {label:<8} rows: p50 {centres[0]:>5.2f}  p90 {centres[1]:>5.2f}"
        )

    spread = [row.span_disagreement_m for row in mutual]
    p50, p90, top = _percentiles(spread, (50, 90, 100))
    lines.append(
        f"  the two halves disagree about the span they both crossed: "
        f"p50 {p50:>5.2f}  p90 {p90:>5.2f}  max {top:>5.2f}"
    )

    if decomposed:
        widths = [row.own_m for row in decomposed]
        p50, p90 = _percentiles(widths, (50, 90))
        lines.append(
            f"  DECOMPOSED CARRIAGEWAY — a width, not a span   {len(decomposed):>4} edges  "
            f"p50 {p50:>6.2f}  p90 {p90:>6.2f}"
        )
        lines.append(_authored_gap([(row.edge, row.own_m) for row in decomposed], report, "    "))

    lines.append("")
    lines.append(f"widest {_WORST} DECOMPOSED carriageways")
    lines.append(f"  {'edge':>6} {'pair':>6} {'own':>7} {'span':>7} {'resid':>7} {'disag':>7} road")
    for row in sorted(decomposed, key=lambda row: -row.own_m)[:_WORST]:
        lines.append(
            f"  {row.edge:>6} {row.partner:>6} {row.own_m:>7.2f} {row.median_m:>7.2f} "
            f"{row.median_gap_m:>7.2f} {row.span_disagreement_m:>7.2f} "
            f"{report.names.get(row.edge, 'unnamed')}"
        )
    return lines


def _authored_gap(measured: list[tuple[int, float]], report: Report, indent: str) -> str:
    """The `measured - authored width_m` line, shared by the three tables that print one.

    ⚠️ **The values come in from the caller rather than being read off a row
    here, and that is the whole point.** The three callers measure different
    things — a kerb-to-kerb span, a decomposed half, a licensed width — so a
    version of this that took rows would have to know which table it was
    printing, and the branch would be the pooling those tables exist to avoid.
    What is shared is the arithmetic against `widths_authored` and the format,
    which is all that was ever the same.
    """
    gaps = [value - report.widths_authored.get(edge, 0.0) for edge, value in measured]
    p10, p50, p90 = _percentiles(gaps, (10, 50, 90))
    return (
        f"{indent}measured - authored width_m: p10 {p10:+.2f}  p50 {p50:+.2f}  "
        f"p90 {p90:+.2f}; wider on {_share_over(gaps, 0.0):.0%}"
    )


def _render_crossing(rows: list[EdgeWidth], report: Report, bounds: WidthBounds) -> list[str]:
    """Which one-way spans never crossed a median, and the widths that licenses.

    🔴 **A FOURTH table with different rules again, and the reason it exists is
    reach.** `_render_pairs` above can only speak about an edge whose opposed
    partner voted back — 110 rows — and it found that 96 of them refuse their
    own split because the ray stopped at the near kerb and never crossed. That
    is a statement about the *span*, and it does not need a partner to make: it
    reads off `beyond_m`, which every row with a median carries. This table is
    that statement applied to all of them, with the pairs kept as the check.

    ⚠️ **The check is a prediction, not a fit.** The two instruments were built
    for different questions and agree only if the reading is sound, so their
    disagreement is a finding — and 3.4.2.2 supplies an honest cause, since a
    real Hong Kong carriageway may sit below the manual's minimum.
    """
    with_median = [row for row in rows if not row.refused]
    # ⚠️ `not two_way` rather than `== FORWARD`, which `_render_pairs` uses —
    # equivalent only while `BACKWARD` cannot reach the graph. See there.
    one_way = [row for row in with_median if not row.two_way]
    lines = [
        "",
        "crossing: did the span reach PAST the carriageway its centreline sits in?",
        f"  beyond = span - own; uncrossed under {bounds.hard_min_m:.2f} m (4.3.9.8, one through "
        f"lane), crossed at {bounds.dual_min_m:.2f} m (Table 3.4.2.1, narrowest dual carriageway)",
    ]
    if not one_way:
        lines.append("  no published one-way row — nothing to classify")
        return lines

    beyond = [row.beyond_m for row in one_way]
    p10, p50, p90 = _percentiles(beyond, (10, 50, 90))
    lines.append(
        f"  beyond over the {len(one_way)} published one-way rows: "
        f"p10 {p10:+.2f}  p50 {p50:+.2f}  p90 {p90:+.2f}"
    )
    # Asked once per row and reused by every counter below, for `grouped`'s
    # reason: three separate passes could only ever agree by construction, and
    # a reader has to take that on trust rather than read it.
    verdict_of = {row.edge: row.crossing(bounds) for row in one_way}
    verdicts = Counter(verdict_of.values())
    counts = "  ".join(f"{name} {verdicts.get(name, 0)}" for name in _CROSSINGS)
    lines.append(f"  {counts}")

    # 🔴 The free cross-check, and it is free because the two instruments were
    # built for different questions. On a mutual pair the residual already says
    # whether the parts fit inside the whole; this rule says the same thing from
    # one side. ⚠️ `unresolved` makes no prediction and is counted apart rather
    # than scored as a miss — scoring it would grade the rule on rows it
    # declined to judge.
    predicted = [row for row in one_way if row.partner is not None]
    scored = [row for row in predicted if verdict_of[row.edge] != UNRESOLVED]
    if scored:
        agreed = sum(
            1 for row in scored if (verdict_of[row.edge] == UNCROSSED) == (row.median_gap_m < 0.0)
        )
        lines.append(
            f"  cross-check vs the pairs' own residual, over the {len(scored)} mutual rows it "
            f"predicts ({len(predicted) - len(scored)} unresolved, no prediction):"
        )
        lines.append(
            f"    agreed {agreed}, disagreed {len(scored) - agreed} — a finding to go and look "
            "at, never a bar to retune (3.4.2.2 permits a carriageway below the minimum)"
        )

    # ⚠️ Counted rather than assumed empty. Where a partner measured its own half
    # as under a through lane this row's residual inflates into the non-negative,
    # so both bases can fire and they disagree about the number — `own_m` against
    # the whole span. `basis` resolves it toward the partner; the count is what
    # says how often that mattered.
    overlap = sum(1 for row in one_way if row.decomposed and verdict_of[row.edge] == UNCROSSED)
    lines.append(f"  rows both decomposed and uncrossed — the two bases disagree: {overlap}")

    lines.append("")
    lines.append("published CARRIAGEWAY WIDTH by basis — ⚠️ not one population, see the code")
    lines.append(
        f"  {'basis':<20} {'n':>5} {'p50':>7} {'p90':>7} {'< ' + format(bounds.min_m, '.1f'):>8}"
    )
    # ⚠️ **Grouped over EVERY row with a median, not over the span-published
    # ones.** A decomposed half answers to the dual column and not to the span's
    # own ceiling, so two FLEMING ROAD rows are licensed here while their 16.56 m
    # span is refused above. Filtering to `with_median` first would drop them and
    # make this table disagree with `_render_pairs` about the same 14 rows.
    # ⚠️ One pass, and the basis is asked for ONCE per row. Three passes calling
    # `basis` again per name would let a row answer differently in two of them if
    # the rule ever stopped being a pure function of the row and the bounds —
    # `_sides` is single-called two hundred lines above for the same reason,
    # so that two readings "cannot disagree about what was hit".
    grouped: dict[str, list[EdgeWidth]] = defaultdict(list)
    for row in rows:
        grouped[row.basis(bounds)].append(row)

    published: list[tuple[int, float]] = []
    for name in _BASES:
        group = grouped.get(name, [])
        if not group:
            lines.append(f"  {name:<20} {0:>5}")
            continue
        widths = [row.carriageway_m(bounds) for row in group]
        published.extend((row.edge, width) for row, width in zip(group, widths, strict=True))
        p50, p90 = _percentiles(widths, (50, 90))
        lines.append(
            f"  {name:<20} {len(group):>5} {p50:>7.2f} {p90:>7.2f} "
            f"{_share_under(widths, bounds.min_m):>7.1%}"
        )
    lines.append(
        f"  {'-- licensed':<20} {len(published):>5} of {len(rows)} edges with a median; "
        f"{len(rows) - len(published)} carry a reading this cannot attribute"
    )
    if published:
        lines.append(_authored_gap(published, report, "  "))
    return lines


# Distance from a station to its nearer own end node. The last band is the
# population the shipped guard drops for a node that is NOT one of its own ends —
# the opposed carriageway's, a cross street passing close — which the opening
# rule never drops at all.
_NODE_BANDS = ((0.0, 4.0, "0-4 m"), (4.0, 8.0, "4-8 m"), (8.0, 12.0, "8-12 m"))

# Edge-length bands for what a rule gains. Finer than `_BANDS` at the short end,
# because the short end is the whole question: under 10 m an edge holds two
# stations at the 4 m spacing and no rule about junctions can give it three.
_GAIN_BANDS = ((0.0, 10.0, "<=10"), (10.0, 20.0, "10-20"), (20.0, 30.0, "20-30"))


def _render_mouths(
    report: Report,
    bounds: WidthBounds,
    *,
    junction_m: float,
    corners: list[float],
    shipped: list[EdgeWidth],
) -> list[str]:
    """`Q127`: read a junction by the side streets that leave it, not by a radius.

    🔴 **Graded before it is counted, on the edges that already have an answer.**
    Every edge with a readable median under the shipped rule is a reference: its
    near-node stations — the ones the guard throws away — are read against its
    own mid-block median. A rule that keeps stations whose error looks like the
    mid-block scatter is admitting readings; one whose kept rows read wide is
    admitting junction mouths, which is what `Q126`'s 10 m guard did to `e263`.

    ⚠️ **The in-opening column is the control, not decoration.** If the stations
    the rule drops do not read wide, the rule is not finding mouths and its
    clean kept column proves nothing.

    ⚠️ **It grades a rule for the survey; it publishes nothing.** The gains below
    are what `carriageway.py` would license under the same rule, and only if
    both copies of the survey moved together.
    """
    lines = [
        "",
        "junction openings (Q127): drop a station only where a side street's opening, "
        "grown by R, reaches it",
    ]
    if all(math.isnan(station.node_m) for station in report.spans):
        lines.append("  not measured: this city declares no width bounds to read a continuation by")
        return lines

    reference = {row.edge: row for row in shipped if not row.refused}
    scatter = mouth_noise(report, shipped)
    agree_m = _percentiles(scatter, (90,))[0] if scatter else 0.0
    p50, p90 = _percentiles(scatter, (50, 90))
    lines.append(
        f"  continuation = within {bounds.pair_bearing_tolerance_deg:.0f} deg of straight on; "
        "opening half-width = the side street's graph width_m / 2"
    )
    lines.append(
        f"  noise floor, mid-block leave-one-out over {len(reference)} readable edges: "
        f"n {len(scatter):,}  p50 {p50:.2f}  p90 {p90:.2f}  > 0.5 m {_share_over(scatter, 0.5):.1%}"
    )

    lines.append("")
    lines.append(
        f"  error = station span - its edge's mid-block median, over the stations the "
        f"{junction_m:.0f} m guard drops"
    )
    lines.append(
        f"  {'R m':>5} {'to own node':<12} {'kept n':>7} {'p50':>6} {'|p90|':>6} {'> 0.5':>6}"
        f"   {'opening n':>9} {'p50':>6} {'|p90|':>6} {'> 0.5':>6}"
    )
    dropped = [
        station
        for station in report.spans
        if station.near_junction and station.edge in reference and not math.isnan(station.node_m)
    ]
    for corner in corners:
        # The own-node bands hold only stations clear of every OTHER node, so a
        # row reads one question; the last row is the other question, whatever
        # the station's distance to its own ends.
        bands: list[tuple[str, Callable[[Station], bool]]] = [
            (
                label,
                lambda s, low=low, high=high: (
                    s.foreign_node_m > junction_m and low <= s.node_m < high
                ),
            )
            for low, high, label in _NODE_BANDS
        ]
        bands.append((f"other <={junction_m:.0f}", lambda s: s.foreign_node_m <= junction_m))
        for label, member in bands:
            kept: list[float] = []
            opening: list[float] = []
            for station in dropped:
                if not member(station):
                    continue
                error = station.width_m - reference[station.edge].median_m
                (opening if station.in_opening(corner) else kept).append(error)
            row = f"  {corner:>5.1f} {label:<12}"
            for errors in (kept, opening):
                if not errors:
                    row += f" {0:>7} {'-':>6} {'-':>6} {'-':>6}  "
                    continue
                middle = _percentiles(errors, (50,))[0]
                tail = _percentiles([abs(e) for e in errors], (90,))[0]
                row += (
                    f" {len(errors):>7,} {middle:>+6.2f} {tail:>6.2f} "
                    f"{_share_over([abs(e) for e in errors], 0.5):>5.1%}  "
                )
            lines.append(row.rstrip())

    lowest = min(corners)
    worst = sorted(
        (
            (abs(station.width_m - reference[station.edge].median_m), station)
            for station in dropped
            if not station.in_opening(lowest)
        ),
        key=lambda item: -item[0],
    )
    lines.append("")
    lines.append(
        f"  worst {_WORST} KEPT stations at R {lowest:.1f} m — a mouth leaking through reads here"
    )
    lines.append(
        f"  {'edge':>6} {'node m':>7} {'mouth m':>8} {'span':>6} {'median':>7} {'error':>7}  road"
    )
    for _, station in worst[:_WORST]:
        mouth = "-" if math.isnan(station.mouth_m) else f"{station.mouth_m:+.2f}"
        median = reference[station.edge].median_m
        lines.append(
            f"  {station.edge:>6} {station.node_m:>7.2f} {mouth:>8} {station.width_m:>6.2f} "
            f"{median:>7.2f} {station.width_m - median:>+7.2f}"
            f"  {report.names.get(station.edge, 'unnamed')}"
        )

    baseline = {row.edge: row.carriageway_m(bounds) for row in shipped if row.basis(bounds)}
    lines.append("")
    lines.append(
        "  what each rule licenses; 2 agreeing = two stations within the noise p90 "
        f"({agree_m:.2f} m)"
    )
    lines.append(
        f"  {'rule':<32} {'licensed':>8} {'authored':>8} "
        + " ".join(f"{label:>6}" for _, _, label in _GAIN_BANDS)
        + f" {'>30':>6} {'lost':>5} {'moved p90':>9} {'max':>6} {'> 0.5':>5}"
    )
    # Two axes, one loop each: which stations a rule admits, and how many of
    # them it needs. Every rule is read at both floors.
    floors = ((3, None, "n >= 3"), (2, agree_m, "2 agreeing"))
    rules: list[tuple[str, Callable[[Station], bool]]] = [
        (f"{junction_m:.0f} m guard", _away_from_junction)
    ]
    for corner in corners:

        def keep(station: Station, corner: float = corner) -> bool:
            return not station.in_opening(corner)

        def guarded(station: Station, corner: float = corner) -> bool:
            return not station.in_opening(corner) and station.foreign_node_m > junction_m

        rules.append((f"openings R {corner:.1f}", keep))
        rules.append((f"  + other nodes {junction_m:.0f} m", guarded))
    for rule, keep_rule in rules:
        for minimum_n, agree, floor in floors:
            rows = edge_widths(report, bounds, minimum_n=minimum_n, keep=keep_rule, agree_m=agree)
            licensed = {row.edge: row.carriageway_m(bounds) for row in rows if row.basis(bounds)}
            authored = [
                edge
                for edge in licensed
                if report.width_sources.get(edge, "authored") == "authored"
            ]
            counts = [
                sum(1 for edge in authored if low < report.lengths.get(edge, 0.0) <= high)
                for low, high, _ in _GAIN_BANDS
            ]
            longer = sum(
                1 for edge in authored if report.lengths.get(edge, 0.0) > _GAIN_BANDS[-1][1]
            )
            lost = sum(1 for edge in baseline if edge not in licensed)
            moved = [abs(licensed[edge] - baseline[edge]) for edge in baseline if edge in licensed]
            tail = _percentiles(moved, (90,))[0] if moved else float("nan")
            lines.append(
                f"  {f'{rule}, {floor}':<32} {len(licensed):>8} {len(authored):>8} "
                + " ".join(f"{count:>6}" for count in counts)
                + f" {longer:>6} {lost:>5} {tail:>9.2f} {max(moved, default=0.0):>6.2f} "
                f"{sum(1 for m in moved if m > 0.5):>5}"
            )
    lines.append(
        "  ⚠️ 'authored' counts edges roadgraph.json left authored; the tool and the pipeline "
        "license slightly different sets, so read a rule against the guard row, not against 444"
    )
    return lines


def write_widths(
    rows: list[EdgeWidth], report: Report, bounds: WidthBounds, destination: Path
) -> int:
    """The per-edge rows as JSON, for the decision this tool cannot make.

    ⚠️ **`etl/out/` is gitignored**, so this is a local artefact exactly as
    `facade_lab.json` is — re-running the tool is the only way back, and no build
    reads it. It exists because the assignment that follows needs a machine
    readable answer, and pasting a table into a decision record is not one.

    ⚠️ **Every row, decomposed or not, with the flags that say which.** Writing
    only the readable rows would hand the next reader a file in which the
    refusals never happened.

    🔴 **Every float goes through `_number` and `allow_nan` is off.** A NaN is
    reachable on more fields than the obviously-optional ones — `off_centre` is
    NaN on a zero-width span, and a median over a list holding one is NaN too —
    and `json.dumps` writes it as a bare `NaN` token that Python reads back and
    every strict parser rejects. A file promising a machine-readable answer may
    not be one Python alone can read; `allow_nan=False` is what makes a field
    added later raise here rather than ship broken.
    """

    def _number(value: float) -> float | None:
        return None if math.isnan(value) else round(value, 3)

    payload = [
        {
            "edge": row.edge,
            "road": report.names.get(row.edge, ""),
            "direction": report.directions.get(row.edge, ""),
            "n": row.n,
            "span_m": _number(row.median_m),
            "own_m": _number(row.own_m),
            # ⚠️ **`carriageway_m` is null on most rows and that is the point of
            # the file.** A reader that wants only the attributable widths
            # filters on it; one that wants to know what was refused, and on
            # which of the three verdicts, has `crossing` and `beyond_m` beside
            # it. Writing only the licensed rows would hand the next reader a
            # survey in which nothing was declined.
            "beyond_m": _number(row.beyond_m),
            "crossing": row.crossing(bounds),
            "basis": row.basis(bounds),
            "carriageway_m": _number(row.carriageway_m(bounds)),
            "off_centre": _number(row.off_centre),
            "partner": row.partner,
            "candidate": row.candidate,
            "median_gap_m": _number(row.median_gap_m),
            "span_disagreement_m": _number(row.span_disagreement_m),
            "span_refused": row.refused,
            "own_refused": row.own_refused,
            "decomposed": row.decomposed,
            # ⚠️ Was `lanes_authored`, and the name stopped being true at
            # schema 6 — part of the region carries a measured count now, so
            # the source rides beside it (`Q94`).
            "lanes_published": report.lanes.get(row.edge),
            "lanes_source": report.lanes_source.get(row.edge, "authored"),
            "width_m_authored": report.widths_authored.get(row.edge),
            "source": row.source,
        }
        for row in rows
    ]
    destination.write_text(json.dumps(payload, indent=1, sort_keys=True, allow_nan=False))
    return len(payload)
