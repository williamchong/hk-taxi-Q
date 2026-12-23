"""`carriageway_survey:`.

One of `pipeline.config`'s blocks (`P3-35f`, `Q133`, `Q319`) — moved whole out of
`config_blocks/roads.py`, which re-exports every name here, as `pipeline.config` does.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from pipeline.config_blocks.base import (
    LayerSpec,
    _elevation_level_int,
    _measures,
    _require,
    _spec_header,
)

# What kind of geometry a carriageway publisher draws (`Q94`). Named next to the
# validation that accepts them, for the reason `MARKING_DIRECTIONS` gives: the
# stage that acts on a vocabulary must not drift from the set that is accepted.
CARRIAGEWAY_LINE = "line"


CARRIAGEWAY_AREA = "area"


CARRIAGEWAY_GEOMETRIES = frozenset({CARRIAGEWAY_LINE, CARRIAGEWAY_AREA})


@dataclass(frozen=True)
class CarriagewayEdge(LayerSpec):
    """One published opinion on where the edge of the carriageway runs (`Q57`).

    ⚠️ **Read by the build since `Q95`** — `pipeline/carriageway.py` runs the
    roads stage's own survey over these edges, deliberately as a second
    implementation of `tools/carriageway_margin.py`'s (`CLAUDE.md`: the two are
    expected to agree, and sharing a core would retire the only independent
    check). It is config rather than constants because the layer name, the
    field and the domain codes are the publisher's schema. A region with no
    such layer leaves the block out and cannot be measured, which is the honest
    answer rather than a fabricated width.

    Two of these are declared for Hong Kong on purpose. `Q57` traced four wrong
    "no source publishes that" claims to one mechanism — a fact established
    against a single dataset, then generalised to the estate — so an instrument
    that read *one* margin layer and reported "the width" would be that error in
    a new place. Where two publishers agree the number is strong; where they
    diverge, the divergence is the finding.

    `member` is set only for a per-sheet source, exactly as `PodiumBlocks` uses
    it, and is what distinguishes a `tiled_sources` entry from a `sources` one.

    `codes` are the domain values that mean "carriageway edge"; a value is a
    *list* because TD spells the same marking `RM1108` and `RM1109`.

    Grade is reached differently by each publisher, and **neither way is the
    Road Network v2 integer convention**. TD carries a *relative level* text
    code whose domain its data specification does not enumerate, so
    `off_grade_codes` lists the values measured to be off-grade and everything
    else is taken as at grade — an exclusion rather than an inclusion because
    the at-grade value is null, which a list of included codes cannot spell.
    iB1000 has no level column at all: it gives the under-deck margin its own
    domain value, `RMU`, so leaving that out of `codes` is the whole filter and
    there is nothing for `off_grade_codes` to do. `off_grade_codes` is
    therefore `()` for a publisher that separates grade by code, and requires
    an `elevation` field role when it is not — checked, because a config that
    listed codes against no column would filter nothing and say nothing.

    🔴 **An exclusion reads a code nobody measured as at grade, and says
    nothing** (`Q313`). The list was measured on Wan Chai, where TD's `A02`
    does not occur; Mong Kok carries 83 `A02` edge lines and Sha Tin 23, and
    83% and 74% of them lie nearer an off-grade centreline than a level-0 one
    — flyover kerbs, cast at as the street's. So the at-grade side is closed
    too: null in any spelling, and `at_grade_codes` for a publisher whose
    ground has a value. `at_grade` refuses a level in neither list, naming it.
    """

    name: str
    codes: tuple[str, ...]
    off_grade_codes: tuple[str, ...]
    at_grade_codes: tuple[str, ...] = ()
    # `line` for a published carriageway EDGE, `area` for a published carriageway
    # SURFACE (`Q94`). 🔴 **Not a detail of the reader — a different measurement.**
    # An edge layer is cast at directly; an area layer's own internal seams are
    # not kerbs, so the boundary of the *union* is what a ray may stop at. HyD
    # tiles Wan Chai's carriageway into 552 polygons and a naive ray stops at the
    # first seam it meets.
    geometry: str = CARRIAGEWAY_LINE

    @property
    def elevation_field(self) -> str | None:
        """The publisher's grade column, where it publishes one."""
        return self.layer.fields.get("elevation")

    def at_grade(self, level: object) -> bool:
        """Whether a feature at `level` is the street's, for a publisher with
        a grade column. A level nobody has measured is refused, never guessed."""
        code = str(level)
        if code in self.off_grade_codes:
            return False
        if code.strip().lower() in _NULL_LEVELS or code in self.at_grade_codes:
            return True
        raise ValueError(
            f"carriageway_survey source {self.name!r}: level {code!r} is in neither "
            "off_grade_codes nor at_grade_codes. Measure which side it is — how far its "
            "features lie from the nearest level-0 and off-grade centreline — and list it"
        )


