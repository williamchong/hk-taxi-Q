"""The taxi's body, part by part, for `make_vehicle.py`.

The seated fixtures, the greenhouse, the bumpers, both ends, the mirrors, the
die-cast pass and the wheel, and `taxi_parts`, which assembles them. The flank
and the door are `_lib/vehicle_flank.py`'s.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from pipeline.gltf import MeshData
from pipeline.mesh import merge
from primitives import Colour, box, box_at, flank_edges, loft, polygon, polygon_facing, ring

from _lib.vehicle_flank import _doorway, _flank, _flank_detail, _rear_door_z_m, door_span_m
from _lib.vehicle_markers import _check_wiring
from _lib.vehicle_model import (
    AMBER,
    BADGE_GREEN,
    CLEAR,
    DARK,
    DEEP_RED,
    FIXTURE_PROUD_M,
    GLASS,
    GLINT,
    GLINT_FOOT,
    GLINT_LEAN,
    GLINT_PROUD_M,
    KERB_SIDE,
    LAMP,
    RED,
    SILVER,
    Chassis,
    Proportions,
    _rake_run_m,
    opening_radius_m,
)

# --------------------------------------------------------------------------
# Primitives
# --------------------------------------------------------------------------


def _seated_depth(
    shape: Proportions, y_low: float, y_high: float, *, rear: bool
) -> tuple[float, float]:
    """(inner z, outer z) for a fixture covering this band of the nose or tail.

    The panel a lamp or a plate sits on is not vertical — `face_inset_m` draws
    the body in by up to 14 cm between the belt line and the sill — so seating
    one takes two numbers, not a thickness. The back goes to where the panel is
    furthest *in*, so nothing hangs off the paint at one edge; the face stands
    `FIXTURE_PROUD_M` clear of where the panel is furthest *out*, so it is
    visible along its whole height rather than only in the middle.

    That distinction did not exist while the bumper was a bar: it was flat, and
    everything low on the car was bolted to it with one hand-copied z.

    ⚠️ **Every profile knot inside the band is sampled, not just its edges.**
    `face_inset_m` is not monotonic — the body is furthest out at
    `belt_y_m - bevel_m * 1.4`, in the *middle* of the range — so two endpoints
    do not bracket it. Measured on the top tail-lamp lens, which straddles that
    knot, the two-sample version delivered 8.5 mm of the 15 mm it promises.
    Nothing showed, because the shortfall was smaller than the margin; shrink
    `FIXTURE_PROUD_M` and the lens sinks into the paint at mid-height only.

    ⚠️ **It compensates in y alone, and the corner chamfer is a function of x.**
    A fixture placed outboard of `half_width_m - corner_cut_m` overhangs the
    chamfer, and its back cap then floats clear of the paint: 10 cm on the tail
    lamps, 9 cm on the indicators, measured. Invisible at the angles the car is
    drawn at and pre-existing — the bezel this replaced overhung further — so it
    is recorded rather than fixed. Do not read the promise above as covering x.
    """
    outermost, innermost = _inset_span(shape, y_low, y_high)
    end = shape.rear_z_m if rear else shape.front_z_m
    inward = -1.0 if rear else 1.0
    return (
        end + inward * innermost,
        end + inward * (outermost - FIXTURE_PROUD_M),
    )


def _inset_span(shape: Proportions, y_low: float, y_high: float) -> tuple[float, float]:
    """(least, greatest) `face_inset_m` across a band of the nose or tail —
    sampled at every profile knot inside it, for the reason `_seated_depth`
    gives: the profile is not monotonic, so the band's edges do not bracket it."""
    knots = [y for _, y, _ in shape.lower_profile if y_low < y < y_high]
    insets = [shape.face_inset_m(y) for y in (y_low, y_high, *knots)]
    return min(insets), max(insets)


def _flush_fixture(
    shape: Proportions,
    *,
    centre: tuple[float, float],
    half: tuple[float, float],
    colour: Colour,
    rear: bool,
    name: str,
    extra_m: float = 0.0,
) -> MeshData:
    """A rectangular lamp or plate seated in the nose or the tail. See `_seated_depth`.

    `extra_m` stands it that much further out, so a lens can sit proud of the
    bezel it is set in and a plate proud of its frame.
    """
    half_x, half_y = half
    x, y = centre
    inner, outer = _seated_depth(shape, y - half_y, y + half_y, rear=rear)
    outer += extra_m if rear else -extra_m
    z0, z1 = sorted((inner, outer))
    return box((x - half_x, y - half_y, z0), (x + half_x, y + half_y, z1), colour, name=name)


