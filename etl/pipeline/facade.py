"""A building's face: its material, its colour bands and its texture coordinates.

`buildings.py` cuts the tiles and writes them, and calls these for what each
wall is painted. Everything here is decided per building from its id, its
measured hue and its height, so a rebuild paints the same city.
"""

from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass, replace
from hashlib import blake2b
from pathlib import Path
from typing import NamedTuple
from zlib import crc32

import numpy as np

from pipeline import gdb
from pipeline.colour import chroma_and_hue, with_hue, with_lightness
from pipeline.config import (
    BuildingStyle,
    Config,
    FacadeMaterial,
    Material,
    PodiumBlocks,
)
from pipeline.documents import read_document
from pipeline.fetch import artefact_path, cached_tiles, source_dir
from pipeline.fingerprints import warn_if_moved
from pipeline.gltf import (
    Bounds,
    MeshData,
)

log = logging.getLogger(__name__)

# A building's measured `(a*, b*)` — hue without lightness. See `colour.py`.
Hue = tuple[float, float]


@dataclass(frozen=True)
class Banding:
    """One building's colour bands up its walls, bottom first (`Q197`).

    `cuts_mpd` are absolute heights, where the survey cut the photographs; one
    more hue than cuts, the last always the tower's. A `None` hue is the
    building's own — the tower's — so a band the survey could not measure is
    drawn as the building always was.
    """

    cuts_mpd: tuple[float, ...]
    hues: tuple[Hue | None, ...]
    # `L*` each band stands off the building's own, bottom first; empty is none
    # (`Q240`: the street band's measured step, the rest 0).
    lifts: tuple[float, ...] = ()


class BandTables(NamedTuple):
    """Every banded object's cuts and colours, indexed by its ordinal (`Q197`).

    Dense over the region's object table, so a tier looks a triangle's bands up
    by the ordinal in `TEXCOORD_1.y` with one index rather than a loop over
    objects. `cuts` pads with `inf`, which no vertex reaches: an object with
    fewer cuts has nothing straddling or above the missing ones.
    """

    banded: np.ndarray  # (objects,) bool
    cuts: np.ndarray  # (objects, cuts) float64, in the object's `TEXCOORD_0.y` metres
    rgba: np.ndarray  # (objects, cuts + 1, 4) uint8, bottom band first


def band_tables(bands: dict[int, tuple[np.ndarray, np.ndarray]], objects: int) -> BandTables:
    """`BandTables` from each banded ordinal's cuts and RGBA rows."""
    width = max((len(cuts) for cuts, _ in bands.values()), default=0)
    tables = BandTables(
        banded=np.zeros(objects, dtype=bool),
        cuts=np.full((objects, width), np.inf),
        rgba=np.zeros((objects, width + 1, 4), dtype=np.uint8),
    )
    for ordinal, (cuts, rgba) in bands.items():
        tables.banded[ordinal] = True
        tables.cuts[ordinal, : len(cuts)] = cuts
        tables.rgba[ordinal, : len(rgba)] = rgba
    return tables


# Where the photo survey lands under the sources tree. A stage name for the same
# reason `SOURCE_ID` is, which keeps the city id out of the city's own config —
# `source_dir` puts it there, and it is the only thing that should.
HUE_SOURCE_ID = "facade_colour"

# How many characters of a source id are the variant suffix. `docs/DATA_SOURCES.md`
# establishes the remaining **stem** as the cross-dataset key: the survey reads
# the individualised set's `…A0` models and this pipeline reads the non-textured
# `…C0` ones, and the stem is what joins them.
_VARIANT_SUFFIX = 2

# The podium line on `COLOR_0.a` (`Q195`): metres above the object's own base
# (the `TEXCOORD_0.y` frame) in `PODIUM_STEP_M` steps, codes 1-254, so 0.5 m to
# 127 m. A codec constant, so contract and never tuning; the shader holds the
# same step. `PODIUM_NO_LINE` is 255, the opaque byte every vertex carried
# before, so a building without a line ships exactly what it did. The shader
# also reads code 0 as "no line": a renderer that drops vertex alpha (the
# web build lost it on the signal heads, `Q173`) then draws no cornice rather
# than one at the base.
PODIUM_STEP_M = 0.5
PODIUM_NO_LINE = 255


