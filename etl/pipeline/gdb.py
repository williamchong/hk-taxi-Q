"""Vector layers out of a File Geodatabase, as numpy arrays.

The counterpart to `gltf.py`: this module knows the container and nothing about
what is stored in it. `roads.py` supplies the meaning of a layer or a field;
here they are just names passed through to OGR.

Reading goes through **pyogrio**, which ships GDAL/OGR in its wheels. That
matters more than it sounds: the alternative bindings need a system GDAL, which
is the dependency this project spent `P0-4` deliberately deferring.

The geodatabase is read **inside its zip**, via OGR's `/vsizip/` virtual
filesystem. `RdNet_IRNP.gdb.zip` is 17 MB and expands to a directory of a few
hundred files; unpacking it would cost disk and a cleanup path to produce input
that is read once.

Geometry comes back as WKB and is decoded here rather than through Shapely, for
the same reason `gltf.py` writes glTF by hand: the pipeline needs coordinate
arrays, and going via geometry objects would allocate one Python object per
feature on the way to `np.ndarray` anyway.
"""

from __future__ import annotations

import hashlib
import os
import pickle
import struct
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np
import pyogrio
from pyogrio.raw import read as _ogr_read

# What a level column says when a feature is at grade (`Q345`): the publishers'
# `ELEVATION` is a structure identifier (`A01`, `A03`) and null is the ground,
# and these are the spellings a null arrives in once the column is text.
#
# ⚠️ Not config. It is the source's own encoding of "no structure", not a
# threshold anyone may tune, and a publisher who spells it differently needs a
# reader change rather than a number. One copy, here, where every stage that
# reads a level already imports from; `config_blocks/carriageway_survey.py`
# keeps the one other, because the config is read without this module's OGR.
AT_GRADE = ("", "none", "null", "<na>")

# ---- the read cache ----
#
# A region build asks OGR for the same clipped layers over and over: `roads`
# makes 25 reads, `region` 10, and every one re-opens a geodatabase inside its
# zip. Measured on Wan Chai that was 5.3 s of `roads`' 23.7 s and 2.6 s of
# `region`'s 10.5 s, for bytes that change only when `fetch` takes a new
# snapshot. So a read that was slow enough to matter is kept under
# `etl/.cache/layers/` (gitignored), keyed on everything that could change the
# answer: the source file's path, size and mtime, the member, the layer, the
# columns, the bbox, and the pyogrio and GDAL that decoded it.
#
# ⚠️ What is stored is OGR's own return value, untouched, and every hit is a
# fresh unpickle — so a caller gets exactly the objects a read would have
# handed it, and no two callers share an array.
# ⚠️ Only reads over `_CACHE_FLOOR_S` are written. A unit test's fixture reads
# in a millisecond and must not leave a file per temp directory behind.
# `HK_TAXI_LAYER_CACHE=0` turns the cache off, which is how its equivalence is
# checked: build with and without, and the bundle is byte-identical.
_CACHE_DIR = Path(__file__).resolve().parents[1] / ".cache" / "layers"
_CACHE_FLOOR_S = 0.05
_CACHE_SWITCH = "HK_TAXI_LAYER_CACHE"
# numpy is here because the arrays are pickled by it: one written under 2.x
# does not load under 1.26, which is the floor `pyproject.toml` declares.
_CACHE_VERSIONS = (pyogrio.__version__, pyogrio.__gdal_version_string__, np.__version__)

# WKB geometry type codes (OGC 06-103r4 §8.2.3). Only the ones this pipeline
# reads are named; anything else raises rather than being guessed at. Points
# were absent here until `P3-15`: `P1-5` was expected to need them and did not,
# because the taxi stands are published as GeoJSON and go through
# `fetch.read_feature_collection`. The stage that finally needed a point *inside
# a geodatabase* was the turn arrows, `DTAD_RD_MARK_SYM_PT`.
_POINT = 1
_LINESTRING = 2
_POLYGON = 3
_MULTIPOINT = 4
_MULTILINESTRING = 5
_MULTIPOLYGON = 6

# WKB byte-order flag, per geometry and per nested part.
_BIG_ENDIAN = 0

