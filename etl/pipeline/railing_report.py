"""What the railings stage counts: one `ClassReport` a class, in a `RailingReport`.

`railings.py` fills these as it builds and writes them into `railings.json`;
`railing_ribbons.py` and `railing_runs.py` count into the same report.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pipeline.report import tail_of


@dataclass
class ClassReport:
    """What one class of the layer joined, refused and drew (`Q61`).

    ⚠️ **Everything below the join lives here, and that is what the schema bump
    is about.** `drawn_m` on a class means *that class's* metres. There is no
    top-level `drawn_m` any more — not broadened, removed — because a reader who
    kept the old one would be counting bollards and vehicle barriers as
    pedestrian railing and would have no way to notice.

    ⚠️ **The metres still do not form a partition**, for the reason
    `RailingReport` records and which is unchanged by the split: they are a
    chain measured in two frames. `metres_dropped_short` and the run extents are
    *published* metres; `metres_dropped_sliver`, `metres_outside_ribbon`,
    `metres_on_buried_kerb` and `drawn_m` are *ribbon* metres, taken after the
    junction trims come off. `metres_bridged` is drawn without ever having been
    sampled at all.
    """

    # Parts admitted to this class, and their source metres. The per-class half
    # of `RailingReport`'s global read: a class whose `read_m` is healthy and
    # whose `drawn_m` is zero has lost everything in the join, which is the one
    # failure the shared `samples_unassigned` cannot show.
    read: int = 0
    read_m: float = 0.0

    # ⚠️ **The price of the registration, per class, and it has to be per class.**
    # How far each assigned sample would move sideways to reach the drawn kerb.
    # Recorded over every assigned sample **before** the `max_shift_m` refusal,
    # so `n` past what was drawn is the proof it can see outside its own filter
    # (`Q58`). Per class because the classes stand at different outsets and a
    # single pooled distribution would hide one class registering badly behind
    # another registering well.
    shift_m: list[float] = field(default_factory=list)
    samples_over_shift: int = 0
    metres_deduped: float = 0.0

    runs: int = 0
    runs_dropped: int = 0
    # ⚠️ Two counters because they are in two frames, and one was misleading.
    # A whole run refused for being shorter than `min_run_m` is measured in
    # *published* metres, before the ribbon clip; a sliver left between two
    # buried stretches is measured in *ribbon* metres, after it.
    metres_dropped_short: float = 0.0
    metres_dropped_sliver: float = 0.0
    # ⚠️ A third refusal in the ribbon frame, and deliberately not folded into
    # the sliver above (`Q112`): a piece whose stations all land on one point
    # has no line to be drawn along, where a sliver is a short piece of real
    # fence. 0 here and reachable — mutation-check it rather than reading it.
    metres_dropped_collapsed: float = 0.0
    # Run metres falling outside the drawn ribbon's own extent — past a junction
    # trim, where the cap is and the kerb is not.
    metres_outside_ribbon: float = 0.0
    # ⚠️ Run metres on a kerb `surface.py` does not draw, because another ribbon
    # covers it. Dropped: this is the fence-across-merged-tarmac case.
    metres_on_buried_kerb: float = 0.0

    drawn_m: float = 0.0
    # ⚠️ Of the drawn metres, those standing where the source published nothing:
    # `merge_runs` bridges gaps up to `bridge_gap_m`, and a bridged metre is
    # drawn without ever having been sampled. The one part of `drawn_m` this
    # stage invents, so it is published rather than left to be discovered as a
    # partition that does not close. ⚠️ Watch it hardest on `bollards`, whose
    # published features have a median length of 1.00 m: bridging is doing more
    # of the work there than anywhere else.
    metres_bridged: float = 0.0
    drawn_m_by_type: dict[str, float] = field(default_factory=dict)
    # Of the drawn metres, the share on the ribbon's `U = 0` rail. Not a bar — a
    # region is not obliged to be symmetric — but a flip of the side convention
    # mirrors every fence in the city and still renders as a city, so the one
    # number that would move is published.
    drawn_m_nearside: float = 0.0

    # ⚠️ **Must be 0.** Every quad is wound so its front face looks at the
    # carriageway — the side the player is on. `railings.gdshader` is
    # `cull_disabled` so a wrong winding still draws, but the *normal* follows
    # the winding, and a fence lit from behind reads as a black wall. Held here
    # rather than assumed because the tramway shipped 5,111 of 5,112 triangles
    # facing the wrong way with everything else correct (`Q58`).
    facing_away: int = 0
    # 🔴 **The two `Q112` repairs, published so they stay checkable.** Stations
    # folded into their neighbour because they stood at the same place
    # (`_distinct`), and stations whose facing came from along the run because
    # the offset had folded (`_folded`). `stations_folded` counts what the bar
    # found and `stations_unfolded` what it could repair; they differ only where
    # a run has no unfolded station to donate one, which would otherwise be a
    # silent no-op. ⚠️ **Neither is `facing_away`'s predicate** — that is the
    # whole reason the counter still measures something (`Q58`).
    stations_merged: int = 0
    stations_folded: int = 0
    stations_unfolded: int = 0
    # 🔴 **What tiling costs, published rather than absorbed (`P5-5`).** A piece
    # of run is laid as `round(length / panel_m)` rigid panels, so its ends snap
    # to a panel multiple: `metres_snapped` is the sum of those residuals, and
    # `drawn_m` above is the tiled metres — within half a panel of the clipped
    # extent at each end of each piece, by construction. `joints` counts the
    # seams between consecutive panels; `joint_gap_m` is the wedge the two far
    # faces open at each — `2 x thickness x tan(angle / 2)`, 0.0 on a straight
    # — and `bends` the joints whose angle exceeds `bend_report_deg`. ⚠️ Never
    # closed: a panel stretched or turned to hide a wedge is a fence the survey
    # did not publish (`Q54`), so the wedge is what a bend costs and this is
    # what it costs.
    panels: int = 0
    metres_snapped: float = 0.0
    joints: int = 0
    joint_gap_m: list[float] = field(default_factory=list)
    bends: int = 0
    # What is DRAWN: the class's panel under every stand, so these read what a
    # merged build of the same panels would (`P5-5`). The panel's own size is
    # `library_*`; `placements` counts this class's entries in the document,
    # and `placements_refused` the stands whose panel collapsed to nothing —
    # part of `placements + placements_refused == panels`, 0 today.
    triangles: int = 0
    vertices: int = 0
    aabb: list[list[float]] = field(default_factory=list)
    placements: int = 0
    placements_refused: int = 0
    library_meshes: int = 0
    library_triangles: int = 0
    library_vertices: int = 0

    # One distribution as the manifest publishes it: p50/p90/p99/max, the tail
    # rather than the middle, for `report.tail_of`'s stated reason.
    measured = staticmethod(tail_of)


@dataclass
class RailingReport:
    """What the stage read and refused, and a `ClassReport` for each class drawn.

    ⚠️ **The counters are what can see this stage fail** — `Q58`'s lesson,
    inherited through `arrows.py` and `boxjunctions.py`, and it bites hardest
    here because *every* failure mode of a registered fence renders as a
    perfectly good fence. A railing moved onto the wrong kerb is a fence. A
    railing mirrored to the other side of the street is a fence. A railing drawn
    across merged tarmac is a fence, and it is the one the player crashes into.

    What is here is **the read**, which is one read of one layer and so is not
    per class:

        parts == not_drawn_line_type + on_structure + empty_geometry + read
        source_m == refused_m(sum) + on_structure_m + read_m

    Everything after the read is in `ClassReport`.

    ⚠️ **`samples`, `samples_outside_region` and `samples_unassigned` are shared
    and cannot be split.** `SideIndex.nearest` returns unassigned as a count
    rather than as the samples themselves, so there is nothing to attribute. A
    class that joins to nothing is therefore invisible *here* and visible in its
    own `read_m` against its own `drawn_m`, which is why both are published.
    """

    # ⚠️ **`features` counts features and everything below counts parts**, and
    # they differ: this region publishes 1,753 features as 1,763 parts.
    # `kerbside.py` records what happens when the two are mixed — a ratio over
    # one, "725 of 579", which is the shape a mismatched denominator takes when
    # nothing is checking.
    features: int = 0
    parts: int = 0
    not_drawn_line_type: int = 0
    on_structure: int = 0
    empty_geometry: int = 0

    # Source metres, before any join. `refused_m` is keyed by the publisher's
    # own `LINETYPE`, which is what makes the class table an argument: a reader
    # sees exactly which codes no class admits and how much of the region went
    # with them.
    source_m: float = 0.0
    refused_m: dict[str, float] = field(default_factory=dict)
    # ⚠️ Kept apart from `refused_m`, and the region is why: six features carry
    # 1,579 m of `CRAIL1` — an *admitted* code — on a flyover parapet. Folded
    # into the per-code table those metres read as "this code was not drawn",
    # which is the opposite of true.
    on_structure_m: float = 0.0

    samples: int = 0
    samples_outside_region: int = 0
    samples_unassigned: int = 0
    metres_sampled: float = 0.0

    # One entry per class that read anything, keyed by the class `id` — which is
    # also its mesh name and its glTF material name.
    classes: dict[str, ClassReport] = field(default_factory=dict)

    # One file, so one byte count.
    bytes: int = 0

    def klass(self, klass_id: str) -> ClassReport:
        """This class's counters, created on first use.

        ⚠️ **Creates on read, so only write paths may call it.** A reader that
        mistypes an id gets a silent all-zero `ClassReport` and adds a phantom
        class to the published manifest, which is the shape of quiet wrong every
        counter in this file exists to prevent.
        """
        return self.classes.setdefault(klass_id, ClassReport())

    @property
    def read(self) -> int:
        """Parts admitted to some class — the fourth part of the `parts` partition.

        Derived rather than stored, for `drawn_m`'s reason: `read_lines` counts
        this per class on one code path, and a second field incremented beside it
        is a second thing that can drift.
        """
        return sum(report.read for report in self.classes.values())

    @property
    def read_m(self) -> float:
        """Source metres admitted to some class. Derived, as `read` is."""
        return sum(report.read_m for report in self.classes.values())

    @property
    def drawn_m(self) -> float:
        """Every class's drawn metres.

        ⚠️ **Deliberately not published.** It exists so `build_region` can gate
        the manifest's `asset` key on whether anything was drawn at all. Written
        into the document it would be the exact number `Q61` bumped the schema
        to stop a reader trusting.
        """
        return sum(report.drawn_m for report in self.classes.values())