def _high_brake_lamp(shape: Proportions) -> MeshData:
    """The high-level brake lamp, in the bottom centre of the backlight.

    The third brake lamp every car built since the nineties carries, and the one
    the driver behind actually reads — it is at eye height and in the middle of
    the car, where the outer cluster is neither. On the chase camera, which
    `ART_DESIGN.md` calls the only angle most players ever see, it is the most
    visible lamp on the vehicle.

    ⚠️ **"Inside the window" is a look, not a coordinate.** The glazing is an
    opaque flat colour — there is no transparency on this car and
    `ART_DESIGN.md`'s anti-goals keep it that way — so a lamp *behind* the
    backlight is a lamp that is never drawn. It is seated on the glass the same
    way the tail lamps are seated on the paint: `FIXTURE_PROUD_M` clear of the
    surface, which at 15 mm on a 4 m car reads as sitting in the window rather
    than as bolted to the outside of it.

    ⚠️ **Seated against the backlight's rake, which is why this is not a
    `box_at`.** The screen leans 30° off vertical, so its z moves 12 mm across
    the lamp's own 44 mm of height. Ignoring that sinks the top edge into the
    glass and floats the bottom one off it — the same arithmetic `_seated_depth`
    does for the nose and the tail, against a different surface, which is why it
    is done here rather than by calling that.
    """
    y_low = shape.belt_y_m + shape.high_brake_rise_m - shape.high_brake_half_height_m
    y_high = shape.belt_y_m + shape.high_brake_rise_m + shape.high_brake_half_height_m
    if y_low <= shape.belt_y_m or y_high >= shape.glass_top_y_m:
        raise ValueError(
            f"the high-level brake lamp spans y {y_low:+.3f}..{y_high:+.3f}, which leaves the "
            f"glazed band {shape.belt_y_m:+.3f}..{shape.glass_top_y_m:+.3f} — "
            "it would be seated on the boot lid or the cant rail, not in the window"
        )

    # Rake carries the backlight forward as it rises, so the low edge is the one
    # furthest back. The box runs from the high edge's plane — the innermost
    # point, so nothing hangs off the glass — to the low edge's, plus the stand-off.
    z_high = shape.cabin_ends_m(y_high - shape.belt_y_m)[1]
    z_low = shape.cabin_ends_m(y_low - shape.belt_y_m)[1]
    return box(
        (-shape.high_brake_half_width_m, y_low, z_high),
        (shape.high_brake_half_width_m, y_high, z_low + FIXTURE_PROUD_M),
        DEEP_RED,
        name="taillamp_high_brake",
    )


# --------------------------------------------------------------------------
# The die-cast pass: the parts a 1:64 Crown Comfort carries
# --------------------------------------------------------------------------


def _corner_fill(
    shape: Proportions,
    profile: Sequence[tuple[float, float, float]],
    ends: tuple[float, float],
) -> list[MeshData]:
    """Close the slit between each corner chamfer and the flank.

    🔴 **The slit shipped.** `_flank` starts at the chamfer of the most inset
    ring, the sill's, because a flank running further would stand proud of that
    ring as a fin. Every ring above it chamfers out less far, so between its
    chamfer and the flank there was nothing, up to 8 cm at the shoulder, and
    the road showed through each corner of the car at close range. This draws
    that stretch band by band in the flank's own plane: each quad runs from the
    ring's own chamfer to the flank, so nothing can stand proud, and it is
    painted as the flank is — dark below the rocker line, red above.
    """
    front_z, rear_z = shape.front_z_m, shape.rear_z_m
    flank_z0, flank_z1 = ends
    parts: list[MeshData] = []
    for side_tag, side in (("l", -1.0), ("r", 1.0)):
        x = side * shape.half_width_m
        for i in range(len(profile) - 1):
            (inset_a, y_a, cut_a), (inset_b, y_b, cut_b) = profile[i], profile[i + 1]
            colour = DARK if y_b <= shape.rocker_top_y_m + 1e-9 else RED
            for end, (start_a, start_b, stop) in (
                ("front", (front_z + inset_a + cut_a, front_z + inset_b + cut_b, flank_z0)),
                ("rear", (rear_z - inset_a - cut_a, rear_z - inset_b - cut_b, flank_z1)),
            ):
                quad = [(x, y_a, start_a), (x, y_a, stop), (x, y_b, stop), (x, y_b, start_b)]
                made = _facing_or_none(
                    quad, colour, (side, 0.0, 0.0), name=f"corner_{side_tag}_{end}_{i}"
                )
                if made is not None:
                    parts.append(made)
    return parts


def _facing_or_none(
    points: Sequence[tuple[float, ...]], colour: Colour, outward: Sequence[float], name: str
) -> MeshData | None:
    """`polygon_facing`, after dropping repeated corners; None if under three
    remain, where a band or a strip has pinched to an edge."""
    kept = [p for k, p in enumerate(points) if p != points[k - 1]]
    if len(kept) < 3:
        return None
    return polygon_facing(kept, colour, outward, name=name)


def _flank_span_m(shape: Proportions) -> tuple[float, float]:
    """(front z, rear z) where the flat flank starts and stops — the chamfers'
    inner edges, as `taxi_body` clamps `_flank` to."""
    profile = shape.lower_profile
    return (
        max(shape.front_z_m + inset_z + ring_cut for inset_z, _, ring_cut in profile),
        min(shape.rear_z_m - inset_z - ring_cut for inset_z, _, ring_cut in profile),
    )


