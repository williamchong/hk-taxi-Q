"""What a parked vehicle is drawn from: the liveries, the margins every fixture
stands in, and `Shape`, one roster kind's proportions (`tools/make_parked.py`).
"""

from __future__ import annotations

from dataclasses import dataclass

from primitives import Colour

from _lib.vehicle_model import (
    DARK,
    GLASS,
    _rake_run_m,
)

# Liveries. Flat, three to five a vehicle (`ART_DESIGN.md`), each one a
# vehicle a Hong Kong street actually carries.
WHITE = (236, 236, 232)
NAVY = (38, 56, 104)
CREAM = (240, 232, 200)
MINIBUS_GREEN = (24, 122, 72)
CITYBUS_YELLOW = (238, 194, 44)
# The licence colours of the two non-urban taxis (`Q183`), read off
# photographs: the New Territories' leaf green, Lantau's sky blue.
NT_TAXI_GREEN = (46, 150, 66)
LANTAU_TAXI_BLUE = (78, 160, 218)
# Citybus's lower skirt, under the yellow.
CITYBUS_BLUE = (30, 70, 150)
TRAM_GREEN = (22, 108, 60)
# A tram's roof, the model's near-black with the body's green in it.
TRAM_ROOF = (34, 46, 42)
STEEL = (120, 122, 126)

# Fewer segments than the player's 18: a roster wheel is looked at from a car
# going past, and four of them a vehicle over nine kinds is where the triangles
# go. Twelve since the arches opened the wheel to view (`P3-75`); the roster's
# taxis wear the player's hubcap on it.
WHEEL_SEGMENTS = 12

# How far inside the footprint the body's flanks are drawn, so a fixture on
# them — a folded mirror, a handle, a pillar, a seam — stands in the margin
# and the mesh's box stays the footprint the collider is sized from.
SKIN_M = 0.012
# How far a lamp, plate or board stands off the face it is seated on.
FIXTURE_PROUD_M = 0.012
# The arch's radius over the tyre's, and the facets in its curve.
ARCH_CLEARANCE_M = 0.05
ARCH_SEGMENTS = 8
# How deep a wheel well runs in, past the tyre's inner face.
WELL_SPARE_M = 0.06
# A head lamp's chrome bezel: how far it shows round the lens and the
# indicator under it, and how far it stands off the face (the lens stands
# `FIXTURE_PROUD_M`, so the bezel is behind it).
BEZEL_M = 0.02
BEZEL_PROUD_M = 0.004
# How far a line or a strip drawn on a flank stands off it, inside `SKIN_M`.
FLANK_PROUD_M = 0.004
# The bar between a window and the top light over it.
TOP_LIGHT_BAR_M = 0.05
# How much of a corner chamfer a wrap-round pane covers, as shares across it.
CORNER_WRAP = (0.15, 0.85)
# How far a run of windows' surround shows round it.
SURROUND_M = 0.04
# Proud of the glass it lies on (twice `FLANK_PROUD_M` over a surround), and
# still inside `SKIN_M`.
GLINT_PROUD_M = 0.010
# A tram's side lamp: its half-size, and how far a rear one stands inboard of
# the tail lens, on the row of the indicator under it.
SIDE_LAMP_HALF_M = (0.06, 0.05)
SIDE_LAMP_INBOARD_M = 0.2
# Space left above an arch's crown before the waist ring.
WAIST_OVER_ARCH_M = 0.06
# A folding door's leaves (`Shape.door_leaves`): the post each side of them,
# the gap between two, how far a leaf clears the step and the head, and the
# stile round its panel and its pane.
DOOR_POST_M = 0.035
DOOR_LEAF_GAP_M = 0.025
DOOR_LEAF_CLEAR_M = 0.03
DOOR_LEAF_STILE_M = 0.04
# Over the door's frame: the leaf, its panel and pane, the notice. With the
# frame's `FLANK_PROUD_M` the last is 11.5 mm of `SKIN_M`'s 12.
DOOR_LEAF_PROUD_M = (0.003, 0.0055, 0.0075)
# "Mind the doors": the yellow notice at the head of an outer leaf's panel,
# its height and its margin inside the panel.
DOOR_NOTICE = (232, 204, 52)
DOOR_NOTICE_HEIGHT_M = 0.06
DOOR_NOTICE_MARGIN_M = 0.025


