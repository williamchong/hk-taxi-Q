"""Building stage tests: placement, colour, and one end-to-end run.

The end-to-end test builds a synthetic sheet zip rather than reading the real
280 MB of LandsD data, but it builds it in the *shape* the real data has —
Z-up local geometry under a column-major node matrix, one file per building,
inside `BUILDING/<id>/`. A fixture that got that shape wrong would pass while
the pipeline was broken.
"""

from __future__ import annotations

import json
import math
import zipfile
from dataclasses import replace
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pytest

from pipeline import fetch, gdb
from pipeline.buildings import (
    PODIUM_NO_LINE,
    PODIUM_STEP_M,
    SOURCE_ID,
    Banding,
    Grid,
    _material_seed,
    _seed,
    _ship_line,
    along_m,
    assign,
    band_tables,
    colour_for,
    cut_bands,
    facade_uv,
    game_offset,
    identity_uv2,
    material_for,
    paint_parks,
    podium_blocks,
    podium_code,
    podium_lines,
)
from pipeline.config import (
    ChromaRing,
    HueSector,
    Material,
    SurfaceClass,
    WeightedDraw,
)
from pipeline.gltf import MeshData
from pipeline.podiums import PODIUMS_NAME, PODIUMS_SCHEMA
from tests.helpers import (
    BOX_FACES,
    box_corners,
    box_soup,
    flat_mesh,
    soup,
    style,
)

# --------------------------------------------------------------------------
# Fixture construction — a sheet zip shaped like the real ones
# --------------------------------------------------------------------------


def landsd_box(
    name: str,
    easting: float,
    northing: float,
    *,
    width: float,
    depth: float,
    height: float,
    textured: bool = False,
) -> tuple[bytes, bytes, bytes | None]:
    """One building in the exact shape LandsD ships: Z-up local, Y-up node.

    `textured` gives it UVs and a `baseColorTexture`, which is the shape the
    *terrain* class ships in — a 45-megapixel JPEG per sheet. Since `P3-10`
    tiles the ground alongside the massing, a fixture that only ever produced
    untextured geometry could not reach the path that strips it.
    """
    half_x, half_y = width / 2, depth / 2
    positions, normals = box_soup(box_corners((-half_x, -half_y, 0.0), (half_x, half_y, height)))

    position_bytes = np.array(positions, dtype="<f4").tobytes()
    normal_bytes = np.array(normals, dtype="<f4").tobytes()
    index_bytes = np.arange(36, dtype="<u2").tobytes()
    binary = position_bytes + normal_bytes + index_bytes

    attributes = {"POSITION": 0, "NORMAL": 1}
    accessors = [
        {"bufferView": 0, "componentType": 5126, "count": 36, "type": "VEC3"},
        {"bufferView": 1, "componentType": 5126, "count": 36, "type": "VEC3"},
        {"bufferView": 2, "componentType": 5123, "count": 36, "type": "SCALAR"},
    ]
    views = [
        {"buffer": 0, "byteOffset": 0, "byteLength": len(position_bytes)},
        {"buffer": 0, "byteOffset": len(position_bytes), "byteLength": len(normal_bytes)},
        {
            "buffer": 0,
            "byteOffset": len(position_bytes) + len(normal_bytes),
            "byteLength": len(index_bytes),
        },
    ]
    primitive: dict[str, object] = {"attributes": attributes, "indices": 2, "mode": 4}
    document: dict[str, object] = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [
            {
                "name": name,
                # Column-major, Z-up to Y-up, position in the last column.
                "matrix": [1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, easting, 0.0, -northing, 1],
                "children": [1],
            },
            {"mesh": 0},
        ],
        "meshes": [{"primitives": [primitive]}],
        "accessors": accessors,
        "bufferViews": views,
    }

    image: bytes | None = None
    if textured:
        uv_bytes = np.tile(np.array([0.0, 0.0], dtype="<f4"), 36).tobytes()
        views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(uv_bytes)})
        accessors.append({"bufferView": 3, "componentType": 5126, "count": 36, "type": "VEC2"})
        binary += uv_bytes
        attributes["TEXCOORD_0"] = 3
        primitive["material"] = 0

        # Not a real JPEG. Nothing in the pipeline decodes it — `_ground` drops
        # it and `write_glb` would only re-embed the bytes — so a decodable
        # image would test the fixture rather than the stage.
        image = b"\xff\xd8\xff\xe0 not really a jpeg"
        document["images"] = [{"uri": f"{name}.jpg", "mimeType": "image/jpeg"}]
        document["textures"] = [{"source": 0}]
        document["materials"] = [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}]

    document["buffers"] = [{"uri": f"{name}.bin", "byteLength": len(binary)}]
    return json.dumps(document).encode(), binary, image


class Fixture(NamedTuple):
    """One synthetic building, placed in game space rather than source metres.

    `footprint` defaults to something comfortably larger than the coarsest LOD
    cell; it only matters for objects small enough to vanish into one.
    """

    name: str
    class_id: str
    x: float
    z: float
    height: float
    footprint: float = 20.0
    # The terrain class ships textured; the massing classes do not.
    textured: bool = False