@dataclass(frozen=True)
class WidthBounds:
    """What the city's own design manual permits a carriageway to be (`Q95`).

    ⚠️ **A standard is not a survey**, and these numbers may only bound an
    instrument — never assign a width. `DATA_SOURCES.md` says why at length: a
    width taken from a road's class would be authoring policy with better
    provenance, which is the move `lanes_by_min_speed_limit_kph` already makes
    and the one `Q95` was opened about. What they are for is telling a
    two-sided ray that has crossed a median from one that has measured a road.

    Hong Kong's are read off TD's Transport Planning & Design Manual Vol 2
    Ch 3; hard rule 3 keeps them here rather than in the tool, because the
    second city has its own manual.
    """

    # The widest urban carriageway the manual permits. Above this a ray has
    # crossed a median, a tram reserve or a junction mouth.
    max_m: float
    # The narrowest it *should* be. Reported, never refused — see the city file.
    min_m: float
    # Below one through lane the reading is not a carriageway at all.
    hard_min_m: float
    # The permitted through-lane range, as (narrowest, widest).
    #
    # 🔴 A bracket rather than one number, and never the pipeline's own
    # `lane_width_m`. Dividing a measured width by the authored constant would
    # make the instrument agree with the value under test by construction,
    # which is `Q72`'s tautology one dimension over.
    lane_m: tuple[float, float]

    # ── Decomposing a one-way span back into two carriageways ──────────────
    #
    # `max_m` above bounds a *span*: both kerbs, one publisher, one station.
    # Where the centreline is half of an opposed pair that span is two
    # carriageways and a separator, so the three below bound the parts rather
    # than the whole. They are read off the same table and the same chapter.

    # The widest ONE carriageway of an opposed pair. Table 3.4.2.1's dual
    # column, which is a different column from the single one `max_m` comes
    # from — a decomposed half is by definition a dual carriageway, so it gets
    # the tighter ceiling the manual already publishes for it.
    dual_max_m: float
    # The NARROWEST one carriageway of an opposed pair — the same column's other
    # end, and the bound that says whether a span crossed a median at all.
    #
    # 🔴 **This is a bound on the room a span leaves BEYOND the edge's own
    # carriageway**, not on the carriageway itself. Under one through lane
    # (`hard_min_m`) there is nowhere for an opposed carriageway to be, so the
    # span never crossed one and *is* this edge's width; at or above this there
    # is room for the narrowest dual carriageway the manual permits, so it may
    # have. Between the two the reading is published as neither, because a
    # single threshold would have to call that gap one way or the other and the
    # data does not say which.
    #
    # ⚠️ **A clause, not a fitted value.** `Q72` rejected a pairing test built
    # on a free radius whose count ran 8 → 29 → 49 → 80 over the range; both
    # ends of this rule are transcribed figures, which is what keeps the
    # instrument from being tuned toward the answer it is grading.
    dual_min_m: float
    # The widest thing that may legitimately sit *between* two opposed
    # carriageways.
    #
    # ⚠️ Reported, never refused. A wide residual is ambiguous — a real median,
    # or a centreline this instrument has mis-centred — and refusing on it would
    # delete the second case rather than report it. What it bounds is
    # plausibility, and a distribution that sits above it is a finding about a
    # clause nobody has transcribed.
    median_max_m: float
    # How far off anti-parallel two centrelines may run and still be read as an
    # opposed pair.
    #
    # 🔴 This is the block's only value with no clause behind it, and it is
    # therefore the one that must be swept rather than chosen. `Q72`'s sibling
    # objection is recorded at `DECISIONS.md`'s NO ENTRY entry: a pairing rule
    # built on a free radius ran 8 → 29 → 49 → 80 as that radius went 10 → 30 m
    # and was rejected for it. The search *distance* here is the station's own
    # measured far ray and so has no knob; this angle is what is left, and the
    # published sweep is what says whether it behaves like a bound or like that
    # radius.
    pair_bearing_tolerance_deg: float


