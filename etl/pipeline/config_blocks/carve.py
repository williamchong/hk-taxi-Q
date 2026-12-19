"""`carve:`.

One of `pipeline.config`'s blocks (`P3-35f`, `Q133`, `Q319`) — moved whole out of
`config_blocks/roads.py`, which re-exports every name here, as `pipeline.config` does.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pipeline.config_blocks.base import _elevation_level_int, _measures, _require


@dataclass(frozen=True)
class Parapets:
    """The parapet band (`P3-51`, `Q147`): a carved ramp's edge is jumpable.

    🔴 **The population is `Carve.edges`, and the licence is the carve's.**
    The carriageway carve removes structure standing IN a published width on
    the listed ramps; this band removes what stands ABOVE the deck beside those
    same ribbons — the parapet — so the ramp's edge is a drop, not a wall. A
    listed edge takes the band whole, whatever its flags say (`Q19`'s eight are
    walled flanks whose heights came from terrain, so `on_structure` never
    trips). `levels` and `on_structure` widen it by RULE — every edge on a
    level, every run of level-0 stations on structure, in every region — and
    both are OFF: a band over every flyover edge was built, measured and
    withdrawn on the user's call the same day (`Q147`: "keep the original
    structure"). The switch stays so the call can be reopened, never re-derived.

    ⚠️ **The band keeps the deck and removes the wall, by the triangle's
    NORMAL, and takes a wall whole by its centroid** — a floor at the ribbon's
    height alone would take the deck top beside the ribbon with the parapet,
    and a car leaving the road would fall THROUGH the deck rather than off it;
    a prism would slice every wall it straddles into slivers. `carve.py`'s
    `_band_split` and `_band_candidates` hold the rules; `wall_tolerance_m` is
    how far above the deck a horizontal face may stand and still be deck (a cap
    higher than that is a parapet's top), `wall_max_m` how far above it a face
    may rise and still be a parapet rather than a pier or a neighbouring deck.
    """

    # Elevation levels whose every edge takes the band, beyond the listed
    # ramps. Empty as shipped; level 1 is the open flyover network
    # (`clearance.LEVELS`), and a tunnel (-1) has no edge to fall off.
    levels: tuple[int, ...]
    # Whether level-0 stations `roads.py` publishes `on_structure` take it too
    # — `Q23`'s approaches, a street that becomes a bridge mid-edge. Off as shipped.
    on_structure: bool
    # How far beyond the drawn rail the band reaches, in metres. A parapet
    # stands on the deck's edge, within a metre of the kerb; further out is the
    # next road's structure.
    reach_m: float
    # A horizontal face this far above the ribbon or less is deck and is kept;
    # higher, it is a parapet's cap and goes. Above `deck_error.py`'s p90
    # (0.095 m, `Q20`) and its worst station (0.24 m).
    wall_tolerance_m: float
    # A face whose top stands more than this above the deck is not a parapet
    # — a pier carrying the flyover overhead, the side of a higher deck
    # alongside, a noise barrier — and is left whole.
    wall_max_m: float
    # How far above the deck the carriageway carve's own cut face may stand,
    # on the listed ramps: it closes the cut below the deck and no higher, so
    # the face is never the parapet the band exists to remove. Zero allowed,
    # and shipped: any lip above the ribbon is a step the car has to mount.
    face_above_m: float


@dataclass(frozen=True)
class Carve:
    """Which edges `pipeline/carve.py` cuts road structure back from (`Q19`).

    🔴 **`edges` is a list a person wrote, and that is the point.** `Q19` split
    the blocked population on the licence boundary: the seven edges a publisher
    surveyed a width for are carved, and the four nobody licensed are fenced by
    `P3-29` instead, because carving one would cut published structure to an
    invented width. Deriving this list from `width_source` would quietly carve
    any edge a later source refresh happens to license, which is a decision
    rather than a query.

    🔴 **Keyed by region, because an edge id is an ORDINAL and not an identity.**
    `roads.py` assigns `edge_id = len(pending)`, so a bare list means one thing
    in the region it was written for and something else everywhere else: 7 of the
    8 ids `wan_chai` carries resolve in `mong_kok`, naming six roads — ARGYLE,
    FERRY, HOI WANG, LIBERTY, PITT and WATERLOO.
    Unkeyed, the only thing standing between this list and six silently mis-carved
    Kowloon roads was that the largest id is 788, so all eight resolve only in a
    region of 789 edges or more and `mong_kok` has 537. `wan_chai`'s own 797
    clears that bar, so a region of its size runs clean — both partitions closing,
    `facing_away` 0 and `check.sh` green.

    ⚠️ **A region absent here carves nothing, and that is a measurement rather
    than an omission.** `Q19`'s population came from running
    `carriageway_occupancy` over `wan_chai`; nobody has run it elsewhere, so
    there is no other region whose list is known. 🔴 **Do not "fix" a build by
    skipping ids the graph does not carry** — that turns the loud failure into
    quiet cuts on named streets, which is `Q54` inverted: removing published
    structure on the authority of an id nobody surveyed.

    ⚠️ **Absent, the stage is a no-op and the bundle is byte-identical**
    (`Q95`'s validation move) — which is how a carve is proved to have changed
    only what it claims. A region with no entry takes that same path.
    """

    edges: dict[str, tuple[int, ...]]
    # How finely the ribbon is walked. The prism is rebuilt per station, so this
    # sets how closely the cut follows a ramp's curve; 2 m is half `carriageway`'s
    # own 4 m survey pitch, because a cut that misses a bend leaves concrete.
    station_m: float
    # How far below the carriageway the cut reaches. The blocking mass starts at
    # or just below road level on all seven edges (`Q19`), so a cut that began at
    # the ribbon would leave a lip along the kerb line.
    floor_below_m: float
    # Clear height a structure must leave above the ribbon before it counts as
    # something to pass *under* rather than something in the way. A ramp flank
    # answers below this and is cut away to the sky; a deck answers above it and
    # bounds the cut. ⚠️ Not pinned to the occupancy grader's 0.30-2.00 m bumper
    # band, deliberately: that tool grades the shipped bundle and this decides
    # what to build, so tying them lets the grader agree by construction.
    headroom_m: float
    # How far under a soffit the cut stops, so the deck keeps its own thickness.
    soffit_clearance_m: float
    # The parapet band (`P3-51`), or None: absent, no deck edge is touched and
    # the bundle is byte-identical to the carriageway carve alone.
    parapets: Parapets | None = None

    def edges_for(self, region_id: str) -> tuple[tuple[int, int], ...]:
        """The runs carved in one region, each the `(source_id, run)` its edge
        publishes, empty where the region declares none.

        An identity and not an edge id (`Q314`): the id is a read ordinal, and a
        region that gains a neighbour is clipped to a wider box, so the same
        integers can come to name other roads of the SAME region — every one
        resolving, every counter closing. The identity is what `join.py` already
        names a road by across two builds.

        ⚠️ **Empty is the answer for an undeclared region, never a lookup
        failure.** A region nobody has measured is not a misconfiguration — it
        is a region whose blocked population is unknown — so it carves nothing
        and the stage no-ops. What *is* refused is a declared region naming an
        edge its graph does not carry, and that refusal lives in `carve.py`
        where the graph is readable.
        """
        return self.edges.get(region_id, ())


def _carve(body: Any, where: str) -> Carve | None:
    """The optional carve block (`P3-28`).

    An empty `edges` is refused rather than treated as absent, on
    `_carriageway_survey`'s reasoning: a carve declaring no edges would report a
    clean run over nothing, which reads like success. The same applies one level
    down: a region mapped to an empty list says nothing a missing key does not.

    ⚠️ **Whether a named region is DECLARED is checked in
    `_check_carve_regions_are_declared`** and not here, which is the shape every
    other cross-block reference in this file takes: the check needs the built
    `Config`, and threading the raw region names in would make this the one
    block parser that reaches outside its own body.
    """
    if body is None:
        return None
    if not isinstance(body, dict):
        raise ValueError(f"{where} must be a mapping, got {body!r}")

    by_region = _require(body, "edges", where)
    if not isinstance(by_region, dict):
        # 🔴 Named apart from "empty", because a bare list is the shape this
        # block had before `P5-7` and so is exactly what a stale branch or an
        # older local config carries. A migration that reads "is empty" about
        # eight ids sends the reader looking for the wrong thing.
        raise ValueError(
            f"{where}:edges must be a mapping of region id to [source_id, run] pairs, got "
            f"{by_region!r} — a population is one region's measurement, so a bare list "
            f"names nothing without the region it was written for"
        )
    if not by_region:
        raise ValueError(f"{where}:edges is empty; leave the block out instead")

    edges: dict[str, tuple[tuple[int, int], ...]] = {}
    for region_id, entries in by_region.items():
        at = f"{where}:edges:{region_id}"
        if not isinstance(entries, list):
            raise ValueError(f"{at} must be a list of [source_id, run] pairs, got {entries!r}")
        if not entries:
            raise ValueError(f"{at} is empty; leave the region out instead")
        runs = []
        for index, entry in enumerate(entries):
            if (
                not isinstance(entry, list)
                or len(entry) != 2
                or any(not isinstance(part, int) or isinstance(part, bool) for part in entry)
            ):
                # A bare integer is the shape this list had while it held edge
                # ids, so it is named: a stale branch carries nine of them.
                raise ValueError(
                    f"{at}[{index}] is {entry!r}, expected [source_id, run] — the pair "
                    f"roadgraph.json publishes on the edge, not its id"
                )
            runs.append((int(entry[0]), int(entry[1])))
        if len(set(runs)) != len(runs):
            # Two prisms over one edge would double every metre it reports.
            raise ValueError(f"{at} repeats a run")
        edges[region_id] = tuple(runs)

    measures = _measures(
        body,
        where,
        ("station_m", "floor_below_m", "headroom_m", "soffit_clearance_m"),
        positive=True,
    )
    parapets = _parapets(body.get("parapets"), f"{where}:parapets")
    return Carve(edges=edges, parapets=parapets, **measures)


def _parapets(body: Any, where: str) -> Parapets | None:
    """The optional parapet band (`P3-51`).

    `levels` and `on_structure` may both be empty, and are as shipped: the
    band's population is then the carve's own `edges`, which `_carve` refuses
    empty — so a declared band always has something to stand on, and the
    "clean run over nothing" `_carriageway_survey` guards against cannot arise
    here. Leave the block out to band nothing.
    """
    if body is None:
        return None
    if not isinstance(body, dict):
        raise ValueError(f"{where} must be a mapping, got {body!r}")
    levels_body = _require(body, "levels", where)
    if not isinstance(levels_body, list):
        raise ValueError(f"{where}:levels must be a list of elevation levels, got {levels_body!r}")
    levels = tuple(
        _elevation_level_int(level, f"{where}:levels", index)
        for index, level in enumerate(levels_body)
    )
    if len(set(levels)) != len(levels):
        raise ValueError(f"{where}:levels repeats a level")
    on_structure = _require(body, "on_structure", where)
    if not isinstance(on_structure, bool):
        raise ValueError(f"{where}:on_structure must be true or false, got {on_structure!r}")
    measures = _measures(body, where, ("reach_m", "wall_tolerance_m", "wall_max_m"), positive=True)
    # Zero is the shipped value: the face stops flush with the ribbon.
    measures.update(_measures(body, where, ("face_above_m",), positive=False))
    if measures["wall_max_m"] <= measures["wall_tolerance_m"]:
        raise ValueError(
            f"{where}:wall_max_m must be above wall_tolerance_m, or nothing is a parapet"
        )
    return Parapets(levels=levels, on_structure=on_structure, **measures)
