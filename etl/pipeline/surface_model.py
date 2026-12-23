"""What the surface stage builds a region from: `_Edge`, `_End`, `_Cap`, `_Arm`.

Moved verbatim out of `surface.py` (`Q319`), which still offers what others import from it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import NamedTuple

import numpy as np

from pipeline import surface_region
from pipeline.config import BOTH
from pipeline.surface_codec import (
    _WIDTH,
    MARKING_BUS_LANE,
    MARKING_CENTRE,
    MARKING_DIRECTION,
    MARKING_DIRECTIONS,
    MARKING_KERB_ABSENT,
    MARKING_KERB_NEAR,
    MARKING_KERB_OFF,
    MARKING_LANES,
    MARKING_LANES_FORWARD,
    MARKING_LANES_FORWARD_MAX,
    MARKING_LANES_MAX,
    MARKING_OFFSIDE_KERB,
    MARKING_TRAM,
)

# --------------------------------------------------------------------------
# Building the region
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class _End:
    """One end of one edge, arriving at a node on one elevation level."""

    edge: int
    at_start: bool
    # A neighbour-owned run's end (`P5-7f`): it takes a trim so the cap hull
    # can read its mouth where the owner will draw it, and it moves no counter.
    foreign: bool = False


class _Cap(NamedTuple):
    """One junction cap: the ring, and the elevation level it fills."""

    level: int
    ring: np.ndarray


class _Arm(NamedTuple):
    """One ribbon as it presents itself to a node, for the mitre through it."""

    # Unit plan direction pointing *away* from the node, whichever end arrived.
    away: np.ndarray
    half_width_m: float
    # The node, in x/y/z, as this arm reports it. They agree to the millimetre
    # their coordinates were rounded to, which is why the caller averages them.
    node: np.ndarray


@dataclass
class _Edge:
    """One graph edge, and the ribbon geometry derived from it.

    `points` is `(N, 5)`: x, y, z, the station's half-width and whether `P3-13`
    inserted it — see `_WIDTH` and `_INSERTED`.
    """

    points: np.ndarray
    # The same widths against the **published** polyline, before `dedupe` drops
    # anything. Kept rather than recomputed for the manifest: `_half_widths` is
    # the one place the widening is applied, and a second evaluation of it is a
    # second thing to keep in step with the config.
    published_half_widths: np.ndarray
    # 🔴 **The DRAWN ribbon's centre per published vertex, in `mitres`' frame
    # (`Q107`).** Since the clamp, half a width no longer describes the road:
    # the two rails are cut to the deck independently, so the ribbon is
    # asymmetric about its own centreline and `published_half_widths` is half
    # the *distance between the rails* rather than half a width about zero.
    # Published beside it so a consumer can rebuild the ribbon from
    # `roadsurface.json` alone — which `Q106` found four tools could not do, and
    # all four were wrong about the off-grade network for it.
    published_offsets: np.ndarray
    lanes: int
    # Read straight off the published edge and carried only so `TEXCOORD_1` can
    # say them. Nothing about the ribbon's shape depends on any of the four —
    # they decide which markings the shader draws on it, which is why they
    # arrive here rather than in `_shape`.
    direction: str
    bus_lane: bool
    tram_tracks: bool
    level: int
    length_m: float
    # `roadgraph.json`'s `lanes_forward` as the codec spells it: 0 where the
    # graph published `null` or a one-way edge, else the boundary the two flows
    # part at (`Q126`). Decided in `_prepare`, which is where the graph's
    # vocabulary meets the codec's.
    lanes_forward: int = 0
    # 🔴 **How far this ribbon is drawn off its own centreline, in `mitres`'
    # LEFT-of-travel frame (`Q103`).** Off-grade the published centreline is not
    # the middle of the deck the road is built on — measured p50 0.75 m out and
    # up to 4.90 m — and no publisher draws a viaduct deck edge to correct it
    # against, so the structure itself is the only source. Zero everywhere the
    # graph publishes no offset, which is every level-0 edge.
    #
    # ⚠️ **Added to BOTH boundaries rather than moving `points`.** Shifting the
    # centreline would move everything registered against it — the kerbside
    # runs, the lane coordinate's origin, the junction mitres meeting the
    # neighbouring arm — and all of those belong on the published geometry.
    # What moved is the paint.
    shift_m: float = 0.0
    # Whether the rim columns are this edge's TERRITORY and so ARE its rails
    # (`P3-33c`), rather than a deck the ribbon is merely cut back to (`Q107`).
    territory: bool = False
    # The territory's own stations, kept for `_publish_territory_table`: the
    # corridor is read from them after the trims and never enters the matrix.
    stations: surface_region.Stations | None = None
    # Half the territory's median span. A territory pinches to a wedge at its
    # node, so the end station's own width says nothing about how far back the
    # junction reaches; this is what `end_half_width_m` reads instead.
    mouth_half_m: float = 0.0
    # How far in from each node the territory is still junction-shaped — the trim
    # READ, where `_assign_trims`' radius is the trim guessed (`flare_m`).
    flare_start_m: float = 0.0
    flare_end_m: float = 0.0
    trim_start_m: float = 0.0
    trim_end_m: float = 0.0
    # Whether each trim was held to `junction_trim_max_fraction`'s length
    # ceiling rather than reaching the junction radius (`P3-31`). Filled by
    # `_assign_trims` beside the trims themselves, because the two are one
    # decision: an edge clamped at *both* ends is a stub — a link the source
    # drew between two nodes of one junction, shorter than the caps it joins
    # need — and the stub's ribbon is what is left after both clamps.
    clamped_start: bool = False
    clamped_end: bool = False
    # Filled by `_shape`, once the trims are known. The two carriageway
    # boundaries are stored rather than recomputed so the junction cap is built
    # from the same numbers the ribbon was — a cap derived from an unclamped
    # boundary would miss the arm it is supposed to meet.
    ribbon: np.ndarray | None = None
    offsets: np.ndarray | None = None
    left: np.ndarray | None = None
    right: np.ndarray | None = None
    # The outer edge of each kerb. Stored for the same reason as `left`/`right`
    # and with more riding on it: the overlap test decides what to hide by this
    # line and `_draw_edge` draws that very line, so a second expression
    # re-deriving it could drift and start cutting the kerb somewhere it is
    # still visible — with nothing failing loudly.
    lip_left: np.ndarray | None = None
    lip_right: np.ndarray | None = None
    # Per-segment, per-side: whether this ribbon's kerb is the edge of anything.
    # Filled by `_hide_buried_kerbs` once every ribbon exists, because the answer
    # is a question about the neighbours. `None` until then, and `None` means
    # draw it, so an edge the pass skipped keeps the kerb it always had.
    kerb_left: np.ndarray | None = None
    kerb_right: np.ndarray | None = None
    # Filled by `_read_offside`, after `_hide_buried_kerbs` — it is that pass's
    # answer, summarised per edge, plus what an opposed partner contributes.
    # Defaults are the conservative reading: nothing known, so nothing drawn.
    offside_kerb: bool = False
    # ⚠️ The codec's `k`, not the offset: `k - 1` sixteenths of a lane, with 0
    # meaning "not half of a pair". The bias is what makes 0 mean absence, so
    # the raw field is what is stored and the decode is the consumer's.
    centre_step: int = 0
    # `P3-13`: what kind of kerbside line each side carries, as the codec spells
    # it, and where along the edge it applies. The two are separate because they
    # ship in separate channels — see the codec block — and because the kind is
    # constant per side while the extent is not.
    #
    # ⚠️ **Runs are in the *published* frame**, measured along `roadgraph.json`'s
    # polyline, because that is the only frame the graph has. `_draw_edge`
    # subtracts `trim_start_m` to reach the V the ribbon is drawn at, and doing
    # that anywhere else means doing it twice.
    kerb_near: int = MARKING_KERB_ABSENT
    kerb_off: int = MARKING_KERB_ABSENT
    restrictions: dict[str, list[tuple[float, float]]] = field(default_factory=dict)

    @property
    def is_stub(self) -> bool:
        """A link between two nodes of one junction, clamped at both ends.

        No new knob, and deliberately so (`Q72`): the definition is the two
        existing trim decisions read together. Road Network v2 models a
        junction between two dual carriageways as a cluster of nodes joined by
        short links, one node where each carriageway crosses the other, and a
        link shorter than twice its own trim radius is such a cluster's
        interior — 87 of Wan Chai's 792 edges, p50 9.6 m. Each end of one is
        clamped to 35% of its length, so the two per-node caps it joins stop
        short of each other and the ground between them is the median void
        `P3-31` names (`Q104`).
        """
        return self.clamped_start and self.clamped_end

    def corner(self, at_start: bool, *, on_left: bool) -> np.ndarray | None:
        """One of the two corners this ribbon presents to a junction."""
        plan = self.left if on_left else self.right
        if plan is None or self.ribbon is None:
            return None
        row = 0 if at_start else -1
        return np.array([plan[row][0], self.ribbon[row][1], plan[row][1]])

    def marking_code(self, surface_class: int) -> float:
        """This edge's packed `TEXCOORD_1.x` for one of its surface classes.

        An unrecognised `direction` packs as 0 rather than raising: the codec
        reads 0 as "absent" everywhere, so the shader falls back to the markings
        that need no direction instead of drawing a wrong centre line. The
        closed vocabulary is `roads.py`'s to enforce, and it does.

        ⚠️ **The guard is per field, not on the total, and the total cannot
        stand in for it.** `lanes` is the only unbounded input — city config
        authors it per road class with no ceiling — and at 16 it packs to 64,
        carries into `direction`, and still leaves a total under
        `MARKING_CODE_MAX`. So a check on the sum passes while the code decodes
        as no lanes travelling in a direction the vocabulary does not have.
        """
        if not 0 < self.lanes <= MARKING_LANES_MAX:
            raise ValueError(
                f"{self.lanes} lanes is past what `TEXCOORD_1` can say "
                f"(1-{MARKING_LANES_MAX}): the code would carry into `direction`"
            )
        # The top field, so a value past it is not a carry but a code past the
        # decode's ceiling — the same silent failure by a different route.
        if not 0 <= self.lanes_forward <= MARKING_LANES_FORWARD_MAX:
            raise ValueError(
                f"lanes_forward {self.lanes_forward} is past what `TEXCOORD_1` can say "
                f"(0-{MARKING_LANES_FORWARD_MAX}): `_prepare` should have refused it"
            )
        if self.lanes_forward and not (
            self.direction == BOTH and 0 < self.lanes_forward < self.lanes
        ):
            raise ValueError(
                f"lanes_forward {self.lanes_forward} on a {self.direction} edge of "
                f"{self.lanes} lanes: a split is a boundary strictly inside a two-way road"
            )
        return float(
            surface_class
            + MARKING_LANES * self.lanes
            + MARKING_DIRECTION * MARKING_DIRECTIONS.get(self.direction, 0)
            + MARKING_BUS_LANE * int(self.bus_lane)
            + MARKING_TRAM * int(self.tram_tracks)
            + MARKING_OFFSIDE_KERB * int(self.offside_kerb)
            + MARKING_CENTRE * self.centre_step
            + MARKING_KERB_NEAR * self.kerb_near
            + MARKING_KERB_OFF * self.kerb_off
            + MARKING_LANES_FORWARD * self.lanes_forward
        )

    def end_half_width_m(self, at_start: bool) -> float:
        """The half-width this edge arrives at a node with.

        Its *own* end, not the widest anywhere along it: since `Q23` those can
        differ by the whole widening factor, and it is the end that decides how
        far back the junction cap has to reach to meet this arm.
        """
        return max(float(self.points[0 if at_start else -1, _WIDTH]), self.mouth_half_m)