@dataclass(frozen=True)
class Glass:
    """A run of side windows on a flat-sided body (`Shape.slab_sided`)."""

    # The glass's foot and head.
    y0_m: float
    y1_m: float
    # The run along the body, from the nose, and the windows in it.
    start_m: float
    end_m: float
    bays: int
    # Which flanks carry it: both, or one where a door or a staircase stands
    # on the other.
    sides: tuple[float, ...] = (-1.0, 1.0)
    pillar_m: float = 0.07
    # A top light this tall split off each window's head by a bar (a tram's).
    top_light_m: float = 0.0
    # A surround in this colour behind the whole run, so thin pillars read as
    # one dark band of glass (a modern bus's bonded glazing); None leaves the
    # body's own paint between the windows.
    surround: Colour | None = None

    def __post_init__(self) -> None:
        if self.bays < 1 or self.end_m - self.start_m <= self.pillar_m * (self.bays - 1):
            raise ValueError(f"a glass run of {self.bays} bays leaves its windows no width")
        light = self.top_light_m + TOP_LIGHT_BAR_M if self.top_light_m else 0.0
        if not 0.0 <= light < self.y1_m - self.y0_m:
            raise ValueError("a glass run's top light leaves no window under it")


@dataclass(frozen=True)
class EndPane:
    """A window, or a dark panel, on a flat-sided body's end face."""

    y0_m: float
    y1_m: float
    rear: bool = False
    # How far inside the end face's own edges it stands.
    inset_m: float = 0.08
    # Carried round onto the two corner chamfers: a wrap-round screen.
    corners: bool = False
    colour: Colour = GLASS

    def __post_init__(self) -> None:
        if not self.y0_m < self.y1_m:
            raise ValueError("an end pane's head is under its foot")