def _seed(mesh: MeshData) -> float:
    """A stable number in [0, 1) for one source mesh.

    `crc32` of the name — the LandsD object id — rather than `hash`, which is
    salted per process and would repaint the city on every run.

    Shared by the colour jitter and `P3-7`'s window phase so the two agree: a
    building whose brightness came out at the top of its band has its window rows
    in the same place every rebuild, and neither can drift from the other.

    ⚠️ **`_material_seed` is deliberately *not* this stream** — it is the one
    consumer that must disagree with it. See that function.
    """
    return crc32(mesh.name.encode("utf-8")) / 0x1_0000_0000


def _material_seed(mesh: MeshData) -> float:
    """A stable number in [0, 1) for one mesh, independent of `_seed`.

    ⚠️ **Not a salted `crc32`, and the obvious way to write that is a trap.**
    CRC32 is affine over GF(2), so a *prefix*-salted CRC is close to a linear
    image of the original: measured over the region's real 2,214 object ids,
    `crc32(b"material:" + name)` correlates with `_seed` at **Pearson +0.507**.
    A suffix salt happens to escape it (+0.016), but only by accident of where
    the polynomial division lands — it is not a property worth relying on.

    `blake2b`'s `person` parameter is the purpose-built answer: domain separation
    inside the compression function rather than bolted onto the message. Measured
    the same way it comes out at +0.049.

    It has to be independent of two things at once. `_seed` drives the colour
    jitter, whose +/-3.4 `L*` is over half the ramp's whole 6.0 `L*` span, so a
    correlated draw would systematically hand the paler materials to the
    buildings already jittering bright and turn a per-building choice into a
    lightness gradient. And `_phase` is literally `_seed`'s top 8 bits, so the
    same correlation would tie a building's cladding to where its window rows
    sit.
    """
    digest = blake2b(mesh.name.encode("utf-8"), digest_size=4, person=b"material")
    return int.from_bytes(digest.digest(), "big") / 0x1_0000_0000


def stem(name: str) -> str:
    """A source id without its variant suffix — see `_VARIANT_SUFFIX`.

    It was re-verified on sheet `11-SW-10C`: 151 buildings, 151 stems, and every
    one matched between the non-textured set this pipeline reads and the
    individualised set the survey read, with no orphan on either side.
    """
    return name[:-_VARIANT_SUFFIX]


def podium_blocks(
    city: Config, region_id: str, *, sources_root: Path | None = None
) -> list[tuple[str, gdb.Layer]]:
    """The region's surveyed building blocks, one layer per fetched sheet (`Q47`).

    `podiums.build_podiums` consumes these — the tower↔block join, the second
    half of `Q47`'s route. What lands here is the verified read: the counts
    recorded in `DATA_SOURCES.md` are reproduced from exactly these layers by
    the acceptance test.

    ⚠️ **Missing is loud**, unlike the hue survey below: that is an optional
    derived cache a fresh clone builds without, where this is fetched payload
    a configured city has promised — `cached_tiles` refusing is the same
    config-drives-the-fetcher contract the other stages rely on.

    Per-sheet rather than concatenated, twice over: the geodatabase numbers its
    `OBJECTID`s per sheet, so a merged list would invent an identity the source
    does not have; and a block crossing a sheet cut is present in both sheets —
    the read reproduces the probe's method, and dedupe belongs to the join.
    """
    spec = city.podiums
    if spec is None:
        return []
    region = city.region(region_id)
    bounds = city.projected_bounds(region_id)
    layers: list[tuple[str, gdb.Layer]] = []
    for sheet in cached_tiles(city, region, city.tiled_sources[spec.source], root=sources_root):
        layer = gdb.read_layer(
            artefact_path(sheet, root=sources_root),
            spec.blocks.layer,
            columns=spec.blocks.columns,
            bbox=bounds.bbox,
            zip_member=spec.member.format(tile=sheet.tile_id),
            expect_crs=city.projected_crs,
        )
        layers.append((sheet.tile_id, layer))
    return layers


