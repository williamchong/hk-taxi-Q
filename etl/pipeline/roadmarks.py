"""Published stop and give-way lines, drawn as their own mesh (`P3-23`).

`P3-20` put **GIVE WAY / 讓** on 74 plates and there was no give-way line on the
carriageway under any of them. `DTAD_RD_MARK_LINE` publishes all three
transverse markings — `RM1011` STOP LINE x120, `RM1012` STOP LINES x8,
`RM1013` GIVE WAY LINES x83, 1,673 m in region — as surveyed polylines that are
straight to four decimal places and, but for two, at grade.

The shape of the stage is `boxjunctions.py`'s and the argument for a separate
mesh is `arrows.py`'s, in its strongest form. `ARCHITECTURE.md` records that
`road_markings.tres`'s 6 m junction fade "blanks exactly the approach an arrow
is about" and that the 6,051 m² cap overlap re-exposes anything drawn on a cap.
A stop line is more exposed to both than an arrow is: it lives *at* the
junction, on the cap, inside the fade.

Three things differ from box junctions, and each is recorded where it bites:

- 🔴 **The host is chosen by transversality, not by proximity**, which is the
  one place this stage departs from every other consumer of this geodatabase.
  See `transverse_host` for the measurement — the nearest-edge join is wrong on 44% of
  stop lines and 43% of give-way lines, because a bar across a minor road's
  mouth lies a metre off the *major* road's kerb.
- **The width is convention and the extent is published**, so the bar is drawn
  at its surveyed length and never stretched to the drawn kerb. The honest cost
  is underfill: the ribbon is 1.6x wide, so a bar that spans the real
  carriageway stops short of the drawn one. `underfill_m` publishes it.
- **A double line is drawn symmetric about the published polyline**, because
  the source publishes one line per feature and nothing says which of the two
  it is. `config.RoadMark.band_offsets_m` carries the reading and its 0.2 m
  cost.

⚠️ **Nothing here invents a marking.** The region publishes 209 at-grade bars
against 393 junction nodes of three and four arms each; a fallback keyed on
topology would be wrong many times over, and every one of its mistakes would
render as a perfectly good stop line.
"""

from __future__ import annotations

import argparse
import logging
from dataclasses import replace
from pathlib import Path

from pipeline.buildings import union
from pipeline.config import Config, load_config
from pipeline.documents import read_document, write_document
from pipeline.drawnsurface import DrawnSurface
from pipeline.gltf import MeshData, write_glb
from pipeline.mesh import merge
from pipeline.meshbuild import (
    Cell,
    CellBuilder,
    cell_name,
)
from pipeline.polyline import Segments
from pipeline.roadmark_bands import (  # noqa: F401
    ROADMARKS_MATERIAL,
    ROADMARKS_MESH_NAME,
    DeckReport,
    Marking,
    Network,
    RoadMarkReport,
    UnderDeck,
    _check_marks_clear_the_lattice,
    _cuts,
    _deck_runs,
    _drawn_widths,
    _import_quantum_m,
    _on_its_own_carriageway,
    _place,
    _runs,
    band_quads,
    read_markings,
    transverse_host,
)
from pipeline.roadmark_bores import BoreLineReport, draw_bores
from pipeline.roadmark_decks import (  # noqa: F401
    _deck_document,
    _place_on_deck,
    draw_decks,
)
from pipeline.roadmark_joins import (  # noqa: F401
    _check_join_partition,
    _covered,
    _gaps_between,
    draw_opposed_joins,
    opposed_joins,
)
from pipeline.roads import ROADGRAPH_NAME, read_graph
from pipeline.surface import SURFACE_MANIFEST_NAME, SURFACE_MANIFEST_SCHEMA, downward_facing

log = logging.getLogger(__name__)