@dataclass(frozen=True)
class CarriagewaySurvey:
    """Every published carriageway edge the city can be measured against (`Q57`).

    Ordered, and the order is read as preference: `tools/carriageway_margin.py`
    takes the first source that answers a station and falls back down the list,
    reporting which one answered. Hong Kong leads with the Transport
    Department's own painted edge — semantically the carriageway rather than a
    topographic margin that may follow a kerb, a wall or a lot boundary — and
    falls back to iB1000, which is two orders of magnitude denser.
    """

    edges: tuple[CarriagewayEdge, ...]
    # Optional: absent means the tool reports the near-side overhang only, which
    # is the honest answer for a city whose manual nobody has transcribed.
    width_bounds: WidthBounds | None = None
    # How close an independent reading must land to CONFIRM a strip width
    # (`Q128`). `None` leaves the strip unpublished — see `_carriageway_survey`.
    confirm_within_m: float | None = None

    @property
    def area_publisher(self) -> str:
        """The name of the AREA spec, which is what a strip width is published by.

        ⚠️ **Read off the declared specs, never written as a literal.** The
        publisher name reaches `roadgraph.json`'s `width_publisher`, which
        `verify_road_graph.gd` requires to be non-empty for any source that is
        not `authored` or `deck`, and a hard-coded `hyd_pavement` would be a
        second copy of a name hard rule 3 keeps in the city file.
        """
        for edge in self.edges:
            if edge.geometry == CARRIAGEWAY_AREA:
                return edge.name
        return ""

    # Elevation levels the width survey walks. 🔴 **`(0,)` and the default must
    # stay there** — `clearance.walk(levels=...)`'s rule at a second key, and for
    # the same reason: widening it re-publishes `roadgraph.json` for 60 edges, so
    # it is a bundle change and the user's call rather than a tuning knob.
    #
    # ⚠️ **Off-grade, these publishers fail UNSAFELY rather than merely weakly**
    # (`Q103`). Their lines are a 2D plan projection, so a ray cast from a deck
    # centreline finds the kerb of the street *underneath*: they license 5 of 45
    # level-1 edges and 2 of those 5 would publish a width **wider** than the
    # deck, making the overhang worse on the very population a widening exists to
    # fix. Anything that turns this on off-grade owes the deck as its truth side,
    # not these lines.
    levels: tuple[int, ...] = (0,)
    # 🔴 **Lane LINES, read by `tools/width_evidence.py` and by nothing in the
    # build** (`Q127`). Same shape as `edges` — the same publisher, read the same
    # way — and a separate field because a lane line is not a carriageway edge:
    # a survey that cast at one would stop a ray one lane in and publish a lane
    # as a road. Empty means the lane-spacing reading is not taken.
    lane_lines: tuple[CarriagewayEdge, ...] = ()


def _pair(values: list[Any], where: str) -> tuple[float, float]:
    """Two finite, positive, ascending measurements — `_measures` for a pair."""
    try:
        low, high = float(values[0]), float(values[1])
    except (TypeError, ValueError):
        raise ValueError(f"{where} is {values!r}, which is not a pair of numbers") from None
    for value in (low, high):
        if not math.isfinite(value) or value <= 0.0:
            raise ValueError(f"{where} must be finite and positive, got {value}")
    return low, high


_CARRIAGEWAY_EDGE_ROLES = ("edge_type",)


