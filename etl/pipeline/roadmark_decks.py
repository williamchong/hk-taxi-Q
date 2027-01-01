"""TD's surveyed paint on the decks.

`roadmarks.py` calls this for the marks no street hosts; `roadmark_bands.py`
holds the band they are drawn as. A deck mark is placed on its structure's
measured surface and counted in its own report.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from pipeline.config import RoadMarks
from pipeline.drawnsurface import DrawnSurface
from pipeline.gltf import MeshData
from pipeline.meshbuild import (
    Cell,
    CellBuilder,
    PolygonBuilder,
)
from pipeline.polyline import Segments
from pipeline.report import tail_of
from pipeline.roadmark_bands import (
    ROADMARKS_MATERIAL,
    ROADMARKS_MESH_NAME,
    DeckReport,
    Marking,
    Network,
    UnderDeck,
    _drawn_widths,
    _length_along,
    _on_its_own_carriageway,
    band_quads,
    transverse_host,
)


def draw_decks(
    graph: dict,
    surface: dict,
    markings: Sequence[Marking],
    spec: RoadMarks,
    report: DeckReport,
    thin_m: float,
    *,
    under_deck: Sequence[tuple[Marking, Sequence[UnderDeck]]] = (),
) -> dict[Cell, MeshData]:
    """TD's surveyed paint on the decks, by `roadmarks.glb`'s cell, hosted and
    stood at the deck's own level.

    🔴 **A deck marking is hosted among OFF-GRADE edges only, as a street
    marking is among level-0 ones** — the nearest level-0 edge to a line on a
    flyover is the street under it, which is the reason the level guard gave
    for refusing it and is still true. The publisher's `A01` says "on a
    structure" and not which, so the level is the HOST's, and the surface the
    paint stands on is `DrawnSurface.of(surface, level=that)`.

    ⚠️ **Every bar is the street's own** — `transverse_host`, `bearing_tolerance_deg`,
    `_on_its_own_carriageway` against the drawn width — so there is no deck
    knob. The deck stays a ceiling on paint (`Q103`): `_place_on_deck` refuses
    whatever the deck's drawn surface does not cover. ⚠️ **Levels above the
    street only**; a bore is `A03`'s and is not in `deck_codes` (`Q21`).
    🚫 No inferred join up here (`Q125`): a deck is never a source.

    `under_deck` is street paint the street refused under a drawn deck, piece by
    piece (`Q378`, `DeckReport.carried_*`): a ramp's lower lines, filed with no
    level. Each marking is hosted as the rest are and only its refused pieces
    are placed, after everything coded, so the coded paint's bytes come first.
    """
    decks = DrawnSurface.decks(surface)
    edges = [edge for edge in graph["edges"] if int(edge["elevation_level"]) in decks]
    if not edges or not (markings or under_deck):
        report.no_edge_in_range += len(markings)
        report.carried_refused += len(under_deck)
        report.check()
        return {}
    level_of = {int(edge["id"]): int(edge["elevation_level"]) for edge in edges}
    network = Network.of(Segments.of(edges), _drawn_widths(surface))

    builder = CellBuilder(ROADMARKS_MATERIAL, spec.cell_m)
    for marking in markings:
        host = transverse_host(network, marking, spec)
        if host is None:
            report.no_edge_in_range += 1
            continue
        if not marking.mark.oblique:
            report.axis_residual_deg.append(host.residual_deg)
        if not _on_its_own_carriageway(marking, host):
            report.host_off_carriageway += 1
            continue
        if host.residual_deg > spec.bearing_tolerance_deg:
            report.no_host_on_axis += 1
            continue
        deck = decks[level_of[host.edge_id]]
        placed = sum(
            _place_on_deck(builder, deck, quad, spec.lift_m, report, thin_m)
            for quad in band_quads(marking, spec)
        )
        if not placed:
            report.wholly_off_deck += 1
            continue
        report.drawn += 1
        by_id, metres = report.drawn_by_id, report.drawn_m_by_id
        by_id[marking.mark.id] = by_id.get(marking.mark.id, 0) + 1
        metres[marking.mark.id] = metres.get(marking.mark.id, 0.0) + marking.length_m
        others = [other for level, other in decks.items() if level != level_of[host.edge_id]]
        crossed_m = _metres_under(others, marking.line)
        report.under_another_deck += int(crossed_m > 0.0)
        report.under_another_deck_m += crossed_m
    for marking, pieces in under_deck:
        host = transverse_host(network, marking, spec)
        if (
            host is None
            or not _on_its_own_carriageway(marking, host)
            or host.residual_deg > spec.bearing_tolerance_deg
        ):
            report.carried_refused += 1
            continue
        deck = decks[level_of[host.edge_id]]
        placed = 0
        for quad, piece in pieces:
            off_deck_m = report.off_deck_m
            stood = _place_on_deck(builder, deck, piece, spec.lift_m, report, thin_m)
            placed += stood
            if stood:
                # Less what the deck's rim refused of it, which is `off_deck_m`'s.
                report.carried_m += _length_along(quad, piece) - (report.off_deck_m - off_deck_m)
        report.carried_markings += int(placed > 0)
        report.carried_pieces += placed
    report.check()
    meshes = builder.build(ROADMARKS_MESH_NAME, thin_m, report)
    report.triangles = sum(mesh.triangle_count for mesh in meshes.values())
    return meshes


def _metres_under(decks: Sequence[DrawnSurface], line: np.ndarray) -> float:
    """The length of `line` whose segments have their middle covered by any of
    `decks` — what `DeckReport.under_another_deck_m` sums."""
    if not decks:
        return 0.0
    middles = 0.5 * (line[1:] + line[:-1])
    lengths = np.linalg.norm(np.diff(line, axis=0), axis=1)
    return float(
        sum(
            length
            for (x, z), length in zip(middles, lengths, strict=True)
            if any(deck.covers(float(x), float(z)) for deck in decks)
        )
    )


def _place_on_deck(
    builder: PolygonBuilder,
    deck: DrawnSurface,
    quad: np.ndarray,
    lift_m: float,
    report: DeckReport,
    thin_m: float = 0.0,
) -> int:
    """One band quad onto its deck; the pieces placed. `_place`, with the void
    rule inverted: a piece any corner of which the deck's drawn surface does
    not cover — asked from the piece's own side, as `_place` asks — is refused
    and counted, because past a deck's rim there is air (`DeckReport`)."""
    placed = 0
    for piece, centre, drawn_here in deck.sampled_pieces(quad, thin_m=thin_m):
        if not all(deck.covers(float(px), float(pz), toward=centre) for px, pz in piece):
            report.stations_off_deck += 1
            report.off_deck_m += _length_along(quad, piece)
            continue
        heights = np.asarray([sample.height_m for sample in drawn_here])
        builder.polygon(piece, heights + lift_m)
        placed += 1
    report.pieces_placed += placed
    return placed


