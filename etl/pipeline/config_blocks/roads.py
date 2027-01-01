"""`roads:` and what is measured on it.

The network, the street classes, the surface, decks and the ground profile.
The blocks that were measured on it each have their own module since `Q319`
(`kerbside`, `carriageway_survey`, `carriageway_region`, `carve`, `clearance`,
`fence`, `join`), and this one still offers every name of theirs.

One of `pipeline.config`'s blocks (`P3-35f`, `Q133`) — moved whole, and imported
through `pipeline.config`, which re-exports every name here.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from pipeline.config_blocks.base import (  # noqa: F401
    LayerSpec,
    Material,
    SourceLayer,
    _elevation_level_int,
    _MaterialTable,
    _measures,
    _require,
    _source_layer,
    _spec_header,
    _thresholds,
)
from pipeline.config_blocks.carriageway_region import (  # noqa: F401
    CarriagewayRegion,
    _carriageway_region,
)
from pipeline.config_blocks.carriageway_survey import (  # noqa: F401
    _CARRIAGEWAY_EDGE_ROLES,
    _NULL_LEVELS,
    CARRIAGEWAY_AREA,
    CARRIAGEWAY_GEOMETRIES,
    CARRIAGEWAY_LINE,
    CarriagewayEdge,
    CarriagewaySurvey,
    WidthBounds,
    _carriageway_edge,
    _carriageway_survey,
    _lane_lines,
    _pair,
    _survey_levels,
    _width_bounds,
)
from pipeline.config_blocks.carve import (  # noqa: F401
    Carve,
    Parapets,
    _carve,
    _parapets,
)
from pipeline.config_blocks.clearance import (  # noqa: F401
    Clearance,
    _clearance,
)
from pipeline.config_blocks.fence import (  # noqa: F401
    Fence,
    _clipped_within,
    _fence,
    _touchdown_levels,
)
from pipeline.config_blocks.join import (  # noqa: F401
    Join,
    _join,
)
from pipeline.config_blocks.kerbside import (  # noqa: F401
    _KERBSIDE_AUDIT_ROLES,
    _KERBSIDE_ROLES,
    KERB_DOUBLE,
    KERB_KINDS,
    KERB_SINGLE,
    KerbsideAudit,
    KerbsideRestrictions,
    _kerbside,
    _kerbside_audit,
)

# Directions a city file may declare. `BACKWARD` never reaches
# `roadgraph.json`: a source that codes direction against its own digitisation
# is normalised away by reversing the polyline, so the game never has to know
# the difference. Named here, next to the validation, so the stage that acts
# on them cannot drift from the set that is accepted.
BOTH = "both"


FORWARD = "forward"


BACKWARD = "backward"


DIRECTIONS = (BOTH, FORWARD, BACKWARD)


# Where game y=0 sits for a road deck. `TERRAIN` samples the source height
# field; `DATUM` puts level 0 at zero and is right only for a city whose
# sources carry no terrain.
TERRAIN = "terrain"


DATUM = "datum"


GROUND_SOURCES = (TERRAIN, DATUM)


# What each road layer must declare. The pipeline states its requirements here,
# in role names it owns, and the city file supplies the column names.
_ROAD_LAYER_ROLES: dict[str, tuple[str, ...]] = {
    "centrelines": ("elevation", "travel_direction", "route", "name_en", "name_zh"),
    "turns": ("first_edge", "first_end", "second_edge"),
    "speed_limits": ("route", "speed_limit"),
    "bus_lanes": ("route",),
}


# Classes of street in the data contract (the minimap's main roads, 2026-09-24).
# The pipeline owns this vocabulary; which publisher codes fall in which class
# arrives from the city file (hard rule 3).
STREET_MAIN = "main"
STREET_MINOR = "minor"
STREET_CLASSES = (STREET_MAIN, STREET_MINOR)


@dataclass(frozen=True)
class StreetClass(LayerSpec):
    """Which class of street each edge is, from a published street hierarchy.

    ✅ **The hierarchy is PUBLISHED.** Nothing in the road network says a road
    is a main road — its `ROUTE_NUM` numbers the strategic routes only, and
    speed limits and lane counts flag Gloucester Road and the flyovers and miss
    Hennessy — but the topographic map's street centrelines carry a coded type
    beside the same street code, and its domain is in every sheet. So the class
    is joined by KEY (the street code) and disambiguated by PLACE: a code that
    carries two types (Canal Road East, Morrison Hill Road) takes the type of its
    nearest segment to the edge's middle, not the code's majority.

    ⚠️ Read as published, not as a local would rank them: the publisher calls
    Lockhart, Jaffe and Harbour Road secondary, and so does the map.
    """

    # Publisher's type code to a class in `STREET_CLASSES`.
    classes: dict[str, str]
    # How far the nearest same-code segment may lie from an edge's middle and
    # still class it, in metres.
    max_distance_m: float

    def class_of(self, code: str) -> str | None:
        """The contract class of a publisher type code, or None if unmapped."""
        return self.classes.get(code)


@dataclass(frozen=True)
class RoadSurface:
    """How `P1-4` turns the road graph into a drivable ribbon mesh.

    Separate from `RoadNetwork` because it tunes a different thing: the graph is
    a description of the city, this is how wide and how kerbed to draw it. A
    change here never changes `roadgraph.json`.
    """

    # 🔴 **A FLOOR in metres, not a multiplier on `width_m` (`Q95`).** It was a
    # multiplier while every `width_m` was the same invented 6.4 m, and against a
    # *measured* width a multiplier is the wrong shape: it over-widens the
    # streets that are already wide and under-widens the narrowest, where what
    # `docs/GAME_DESIGN.md` actually asks for — "the genre needs wide roads" — is
    # a minimum. A road already wider than this is drawn at its own width.
    #
    # ⚠️ **Set to what the multiplier drew, so the change is inert on an authored
    # width**: 6.4 x 1.6 = 10.24. That is what makes the re-baseline affordable —
    # only a street the survey found wider than the floor moves at all.
    floor_default_m: float
    floor_by_min_speed_limit_kph: dict[int, float]
    # Off-grade carriageway, by elevation level. Both *reasons* for a floor are
    # at-grade reasons, and they are stated where the values are — see the table
    # in `hong_kong.yaml`. `drawn_width_m` explains only why this rule wins
    # outright. A floor of 0.0 means "draw it at its own width".
    floor_by_elevation_level: dict[int, float]
    # `Q23`: the same claim made per *station* rather than per edge. A road does
    # not become a bridge at an edge boundary, so a level-0 edge can spend its
    # first 90 m on a ramp deck and the rest on the street — 1,070 m of the
    # region's level-0 centreline does exactly that. `roads.py` publishes which
    # stations those are; this is what they are drawn at.
    floor_on_structure_m: float
    # How far back along the approach the widening is given up, so the ribbon
    # arrives at the deck already narrow. Zero would be the literal reading of
    # "stop widening at the structure" and it jogs the carriageway edge and its
    # kerb sideways by ~1.9 m between two stations, which reads as a defect
    # rather than as a bridge.
    structure_taper_m: float

    # Kerbs are modelled but low and mountable — collision is forgiving by
    # design. The lip is what stops the carriageway ending in mid-air, since
    # the terrain is not shipped.
    kerb_height_m: float
    kerb_width_m: float

    # How far back from a node each ribbon stops so a junction cap can fill the
    # middle, as a multiple of the widest half-width meeting there.
    junction_trim_factor: float
    # Ceiling on that trim as a fraction of the edge's own length, so a short
    # edge between two wide roads is not consumed from both ends.
    junction_trim_max_fraction: float

    # How far from anti-parallel two one-way ribbons may run and still be read as
    # the two halves of one road, which is what `surface._read_offside` needs to
    # put a centre line between them.
    #
    # 🔴 **Deliberately NOT `carriageway_survey.width_bounds.pair_bearing_tolerance_deg`,
    # which asks the same question with the same number.** That block is
    # `CarriagewaySurvey | None`, so a region that declares no survey would lose
    # its centre lines to a width setting — and the two are read in different
    # frames: that one pairs *published centrelines* off a ray, this one pairs
    # *drawn ribbons* after the widening. Same question, two populations; the
    # value agreeing is a fact about the city, not a shared constant.
    opposed_pair_bearing_deg: float

    # ⚠️ **Named, not authored here.** These two colours are in a different
    # dataclass from the rest of the palette, and that is precisely how they
    # escaped the one exposure change every other colour took (`235aa4f`). They
    # now reference the same `materials:` table as everything else, so a section
    # can no longer be re-exposed without its neighbour — there is only one place
    # left to change. See `_check_reflectance`.
    surface_material: Material
    kerb_material: Material

    # How far the kerb's outer face drops below its top, in metres (`Q362`):
    # the lip stands a kerb's height over the road and the ground beside the
    # road is sunk under it, so without a face the lip is a shelf in the air.
    # Level 0 only: off a deck's edge it would hang as a fascia. 0.0 draws none.
    kerb_skirt_m: float = 0.0

    def floor_for(
        self, speed_limit_kph: int, *, elevation_level: int, on_structure: bool = False
    ) -> float:
        """Minimum drawn carriageway width for one station, in metres — by level
        if the level has a rule, else by whether that station is on structure,
        else from the fastest matching speed rule.

        Expressways are already drawn wide by their lane count and need less
        help; a two-lane street is where the floor earns its keep.

        The level rule wins outright rather than combining, because the two are
        different kinds of claim. The speed table is a preference about how much
        room a fast road wants; a level rule is a statement about what the
        carriageway is sitting on. `P2-7` put the off-grade ribbon on its
        structure, and a viaduct deck does not get wider because the road on it
        is signed at 70 — it ends at a parapet. A ribbon widened there overhangs
        into the air beside the deck, which is both wrong and, with a guardrail
        drawn beyond it, unreadable. Those rules are a **0.0 m floor**: a deck is
        drawn at its own width, whatever that width turns out to be.

        ⚠️ **The level rule is still checked first, and that ordering is load
        bearing rather than historical.** `on_structure` is a per-station fact
        and the level table is a per-edge one, so letting the station win would
        change what an off-grade edge is drawn at wherever the structure was
        never found — `ISLAND EASTERN CORRIDOR`'s stub, which takes the flat
        offset precisely because nothing is under it, would go back to being
        widened. Checking the level first leaves levels 1 and -1 exactly as
        `P2-7` measured them, so `Q23` moves level 0 and nothing else.

        ⚠️ **That last sentence was aspirational until 2026-09-02**: level -1
        had no rule, so it fell through to `floor_default_m` and 15 tunnel edges
        were drawn at 10.24 / 12.48 m inside their own bores — `e489` kept
        0.25 m clear of a 10.24 m ribbon. The config now carries the rule this
        describes; `hong_kong.yaml` has the measurement, and
        `test_a_tunnel_is_drawn_at_its_authored_width` has the refuted reason it
        replaced.
        """
        if elevation_level in self.floor_by_elevation_level:
            return float(self.floor_by_elevation_level[elevation_level])
        if on_structure:
            return float(self.floor_on_structure_m)
        return float(
            _by_fastest_rule(
                self.floor_by_min_speed_limit_kph, speed_limit_kph, self.floor_default_m
            )
        )

    def drawn_width_m(
        self,
        width_m: float,
        speed_limit_kph: int,
        *,
        elevation_level: int,
        on_structure: bool = False,
    ) -> float:
        """How wide the ribbon is actually drawn: the road, or the floor if wider.

        🔴 **`max`, not a multiplication, and that is `Q95`'s whole point.** A
        multiplier applied to a *measured* width scales the streets that need it
        least; a floor leaves a genuinely wide road alone and lifts only the
        ones too narrow to drive at arcade speeds. On an authored 6.4 m width
        with a 10.24 m floor the two agree exactly, which is what made the
        change reviewable.
        """
        return max(
            float(width_m),
            self.floor_for(
                speed_limit_kph, elevation_level=elevation_level, on_structure=on_structure
            ),
        )


def _by_fastest_rule(table: Mapping[int, float], speed_limit_kph: int, default: float) -> float:
    """The value of the highest speed threshold the limit reaches, else `default`.

    The *fastest* matching rule wins, not the largest value. Identical while a
    table is monotonic, which none of them need stay: a city that gave a 90 km/h
    tunnel two lanes and a 70 km/h arterial three would otherwise get three
    either way.
    """
    matched = [
        (threshold, value) for threshold, value in table.items() if speed_limit_kph >= threshold
    ]
    return max(matched)[1] if matched else default


@dataclass(frozen=True)
class DeckSampling:
    """How the road stage reads the structure class — two questions, not one.

    **Height** is `P2-7`'s: `elevation_levels` gives a level one flat offset,
    which `Q20` measured as |error| p90 4.19 m against the real decks, with the
    ribbon sitting *below* the deck — inside the structure — in 66% of samples.
    The first six values replace that constant with a measurement of what the
    road is built on.

    **Bounding** is `Q19`'s, added 2026-08-30, and it is a different question of
    the same field: is there structure standing *beside* this station, at the
    height a bumper meets. `Q23` suppressed the widening where a road rests
    **on** structure and keyed that on `on_structure` — which `roads.py` defines
    as height *provenance* — so a ramp whose height came from terrain kept the
    full at-grade floor however walled it was, and the Wan Chai Interchange
    approaches were drawn at the 10.24-12.48 m floor over surveyed carriageways
    of 3.84-7.20 m.

    ⚠️ **The two questions must not be merged into one flag.** `on_structure`
    has a published contract that `_descend`, `deck_error.py`, `overhang.py` and
    `touchdown_error.py` all read; widening its meaning would move all four
    without touching them.

    ⚠️ **Two questions and still one class, which review raised and this rejects.**
    `GroundProfile` is the precedent for splitting a second question out, and the
    `bound_*` prefix is doing a namespace's job. But the probe reads
    `slab_gap_m` as well as its own four values — it asks
    `sample_lowest_above` for a slab top, so it needs the same clustering
    constant the height samplers do — and a nested type would either duplicate
    that constant or reach back out to its parent for it. `GroundProfile` shares
    nothing with `DeckSampling`; this shares the one value that decides what
    counts as a structure.

    Tuning data rather than constants in code (CLAUDE.md hard rule 4), and none
    of it is derivable: every value here was measured on Wan Chai, and a city
    whose flyovers are thicker or whose ramps are shorter will need its own.
    """

    # Station spacing along an edge before sampling. Justified by the worst
    # vertex gap rather than the typical one — see the city file.
    resample_m: float
    # Two hits further apart than this are separate structures rather than the
    # top and bottom faces of one deck.
    slab_gap_m: float
    # How far below the terrain a sample may sit and still be a deck. The
    # structure class is not only elevated carriageway, and a sample under the
    # ground is the sign that something else was hit.
    max_below_terrain_m: float
    # Where the lift of a level-0 edge that starts on a ramp stops: a structure top
    # this close to the ground is the ground. Also the residual step that lift
    # is allowed to leave behind, which is what bounds it.
    at_grade_m: float
    # The steepest a touchdown may be reconstructed at, where the structure
    # stops before the ramp reaches the node (`Q90`). Above it the step is left
    # standing and counted, because a grade no road climbs is evidence that the
    # missing metres are not a ramp.
    touchdown_max_grade_pct: float
    # How far above the sampled structure the carriageway is drawn. Not a fudge
    # factor: a real road is a wearing course laid *on* a structural deck, and
    # this is that layer. It also has to absorb the tile decimation, which is
    # what makes it a measured value rather than a nominal one.
    clearance_m: float

    # `Q19`'s lateral probe. How far either side of the centreline to look for a
    # wall. A fact about the road rather than about how wide we draw it, so it is
    # a declared reach and **not** derived from `surface.floor_*`: the road stage
    # publishes `roadgraph.json` and the surface stage consumes it, and reaching
    # back up that dependency to ask how wide the ribbon will be drawn would
    # invert the two.
    bound_reach_m: float
    # Probe spacing across the carriageway. A resolution constant in the sense
    # `Q51` means, so it is config and sweepable: a parapet top is a few tens of
    # centimetres wide in plan, and a step coarser than it steps over the wall
    # and reports a clear road.
    bound_step_m: float
    # The band above the ribbon a structure top must fall in to bound it, low
    # and high.
    #
    # 🔴 **The low bound is what keeps this off `Q23`'s refusal.** That entry
    # measured a *vertical* question — `overhang.py`'s upward face within a metre
    # below — and concluded **"a street on an abutment is a street"**, leaving
    # 546 m deliberately wide. An abutment the road sits *on* returns a structure
    # top at the ribbon's own height, so anything at or under this bound is that
    # case and is not a wall.
    #
    # ⚠️ **The high bound is what keeps an ordinary street from being narrowed
    # for passing under a flyover.** `sample_lowest_above` returns a slab *top*,
    # so a viaduct overhead answers with its deck at 5 m or more; a parapet
    # answers at 1.5-2.0 m. Widen this past a storey and Gloucester Road narrows
    # under Canal Road Flyover, which would render perfectly.
    bound_low_m: float
    bound_high_m: float
    # Off-grade runs whose end may come down to its street over
    # `touchdown_max_grade_pct`, by region, each the `(source_id, run)` its edge
    # publishes (`Q357`). A list a person wrote, as `carve.edges` is: the cap is
    # a classifier, and where the road beyond the hole is itself that steep a
    # refusal leaves a wall across a through road. Empty for a region not named.
    steep_descents: dict[str, tuple[tuple[int, int], ...]] = field(default_factory=dict)

    def steep_descents_for(self, region_id: str) -> frozenset[tuple[int, int]]:
        return frozenset(self.steep_descents.get(region_id, ()))


@dataclass(frozen=True)
class Approach:
    """How `Q359` finds a tunnel's open approach in the survey's ground.

    Thresholds of `pipeline/approach.py`, which holds the reasons; the values
    and what each was measured on are in the city file.
    """

    resample_m: float
    roof_rise_m: float
    barrier_room_m: float
    min_open_m: float


@dataclass(frozen=True)
class GroundProfile:
    """How `Q24` follows the ground along an at-grade road.

    `simplify` keeps the vertices a centreline needs *in plan* — 2.0% of the
    source's on this region — and the terrain is sampled only at those. Between
    two of them the road is a straight chord over ground that curves, so on a
    crest the ground rises through a carriageway that never asked about it.
    Since `P3-10` drew and collided that ground, the chord is solid geometry
    standing in legal road.

    The sibling of `DeckSampling` in job and in shape: both densify a run before
    asking a height field about it. What differs is that a deck is *found* and
    the ground is merely followed, so this needs a tolerance where that needs a
    slab gap.

    Tuning data rather than constants in code (CLAUDE.md hard rule 4), and both
    values were measured on Wan Chai rather than chosen.
    """

    # Station spacing along an edge before sampling, as `DeckSampling`'s and for
    # the same reason.
    resample_m: float
    # Vertical error a station has to beat to be kept after sampling.
    #
    # Densifying without thinning doubles the region's level-0 stations to buy
    # 0.107% of carriageway under proud ground; thinning at this tolerance
    # reaches 0.110% for **+12%**. Most of Wan Chai is flat and needs no extra
    # vertex at all — the tolerance is what spends them where the ground bends.
    # Zero keeps every inserted station, which is the un-thinned behaviour.
    tolerance_m: float


@dataclass(frozen=True)
class RoadNetwork:
    """How `P1-3` turns a published road network into a drivable graph.

    Everything here is either the publisher's schema or a tuning value, and both
    kinds are barred from the pipeline by CLAUDE.md hard rules 3 and 4.
    """

    # Which `sources:` entry holds the dataset, and the layers inside it.
    source: str
    centrelines: SourceLayer
    turns: SourceLayer
    speed_limits: SourceLayer
    bus_lanes: SourceLayer

    # Source travel-direction code to a direction in the data contract.
    travel_directions: dict[int, str]
    # Value of the turn layer's "which end of the first edge" field that means
    # the turn passes through the end rather than the start.
    turn_at_end_value: str
    # Strings that mean "no value" in a text field. Compared after Unicode
    # normalisation, so one entry covers the full-width spellings too.
    null_values: tuple[str, ...]

    # Applied where the source signs no limit. Hong Kong signs only exceptions
    # to the 50 km/h urban default, so this covers 90% of the region's edges.
    default_speed_limit_kph: int
    # Douglas-Peucker tolerance for centreline geometry, in metres.
    simplify_tolerance_m: float
    # Shortest run of road the region boundary may leave behind. A feature that
    # only clips a corner contributes a stub no vehicle can occupy.
    min_edge_length_m: float

    # Lane counts are not published — see `lanes_for`.
    lanes_default: int
    lanes_by_min_speed_limit_kph: dict[int, int]
    lane_width_m: float

    # Streets carrying tram tracks. Hand-authored: no dataset marks them, and
    # `docs/GAME_DESIGN.md` calls trams the highest-leverage object in the game.
    tram_streets: frozenset[str]

    # Whether to take ground level from the terrain mesh (`Q11`). A city with no
    # terrain in its sources leaves this off and gets the vertical datum.
    ground_from_terrain: bool

    # How `P1-4` draws what the graph describes.
    surface: RoadSurface

    # How `P2-7` takes an off-grade carriageway's height from the structure it
    # is built on. `None` leaves every level on its flat `elevation_levels`
    # offset, which is all a city whose sources carry no structure can do.
    deck: DeckSampling | None

    # How `Q24` follows the ground along an at-grade road. `None` samples the
    # terrain only at the vertices `simplify` left, which is what shipped before
    # the ground was drawn and nothing could be compared against.
    ground_profile: GroundProfile | None

    # How `Q359` cuts a tunnel's open approach off its bore and draws it as a
    # street. `None` leaves every road below ground whole and under the terrain.
    approach: Approach | None

    # Streets published `closed` as `Q359`'s are, by `(source_id, run)`: the
    # player's alone, no traffic sent down them (`Q376`).
    players_alone: frozenset[tuple[int, int]]

    # How `P3-13` sources the kerbside no-stopping line (`Q54`). `None` is a
    # city whose sources carry no such layer, and it draws none.
    kerbside: KerbsideRestrictions | None

    # Which class of street each edge is, for the minimap's main roads. `None`
    # publishes no class, and every road draws alike.
    street_class: StreetClass | None

    def lanes_for(self, speed_limit_kph: int) -> int:
        """Lane count for an edge, from the fastest matching rule.

        **Not a published attribute.** Road Network v2 carries no lane count in
        any layer, so this is authored policy keyed on what the source does
        carry. `P1-4` widens the result for play on top; see `docs/PLAN.md`.

        ⚠️ **No longer the last word** (`Q94`). Nobody publishes a *count*, but
        three sources publish the *width*, and `pipeline/carriageway.py` brackets
        a measured carriageway against TPDM 4.3.9.8's through-lane range. Where
        that resolves, it overrides this; where it does not — rather under half
        the measured edges — this is still what an edge carries. `lanes_source`
        on the edge is what says which.
        """
        return int(
            _by_fastest_rule(self.lanes_by_min_speed_limit_kph, speed_limit_kph, self.lanes_default)
        )


def _road_network(body: dict[str, Any], where: str, table: _MaterialTable) -> RoadNetwork:
    layers = {
        name: _source_layer(_require(body, name, where), f"{where}:{name}", roles)
        for name, roles in _ROAD_LAYER_ROLES.items()
    }

    directions: dict[int, str] = {}
    for code, direction in _require(body, "travel_directions", where).items():
        # Same YAML 1.1 boolean trap as `elevation_levels`: a bare `on:` key
        # resolves to True, and True == 1 as a dict key, so it would quietly
        # redefine whichever code the city uses for a two-way road.
        if isinstance(code, bool) or not isinstance(code, int):
            raise ValueError(f"{where}:travel_directions key {code!r} is not an integer")
        if direction not in DIRECTIONS:
            raise ValueError(
                f"{where}:travel_directions[{code}] is {direction!r}, "
                f"expected one of {', '.join(DIRECTIONS)}"
            )
        directions[code] = str(direction)
    if not directions:
        raise ValueError(f"{where}:travel_directions is empty")

    lanes = {
        int(threshold): int(count)
        for threshold, count in (body.get("lanes_by_min_speed_limit_kph") or {}).items()
    }
    tolerance = float(_require(body, "simplify_tolerance_m", where))
    if tolerance < 0.0:
        raise ValueError(f"{where}:simplify_tolerance_m must not be negative, got {tolerance}")

    ground = str(_require(body, "ground", where))
    if ground not in GROUND_SOURCES:
        raise ValueError(
            f"{where}:ground is {ground!r}, expected one of {', '.join(GROUND_SOURCES)}"
        )

    deck = _sampling_block(body, "deck", where, ground)
    profile = _sampling_block(body, "ground_profile", where, ground)
    approach = _sampling_block(body, "approach", where, ground)

    return RoadNetwork(
        source=str(_require(body, "source", where)),
        centrelines=layers["centrelines"],
        turns=layers["turns"],
        speed_limits=layers["speed_limits"],
        bus_lanes=layers["bus_lanes"],
        travel_directions=directions,
        turn_at_end_value=str(_require(body, "turn_at_end_value", where)),
        null_values=tuple(str(value) for value in (body.get("null_values") or ())),
        default_speed_limit_kph=int(_require(body, "default_speed_limit_kph", where)),
        simplify_tolerance_m=tolerance,
        min_edge_length_m=float(_require(body, "min_edge_length_m", where)),
        lanes_default=int(_require(body, "lanes_default", where)),
        lanes_by_min_speed_limit_kph=lanes,
        lane_width_m=float(_require(body, "lane_width_m", where)),
        tram_streets=frozenset(str(name) for name in (body.get("tram_streets") or ())),
        ground_from_terrain=ground == TERRAIN,
        surface=_road_surface(_require(body, "surface", where), f"{where}:surface", table),
        deck=_deck_sampling(deck, f"{where}:deck") if deck is not None else None,
        ground_profile=(
            _ground_profile(profile, f"{where}:ground_profile") if profile is not None else None
        ),
        approach=_approach(approach, f"{where}:approach") if approach is not None else None,
        players_alone=frozenset(
            (int(source), int(run)) for source, run in (body.get("players_alone") or ())
        ),
        kerbside=_kerbside(body.get("kerbside_restrictions"), f"{where}:kerbside_restrictions"),
        street_class=_street_class_for(body, layers["centrelines"], where),
    )


def _street_class_for(
    body: dict[str, Any], centrelines: SourceLayer, where: str
) -> StreetClass | None:
    """The street-class block, and the centreline role it joins on: required
    only where the block is declared, so a city with no hierarchy names no key."""
    spec = _street_class(body.get("street_class"), f"{where}:street_class")
    if spec is not None and "street_code" not in centrelines.fields:
        raise ValueError(
            f"{where}:street_class joins on the street code, and "
            f"{where}:centrelines:fields declares no street_code"
        )
    return spec


def _street_class(body: Any, where: str) -> StreetClass | None:
    """The optional street-hierarchy block, checked at load."""
    if body is None:
        return None
    if not isinstance(body, dict):
        raise ValueError(f"{where} must be a mapping, got {body!r}")
    classes: dict[str, str] = {}
    raw = _require(body, "classes", where)
    if not isinstance(raw, dict):
        raise ValueError(f"{where}:classes must be a mapping of class to codes, got {raw!r}")
    for name, codes in raw.items():
        if name not in STREET_CLASSES:
            raise ValueError(
                f"{where}:classes has {name!r}, expected one of {', '.join(STREET_CLASSES)}"
            )
        if isinstance(codes, str) or not isinstance(codes, (list, tuple)) or not codes:
            raise ValueError(f"{where}:classes:{name} must be a non-empty list of codes")
        for code in codes:
            if str(code) in classes:
                raise ValueError(f"{where}:classes puts {code!r} in two classes")
            classes[str(code)] = str(name)
    if STREET_MAIN not in classes.values():
        # A hierarchy with no main road draws every road alike, which is the
        # outcome of omitting the block — refused so the difference is a choice.
        raise ValueError(f"{where}:classes names no {STREET_MAIN!r} code")
    distance = float(_require(body, "max_distance_m", where))
    if distance <= 0.0:
        raise ValueError(f"{where}:max_distance_m must be positive, got {distance}")
    return StreetClass(
        **_spec_header(body, where, STREET_CLASS_ROLES),
        classes=classes,
        max_distance_m=distance,
    )


STREET_CLASS_ROLES = ("street_code", "type")


def _sampling_block(
    body: dict[str, Any], key: str, where: str, ground: str
) -> dict[str, Any] | None:
    """An optional block of height-field thresholds, or `None` if the city has none.

    Shared by `deck:`, `ground_profile:` and `approach:` because all are optional,
    all ask a height field about a road, and all are therefore unreachable without one.
    Written once because the copy that drifts is the one that quietly stops
    catching anything — and every guard below refuses a config that *loads*.
    """
    block = body.get(key)
    if key in body and block is None:
        # A block with nothing under it — the natural state while commenting the
        # values out to tune — resolves to None, which would otherwise read as
        # "this city wants none of this" and skip the checks below. Omitting the
        # key is already how a city says that, so this spelling can be refused
        # outright rather than guessed at.
        raise ValueError(f"{where}:{key} is empty; give it thresholds or remove the key")
    if block is not None and not isinstance(block, dict):
        # Otherwise `_require` asks a non-mapping for a key and the author gets a
        # bare TypeError naming neither the file nor the block they just edited.
        raise ValueError(f"{where}:{key} must be a mapping of thresholds, got {block!r}")
    if block is not None and ground != TERRAIN:
        # Both blocks measure against the terrain — one gates and falls back to
        # it, the other follows it — so under any other ground source they are
        # unreachable. Refused rather than ignored: a config that cannot do what
        # it says is a mistake, and a silently inert block is the kind that
        # survives review.
        raise ValueError(f"{where}:{key} needs ground '{TERRAIN}', but ground is {ground!r}")
    return block


def _ground_profile(body: dict[str, Any], where: str) -> GroundProfile:
    # A spacing of zero asks for infinitely many stations. A tolerance of zero
    # is coherent if expensive: it keeps every station the resample inserted,
    # which is the un-thinned behaviour the measurements compare against.
    values = _thresholds(body, where, positive=("resample_m",), signed=("tolerance_m",))
    return GroundProfile(resample_m=values["resample_m"], tolerance_m=values["tolerance_m"])


def _approach(body: dict[str, Any], where: str) -> Approach:
    keys = ("resample_m", "roof_rise_m", "barrier_room_m", "min_open_m")
    return Approach(**_thresholds(body, where, positive=keys, signed=()))


def _deck_sampling(body: dict[str, Any], where: str) -> DeckSampling:
    # A spacing or a slab gap of zero is degenerate — the first asks for
    # infinitely many stations, the second makes every distinct height its own
    # slab and so defeats the clustering the query is built on.
    # A touchdown grade of zero admits no descent at all, which is the
    # pre-`Q90` clamp wearing a config key — inert, and inert in the way
    # `_thresholds` exists to refuse.
    # A probe reach or step of zero is degenerate in the same way a spacing is:
    # the first asks about no point off the centreline at all, the second for
    # infinitely many. Both are inert-in-disguise, which is what `_thresholds`
    # refuses. `bound_low_m` is signed because a city may legitimately want the
    # band to open at the ribbon itself.
    body = dict(body)
    steep_descents = _steep_descents(body.pop("steep_descents", None), where)
    values = _thresholds(
        body,
        where,
        positive=(
            "resample_m",
            "slab_gap_m",
            "touchdown_max_grade_pct",
            "bound_reach_m",
            "bound_step_m",
            "bound_high_m",
        ),
        signed=("max_below_terrain_m", "at_grade_m", "clearance_m", "bound_low_m"),
    )
    if values["bound_low_m"] >= values["bound_high_m"]:
        raise ValueError(
            f"{where}: bound_low_m {values['bound_low_m']} must sit below bound_high_m "
            f"{values['bound_high_m']}, or the band admits nothing and Q19's probe is "
            f"inert while reading as configured"
        )
    return DeckSampling(
        resample_m=values["resample_m"],
        slab_gap_m=values["slab_gap_m"],
        max_below_terrain_m=values["max_below_terrain_m"],
        at_grade_m=values["at_grade_m"],
        touchdown_max_grade_pct=values["touchdown_max_grade_pct"],
        clearance_m=values["clearance_m"],
        bound_reach_m=values["bound_reach_m"],
        bound_step_m=values["bound_step_m"],
        bound_low_m=values["bound_low_m"],
        bound_high_m=values["bound_high_m"],
        steep_descents=steep_descents,
    )


def _steep_descents(body: Any, where: str) -> dict[str, tuple[tuple[int, int], ...]]:
    """`steep_descents`, absent or a mapping of region id to `[source_id, run]`
    pairs. An empty mapping or list is refused: it says nothing a missing key
    does not, and reads as a region somebody looked at.
    """
    if body is None:
        return {}
    at = f"{where}:steep_descents"
    if not isinstance(body, dict) or not body:
        raise ValueError(
            f"{at} must be a mapping of region id to [source_id, run] pairs, got {body!r}"
        )
    runs: dict[str, tuple[tuple[int, int], ...]] = {}
    for region_id, entries in body.items():
        if not isinstance(entries, list) or not entries:
            raise ValueError(
                f"{at}:{region_id} must be a list of [source_id, run] pairs, got {entries!r}"
            )
        for entry in entries:
            if (
                not isinstance(entry, list)
                or len(entry) != 2
                or any(not isinstance(part, int) or isinstance(part, bool) for part in entry)
            ):
                raise ValueError(
                    f"{at}:{region_id} holds {entry!r}, expected [source_id, run] — the "
                    f"pair roadgraph.json publishes on the edge, not its id"
                )
        pairs = tuple((entry[0], entry[1]) for entry in entries)
        if len(set(pairs)) != len(pairs):
            raise ValueError(f"{at}:{region_id} names a run twice")
        runs[str(region_id)] = pairs
    return runs


def _road_surface(body: dict[str, Any], where: str, table: _MaterialTable) -> RoadSurface:
    floor_default_m = float(_require(body, "floor_default_m", where))
    floors = {
        int(threshold): float(metres)
        for threshold, metres in (body.get("floor_by_min_speed_limit_kph") or {}).items()
    }
    by_level: dict[int, float] = {}
    for level, metres in (body.get("floor_by_elevation_level") or {}).items():
        # The YAML 1.1 boolean trap `elevation_levels` documents at length, and
        # this table is keyed on the same domain: a bare `on:` key resolves to
        # True, and True == 1 as a dict key, so it lands silently on the level-1
        # rule — the one rule this table currently carries.
        if isinstance(level, bool) or not isinstance(level, int):
            raise ValueError(f"{where}:floor_by_elevation_level key {level!r} is not an integer")
        by_level[level] = float(metres)
    on_structure = float(_require(body, "floor_on_structure_m", where))
    for metres in (floor_default_m, on_structure, *floors.values(), *by_level.values()):
        # 🔴 **Zero is legal and negative is not** (`Q95`). Under the multiplier
        # this guard refused anything below 1.0, because narrowing a road was a
        # typo rather than a choice. A floor has a different bottom: 0.0 means
        # "draw the road at its own width", which is exactly what a viaduct deck
        # and an off-grade carriageway want and what those two rules now say. A
        # *negative* floor is still meaningless — `max` would ignore it — so it
        # is refused rather than silently doing nothing.
        if metres < 0.0:
            raise ValueError(f"{where} carriageway floor {metres} m is below zero")

    bearing = float(_require(body, "opposed_pair_bearing_deg", where))
    if not 0.0 < bearing < 90.0:
        # `width_bounds` refuses its own tolerance at 90 for this reason, and it
        # bites harder here: the search distance is the edge's own drawn width,
        # so at 90 every side street crossing a wide road is inside it and reads
        # as that road's opposed half — a centre line down a street that has one
        # flow. Zero is refused because it admits nothing and the marking then
        # reads as configured while drawing nowhere.
        raise ValueError(f"{where}:opposed_pair_bearing_deg must lie in (0, 90), got {bearing}")

    fraction = float(_require(body, "junction_trim_max_fraction", where))
    if not 0.0 < fraction < 0.5:
        # At a half, an edge trimmed at both ends has nothing left between the
        # two junctions and the ribbon disappears.
        raise ValueError(f"{where}:junction_trim_max_fraction must be in (0, 0.5), got {fraction}")

    # A negative kerb turns the lip inside out, which inverts its winding and
    # renders as a hole; a negative trim pushes the ribbon *past* its junction.
    # Both produce plausible-looking output, which is why they are refused here
    # rather than left to be noticed in the engine.
    #
    # `structure_taper_m` joins them: a negative taper would run the blend the
    # wrong way and widen the road *onto* the deck, which is the defect `Q23`
    # exists to remove arriving through its own fix.
    measures = _measures(
        body,
        where,
        ("kerb_height_m", "kerb_width_m", "junction_trim_factor", "structure_taper_m"),
    )

    return RoadSurface(
        floor_default_m=floor_default_m,
        floor_by_min_speed_limit_kph=floors,
        floor_by_elevation_level=by_level,
        floor_on_structure_m=on_structure,
        structure_taper_m=measures["structure_taper_m"],
        kerb_height_m=measures["kerb_height_m"],
        kerb_width_m=measures["kerb_width_m"],
        junction_trim_factor=measures["junction_trim_factor"],
        junction_trim_max_fraction=fraction,
        opposed_pair_bearing_deg=bearing,
        surface_material=table.get(
            str(_require(body, "surface_material", where)), f"{where}:surface_material"
        ),
        kerb_material=table.get(
            str(_require(body, "kerb_material", where)), f"{where}:kerb_material"
        ),
        kerb_skirt_m=(
            _measures(body, where, ("kerb_skirt_m",))["kerb_skirt_m"]
            if "kerb_skirt_m" in body
            else 0.0
        ),
    )