# The `sources` fixture building a synthetic sheet around these lives in
# `conftest.py` — it moved there when `test_landmarks.py` became its second
# consumer, because pytest resolves shared fixtures through conftest and an
# imported fixture function registers under its binding name, not its own.


def _write_sources(tmp_path: Path, hong_kong):
    """A sources tree holding one synthetic sheet and an index that selects it."""
    root = tmp_path / "sources"
    directory = root / SOURCE_ID
    directory.mkdir(parents=True)

    region = hong_kong.region("wan_chai")
    (directory / "index.geojson").write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {
                            "SHEETNO": "TEST-1",
                            "Format_glTF": "https://example.test/models/TEST-1.zip?key=secret",
                            "REVISIONDATE": "20260101",
                        },
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [
                                [
                                    [region.bounds.west, region.bounds.south],
                                    [region.bounds.east, region.bounds.south],
                                    [region.bounds.east, region.bounds.north],
                                    [region.bounds.west, region.bounds.north],
                                    [region.bounds.west, region.bounds.south],
                                ]
                            ],
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    def _write(buildings: list[Fixture]) -> Path:
        with zipfile.ZipFile(directory / "TEST-1.zip", "w") as archive:
            for spec in buildings:
                easting, northing, _ = _to_source(hong_kong, spec.x, spec.z)
                document, binary, image = landsd_box(
                    spec.name,
                    easting,
                    northing,
                    width=spec.footprint,
                    depth=spec.footprint,
                    height=spec.height,
                    textured=spec.textured,
                )
                member = f"{spec.class_id}/{spec.name}/{spec.name}"
                archive.writestr(f"{member}.gltf", document)
                archive.writestr(f"{member}.bin", binary)
                if image is not None:
                    archive.writestr(f"{member}.jpg", image)
        return root

    return _write


def _to_source(city, x: float, z: float) -> tuple[float, float, float]:
    """Game-space (x, z) back to source easting/northing, for placing fixtures."""
    return city.game_transform("wan_chai").to_source(x, 0.0, z)


# --------------------------------------------------------------------------
# Placement
# --------------------------------------------------------------------------


def test_game_offset_matches_the_shared_transform(hong_kong) -> None:
    """The sheets are already on Godot's axes, so moving them into the region
    frame is a translation — but it must be *the* translation `city.json`
    publishes, not an equivalent one derived separately."""
    transform = hong_kong.game_transform("wan_chai")
    assert game_offset(transform) == pytest.approx(transform.to_game(0.0, 0.0, 0.0))


def test_a_source_point_lands_where_the_transform_says(hong_kong) -> None:
    transform = hong_kong.game_transform("wan_chai")
    easting, northing = transform.origin_easting + 500.0, transform.origin_northing - 300.0
    source_space = np.array([easting, 12.5, -northing])

    assert source_space + game_offset(transform) == pytest.approx([500.0, 12.5, 300.0])


class TestGrid:
    def grid(self) -> Grid:
        return Grid(tile_size_m=150.0, max_x=1650.0, max_z=900.0)

    def test_it_covers_the_region_exactly(self) -> None:
        assert (self.grid().columns, self.grid().rows) == (11, 6)

    def test_a_point_on_the_far_edge_stays_in_the_last_tile(self) -> None:
        """1650 / 150 is 11, one past the last column. Off by one here puts the
        easternmost buildings in a tile that does not exist."""
        ix, iz = self.grid().index(1650.0, 900.0)
        assert (int(ix), int(iz)) == (10, 5)

    def test_the_north_west_corner_is_tile_zero(self) -> None:
        """Q7: the origin is the NW corner, so row 0 is the *northern* row."""
        ix, iz = self.grid().index(0.0, 0.0)
        assert (int(ix), int(iz)) == (0, 0)

    @pytest.mark.parametrize(
        ("x", "z", "inside"),
        [(0.0, 0.0, True), (1650.0, 900.0, True), (-0.1, 10.0, False), (10.0, 900.1, False)],
    )
    def test_containment(self, x: float, z: float, inside: bool) -> None:
        assert bool(self.grid().contains(x, z)) is inside