def facade_hue(style: BuildingStyle, *, root: Path | None = None) -> dict[str, Hue]:
    """Per-building `(a*, b*)` from the photo survey, or empty if there is none.

    Keyed by `stem`, which is what joins the survey's models to this
    pipeline's.

    ⚠️ **Missing is normal, not an error.** The survey is a 4.9 GB read that
    `etl/sources/` caches and `.gitignore` excludes, so a fresh clone has none
    and must still build the same city it built before. Absent, every building
    falls back to its height band, which is what `colour_for` already did.
    Malformed is a different matter and is refused loudly — a partial write of a
    cache this expensive is likelier than a corrupt one, and silently colouring
    the city from half a survey is the outcome worth preventing.

    Rows whose sample is mostly canopy are dropped, and the reason is on the axis
    this function returns rather than the one it discards. At `vegetation_max:
    0.5` that is 36 of Wan Chai's 2,213, and they sit **4.45 `a*` to the green
    side** of the rest — because what they measured is a tree. `strength: 2.0`
    then doubles it, so an unfiltered canopy row reaches the facade about 9 `a*`
    green.
    """
    if style.facade_hue_source is None:
        return {}
    path = source_dir(HUE_SOURCE_ID, root=root) / style.facade_hue_source
    try:
        text = path.read_bytes()
    except FileNotFoundError:
        log.info("no facade hue survey at %s — colouring from height bands", path)
        return {}
    warn_if_moved(path, text, root=root)
    limit = style.facade_hue_vegetation_max
    try:
        table = json.loads(text)
        # `limit is None` short-circuits before `row["vegetation"]`, which is what
        # keeps the column optional for a survey that never recorded one.
        hues = {
            stem: (float(row["lab"][1]), float(row["lab"][2]))
            for stem, row in table.items()
            if limit is None or float(row["vegetation"]) <= limit
        }
    except KeyError as exc:
        if exc.args[0] == "vegetation":
            # Distinguished from a corrupt cache because the fix is the opposite
            # one: this survey is intact and simply predates the column, so the
            # reader should re-run it or drop the threshold, not hunt for a
            # partial write.
            raise ValueError(
                f"{path}: facade_hue.vegetation_max is set, but this survey has no "
                "`vegetation` column — re-run the survey, or unset the threshold"
            ) from exc
        raise ValueError(f"{path}: facade hue survey is malformed ({exc})") from exc
    except (AttributeError, TypeError, ValueError, IndexError) as exc:
        raise ValueError(f"{path}: facade hue survey is malformed ({exc})") from exc
    if limit is None:
        log.info("facade hue: %d buildings from %s", len(hues), path.name)
    else:
        log.info(
            "facade hue: %d buildings from %s, %d dropped over %.0f%% vegetation",
            len(hues),
            path.name,
            len(table) - len(hues),
            limit * 100.0,
        )
    return hues


def material_for(
    style: BuildingStyle,
    class_id: str,
    mesh: MeshData,
    height_m: float,
    measured: Hue | None,
) -> Material:
    """What one building is built of (`Q34`).

    A class override wins outright; otherwise a **surveyed** building draws from
    the distribution its measured hue selects, and an **unsurveyed** one takes the
    height ramp. The fallback is the ramp and not the surveyed population's
    marginal distribution — `facade_hue` is optional by contract, so a clone
    without the survey has to build the same city, and a marginal draw would
    build a different one.

    ⚠️ **This conditions lightness on hue, and nothing more.** It is tempting to
    say it stops a building's material contradicting its colour, but `with_hue`
    replaces `a*` and `b*` a line later in `colour_for` — the drawn material's own
    chroma never reaches the screen. What survives is its `L*`, so what the rule
    actually buys is that a building rendering cream gets an albedo plausible for
    cream (tile, 60-75%) rather than one plausible for concrete (20-30%). That is
    a real and narrow gain and it should not be described as a wider one.

    ⚠️ **Still no spatial coherence.** Neighbours draw independently, and hue does
    not supply it either: only 0.5% of hue variance lies between the survey's
    sheets. Real blocks share cladding and this city's will not.
    """
    # A guard rather than an early return of `class_materials[class_id]`, so
    # `BuildingStyle.material_for` below stays the only place that knows what a
    # class override *is*. Reading that rule in two files is what putting the
    # materials in one table was for.
    if measured is not None and class_id not in style.class_materials:
        draw = style.material_assignment.draw_for(*chroma_and_hue(measured))
        if draw is not None:
            return draw.pick(_material_seed(mesh))
    return style.material_for(class_id, height_m)


def podium_code(line_m: float | None) -> int:
    """The `COLOR_0.a` byte for a podium line `line_m` metres above the object's
    own base (`Q195`). A line the codec cannot hold — at or below the base, or
    past 127 m — ships as no line rather than clamped onto a wrong height."""
    if line_m is None:
        return PODIUM_NO_LINE
    code = round(line_m / PODIUM_STEP_M)
    return code if 1 <= code < PODIUM_NO_LINE else PODIUM_NO_LINE