def _deck_document(deck: DeckReport) -> dict:
    return {
        "parts": deck.parts,
        "empty_geometry": deck.empty_geometry,
        "outside_region": deck.outside_region,
        "candidates": deck.candidates,
        "drawn": deck.drawn,
        "no_edge_in_range": deck.no_edge_in_range,
        "host_off_carriageway": deck.host_off_carriageway,
        "no_host_on_axis": deck.no_host_on_axis,
        "wholly_off_deck": deck.wholly_off_deck,
        "drawn_by_id": dict(sorted(deck.drawn_by_id.items())),
        "drawn_m_by_id": {
            key: round(value, 3) for key, value in sorted(deck.drawn_m_by_id.items())
        },
        "axis_residual_deg": tail_of(deck.axis_residual_deg),
        "pieces_placed": deck.pieces_placed,
        "stations_off_deck": deck.stations_off_deck,
        "off_deck_m": round(deck.off_deck_m, 3),
        "under_another_deck": deck.under_another_deck,
        "under_another_deck_m": round(deck.under_another_deck_m, 3),
        "carried_markings": deck.carried_markings,
        "carried_refused": deck.carried_refused,
        "carried_pieces": deck.carried_pieces,
        "carried_m": round(deck.carried_m, 3),
        "slivers_dropped": deck.slivers_dropped,
        "triangles": deck.triangles,
    }