class TestAssign:
    def grid(self) -> Grid:
        return Grid(tile_size_m=150.0, max_x=1650.0, max_z=900.0)

    def mesh(self, low: tuple[float, float, float], high: tuple[float, float, float]) -> MeshData:
        corners = box_corners(low, high)
        positions, normals, triangles = [], [], []
        for (a, b, c, d), normal in BOX_FACES:
            base = len(positions)
            positions.extend(corners[index] for index in (a, b, c, d))
            normals.extend([normal] * 4)
            triangles.extend([[base, base + 1, base + 2], [base, base + 2, base + 3]])
        return MeshData(
            name="m",
            positions=np.array(positions),
            normals=np.array(normals, dtype=np.float32),
            triangles=np.array(triangles, dtype=np.uint32),
        )

    def test_a_building_goes_whole_into_one_tile(self) -> None:
        placed = list(assign(self.mesh((10, 0, 10), (40, 30, 40)), self.grid()))
        assert len(placed) == 1
        assert placed[0][0] == (0, 0)
        assert placed[0][1].triangle_count == 12

    def test_a_building_straddling_a_boundary_still_goes_whole(self) -> None:
        """Split at the boundary it would be an open shell, and half of it would
        pop as the streamer loads one tile and not its neighbour."""
        [(tile, piece)] = list(assign(self.mesh((140, 0, 10), (170, 30, 40)), self.grid()))
        assert tile == (1, 0)
        assert piece.triangle_count == 12
        assert piece.positions.min(axis=0)[0] < 150.0  # overhangs west into tile 0

    def test_a_mesh_outside_the_region_is_dropped(self) -> None:
        assert list(assign(self.mesh((-500, 0, 10), (-400, 30, 40)), self.grid())) == []

    def test_a_mesh_too_large_for_a_tile_is_partitioned(self) -> None:
        """A two-kilometre viaduct is one mesh in this source. Assigned whole it
        either vanishes — its centre outside the region — or gives one 150 m
        tile a two-kilometre bounding box."""
        pieces = list(assign(self.mesh((10, 0, 10), (900, 30, 40)), self.grid()))

        assert len(pieces) > 1
        assert {iz for (_, iz), _ in pieces} == {0}  # one row, several columns
        assert sum(piece.triangle_count for _, piece in pieces) == 12

    def test_partitioning_drops_only_what_is_outside(self) -> None:
        pieces = list(assign(self.mesh((-500, 0, 10), (400, 30, 40)), self.grid()))
        assert pieces
        for _, piece in pieces:
            assert piece.positions.min(axis=0)[0] >= -500.0
        kept = sum(piece.triangle_count for _, piece in pieces)
        assert 0 < kept < 12


# --------------------------------------------------------------------------
# Colour
# --------------------------------------------------------------------------


class TestPodiumLine:
    """The podium line on `COLOR_0.a` (`Q195`)."""

    @pytest.mark.parametrize("line_m", [0.5, 4.6, 14.6, 56.0, 127.0])
    def test_the_codec_round_trips_to_half_a_metre(self, line_m: float) -> None:
        code = podium_code(line_m)
        assert 1 <= code < PODIUM_NO_LINE
        assert abs(code * PODIUM_STEP_M - line_m) <= PODIUM_STEP_M / 2

    @pytest.mark.parametrize("line_m", [None, -3.0, 0.0, 0.2, 127.3, 400.0])
    def test_a_line_the_codec_cannot_hold_ships_as_none(self, line_m: float | None) -> None:
        """Never clamped: a line pinned to 127 m or the base is a wrong line."""
        assert podium_code(line_m) == PODIUM_NO_LINE

    def test_no_line_is_the_byte_every_vertex_shipped_before(self) -> None:
        """A building without a line is byte-identical to the schema-45 tile."""
        assert PODIUM_NO_LINE == 255
        assert colour_for(style(), "BUILDING", flat_mesh("a", 8.0))[0][3] == 255

    def test_colour_carries_the_line_in_alpha_and_leaves_rgb(self) -> None:
        plain = colour_for(style(), "BUILDING", flat_mesh("a", 40.0))
        lined = colour_for(style(), "BUILDING", flat_mesh("a", 40.0), podium=podium_code(14.6))
        assert (lined[:, :3] == plain[:, :3]).all()
        assert (lined[:, 3] == podium_code(14.6)).all()

    def test_only_a_line_with_a_tower_over_it_ships(self, hong_kong, tmp_path: Path) -> None:
        """`min_tower_above_m` cuts the block that IS the building."""
        rows = {
            "B_tower": {"base_mpd": 4.0, "boundary_m": 12.0, "top_mpd": 80.0},
            "B_short": {"base_mpd": 4.0, "boundary_m": 12.0, "top_mpd": 21.0},
            "B_edge": {"base_mpd": 4.0, "boundary_m": 12.0, "top_mpd": 22.0},
        }
        (tmp_path / PODIUMS_NAME).write_text(
            json.dumps({"schema_version": PODIUMS_SCHEMA, "buildings": rows})
        )
        spec = replace(hong_kong.podiums, min_tower_above_m=6.0)
        assert podium_lines(tmp_path, "wan_chai", spec) == {"B_tower": 16.0, "B_edge": 16.0}

    def test_no_podiums_block_ships_no_lines(self, tmp_path: Path) -> None:
        assert podium_lines(tmp_path, "wan_chai", None) == {}

    def test_the_shader_decodes_with_the_same_step_and_range(self) -> None:
        """The codec is restated in GLSL; a step or range that drifts on one
        side puts every cornice at the wrong height with nothing failing."""
        shader = (
            Path(__file__).resolve().parents[2]
            / "game/assets/shaders/city_facade_clean.gdshaderinc"
        ).read_text()
        assert f"const float PODIUM_STEP_M = {PODIUM_STEP_M};" in shader
        assert f"podium_code <= {PODIUM_NO_LINE - 1}.0" in shader