ROADMARKS_NAME = "roadmarks.glb"
ROADMARKS_MANIFEST_NAME = "roadmarks.json"
# 2 since `Q125`: the asset carries the inferred join between opposed
# carriageways as well as the surveyed markings, and the `join` block is what
# says how much of it. A v1 reader takes `drawn_by_id` for everything in the
# mesh, which stops being true the moment a region names an `opposed_join_mark`
# — not a field it can miss, but a quantity it would under-report.
#
# 3 since `P3-40` (`Q135`): `roadmarks.glb` is one mesh per plan cell, no longer
# one primitive. A v2 reader that takes the first mesh for the layer — which is
# what `single_primitive` graded — reads one cell of it.
ROADMARKS_MANIFEST_SCHEMA = 3


def build_region(
    city: Config,
    region_id: str,
    *,
    sources_root: Path | None = None,
    out_root: Path | None = None,
) -> RoadMarkReport:
    """Read the region's published transverse markings and write `roadmarks.glb`."""
    spec = city.road_marks
    report = RoadMarkReport()
    out_dir = city.out_dir(region_id, out_root)
    if spec is None:
        # Not an error, and the same shape `tramway`, `arrows`, `boxjunctions`
        # and `railings` all take: a city whose estate publishes no transverse
        # markings ships none rather than inferring them.
        log.info("city '%s' declares no road_marks block; nothing to draw", city.id)
        _write_manifest(out_dir, city, region_id, report)
        return report

    transform = city.game_transform(region_id)
    region_high = city.region_high(region_id)
    on_deck: list[Marking] = []
    markings = read_markings(
        city,
        spec,
        region_id,
        transform,
        region_high,
        report,
        sources_root=sources_root,
        deck=on_deck,
    )

    graph = read_graph(out_dir / ROADGRAPH_NAME, city.id, region_id)
    # Level 0 only, the restriction every snap in the pipeline makes (`Q15`): a
    # bar under a flyover belongs to the street it is painted on, not the deck.
    edges = [edge for edge in graph["edges"] if int(edge["elevation_level"]) == 0]
    segments = Segments.of(edges)
    surface = read_document(
        out_dir / SURFACE_MANIFEST_NAME,
        SURFACE_MANIFEST_SCHEMA,
        f"python -m pipeline.surface --region {region_id}",
    )
    network = Network.of(segments, _drawn_widths(surface))
    # The road as `surface.py` actually drew it (`Q92`) — the same level
    # restriction as `edges` above, applied to the caps too. A stop line lives
    # *at* a junction mouth, so more of this layer stands on cap tarmac than of
    # any other, and the blend it replaced was furthest wrong exactly there.
    drawn = DrawnSurface.of(surface, level=0)
    # What is drawn OVER the street: one reader per level above 0 that draws
    # anything, so a station past a touchdown can be told from one past a kerb
    # (`stations_on_drawn_structure`). Levels at or below 0 are excluded — a
    # bore under a void is not structure over it — and `of` refuses an empty
    # level, so the list is `levels_drawn`'s and never `elevation_levels`'.
    above = list(DrawnSurface.decks(surface).values())

    builder = CellBuilder(ROADMARKS_MATERIAL, spec.cell_m)
    # Each painted marking's pieces the street refused under a drawn deck (`Q378`).
    to_decks: list[tuple[Marking, list[UnderDeck]]] = []
    report.import_quantum_m = round(_import_quantum_m(markings), 6)
    thinness_bar_m = 2.0 * report.import_quantum_m
    _check_marks_clear_the_lattice(spec, thinness_bar_m)
    # The two halves of the survey the inferred join yields to (`Q125`): what
    # was drawn, which the join is cut around, and what was refused, which it
    # is drawn over and books a metre against. Both are gathered in the loop
    # below rather than by a second pass, so the join can never disagree with
    # this stage about what it drew.
    join_mark = spec.opposed_join
    surveyed: list[Marking] = []
    refused: list[Marking] = []
    # Every surveyed marking the street drew: what a bore carries a line from.
    painted: list[Marking] = []
    for marking in markings:
        # 🔴 **Any surveyed DIVIDER, not the join's own mark** (`Q132`): with
        # `RM1001` the only longitudinal row the two were one test, and once a
        # broken line can run between two flows the invented double white would
        # be painted on top of it.
        wanted = join_mark is not None and marking.mark.divides_flows
        turn = marking.turn_deg
        if turn is not None and marking.mark.chevron_turn_deg is not None:
            if marking.is_chevron:
                low = report.chevron_straightest_deg
                report.chevron_straightest_deg = turn if low is None else min(low, turn)
            else:
                high = report.outline_sharpest_deg
                report.outline_sharpest_deg = turn if high is None else max(high, turn)
        host = transverse_host(network, marking, spec)
        if host is None:
            report.no_edge_in_range += 1
            continue
        report.host_disagreement += int(host.disagrees)
        # Recorded before the bearing guard — `n` past `drawn` is the proof the
        # distribution can read outside its own filter (`Q58`).
        if not marking.mark.oblique:
            report.axis_residual_deg.append(host.residual_deg)
        # 🔴 **A longitudinal marking must lie ON the road it is hosted to, and
        # the bar is that road's own drawn half-width rather than a number.**
        # Where a level-0 ramp climbs beside a street — heights climb up to
        # 7.87 m along one edge, and 16 others stand on structure — two drawn
        # ribbons stack in plan, and `DrawnSurface.sample` reads the higher
        # (its rule for every overlap) with nothing published to say the line
        # is on that one rather than the lower. A transverse bar is allowed its
        # distant host on purpose (it starts on the far kerb of a four-lane
        # mouth); a line painted *along* a carriageway has no such licence, so
        # this refuses rather than places it wrong (`Q54`).
        if not _on_its_own_carriageway(marking, host):
            report.host_off_carriageway += 1
            off = report.host_off_carriageway_m_by_id
            off[marking.mark.id] = off.get(marking.mark.id, 0.0) + marking.length_m
            if wanted:
                refused.append(marking)
            continue
        if host.residual_deg > spec.bearing_tolerance_deg:
            # Off the axis this marking is supposed to lie on. Transverse, the
            # region's extremes are a 56.9 m `RM1013` lying 78.8 deg off square
            # and a 33.8 m `RM1011` at 88.7; longitudinal, it is a double white
            # line whose nearest road runs across it. Either way a marking this
            # stage has no reading of, refused rather than turned onto a road,
            # which would be an invented marking in `Q54`'s sense.
            report.no_host_on_axis += 1
            if wanted:
                refused.append(marking)
            continue

        if wanted:
            surveyed.append(marking)
        painted.append(marking)
        heights: list[float] = []
        under_deck: list[UnderDeck] = []
        for quad in band_quads(marking, spec):
            heights.extend(
                _place(builder, drawn, quad, spec.lift_m, report, thinness_bar_m, above, under_deck)
            )
        if under_deck:
            to_decks.append((marking, under_deck))

        if marking.is_chevron:
            report.chevrons += 1
            report.chevron_m += marking.length_m
        report.drawn += 1
        report.drawn_by_id[marking.mark.id] = report.drawn_by_id.get(marking.mark.id, 0) + 1
        length = marking.length_m
        report.drawn_m_by_id[marking.mark.id] = (
            report.drawn_m_by_id.get(marking.mark.id, 0.0) + length
        )
        report.mark_length_m.append(length)
        report.host_distance_m.append(host.distance_m)
        # 🔴 **Transverse only, because it is `host width - marking length` and a
        # longitudinal marking's length is measured along the road rather than
        # across it.** Pooled, RM1001's 26.7 m median line against a 10.24 m
        # carriageway would post a -16 m "underfill" and drag a distribution
        # whose whole content is how far a stop line falls short of its own
        # kerb — `Q57`'s two populations under one number, in the one field
        # that cannot survive it.
        if marking.mark.transverse:
            report.underfill_m.append(host.width_m - length)
        if heights:
            report.height_spread_m.append(max(heights) - min(heights))

    # 🔴 **After the survey, because it yields to it.** The joins are built from
    # `surface.py`'s pairing and drawn only where nothing surveyed covers them,
    # so the surveyed set has to be complete before the first metre of invented
    # line is cut (`Q125`).
    draw_opposed_joins(
        builder,
        opposed_joins(surface, edges, spec),
        surveyed,
        refused,
        spec,
        drawn,
        above,
        report,
        thinness_bar_m,
    )
    _check_join_partition(report)

    street = builder.build(ROADMARKS_MESH_NAME, thinness_bar_m, report)
    # 🔴 **The decks' paint is a second builder merged in, never more polygons
    # in the first** (`P3-37`): `build` writes `slivers_dropped` into the report
    # it is handed, and the level-0 report must not move. Merged cell by cell,
    # the street's half first, so level-0 stays an identical prefix of each.
    on_decks = draw_decks(
        graph, surface, on_deck, spec, report.deck, thinness_bar_m, under_deck=to_decks
    )
    # And the bores' carried lines a third (`Q352`), on the same terms.
    carried = BoreLineReport()
    in_bores = draw_bores(graph, surface, drawn, painted, spec, carried, thinness_bar_m)
    if carried.bores:
        report.bore = carried
    meshes = [
        _cell_mesh(cell, street.get(cell), on_decks.get(cell), in_bores.get(cell))
        for cell in sorted(street.keys() | on_decks.keys() | in_bores.keys())
    ]
    if meshes:
        for mesh in meshes:
            inverted, inverted_m2 = downward_facing(mesh)
            report.inverted += inverted
            report.inverted_area_m2 += inverted_m2
        report.triangles = sum(mesh.triangle_count for mesh in meshes)
        report.vertices = sum(len(mesh.positions) for mesh in meshes)
        report.cells = len(meshes)
        report.cell_triangles_max = max(mesh.triangle_count for mesh in meshes)
        low, high = union(mesh.aabb() for mesh in meshes)
        report.aabb = [list(low), list(high)]
        report.bytes = write_glb(out_dir / ROADMARKS_NAME, meshes)

    _write_manifest(out_dir, city, region_id, report)
    return report


