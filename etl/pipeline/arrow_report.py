"""What the arrows stage counts: `ArrowReport` and the decks' own.

`arrows.py` fills these as it builds and writes them into `arrows.json`;
`arrow_glyphs.py` and `arrow_rows.py` count into the same report.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pipeline.report import tail_of


@dataclass
class DeckArrowReport:
    """TD's turn arrows on the decks (`P3-37b`, `Q134`), counted APART.

    `roadmarks.DeckReport`'s rule and for its reason: nothing here enters
    `ArrowReport`'s partitions, and those coming out unchanged is the proof
    that painting the decks moved nothing on the street. A subset of
    `on_structure` by the publisher's `arrows.deck_codes`.

        symbols == empty_geometry + candidates
        candidates == drawn + no_deck_drawn + too_far + off_bearing + against_one_way
                      + off_deck

    ⚠️ **No slot up here, so no fallback**: a deck's width is authored and
    its `lanes` with it, which is the frame `P3-36` stopped drawing in. An
    arrow the host level's drawn surface does not cover — centre, nose or tail
    — is `off_deck`, refused, never floated.
    """

    symbols: int = 0
    empty_geometry: int = 0
    candidates: int = 0
    drawn: int = 0
    # The region draws no level above the street, so there was no host to be
    # far from — not `too_far`, which is a distance to a host that exists.
    no_deck_drawn: int = 0
    too_far: int = 0
    off_bearing: int = 0
    against_one_way: int = 0
    off_deck: int = 0
    # Drawn arrows with another deck level drawn over or under their centre —
    # `roadmarks.DeckReport.under_another_deck`, for its reason: `A01` never
    # says which structure, so where two decks cross the level is a guess.
    # A finding, never a refusal (`P3-41`).
    under_another_deck: int = 0

    def check(self) -> None:
        refused = (
            self.no_deck_drawn
            + self.too_far
            + self.off_bearing
            + self.against_one_way
            + self.off_deck
        )
        if self.symbols != self.empty_geometry + self.candidates:
            raise ValueError(f"the deck symbols partition does not close: {self}")
        if self.candidates != self.drawn + refused:
            raise ValueError(f"the deck candidates partition does not close: {self}")


@dataclass
class ArrowReport:
    """What the stage read, matched and drew.

    ⚠️ **The counters are what can see this stage fail, because none of its
    failures look like anything in a frame** — `Q58`'s lesson, which cost three
    defects that each rendered as *nothing*. An arrow on the wrong street is a
    perfectly drawn arrow. An arrow turned 180 degrees is a perfectly drawn
    arrow. A glyph table off by one code paints turn-left everywhere and renders
    beautifully.

    The partitions:

        symbols == not_a_turn_arrow + on_structure + empty_geometry + candidates
        candidates == drawn + too_far + off_bearing + against_one_way + no_lane
    """

    symbols: int = 0
    not_a_turn_arrow: int = 0
    on_structure: int = 0
    empty_geometry: int = 0
    candidates: int = 0

    drawn: int = 0
    too_far: int = 0
    off_bearing: int = 0
    against_one_way: int = 0
    no_lane: int = 0

    # Drawn arrows by movement set, keyed by the joined movement names. Publishes
    # the glyph table's effect rather than the table: a mapping that silently
    # stopped matching shows up here as a code that draws nothing.
    by_glyph: dict[str, int] = field(default_factory=dict)

    # ⚠️ **The axis residual is folded modulo 180 and the facing residual is
    # not, and they answer different questions.** Alignment to the road *axis*
    # is what catches a match to the wrong edge — a symbol lying square across
    # its host. Which way along the axis it points is legitimately either way on
    # a two-way street, so it is reported and never refused.
    axis_residual_deg: list[float] = field(default_factory=list)
    # How far each symbol that found a host sat from its centreline. Recorded
    # beside the residual and for the same reason: it is what `max_offset_m` is
    # set against, and a config comment quoting a number nothing re-derives is
    # the debt `Q37` was opened about.
    offset_m: list[float] = field(default_factory=list)
    drawn_on_two_way: int = 0
    # Arrows drawn where the published offset puts them outside the ribbon that
    # was actually drawn. Not a refusal — the drawn ribbon is floored to
    # `surface.floor_default_m` and still misses, which is `Q19`'s open question,
    # not this stage's — but it is the number that says how much of the
    # registration is being carried by the clamp rather than by the source.
    #
    # ⚠️ **A floor since `Q95`, not the 1.6x multiplier this said until `Q96`.**
    # `drawn = max(width_m, floor)`, so this is a strict subset of
    # `outside_carriageway` below rather than a different slice.
    outside_drawn_ribbon: int = 0
    # 🔴 **Arrows whose published offset falls outside the carriageway the
    # publishers MEASURED, so the fraction clamped and the lane came from the bar
    # rather than from the source (`Q96`).** `outside_drawn_ribbon` above asks
    # the same question of the ribbon `surface.py` drew, which is floored to
    # `surface.floor_default_m` and therefore answers a different one.
    #
    # It is the detector this stage was missing. Reading the offset against
    # `lanes x lane_width_m` clamped constantly and silently, and no counter
    # published here could see it.
    #
    # ⚠️ **Reachable in both directions**, which is the test `Q72` says a counter
    # has to pass: it fires where a measured width and an authored lane count
    # contradict each other — `e309` is 6.52 m wide with three lanes authored —
    # and reads 0 where every arrow sits inside its own carriageway. A finding to
    # go and look at, never a bar to retune.
    outside_carriageway: int = 0

    # How far each arrow's SLOT centre sits from where TD surveyed it. Until
    # `P3-36` this was how far the arrow moved; it is now how well `lanes` and
    # the drawn ribbon describe the paint, measured the same way over the same
    # population so it reads unchanged across that task — p90 1.94 m, max
    # 11.15 m on Wan Chai is the number the decision was re-argued against.
    lane_shift_m: list[float] = field(default_factory=list)
    # Arrows the slot still carries — surveyed over no drawn road, neither
    # their host's share nor anyone else's (`_placed_offset`) — and how far
    # each of those MOVED. Every other arrow moved nothing.
    placed_by_slot: int = 0
    fallback_shift_m: list[float] = field(default_factory=list)
    # Glyph ENDS — a tail or a nose, two an arrow — over no drawn level-0 road,
    # which keep the host centreline's height (`P3-39`). Every other end reads
    # the drawn surface under it.
    ends_off_drawn_road: int = 0
    # Symbols whose along-edge position fell inside a junction trim, so they sit
    # over a cap rather than over a drawn arm. Drawn anyway — the cap is still
    # carriageway — but counted, because it is where the ribbon has no lane
    # coordinate and the count is the only sign of it.
    over_a_cap: int = 0

    # 🔴 **Drawn arrows that landed on top of another one, and the counter this
    # stage did not have (`Q94`).** The lane registration snaps a published
    # offset to one of `ribbon.lanes` slots, and `roadgraph.json`'s lane count
    # was *invented* — derived from the speed-limit table because
    # `DATA_SOURCES.md` recorded no source for it.
    #
    # ⚠️ **Half retired, and the figure that stood here was stale.** It read "720
    # of the region's edges carry the same 6.4 m"; `Q95` measured the width and
    # `Q94` the count, so it is **414** of 737 at 6.4 m today, with `lanes`
    # sourced on 210. The mechanism below is unchanged and so is the counter.
    #
    # Where the real carriageway is wider than the graph says, two symbols with
    # **different instructions** collapse into one slot and draw a shaft wearing
    # both branches: an instruction the world does not contain, reported from the
    # driving seat on STEWART ROAD.
    #
    # ⚠️ **Pairs, not arrows**, because a triple would otherwise be read as
    # three separate faults. `stacked_disagreeing` is the load-bearing half:
    # two `ahead` arrows in one lane are a duplicate, an `ahead` and a `right`
    # are a contradiction.
    #
    # ⚠️ **Reachable at zero** — a graph with the right lane counts scores 0 —
    # so this is a finding to go and look at, never a bar to retune.
    #
    # 🔴 **Asked of the SLOTS since `P3-36` (`Q134`), not of the frame.** Arrows
    # stand where TD surveyed them now, so the shaft wearing two branches is
    # gone from the road; two instructions sharing one slot is still what this
    # counts, because it is the finding about `lanes`. What can overlap in a
    # frame is `overlapping_drawn`.
    stacked_pairs: int = 0
    stacked_disagreeing: int = 0
    # Pairs of arrows DRAWN within half a glyph of each other on one edge,
    # whatever their slots. TD surveys no two arrows on top of each other, so
    # this is reachable through the slot fallback landing on a surveyed
    # neighbour, or a duplicated source row. A finding, never a refusal.
    overlapping_drawn: int = 0
    # What `on_structure` refuses and the decks then draw. See `DeckArrowReport`.
    deck: DeckArrowReport = field(default_factory=DeckArrowReport)

    # 🔴 **The lane count the arrows themselves state, per edge (`Q94`), and
    # the only reading of one in this bundle that owes nothing to a width.**
    # A row of turn arrows *across* a carriageway is the count written down by
    # the publisher — `e505` STEWART ROAD carries left | left-or-right | right
    # at one station — so where `roadgraph.json` derives `lanes` from a
    # measured carriageway, this is what can grade it. Two publishers of kerb
    # lines against one publisher of marking symbols; nothing is shared.
    #
    # ⚠️ **Sparser than the graph, so it is a grader and never a source.** Only
    # the edges that carry arrows appear here, and an edge whose arrows all sit
    # in one lane implies 1 rather than "no answer". A count derived from these
    # and then graded against them would be `Q72`'s tautology.
    #
    # ⚠️ **`edges_implying_more_lanes` is one-sided on purpose.** An edge whose
    # graph count *exceeds* the row is not evidence of anything — a three-lane
    # approach may be painted with one arrow — where a row wider than the graph
    # is a lane the graph does not have.
    implied_lanes: dict[int, int] = field(default_factory=dict)
    # 🔴 **The two independent readings of the lane row, diffed (`Q94`).**
    # `pipeline/carriageway.py` clusters the same published symbols at the roads
    # stage, because it needs the count before a ribbon exists and cannot import
    # this module — `arrows` imports `roads`, `roads` imports `carriageway`. So
    # the region carries two implementations of one measurement, which is the
    # arrangement `carriageway_margin.py` is already in, and this is what grades
    # it: on every edge whose count that stage published from a row, the graph's
    # `lanes` **is** the row it read, so anything but 0 means the two clusterings
    # diverged.
    # ⚠️ **It cannot be graded over all 306 arrow-carrying edges**, only the ones
    # published from a row, because that stage refuses a row this one keeps — a
    # single arrow, a row outside its bracket — and those disagree by design.
    lanes_row_disagreement: int = 0
    lanes_row_published: int = 0
    edges_implying_more_lanes: int = 0
    # 🔴 **How many of the row's lanes carry the edge's own direction, on a
    # two-way edge whose row states it (`Q126`)** — `carriageway.LaneRow.forward`
    # read a second time, in this stage's own clustering. `roadgraph.json`
    # publishes it as `lanes_forward` wherever the row's count is the count that
    # stands, so on every such edge the two must agree, and
    # `lanes_split_disagreement` is that diff. Not a per-edge grader of the
    # split — nothing published can grade a direction (`Q62`) — but the one
    # check on a second implementation of the same reading.
    implied_lanes_forward: dict[int, int] = field(default_factory=dict)
    lanes_split_published: int = 0
    lanes_split_disagreement: int = 0

    # `SYMBOL_SIZE` as published, which nothing here reads. Recorded so the
    # question "is it the arrow's length in metres?" can be answered from a
    # shipped artefact rather than from a scratch script — `Q37`'s debt.
    symbol_size: list[float] = field(default_factory=list)

    # Triangles wound so they face the ground. Published because inverted paint
    # is *invisible* rather than wrong-looking: `cull_back` drew none of the
    # first tramway, 5,111 triangles of 5,112, with everything else correct.
    inverted: int = 0
    inverted_area_m2: float = 0.0
    # What is DRAWN: the library under every stand (`P5-4`), so these read the
    # same as the merged build they replaced. The library's own size is
    # `library_*`; `placements` counts entries in `arrows_placements.json`, and
    # `placements_refused` the stands whose glyph collapsed to nothing — part of
    # the partition `placements + placements_refused == drawn`, and 0 today.
    triangles: int = 0
    vertices: int = 0
    bytes: int = 0
    aabb: list[list[float]] = field(default_factory=list)
    placements: int = 0
    placements_refused: int = 0
    library_meshes: int = 0
    library_triangles: int = 0
    library_vertices: int = 0
    # The grade each drawn arrow lies on, unsigned, in degrees — the tilt its
    # stand carries between the deck under its tail and under its nose. A tail
    # here is the finding: a 4 m glyph pitched past what any street climbs has
    # taken one end's height from a different edge, which is the defect
    # `Ribbon.height_m` exists to prevent, and a frame shows it as an arrow
    # standing on its nose. Recorded over what is drawn, so its `n` is `drawn`.
    pitch_deg: list[float] = field(default_factory=list)

    # The tail rather than the middle — `report.tail_of` says why.
    measured = staticmethod(tail_of)