class TestColour:
    def test_height_selects_the_band(self) -> None:
        low = colour_for(style(), "BUILDING", flat_mesh("a", 8.0))
        high = colour_for(style(), "BUILDING", flat_mesh("b", 80.0))
        assert tuple(low[0]) == (200, 180, 150, 255)
        assert tuple(high[0]) == (190, 200, 200, 255)

    def test_a_band_is_inclusive_of_its_own_limit(self) -> None:
        assert tuple(colour_for(style(), "BUILDING", flat_mesh("a", 12.0))[0])[:3] == (
            200,
            180,
            150,
        )

    def test_class_colour_overrides_the_band(self) -> None:
        """A flyover deck is concrete whatever height it happens to sit at."""
        deck = colour_for(style(), "INFRASTRUCTURE", flat_mesh("i", 80.0))
        assert tuple(deck[0]) == (100, 100, 100, 255)

    def test_every_vertex_gets_the_colour(self) -> None:
        colours = colour_for(style(), "BUILDING", flat_mesh("a", 8.0))
        assert colours.shape == (3, 4)
        assert colours.dtype == np.uint8

    def test_jitter_is_stable_across_runs(self) -> None:
        """Seeded from the building id via crc32, not `hash` — which is salted
        per process and would repaint the city on every run."""
        first = colour_for(style(0.1), "BUILDING", flat_mesh("B12345", 8.0))
        second = colour_for(style(0.1), "BUILDING", flat_mesh("B12345", 8.0))
        assert (first == second).all()


WARM = Material(
    name="warm", colour=(200, 180, 150), reflectance=48.0, source="test", bounds=(47.0, 49.0)
)
PALE = Material(
    name="pale", colour=(190, 200, 200), reflectance=55.0, source="test", bounds=(54.0, 56.0)
)
GREY = Material(
    name="grey", colour=(150, 150, 150), reflectance=30.0, source="test", bounds=(29.0, 31.0)
)


def _drawing_style(jitter: float = 0.0, *, warm: dict[Material, float] | None = None):
    """A style that draws a surveyed building's material from its hue (`Q34`).

    Two rings so both branches are reachable, and the outer one sectored, because
    a flat chroma bin cannot express the thing the sectors exist for.

    Each draw is a single material at weight 1.0 by default, so a test can assert
    *which* bin a hue landed in. ⚠️ That makes the default style useless for
    anything about the draw's *randomness* — with one outcome per bin the seed
    cannot be observed at all. `warm` splits the warm sector for the tests that
    need a real distribution; see `test_the_draw_does_not_bias_a_material_s_lightness`.
    """
    base = style(jitter)
    return replace(
        base,
        material_assignment=replace(
            base.material_assignment,
            rings=(
                ChromaRing(
                    up_to_chroma=5.0,
                    draw=WeightedDraw.of({GREY: 1.0}, "test.neutral"),
                    sectors=(),
                ),
                ChromaRing(
                    up_to_chroma=float("inf"),
                    draw=None,
                    sectors=(
                        HueSector(
                            from_deg=30.0,
                            draw=WeightedDraw.of(warm or {WARM: 1.0}, "test.warm"),
                        ),
                        HueSector(from_deg=180.0, draw=WeightedDraw.of({PALE: 1.0}, "test.cool")),
                    ),
                ),
            ),
        ),
    )


