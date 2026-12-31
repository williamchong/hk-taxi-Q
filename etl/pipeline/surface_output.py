"""The surface stage's output: the chunk files, the collider and the manifest.

Moved verbatim out of `surface.py` (`Q319`), which still offers what others import from it.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from pipeline.config import Config
from pipeline.documents import round_position, write_document
from pipeline.gltf import MeshData, write_glb
from pipeline.surface_codec import (
    SURFACE_COLLIDER_NAME,
    SURFACE_DIR,
    SURFACE_MANIFEST_NAME,
    SURFACE_MANIFEST_SCHEMA,
    SURFACE_MESH_NAME,
    chunk_path,
)
from pipeline.surface_report import SurfaceReport


def _road_collider(piece: MeshData, solid: np.ndarray | None = None) -> MeshData:
    """The chunk's `-colonly` collider (`P5-12`): the ribbon's triangles, bare.

    The same geometry the chunk draws — the kerb riser included, because kerbs
    are mountable by design (`P2-3`) — carrying positions and indices and
    nothing else (`gltf.write_glb` drops a helper's normals at the file): the
    importer removes the mesh, so a colour or a marking code here is bytes
    nothing reads. Its own primitive rather than the `-col`
    suffix on the render mesh so the two may diverge later (`Q121`); today
    they do in one thing: a kerb's outer face (`Q362`) is drawn and left out
    (`solid`), because a car coming at a lip from behind it stopped dead
    against the face where it had climbed the lip's edge. `verify_road_surface.gd`
    asserts the collider stands beside every chunk.
    """
    triangles = piece.triangles if solid is None else piece.triangles[solid]
    return MeshData(
        name=SURFACE_COLLIDER_NAME,
        positions=piece.positions,
        normals=piece.normals,
        triangles=triangles,
    )


def _write_chunks(
    out_dir: Path,
    chunks: list[tuple[str, MeshData]],
    report: SurfaceReport,
    solid: dict[str, np.ndarray] | None = None,
) -> None:
    """One `.glb` per tile under `SURFACE_DIR`, and the manifest rows for them.

    The directory is emptied of `.glb` files first: a rerun after the grid or
    the graph moved must not leave a chunk from the previous build beside the
    new ones, where `export.py` would neither name it nor notice it, and
    `sync_generated.sh` — which copies what the manifest names — would leave a
    stale copy in the game until something deleted it by hand.

    Every chunk keeps `SURFACE_MESH_NAME` and carries its own collider beside
    it (`P5-12`), so each one stands on its own at import and the material
    dispatch (`SURFACE_MATERIAL`) is the same test it was for the region-wide
    mesh.
    """
    chunk_dir = out_dir / SURFACE_DIR
    chunk_dir.mkdir(parents=True, exist_ok=True)
    for stale in list(chunk_dir.glob("*.glb")):
        stale.unlink()
    triangles = 0
    for tile, piece in chunks:
        relative = chunk_path(tile)
        collider = _road_collider(piece, None if solid is None else solid[tile])
        size = write_glb(out_dir / relative, [piece, collider])
        report.chunks.append(
            {
                "id": tile,
                "file": relative,
                "triangles": piece.triangle_count,
                "vertices": len(piece.positions),
                "collision_triangles": collider.triangle_count,
                "bytes": size,
                "aabb": piece.aabb(),
            }
        )
        report.bytes += size
        report.chunk_vertices += len(piece.positions)
        triangles += piece.triangle_count
    if triangles != report.triangles:
        raise ValueError(
            f"road chunks carry {triangles} triangles where the built mesh has "
            f"{report.triangles} — the partition lost or duplicated some"
        )


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------


def _write_manifest(out_dir: Path, city: Config, region_id: str, report: SurfaceReport) -> None:
    """An intermediate for `P1-6`, not the game-facing contract.

    Same reasoning as `buildings.json`: `city.json` is `export.py`'s to write,
    and this records only what the surface stage knows so the two stages stay
    independently runnable.

    `carriageway` is the exception worth naming: it is the only thing here the
    *game* needs rather than the next stage. `roadgraph.json` publishes the
    the graph's own `width_m` — measured since `Q95` where the publishers licensed it —
    while the ribbon is drawn at
    `max(width_m, floor_for(...))` — so a runtime asking "where is the nearside
    lane?" from the graph alone lands short of the lane by a quarter of the
    widening. The factor stays on the surface style, where `config.py` says it
    belongs; the *result* travels, through `export.py`, into `city.json`.
    Off-grade edges are the case where the two coincide, drawn at their authored
    width so the ribbon stays on its deck; a consumer must read this table
    rather than assume the drawn width exceeds the authored one.

    **One value per station since `Q23`**, indexed by that edge's
    `roadgraph.json` polyline. A road becomes a bridge partway along an edge, so
    a single number could not describe 28 of the region's edges without being
    wrong along part of every one of them — and the widening is exactly the
    quarter that would put a car 0.96 m off its lane. The taper between the two
    widths is applied here rather than published as a rule, so the mesh and the
    lane centre cannot disagree about where it runs.

    `trim_m` is the other thing only this stage knows: `[start, end]` metres held
    back from each end so the junction cap can fill the middle. It travels for
    `clearance.py`, which measures a cross-section per station and must not judge
    the ones the ribbon never reached. It stays an intermediate — the game reads
    the *result* of that measurement, never the trims.

    `opposed_pairs` is the fourth, and a marking stage's too (`Q125`): which two
    edges are the halves of one dual carriageway. It is this stage's alone
    because it falls out of the ribbons rather than the graph — the halves are
    separate edges sharing no node — and the centre line between two flows is
    the one marking neither half's own geometry locates.

    `caps` is the third (`Q92`), and the one a *marking* stage needs: each
    junction cap's hull ring in x/y/z, which with the ribbon heights is the whole
    of the drawn surface. `DrawnSurface` is the reader; `SurfaceReport.cap_rings`
    is why it is published rather than re-derived.
    """
    write_document(
        out_dir / SURFACE_MANIFEST_NAME,
        {
            "schema_version": SURFACE_MANIFEST_SCHEMA,
            "city_id": city.id,
            "region_id": region_id,
            "mesh_name": SURFACE_MESH_NAME,
            "triangles": report.triangles,
            "vertices": report.vertices,
            # What the tile cut cost, and nothing else: every chunk vertex is a
            # built vertex or a station's duplicate on the other side of a cut.
            "cut_vertices": report.chunk_vertices - report.vertices,
            "bytes": report.bytes,
            "aabb": report.aabb,
            "chunks": report.chunks,
            "join": {
                "foreign_ends": report.foreign_ends,
                "caps_with_foreign_mouth": report.caps_with_foreign_mouth,
                "caps_in_neighbour": report.caps_in_neighbour,
            },
            # `P3-31`: the stubs and the clusters they join, so a reader can
            # tell how many of `caps` close more than one node. Counters only
            # and no ring is marked, because a consumer of `caps` is asking
            # where the drawn surface is and a cluster cap answers that the
            # same way a per-node one does.
            "clusters": {
                "stub_edges": report.stub_edges,
                "count": report.clusters,
                "nodes": report.cluster_nodes,
                "corridors": report.corridors,
            },
            # 🔴 **`Q125`: the two halves of each dual carriageway, and their
            # separation.** The join between two opposed flows is the one line
            # neither half's own geometry marks — `roadmarks.py` draws it where
            # TD surveyed no `RM1001` — and this pass is the only one that knows
            # the pairing. One row per pair, `[a, b, gap_m]` with `a < b`, over
            # published edge ids; `centre_step` in `TEXCOORD_1` is the same
            # finding said in the codec's terms, for a shader that draws it
            # per edge instead.
            "opposed_pairs": [
                [here, there, round(gap, 3)]
                for (here, there), gap in sorted(report.opposed_pairs.items())
            ],
            "carriageway": [
                {
                    "edge": edge_id,
                    "half_width_m": halves,
                    "offset_m": report.carriageway_offset[edge_id],
                    # Present on a territory edge only (`P3-33c`): the corridor a
                    # car can use, kerb to kerb, where the pair above is what
                    # this centreline draws of it.
                    # All three or none: `_prepare` and `_publish_territory_table`
                    # fill both tables for exactly the territory edges.
                    **(
                        {
                            "corridor_half_width_m": report.corridor[edge_id][0],
                            "corridor_offset_m": report.corridor[edge_id][1],
                            "lanes_painted": report.lanes_painted[edge_id],
                        }
                        if edge_id in report.corridor
                        else {}
                    ),
                    "trim_m": list(report.trims_m.get(edge_id, (0.0, 0.0))),
                    "kerb_hidden_m": report.kerb_hidden_m.get(edge_id, {}),
                }
                for edge_id, halves in sorted(report.carriageway.items())
            ],
            # ⚠️ **Written open, exactly as `_Builder.fan` receives it** — no
            # repeated closing vertex — because the consumer rebuilds the same
            # fan, and a duplicated last corner is one collapsed triangle it
            # would test against every query.
            "caps": [
                {"level": level, "ring": [round_position(tuple(corner)) for corner in ring]}
                for level, ring in report.cap_rings
            ],
            # The stub clusters, one junction each (`P3-31`), for `signals.py`
            # (`Q173`). A node in none is a junction of its own.
            "junctions": [
                {"level": level, "nodes": nodes} for level, nodes in report.junction_clusters
            ],
            # The level-0 carriageway outside every ribbon (`P3-33c`), as the
            # triangles drawn. Empty for a city that builds no region.
            "areas": [
                [round_position(tuple(corner)) for corner in triangle]
                for triangle in report.area_triangles
            ],
            # The drawn strips' rails, in `strip`'s order — see
            # `SurfaceReport.ribbon_rails`. Same rounding as the caps, so a
            # strip and the cap meeting it publish identical mouth corners.
            "ribbons": [
                {
                    "edge": edge_id,
                    "level": level,
                    "rails": [
                        [round_position(tuple(station)) for station in rail] for rail in rails
                    ],
                }
                for edge_id, level, rails in report.ribbon_rails
            ],
        },
    )