def band_hue(hue: Hue, band: Hue, tower: Hue, band_noise: float, tower_noise: float) -> Hue:
    """A band's hue: the building's, moved toward what the band measured (`Q197`).

    By `gap² / (gap² + noise)`, `gap` the band's `Δab` from the tower band and
    `noise` the two bands' variance from their walls' disagreement — a shrinkage
    toward the tower. A difference several times what the walls disagree by
    ships nearly whole; one the walls cannot resolve ships as the tower. The
    user picked this over the raw band colour from frames: raw put a median 22
    `Δab` on screen between a street band and its tower, mostly signs and shade.

    Moves from the building's hue, not the tower band's, so the tower keeps the
    exact colour it shipped with before bands existed.
    """
    gap_a, gap_b = band[0] - tower[0], band[1] - tower[1]
    gap2 = gap_a * gap_a + gap_b * gap_b
    if gap2 == 0.0:
        return hue
    weight = gap2 / (gap2 + band_noise + tower_noise)
    return (hue[0] + weight * gap_a, hue[1] + weight * gap_b)


def band_lift(step: float, band_noise: float, tower_noise: float) -> float:
    """A street band's `L*` step from its tower, as much of it as ships (`Q240`).

    `band_hue`'s shrinkage on the lightness axis: `step² / (step² + noise)`,
    the noise the two bands' own variance from their walls' disagreement in
    `L*` (the survey's `noise_l`). A step the walls cannot resolve ships as
    nothing, and the foot stays the building's own lightness.
    """
    gap2 = step * step
    return step * gap2 / (gap2 + band_noise + tower_noise) if gap2 else 0.0


def facade_bands(
    style: BuildingStyle, hue: dict[str, Hue], *, root: Path | None = None
) -> dict[str, Banding]:
    """Per stem, the survey's street band and podium as hues (`Q197`).

    Only for a stem `facade_hue` kept — the vegetation guard drops a building's
    bands with its hue — and only where the tower band measured, since every
    other band is weighed against it. Missing survey is `{}`, as for the hue; a
    survey without the `bands` column while `facade_hue.bands` is on is refused,
    for the vegetation column's reason: it would colour nothing while looking
    configured.
    """
    if not style.facade_hue_bands or style.facade_hue_source is None or not hue:
        return {}
    path = source_dir(HUE_SOURCE_ID, root=root) / style.facade_hue_source
    try:
        table = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    if table and not any("bands" in row for row in table.values()):
        raise ValueError(
            f"{path}: facade_hue.bands is on, but this survey has no `bands` column — "
            "re-run tools/facade_survey.py, or turn bands off"
        )
    if style.facade_hue_band_lightness > 0.0 and not any(
        "noise_l" in (row.get("bands") or {}) for row in table.values()
    ):
        raise ValueError(
            f"{path}: facade_hue.band_lightness is set, but this survey's bands have no "
            "`noise_l` — re-run tools/facade_survey.py, or set band_lightness to 0"
        )
    bands: dict[str, Banding] = {}
    try:
        for key, row in table.items():
            measured = row.get("bands")
            if measured is None or key not in hue:
                continue
            cuts = tuple(float(cut) for cut in measured["cuts_mpd"])
            labs, noises = measured["lab"], [float(noise) for noise in measured["noise"]]
            if len(labs) != len(cuts) + 1 or len(noises) != len(labs):
                raise ValueError(f"{key}: {len(cuts)} cuts against {len(labs)} bands")
            tower = labs[-1]
            if tower is None:
                continue
            hues: list[Hue | None] = [
                None
                if lab is None
                else band_hue(
                    hue[key],
                    (float(lab[1]), float(lab[2])),
                    (float(tower[1]), float(tower[2])),
                    noise,
                    noises[-1],
                )
                for lab, noise in zip(labs[:-1], noises[:-1], strict=True)
            ]
            lifts: tuple[float, ...] = ()
            if style.facade_hue_band_lightness > 0.0 and labs[0] is not None:
                if "noise_l" not in measured:
                    raise ValueError(
                        f"{path}: {key}'s bands have no `noise_l` — re-run "
                        "tools/facade_survey.py, or set facade_hue.band_lightness to 0"
                    )
                noises_l = [float(noise) for noise in measured["noise_l"]]
                if len(noises_l) != len(labs):
                    raise ValueError(f"{key}: {len(noises_l)} lightness noises, {len(labs)} bands")
                step = float(labs[0][0]) - float(tower[0])
                street = style.facade_hue_band_lightness * band_lift(
                    step, noises_l[0], noises_l[-1]
                )
                lifts = (street, *(0.0 for _ in labs[1:]))
            if any(band is not None for band in hues) or any(lifts):
                bands[key] = Banding(cuts_mpd=cuts, hues=(*hues, None), lifts=lifts)
    except (AttributeError, KeyError, TypeError, IndexError, ValueError) as exc:
        raise ValueError(f"{path}: facade hue survey bands are malformed ({exc})") from exc
    log.info("facade bands: %d buildings from %s", len(bands), path.name)
    return bands