class TestMaterialDraw:
    """`Q34` — a surveyed building's material comes from its measured hue."""

    def test_an_unsurveyed_building_takes_the_height_ramp(self) -> None:
        """⚠️ **The contract, not a convenience.** `facade_hue` is optional: the
        survey is a 4.9 GB gitignored read, so a fresh clone has none and must
        build the city the ramp alone always produced. The tempting alternative —
        falling back to the surveyed population's marginal distribution — was
        proposed while designing this and refused for exactly this reason.
        """
        drawing = _drawing_style()
        for height in (5.0, 12.0, 40.0, 500.0):
            mesh = flat_mesh("B1", height)
            assert material_for(drawing, "BUILDING", mesh, height, None) is (
                drawing.material_for("BUILDING", height)
            )

    def test_a_class_material_still_wins_outright(self) -> None:
        """A flyover deck is concrete whatever colour a photograph made it."""
        drawing = _drawing_style()
        mesh = flat_mesh("i", 80.0)
        drawn = material_for(drawing, "INFRASTRUCTURE", mesh, 80.0, (20.0, 20.0))
        assert drawn is drawing.class_materials["INFRASTRUCTURE"]

    def test_a_near_neutral_building_takes_the_inner_ring(self) -> None:
        mesh = flat_mesh("B1", 8.0)
        assert material_for(_drawing_style(), "BUILDING", mesh, 8.0, (1.0, 1.0)).name == "grey"

    def test_hue_angle_and_not_only_chroma_selects_the_material(self) -> None:
        """⚠️ The reason rings carry sectors at all. These two have the *same*
        chroma and opposite hue, which a flat chroma bin would merge — and the
        two largest clusters in the real survey are exactly that shape, cool grey
        at C* 2.6 against neutral at C* 3.1 but opposite in b*."""
        mesh = flat_mesh("B1", 8.0)
        drawing = _drawing_style()
        warm = material_for(drawing, "BUILDING", mesh, 8.0, (0.0, 20.0))  # +b*, 90 deg
        cool = material_for(drawing, "BUILDING", mesh, 8.0, (0.0, -20.0))  # -b*, 270 deg
        assert warm.name == "warm"
        assert cool.name == "pale"

    def test_the_sector_below_the_first_boundary_wraps_to_the_last(self) -> None:
        """0-30 deg is not listed, and must not fall off the end: it belongs to
        the sector that runs from 180 deg through 360 and round to 30."""
        mesh = flat_mesh("B1", 8.0)
        drawn = material_for(_drawing_style(), "BUILDING", mesh, 8.0, (20.0, 2.0))
        assert drawn.name == "pale"

    def test_the_draw_is_stable_across_runs(self) -> None:
        mesh = flat_mesh("B12345", 8.0)
        drawing = _drawing_style()
        first = material_for(drawing, "BUILDING", mesh, 8.0, (10.0, 10.0))
        assert material_for(drawing, "BUILDING", mesh, 8.0, (10.0, 10.0)) is first

    def test_the_material_seed_does_not_agree_with_the_jitter_seed(self) -> None:
        """⚠️ **The trap this was written against, and it is not hypothetical.**
        CRC32 is affine over GF(2), so the obvious `crc32(b"material:" + name)`
        correlates with `_seed` at Pearson +0.507 over the region's real object
        ids. That would tie a building's cladding to its jitter — which is +/-3.4
        L* against the ramp's whole 6.0 L* span — and to its window phase, which
        is literally `_seed`'s top 8 bits.

        Asserted as a correlation over many names rather than an inequality on
        one, because two streams can differ everywhere and still track each
        other, which is the failure mode that matters.
        """
        names = [f"B{index:06d}" for index in range(2000)]
        jitter = np.array([_seed(flat_mesh(name, 8.0)) for name in names])
        material = np.array([_material_seed(flat_mesh(name, 8.0)) for name in names])

        assert abs(float(np.corrcoef(jitter, material)[0, 1])) < 0.1
        assert material.min() >= 0.0 and material.max() < 1.0

    def test_the_draw_does_not_bias_a_material_s_lightness(self) -> None:
        """⚠️ **Tests the defect, not the hash.** If the two seeds agreed, each
        material would draw a *slice* of the jitter range rather than a sample of
        it — the pale materials landing on the buildings already jittering bright.
        Grouping by drawn material and asking for a mean jitter factor of 1.0
        catches that whatever the hashes are, so it survives a hash change.

        ⚠️ **The split draw is what gives this test any power at all, and it was
        added after review found the first version could not fail.** With one
        material per bin every building lands in the same group and the assertion
        collapses to "the mean of `_seed` is 0.5", which is true however the two
        streams are related. Split 50/50 and swapping `_material_seed` for `_seed`
        pulls the groups to 1.030 and 0.970 — 6x outside the bound below.
        """
        drawing = _drawing_style(0.06, warm={WARM: 0.5, PALE: 0.5})
        groups: dict[str, list[float]] = {}
        for index in range(3000):
            mesh = flat_mesh(f"B{index:06d}", 8.0)
            drawn = material_for(drawing, "BUILDING", mesh, 8.0, (10.0, 10.0 + index % 3))
            factor = 1.0 + drawing.jitter_for("BUILDING") * (2.0 * _seed(mesh) - 1.0)
            groups.setdefault(drawn.name, []).append(factor)

        assert len(groups) > 1, "a single group cannot show a bias between groups"
        for name, factors in groups.items():
            assert sum(factors) / len(factors) == pytest.approx(1.0, abs=0.005), name


class TestWeightedDraw:
    """The distribution itself, apart from anything that uses it."""

    def _draw(self, weights: dict[str, float]) -> WeightedDraw:
        return WeightedDraw.of(
            {
                Material(
                    name=name,
                    colour=(10, 10, 10),
                    reflectance=1.0,
                    source="t",
                    bounds=(0.5, 1.5),
                ): weight
                for name, weight in weights.items()
            },
            "test",
        )

    def test_both_ends_of_the_unit_interval_return_a_material(self) -> None:
        """⚠️ The upper end is the one that has bitten this codebase before. A
        cumulative table summed from authored decimals lands *near* 1.0, so a
        seed above the last bound falls off the end of the search — rare, silent,
        and confined to whichever building drew high. `_phase` carries the same
        scar. `bounds[-1]` is assigned 1.0 rather than summed to it."""
        draw = self._draw({"a": 0.1, "b": 0.2, "c": 0.7})

        assert draw.pick(0.0) is not None
        assert draw.pick(math.nextafter(1.0, 0.0)) is not None
        assert draw.bounds[-1] == 1.0

    def test_shuffling_the_weights_does_not_repaint_the_city(self) -> None:
        """⚠️ Sorted by name, deliberately. Otherwise alphabetising or
        re-indenting a YAML block changes which material every building in it
        gets — a diff with no visible intent and a very visible effect."""
        first = self._draw({"alpha": 0.5, "beta": 0.3, "gamma": 0.2})
        second = self._draw({"gamma": 0.2, "alpha": 0.5, "beta": 0.3})

        assert first == second
        for seed in (0.0, 0.25, 0.5, 0.75, 0.999):
            assert first.pick(seed).name == second.pick(seed).name

    def test_the_shares_come_out_as_authored(self) -> None:
        draw = self._draw({"a": 0.25, "b": 0.75})
        picks = [draw.pick(index / 10_000.0).name for index in range(10_000)]

        assert picks.count("a") / len(picks) == pytest.approx(0.25, abs=0.01)

    def test_weights_that_do_not_sum_to_one_are_rejected(self) -> None:
        """⚠️ Not normalised. A table summing to 0.9 is one somebody stopped
        editing, and rescaling would redistribute the missing tenth invisibly."""
        with pytest.raises(ValueError, match="sum to"):
            self._draw({"a": 0.5, "b": 0.4})

    def test_authored_decimals_that_only_nearly_sum_are_accepted(self) -> None:
        """The tolerance is float addition and nothing else: these three are
        exactly what an author would write and do not sum to 1.0 in binary."""
        assert self._draw({"a": 0.1, "b": 0.2, "c": 0.7}).bounds[-1] == 1.0