@dataclass(frozen=True)
class Shape:
    """One roster kind as proportions, in metres."""

    kind: str
    length_m: float
    width_m: float
    paint: Colour
    roof: Colour
    # The underside's clearance and the body's rings.
    sill_y_m: float
    belt_y_m: float
    roof_y_m: float
    # Where the glasshouse starts and ends along the body, from the nose
    # (unread on a flat-sided body, whose glass is `side_glass`).
    cabin_front_m: float
    cabin_rear_m: float
    windscreen_rake_deg: float
    backlight_rake_deg: float
    # Chamfer at the vertical corners, and how far the roof draws in.
    corner_cut_m: float
    roof_inset_m: float
    wheel_radius_m: float
    wheel_width_m: float
    # The axles, from the nose.
    axles_m: tuple[float, ...]
    # Wheels along the centreline (a motorcycle), not at the flanks.
    single_track: bool = False
    # A bar at the belt in a second colour (a coach's stripe).
    band: Colour | None = None
    # The band from the sill to the arches' crown, when it is not the paint
    # (Citybus's blue skirt).
    skirt: Colour | None = None
    # The window pillars, when they are not the roof's colour.
    pillar: Colour | None = None
    # Side windows a deck, split by `window_bays - 1` pillars.
    window_bays: int = 2
    bumper: Colour = DARK
    bumper_m: float = 0.06
    bumper_height_m: float = 0.22
    grille: Colour | None = DARK
    plates: bool = True
    # Folded against the glass; a bus's on their stalks would leave the box.
    mirrors: bool = True
    # A handle at the belt behind each side window — on a car, each door's.
    handles: bool = False
    # Wheels in arches. Off, the skirt runs whole to the sill and hides them,
    # and a dark underframe stands in for the trucks (a tram's).
    arches: bool = True
    # Of each deck's height, belt to top: the solid panel under the side
    # glass, and the glass. A lorry's cab has its doors under its windows.
    panel_share: float = 0.0
    glass_share: float = 0.72
    # One lamp centred on the dash (a tram's), or a pair.
    head_lamps: int = 2
    # The authored colour a parked vehicle may wear another of (`Q167`): its
    # paint-marked vertices in this colour take `MARKER_LIVERY`, and
    # `parked.tres`'s `liveries` says what each one wears. None where the
    # colour IS the vehicle — the red taxi, Citybus's yellow, the green tram.
    livery: Colour | None = None
    # The small lamps a tram runs with lit, on the side-lamp circuit: white
    # beside the head lamp, red inboard of each tail lens.
    side_lamps: bool = False
    # Each lens's face drawn in this far from its seat on every side: the
    # facets of a moulded lens, where a box's face is one flat shade (a
    # tram's lamps). 0 is the box.
    lens_bevel_m: float = 0.0
    # A saloon lit behind every window at night: the marker its glass takes.
    cabin: float | None = None
    # The roof of a box body standing behind the cab (`_lorry`).
    cargo_top_m: float | None = None
    # --- A flat-sided body (`P3-85`): one wall from the belt to a crowned
    # roof, its windows applied to it run by run — a double-decker's and a
    # tram's, whose sides do not step in at each deck as stacked glasshouses do.
    slab_sided: bool = False
    # How far under the roof the wall turns in to it.
    crown_m: float = 0.0
    side_glass: tuple[Glass, ...] = ()
    end_panes: tuple[EndPane, ...] = ()
    # A door's head on a flat side.
    door_head_m: float | None = None
    # The rear share of each flank's glass panelled over in the body's paint:
    # a panel van's blind quarter, a minibus's rear corner.
    blind_rear_share: float = 0.0
    # A pale streak across each side window, the sky caught in the glass (the
    # user's pick of five treatments, 2026-11-11): its colour, or None.
    glint: Colour | None = None
    # How far inboard of the flank the corner lamps sit, and how far the
    # bumper stops short of it; a body with deep corner cuts needs more.
    lamp_inset_m: float = 0.22
    bumper_inset_m: float | None = None
    # --- The die-cast pass (`P3-85`): what a 1:64 model of the kind carries
    # that the loft alone does not. Each is off unless the kind sets it.
    # How far the bonnet falls from the scuttle to the nose, and the boot from
    # the backlight's foot to the tail: the three-box profile a flat deck at
    # the belt cannot make.
    nose_drop_m: float = 0.0
    tail_drop_m: float = 0.0
    # Slots round each hubcap (`make_vehicle._wheel`); 0 is the plain disc.
    hub_slots: int = 0
    # A chrome bezel behind each head lamp.
    bezels: bool = False
    # A shut line at each door's edge, where `handles` puts the doors.
    shut_lines: bool = False
    # A strip along each flank between the arches, in this colour.
    rub_strip: Colour | None = None
    # Wiper arms lying at the windscreen's foot.
    wipers: bool = False
    # Passenger doors on the kerb side, each (start, end) from the nose: a
    # dark frame from the step up, two glazed leaves, posts across the glass.
    doors_m: tuple[tuple[float, float], ...] = ()
    # Glazed leaves in those doors; off, the doorway stands open and dark (a
    # tram's, behind its turnstile).
    door_glass: bool = True
    # Folding leaves in each of those doors, one count a door: a pressed panel
    # under a pane at the saloon's windows, a notice on the outer two (a
    # tram's four at its entrance, two at its exit). Empty is `door_glass`'s
    # reading.
    door_leaves: tuple[int, ...] = ()
    # A bar across each deck's side glass: (how far up the glass its centre
    # sits, its height in metres). A minibus's slider rails.
    window_bar: tuple[float, float] | None = None
    # --- The pressed relief (`make_vehicle.embossed`): shading, not geometry,
    # so none of it widens the box. A coach-built side's panel joints, this
    # far apart along the flanks and the roof from amidships.
    joints_m: float | None = None
    # A pressed side's crease along each flank, this high. One line: twice
    # its height must clear the belt.
    crease_y_m: float | None = None
    # A box body's ribs, as `joints_m` on the box alone.
    box_ribs_m: float | None = None

    def __post_init__(self) -> None:
        if self.panel_share + self.glass_share >= 1.0:
            raise ValueError(f"{self.kind}: the panel and the glass leave no roof rail")
        if self.head_lamps not in (1, 2):
            raise ValueError(f"{self.kind}: head_lamps is 1 or 2, not {self.head_lamps}")
        if self.shut_lines and not self.handles:
            raise ValueError(f"{self.kind}: shut lines stand at the doors `handles` places")
        if self.slab_sided and not 0.0 < self.crown_m < self.roof_y_m - self.belt_y_m:
            raise ValueError(f"{self.kind}: a flat-sided body needs a crown under its roof")
        if self.doors_m and self.slab_sided and self.door_head_m is None:
            raise ValueError(f"{self.kind}: a door on a flat side needs `door_head_m`")
        flat_only = self.side_glass or self.end_panes or self.glint or self.crown_m
        if flat_only and not self.slab_sided:
            raise ValueError(f"{self.kind}: applied glass and a crown are a flat-sided body's")
        if self.door_leaves:
            if len(self.door_leaves) != len(self.doors_m) or min(self.door_leaves) < 1:
                raise ValueError(f"{self.kind}: `door_leaves` is a count for each door")
            if self.door_glass or not self.slab_sided:
                raise ValueError(
                    f"{self.kind}: folding leaves stand in a flat side's own doorway, "
                    "not behind `door_glass`"
                )
        if self.joints_m is not None and self.crease_y_m is not None:
            raise ValueError(f"{self.kind}: a flank takes joints or a crease, one of them")
        crease = self.crease_y_m
        if crease is not None and not self.belt_y_m / 2.0 < crease < self.belt_y_m:
            raise ValueError(
                f"{self.kind}: the crease is one line, over half the belt and under it"
            )
        if self.box_ribs_m is not None and self.cargo_top_m is None:
            raise ValueError(f"{self.kind}: ribs are a box body's")
        if self.slab_sided and (self.blind_rear_share or self.window_bar):
            raise ValueError(f"{self.kind}: a blind quarter and a window bar lie on lofted glass")

    @property
    def half_width_m(self) -> float:
        return self.width_m / 2.0

    @property
    def front_z_m(self) -> float:
        return -self.length_m / 2.0

    @property
    def rear_z_m(self) -> float:
        return self.length_m / 2.0

    @property
    def body_half_width_m(self) -> float:
        return self.half_width_m - SKIN_M

    @property
    def body_front_z_m(self) -> float:
        return self.front_z_m + self.bumper_m

    @property
    def body_rear_z_m(self) -> float:
        return self.rear_z_m - self.bumper_m

    @property
    def arch_radius_m(self) -> float:
        return self.wheel_radius_m + ARCH_CLEARANCE_M

    @property
    def waist_y_m(self) -> float:
        """The ring the arches are cut below: over the crown, under the belt."""
        return min(
            self.belt_y_m - 0.03, self.wheel_radius_m + self.arch_radius_m + WAIST_OVER_ARCH_M
        )

    @property
    def skirt_colour(self) -> Colour:
        return self.skirt or self.paint