def _carriageway_survey(body: Any, where: str) -> CarriagewaySurvey | None:
    """The optional published-carriageway-edge block (`Q57`).

    Checked at load even though only a tool reads it, for the reason
    `_kerbside_audit` gives: the alternative is an instrument that fails on a
    typo after reading a geodatabase. An empty `edges` is refused rather than
    treated as absent — a survey declaring no source would report total
    coverage of nothing, which reads as agreement.
    """
    if body is None:
        return None
    if not isinstance(body, dict):
        raise ValueError(f"{where} must be a mapping, got {body!r}")

    entries = _require(body, "edges", where)
    edges = tuple(
        _carriageway_edge(entry, f"{where}:edges[{index}]") for index, entry in enumerate(entries)
    )
    if not edges:
        raise ValueError(f"{where}:edges is empty; leave the block out instead")

    names = [edge.name for edge in edges]
    if len(set(names)) != len(names):
        # The report is keyed by name — a duplicate would silently merge two
        # publishers' answers into one column and hide the disagreement that
        # is the entire reason for reading more than one.
        raise ValueError(f"{where}:edges has repeated names ({', '.join(sorted(names))})")
    # 🔴 **A closed key set, added at `Q128` with the first key a BUILD reads.**
    # Until then every key here fed a tool, so a typo cost a report; now an
    # unrecognised key would silently leave the strip confirmation at its
    # default and publish a different city with every counter closing. The
    # `clearance:` block is refused the same way and for the same reason.
    unknown = set(body) - {"edges", "lane_lines", "width_bounds", "levels", "confirm_within_m"}
    if unknown:
        raise ValueError(f"{where} has unknown keys: {', '.join(sorted(unknown))}")
    levels = body.get("levels")
    return CarriagewaySurvey(
        edges=edges,
        lane_lines=_lane_lines(body.get("lane_lines"), f"{where}:lane_lines"),
        width_bounds=_width_bounds(body.get("width_bounds"), f"{where}:width_bounds"),
        # ⚠️ **Absent means the strip reading does not publish**, rather than
        # publishing at some default tolerance: `Q127` swept it at 0.5 / 1.0 /
        # 2.0 m and read 0.75 / 1.23 / 1.58 m at 11 / 22 / 35% reach — a trade
        # curve and not a plateau, so it is a value a city chooses and never a
        # constant this module picks on its behalf.
        confirm_within_m=(
            None
            if body.get("confirm_within_m") is None
            else _measures(body, where, ("confirm_within_m",), positive=True)["confirm_within_m"]
        ),
        # ⚠️ Absent keeps `(0,)`, which is the shipped bundle. An explicit empty
        # list is refused rather than read as "walk nothing": a survey that walks
        # no edge reports total coverage of nothing, which reads as agreement —
        # the same trap `edges` is refused empty for, two fields up.
        levels=(0,) if levels is None else _survey_levels(levels, f"{where}:levels"),
    )


def _lane_lines(body: Any, where: str) -> tuple[CarriagewayEdge, ...]:
    """The optional lane-line layers a width grader reads (`Q127`).

    ⚠️ **Lines only.** An `area` entry loads as an edge-shaped spec and every
    cast at it would stop at a polygon seam — a lane "width" that is HyD's
    tiling — so it is refused here rather than filtered where it is read.
    """
    if body is None:
        return ()
    if not isinstance(body, list):
        raise ValueError(f"{where} must be a list of layer entries, got {body!r}")
    if not body:
        # The `edges` trap: a reading over no layer reports no lane anywhere,
        # which reads as a city with no lane lines.
        raise ValueError(f"{where} is empty; leave the key out instead")
    entries = tuple(
        _carriageway_edge(entry, f"{where}[{index}]") for index, entry in enumerate(body)
    )
    for index, entry in enumerate(entries):
        if entry.geometry != CARRIAGEWAY_LINE:
            raise ValueError(
                f"{where}[{index}]:geometry is {entry.geometry!r}; a lane line is a line"
            )
    names = [entry.name for entry in entries]
    if len(set(names)) != len(names):
        raise ValueError(f"{where} has repeated names ({', '.join(sorted(names))})")
    return entries


