"""What `make_vehicle.py` stamps on a built part: the payload the shader reads.

The lamp wiring check, the `(circuit, marker)` stamp in `UV`, the pressed
relief in `COLOR_0.a`, and the payload as a material name for the written file.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

import numpy as np
from pipeline.gltf import MeshData, MeshGroup
from pipeline.mesh import select_triangles
from primitives import Colour

from _lib.vehicle_model import (
    CIRCUIT_BRAKE,
    CIRCUIT_HEADLAMP,
    CIRCUIT_INDICATOR_L,
    CIRCUIT_INDICATOR_R,
    CIRCUIT_NONE,
    CIRCUIT_REVERSE,
    CIRCUIT_ROOFSIGN,
    CIRCUIT_SIDELAMP,
    COLOUR_MARKERS,
    LAMP_CIRCUITS,
    LAMP_PARTS,
    MARKER_CABIN,
    MARKER_CABIN_DIM,
    MARKER_GLASS,
    MARKER_LAMP,
    MARKER_LIVERY,
    MARKER_PAINT,
    MARKER_PLATE,
    MARKER_TRIM,
    PLATE_PARTS,
    WHEEL,
    WHEEL_PARTS,
)


def _check_wiring(parts: Sequence[MeshData]) -> None:
    """Fail if `LAMP_CIRCUITS` names a part that will not carry its circuit.

    ⚠️ **The failure this catches is silent everywhere else.** A lens whose name
    no longer matches its key ships `CIRCUIT_NONE`, which is a perfectly valid
    value meaning "never lights" — the glTF is well-formed, the import is clean,
    the car renders, and the only symptom is a brake lamp that stays dark in a
    frame nobody is grading. Names are the wiring here, so a rename is a
    rewiring, and it has to be loud.

    Both directions, because there are two ways to lose a lamp and they look
    identical from the outside: a key naming no part at all, and a key naming a
    part that is not a lens. The shader reads `UV.x` only inside its
    `MARKER_LAMP` branch, so a circuit stamped on bodywork is never switched.

    Run over the parts rather than asserted in a test because the person who
    renames a part is the person running this, and `pytest` is a separate step
    that a regenerate does not require.
    """
    named = {part.name for part in parts}
    unwired = sorted(LAMP_CIRCUITS.keys() - named)
    if unwired:
        raise ValueError(
            f"LAMP_CIRCUITS names parts the body does not build: {unwired}. "
            "A lamp was renamed and is now wired to nothing."
        )
    unlit = sorted(name for name in LAMP_CIRCUITS if not name.startswith(LAMP_PARTS))
    if unlit:
        raise ValueError(
            f"LAMP_CIRCUITS wires parts that are not lenses: {unlit}. "
            f"The shader only switches {MARKER_LAMP} surfaces, so these would ship dark."
        )


def _marked(part: MeshData) -> MeshData:
    """Stamp a part's vertices with the shader payload its shading needs.

    `UV.y` carries the surface marker and `UV.x` the switched circuit — which of
    the car's lamps, if any, turns this surface on. A tile spends `UV.x` on
    height above base; nothing on a 4 m car needs that.

    Two rules for the marker, and which one applies is decided by whether the
    swatch is ambiguous. `GLASS` and `SILVER` name exactly one material each, so
    a colour lookup is exact and splits the greenhouse's lofted band correctly.
    Every other lens shares its colour with something matte, so `LAMP_PARTS`
    marks by name and overrides.

    The name rule is not tidiness. **The tail cluster's bottom lens is `RED` on
    `RED` bodywork**, which is exactly why `ART_DESIGN.md` records the cluster
    reading as "amber-over-white with a bump where the red should be" — no
    colour rule can see it. Marking it by name lets the shader separate it by
    *shading*, which leaves the authored colours alone: the bezel behind the
    cluster was removed on request with the trade understood, and making the
    lens cream is the earlier bug and a white tail lamp besides.

    ⚠️ **The circuit is looked up on the whole name, where the marker matches a
    prefix, and the difference is load-bearing.** `taillamp_` is one prefix and
    three circuits — indicator, reverse, brake — stacked on one lamp.
    """
    if part.colours is None:
        raise ValueError(f"part '{part.name}': cannot mark a part with no vertex colours")

    markers = np.full(len(part.colours), MARKER_PAINT, dtype=np.float32)
    rgb = part.colours[:, :3]
    for colour, marker in COLOUR_MARKERS.items():
        markers[np.all(rgb == np.array(colour, dtype=np.uint8), axis=1)] = marker
    if part.name.startswith(LAMP_PARTS):
        markers[:] = MARKER_LAMP
    if part.name in PLATE_PARTS:
        markers[:] = MARKER_PLATE

    uvs = np.zeros((len(part.colours), 2), dtype=np.float32)
    uvs[:, 0] = LAMP_CIRCUITS.get(part.name, CIRCUIT_NONE)
    if part.name.startswith(WHEEL_PARTS):
        uvs[:, 0] = WHEEL
    uvs[:, 1] = markers
    return replace(part, uvs=uvs)


# The pressed-panel relief (`vehicle_body.gdshader`'s `relief` group): a pitch
# per face, in `COLOR_0.a` as `255 - code`, so 255 — the byte every vertex has
# always carried, and any DCC export's — is a flat panel. Codes 1 to
# `RELIEF_COURSES` are a joint at every multiple of `code * RELIEF_UNIT_M`
# metres ALONG the body (z); the codes above it are a crease at every multiple
# UP it (y). ⚠️ A code, not opacity, as a tile's is (`Q195`) — and the engine
# never reads it from there: the import door moves it into `UV.y`'s fraction,
# because the web renderer hands a `MultiMesh` with custom data and no colours
# a vertex alpha of 0.
RELIEF_UNIT_M = 0.025
RELIEF_COURSES = 127
# How square to the axis a face must lie to carry a relief along it.
_RELIEF_ACROSS = 0.5


def embossed(
    part: MeshData,
    *,
    joints_m: float | None = None,
    crease_y_m: float | None = None,
    colours: Sequence[Colour] | None = None,
) -> MeshData:
    """`part` with a relief stamped on its panels: joints along the body on
    every face that runs along it (a flank, a roof), or a crease up each flank.

    Only vertices wearing one of `colours`, where given: a loft's glass band
    and a dark fixture stay flat. The body is flat-shaded, so a face's vertices
    are its own and its normal says which way it lies.
    """
    if (joints_m is None) == (crease_y_m is None):
        raise ValueError(f"'{part.name}': a relief is joints or a crease, one of them")
    if part.colours is None:
        raise ValueError(f"part '{part.name}': a relief is stamped in the vertex colours")
    normals = np.abs(part.normals)
    if joints_m is not None:
        pitch, base = joints_m, 0
        hit = normals[:, 2] < _RELIEF_ACROSS
    else:
        assert crease_y_m is not None
        pitch, base = crease_y_m, RELIEF_COURSES
        hit = (normals[:, 1] < _RELIEF_ACROSS) & (normals[:, 0] > _RELIEF_ACROSS)
    code = round(pitch / RELIEF_UNIT_M)
    if not 1 <= code <= RELIEF_COURSES:
        raise ValueError(
            f"'{part.name}': a relief's pitch is {RELIEF_UNIT_M} to "
            f"{RELIEF_COURSES * RELIEF_UNIT_M} m, not {pitch}"
        )
    if colours is not None:
        wearing = np.zeros(len(part.colours), dtype=bool)
        for colour in colours:
            wearing |= np.all(part.colours[:, :3] == np.array(colour, dtype=np.uint8), axis=1)
        hit &= wearing
    if not hit.any():
        raise ValueError(f"'{part.name}': the relief lands on no face")
    stamped = part.colours.copy()
    stamped[hit, 3] = 255 - (base + code)
    return replace(part, colours=stamped)


# The payload as a MATERIAL NAME — the vehicle door (`P5-23`, `Q124`). The
# written `.glb` carries one primitive per entry here and no UVs at all;
# `game/tools/generated_scene_import.gd` stamps `(circuit, marker)` back into
# `UV` from the name and merges the primitives into the one `vehicle_body`
# surface the shader reads. An artist names material slots in Blender from
# this same table, so the shipped taxi and a hand-made car go through one rule.
# ⚠️ Mirrors `VEHICLE` in that script, and `test_make_vehicle.py` binds the two.
MATERIAL_OF_PAYLOAD: dict[tuple[float, float], str] = {
    (CIRCUIT_NONE, MARKER_PAINT): "vehicle_paint",
    (CIRCUIT_NONE, MARKER_GLASS): "vehicle_glass",
    (CIRCUIT_NONE, MARKER_TRIM): "vehicle_trim",
    (CIRCUIT_NONE, MARKER_LAMP): "vehicle_lamp",
    (CIRCUIT_NONE, MARKER_LIVERY): "vehicle_livery",
    (CIRCUIT_NONE, MARKER_CABIN): "vehicle_cabin",
    (CIRCUIT_NONE, MARKER_CABIN_DIM): "vehicle_cabin_dim",
    (CIRCUIT_NONE, MARKER_PLATE): "vehicle_plate",
    (CIRCUIT_BRAKE, MARKER_LAMP): "vehicle_lamp_brake",
    (CIRCUIT_REVERSE, MARKER_LAMP): "vehicle_lamp_reverse",
    (CIRCUIT_INDICATOR_L, MARKER_LAMP): "vehicle_lamp_indicator_left",
    (CIRCUIT_INDICATOR_R, MARKER_LAMP): "vehicle_lamp_indicator_right",
    (CIRCUIT_SIDELAMP, MARKER_LAMP): "vehicle_lamp_sidelamp",
    (CIRCUIT_HEADLAMP, MARKER_LAMP): "vehicle_lamp_headlamp",
    (CIRCUIT_ROOFSIGN, MARKER_LAMP): "vehicle_lamp_roofsign",
    (WHEEL, MARKER_PAINT): "vehicle_wheel",
    (WHEEL, MARKER_TRIM): "vehicle_wheel_trim",
}


def material_parts(body: MeshData) -> MeshGroup:
    """Split a stamped body into one primitive per material name.

    The payload leaves the vertices and becomes the primitive's material, which
    is the form a DCC export takes and the form the import hook reads. Exact by
    construction on this body: it is flat-shaded, so no vertex is shared between
    faces and every triangle's three vertices carry one payload — a triangle
    that does not is refused rather than assigned.
    """
    if body.uvs is None:
        raise ValueError(f"'{body.name}' carries no payload to split by")
    payloads = body.uvs[body.triangles]
    mixed = np.any(payloads != payloads[:, :1, :], axis=(1, 2))
    if np.any(mixed):
        raise ValueError(
            f"'{body.name}': {int(mixed.sum())} triangle(s) carry more than one payload"
        )
    # One pass for the distinct payloads and each triangle's label; the parts
    # are then written in order of first appearance, so the file's primitive
    # order follows the build order rather than the sort.
    keys, first, labels = np.unique(
        payloads[:, 0, :], axis=0, return_index=True, return_inverse=True
    )
    parts: list[MeshData] = []
    for index in np.argsort(first):
        key = (float(keys[index, 0]), float(keys[index, 1]))
        material = MATERIAL_OF_PAYLOAD.get(key)
        if material is None:
            raise ValueError(f"'{body.name}': payload {key} has no material name")
        part = select_triangles(body, labels.reshape(-1) == index)
        assert part is not None  # every distinct key has at least one triangle
        parts.append(replace(part, uvs=None, material=material))
    return MeshGroup(body.name, tuple(parts))