def podium_lines(out_dir: Path, region_id: str, spec: PodiumBlocks | None) -> dict[str, float]:
    """Per stem, the podium line in mPD, where a tower stands over it (`Q195`).

    The line is the iB1000 `P` block's roof that `podiums.py` joined — data
    only, `Q47`'s precedence with no survey and no hash beneath it: a building
    with no row keeps no line. A row whose building rises less than
    `min_tower_above_m` over its line is the block covering the whole building,
    and ships nothing.
    """
    if spec is None:
        return {}
    # Imported here: `podiums` reads sheets through this module.
    from pipeline.podiums import PODIUMS_NAME, PODIUMS_SCHEMA

    document = read_document(
        out_dir / PODIUMS_NAME, PODIUMS_SCHEMA, f"python -m pipeline.podiums --region {region_id}"
    )
    lines = {}
    for key, row in document["buildings"].items():
        line = row["base_mpd"] + row["boundary_m"]
        if row["top_mpd"] - line >= spec.min_tower_above_m:
            lines[key] = line
    return lines


def colour_for(
    style: BuildingStyle,
    class_id: str,
    mesh: MeshData,
    *,
    bounds: Bounds | None = None,
    hue: dict[str, Hue] | None = None,
    podium: int = PODIUM_NO_LINE,
) -> np.ndarray:
    """One RGBA row per vertex: the class or height-band colour, jittered, and
    in alpha the podium line's byte (`podium_code`).

    How much jitter is the class's to say, not the city's alone. Seeding per
    source mesh only means "per object" where the source ships one mesh per
    object, which is true of buildings and false of the ground.

    Where the survey has a colour for this building, its **hue** replaces the
    band's and its **lightness does not** — the material keeps that, and so does
    the jitter below. The survey's `L*` is repeatable but confounded: log pixel
    count alone explains 26% of it, so it is not albedo. ⚠️ Not because a
    building's walls disagree by compass direction — that is 1.4% of the
    variance, and `colour.py`'s header has the rest of the arithmetic.
    """
    measured = None if hue is None else hue.get(stem(mesh.name))
    # A read-only broadcast view, not 4 bytes repeated a million times. `merge`
    # and `select_triangles` materialise it where it is actually needed.
    return np.broadcast_to(
        _rgba(style, class_id, mesh, bounds, measured, [measured], podium)[0],
        (len(mesh.positions), 4),
    )


def band_colours(
    style: BuildingStyle,
    class_id: str,
    mesh: MeshData,
    banding: Banding,
    *,
    bounds: Bounds,
    hue: Hue,
    podium: int,
) -> np.ndarray:
    """One RGBA row per band of `banding`, bottom first (`Q197`).

    `colour_for`'s colour with each band's hue in place of the building's: the
    material — chosen by the building's hue, as before — its lightness, the
    jitter and the podium byte are the building's, so only `(a*, b*)` moves up
    the wall.
    """
    tints = [hue if band is None else band for band in banding.hues]
    return _rgba(style, class_id, mesh, bounds, hue, tints, podium, banding.lifts)