Bbox = tuple[float, float, float, float]


class GeometryError(ValueError):
    """A geometry was not the shape the caller asked for."""


@dataclass(frozen=True)
class Layer:
    """One layer's features: their ids, their geometry, and chosen columns.

    `fids` are the geodatabase's own `OBJECTID` values, not row numbers. They
    are the identity the source's own cross-references use — Road Network v2's
    turn restrictions point at centrelines by FID — so they must survive the
    read, and they must survive a *filtered* read unchanged.
    """

    name: str
    crs: str | None
    fids: np.ndarray
    geometry: list[bytes]
    columns: dict[str, np.ndarray]

    def __len__(self) -> int:
        return len(self.geometry)

    def column(self, name: str) -> np.ndarray:
        if name not in self.columns:
            known = ", ".join(sorted(self.columns)) or "none"
            raise KeyError(f"layer '{self.name}' has no column '{name}'. Read: {known}")
        return self.columns[name]


def _read(path: Path | str, zip_member: str | None, **request: Any) -> tuple[Any, Any, Any, Any]:
    """`_ogr_read`, through the cache described at the top of this module."""
    vsi = _vsi_path(path, zip_member)
    target: Path | None = None
    if os.environ.get(_CACHE_SWITCH) != "0":
        try:
            stat = Path(path).stat()
        except OSError:
            stat = None
        if stat is not None:
            identity = (str(Path(path).resolve()), stat.st_size, stat.st_mtime_ns)
            key = repr((identity, zip_member, sorted(request.items()), _CACHE_VERSIONS))
            target = _CACHE_DIR / f"{hashlib.sha256(key.encode()).hexdigest()}.pickle"
            try:
                with target.open("rb") as stored:
                    return pickle.load(stored)
            except Exception:
                # Absent, torn, or written by something this interpreter cannot
                # load — a damaged pickle raises nearly anything. The source is
                # right there, so every one of them means "read it again".
                pass
    began = time.perf_counter()
    result = _ogr_read(vsi, **request)
    if target is not None and time.perf_counter() - began >= _CACHE_FLOOR_S:
        # Written beside and renamed over, so a build running next to this one
        # reads either the whole file or none of it. A cache that cannot be
        # written — a full disk, a read-only checkout — costs the next read its
        # time and never this one its answer.
        scratch = target.with_suffix(f".{os.getpid()}.tmp")
        try:
            _CACHE_DIR.mkdir(parents=True, exist_ok=True)
            with scratch.open("wb") as out:
                pickle.dump(result, out, protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(scratch, target)
        except OSError:
            scratch.unlink(missing_ok=True)
    return result


def read_layer(
    path: Path | str,
    layer: str,
    *,
    columns: list[str],
    bbox: Bbox | None = None,
    zip_member: str | None = None,
    expect_crs: str | None = None,
) -> Layer:
    """Read one layer, optionally clipped to a bounding box.

    `bbox` is `(min_x, min_y, max_x, max_y)` **in the layer's own CRS** — OGR
    does no reprojection here, and this project has already been bitten once by
    comparing coordinates across datums. `expect_crs` makes that check the
    read's own job rather than one every caller hand-rolls: a datum mismatch
    shifts coordinates by hundreds of metres and still looks plausible, so a
    caller that passes a `bbox` should say which CRS it built it in.

    `columns` is required rather than defaulted to all: the road centreline
    layer carries fourteen fields, half of them audit timestamps, and reading
    them is the difference between a numpy array and a list of Python objects.

    `zip_member` names the geodatabase inside the zip, for publishers that nest
    it under a directory (`sheet/sheet.gdb`) instead of zipping the `.gdb` at
    the archive root. The caller gets it from city config, never spells it.
    """
    meta, fids, geometry, fields = _read(
        path, zip_member, layer=layer, columns=columns, bbox=bbox, return_fids=True
    )
    if expect_crs is not None and meta["crs"] and meta["crs"] != expect_crs:
        raise ValueError(
            f"layer '{layer}' is in {meta['crs']}, but the caller expects {expect_crs}. "
            f"Reprojection is not done here — fix the config."
        )
    return Layer(
        name=layer,
        crs=meta["crs"],
        fids=np.asarray(fids, dtype=np.int64),
        geometry=list(geometry),
        columns=_columns(layer, meta, fields, columns),
    )


def _columns(layer: str, meta: Any, fields: Any, wanted: list[str]) -> dict[str, np.ndarray]:
    """The read columns by name, refusing a column OGR silently dropped: a
    renamed field in a new release of the source would otherwise surface far
    downstream as an attribute that is uniformly null."""
    read = {str(name): values for name, values in zip(meta["fields"], fields, strict=True)}
    missing = [name for name in wanted if name not in read]
    if missing:
        raise KeyError(f"layer '{layer}' has no column(s): {', '.join(missing)}")
    return read


def read_table(
    path: Path | str, layer: str, *, columns: list[str], zip_member: str | None = None
) -> Layer:
    """`read_layer` for a table with no geometry — a relate table in a
    geodatabase, which OGR lists as a layer whose every feature has none.

    Separate rather than a flag on `read_layer` because nothing spatial applies:
    no bbox, no CRS to expect, and `geometry` comes back as a list of Nones a
    caller must not try to decode. `fids` are still the table's own.
    """
    meta, fids, geometry, fields = _read(
        path, zip_member, layer=layer, columns=columns, return_fids=True
    )
    return Layer(
        name=layer,
        crs=None,
        fids=np.asarray(fids, dtype=np.int64),
        geometry=[None] * len(fids) if geometry is None else list(geometry),
        columns=_columns(layer, meta, fields, columns),
    )


def _vsi_path(path: Path | str, member: str | None = None) -> str:
    """Route a zipped geodatabase through OGR's virtual filesystem.

    `member` is a path inside the archive. It arrives from config formatted
    with a tile id that originated in a publisher's remote index, so a member
    that tries to escape the archive is refused rather than trusted.
    """
    text = str(path)
    if member is None:
        return f"/vsizip/{text}" if text.endswith(".zip") else text
    parts = PurePosixPath(member)
    if parts.is_absolute() or ".." in parts.parts:
        raise ValueError(f"zip member {member!r} escapes its archive")
    return f"/vsizip/{text}/{member}"


def points(layer: Layer) -> tuple[np.ndarray, np.ndarray]:
    """Every point part in the layer as one `(n, 2)` block, and the row each came from.

    Owners mirror `polylines` and `polygons`, and for the same reason: a
    multipoint's points are separate features that happen to share a database
    row. Unlike those two the parts are returned as a single array rather than a
    list, because a point has no internal length for a ragged list to carry.

    Coordinates are plan-only, on the same terms as the other two decoders.

    ⚠️ **A non-finite coordinate is passed through, not refused.** `POINT EMPTY`
    is spelled as NaN in WKB, and this module knows the container and nothing
    about what is in it — refusing here would put a data judgement in the
    decoder. The caller counts them; `arrows.py` does it as `empty_geometry`.
    """
    owners: list[int] = []
    parts: list[np.ndarray] = []
    for row, wkb in enumerate(layer.geometry):
        for point in _point_parts(wkb, layer.name):
            owners.append(row)
            parts.append(point)
    plan = np.asarray(parts, dtype=np.float64) if parts else np.empty((0, 2), dtype=np.float64)
    return np.asarray(owners, dtype=np.int64), plan


def _point_parts(wkb: bytes, where: str) -> list[np.ndarray]:
    order, kind, has_z = _header(wkb, 0)
    if kind not in (_POINT, _MULTIPOINT):
        raise GeometryError(f"layer '{where}' holds geometry type {kind}, expected a point")
    if kind == _POINT:
        return [_ordinate(wkb, 5, order, has_z=has_z)[0]]

    (count,) = struct.unpack_from(_uint(order), wkb, 5)
    parts: list[np.ndarray] = []
    offset = 9
    for _ in range(count):
        # Each part carries its own byte-order flag, type and dimensionality, as
        # in `_line_parts` and `_polygon_parts`; the outer header does not speak
        # for the parts.
        part_order, part_kind, part_z = _header(wkb, offset)
        if part_kind != _POINT:
            raise GeometryError(f"layer '{where}' has a {part_kind} inside a multipoint")
        point, offset = _ordinate(wkb, offset + 5, part_order, has_z=part_z)
        parts.append(point)
    return parts


def _ordinate(
    wkb: bytes, offset: int, order: int, *, has_z: bool = False
) -> tuple[np.ndarray, int]:
    """The single plan coordinate at `offset`, and the offset just past it.

    Separate from `_coordinates` because **a point body carries no count
    prefix** — it is the one geometry in WKB whose body is bare ordinates. Going
    through `_coordinates` would read the first eight bytes of the X ordinate as
    a length and stride off the end of the buffer.
    """
    width = 3 if has_z else 2
    block = np.frombuffer(wkb, _real(order), count=width, offset=offset)
    return np.array(block[:2], dtype=np.float64), offset + width * 8


def polylines(layer: Layer) -> tuple[np.ndarray, list[np.ndarray]]:
    """Every linestring part in the layer, and the row each came from.

    Parts rather than features because a multi-part linestring is two separate
    runs of road that happen to share a database row. Concatenating them would
    invent a straight segment across the gap between them; returning the row
    index instead lets the caller give each part the feature's attributes and
    treat them as the separate edges they are.

    Coordinates are plan-only, on the same terms as `polygons`: a Z geometry is
    decoded at its true stride and the Z column then dropped. ⚠️ **This path
    refused Z outright until `Q57`**, which is why iB1000's `CartoTransLine` —
    `MultiLineString Z`, and the published road margin — was unreadable while
    the `Building` polygons of the same geodatabase had been read since
    `P3-7a`. The asymmetry was in this decoder, not in the data.
    """
    owners: list[int] = []
    parts: list[np.ndarray] = []
    for row, wkb in enumerate(layer.geometry):
        for points in _line_parts(wkb, layer.name):
            owners.append(row)
            parts.append(points)
    return np.asarray(owners, dtype=np.int64), parts


def _line_parts(wkb: bytes, where: str) -> list[np.ndarray]:
    order, kind, has_z = _header(wkb, 0)
    if kind not in (_LINESTRING, _MULTILINESTRING):
        raise GeometryError(f"layer '{where}' holds geometry type {kind}, expected a linestring")
    if kind == _LINESTRING:
        return [_coordinates(wkb, 5, order, has_z=has_z)[0]]

    (count,) = struct.unpack_from(_uint(order), wkb, 5)
    parts: list[np.ndarray] = []
    offset = 9
    for _ in range(count):
        # Each part carries its own byte-order flag, type and dimensionality; a
        # mixed-endian WKB is legal and the outer header does not speak for the
        # parts. Mirrors `_polygon_parts`, which has always read it this way.
        part_order, part_kind, part_z = _header(wkb, offset)
        if part_kind != _LINESTRING:
            raise GeometryError(f"layer '{where}' has a {part_kind} inside a multilinestring")
        piece, offset = _coordinates(wkb, offset + 5, part_order, has_z=part_z)
        parts.append(piece)
    return parts


def polygons(layer: Layer) -> tuple[np.ndarray, list[list[np.ndarray]]]:
    """Every polygon part in the layer as its rings, and the row each came from.

    Owners mirror `polylines`: a multipolygon's polygons are separate footprints
    that happen to share a database row, so each is its own part tagged with the
    row index. A part is a list of `(n, 2)` rings with the outer ring first —
    WKB fixes that ordering — so a caller doing containment can tell a boundary
    from a hole.

    Coordinates are plan-only: a Z geometry is decoded at its true stride and
    the Z column then dropped, because the sources this reads carry vertical
    extent in attribute columns, not in ring geometry. A consumer that ever
    needs ring Z extends the decode here — it does not mask flags off.
    """
    owners: list[int] = []
    parts: list[list[np.ndarray]] = []
    for row, wkb in enumerate(layer.geometry):
        for rings in _polygon_parts(wkb, layer.name):
            owners.append(row)
            parts.append(rings)
    return np.asarray(owners, dtype=np.int64), parts


def _polygon_parts(wkb: bytes, where: str) -> list[list[np.ndarray]]:
    order, kind, has_z = _header(wkb, 0)
    if kind == _POLYGON:
        rings, _ = _rings(wkb, 5, order, has_z)
        return [rings] if rings else []
    if kind != _MULTIPOLYGON:
        raise GeometryError(f"layer '{where}' holds geometry type {kind}, expected a polygon")

    (count,) = struct.unpack_from(_uint(order), wkb, 5)
    parts: list[list[np.ndarray]] = []
    offset = 9
    for _ in range(count):
        # Each part carries its own byte-order flag, type and dimensionality;
        # the outer header does not speak for the parts.
        part_order, part_kind, part_z = _header(wkb, offset)
        if part_kind != _POLYGON:
            raise GeometryError(f"layer '{where}' has a {part_kind} inside a multipolygon")
        rings, offset = _rings(wkb, offset + 5, part_order, part_z)
        if rings:
            parts.append(rings)
    return parts


def _rings(wkb: bytes, offset: int, order: int, has_z: bool) -> tuple[list[np.ndarray], int]:
    """A polygon body's rings starting at `offset`, and the offset just past.

    Rings share the polygon's byte order and dimensionality: WKB gives nested
    *geometries* their own header, but a ring is a bare coordinate block.
    """
    (count,) = struct.unpack_from(_uint(order), wkb, offset)
    offset += 4
    rings: list[np.ndarray] = []
    for _ in range(count):
        ring, offset = _coordinates(wkb, offset, order, has_z=has_z)
        rings.append(ring)
    return rings, offset


def _coordinates(
    wkb: bytes, offset: int, order: int, *, has_z: bool = False
) -> tuple[np.ndarray, int]:
    """The plan `(n, 2)` coordinate block at `offset`, and the offset just past it.

    A Z block is strided at three ordinates per point and its Z column dropped
    after the decode: the callers that accept Z take vertical extent from
    attribute columns, and a mixed `(n, 2)` / `(n, 3)` return would push that
    slice into every one of them.
    """
    (count,) = struct.unpack_from(_uint(order), wkb, offset)
    offset += 4
    width = 3 if has_z else 2
    # A view onto the buffer, copied because `wkb` is a bytes object the caller
    # is about to drop and a read-only view would keep all of it alive.
    block = np.frombuffer(wkb, _real(order), count=count * width, offset=offset)
    plan = np.array(block.reshape(count, width)[:, :2], dtype=np.float64)
    return plan, offset + count * width * 8


def _header(wkb: bytes, offset: int) -> tuple[int, int, bool]:
    """The byte-order flag, base geometry type, and Z flag at `offset`.

    Dimensionality is marked in the type word, in two dialects: ISO WKB offsets
    the code (`1002` for a LineString Z) and the older OGC form sets the
    `0x80000000` high bit — which is the one GDAL's export writes, so it is what
    pyogrio hands back. Both are decoded, never masked off, because the only
    thing dimensionality changes is the coordinate stride: masking would leave a
    reader striding 16 bytes through 24-byte points and returning coordinates
    that are wrong without being obviously wrong. Z is reported for the caller
    to accept or refuse; M is refused here outright — nothing in this pipeline
    reads measures, and GDAL already drops them from the one source that carries
    them. The EWKB SRID flag is refused too: it changes the header's own size,
    and no plain WKB writer emits it.
    """
    order = wkb[offset]
    (raw,) = struct.unpack_from(_uint(order), wkb, offset + 1)
    if raw & 0x2000_0000:
        raise GeometryError(f"WKB geometry type {raw:#010x} embeds an SRID; only plain WKB is read")
    dims, base = divmod(raw & 0x1FFF_FFFF, 1000)
    if dims > 3:
        raise GeometryError(f"WKB geometry type {raw} is not a recognised type code")
    has_z = bool(raw & 0x8000_0000) or dims in (1, 3)
    has_m = bool(raw & 0x4000_0000) or dims in (2, 3)
    if has_m:
        raise GeometryError(f"WKB geometry type {raw} carries M ordinates; nothing here reads them")
    return order, base, has_z


def _uint(order: int) -> str:
    return ">I" if order == _BIG_ENDIAN else "<I"


def _real(order: int) -> str:
    return ">f8" if order == _BIG_ENDIAN else "<f8"