def _greenhouse(chassis: Chassis, shape: Proportions) -> list[MeshData]:
    """The cabin: a glazed band with its pillars painted in, under the cant rail.

    The glazed band is drawn face by face rather than lofted, because each face
    takes its own colour: the screens glass, the chamfers either side of them
    silver — those are the A- and C-pillars — and each flank split along z into
    the front door's window, a dark B-pillar sash, the rear door's window, a
    dark sash at its trailing edge, a quarter light and the silver C-pillar.

    ⚠️ **Painted, never boxed.** Pillars were boxes once and stood 0.14 m proud
    of a greenhouse that tapers as it rises (`_flank_detail`). A split along z
    keeps every piece in the flank's own plane, because the plane holds every
    line parallel to z between the two rings.
    """
    sections = shape.greenhouse_profile
    lower, upper = ring(*sections[0]), ring(*sections[1])
    corners = len(lower)
    flanks = flank_edges(corners)
    centre = np.mean(np.asarray(lower, dtype=np.float64), axis=0)
    centre[1] = 0.0
    rear_door_z = _rear_door_z_m(chassis, shape)
    band = shape.glass_band_m
    moulding = min(0.45, shape.belt_moulding_m / band) if band > 0.0 else 0.0

    parts: list[MeshData] = []
    # Of a flank's six pieces (`colours` below), the two door windows.
    GLINT_PANES = (0, 2)
    for edge in range(corners):
        nxt = (edge + 1) % corners
        a0, b0 = np.asarray(lower[edge]), np.asarray(lower[nxt])
        a1, b1 = np.asarray(upper[edge]), np.asarray(upper[nxt])
        outward = np.mean([a0, b0, a1, b1], axis=0) - centre
        outward[1] = 0.0
        if edge not in flanks:
            colour = GLASS if edge in (0, corners // 2) else SILVER
            made = _facing_or_none(
                [tuple(b0), tuple(a0), tuple(a1), tuple(b1)], colour, outward, f"glass_{edge}"
            )
            if made is not None:
                parts.append(made)
            continue
        # Front-to-rear along this flank, at the belt and at the top of the glass.
        (zl0, zl1), (zu0, zu1) = sorted((a0[2], b0[2])), sorted((a1[2], b1[2]))
        xl, xu = float(a0[0]), float(a1[0])
        yl, yu = float(a0[1]), float(a1[1])
        mid = shape.cabin_mid_z_m
        c_belt = rear_door_z + shape.sash_half_m + shape.quarter_glass_m
        cuts = [
            (zl0, zu0),
            (mid - shape.b_pillar_half_m,) * 2,
            (mid + shape.b_pillar_half_m,) * 2,
            (rear_door_z - shape.sash_half_m,) * 2,
            (rear_door_z + shape.sash_half_m,) * 2,
            (c_belt, c_belt - shape.c_pillar_lean_m),
            (zl1, zu1),
        ]
        colours = (GLASS, DARK, GLASS, DARK, GLASS, SILVER)
        bounds = [(float(np.clip(zb, zl0, zl1)), float(np.clip(zt, zu0, zu1))) for zb, zt in cuts]
        for k, colour in enumerate(colours):
            (zb0, zt0), (zb1, zt1) = bounds[k], bounds[k + 1]
            if zb1 <= zb0 and zt1 <= zt0:
                continue
            zb1, zt1 = max(zb1, zb0), max(zt1, zt0)
            strips = [(0.0, 1.0, colour)]
            if colour is GLASS and moulding > 0.0:
                strips = [(0.0, moulding, SILVER), (moulding, 1.0, GLASS)]
            for s, (t0, t1, paint) in enumerate(strips):
                # Each corner is `t` of the way from the belt up to the top of
                # the glass, on the line joining `zb` at the belt to `zt` there.
                points = [
                    (xl + t * (xu - xl), yl + t * (yu - yl), zb + t * (zt - zb))
                    for zb, zt, t in (
                        (zb0, zt0, t0),
                        (zb1, zt1, t0),
                        (zb1, zt1, t1),
                        (zb0, zt0, t1),
                    )
                ]
                made = _facing_or_none(
                    points,
                    paint,
                    outward,
                    f"glass_{edge}_{k}_{s}",
                )
                if made is not None:
                    parts.append(made)
                # The two door windows take the streak; the quarter light is
                # too small to carry one.
                if shape.glint and paint is GLASS and k in GLINT_PANES and made is not None:
                    reach = outward / np.linalg.norm(outward) * GLINT_PROUD_M
                    foot0, foot1 = GLINT_FOOT
                    # (along the pane, up it): the foot, then the head leant back.
                    streak = (
                        (foot0, t0),
                        (foot1, t0),
                        (foot1 - GLINT_LEAN, t1),
                        (foot0 - GLINT_LEAN, t1),
                    )
                    parts.append(
                        polygon_facing(
                            [
                                (
                                    xl + t * (xu - xl) + float(reach[0]),
                                    yl + t * (yu - yl),
                                    (zb0 + t * (zt0 - zb0)) * (1.0 - u)
                                    + (zb1 + t * (zt1 - zb1)) * u
                                    + float(reach[2]),
                                )
                                for u, t in streak
                            ],
                            GLINT,
                            outward,
                            name=f"glint_{edge}_{k}",
                        )
                    )
    parts.append(polygon_facing(lower, GLASS, (0.0, -1.0, 0.0), name="glass_bottom"))
    parts.append(
        loft(
            [ring(*sections[1]), ring(*sections[2])],
            [SILVER],
            bottom=None,
            top=SILVER,
            name="greenhouse",
        )
    )
    return parts


def _bar_depth_m(shape: Proportions, *, rear: bool) -> tuple[float, float]:
    """(inner z, outer z) of the bumper bar across the nose or the tail.

    Its back goes behind the deepest point of the panel across its band, so
    nothing shows between bar and body; its face stands `bumper_proud_m` clear
    of the outermost. Sampled at every profile knot inside the band, for the
    reason `_seated_depth` gives.
    """
    outermost, innermost = _inset_span(shape, shape.bar_bottom_y_m, shape.bumper_top_y_m)
    end = shape.rear_z_m if rear else shape.front_z_m
    inward = -1.0 if rear else 1.0
    return (
        end + inward * (innermost + 0.02),
        end + inward * (outermost - shape.bumper_proud_m),
    )


def _bar_seat_z(shape: Proportions, *, rear: bool) -> tuple[float, float]:
    """(low z, high z) of a fixture on the bumper bar: 5 mm into the bar's face
    and `FIXTURE_PROUD_M` out of it."""
    _, outer = _bar_depth_m(shape, rear=rear)
    inward = -1.0 if rear else 1.0
    low, high = sorted((outer + inward * 0.005, outer - inward * FIXTURE_PROUD_M))
    return low, high


def _on_bar(
    shape: Proportions,
    *,
    centre: tuple[float, float],
    half: tuple[float, float],
    colour: Colour,
    rear: bool,
    name: str,
) -> MeshData:
    """A plate standing on the bumper bar's face, `FIXTURE_PROUD_M` clear of it."""
    z0, z1 = _bar_seat_z(shape, rear=rear)
    (x, y), (hx, hy) = centre, half
    return box((x - hx, y - hy, z0), (x + hx, y + hy, z1), colour, name=name)


def _bumpers(chassis: Chassis, shape: Proportions) -> list[MeshData]:
    """Front and rear bumper bars, wrapping each corner back to the wheel arch.

    Five convex pieces an end — the bar across, a corner prism following the
    chamfer, and a side piece on each flank — because a bar that wraps is
    concave in plan and `loft` turns faces outward from a centroid. Each piece
    is convex, so each one faces the right way by construction.
    """
    y0, y1 = shape.bar_bottom_y_m, shape.bumper_top_y_m
    profile = shape.lower_profile
    ys = [entry[1] for entry in profile]
    cut = float(np.interp((y0 + y1) / 2.0, ys, [entry[2] for entry in profile]))
    outermost, _ = _inset_span(shape, y0, y1)
    hw = shape.half_width_m
    parts: list[MeshData] = []
    for rear in (False, True):
        end_tag = "rear" if rear else "front"
        inward = -1.0 if rear else 1.0
        end = shape.rear_z_m if rear else shape.front_z_m
        inner, outer = _bar_depth_m(shape, rear=rear)
        face_z = end + inward * outermost
        side_z = face_z + inward * cut
        z0, z1 = sorted((inner, outer))
        parts.append(box((-(hw - cut), y0, z0), (hw - cut, y1, z1), DARK, name=f"bumper_{end_tag}"))
        axle = chassis.axle_z_m[1 if rear else 0]
        arch_z = axle - inward * (opening_radius_m(chassis, shape) + 0.005)
        for tag, side in (("l", -1.0), ("r", 1.0)):
            plan = [
                (side * (hw - cut), outer),
                (side * (hw + shape.bumper_side_proud_m), side_z),
                (side * (hw - 0.03), side_z),
                (side * (hw - cut), inner),
            ]
            parts.append(
                loft(
                    [[(x, y, z) for x, z in plan] for y in (y0, y1)],
                    [DARK],
                    bottom=DARK,
                    top=DARK,
                    name=f"bumper_{end_tag}_corner_{tag}",
                )
            )
            if (arch_z - side_z) * inward > 0.0:
                za, zb = sorted((side_z, arch_z))
                xa, xb = sorted((side * (hw - 0.03), side * (hw + shape.bumper_side_proud_m)))
                parts.append(box((xa, y0, za), (xb, y1, zb), DARK, name=f"bumper_{end_tag}_{tag}"))
    return parts


def _front_end(shape: Proportions) -> list[MeshData]:
    """Grille, headlamps in their bezels, indicators, fog lamps, plate, badge
    and the wipers lying at the foot of the windscreen."""
    parts: list[MeshData] = []
    gy, gh, gw = shape.grille_y_m, shape.grille_half_height_m, shape.grille_half_width_m
    # ⚠️ Bars across the whole width, never blocks. Three silver blocks in the
    # middle of the grille read as three white squares floating on the nose;
    # a frame and full-width bars read as the chrome grille the die-cast has.
    rim = 0.022
    # The dark field fills the frame's opening and no more: drawn to the
    # frame's outline, its top and bottom lay in the frame's own planes,
    # facing the same way, and the two colours z-fought along the edges.
    parts.append(
        _flush_fixture(
            shape,
            centre=(0.0, gy),
            half=(gw - rim, gh - rim),
            colour=DARK,
            rear=False,
            name="grille",
        )
    )
    pieces = [
        ((0.0, gy + gh - rim / 2.0), (gw, rim / 2.0)),
        ((0.0, gy - gh + rim / 2.0), (gw, rim / 2.0)),
        ((-gw + rim / 2.0, gy), (rim / 2.0, gh)),
        ((gw - rim / 2.0, gy), (rim / 2.0, gh)),
    ]
    for k in range(shape.grille_bars):
        y = gy - gh + rim + (k + 1) * (2.0 * (gh - rim)) / (shape.grille_bars + 1)
        pieces.append(((0.0, y), (gw - rim, 0.006)))
    for k, (centre, half) in enumerate(pieces):
        parts.append(
            _flush_fixture(
                shape,
                centre=centre,
                half=half,
                colour=SILVER,
                rear=False,
                name=f"grille_bar_{k}",
                extra_m=0.006,
            )
        )
    parts.append(
        _flush_fixture(
            shape,
            centre=(0.0, gy + 0.01),
            half=(0.045, 0.032),
            colour=SILVER,
            rear=False,
            name="grille_emblem",
            extra_m=0.012,
        )
    )
    hy, hh = shape.headlamp_y_m, shape.headlamp_half_height_m
    for tag, side in (("l", -1.0), ("r", 1.0)):
        # The front cluster is three lamps, not one pale block: the main beam
        # inboard, an amber indicator outboard of it, and a small white lamp low
        # on the car. The amber is what stops the nose reading as two blank
        # rectangles, and it pairs with the amber in the tail cluster.
        # ⚠️ `headlamp_x_m` is also authored in `taxi.tscn` — see the dial.
        parts.append(
            _flush_fixture(
                shape,
                centre=(side * shape.headlamp_x_m, hy),
                half=(shape.headlamp_half_width_m + 0.018, hh + 0.018),
                colour=SILVER,
                rear=False,
                name=f"bezel_{tag}",
            )
        )
        parts.append(
            _flush_fixture(
                shape,
                centre=(side * shape.headlamp_x_m, hy),
                half=(shape.headlamp_half_width_m, hh),
                colour=CLEAR,
                rear=False,
                name=f"headlamp_{tag}",
                extra_m=0.006,
            )
        )
        parts.append(
            _flush_fixture(
                shape,
                centre=(side * shape.front_indicator_x_m, hy),
                half=(shape.front_indicator_half_width_m, hh),
                colour=AMBER,
                rear=False,
                name=f"indicator_{tag}",
            )
        )
        parts.append(
            _flush_fixture(
                shape,
                centre=(side * 0.62, shape.foglamp_y_m),
                half=(0.08, shape.foglamp_half_height_m),
                colour=LAMP,
                rear=False,
                name=f"foglamp_{tag}",
            )
        )
    parts.append(
        _on_bar(
            shape,
            centre=(0.0, shape.plate_front_y_m),
            half=(shape.plate_half_width_m, shape.plate_half_height_m),
            colour=LAMP,
            rear=False,
            name="plate_front",
        )
    )
    parts.append(_badge(shape, rear=False))
    # Wipers parked along the foot of the screen, each a dark bar half in the glass.
    rake = shape.windscreen_rake_deg
    y_low, y_high = shape.belt_y_m + 0.02, shape.belt_y_m + 0.036
    z_front = shape.cabin_front_z_m + _rake_run_m(rake, y_low - shape.belt_y_m) - 0.015
    z_back = shape.cabin_front_z_m + _rake_run_m(rake, y_high - shape.belt_y_m) + 0.006
    for k, (xa, xb) in enumerate(((-0.62, -0.08), (-0.02, 0.50))):
        parts.append(box((xa, y_low, z_front), (xb, y_high, z_back), DARK, name=f"wiper_{k}"))
    return parts


def _tail_lenses(shape: Proportions) -> tuple[tuple[float, float, Colour, str], ...]:
    """Each tail lens as (bottom y, top y, colour, circuit), top to bottom.

    ⚠️ **Red over amber over white**, from the die-cast's rear: red above, the
    white reverse lens at the foot, level with the garnish. It was amber over
    white over red, read off earlier photographs — the order is a reference
    call and this is the one the die-cast shows. Named for the circuit, so the
    order and the wiring stay one list; `_die_cast_flank` wraps the red one
    round the corner.
    """
    bottom, top = shape.tail_lamp_y_m
    tall = top - bottom
    split_white, split_amber = bottom + 0.24 * tall, bottom + 0.44 * tall
    return (
        (split_amber, top, RED, "brake"),
        (split_white, split_amber, AMBER, "indicator"),
        (bottom, split_white, LAMP, "reverse"),
    )


def _rear_end(shape: Proportions) -> list[MeshData]:
    """Tail clusters, the chrome garnish between them, the plate in its chrome
    frame, the maker's emblem and the rear badge."""
    parts: list[MeshData] = []
    bottom, top = shape.tail_lamp_y_m
    lenses = _tail_lenses(shape)
    lx, lw = shape.tail_lamp_x_m, shape.tail_lamp_half_width_m
    for tag, side in (("l", -1.0), ("r", 1.0)):
        for y0, y1, colour, circuit in lenses:
            spans = [(lx - lw, lx + lw, colour, circuit)]
            if circuit == "reverse":
                split = lx - lw + shape.reverse_lamp_width_m
                spans = [(lx - lw, split, colour, circuit), (split, lx + lw, RED, "brake_low")]
            for xa, xb, lens, wired in spans:
                parts.append(
                    _flush_fixture(
                        shape,
                        centre=(side * (xa + xb) / 2.0, (y0 + y1) / 2.0),
                        half=((xb - xa) / 2.0, (y1 - y0) / 2.0),
                        colour=lens,
                        rear=True,
                        name=f"taillamp_{tag}_{wired}",
                    )
                )
    parts.append(
        _flush_fixture(
            shape,
            centre=(0.0, bottom + shape.garnish_m / 2.0),
            half=(lx - lw - 0.005, shape.garnish_m / 2.0),
            colour=SILVER,
            rear=True,
            name="garnish",
        )
    )
    pw, ph, py = shape.plate_half_width_m, shape.plate_half_height_m, shape.plate_rear_y_m
    parts.append(
        _flush_fixture(
            shape,
            centre=(0.0, py),
            half=(pw + 0.025, ph + 0.02),
            colour=SILVER,
            rear=True,
            name="plate_rear_frame",
            extra_m=0.004,
        )
    )
    parts.append(
        _flush_fixture(
            shape,
            centre=(0.0, py),
            half=(pw, ph),
            colour=AMBER,
            rear=True,
            name="plate_rear",
            extra_m=0.010,
        )
    )
    emblem_y = min(py + ph + 0.06, top - 0.03)
    parts.append(
        _flush_fixture(
            shape,
            centre=(0.0, emblem_y),
            half=(0.04, 0.025),
            colour=SILVER,
            rear=True,
            name="emblem_rear",
        )
    )
    parts.append(_badge(shape, rear=True))
    return parts


def _mirrors(shape: Proportions) -> list[MeshData]:
    """Door mirrors on a stalk at the front of the front door's window.

    Dark housings with their glass facing back, as the die-cast's: wider than
    deep, standing `mirror_reach_m` off the door.
    """
    parts: list[MeshData] = []
    z = shape.cabin_front_z_m + shape.corner_cut_m * 0.8 + 0.06
    y = shape.belt_y_m + 0.075
    hw = shape.half_width_m
    for tag, side in (("l", -1.0), ("r", 1.0)):
        xa, xb = sorted((side * (shape.cabin_half_width_m - 0.01), side * (hw + 0.04)))
        parts.append(
            box(
                (xa, shape.belt_y_m + 0.02, z - 0.03),
                (xb, y, z + 0.03),
                DARK,
                name=f"mirror_stalk_{tag}",
            )
        )
        centre = (side * (hw + shape.mirror_reach_m), y, z)
        parts.append(box_at(centre, (0.075, 0.05, 0.035), DARK, name=f"mirror_{tag}"))
        # The glass is one quad 4 mm off the housing's back, the only way it faces.
        gx, gz = centre[0], z + 0.039
        parts.append(
            polygon_facing(
                [
                    (gx - 0.062, y - 0.04, gz),
                    (gx + 0.062, y - 0.04, gz),
                    (gx + 0.062, y + 0.04, gz),
                    (gx - 0.062, y + 0.04, gz),
                ],
                GLASS,
                (0.0, 0.0, 1.0),
                name=f"mirror_glass_{tag}",
            )
        )
    return parts


def _die_cast_flank(chassis: Chassis, shape: Proportions) -> list[MeshData]:
    """The rub strip, the door shut lines, the wrap-round lenses, the wing
    repeaters and the filler lid.

    ⚠️ **Each of these was tried once and refused, and none is in the form it
    was refused in.** The rub strip was a bar 2-3 cm proud at the belt that read
    as a stick; this one is 2.8 cm tall at the bumper line, where the die-cast
    has it, and continues the bumper bar down the doors. The shut lines were
    ribs a centimetre proud; these are paint, `shut_line_proud_m` off the panel
    only so they cannot z-fight it.
    """
    parts: list[MeshData] = []
    hw = shape.half_width_m
    opening = opening_radius_m(chassis, shape)
    front_axle, rear_axle = chassis.axle_z_m
    rear_door_z = _rear_door_z_m(chassis, shape)
    door = door_span_m(chassis, shape)
    flank_z0, flank_z1 = _flank_span_m(shape)
    strip_bottom, strip_top = shape.rub_strip_y_m
    red_bottom, tail_top, _, _ = _tail_lenses(shape)[0]
    for tag, side in (("l", -1.0), ("r", 1.0)):
        xa, xb = sorted((side * (hw - 0.005), side * (hw + shape.rub_strip_proud_m)))
        runs = [(front_axle + opening + 0.01, rear_axle - opening - 0.01)]
        if side == KERB_SIDE:
            runs = [(runs[0][0], door[0] - 0.004), (door[1] + 0.004, runs[0][1])]
        for k, (za, zb) in enumerate(runs):
            if zb > za:
                parts.append(
                    box((xa, strip_bottom, za), (xb, strip_top, zb), DARK, name=f"rub_{tag}_{k}")
                )
        # Shut lines: the front door's leading edge on both sides; the split
        # between the doors and the rear door's trailing edge on the offside,
        # where no real doorway is cut.
        lines = [shape.cabin_front_z_m]
        if side != KERB_SIDE:
            lines += [shape.cabin_mid_z_m, rear_door_z]
        # One quad each, not a box: a box this thin is all sliver walls.
        x = side * (hw + shape.shut_line_proud_m)
        y0, y1 = shape.sill_y_m + 0.01, shape.belt_y_m - 0.005
        for k, z in enumerate(lines):
            za, zb = z - shape.shut_line_half_width_m, z + shape.shut_line_half_width_m
            parts.append(
                polygon_facing(
                    [(x, y0, za), (x, y0, zb), (x, y1, zb), (x, y1, za)],
                    DARK,
                    (side, 0.0, 0.0),
                    name=f"shut_{tag}_{k}",
                )
            )
        lens_x = sorted((side * (hw - 0.004), side * (hw + 0.010)))
        hy, hh = shape.headlamp_y_m, shape.headlamp_half_height_m
        parts.append(
            box(
                (lens_x[0], hy - hh, flank_z0),
                (lens_x[1], hy + hh, flank_z0 + 0.08),
                AMBER,
                name=f"indicator_{tag}_side",
            )
        )
        parts.append(
            box(
                (lens_x[0], red_bottom, flank_z1 - 0.10),
                (lens_x[1], tail_top, flank_z1),
                RED,
                name=f"taillamp_{tag}_side",
            )
        )
        repeater_y = (shape.bumper_top_y_m + shape.belt_y_m) / 2.0
        repeater_z = front_axle + 0.28
        parts.append(
            box(
                (lens_x[0], repeater_y - 0.018, repeater_z - 0.035),
                (lens_x[1], repeater_y + 0.018, repeater_z + 0.035),
                AMBER,
                name=f"indicator_{tag}_repeater",
            )
        )
    side = -KERB_SIDE
    xa, xb = sorted((side * (hw - 0.003), side * (hw + 0.005)))
    lid_y, lid_z = shape.belt_y_m - 0.13, rear_axle + 0.24
    parts.append(
        box(
            (xa, lid_y - 0.06, lid_z - 0.065),
            (xb, lid_y + 0.06, lid_z + 0.065),
            RED,
            name="filler_lid",
        )
    )
    return parts


def _wheel(
    radius: float,
    width: float,
    segments: int,
    *,
    rim_fraction: float = 0.58,
    faces: Sequence[float] = (1.0, -1.0),
    hub_slots: int = 0,
    name: str,
) -> MeshData:
    """One wheel, centred on the origin and rolling about X.

    Emitted once and instanced four times in the scene rather than baked in
    four places: the scene already owns where the wheels are, and a wheel that
    has to follow suspension travel has to be its own node anyway.
    """
    if segments < 3:
        raise ValueError(f"'{name}': a wheel needs at least three segments, got {segments}")
    if hub_slots and segments % hub_slots:
        raise ValueError(
            f"'{name}': {hub_slots} hub slots do not divide {segments} segments evenly"
        )

    half = width / 2.0
    angles = np.linspace(0.0, 2.0 * np.pi, segments, endpoint=False)
    rim = [(float(radius * np.cos(a)), float(radius * np.sin(a))) for a in angles]

    parts: list[MeshData] = []
    for i, (y0, z0) in enumerate(rim):
        y1, z1 = rim[(i + 1) % segments]
        # Wound from +x to -x, not the other way. The mirrored order sends every
        # tread normal into the axle instead of out of it, which backface
        # culling renders as a wheel-shaped hole — and the whole-mesh normal
        # check reads 0% outward rather than something ambiguous.
        parts.append(
            polygon(
                [(half, y0, z0), (-half, y0, z0), (-half, y1, z1), (half, y1, z1)],
                DARK,
                name=f"{name}_tread_{i}",
            )
        )
        # Each face is a dark sidewall ring around a silver rim rather than one
        # silver disc. A disc reads as a flat grey blob at any distance; the
        # ring is what makes the wheel look like a wheel, and the review asked
        # for exactly that.
        wy0, wz0 = y0 * rim_fraction, z0 * rim_fraction
        wy1, wz1 = y1 * rim_fraction, z1 * rim_fraction
        # `faces` picks which sides get a face, by sign of x: a wheel in a
        # walled well (`make_parked`) never shows its inner one.
        for face_x in (half * sign for sign in faces):
            wall = [
                (face_x, y0, z0),
                (face_x, y1, z1),
                (face_x, wy1, wz1),
                (face_x, wy0, wz0),
            ]
            parts.append(polygon_facing(wall, DARK, (face_x, 0.0, 0.0), name=f"{name}_wall_{i}"))
            outward = (face_x, 0.0, 0.0)
            # A slot is a dark band across one segment of the cap, between an
            # inner boss and an outer lip — `hub_slots` of them evenly round it,
            # which is the turbine cap the die-cast wears. 0 is the plain disc.
            slotted = hub_slots > 0 and i % (segments // hub_slots) == 0
            if not slotted:
                hub = [(face_x, 0.0, 0.0), (face_x, wy0, wz0), (face_x, wy1, wz1)]
                parts.append(polygon_facing(hub, SILVER, outward, name=f"{name}_hub_{i}"))
                continue
            inner, outer = 0.38, 0.80
            boss = [(face_x, wy0 * inner, wz0 * inner), (face_x, wy1 * inner, wz1 * inner)]
            lip = [(face_x, wy0 * outer, wz0 * outer), (face_x, wy1 * outer, wz1 * outer)]
            rim_edge = [(face_x, wy0, wz0), (face_x, wy1, wz1)]
            parts.append(
                polygon_facing(
                    [(face_x, 0.0, 0.0), *boss], SILVER, outward, name=f"{name}_boss_{i}"
                )
            )
            parts.append(
                polygon_facing(
                    [boss[0], lip[0], lip[1], boss[1]], DARK, outward, name=f"{name}_slot_{i}"
                )
            )
            parts.append(
                polygon_facing(
                    [lip[0], rim_edge[0], rim_edge[1], lip[1]],
                    SILVER,
                    outward,
                    name=f"{name}_lip_{i}",
                )
            )
    return merge(parts, name=name)


# --------------------------------------------------------------------------
# The taxi
# --------------------------------------------------------------------------


def taxi_parts(chassis: Chassis, shape: Proportions) -> list[MeshData]:
    """The body's parts, named and unmarked — what `taxi_body` merges, and what
    the roster's taxis repaint by part before they do (`make_parked`, `P3-85`)."""
    front_z, rear_z = shape.front_z_m, shape.rear_z_m
    hw = shape.half_width_m
    parts: list[MeshData] = []

    # Lower body, lofted rather than boxed. The extra rings are the bevel: a
    # tucked sill at the bottom and a drawn-in shoulder at the belt, which is
    # what stops the flank reading as a slab without curving a single face.
    profile = shape.lower_profile
    lower_rings = [
        ring(y, hw, front_z + inset_z, rear_z - inset_z, ring_cut)
        for inset_z, y, ring_cut in profile
    ]
    parts.append(
        loft(
            lower_rings,
            # Red, dark, then two red: the bumper, painted on, with the body's
            # own valance below it. It used to be a box standing 6 cm proud of
            # each end, and at the size the car is actually played at that bar
            # was the widest thing on it. Bodywork keeps the bumper visible and
            # takes it out of the silhouette.
            #
            # ⚠️ The first band is RED, and it was DARK — so the bumper ran to
            # the bottom of the car and there was nothing under it. Every
            # reference photograph shows the opposite: the dark band stops, and
            # red bodywork carries on below it to the bottom edge. That valance
            # is the lowest 27% of what used to be solid black. The ring it
            # starts at is `bumper_bottom_y_m`, which the flank shares.
            # With a bar bottom set, one more ring: the valance runs up to the
            # bar, so the red under the bumper is as tall as the die-cast's.
            [RED, DARK, RED, RED]
            if shape.bumper_bar_bottom_y_m is None
            else [RED, RED, DARK, RED, RED],
            bottom=DARK,
            top=RED,
            # The two long flanks are `_flank`'s, because a loft band cannot
            # carry the wheel opening cut through it.
            skip_edges=flank_edges(len(lower_rings[0])),
            name="lower",
        )
    )

    # Greenhouse: belt to roof through a glass band and a silver cant rail, so
    # the roof colour comes down over the pillars the way the real paint does
    # rather than sitting on top like a lid.
    #
    # The three rings and their ordering guard are `greenhouse_profile`'s. They
    # used to be written out here, with the top of the glass placed at a bare
    # `* 0.8` of the roof taper — which is how the car ended up with a backlight
    # raked 18.6° that nobody had chosen and nobody could change on its own.
    parts.extend(_greenhouse(chassis, shape))

    # Roof sign, raked rather than a plain cuboid: narrower and shorter at the
    # top, which is the profile the real fitting has and what stops it reading
    # as a white brick. Blank — see `plate_half_width_m` for why no lettering survives.
    #
    # ⚠️ **The whole box is one switched lens, cap included, and the `SILVER` top
    # is not an oversight.** `LAMP_PARTS` marks by part, so the cap comes with it
    # — which is right twice over: a lit sign is a translucent box rather than a
    # panel with a lid, and the shader normalises a lens's hue before it burns
    # it, so a near-neutral cap and the cream flanks land within a shade of each
    # other lit. Unlit, the cap trades `MARKER_TRIM` for `MARKER_LAMP`, which is
    # a roughness and a reflection strength and no colour at all.
    sign_z = shape.sign_z_m
    sign_base_y = shape.roof_y_m + shape.sign_plinth_m
    if shape.sign_plinth_m > 0.0:
        parts.append(
            box(
                (-shape.sign_half_width_m + 0.03, shape.roof_y_m - 0.01, sign_z - 0.06),
                (shape.sign_half_width_m - 0.03, sign_base_y, sign_z + 0.06),
                DARK,
                # ⚠️ Not `sign_…`: `LAMP_PARTS` marks every part starting `sign`
                # as a lens, and this plinth is not one.
                name="roof_plinth",
            )
        )
    parts.append(
        loft(
            [
                ring(
                    sign_base_y,
                    shape.sign_half_width_m,
                    sign_z - shape.sign_half_length_m,
                    sign_z + shape.sign_half_length_m,
                ),
                # Raked across its width only, never its depth, so the fore and
                # aft faces stay vertical planes at constant z. Nothing is stuck
                # to them any more, but the silhouette a raked box gives from
                # the side is the whole reason the rake is here.
                ring(
                    sign_base_y + shape.sign_height_m,
                    shape.sign_half_width_m * 0.86,
                    sign_z - shape.sign_half_length_m,
                    sign_z + shape.sign_half_length_m,
                ),
            ],
            [LAMP],
            bottom=DARK,
            top=SILVER,
            name="sign",
        )
    )

    parts.extend(_front_end(shape))
    parts.extend(_rear_end(shape))
    parts.extend(_bumpers(chassis, shape))
    # Centred, so it is outside the per-side loop below — the only lamp on the
    # car that is not one of a pair.
    parts.append(_high_brake_lamp(shape))
    parts.extend(_mirrors(shape))

    # The two flanks, each with its wheel openings cut through.
    # The flank may not run past the point where the chamfer takes over, or it
    # stands proud of it as a flat fin and cancels the rounding — 0.24 m of it
    # at each lower corner, before this was clamped.
    flank_z0, flank_z1 = _flank_span_m(shape)
    for side_tag, side in (("l", -1.0), ("r", 1.0)):
        parts.extend(
            _flank(
                chassis,
                shape,
                side=side,
                ends=(flank_z0, flank_z1),
                name=f"flank_{side_tag}",
                door=door_span_m(chassis, shape) if side == KERB_SIDE else None,
            )
        )

    parts.extend(_corner_fill(shape, profile, (flank_z0, flank_z1)))
    parts.extend(_flank_detail(chassis, shape))
    parts.extend(_die_cast_flank(chassis, shape))
    parts.extend(_doorway(chassis, shape))
    _check_wiring(parts)
    return parts


def _badge(shape: Proportions, *, rear: bool) -> MeshData:
    """The 4 SEATS badge — a green half-disc standing on its flat edge.

    Geometry, where it used to be a drawing. The badge was a dome with 「TAXI /
    4 / SEATS」 lettered across it on the decal sheet; the words are gone, and
    what is left is a shape no texture is needed to say. Faceted at
    `badge_segments`, because a smooth-shaded curve on a flat-shaded car is the
    one thing that would look imported from a different game.

    A prism rather than a flat cut-out for the same reason the plate is a box:
    the bumper band it sits on slopes, and only a solid with depth can be proud
    of that panel at the top of the badge and buried at the bottom. `loft`
    builds it, extruding along Z — see `axis` there for why that is not a
    second implementation.
    """
    # On the bumper bar's face, at the car's right at the front and its left at
    # the rear — where the die-cast carries the two.
    x = -shape.badge_x_m if rear else shape.badge_x_m
    y0, radius = shape.badge_y_m, shape.badge_radius_m
    angles = np.linspace(np.pi, 0.0, shape.badge_segments + 1)
    outline = [(x + radius * float(np.cos(a)), y0 + radius * float(np.sin(a))) for a in angles]
    # Sorted, so `rings[0]` is always the end `loft` caps facing -Z. The nose
    # seats its face at the *lower* z and the tail at the higher one, and
    # passing them in call order would turn one of the two badges inside out.
    return loft(
        [[(px, py, z) for px, py in outline] for z in _bar_seat_z(shape, rear=rear)],
        [BADGE_GREEN],
        bottom=BADGE_GREEN,
        top=BADGE_GREEN,
        axis=2,
        name="badge_rear" if rear else "badge_front",
    )