def _rgba(
    style: BuildingStyle,
    class_id: str,
    mesh: MeshData,
    bounds: Bounds | None,
    measured: Hue | None,
    tints: list[Hue | None],
    podium: int,
    lifts: tuple[float, ...] = (),
) -> np.ndarray:
    """One RGBA row per tint: the material `measured` picks, carrying each tint."""
    low, high = bounds if bounds is not None else mesh.aabb()
    material = material_for(style, class_id, mesh, high[1] - low[1], measured).colour
    jitter = style.jitter_for(class_id)
    factor = 1.0 + jitter * (2.0 * _seed(mesh) - 1.0) if jitter > 0.0 else None
    rows = []
    for index, tint in enumerate(tints):
        red, green, blue = material
        if tint is not None:
            red, green, blue = with_hue((red, green, blue), tint, style.facade_hue_strength)
        if index < len(lifts) and lifts[index]:
            red, green, blue = with_lightness((red, green, blue), lifts[index])
        if factor is not None:
            red, green, blue = (
                min(255, max(0, round(channel * factor))) for channel in (red, green, blue)
            )
        rows.append((red, green, blue, podium))
    return np.array(rows, dtype=np.uint8)


def facade_uv(
    style: BuildingStyle, class_id: str, mesh: MeshData, bounds: Bounds | None = None
) -> np.ndarray:
    """One `TEXCOORD_0` row per vertex: a planar façade UV in metres (`P5-11`).

    `u` is metres **along** the wall and `v` metres **up** from this mesh's own
    base — an ordinary planar unwrap an artist could put a texture on, and the
    two numbers the window-band shader (`P3-7`) reads. `v` is the payload the
    shader cannot derive: a vertex knows its world Y, not where its building
    starts, and Wan Chai's ground moves 40 m across the region, so world Y is
    not even a proxy. **Metres rather than the 0-1 `ART_DESIGN.md` first
    specified**: normalised, a 3-storey shophouse and a 40-storey tower each get
    the same number of window rows, and the floor *count* is the density
    signature the whole effect exists to carry.

    ⚠️ **`u` is a placeholder here and is stamped by `along_m` on the finished
    tier**, in `_write_tile`, because it is a function of the vertex the tile
    *ships*: `collapse` moves positions to cluster means and takes UVs from one
    representative, so an along-coordinate computed now would describe a vertex
    that no longer exists. Until `P5-11` the shader derived it from world
    position for exactly that reason; shipping it instead is what makes
    `TEXCOORD_0` a real UV, and computing it after the collapse is what keeps
    the frame the same.

    ⚠️ **Computed on the whole source mesh, before `assign` splits it**, for the
    same reason the colour is: a viaduct partitioned across four tiles must keep
    one base, or the four pieces disagree about where the ground was.

    ⚠️ **"Its own base" means the source mesh's, which is an object only where
    the source ships one mesh per object.** True of buildings, false of the
    ground, whose sheet-sized meshes each measure from their own lowest corner —
    so `v` on ground is not comparable across a sheet boundary. Harmless while
    `GROUND` is reserved and unread, and the same caveat `jitter_for` already
    records for colour. A ground treatment that wants a height must say which
    height, and that is a schema question rather than a shader one.
    """
    low, _ = bounds if bounds is not None else mesh.aabb()
    uvs = np.zeros((len(mesh.positions), 2), dtype=np.float32)
    uvs[:, 1] = mesh.positions[:, 1] - low[1]
    return uvs


# `TEXCOORD_1.x`'s integer part is `surface_class + MATERIAL_BASE * material`
# (`Q371`): the three low bits stay the `SurfaceClass` every reader compared
# against, and a listed façade's material rides above them. An unlisted vertex
# ships the integer it always shipped.
MATERIAL_BASE = 8


def material_code(row: FacadeMaterial | None) -> int:
    """A listed mesh's material field (class, then `whole`), 0 off the list.

    At most 7, so with the surface class below it the integer part of
    `TEXCOORD_1.x` stays under 64 and the 8-bit phase is exact beside it.
    """
    return 0 if row is None else row.code


def surface_classes(uv2: np.ndarray) -> np.ndarray:
    """Each vertex's `SurfaceClass` as an int, read back off `TEXCOORD_1`.

    Read it through here: a bare `floor` also holds a listed façade's material
    (`Q371`) and would read such a wall as no class at all.
    """
    return np.floor(uv2[:, 0]).astype(int) % MATERIAL_BASE