class TestFacadeUv:
    """`P3-7`'s vertex payload: what the window-band shader cannot derive.

    Since `P5-11` it is two channels: `TEXCOORD_0` is a planar façade UV —
    `u` metres along (stamped on the finished tier by `along_m`), `v` metres
    above the object's own base — and `TEXCOORD_1` carries the marker, the
    phase and the object row.
    """

    def test_v_is_measured_from_the_mesh_s_own_base(self) -> None:
        """The whole reason this ships. A vertex knows its world Y, and Wan Chai's
        ground moves 40 m across the region — so world Y says nothing about which
        floor a wall vertex is on."""
        on_a_hill = flat_mesh("B1", 30.0).translated((0.0, 120.0, 0.0))

        uvs = facade_uv(style(), "BUILDING", on_a_hill)

        assert uvs[:, 1].min() == pytest.approx(0.0)
        assert uvs[:, 1].max() == pytest.approx(30.0)

    def test_u_is_a_placeholder_until_the_tier_is_stamped(self) -> None:
        """The along-coordinate is a function of the vertex that *ships*, so
        `facade_uv` leaves it at zero and `_identify` stamps it after the
        collapse — see `along_m`."""
        assert not facade_uv(style(), "BUILDING", flat_mesh("B1", 9.0))[:, 0].any()

    def test_v_is_metres_rather_than_a_fraction_of_the_building(self) -> None:
        """The correction to `ART_DESIGN.md`'s original `(0-1)`. Normalised, a
        shophouse and a tower get the same number of window rows, and the floor
        *count* is the density signature the effect exists to carry."""
        shophouse = facade_uv(style(), "BUILDING", flat_mesh("B1", 9.0))
        tower = facade_uv(style(), "BUILDING", flat_mesh("B2", 120.0))

        assert shophouse[:, 1].max() == pytest.approx(9.0)
        assert tower[:, 1].max() == pytest.approx(120.0)

    def test_the_marker_separates_the_three_kinds_of_surface(self) -> None:
        """A tile is one merged primitive, so nothing else tells a façade from a
        viaduct soffit from the pavement."""
        markers = {
            class_id: np.floor(identity_uv2(style(), class_id, flat_mesh("m", 8.0), 0)[:, 0])[0]
            for class_id in ("BUILDING", "INFRASTRUCTURE", "TERRAIN")
        }

        assert markers == {
            "BUILDING": float(SurfaceClass.FACADE),
            "INFRASTRUCTURE": float(SurfaceClass.STRUCTURE),
            "TERRAIN": float(SurfaceClass.GROUND),
        }

    def test_the_phase_shares_the_colour_jitter_s_seed(self) -> None:
        """One seed for both, so a rebuild cannot move a building's window rows
        while leaving its brightness alone."""
        first = identity_uv2(style(), "BUILDING", flat_mesh("B12345", 8.0), 0)
        second = identity_uv2(style(), "BUILDING", flat_mesh("B12345", 8.0), 0)

        assert (first == second).all()
        assert identity_uv2(style(), "BUILDING", flat_mesh("B99999", 8.0), 0)[0, 0] != first[0, 0]

    def test_the_row_is_the_ordinal_and_is_exact(self) -> None:
        """`TEXCOORD_1.y` names the object's row, constant per mesh — the one
        shape `collapse` can carry — and exact in float32 far past any region's
        object count."""
        uv2 = identity_uv2(style(), "BUILDING", flat_mesh("B1", 8.0), 2_345)
        assert (uv2[:, 1] == 2_345.0).all()
        assert np.float32(2**24) - np.float32(2**24 - 1) == 1.0

    def test_along_is_the_shader_s_rule(self) -> None:
        """A wall facing X runs along Z and vice versa, blended over 45°: the
        axis-chosen projection `city_facade_clean.gdshader` computed at the
        vertex until `P5-11`, transcribed. A per-face tangent — the rule this
        replaced in the shader — gives a curved podium a seam per triangle."""
        positions = np.array([[10.0, 0.0, 20.0], [10.0, 0.0, 20.0], [10.0, 0.0, 20.0]])
        faces_x = np.array([[1.0, 0.0, 0.0]], dtype=np.float32)
        faces_z = np.array([[0.0, 0.0, 1.0]], dtype=np.float32)
        diagonal = np.array([[0.7071, 0.0, 0.7071]], dtype=np.float32)
        normals = np.concatenate([faces_x, faces_z, diagonal])

        along = along_m(positions, normals)

        assert along[0] == pytest.approx(20.0)  # facing X: runs along Z
        assert along[1] == pytest.approx(10.0)  # facing Z: runs along X
        assert along[2] == pytest.approx(15.0)  # the blend band's midpoint
        assert along.dtype == np.float32

    def test_a_high_phase_never_rounds_into_the_next_marker(self) -> None:
        """⚠️ The defect this was written against, and it was a real one. The raw
        seed reaches 1 - 2^-32; float32 spacing near 2.0 is ~2.4e-7, so
        `STRUCTURE + 0.9999999998` rounds up to *exactly* 3.0 — an unknown marker
        and a lost phase, silently, on whichever viaduct drew a high seed.

        Brute-forced over every phase at every marker rather than sampled: the
        failure was one value at one end of one class, which is exactly what a
        spot check walks past."""
        for marker in SurfaceClass:
            for phase in range(256):
                packed = np.float32(float(marker) + phase / 256)
                assert math.floor(packed) == marker
                assert packed - math.floor(packed) == pytest.approx(phase / 256)

    def test_a_split_mesh_keeps_one_base(self) -> None:
        """Computed before `assign` cuts a two-kilometre viaduct into tiles, for
        the same reason the colour is: four pieces measuring from four different
        lowest corners would band at four different heights."""
        # Two faces 300 m apart, each spanning the full 40 m height, so the mesh
        # is far too wide for one tile and `assign` partitions it by triangle.
        viaduct = soup(
            [
                [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (0.0, 40.0, 0.0)],
                [(300.0, 0.0, 0.0), (310.0, 0.0, 0.0), (300.0, 40.0, 0.0)],
            ],
            name="v1",
        )
        whole = replace(viaduct, uvs=facade_uv(style(), "INFRASTRUCTURE", viaduct))

        pieces = [
            piece for _, piece in assign(whole, Grid(tile_size_m=150.0, max_x=400.0, max_z=400.0))
        ]

        assert len(pieces) > 1
        for piece in pieces:
            assert piece.uvs[:, 1].min() == pytest.approx(0.0)
            assert piece.uvs[:, 1].max() == pytest.approx(40.0)

    def test_jitter_distinguishes_neighbours(self) -> None:
        """Without it a height band renders as one flat mass and the block reads
        as a single object."""
        a = colour_for(style(0.1), "BUILDING", flat_mesh("B00001", 8.0))
        b = colour_for(style(0.1), "BUILDING", flat_mesh("B00002", 8.0))
        assert not (a == b).all()

    def test_jitter_stays_within_its_bound(self) -> None:
        for index in range(200):
            colour = colour_for(style(0.06), "BUILDING", flat_mesh(f"B{index:05d}", 8.0))
            assert abs(int(colour[0][0]) - 200) <= round(200 * 0.06) + 1
            assert colour[0][3] == 255