def _survey_levels(body: Any, where: str) -> tuple[int, ...]:
    """Which elevation levels the width survey walks (`Q103`)."""
    if not isinstance(body, list):
        raise ValueError(f"{where} must be a list of elevation levels, got {body!r}")
    if not body:
        raise ValueError(f"{where} is empty; leave the key out to walk level 0")

    levels: list[int] = []
    for index, value in enumerate(body):
        value = _elevation_level_int(value, where, index)
        if value in levels:
            raise ValueError(f"{where} names level {value} twice")
        levels.append(value)
    return tuple(sorted(levels))


def _width_bounds(body: Any, where: str) -> WidthBounds | None:
    """The design manual's carriageway bounds (`Q95`).

    Checked at load for `_carriageway_survey`'s reason, and with one bound the
    others do not have: the three metre figures must be *ordered*. An inverted
    pair loads cleanly and produces a report in which every station is refused,
    or none is — both of which read as a finding about the city.
    """
    if body is None:
        return None
    if not isinstance(body, dict):
        raise ValueError(f"{where} must be a mapping, got {body!r}")

    # ⚠️ **Through `_measures` rather than an inline `float(_require(...))`
    # block**, for the reason `_measures` records: YAML 1.1 resolves `.nan` and
    # `.inf`, and a NaN passes every sign test below while making false every
    # comparison it feeds. The ordering guard would catch a NaN by accident;
    # `.inf` in `max_m` it would not.
    # ⚠️ The angle rides in the same tuple as the metres. `_measures` is
    # unit-agnostic and `_roadmarks` reads `bearing_tolerance_deg` beside
    # `host_radius_m` and `station_m` for exactly this reason.
    values = _measures(
        body,
        where,
        (
            "max_m",
            "min_m",
            "hard_min_m",
            "dual_max_m",
            "dual_min_m",
            "median_max_m",
            "pair_bearing_tolerance_deg",
        ),
        positive=True,
    )
    max_m, min_m, hard_min_m = values["max_m"], values["min_m"], values["hard_min_m"]
    dual_max_m, median_max_m = values["dual_max_m"], values["median_max_m"]
    dual_min_m = values["dual_min_m"]
    tolerance_deg = values["pair_bearing_tolerance_deg"]

    lane = _require(body, "lane_m", where)
    if not (isinstance(lane, list) and len(lane) == 2):
        raise ValueError(f"{where}:lane_m must be a [narrowest, widest] pair, got {lane!r}")
    # The same finiteness rule, applied by hand because `_measures` reads named
    # keys and this one is a pair. `lane_m: [3.0, .inf]` otherwise loads
    # cleanly and gives `lane_bracket` a zero lower bound against a real upper
    # one — an inverted bracket, published with no error.
    lane_m = _pair(lane, f"{where}:lane_m")

    if not 0.0 < hard_min_m < min_m < max_m:
        raise ValueError(
            f"{where} must satisfy 0 < hard_min_m < min_m < max_m, "
            f"got {hard_min_m} / {min_m} / {max_m}"
        )
    if not lane_m[0] < lane_m[1]:
        raise ValueError(f"{where}:lane_m must be ascending and positive, got {lane_m}")
    if lane_m[0] > hard_min_m:
        # The hard refusal is "narrower than one through lane". A `lane_m` floor
        # above it would make the two disagree about what one lane is, and the
        # published bracket would start at zero lanes for a kept reading.
        raise ValueError(
            f"{where}:lane_m starts at {lane_m[0]} m, above hard_min_m {hard_min_m} m — "
            "a kept width would then bracket to no lanes at all"
        )

    # One carriageway of a pair is part of a span, so its ceiling must sit under
    # the span's. Equal or above, the decomposed half is bounded by nothing the
    # whole was not already bounded by, and the tighter dual column — the entire
    # reason for reading a second column — stops applying.
    if not hard_min_m < dual_max_m < max_m:
        raise ValueError(
            f"{where} must satisfy hard_min_m < dual_max_m < max_m, "
            f"got {hard_min_m} / {dual_max_m} / {max_m}"
        )
    # The two ends of one column, and the crossing rule reads them as a pair of
    # brackets around an undecided band. At or below `hard_min_m` the band is
    # empty and every span is read as uncrossed; at or above `dual_max_m` the
    # narrowest carriageway of a pair would be wider than the widest, and no
    # span could be read as crossed at all. Either way one of the three states
    # becomes unreachable, which is a rule that has stopped classifying while
    # still printing a table.
    if not hard_min_m < dual_min_m < dual_max_m:
        raise ValueError(
            f"{where} must satisfy hard_min_m < dual_min_m < dual_max_m, "
            f"got {hard_min_m} / {dual_min_m} / {dual_max_m}"
        )
    # A separator is what is left of a span after both carriageways, so a bound
    # at or above the span's own ceiling bounds nothing. ⚠️ Deliberately NOT the
    # stronger `2 * hard_min_m + median_max_m <= max_m`: that would tie a
    # reported-only figure to two refusing ones, and `median_max_m` is reported
    # precisely because a wide residual is ambiguous.
    if not median_max_m < max_m:
        raise ValueError(
            f"{where}:median_max_m is {median_max_m} m, at or above max_m {max_m} m — "
            "a separator cannot be wider than the span that contains it"
        )
    if tolerance_deg >= 90.0:
        # At 90 a *perpendicular* centreline reads as opposed, so a side street
        # meeting a main road becomes its own carriageway's partner — which is
        # exactly the match this bar exists to refuse. `_roadmarks` refuses its
        # own tolerance at 90 for the mirror-image reason.
        raise ValueError(
            f"{where}:pair_bearing_tolerance_deg is {tolerance_deg}; at 90 or more a "
            "perpendicular centreline reads as an opposed carriageway, which is what it "
            "exists to refuse"
        )
    return WidthBounds(
        max_m=max_m,
        min_m=min_m,
        hard_min_m=hard_min_m,
        lane_m=lane_m,
        dual_max_m=dual_max_m,
        dual_min_m=dual_min_m,
        median_max_m=median_max_m,
        pair_bearing_tolerance_deg=tolerance_deg,
    )