def identity_uv2(
    style: BuildingStyle, class_id: str, mesh: MeshData, ordinal: int, material: int = 0
) -> np.ndarray:
    """One `TEXCOORD_1` row per vertex: the surface marker, the phase, and which
    object the vertex belongs to (`P5-11`).

    - **`x` is `surface_class + seed`.** The integer part says what this vertex
      belongs to, because a tile is one merged primitive and nothing else
      distinguishes a façade from a viaduct. The fraction is a per-object phase,
      so neighbouring towers do not line their window rows up.
      A listed façade's `material` (`material_code`, `Q371`) rides above the
      class in the same integer; `surface_classes` reads the class back.
    - **`y` is the object's ordinal**, region-wide here and remapped by
      `_write_tile` to a row of the tier's `extras` table. Constant per mesh, so
      it survives `collapse` taking one representative per cluster — the rule
      `collapse` states for any UV2 payload. Integers to 2**24 are exact in
      float32; a region has thousands of objects, not millions.

    The channel `Q102` emptied: its packed survey state had one producer, the
    vision reader, withdrawn on cost, so it could carry only its own refusal
    sentinel and was removed rather than shipped all-zero. This payload has no
    sentinel — every row names a real object — which is what makes shipping
    the channel honest again.
    """
    uv2 = np.empty((len(mesh.positions), 2), dtype=np.float32)
    uv2[:, 0] = float(style.surface_class(class_id) + MATERIAL_BASE * material) + _phase(mesh)
    uv2[:, 1] = float(ordinal)
    return uv2


def along_m(positions: np.ndarray, normals: np.ndarray) -> np.ndarray:
    """Metres along a wall, from a consistent origin: the shader's own rule.

    Projects the vertex onto a world axis *chosen* by its normal — a wall facing
    X runs along Z and vice versa, blended over the 45° band — which is
    continuous as a curved façade turns, where a per-face tangent gave every
    triangle of a round podium its own grid origin (`city_facade_clean.gdshader`
    records the chevrons that made). ⚠️ **This is the shader's vertex-stage
    arithmetic transcribed, in float32, and it must stay so**: the shader read
    it off world position until `P5-11` and reads `TEXCOORD_0.x` since, and the
    proof the change is inert is a frame that does not move.
    """
    n = normals.astype(np.float32)
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), np.float32(1e-12))
    faces_x = np.abs(n[:, 0])
    faces_z = np.abs(n[:, 2])
    pick = faces_x / np.maximum(faces_x + faces_z, np.float32(1e-4))
    # GLSL smoothstep(0.35, 0.65, pick), then mix(x, z, t) = x * (1 - t) + z * t.
    t = np.clip((pick - np.float32(0.35)) / np.float32(0.3), np.float32(0.0), np.float32(1.0))
    t = t * t * (np.float32(3.0) - np.float32(2.0) * t)
    world = positions.astype(np.float32)
    return (world[:, 0] * (np.float32(1.0) - t) + world[:, 2] * t).astype(np.float32)


def stamp_along(mesh: MeshData) -> MeshData:
    """The mesh with `TEXCOORD_0.x` recomputed from the vertices it has now.

    Called on a *finished* mesh — after `collapse`, and again after a carve —
    because the along-coordinate is a function of the vertex that ships (see
    `facade_uv`). A copy rather than a write in place: `replace` shares arrays
    between meshes, and a column written through one is written in all.
    """
    if mesh.uvs is None:
        return mesh
    uvs = mesh.uvs.copy()
    uvs[:, 0] = along_m(mesh.positions, mesh.normals)
    return replace(mesh, uvs=uvs)


# Distinct window phases. A power of two so `_phase` lands on values float32
# holds exactly, and 256 because the eye cannot count more offsets than that
# across a street.
_PHASES = 256


def _phase(mesh: MeshData) -> float:
    """The seed as a fraction that survives being added to a surface marker.

    ⚠️ **Not `_seed` directly, and the difference is a real defect rather than
    tidiness.** `_seed` reaches 1 - 2^-32, and float32 has 24 bits of mantissa:
    near 2.0 its spacing is ~2.4e-7, so `STRUCTURE + 0.9999999998` rounds *up to
    exactly 3.0*. The shader would read a marker of 3, which is nothing, and a
    phase of 0. It would have been rare, silent, and confined to whichever
    viaduct happened to draw a high seed.

    Quantising to 1/256 removes the case by construction rather than by margin:
    every value is exactly representable at every marker, so `floor` and `fract`
    round-trip in the shader instead of nearly doing so.
    """
    return math.floor(_seed(mesh) * _PHASES) / _PHASES
