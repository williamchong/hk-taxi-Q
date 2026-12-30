"""What the roads stage says it did: `RoadReport`, a line a counter.

Moved verbatim out of `roads.main` (`Q345`), where it was 330 of the stage's
1,880 lines. The report is `roads.py`'s; this reads it and writes nothing.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Iterable
from typing import TYPE_CHECKING

import numpy as np

from pipeline.config import Config

if TYPE_CHECKING:
    from pipeline.roads import RoadReport

# The stage's own logger, so a run reads as one log whichever module wrote it.
log = logging.getLogger("pipeline.roads")


def _by_basis(values: Iterable[str]) -> str:
    """A basis histogram for one log line, commonest first.

    Both the width and the lane count report which rule licensed each edge, and
    a reader needs the split rather than the total — a two-way span and a
    one-way one that never crossed a median are different measurements, and
    pooling them is `Q57`'s generalisation.
    """
    counted = sorted(Counter(values).items(), key=lambda kv: -kv[1])
    return ", ".join(f"{count} {name}" for name, count in counted) or "nothing"


def log_report(city: Config, report: RoadReport) -> None:
    log.info(
        "%d centreline parts read, %d clipped away, %d edges over %d nodes, %d turn restrictions",
        report.read,
        report.clipped,
        len(report.edges),
        len(report.nodes),
        len(report.turn_restrictions),
    )
    log.info(
        "  join: %d owned edges cross into a neighbour, %d foreign edges published, "
        "%d runs in the margin dropped, %d owned stations beyond the reach, "
        "%d turns with a foreign pivot, %d owners decided by the outer strip",
        report.owned_crossing,
        len(report.foreign_edges),
        report.margin_dropped,
        report.stations_beyond_reach,
        report.turns_foreign_pivot,
        report.owner_fallback,
    )
    log.info(
        "  %d vertices simplified to %d (%.1f%%)",
        report.vertices_read,
        report.vertices_kept,
        100.0 * report.vertices_kept / max(1, report.vertices_read),
    )
    if report.street_classes or report.street_no_code or report.street_no_segment:
        log.info(
            "  street class: %s; %d runs carry no street code, %d no same-code segment in reach",
            ", ".join(f"{count} {name}" for name, count in sorted(report.street_classes.items())),
            report.street_no_code,
            report.street_no_segment,
        )
    if report.kerbside is not None:
        found = report.kerbside
        by_kind = ", ".join(
            f"{metres:.0f} m {kind}" for kind, metres in sorted(found.metres_by_kind.items())
        )
        log.info(
            "  kerbside: %d of %d no-stopping features painted, %s across %d edge sides",
            found.features_painted,
            found.features_read,
            by_kind or "nothing",
            found.sides_covered,
        )
        log.info(
            "    %.0f m sampled, %.0f m once overlapping features merged, %.0f m published; "
            "%d runs under the minimum dropped (%.0f m)",
            found.metres_sampled,
            found.metres_deduped,
            found.metres_published,
            found.runs_dropped,
            found.metres_dropped,
        )
        refused = ", ".join(
            f"{metres:.0f} m as type {code}"
            for code, metres in sorted(found.metres_refused.items())
        )
        if refused:
            log.info("    refused: %s", refused)
        if found.samples_unassigned:
            log.warning(
                "    %d in-region samples found no edge within the offset guard",
                found.samples_unassigned,
            )
    if report.carriageway is not None:
        width = report.carriageway
        log.info(
            "  carriageway: %d of %d edges measured (%s); %d spanned and unattributed, "
            "%d under TD's %s m minimum — reported, never refused",
            width.measured,
            width.edges_walked,
            _by_basis(width.basis.values()),
            width.unattributed,
            width.under_minimum,
            f"{city.carriageway_survey.width_bounds.min_m:.1f}",
        )
        log.info(
            "    %d of %d stations spanned by one publisher; the rest keep the authored width",
            width.stations_spanned,
            width.stations_walked,
        )
        log.info(
            "    by publisher: %s — ⚠️ NOT one measurement, see `Edge.width_publisher`",
            _by_basis(width.publishers[edge_id] for edge_id in width.assigned_m),
        )
        # ⚠️ **The refusal is the half worth reading and it is reachable at zero**
        # (`Q72`), so this prints both sides rather than the admissions alone —
        # a build where every two-station edge happened to agree and one where
        # the test was deleted log the same admitted count.
        if width.strip_rings:
            # ⚠️ **`unconfirmed` is the counter the design rests on**, not
            # `published`: the strip alone reads |p90| 2.53 m and is no better
            # than the invented width, so a fall towards zero means the
            # confirmation has stopped confirming rather than that the reading
            # improved. `on measured` must stay 0 — the offer is filtered before
            # it and `_confirmed` asserts it — and it is printed so the filter is
            # visible rather than assumed.
            log.info(
                "    HyD strip: %d rings read (%d stations they cover nothing at), %d edges "
                "measured (%d refused under-covered, %d all junction mouth); %d published "
                "confirmed, %d unconfirmed, %d outside TD's bounds, "
                "%d on an edge a ray already measured",
                width.strip_rings,
                # ⚠️ **Not a coverage failure.** HyD does not tile the whole region —
                # `Q104` records HKCEC standing on no HyD carriageway at all — so this
                # is the ceiling on what the strip can ever reach, not a defect.
                width.strip_stations_unsurveyed,
                width.strip_read,
                width.strip_under_covered,
                width.strip_all_mouth,
                len(width.confirmed_by),
                width.strip_unconfirmed,
                width.strip_outside_bounds,
                len(width.strip_agreement_m),
            )
            if width.strip_agreement_m:
                # ⚠️ **Graded, never gated.** These edges publish the RAY's answer
                # whatever this says, so a widening spread is a finding to go and
                # look at rather than a bar. And it is agreement about the long
                # edges a ray could reach, not about the short ones the strip is
                # published on — `Q127` is the reading that grades those.
                gap = np.array(width.strip_agreement_m)
                log.info(
                    "      where BOTH read one edge (%d): |strip - ray| p50 %.2f p90 %.2f "
                    "max %.2f m — recorded, never gated",
                    len(gap),
                    float(np.median(gap)),
                    float(np.percentile(gap, 90)),
                    float(gap.max()),
                )
            log.info(
                "      confirmed by: %s — ⚠️ the ray survey is NOT among them (`Q127`)",
                _by_basis(width.confirmed_by.values()),
            )
        log.info(
            "    two-station licence: %d edges admitted, %d refused, at this region's own "
            "leave-one-out p90 of %s",
            width.stations_two_agreeing,
            width.stations_two_disagreeing,
            "nothing — no scatter, so nothing extra is licensed"
            if width.agree_m is None
            else f"{width.agree_m:.2f} m",
        )
        if width.deck_span_m:
            # ⚠️ **A different truth side from every line above** — the model
            # rather than a publisher's plan line — so it is logged apart rather
            # than folded into the coverage figures, which count only the edges
            # a publisher spanned.
            spans = np.array(list(width.deck_span_m.values()))
            offsets = np.array(list(width.deck_offset_m.values()))
            log.info(
                "    deck: %d off-grade edges measured against their own structure; "
                "span p50 %.2f m, offset p50 %+.2f m (right of travel), |offset| max %.2f m",
                len(spans),
                float(np.median(spans)),
                float(np.median(offsets)),
                float(np.abs(offsets).max()),
            )
            log.info(
                "      %d stations on a deck (%d clipped by the walk), %d with the centreline "
                "off it entirely, %d shared with an opposed road and cut to the middle, %d too "
                "narrow to share (Q306), %d edges unmeasured and left authored (Q103)",
                width.deck_stations_on,
                width.deck_stations_saturated,
                width.deck_stations_off,
                width.deck_stations_shared,
                width.deck_stations_unshared,
                width.deck_edges_unmeasured,
            )
        log.info(
            "    lanes: %d of %d measured widths resolve under TPDM %.2f-%.2f m (%s); "
            "%d ambiguous keep the authored count, %d odd two-way — reported, never corrected",
            len(width.lanes),
            width.measured,
            city.carriageway_survey.width_bounds.lane_m[0],
            city.carriageway_survey.width_bounds.lane_m[1],
            _by_basis(width.lanes_basis.values()),
            width.lanes_unresolved,
            len(width.lanes_odd_two_way),
        )
        # 🔴 **Logged rather than merely computed, which is why the property
        # exists at all** (`Q114`): its predecessor `lanes_floored` was defined
        # and read by nothing. These are the edges `RoadGraph.lane_offset`'s own
        # floor now stands over, and the only place a reader sees how many.
        log.info(
            "      %d measured widths resolve to a SINGLE lane — no lane line is drawn down "
            "them, and RoadGraph.lane_offset floors the driving line off their centreline "
            "(Q114)",
            width.lanes_single,
        )
        if width.deck_lane_ceiling:
            # 🔴 **Derived from the `lanes_source` this stage actually wrote, not
            # from a list the survey kept.** The survey can only see the
            # *authored* count, and the cap is applied to whatever count stands —
            # the ray-licensed one where there is one — so a list built there
            # names a population this code does not act on. Counting the field
            # that was written makes the two agree by construction.
            log.info(
                "      deck ceiling: %d of %d measured decks hold fewer lanes than the "
                "speed-limit table authored, and are cut to it (Q114)",
                sum(1 for edge in report.edges if edge.lanes_source == "deck_capped"),
                len(width.deck_lane_ceiling),
            )
        log.info(
            "    lane rows: %d edges carry turn arrows; %d resolved an ambiguous bracket, "
            "%d agree with the count the width published, %d state a single arrow — not a row",
            len(width.lane_rows),
            width.lanes_ambiguous - width.lanes_unresolved,
            len(width.lanes_row_agreeing),
            len(width.lanes_row_single),
        )
        log.info(
            "      %d state fewer lanes than the width brackets (an unpainted lane), %d state "
            "more (a finding) — both reported, never used",
            len(width.lanes_row_below_bracket),
            len(width.lanes_row_over_bracket),
        )
        log.info(
            "      %d edges with NO measured width raise the authored count to their row "
            "(arrows_unmeasured), %d rows sit at or under it — a lower bound, unused (Q130)",
            len(width.lanes_unmeasured),
            len(width.lanes_row_unmeasured_not_above),
        )
        # 🔴 Derived from the field this stage wrote, for the reason the deck
        # ceiling's line gives: the split is decided against the count that
        # stands, and only `_reassign` knows what stood.
        log.info(
            "      %d two-way edges publish the split their arrows state (lanes_forward), "
            "%d of them a count 3.4.2.7 had struck out and the row put back (Q126)",
            sum(1 for edge in report.edges if edge.lanes_forward is not None),
            len(width.lanes_row_odd_two_way),
        )
    log.info(
        "  largest component holds %d of %d nodes (%.1f%%), %d components in all",
        max(report.components, default=0),
        len(report.nodes),
        100.0 * report.connectivity,
        len(report.components),
    )
    if report.edges_sampled or report.ends_lifted:
        # Two lines because the populations differ: the first counts off-grade
        # edges only, and `vertices_added` spans those and the lifted level-0
        # ones together.
        log.info(
            "  %d off-grade edges took their height from the structure, sampled directly at "
            "%d stations",
            report.edges_sampled,
            report.vertices_sampled,
        )
        log.info(
            "  %d level-0 ends lifted onto a ramp; resampling added %d stations across both",
            report.ends_lifted,
            report.vertices_added,
        )
        log.info(
            "  %d of them carried on past a touch of the ground to the structure's foot, "
            "%d let down from a structure that stops in the air, %d refused for not landing "
            "inside their edge",
            report.ends_carried_on,
            report.ends_let_down,
            report.ends_not_let_down,
        )
        log.info(
            "  %d stations published as resting on structure, drawn at their authored width",
            report.vertices_on_structure,
        )
        # Both counts on one line, because the pair is the finding rather than
        # either number: they measure different things and the gap between them
        # is the population `Q23`'s flag could never reach.
        log.info(
            "  %d stations bounded by structure within %.2f m, in the %.2f-%.2f m band above "
            "the ribbon (Q19) - a different question from the line above, not a subset",
            report.vertices_structure_bounded,
            city.roads.deck.bound_reach_m,
            city.roads.deck.bound_low_m,
            city.roads.deck.bound_high_m,
        )
    if report.touchdown_grade_pct and city.roads.deck is not None:
        # Both halves on one line, because the refusals are the reason the
        # distribution can be trusted and a line reporting only the keeps is the
        # clean sweep `Q90` warns this counter must not be able to report. The
        # second half of the test is a type narrowing: no end can be graded by a
        # city that samples no decks.
        median, worst = np.percentile(report.touchdown_grade_pct, (50, 100))
        log.info(
            "  %d off-grade ends descended to grade, %d refused over %.1f%%, %d brought down "
            "over it by name, %d with no street to land on; graded across %d at median %.1f%%, "
            "max %.1f%%",
            report.ends_descended,
            report.ends_over_grade,
            city.roads.deck.touchdown_max_grade_pct,
            report.ends_steep,
            report.ends_no_target,
            len(report.touchdown_grade_pct),
            median,
            worst,
        )
    if report.edges_uncovered:
        log.info(
            "  %d off-grade edges have no structure under them; %d drawn between the roads at "
            "their ends, the rest on the level's flat offset",
            report.edges_uncovered,
            report.edges_bridged,
        )
    if report.ends_landed or report.ends_unlanded:
        log.info(
            "  %d at-grade ends raised to meet a deck above them (P4-3), lift max %.2f m; "
            "%d could not land inside their edge",
            report.ends_landed,
            max(report.landed_lift_m, default=0.0),
            report.ends_unlanded,
        )
    if report.approaches:
        log.info(
            "  %d tunnel approaches cut off their bore and drawn as streets (Q359): %s",
            len(report.approaches),
            ", ".join(
                f"e{i} {length:.0f} m"
                for i, length in zip(report.approaches, report.approach_m, strict=True)
            ),
        )
    if report.bores_graded:
        log.info(
            "  %d bores open at both ends drawn between their mouths (Q351): %s, a floor moved "
            "%.2f m at most; %d at-grade ends under a roof brought down to the mouth",
            len(report.bores_graded),
            ", ".join(f"e{i}" for i in report.bores_graded),
            report.bore_moved_m,
            report.bore_ends_lowered,
        )
    if report.edges_followed:
        log.info(
            "  %d at-grade edges follow the ground; thinning kept %d of the %d stations offered",
            report.edges_followed,
            report.vertices_followed,
            report.vertices_offered,
        )
    if report.turns_unresolved:
        log.warning("  %d turn restrictions had no shared node", report.turns_unresolved)
    if report.vertices_off_terrain:
        log.warning("  %d vertices fell outside the terrain", report.vertices_off_terrain)
    if report.vertices_gated:
        log.warning(
            "  %d structure samples sat under the terrain and were refused", report.vertices_gated
        )
