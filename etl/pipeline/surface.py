"""Road graph to a drivable ribbon mesh (`P1-4`).

Reads the `roadgraph.json` that `P1-3` wrote and extrudes every edge into a
carriageway with kerbs, filling each junction with a cap so the surface is
continuous through it. Output is one vertex-coloured GLB for the whole region.

Three measurements off the emitted graph decide the shape of this:

- **Opposed carriageway pairs need no special handling.** Six pairs in Wan Chai
  sit 1.49-6.82 m apart, and at their authored widths five of the six already
  overlap. Applying the playability widening closes the sixth. The gap the
  `P1-3` hand-over worried about does not exist, so there is no pair detection
  here and no merging.
  ⚠️ True of the *carriageway*, and it was read as true of the whole ribbon for
  too long. The kerbs overlap as well, and a kerb inside a neighbour's road is a
  0.15 m concrete strip lying across a lane — 33 km of it, reported from the
  driver's seat as a white line that threw the car. `_hide_buried_kerbs` stops
  drawing those. Still no merging: the ribbons are untouched and only the kerb
  asks what its neighbours are doing.
- **A node may not be capped across elevation levels.** Capping across a grade
  separation would weld a street to a tunnel roof with a 60-degree wall, so caps
  are built per level. The measurement that first showed this was that all 36
  nodes where two levels meet stepped by exactly a deck height, because
  `elevation_levels` was a constant offset per level and nothing ramped.
  ⚠️ `P2-7` closed most of that: 26 of the 36 now step under 0.5 m, and the rule
  survives on the other six — the five tunnel portals still step 8 m, and a
  portal is a void no height source repairs. Per-level capping is therefore
  still right, but it is no longer right *everywhere*: since `P4-3` a deck that
  meets a street lands on it, uncapped and untrimmed (`_landing_groups`, `Q264`).
  See `Q13`.
- **Mitred joints are safe.** The sharpest interior turn in the region is 91.8
  degrees, a mitre scale of 1.44. The limit below is a guard for another city,
  not something this data reaches.

Nothing here reads the road network source. The graph is the input, which is
what lets this stage run in a second without touching the geodatabase.
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import numpy as np

from pipeline import surface_region
from pipeline.buildings import Grid, tile_id  # noqa: F401
from pipeline.config import (  # noqa: F401
    BOTH,
    FORWARD,
    KERB_DOUBLE,
    KERB_SINGLE,
    Config,
    RoadSurface,
    load_config,
)
from pipeline.documents import round_position, write_document  # noqa: F401
from pipeline.geometry import edge_distances, inside_polygon  # noqa: F401
from pipeline.gltf import (  # noqa: F401
    COLLISION_ONLY_SUFFIX,
    Bounds,
    MeshData,
    normalise,
    read_render,
    write_glb,
)
from pipeline.kerbside import NEARSIDE, OFFSIDE  # noqa: F401
from pipeline.mesh import merge, select_triangles, weld  # noqa: F401
from pipeline.meshbuild import MIN_TWICE_AREA_M2, downward_facing  # noqa: F401

# `dedupe`, `trim`, `point_at` (here `_at`), `mitres`, `boundary` and
# `MIN_SEGMENT_M` live in `polyline`, and `downward_facing` in `meshbuild`,
# since 2026-11-22; imported here, so `surface.<name>` still answers every
# caller that reads them from this module.
from pipeline.polyline import (  # noqa: F401
    MIN_SEGMENT_M as _MIN_SEGMENT_M,
)
from pipeline.polyline import (  # noqa: F401
    boundary,
    dedupe,
    mitres,
    plan_lengths,
    plan_steps,
    trim,
    true_runs,
)
from pipeline.polyline import point_at as _at  # noqa: F401
from pipeline.roads import ROADGRAPH_NAME, Ownership, read_graph
from pipeline.surface_codec import (  # noqa: F401
    _BEND_TURN_DEG,
    _INSERTED,
    _KERB_LEFT,
    _KERB_RIGHT,
    _KERB_STATION_M,
    _LANE_SPAN_PERCENTILE,
    _OVERLAP_CELL_M,
    _RIM_LEFT,
    _RIM_RIGHT,
    _STRAIGHT_M,
    _THROUGH_TURN_DEG,
    _WIDTH,
    MARKING_BUS_LANE,
    MARKING_CENTRE,
    MARKING_CENTRE_MAX,
    MARKING_CLASS_CAP,
    MARKING_CLASS_CARRIAGEWAY,
    MARKING_CLASS_KERB,
    MARKING_CODE_MAX,
    MARKING_DIRECTION,
    MARKING_DIRECTIONS,
    MARKING_KERB_ABSENT,
    MARKING_KERB_DOUBLE,
    MARKING_KERB_KINDS,
    MARKING_KERB_NEAR,
    MARKING_KERB_NONE,
    MARKING_KERB_OFF,
    MARKING_KERB_SINGLE,
    MARKING_KERB_SPAN,
    MARKING_LANES,
    MARKING_LANES_FORWARD,
    MARKING_LANES_FORWARD_MAX,
    MARKING_LANES_MAX,
    MARKING_OFFSIDE_KERB,
    MARKING_TRAM,
    SURFACE_COLLIDER_NAME,
    SURFACE_DIR,
    SURFACE_MANIFEST_NAME,
    SURFACE_MANIFEST_SCHEMA,
    SURFACE_MATERIAL,
    SURFACE_MESH_NAME,
    chunk_path,
    read_surface,
)
from pipeline.surface_draw import (  # noqa: F401
    _AREA_KERB_CODE,
    _draw_area_kerb,
    _draw_edge,
    _extent,
    _measure_level_steps,
    _rail_stations,
)
from pipeline.surface_junctions import (  # noqa: F401
    _assign_trims,
    _cap_ring,
    _corners,
    _ends_by_node_and_level,
    _far_section,
    _landing_groups,
    _out,
    _Section,
    _stub_clusters,
    _through_corners,
    _through_corridors,
)
from pipeline.surface_kerbs import (  # noqa: F401
    _cells,
    _hide_buried_kerbs,
    _Occluders,
    _record_hidden_kerbs,
    _runs,
    _surviving_kerb,
)
from pipeline.surface_mesh import (  # noqa: F401
    _Builder,
    _lift,
    _Marking,
    _off_line,
    _rail_normals,
    _rgba,
    _shoelace,
    _turn,
    hull,
)
from pipeline.surface_model import (  # noqa: F401
    _Arm,
    _Cap,
    _Edge,
    _End,
)
from pipeline.surface_output import (  # noqa: F401
    _road_collider,
    _write_chunks,
    _write_manifest,
)
from pipeline.surface_pairs import (  # noqa: F401
    _centreline_gap_m,
    _drawn_width_m,
    _opposed_gaps,
    _pair_gap_m,
    _read_offside,
    _Ribbon,
    _ribbon_plan,
    _u_metres,
    _Vote,
)
from pipeline.surface_report import (
    SurfaceReport,
)
from pipeline.surface_shape import (  # noqa: F401
    _add_kerb_stations,
    _clamped_rails,
    _deck_rims,
    _half_widths,
    _insert_stations,
    _kerbside,
    _lanes_forward_code,
    _on_structure_length_m,
    _polyline,
    _prepare,
    _publish_territory_table,
    _shape,
    _slid_onto_deck,
    _stations_kept,
    _with_territory_stations,
)

# ⚠️ **The barycentric point-in-triangle test is `terrain`'s, not a fourth copy.**
# `deck_error.py` books its own copy as a known cost — importing the pipeline
# would drag GDAL into a hand-run tool — and that argument does not reach here:
# `pipeline.terrain` imports numpy and `pipeline.gltf` alone, and `pipeline.roads`
# above already pulls it in. `Q58`'s rule is that a third copy should force it.

log = logging.getLogger(__name__)


def build_region(
    city: Config,
    region_id: str,
    *,
    out_root: Path | None = None,
) -> SurfaceReport:
    """Read the region's road graph and write its `roads.glb`."""
    out_dir = city.out_dir(region_id, out_root)
    graph = read_graph(out_dir / ROADGRAPH_NAME, city.id, region_id)
    style = city.roads.surface

    report = SurfaceReport()
    # The level-0 carriageway as a region (`Q129`), where the city builds one.
    # Absent, every edge below is the ribbon it always was and `region` is None.
    region = (
        surface_region.read(out_dir, region_id) if city.carriageway_region is not None else None
    )

    def stations_of(published: dict, *, foreign: bool) -> surface_region.Stations | None:
        if region is None or int(published["elevation_level"]) != 0:
            return None
        found = region.stations.get((foreign, int(published["id"])))
        if found is None and not foreign:
            report.territory_missing_edges += 1
        return found

    rail_tolerance_m = city.carriageway_region.rail_tolerance_m if region is not None else 0.0
    rail_opening_m = city.carriageway_region.rail_opening_m if region is not None else 0.0
    # TPDM 4.3.9.8's narrow end, from the survey's own bounds — the bar
    # `tools/lane_paint.py` grades a painted lane against, so the two cannot sit
    # on different numbers. No survey, no ceiling.
    survey = city.carriageway_survey
    lane_min_m = survey.width_bounds.lane_m[0] if region is not None and survey else 0.0
    edges = [
        _prepare(
            edge,
            style,
            report,
            stations_of(edge, foreign=False),
            rail_tolerance_m,
            lane_min_m,
            rail_opening_m,
        )
        for edge in graph["edges"]
    ]
    # The neighbour's runs reaching into this region (`P5-7e`), prepared and
    # shaped the same way so a junction cap can meet their mouths — `Q116`'s
    # one exception to "the non-owner draws nothing". Prepared against a scratch
    # report: nothing below draws, trims, hides or measures a foreign edge, so
    # nothing it does may move a counter.
    foreign_published = graph.get("foreign_edges", [])
    foreign = [_prepare(edge, style, SurfaceReport()) for edge in foreign_published]
    every_edge = [*edges, *foreign]
    # Zipped rather than looked up: `_prepare` maps the published edges one for
    # one and in order, so the pairing is the list's own construction. The
    # *published* widths, not the ribbon's — `dedupe` has already dropped
    # stations from the latter, and the game indexes this table by
    # `roadgraph.json`'s own vertex numbering.
    # One pass filling both, because every consumer indexes them together and a
    # second zip is a second place for a filter or a rounding change to land.
    for published, prepared in zip(graph["edges"], edges, strict=True):
        edge_id = int(published["id"])
        report.carriageway[edge_id] = [
            round(float(half), 3) for half in prepared.published_half_widths
        ]
        report.carriageway_offset[edge_id] = [
            round(float(at), 3) for at in prepared.published_offsets
        ]
    report.on_structure_m = sum(
        _on_structure_length_m(edge, "on_structure") for edge in graph["edges"]
    )
    report.structure_bounded_m = sum(
        _on_structure_length_m(edge, "structure_bounded") for edge in graph["edges"]
    )
    ends = _ends_by_node_and_level([*graph["edges"], *foreign_published], every_edge)
    report.foreign_ends = sum(end.foreign for group in ends.values() for end in group)
    # `P4-3`: deck arms landing on a street run to the node like a lone arm,
    # so the trims and the caps below see only the groups that still join.
    landing = _landing_groups(ends)
    report.landing_groups = len(landing)
    joined = {key: group for key, group in ends.items() if key not in landing}
    _assign_trims(joined, every_edge, style, report)
    # After the assignment, not beside `carriageway` above: the trims do not
    # exist until `_assign_trims` has seen every end that meets every node.
    report.trims_m = {
        int(published["id"]): (round(prepared.trim_start_m, 3), round(prepared.trim_end_m, 3))
        for published, prepared in zip(graph["edges"], edges, strict=True)
    }
    for published, prepared in zip(graph["edges"], edges, strict=True):
        if prepared.territory:
            _publish_territory_table(published, prepared, report)
    _measure_level_steps(ends, every_edge, report)
    for index, edge in enumerate(every_edge):
        # After the trims and before the offsets: a boundary outside the drawn
        # ribbon needs no station, and `_shape` is what turns stations into
        # rails. See `_add_kerb_stations`. A foreign edge is shaped so its
        # rails exist for the cap hull to read, and counted nowhere.
        stations = _add_kerb_stations(edge)
        _shape(edge, style)
        if index < len(edges):
            report.kerb_stations += stations

    # Capped after every ribbon exists, because a cap is defined by where the
    # ribbons it joins actually ended — including where a trim was clamped. The
    # rings are held rather than drawn straight away: a cap covers kerb too, so
    # `_hide_buried_kerbs` has to see them before any of it is emitted.
    # 🔴 **A cap goes whole to the region containing its node** (`Q116`): with
    # the neighbour's runs in the groups, a node in the neighbour can gather
    # two arms here too, and capping it would draw the same junction twice.
    # Membership is `roads.Ownership`'s — the geodetic bounds, half-open — so
    # the two builds cannot both claim a node or both refuse it.
    owner_of = Ownership(city, region_id, city.game_transform(region_id))
    node_plan = {int(node["id"]): (node["pos"][0], node["pos"][2]) for node in graph["nodes"]}
    caps: list[_Cap] = []
    # One cap per cluster of nodes joined by stubs (`P3-31`), and per node
    # everywhere else — `_stub_clusters` returns the latter as singletons, so
    # this loop has one shape. Every node of a cluster is owned, so its lowest
    # passes the ownership test below and a cluster is never left to the
    # neighbour; the test still runs so that there is one rule, not two.
    clusters = _stub_clusters(
        joined,
        every_edge,
        report,
        owned=lambda node: owner_of(np.asarray(node_plan[node])) == region_id,
    )
    report.junction_clusters = [
        (keys[0][1], [node for node, _ in keys]) for keys in clusters if len(keys) >= 2
    ]
    for keys in clusters:
        groups = [joined[key] for key in keys]
        (node, level) = keys[0]
        if region is not None and level == 0:
            # A level-0 junction is `R` less the ribbons meeting at it, drawn
            # below as area — a union cannot overlap itself or leave a gap, which
            # is everything the hull, the corridors and the flanks were for.
            continue
        if (
            sum(len(group) for group in groups) >= 2
            and owner_of(np.asarray(node_plan[node])) != region_id
        ):
            # An upper bound on what the neighbour draws: `_cap_ring` can still
            # refuse a group of two whose corners do not make a ring.
            report.caps_in_neighbour += 1
            continue
        ring = _cap_ring(groups, every_edge, report)
        if ring is None:
            continue
        caps.append(_Cap(level, ring))
        if len(groups) >= 2:
            # A corridor is a cap of its own, unioned with the cluster's by
            # being drawn beside it; see `_through_corridors` for why it is
            # not hulled in.
            caps.extend(
                _Cap(level, quad) for quad in _through_corridors(groups, every_edge, report)
            )
        if any(end.foreign for group in groups for end in group):
            report.caps_with_foreign_mouth += 1
    _hide_buried_kerbs(edges, caps, report)
    # Held here rather than beside the `builder.fan` loop below, because that
    # loop is the *drawing* and this is the record of what will be drawn. A cap
    # refused by `_cap_ring` never reaches either, so the two populations are the
    # same list by construction rather than by a predicate written twice.
    report.cap_rings = [(cap.level, cap.ring) for cap in caps]
    _record_hidden_kerbs(graph["edges"], edges, report)
    # From list positions to published ids, here because this is where the graph
    # is in scope. Owned edges only: `_read_offside` is handed `edges`, so a
    # foreign run can never be half of a recorded pair.
    published_ids = [int(edge["id"]) for edge in graph["edges"]]
    report.opposed_pairs = {
        (published_ids[here], published_ids[there]): gap
        for (here, there), gap in _read_offside(edges, style, report).items()
    }

    builder = _Builder(Grid.for_region(city, city.region(region_id)))
    for published, edge in zip(graph["edges"], edges, strict=True):
        if _draw_edge(builder, edge, int(published["id"]), style, city.roads.lane_width_m, report):
            report.edges += 1
    if region is not None:
        level0 = [
            (index, edge)
            for index, edge in enumerate(every_edge)
            if edge.level == 0 and edge.left is not None and edge.right is not None
        ]
        ids = [int(edge["id"]) for edge in [*graph["edges"], *foreign_published]]
        centrelines = {
            (index >= len(edges), ids[index]): edge.points[:, :3]
            for index, edge in enumerate(every_edge)
            if edge.level == 0 and len(edge.points) >= 2
        }
        # Where each level-0 road is on its structure: `edge.points` and the
        # ribbon carry inserted stations the graph has no flag for, so each takes
        # its nearest published vertex's. A graph that disagrees with itself about
        # the polyline hangs nothing, as `_clamped_rails` cuts nothing.
        published_edges = [*graph["edges"], *foreign_published]

        def on_structure(index: int, plan: np.ndarray) -> np.ndarray:
            vertices = np.asarray(published_edges[index]["polyline"])[:, [0, 2]]
            flags = np.asarray(published_edges[index].get("on_structure") or [], dtype=bool)
            if len(flags) != len(vertices):
                return np.zeros(len(plan), dtype=bool)
            return flags[np.linalg.norm(plan[:, None] - vertices[None], axis=2).argmin(axis=1)]

        owned = [(index, edge) for index, edge in level0 if index < len(edges)]
        # Built once: the buffer is 0.3 s, and both `areas` and the loop below want it.
        rings = surface_region.island_rings(region)
        report.area_triangles, area_kerbs, report.area_flattened = surface_region.areas(
            region,
            # Every level-0 ribbon, the neighbour's included: its ribbon is its
            # owner's to draw, so it is subtracted here exactly as an owned one.
            [np.vstack([edge.left, edge.right[::-1]]) for _, edge in level0],
            centrelines,
            [
                _lift(rail, edge.ribbon, 0.0)
                for _, edge in owned
                for rail in (edge.left, edge.right)
            ],
            city.region_high(region_id),
            # The rails' kerbed runs, in plan: where a ribbon already draws the kerb.
            [
                rail[start:stop]
                for index, edge in level0
                if index < len(edges)
                for rail, keep in ((edge.left, edge.kerb_left), (edge.right, edge.kerb_right))
                for start, stop in (_runs(keep) if keep is not None else [(0, len(rail))])
            ],
            style.kerb_width_m,
            rail_tolerance_m,
            rings,
            hung=surface_region.Hung(
                max_grade=city.carriageway_region.area_max_grade_pct / 100.0,
                max_rise_m=city.carriageway_region.area_max_rise_m,
                structure={
                    (index >= len(edges), ids[index]): on_structure(index, edge.points[:, [0, 2]])
                    for index, edge in level0
                },
                # Twice a road: once for each rail, in the order they are passed above.
                rails=[
                    flags
                    for index, edge in owned
                    for flags in [on_structure(index, edge.ribbon[:, [0, 2]])] * 2
                ],
            ),
        )
        for line in area_kerbs:
            report.area_kerb_m += _draw_area_kerb(
                builder,
                line,
                style,
                city.roads.lane_width_m,
                lip=not surface_region.on_island(rings, line),
            )
        tops = surface_region.island_tops(
            region,
            centrelines,
        )
        if len(tops):
            tops[:, :, 1] += style.kerb_height_m
            report.islands = len(region.islands)
            builder.triangles(
                tops,
                colour=style.kerb_material.colour,
                # A kerb code says a length: "none" is a junction cap's word.
                marking=_Marking(_AREA_KERB_CODE, 1.0),
            )
        builder.triangles(
            report.area_triangles,
            colour=style.surface_material.colour,
            marking=_Marking(float(MARKING_CLASS_CAP), 0.0),
        )
    for cap in caps:
        # A cap is no length of lane, so it carries no lanes and no length —
        # and that zero length is what the markings shader reads through
        # `min(V, length - V)` as "hard against a junction".
        builder.fan(
            cap.ring,
            colour=style.surface_material.colour,
            marking=_Marking(float(MARKING_CLASS_CAP), 0.0),
        )
        report.junctions += 1

    mesh = builder.build(SURFACE_MESH_NAME)
    report.inverted, report.inverted_area_m2 = downward_facing(mesh)
    report.triangles = mesh.triangle_count
    report.vertices = len(mesh.positions)
    report.aabb = mesh.aabb()
    _write_chunks(out_dir, builder.chunk(), report)
    _write_manifest(out_dir, city, region_id, report)
    return report


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--region", required=True)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    city = load_config()
    region = city.region(args.region)
    log.info("%s / %s", city.name, region.name)

    report = build_region(city, args.region)
    log.info(
        "%d edges and %d junction caps: %d triangles, %d vertices, %.1f MB",
        report.edges,
        report.junctions,
        report.triangles,
        report.vertices,
        report.bytes / 1e6,
    )
    if (
        report.territory_edges
        or report.territory_mismatched_edges
        or report.territory_missing_edges
    ):
        log.info(
            "  region: %d level-0 ribbons take their territory as their rails, %d published "
            "stations with none keep the plain ribbon (a run past its rectangle, Q116); %d painted "
            "lane counts cut to what the share carries; %d area triangles outside every ribbon, %d "
            "of them laid flat beside a road on its structure, %.0f m of kerb drawn along their "
            "edges, %d islands ringed and topped; %d edges whose "
            "territory does not index their polyline drawn plain (must be 0), %d with no "
            "territory at all drawn plain",
            report.territory_edges,
            report.territory_fallback_stations,
            report.territory_lanes_capped,
            len(report.area_triangles),
            report.area_flattened,
            report.area_kerb_m,
            report.islands,
            report.territory_mismatched_edges,
            report.territory_missing_edges,
        )
    log.info(
        "  %d off-grade node groups land on a street there and are left untrimmed and uncapped "
        "(P4-3)",
        report.landing_groups,
    )
    log.info(
        "  join: %d foreign ends offered to the caps, %d caps took a foreign mouth, "
        "%d caps left to the neighbour containing their node",
        report.foreign_ends,
        report.caps_with_foreign_mouth,
        report.caps_in_neighbour,
    )
    log.info(
        "  %d ends trimmed back from a junction, %d of them clamped by edge length",
        report.trimmed_ends,
        report.clamped_trims,
    )
    log.info(
        "  junction clusters: %d stubs clamped at both ends join %d nodes into %d clusters, "
        "each capped once; %d straight corridors drawn across them",
        report.stub_edges,
        report.cluster_nodes,
        report.clusters,
        report.corridors,
    )
    # `Q107`. ⚠️ **The refusals are named in the same line as the cuts**, because
    # they are the same population split two ways — a station the deck could
    # reach and a station the deck could not answer for — and quoting the first
    # alone reads as a clean sweep.
    log.info(
        "  %d off-grade edges carry a deck rim: %d stations cut back to it, "
        "%d refused with the ribbon wholly off its deck and left as drawn (Q107)",
        report.deck_rim_edges,
        report.clamped_stations,
        report.clamp_refused_stations,
    )
    log.info(
        "  %d stations slid back onto their deck before the cut, %d left hanging "
        "beside a deck that would hold the ribbon twice (P3-35g1)",
        report.slid_stations,
        report.slide_refused_stations,
    )
    if report.deck_rim_off_structure:
        log.info(
            "  %d of those vertices are not on structure and keep the ribbon they had (Q113)",
            report.deck_rim_off_structure,
        )
    log.info(
        "  %d movements run through a node and were mitred into its cap",
        report.through_movements,
    )
    if report.buried_kerb_m:
        log.info(
            "  %.0f m of kerb dropped where a neighbouring carriageway already covered it",
            report.buried_kerb_m,
        )
    # ⚠️ **All three in one line, because they are one population split three
    # ways** — paired, voted one-sided, paired and out of range — and quoting the
    # first alone reads as a clean sweep. `P3-12` published the first alone while
    # the pairing matched 12 of 621 one-way edges.
    log.info(
        "  %d edge ends are half of an opposed pair and carry a centre line: "
        "%d voted for a partner that did not vote back, %d paired and out of range",
        report.opposed_pair_ends - report.opposed_pairs_unpublishable,
        report.opposed_pairs_one_sided,
        report.opposed_pairs_unpublishable,
    )
    # Its own line rather than a fourth number above, because it is a different
    # population: pairs, not ends, and every mutual one rather than the ones the
    # codec can say (`Q125`).
    log.info("  %d opposed pairs published for the join", len(report.opposed_pairs))
    if report.on_structure_m:
        log.info(
            "  %.0f m of level-0 carriageway sits on structure and is drawn at its authored "
            "width — Q23",
            report.on_structure_m,
        )
    if report.structure_bounded_m:
        log.info(
            "  %.0f m of level-0 carriageway has structure standing beside it at bumper height "
            "and is drawn WIDE anyway — Q19 measured the narrowing and refused it; an "
            "overlapping population, not a subset of the line above",
            report.structure_bounded_m,
        )
    if report.kerb_stations:
        log.info(
            "  %d stations inserted at kerbside restriction boundaries, %d of them kept on a "
            "kerb rail (worst %.2g m off the line); %.0f m of kerb drawn as the wrong kind of line",
            report.kerb_stations,
            report.kerb_rail_stations,
            report.kerb_rail_offset_m,
            report.kerb_minority_m,
        )
    if report.lanes_forward_unsaid:
        log.info(
            "  %d two-way edges publish a lanes_forward past the codec's two bits and are drawn "
            "at their old middle (Q126)",
            report.lanes_forward_unsaid,
        )
    if report.inverted:
        log.info(
            "  %d triangles still fold inward at a hairpin, covering %.2f m2",
            report.inverted,
            report.inverted_area_m2,
        )
    if report.level_changes:
        steps = report.level_steps_m
        log.warning(
            # Upper median on an even count, which needs no averaging and cannot
            # report a step no node actually has.
            "  %d nodes step between elevation levels: %d inside 0.5 m, median %.2f m, "
            "up to %.1f m — see Q13",
            report.level_changes,
            sum(1 for step in steps if step <= 0.5),
            steps[len(steps) // 2],
            report.max_level_step_m,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