@dataclass(frozen=True)
class _Glazing:
    """One deck's glasshouse as `_glasshouse` lofts it: belt, the panel's top
    where the glass starts (the belt itself unless `panel_share`), the glass's
    top, and the roof."""

    belt_y: float
    panel_y: float
    glass_y: float
    top_y: float
    # Half-widths at the belt and at the top of the glass.
    belt_half_w: float
    glass_half_w: float
    # The cabin's ends at the belt, and how far each rakes in over the glass.
    front_z: float
    rear_z: float
    front_run: float
    rear_run: float
    cut: float
    inset: float

    def end_z(self, y: float, *, rear: bool) -> float:
        """The raked windscreen's (or backlight's) z at height `y`."""
        t = (y - self.panel_y) / (self.glass_y - self.panel_y)
        return self.rear_z - self.rear_run * t if rear else self.front_z + self.front_run * t

    def glass_top_z(self) -> tuple[float, float]:
        """The side glass's top edge, the shorter of its two — where a pillar,
        a handle or a rack must stand to be on the glass at both ends."""
        return self.front_z + self.front_run + self.cut, self.rear_z - self.rear_run - self.cut

    def roof_end_z(self, *, rear: bool) -> float:
        """Where the roof's flat ends, at the top of the cant rail."""
        if rear:
            return self.rear_z - self.rear_run - self.inset * 0.5
        return self.front_z + self.front_run + self.inset * 0.5

    def side_x(self, y: float) -> float:
        """The side glass's half-width at height `y` — it leans in as it rises."""
        t = (y - self.panel_y) / (self.glass_y - self.panel_y)
        return self.belt_half_w + (self.glass_half_w - self.belt_half_w) * t


def _glazing(shape: Shape, belt_y: float, top_y: float) -> _Glazing:
    panel_y = belt_y + (top_y - belt_y) * shape.panel_share
    glass_rise = (top_y - belt_y) * shape.glass_share
    hw = shape.body_half_width_m
    return _Glazing(
        belt_y=belt_y,
        panel_y=panel_y,
        glass_y=panel_y + glass_rise,
        top_y=top_y,
        belt_half_w=hw,
        glass_half_w=hw - shape.roof_inset_m * 0.6,
        front_z=shape.front_z_m + shape.cabin_front_m,
        rear_z=shape.front_z_m + shape.cabin_rear_m,
        front_run=_rake_run_m(shape.windscreen_rake_deg, glass_rise),
        rear_run=_rake_run_m(shape.backlight_rake_deg, glass_rise),
        cut=shape.corner_cut_m,
        inset=shape.roof_inset_m,
    )