def _cell_mesh(cell: Cell, *layers: MeshData | None) -> MeshData:
    """One cell of `roadmarks.glb`: the street's paint, then the decks', then
    the bores'."""
    name = cell_name(ROADMARKS_MESH_NAME, cell)
    halves = [half for half in layers if half is not None]
    if len(halves) == 1:
        return replace(halves[0], name=name)
    return replace(merge(halves, name=name), material=ROADMARKS_MATERIAL)


def _rounded(value: float | None) -> float | None:
    return None if value is None else round(value, 2)


def _write_manifest(out_dir: Path, city: Config, region_id: str, report: RoadMarkReport) -> int:
    document = {
        "schema_version": ROADMARKS_MANIFEST_SCHEMA,
        "city_id": city.id,
        "region_id": region_id,
        # Gated on what was written, for the reason `tramway.json` records: a
        # manifest naming an asset the bundle does not hold is what
        # `CITY_SCHEMA` 11 was bumped over.
        #
        # ⚠️ **On `triangles` rather than `drawn`, which is where this diverges
        # from `arrows.json` and `boxjunctions.json`.** `write_glb` runs only if
        # the builder produced a mesh, and every triangle of a drawn marking can
        # still be dropped by the sliver bar — this being the asset most exposed
        # to that. `_check_marks_clear_the_lattice` now makes that a build
        # failure rather than a silent one, so the two can no longer disagree;
        # keying on what shipped is simply the form that cannot.
        "asset": ROADMARKS_NAME if report.triangles else None,
        # The publisher's own row count, beside the partition below — which is
        # over **parts**, and on this layer the two differ by 2.5x.
        "features": report.features,
        # The read, as four disjoint parts of `parts`.
        "parts": report.parts,
        "not_a_road_mark": report.not_a_road_mark,
        "on_structure": report.on_structure,
        "empty_geometry": report.empty_geometry,
        "outside_region": report.outside_region,
        "candidates": report.candidates,
        # The join, as three disjoint parts of `candidates`.
        "drawn": report.drawn,
        "no_host_on_axis": report.no_host_on_axis,
        "host_off_carriageway": report.host_off_carriageway,
        "chevrons": report.chevrons,
        "chevron_m": round(report.chevron_m, 2),
        "chevron_turn_gap_deg": {
            "chevron_straightest": _rounded(report.chevron_straightest_deg),
            "outline_sharpest": _rounded(report.outline_sharpest_deg),
        },
        "host_off_carriageway_m_by_id": {
            key: round(value, 2)
            for key, value in sorted(report.host_off_carriageway_m_by_id.items())
        },
        "no_edge_in_range": report.no_edge_in_range,
        # Per entry of the `marks:` table, so an entry that silently drew
        # nothing is visible. `refused_m_by_code` is what reading three codes of
        # a 61.9 km layer costs, published rather than left to a scratch script
        # (`Q37`).
        "drawn_by_id": report.drawn_by_id,
        "drawn_m_by_id": {name: round(value, 3) for name, value in report.drawn_m_by_id.items()},
        "refused_m_by_code": {
            code: round(value, 3) for code, value in sorted(report.refused_m_by_code.items())
        },
        # ⚠️ Kept out of the table above on purpose: an admitted code refused for
        # sitting on a deck is a different fact from a code this stage does not
        # draw, and `RM1012` is both in the same run.
        "on_structure_m": round(report.on_structure_m, 3),
        # 🔴 **The inferred join (`Q125`), as its own block and its own
        # partition.** Everything above is over what TD surveyed; this is where
        # two one-way carriageways run as one dual road and the line between the
        # flows belongs to neither half. `covered_m` is the survey this yields
        # to, per metre, and it is the counter that separates this from `Q117`'s
        # shader join — which could only yield per edge, and so was switched off
        # whole (`Q118`).
        #
        # ⚠️ **`over_refused_survey_m` grades and never gates**: metres where the
        # invented line stands in for a surveyed one this stage refused, rather
        # than for a silence. A finding to go and look at.
        "join": {
            "opposed_pairs": report.join_pairs,
            "join_m": round(report.join_m, 3),
            "covered_m": round(report.join_covered_m, 3),
            "drawn_m": round(report.join_drawn_m, 3),
            "refused_m": round(report.join_refused_m, 3),
            "runs_drawn": report.joins_drawn,
            "over_refused_survey_m": round(report.join_over_refused_survey_m, 3),
        },
        # 🔴 The bundle's word on structure beside the source's above: station
        # quads (or pieces of one) over nothing drawn at level 0 and under a
        # deck drawn above it, refused rather than placed 52-131 mm under that
        # deck. See `RoadMarkReport`.
        "stations_on_drawn_structure": report.stations_on_drawn_structure,
        "on_drawn_structure_m": round(report.on_drawn_structure_m, 3),
        # 🔴 **TD's paint on the decks, counted apart** (`P3-37`, `Q134`): a
        # subset of `on_structure` by the publisher's `deck_codes`, hosted among
        # off-grade edges and stood on the host level's drawn surface. Nothing
        # above or below this block moves with it. See `DeckReport`.
        "deck": _deck_document(report.deck),
        # 🔴 **The counter that can see the join regress.** How often the
        # transverse pick and the plain nearest edge disagree about the host,
        # over every marking that found an edge in range. Measured at 53 of 120
        # `RM1011` and 36 of 83 `RM1013` when this shipped — 44% and 43% — and a
        # fall towards zero means the pick has stopped picking.
        #
        # ⚠️ It is published *instead of* trusting `axis_residual_deg`, which
        # grades a rule that optimises the very thing it reports (`Q58`'s
        # `drawn_gauge_m` trap).
        "host_disagreement": report.host_disagreement,
        # Derived rather than counted: it is exactly the markings that found an
        # edge in range, which is what `axis_residual_deg` is recorded over. A
        # second counter incremented in the same branch as that append is the
        # shape that drifts the day someone moves one of them.
        "host_considered": len(report.axis_residual_deg),
        # Recorded before the bearing guard, so `n` exceeding `drawn` is the
        # proof it can see past its own filter (`Q58`). What
        # `bearing_tolerance_deg` is set against.
        "axis_residual_deg": report.measured(report.axis_residual_deg),
        "host_distance_m": report.measured(report.host_distance_m),
        # ⚠️ **The underfill, published rather than corrected** — the drawn
        # ribbon is 1.6x wide and the bar was surveyed on the real carriageway,
        # so it stops short of the drawn kerb. Stretching it would be inventing
        # an extent (`Q54`), which is the call `P3-18` already made.
        "underfill_m": report.measured(report.underfill_m),
        "mark_length_m": report.measured(report.mark_length_m),
        "height_spread_m": report.measured(report.height_spread_m),
        # 🔴 The tripwire on the cap join (`Q92`) — see `RoadMarkReport`. Not a
        # tautology: both are reachable at zero, and zero is what a stage that
        # has gone back to guessing the road's height reads.
        "vertices_drawn": report.vertices_drawn,
        "vertices_over_cap": report.vertices_over_cap,
        # 🔴 The tripwire on the rail join — see `RoadMarkReport`. Reads every
        # vertex the moment `ribbons` stops being published.
        "vertices_over_void": report.vertices_over_void,
        "void_reach_m": report.measured(report.void_reach_m),
        # 🔴 The tripwire on the crease cut — see `RoadMarkReport`. Both collapse
        # onto `polygons_placed` the moment the cut stops firing.
        "polygons_placed": report.polygons_placed,
        "polygons_split": report.polygons_split,
        "pieces_placed": report.pieces_placed,
        # Fragments thinner than two cells of the engine's import lattice,
        # dropped before they could come back winding-flipped. The pitch is
        # published beside the count so the bar is checkable from a shipped
        # artefact rather than a scratch script (`Q37`).
        "slivers_dropped": report.slivers_dropped,
        "import_quantum_m": report.import_quantum_m,
        # ⚠️ **Must be 0.** `marking_paint.gdshader` is `cull_back`, so winding
        # decides visibility and the normal attribute does not (`Q58`).
        "inverted": report.inverted,
        "inverted_area_m2": round(report.inverted_area_m2, 4),
        "triangles": report.triangles,
        "vertices": report.vertices,
        "cells": report.cells,
        "cell_triangles_max": report.cell_triangles_max,
        "bytes": report.bytes,
        "aabb": report.aabb,
    }
    if report.bore is not None:
        # Lines carried through the bores open at both ends (`Q352`), a block
        # only a region with such a bore publishes.
        document["bores"] = report.bore.document()
    return write_document(out_dir / ROADMARKS_MANIFEST_NAME, document)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", required=True)
    parser.add_argument("--sources-root", type=Path, default=None)
    parser.add_argument("--out-root", type=Path, default=None)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    city = load_config()
    report = build_region(city, args.region, sources_root=args.sources_root, out_root=args.out_root)
    log.info(
        "roadmarks: %d parts -> %d drawn (%d off axis, %d off their own carriageway, "
        "%d off network), %d triangles",
        report.parts,
        report.drawn,
        report.no_host_on_axis,
        report.host_off_carriageway,
        report.no_edge_in_range,
        report.triangles,
    )
    log.info(
        "  creases: %d quads placed, %d cut where the road folds, %d pieces",
        report.polygons_placed,
        report.polygons_split,
        report.pieces_placed,
    )
    log.info(
        "  inferred join: %d pairs, %.0f m of which %.0f m covered by survey, %.0f m drawn "
        "in %d runs (%.0f m over a refused survey line)",
        report.join_pairs,
        report.join_m,
        report.join_covered_m,
        report.join_drawn_m,
        report.joins_drawn,
        report.join_over_refused_survey_m,
    )
    log.info(
        "  under a drawn deck: %d stations / %.2f m refused",
        report.stations_on_drawn_structure,
        report.on_drawn_structure_m,
    )
    log.info(
        "  by marking: %s",
        ", ".join(
            f"{name} {count} ({report.drawn_m_by_id.get(name, 0.0):.0f} m)"
            for name, count in sorted(report.drawn_by_id.items())
        ),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