# --------------------------------------------------------------------------
# The real iB1000 read — Q47's verification numbers, reproduced (`P3-7a`)
# --------------------------------------------------------------------------


@pytest.mark.skipif(
    not (fetch.source_dir("topography") / fetch.INDEX_NAME).exists(),
    reason="requires a fetched topography index",
)
def test_real_blocks_reproduce_the_documented_counts(hong_kong) -> None:
    """Against the live sheets, not a fixture.

    docs/DATA_SOURCES.md records these counts from the probe that verified the
    dataset (`Q47`); the acceptance bar for the ingestion is that the
    pipeline's own read reproduces them exactly — same counts, faithful read.
    Per-sheet bbox reads with no cross-sheet dedupe, which is the probe's
    method; block identity across sheet cuts belongs to the join.
    """
    region = hong_kong.region("wan_chai")
    source = hong_kong.tiled_sources["topography"]
    tiles = fetch.cached_tiles(hong_kong, region, source)
    if not all(fetch.artefact_path(tile).exists() for tile in tiles):
        pytest.skip("requires fetched topography sheets")

    sheets = podium_blocks(hong_kong, "wan_chai")
    assert len(sheets) == 9

    blocks = hong_kong.podiums.blocks
    types = np.concatenate([layer.column(blocks.field("block_type")) for _, layer in sheets])
    values, counts = np.unique(types.astype(str), return_counts=True)
    tally = dict(zip(values.tolist(), counts.tolist(), strict=True))
    # `Q47`'s probe read six sheets: 76 / 280 / 1220 / 19. The three north of
    # them arrived with `Q360`.
    assert tally == {"OS": 78, "P": 280, "T": 1238, "TS": 21}

    # Levels are 100% filled on every tower and podium block; nulls live only
    # on open-sided and temporary structures.
    solid = np.isin(types.astype(str), ("T", "P"))
    for role in ("base_level", "roof_level"):
        levels = np.concatenate(
            [np.asarray(layer.column(blocks.field(role)), dtype=np.float64) for _, layer in sheets]
        )
        assert not np.isnan(levels[solid]).any()

    # And every geometry decodes: the real-FGDB half of the GPKG round-trip.
    for _, layer in sheets:
        _, parts = gdb.polygons(layer)
        assert len(parts) >= len(layer)
        for rings in parts:
            for ring in rings:
                assert len(ring) >= 4
                assert np.isfinite(ring).all()