# A publisher's null level, as the readers meet it once a column is text —
# `gdb.AT_GRADE`'s spellings, which this module cannot import: the reader loads
# OGR, and every stage's process reads the config.
_NULL_LEVELS = ("", "none", "null", "<na>")


def _carriageway_edge(body: Any, where: str) -> CarriagewayEdge:
    if not isinstance(body, dict):
        raise ValueError(f"{where} must be a mapping, got {body!r}")

    codes = tuple(str(code) for code in _require(body, "codes", where))
    if not codes:
        raise ValueError(f"{where}:codes is empty; the source would match no feature")

    header = _spec_header(body, where, _CARRIAGEWAY_EDGE_ROLES)
    layer = header["layer"]
    off_grade = tuple(str(code) for code in (body.get("off_grade_codes") or ()))
    if off_grade and "elevation" not in layer.fields:
        # It would load, filter nothing, and report a level-0 figure computed
        # over the flyovers too — the silently-inert block `_sampling_block`
        # refuses for the same reason.
        raise ValueError(
            f"{where}:off_grade_codes lists {', '.join(off_grade)} but fields has no "
            "'elevation' role to read them from"
        )

    geometry = str(body.get("geometry", CARRIAGEWAY_LINE))
    if geometry not in CARRIAGEWAY_GEOMETRIES:
        allowed = ", ".join(sorted(CARRIAGEWAY_GEOMETRIES))
        raise ValueError(f"{where}:geometry is {geometry!r}, not one of {allowed}")
    return CarriagewayEdge(
        name=str(_require(body, "name", where)),
        **header,
        codes=codes,
        off_grade_codes=off_grade,
        at_grade_codes=tuple(str(code) for code in (body.get("at_grade_codes") or ())),
        geometry=geometry,
    )