class TestPaintParks:
    """`paint_parks`: vertices in a park turn grass, the rest keep their colour."""

    def test_only_the_vertices_in_the_park_change(self) -> None:
        from shapely.geometry import box as plan_box

        mesh = soup(
            [[(0.0, 4.0, 0.0), (10.0, 4.0, 0.0), (0.0, 4.0, 10.0)]],
            name="ground",
            colour=(129, 123, 111, 255),
        )
        before = np.array(mesh.colours)
        painted, count = paint_parks(mesh, plan_box(-1.0, -1.0, 5.0, 5.0), (65, 98, 39))
        assert count == 1
        assert painted.colours[0].tolist() == [65, 98, 39, 255]
        assert (painted.colours[1:] == before[1:]).all()
        assert (painted.positions == mesh.positions).all()

    def test_no_park_is_the_same_mesh(self) -> None:
        from shapely.geometry import Polygon as Plan

        mesh = soup(
            [[(0.0, 4.0, 0.0), (10.0, 4.0, 0.0), (0.0, 4.0, 10.0)]],
            name="g",
            colour=(129, 123, 111, 255),
        )
        same, count = paint_parks(mesh, Plan(), (65, 98, 39))
        assert count == 0 and same is mesh


class TestCutBands:
    """`Q197`'s cutter on one wall, where every number can be read by eye."""

    @staticmethod
    def wall(ordinal: float = 0.0) -> MeshData:
        """A 10 m x 20 m wall as two triangles, `TEXCOORD_0.y` its height."""
        positions = np.array([[0, 0, 0], [10, 0, 0], [10, 20, 0], [0, 20, 0]], dtype=np.float64)
        return MeshData(
            name="t",
            positions=positions,
            normals=np.tile(np.array([0, 0, 1], dtype=np.float32), (4, 1)),
            triangles=np.array([[0, 1, 2], [0, 2, 3]], dtype=np.uint32),
            colours=np.full((4, 4), 200, dtype=np.uint8),
            uvs=positions[:, :2].astype(np.float32),
            uv2=np.column_stack([np.zeros(4), np.full(4, ordinal)]).astype(np.float32),
        )

    PALETTE = np.array([[255, 0, 0, 9], [0, 255, 0, 9], [0, 0, 255, 9]], dtype=np.uint8)

    @staticmethod
    def area(mesh: MeshData) -> np.ndarray:
        p = mesh.positions[mesh.triangles]
        return 0.5 * np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)

    def test_three_bands_cover_the_wall_exactly(self) -> None:
        cut = cut_bands(self.wall(), band_tables({0: (np.array([5.0, 12.0]), self.PALETTE)}, 1))
        corners = cut.colours[cut.triangles]
        assert (corners == corners[:, :1]).all()
        up = cut.uvs[cut.triangles, 1].mean(axis=1)
        band = (up[:, None] >= [5.0, 12.0]).sum(axis=1)
        assert (corners[:, 0] == self.PALETTE[band]).all()
        area = self.area(cut)
        assert area.sum() == pytest.approx(200.0)
        assert [area[band == b].sum() for b in range(3)] == pytest.approx([50.0, 70.0, 80.0])

    def test_an_object_with_no_bands_is_untouched(self) -> None:
        wall = self.wall(ordinal=1.0)
        assert cut_bands(wall, band_tables({0: (np.array([5.0]), self.PALETTE[:2])}, 2)) is wall

    def test_a_triangle_shared_with_another_object_is_not_cut(self) -> None:
        """A seam triangle `collapse` stitched across two buildings: cut, its
        corners would interpolate an ordinal that names neither."""
        wall = self.wall()
        wall.uv2[2, 1] = 1.0
        cut = cut_bands(wall, band_tables({0: (np.array([5.0]), self.PALETTE[:2])}, 2))
        assert set(np.unique(cut.uv2[:, 1])) == {0.0, 1.0}
        assert len(cut.triangles) == 2

    def test_a_cut_through_a_vertex_leaves_no_sliver(self) -> None:
        cut = cut_bands(self.wall(), band_tables({0: (np.array([20.0]), self.PALETTE[:2])}, 1))
        assert (self.area(cut) > 0.0).all()
        assert len({tuple(c) for c in cut.colours[:, :3]}) == 1


class TestShipLine:
    """A podium band is drawn only at the line the build ships (`Q195`, `Q197`)."""

    BANDS = Banding(cuts_mpd=(10.0, 30.0), hues=((5.0, 0.0), (0.0, 5.0), None))

    def test_the_same_line_keeps_the_podium(self) -> None:
        assert _ship_line(self.BANDS, 30.0 + PODIUM_STEP_M / 4) == self.BANDS

    @pytest.mark.parametrize("line", [None, 31.0])
    def test_another_line_or_none_draws_the_podium_as_the_tower(self, line) -> None:
        assert _ship_line(self.BANDS, line) == Banding((10.0,), ((5.0, 0.0), None))

    def test_nothing_left_is_none(self) -> None:
        podium_only = Banding(cuts_mpd=(10.0, 30.0), hues=(None, (0.0, 5.0), None))
        assert _ship_line(podium_only, None) is None

    def test_a_street_band_keeps_its_lightness_without_its_podium(self) -> None:
        lit = Banding(cuts_mpd=(10.0, 30.0), hues=(None, None, None), lifts=(-8.0, 0.0, 0.0))
        assert _ship_line(lit, None) == Banding((10.0,), (None, None), (-8.0,))
