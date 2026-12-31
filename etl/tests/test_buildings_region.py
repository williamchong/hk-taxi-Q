"""Building tests: a region built end to end.

The tiles a region writes, the landmarks it leaves out and the ground under
each tile. `test_buildings.py` holds the fixture these build on and the unit
tests.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from pipeline.buildings import (
    BUILDINGS_MANIFEST_NAME,
    BUILDINGS_MANIFEST_SCHEMA,
    COLLISION_TIER,
    HUE_SOURCE_ID,
    PODIUM_NO_LINE,
    Grid,
    _tile_ground,
    along_m,
    assign,
    build_region,
    collider_name,
    game_offset,
    occluder_name,
    podium_code,
)
from pipeline.config import (
    BuildingStyle,
    Landmark,
    SurfaceClass,
)
from pipeline.gltf import MeshData, read_glb, read_render
from pipeline.mesh import collapse
from tests.helpers import (
    covered,
    soup,
    style,
    write_basemap,
)
from tests.test_buildings import Fixture, _to_source

# --------------------------------------------------------------------------
# End to end
# --------------------------------------------------------------------------


class TestBuildRegion:
    def buildings(self) -> list[Fixture]:
        return [
            Fixture("B0001", "BUILDING", 75.0, 75.0, 10.0),  # tile 0,0 — low band
            Fixture("B0002", "BUILDING", 90.0, 90.0, 90.0),  # tile 0,0 — tall band
            Fixture("B0003", "BUILDING", 400.0, 300.0, 40.0),  # tile 2,2
            Fixture("I0001", "INFRASTRUCTURE", 410.0, 310.0, 8.0),  # tile 2,2
            Fixture("B0009", "BUILDING", -900.0, 300.0, 40.0),  # outside the region
        ]

    def build(
        self,
        hong_kong,
        sources,
        tmp_path: Path,
        fixtures: list[Fixture] | None = None,
        out: str = "out",
        water: list[list[float]] | None = None,
        parks: list[list[float]] | None = None,
        shoreline: dict[str, list[list[float]]] | None = None,
    ):
        """One end-to-end run. `fixtures` overrides the default set, `hong_kong`
        takes any city so a test can vary the config, and `out` separates two
        runs in one test — without it the second silently overwrites the first's
        GLBs under the same tmp_path. `water` and `parks` are the basemap's sea
        and open space, none by default: the stage reads that document before
        it tiles."""
        write_basemap(tmp_path / out, hong_kong, "wan_chai", water, parks, shoreline=shoreline)
        return build_region(
            hong_kong,
            "wan_chai",
            sources_root=sources(self.buildings() if fixtures is None else fixtures),
            out_root=tmp_path / out,
        )

    def tile(self, report, tile_id: str):
        """One tile of a report, by id."""
        return {output.id: output for output in report.tiles}[tile_id]

    def test_it_writes_a_tile_per_occupied_cell(self, hong_kong, sources, tmp_path) -> None:
        report = self.build(hong_kong, sources, tmp_path)
        assert [tile.id for tile in report.tiles] == ["t_00_00", "t_02_02"]
        assert report.read == 5
        assert report.clipped == 1

    def test_every_lod_tier_is_written(self, hong_kong, sources, tmp_path) -> None:
        report = self.build(hong_kong, sources, tmp_path)
        out = tmp_path / "out" / "wan_chai"
        for tile in report.tiles:
            assert [Path(lod.path).name for lod in tile.lods] == [
                f"{tile.id}_lod{level}.glb"
                for level in range(len(hong_kong.buildings.lod_cell_sizes_m))
            ]
            for lod in tile.lods:
                assert (out / lod.path).exists()

    def test_only_the_finest_tier_carries_the_collider(self, hong_kong, sources, tmp_path) -> None:
        """The `-colonly` primitive is what Godot's importer turns into a static
        trimesh (`P5-12`), so the name *is* the collision contract — and the
        render primitive carries no `-col` at any tier, so nothing drawn
        collides on its own.

        Asserted here as well as in `game/tools/verify_tiles.gd` because the two
        run in different places: `Q17` records that CI runs `tools/check.sh`
        without the generated-asset verifiers, so on a pull request this test is
        the only thing standing between a rename and a city the car drives
        through. Both directions, because a collider that spread to every tier
        would still pass a present-on-tier-0 check while paying for one in the
        bundle for geometry 300 m away.
        """
        self.build(hong_kong, sources, tmp_path)
        tiles = tmp_path / "out" / "wan_chai" / "tiles"
        levels = range(len(hong_kong.buildings.lod_cell_sizes_m))

        for level in levels:
            meshes = read_glb(tiles / f"t_00_00_lod{level}.glb")
            expected = ["t_00_00"]
            if level == COLLISION_TIER:
                expected.append(collider_name("t_00_00"))
            if level in hong_kong.buildings.occluder_tiers():
                expected.append(occluder_name("t_00_00"))
            assert [mesh.name for mesh in meshes] == expected
            assert [mesh.name for mesh in read_render(tiles / f"t_00_00_lod{level}.glb")] == [
                "t_00_00"
            ]

    def test_the_occluder_rides_in_every_tier_and_is_the_stated_tier_s_classes(
        self, hong_kong, sources, tmp_path
    ) -> None:
        """`P5-13`: the same `-occonly` primitive in every tier file the policy
        names — the streamer swaps whole tier scenes — built from
        `occluder_classes` alone at that tier's `occluder_cell_m` entry, so the
        ground is not in it, and at the fixture's cell it is the coarsest
        tier's own building geometry. Bare like the collider: marker only, row
        zero, no colour, no UV, no table."""
        style = hong_kong.buildings
        assert style.terrain_class not in style.occluder_classes
        coarsest = len(style.lod_cell_sizes_m) - 1
        assert style.occluder_tiers() == tuple(range(len(style.lod_cell_sizes_m)))
        for class_id in style.occluder_classes:
            assert style.occluder_cell_size_m(class_id, coarsest) == style.cell_size_m(
                class_id, coarsest
            )
        report = self.build(hong_kong, sources, tmp_path, self.ground())
        out = tmp_path / "out" / "wan_chai"
        tile = self.tile(report, "t_00_00")
        assert all(lod.occluder for lod in tile.lods)
        occluders = [read_glb(out / lod.path)[-1] for lod in tile.lods]
        for occluder, lod in zip(occluders, tile.lods, strict=True):
            assert occluder.name == occluder_name("t_00_00")
            assert np.array_equal(occluder.positions, occluders[0].positions)
            assert lod.occluder_triangles == occluder.triangle_count
            assert lod.occluder_vertices == len(occluder.positions)
            assert occluder.colours is None and occluder.uvs is None and occluder.extras is None
            assert occluder.uv2 is not None and not occluder.uv2[:, 1].any()
        markers = set(np.floor(occluders[0].uv2[:, 0]).astype(int).tolist())
        assert int(SurfaceClass.GROUND) not in markers
        # The coarsest tier's own building geometry, and not the finest's.
        coarsest_tier = read_render(out / tile.lods[coarsest].path)[0]
        drawn = np.floor(coarsest_tier.uv2[:, 0]).astype(int) != int(SurfaceClass.GROUND)
        assert len(occluders[0].positions) == int(drawn.sum())
        assert len(occluders[0].positions) < len(read_render(out / tile.lods[0].path)[0].positions)

    def test_a_coarser_occluder_cell_ships_fewer_vertices(
        self, hong_kong, sources, tmp_path
    ) -> None:
        """The occluder's cell is its own: coarsen it and the render tiers do
        not move while the `-occonly` primitive does — what `docs/ARCHITECTURE.md`'s
        sweep priced."""
        shipped = hong_kong.buildings
        self.build(hong_kong, sources, tmp_path)
        coarser = replace(
            hong_kong,
            buildings=replace(
                shipped,
                occluder_cell_m=tuple(30.0 for _ in shipped.occluder_cell_m),
                class_occluder_cell_m={},
            ),
        )
        self.build(coarser, sources, tmp_path, out="coarse")
        fine = read_glb(tmp_path / "out" / "wan_chai" / "tiles" / "t_00_00_lod0.glb")
        coarse = read_glb(tmp_path / "coarse" / "wan_chai" / "tiles" / "t_00_00_lod0.glb")
        assert np.array_equal(fine[0].positions, coarse[0].positions)
        assert len(coarse[-1].positions) < len(fine[-1].positions)

    def test_a_tier_whose_policy_names_no_cell_ships_no_occluder(
        self, hong_kong, sources, tmp_path
    ) -> None:
        """`P5-17` (`Q122`): the occluder is per tier. `[cell, None]` writes it
        beside the finest tier only and says so per tier in the manifest —
        `verify_tiles.gd` asks exactly there — and `[None, None]` is a bundle
        with none, the web cut's. The render tiers do not move either way."""
        shipped = hong_kong.buildings
        two_tier = replace(
            hong_kong,
            buildings=replace(
                shipped,
                lod_cell_sizes_m=(0.0, 5.0),
                class_lod_cell_sizes_m={},
                occluder_cell_m=(5.0, 5.0),
                class_occluder_cell_m={},
            ),
        )
        both = self.build(two_tier, sources, tmp_path, self.ground(), out="both")
        near_only = replace(
            two_tier,
            buildings=replace(two_tier.buildings, occluder_cell_m=(5.0, None)),
        )
        near = self.build(near_only, sources, tmp_path, self.ground(), out="near")
        none_at_all = replace(
            two_tier,
            buildings=replace(two_tier.buildings, occluder_cell_m=(None, None)),
        )
        bare = self.build(none_at_all, sources, tmp_path, self.ground(), out="bare")

        assert [lod.occluder for lod in self.tile(both, "t_00_00").lods] == [True, True]
        assert [lod.occluder for lod in self.tile(near, "t_00_00").lods] == [True, False]
        assert [lod.occluder for lod in self.tile(bare, "t_00_00").lods] == [False, False]
        for level in (0, 1):
            file = f"t_00_00_lod{level}.glb"
            with_both = read_glb(tmp_path / "both" / "wan_chai" / "tiles" / file)
            with_near = read_glb(tmp_path / "near" / "wan_chai" / "tiles" / file)
            with_none = read_glb(tmp_path / "bare" / "wan_chai" / "tiles" / file)
            # The render tier is untouched by the policy.
            assert np.array_equal(with_both[0].positions, with_near[0].positions)
            assert np.array_equal(with_both[0].positions, with_none[0].positions)
            assert with_both[-1].name == occluder_name("t_00_00")
            assert not any(mesh.name == occluder_name("t_00_00") for mesh in with_none)
            near_names = [mesh.name for mesh in with_near]
            assert (occluder_name("t_00_00") in near_names) == (level == 0)
        near_lods = self.tile(near, "t_00_00").lods
        assert near_lods[0].occluder_triangles > 0 and near_lods[1].occluder_triangles == 0
        # A near-only occluder is byte-for-byte the both-tier one on the tier it keeps.
        assert np.array_equal(
            read_glb(tmp_path / "both" / "wan_chai" / "tiles" / "t_00_00_lod0.glb")[-1].positions,
            read_glb(tmp_path / "near" / "wan_chai" / "tiles" / "t_00_00_lod0.glb")[-1].positions,
        )

    def test_a_tile_of_bare_ground_carries_no_occluder(self, hong_kong, sources, tmp_path) -> None:
        """A square with nothing of an occluder class ships no `-occonly`
        primitive and says so in the manifest, which is what lets
        `verify_tiles.gd` refuse an occluder that went missing elsewhere."""
        # One building in tile (0, 0) under a patch of ground wide enough to
        # reach tile (1, 0), where nothing stands.
        fixtures = [
            Fixture("B0100", "BUILDING", 75.0, 75.0, 60.0),
            Fixture(
                "G0100", "TERRAIN(TB)", 150.0, 75.0, height=0.5, footprint=280.0, textured=True
            ),
        ]
        report = self.build(hong_kong, sources, tmp_path, fixtures)
        bare = [tile for tile in report.tiles if not any(lod.occluder for lod in tile.lods)]
        assert "t_01_00" in {tile.id for tile in bare}
        assert all(lod.occluder for lod in self.tile(report, "t_00_00").lods)
        out = tmp_path / "out" / "wan_chai"
        for tile in bare:
            for lod in tile.lods:
                meshes = read_glb(out / lod.path)
                assert not any(mesh.name == occluder_name(tile.id) for mesh in meshes)
                assert lod.occluder_triangles == 0

    def test_the_collider_carries_the_marker_and_nothing_else(
        self, hong_kong, sources, tmp_path
    ) -> None:
        """Positions, normals, triangles and `TEXCOORD_1` — the last so the
        carve can tell a viaduct from a wall when it cuts the collider beside
        the render tier. No colour, no `TEXCOORD_0`, no object table and no
        material: the importer removes the mesh, so anything else is PCK bytes
        nothing reads."""
        self.build(hong_kong, sources, tmp_path)
        _, collider, _ = read_glb(tmp_path / "out" / "wan_chai" / "tiles" / "t_00_00_lod0.glb")
        assert collider.colours is None and collider.uvs is None
        assert collider.extras is None and collider.texture is None
        assert collider.uv2 is not None
        assert set(np.floor(collider.uv2[:, 0]).astype(int)) <= {int(m) for m in SurfaceClass}
        # No object row: the collider never passes through `_identify`, so a
        # non-zero here would be a region ordinal indexing no table.
        assert not collider.uv2[:, 1].any()

    def test_the_collider_is_the_finest_tier_at_the_same_cell(
        self, hong_kong, sources, tmp_path
    ) -> None:
        """The shipped config states the collision cell equal to the finest
        tier's, per class, so the collider is the same triangles that tier
        draws — which is what keeps a drive timeline reproducible across
        `P5-12`. Equality is by value and not by construction: at a coarser
        stated cell the two diverge, and that is the seam this task opens."""
        shipped = hong_kong.buildings
        for class_id in shipped.classes:
            assert shipped.collision_cell_size_m(class_id) == shipped.cell_size_m(class_id, 0)
        self.build(hong_kong, sources, tmp_path)
        tier, collider, _ = read_glb(tmp_path / "out" / "wan_chai" / "tiles" / "t_00_00_lod0.glb")
        assert np.array_equal(collider.positions, tier.positions)
        assert np.array_equal(collider.triangles, tier.triangles)

        # A cell wider than the fixture boxes, so their corners cluster and
        # the collider stops being the tier it stands beside.
        coarser = replace(
            hong_kong,
            buildings=replace(shipped, collision_cell_m=30.0, class_collision_cell_m={}),
        )
        self.build(coarser, sources, tmp_path, out="coarse")
        tier, collider, _ = read_glb(
            tmp_path / "coarse" / "wan_chai" / "tiles" / "t_00_00_lod0.glb"
        )
        assert len(collider.positions) < len(tier.positions)

    def test_the_manifest_counts_the_collider_apart(self, hong_kong, sources, tmp_path) -> None:
        """`triangles` is what is drawn; the collider has its own two counters,
        zero on every tier that carries none, so a reader summing them cannot
        report a wall twice."""
        report = self.build(hong_kong, sources, tmp_path)
        lods = self.tile(report, "t_00_00").lods
        tier, collider, _ = read_glb(tmp_path / "out" / "wan_chai" / lods[0].path)
        assert lods[0].triangles == tier.triangle_count
        assert lods[0].collision_triangles == collider.triangle_count
        assert lods[0].collision_vertices == len(collider.positions)
        for lod in lods[1:]:
            assert lod.collision_triangles == 0 and lod.collision_vertices == 0

    def test_a_tile_is_one_mesh_and_so_one_draw_call(self, hong_kong, sources, tmp_path) -> None:
        """`P1-2` accepts under three draw calls per tile. Merging every
        building into one primitive is how the untextured dataset pays off.
        The collider beside it is not a draw call: the importer removes its
        mesh (`P5-12`)."""
        self.build(hong_kong, sources, tmp_path)
        path = tmp_path / "out" / "wan_chai" / "tiles" / "t_00_00_lod0.glb"
        assert len(read_render(path)) == 1

    def test_tiles_carry_vertex_colours_and_no_texture(self, hong_kong, sources, tmp_path) -> None:
        self.build(hong_kong, sources, tmp_path)
        [tile] = read_render(tmp_path / "out" / "wan_chai" / "tiles" / "t_00_00_lod0.glb")
        assert tile.colours is not None
        assert tile.texture is None

    def test_a_podium_line_rides_alpha_through_every_tier(
        self, hong_kong, sources, tmp_path
    ) -> None:
        """`Q195`: a data line on the tall building reaches every shipped vertex
        of it as `COLOR_0.a`, in its own base's frame, through the collapse; the
        low building, whose block is the whole building, ships the old 255."""
        # Two stems: `stem` drops the variant suffix, so the default set's
        # B0001 and B0002 are one building to it.
        fixtures = [
            Fixture("B1000100", "BUILDING", 75.0, 75.0, 10.0),
            Fixture("B2000200", "BUILDING", 90.0, 90.0, 90.0),
        ]
        # Where the fixtures' base sits in mPD, from a run without lines.
        self.build(hong_kong, sources, tmp_path, fixtures=fixtures, out="probe")
        [probe] = read_render(tmp_path / "probe" / "wan_chai" / "tiles" / "t_00_00_lod0.glb")
        row = next(r for r in probe.extras["objects"] if r["id"] == "B20002")
        base_mpd = row["aabb"][0][1] - game_offset(hong_kong.game_transform("wan_chai"))[1]
        rows = {
            "B20002": {"base_mpd": base_mpd, "boundary_m": 30.0, "top_mpd": base_mpd + 90.0},
            "B10001": {"base_mpd": base_mpd, "boundary_m": 6.0, "top_mpd": base_mpd + 10.0},
        }
        out = tmp_path / "lined"
        write_basemap(out, hong_kong, "wan_chai", podiums=rows)
        report = build_region(hong_kong, "wan_chai", sources_root=sources(fixtures), out_root=out)
        assert report.podium_lines == {"B20002"}
        tiles = out / "wan_chai" / "tiles"
        for level in range(len(hong_kong.buildings.lod_cell_sizes_m)):
            [tile] = read_render(tiles / f"t_00_00_lod{level}.glb")
            ids = np.array([r["id"] for r in tile.extras["objects"]])
            owner = ids[np.rint(tile.uv2[:, 1]).astype(int)]
            assert (owner == "B20002").any()
            assert (tile.colours[owner == "B20002", 3] == podium_code(30.0)).all()
            assert (tile.colours[owner != "B20002", 3] == PODIUM_NO_LINE).all()

    def test_colour_bands_survive_every_tier_with_sharp_edges(
        self, hong_kong, sources, tmp_path
    ) -> None:
        """`Q197`: a surveyed street band and podium reach every shipped tier of
        the tall building as their own colours, cut exactly at the survey's
        heights — no triangle carries two colours or crosses a cut — while the
        short building, banded by nobody, stays one colour."""
        fixtures = [
            Fixture("B1000100", "BUILDING", 75.0, 75.0, 10.0),
            Fixture("B2000200", "BUILDING", 90.0, 90.0, 90.0),
        ]
        self.build(hong_kong, sources, tmp_path, fixtures=fixtures, out="probe")
        [probe] = read_render(tmp_path / "probe" / "wan_chai" / "tiles" / "t_00_00_lod0.glb")
        row = next(r for r in probe.extras["objects"] if r["id"] == "B20002")
        base_mpd = row["aabb"][0][1] - game_offset(hong_kong.game_transform("wan_chai"))[1]
        out = tmp_path / "banded"
        write_basemap(
            out,
            hong_kong,
            "wan_chai",
            podiums={
                "B20002": {"base_mpd": base_mpd, "boundary_m": 30.0, "top_mpd": base_mpd + 90.0}
            },
        )
        root = sources(fixtures)
        survey = root / HUE_SOURCE_ID / hong_kong.buildings.facade_hue_source
        survey.parent.mkdir(parents=True, exist_ok=True)
        tower = {"lab": [60.0, 0.0, 0.0], "vegetation": 0.0}
        survey.write_text(
            json.dumps(
                {
                    "B10001": tower,
                    "B20002": {
                        **tower,
                        "bands": {
                            "cuts_mpd": [base_mpd + 5.0, base_mpd + 30.0],
                            "lab": [[60.0, 12.0, 0.0], [60.0, 0.0, 12.0], [60.0, 0.0, 0.0]],
                            "noise": [0.0, 0.0, 0.0],
                            "noise_l": [0.0, 0.0, 0.0],
                        },
                    },
                }
            )
        )
        report = build_region(hong_kong, "wan_chai", sources_root=root, out_root=out)
        assert report.banded == {"B20002"} and not report.band_line_stale
        # The survey's reach is counted per class: both placed stems asked,
        # both with a row.
        both = {"BUILDING": {"B10001", "B20002"}}
        assert report.hue_asked == both and report.hue_surveyed == both
        tiles = out / "wan_chai" / "tiles"
        for level in range(len(hong_kong.buildings.lod_cell_sizes_m)):
            [tile] = read_render(tiles / f"t_00_00_lod{level}.glb")
            ids = np.array([r["id"] for r in tile.extras["objects"]])
            owner = ids[np.rint(tile.uv2[:, 1]).astype(int)]
            short = tile.colours[owner == "B10001"]
            assert len(np.unique(short, axis=0)) == 1
            tall = tile.triangles[owner[tile.triangles[:, 0]] == "B20002"]
            colours = tile.colours[tall]
            assert (colours == colours[:, :1]).all(), "a triangle carries one colour"
            up = tile.uvs[tall, 1]
            for cut in (5.0, 30.0):
                assert not ((up.min(axis=1) < cut - 1e-3) & (up.max(axis=1) > cut + 1e-3)).any()
            band = (up.mean(axis=1)[:, None] >= [5.0, 30.0]).sum(axis=1)
            shades = [np.unique(colours[band == b, 0], axis=0) for b in range(3)]
            assert all(len(shade) == 1 for shade in shades), f"lod{level}: one colour per band"
            assert len({tuple(shade[0]) for shade in shades}) == 3

    def test_tiles_ship_the_identity_channel_and_its_table(
        self, hong_kong, sources, tmp_path
    ) -> None:
        """`P5-11`: every tier carries `TEXCOORD_1` — marker + phase in `x`, the
        object row in `y` — and an `extras` object table the rows index. `Q102`
        removed the channel rather than ship a sentinel; this payload has none,
        which is what makes shipping it honest again. And `TEXCOORD_0.x` is
        the along-coordinate of the *shipped* vertex — recomputed here from
        the tier's own positions and normals, it must match exactly."""
        self.build(hong_kong, sources, tmp_path)
        tiles = tmp_path / "out" / "wan_chai" / "tiles"
        for level in range(len(hong_kong.buildings.lod_cell_sizes_m)):
            [tile] = read_render(tiles / f"t_00_00_lod{level}.glb")
            assert tile.uv2 is not None and tile.uvs is not None
            assert tile.extras is not None
            rows = tile.extras["objects"]
            assert rows, "a tier with vertices names at least one object"
            ordinal = tile.uv2[:, 1]
            assert (ordinal == np.rint(ordinal)).all()
            assert ordinal.min() >= 0 and ordinal.max() < len(rows)
            assert set(np.floor(tile.uv2[:, 0]).astype(int)) <= {int(m) for m in SurfaceClass}
            assert np.array_equal(tile.uvs[:, 0], along_m(tile.positions, tile.normals))
            for row in rows:
                assert set(row) == {"id", "class", "aabb"}
            # Every vertex stands in the source box of the row it names, within
            # a cell of decimation.
            slack = max(hong_kong.buildings.lod_cell_sizes_m)
            for index, row in enumerate(rows):
                points = tile.positions[ordinal == index]
                low, high = (np.array(corner) for corner in row["aabb"])
                assert (points >= low - slack).all() and (points <= high + slack).all()

    def test_both_height_bands_survive_the_merge(self, hong_kong, sources, tmp_path) -> None:
        """Two boxes in one tile, 10 m and 90 m, so two different bands. Merging
        into one primitive is what makes the tile one draw call — and the thing
        it must not cost is per-building colour."""
        self.build(hong_kong, sources, tmp_path)
        [tile] = read_render(tmp_path / "out" / "wan_chai" / "tiles" / "t_00_00_lod0.glb")
        assert len(set(map(tuple, tile.colours))) == 2

    def test_geometry_lands_in_the_region(self, hong_kong, sources, tmp_path) -> None:
        report = self.build(hong_kong, sources, tmp_path)
        (low, high) = report.tiles[0].aabb
        # B0001 is a 20 m box centred on game (75, 75).
        assert low[0] == pytest.approx(65.0, abs=1.0)
        assert high[2] == pytest.approx(100.0, abs=1.0)

    def test_coarser_tiers_hold_less_geometry(self, hong_kong, sources, tmp_path) -> None:
        report = self.build(hong_kong, sources, tmp_path)
        for tile in report.tiles:
            counts = [lod.triangles for lod in tile.lods]
            assert counts == sorted(counts, reverse=True)

    def test_a_tile_of_only_tiny_objects_does_not_kill_the_run(
        self, hong_kong, sources, tmp_path
    ) -> None:
        """A 1.5 m cube alone in a tile vanishes at 4 m cells. Correct for a sign
        gantry seen from 400 m; taking the whole region's build down with it,
        after 100 GLBs are already on disk, is not.

        Placed to sit *wholly inside* one 4 m cell, because that is the condition
        — a sub-cell object straddling a boundary keeps two clusters per axis and
        survives. Which makes this a latent failure that depends on absolute
        position, and so can appear the next time the region bounds move.
        """
        gantry = Fixture("B0100", "BUILDING", 1402.0, 802.0, height=1.5, footprint=1.5)
        report = self.build(hong_kong, sources, tmp_path, [*self.buildings(), gantry])

        tiers = len(hong_kong.buildings.lod_cell_sizes_m)
        assert len(self.tile(report, "t_09_05").lods) < tiers
        assert len(self.tile(report, "t_00_00").lods) == tiers

    def thin_deck(self) -> list[Fixture]:
        """A building next to an elevated deck, in one tile.

        The deck is 0.8 m thick and 30 m across — thinner than the 1.5 m cell
        that decimates a building, and that is the whole failure `P2-1` saw on
        screen: cluster a deck at a cell thicker than itself and its top surface
        merges into its bottom one, leaving a flat sliver where a flyover was.
        """
        return [
            Fixture("B0100", "BUILDING", 75.0, 75.0, 60.0),
            Fixture("I0100", "INFRASTRUCTURE", 100.0, 100.0, 0.8, footprint=30.0),
        ]

    def test_the_override_keeps_a_thin_structure_the_building_cell_would_flatten(
        self, hong_kong, sources, tmp_path
    ) -> None:
        """The deck is thinner than the cell that decimates a building, so
        without a per-class cell its top surface clusters into its bottom one
        and it collapses to a flat sliver.

        Asserted as a comparison between two builds of the same geometry rather
        than between two tiers of one build, and **across all tiers rather than
        at one index**: which tier shows the difference depends on the table,
        since a tier whose building cell already matches its override loses
        nothing either way. The claim is that the override never costs geometry
        and somewhere gains it, and that holds whatever the table says.
        """
        kept = self.build(hong_kong, sources, tmp_path, self.thin_deck(), out="kept")
        lost = self.build(
            replace(hong_kong, buildings=replace(hong_kong.buildings, class_lod_cell_sizes_m={})),
            sources,
            tmp_path,
            self.thin_deck(),
            out="lost",
        )

        with_override = [lod.triangles for lod in self.tile(kept, "t_00_00").lods]
        without = [lod.triangles for lod in self.tile(lost, "t_00_00").lods]
        assert all(a >= b for a, b in zip(with_override, without, strict=True))
        assert any(a > b for a, b in zip(with_override, without, strict=True))

    def ground(self) -> list[Fixture]:
        """A building and a patch of the textured ground beneath it, in one tile.

        Flat, wide and textured, which is the shape the LandsD terrain ships in
        and the shape `P3-10` has to get through a pipeline specified to emit no
        textures at all.
        """
        return [
            Fixture("B0100", "BUILDING", 75.0, 75.0, 60.0),
            Fixture(
                "G0100",
                "TERRAIN(TB)",
                75.0,
                75.0,
                height=0.5,
                footprint=100.0,
                textured=True,
            ),
        ]

    def test_the_textured_ground_ships_untextured(self, hong_kong, sources, tmp_path) -> None:
        """The invariant `P1-2` kept the terrain out of `classes` to protect, now
        that `P3-10` has put it in.

        Not a formality: `merge` refuses a textured mesh outright, so a
        regression here fails the build rather than shipping a JPEG — which is
        why this asserts the *tile* is clean rather than asserting `_ground` was
        called.

        ⚠️ **The absent texture is what is asserted, not absent UVs.** This read
        `uvs is None` until `P3-7`, where the two stopped being the same
        question: a tile now ships `TEXCOORD_0` deliberately, as a shader payload
        with no image behind it. Keeping the old assertion would have made the
        source orthophoto's own UVs indistinguishable from ours — which is the
        regression this test exists to catch."""
        report = self.build(hong_kong, sources, tmp_path, self.ground())

        out = tmp_path / "out" / "wan_chai"
        for lod in self.tile(report, "t_00_00").lods:
            meshes = read_render(out / lod.path)
            assert len(meshes) == 1
            assert meshes[0].texture is None
            assert meshes[0].colours is not None
            # The source's UVs index an orthophoto and run 0-1 across a sheet.
            # Ours are metres along and above a base, and the marker rides in
            # `TEXCOORD_1.x` (`P5-11`), so the ground's marker is exactly
            # `GROUND` — a value the source could not produce.
            assert meshes[0].uvs is not None and meshes[0].uv2 is not None
            markers = set(np.unique(np.floor(meshes[0].uv2[:, 0])).tolist())
            assert float(SurfaceClass.GROUND) in markers
            assert markers <= {float(member) for member in SurfaceClass}

    def test_a_tile_holding_only_ground_is_still_written(
        self, hong_kong, sources, tmp_path
    ) -> None:
        """The ground no longer travels in `buckets`, so the write loop iterates
        the union of two dicts. Taking `buckets` alone would drop exactly this
        square — and the region has one: it gained its 66th tile when `P3-10`
        put ground in corners no building reaches."""
        report = self.build(
            hong_kong,
            sources,
            tmp_path,
            [
                Fixture("B0300", "BUILDING", 75.0, 75.0, 40.0),
                Fixture("G0300", "TERRAIN(TB)", 400.0, 300.0, 0.5, footprint=60.0, textured=True),
            ],
        )
        assert [tile.id for tile in report.tiles] == ["t_00_00", "t_02_02"]

    def test_ground_meshes_are_still_counted_as_read(self, hong_kong, sources, tmp_path) -> None:
        """`read` and `clipped` are the wrong-bounds diagnostic — a `read` of
        zero, or a `clipped` equal to it, is the failure they exist for. Routing
        the ground past the buckets must not route it past the tally."""
        report = self.build(hong_kong, sources, tmp_path, self.ground())
        assert report.read == len(self.ground())

    def test_the_ground_is_sunk_and_the_buildings_are_not(
        self, hong_kong, sources, tmp_path
    ) -> None:
        """`roads.py` lays the level-0 carriageway at `terrain + 0.0`, so ground
        drawn where it was sampled is coplanar with the road by construction.

        Measured as a difference between two builds of the same fixtures rather
        than against an absolute height: the fixture's own elevation, the game
        transform and the LOD cell all move the number, and none of them is what
        this is about. Only the ground moves, and it moves by the sink.
        """
        sunk = self.build(hong_kong, sources, tmp_path, self.ground(), out="sunk")
        flat = self.build(
            replace(hong_kong, buildings=replace(hong_kong.buildings, ground_sink_m=0.0)),
            sources,
            tmp_path,
            self.ground(),
            out="flat",
        )

        sink = hong_kong.buildings.ground_sink_m
        assert sink > 0.0
        # The ground is the lowest thing in the tile and the building the
        # tallest, so the box's floor tracks the ground and its ceiling the
        # building — which is what makes "only the ground moved" visible in an
        # AABB without reading the meshes apart.
        (low_sunk, high_sunk), (low_flat, high_flat) = (
            self.tile(report, "t_00_00").aabb for report in (sunk, flat)
        )
        assert low_sunk[1] == pytest.approx(low_flat[1] - sink)
        assert high_sunk[1] == pytest.approx(high_flat[1])

    def test_the_ground_under_the_sea_drops_to_the_seabed(
        self, hong_kong, sources, tmp_path
    ) -> None:
        """The world's water (2026-09-25): the basemap's sea is read before the
        tiles are cut, and the ground inside it lands at `seabed_m` — under the
        water plane, where the sheets' own terrain (1.1-4.2 m over the harbour)
        would show through it. The building stands where it was.

        And since `P3-101` the ground is cut along the sea's edge: a built
        shoreline is a face, counted by its length."""
        # Two triangles covering the ground patch's eastern half (x >= 75).
        sea = [[75.0, 0.0, 200.0, 0.0, 200.0, 200.0], [75.0, 0.0, 200.0, 200.0, 75.0, 200.0]]
        wall = {"hard": [[75.0, -10.0, 75.0, 210.0]], "soft": []}
        report = self.build(hong_kong, sources, tmp_path, self.ground(), water=sea, shoreline=wall)
        assert report.sunk > 0
        assert report.quay_triangles > 0
        assert 0.0 < report.quay_m == pytest.approx(report.shore_m)

        manifest = json.loads((tmp_path / "out" / "wan_chai" / BUILDINGS_MANIFEST_NAME).read_text())
        assert manifest["ground_sunk_vertices"] == report.sunk
        assert manifest["ground_quay_m"] == pytest.approx(report.quay_m, abs=0.1)
        assert manifest["ground_quay_triangles"] == report.quay_triangles
        low, high = self.tile(report, "t_00_00").aabb
        assert low[1] == pytest.approx(hong_kong.basemap.seabed_m, abs=0.01)
        assert high[1] > hong_kong.basemap.water_level_m

        # The sheet's row holds what the cut made of it: the seabed is under the
        # source's own box, and `verify_tiles.gd` holds every vertex to its row.
        path = tmp_path / "out" / "wan_chai" / self.tile(report, "t_00_00").lods[0].path
        for mesh in read_render(path):
            rows = mesh.extras["objects"]
            for position, ordinal in zip(mesh.positions, mesh.uv2[:, 1], strict=True):
                box_low, box_high = rows[round(float(ordinal))]["aabb"]
                assert (position >= np.array(box_low) - 1e-3).all()
                assert (position <= np.array(box_high) + 1e-3).all()

    def test_the_ground_in_a_park_is_painted_grass(self, hong_kong, sources, tmp_path) -> None:
        """The parks in the world (2026-09-25): the basemap's open space is read
        before the tiles are cut, and the ground inside it ships in
        `park_material`'s colour beside the paving's: the vertices either side
        of the park's edge ship one each."""
        # Two triangles covering the ground patch's eastern half (x >= 75).
        park = [[75.0, 0.0, 200.0, 0.0, 200.0, 200.0], [75.0, 0.0, 200.0, 200.0, 75.0, 200.0]]
        report = self.build(hong_kong, sources, tmp_path, self.ground(), parks=park)
        assert report.greened > 0

        manifest = json.loads((tmp_path / "out" / "wan_chai" / BUILDINGS_MANIFEST_NAME).read_text())
        assert manifest["ground_park_vertices"] == report.greened
        path = tmp_path / "out" / "wan_chai" / self.tile(report, "t_00_00").lods[0].path
        shades = {tuple(row) for mesh in read_render(path) for row in mesh.colours[:, :3].tolist()}
        grass = hong_kong.basemap.park_material.colour
        paving = hong_kong.materials["concrete_paving"].colour
        assert tuple(grass) in shades
        assert tuple(paving) in shades

    def test_the_ground_takes_no_jitter(self, hong_kong, sources, tmp_path) -> None:
        """Jitter is seeded per source mesh, and the ground arrives as a handful
        of sheet-sized meshes rather than one per object — so the setting that
        stops a height band reading as a single mass would instead paint the
        region in as many shades as there are sheets, seams included.

        ⚠️ Asserted as **one shade across every ground vertex**, not as "the base
        colour appears somewhere". The jitter factor is a crc32 seed scaled into
        `[1 - j, 1 + j]`, so for some mesh names it rounds back to the base
        colour anyway — a test looking for the base colour can pass against the
        bug. Two ground meshes wearing two shades is the property that fails.
        """
        two_sheets = [
            Fixture("G0100", "TERRAIN(TB)", 40.0, 40.0, height=0.5, footprint=60.0, textured=True),
            Fixture(
                "G0101", "TERRAIN(TB)", 110.0, 110.0, height=0.5, footprint=60.0, textured=True
            ),
        ]

        def shades(city) -> int:
            report = self.build(city, sources, tmp_path, two_sheets, out=str(id(city)))
            path = tmp_path / str(id(city)) / "wan_chai"
            colours = read_render(path / self.tile(report, "t_00_00").lods[0].path)[0].colours
            return len(np.unique(colours[:, :3], axis=0))

        jittered = replace(
            hong_kong, buildings=replace(hong_kong.buildings, class_colour_jitter={})
        )
        assert shades(hong_kong) == 1
        assert shades(jittered) == 2

    def test_a_mixed_class_tile_is_one_mesh_at_every_tier(
        self, hong_kong, sources, tmp_path
    ) -> None:
        """Collapsing per class and merging afterwards must not cost the tile its
        single primitive — `game/tools/verify_tiles.gd` enforces the same thing
        from the engine side."""
        report = self.build(hong_kong, sources, tmp_path, self.thin_deck())

        out = tmp_path / "out" / "wan_chai"
        for lod in self.tile(report, "t_00_00").lods:
            assert len(read_render(out / lod.path)) == 1

    def test_the_manifest_describes_the_grid(self, hong_kong, sources, tmp_path) -> None:
        self.build(hong_kong, sources, tmp_path)
        manifest = json.loads((tmp_path / "out" / "wan_chai" / BUILDINGS_MANIFEST_NAME).read_text())
        assert manifest["grid"] == {"columns": 11, "rows": 10}
        assert manifest["tile_size_m"] == 150.0
        assert [tile["id"] for tile in manifest["tiles"]] == ["t_00_00", "t_02_02"]

    def test_a_rerun_is_byte_identical(self, hong_kong, sources, tmp_path) -> None:
        """Merge order decides vertex order, so an unstable sheet listing would
        make every tile look changed on every run."""
        root = sources(self.buildings())
        first = tmp_path / "a"
        second = tmp_path / "b"
        write_basemap(first, hong_kong, "wan_chai")
        write_basemap(second, hong_kong, "wan_chai")
        build_region(hong_kong, "wan_chai", sources_root=root, out_root=first)
        build_region(hong_kong, "wan_chai", sources_root=root, out_root=second)

        for path in sorted((first / "wan_chai" / "tiles").glob("*.glb")):
            twin = second / "wan_chai" / "tiles" / path.name
            assert path.read_bytes() == twin.read_bytes()

    def test_a_region_with_nothing_in_it_is_an_error(self, hong_kong, sources, tmp_path) -> None:
        """Exiting 0 with no buildings is the failure this pipeline is most
        exposed to — wrong bounds and a wrong datum both land here."""
        root = sources([Fixture("B0009", "BUILDING", -900.0, 300.0, 40.0)])
        write_basemap(tmp_path / "out", hong_kong, "wan_chai")
        with pytest.raises(ValueError, match="no tiles"):
            build_region(hong_kong, "wan_chai", sources_root=root, out_root=tmp_path / "out")

    def test_a_missing_index_says_how_to_fix_it(self, hong_kong, tmp_path) -> None:
        with pytest.raises(FileNotFoundError, match=r"pipeline\.fetch"):
            build_region(
                hong_kong,
                "wan_chai",
                sources_root=tmp_path / "empty",
                out_root=tmp_path / "out",
            )


class TestLandmarkExclusion:
    """`P3-6`: a stem named by a landmark never reaches a tile.

    Exclusion is tested through the whole stage rather than on a filter
    function, because the failure that matters is downstream: a mesh that
    slips past lands in a merged tile where no assertion can find it by name
    — identity dies at `merge`, which is also why the excluded AABB has to be
    recorded on the way out.
    """

    HERO_HEIGHT = 90.0

    def fixtures(self) -> list[Fixture]:
        return [
            # Distinct stems on purpose: `stem` strips two characters, so the
            # default fixture names (B0001, B0002) share the stem "B00" and a
            # test excluding one would silently exclude the other.
            Fixture("hero_aC0", "BUILDING", 90.0, 90.0, self.HERO_HEIGHT),
            Fixture("keep_bC0", "BUILDING", 75.0, 75.0, 10.0),  # same tile
            # The same stem on the terrain class: ground is never excluded.
            Fixture("hero_aC0", "TERRAIN(TB)", 90.0, 90.0, 0.5, footprint=100.0, textured=True),
        ]

    def hero(self, hong_kong, *stems: str) -> Landmark:
        easting, northing, _ = _to_source(hong_kong, 90.0, 90.0)
        return Landmark(
            id="hero",
            asset="res://assets/authored/landmarks/hero.glb",
            easting=easting,
            northing=northing,
            elevation=0.0,
            rot_y_deg=0.0,
            name_en="Hero",
            name_zh="主角",
            replaces_source_ids=stems or ("hero_a",),
        )

    def build(self, city, sources, tmp_path: Path):
        write_basemap(tmp_path / "out", city, "wan_chai")
        return build_region(
            city,
            "wan_chai",
            sources_root=sources(self.fixtures()),
            out_root=tmp_path / "out",
        )

    def test_the_named_stem_vanishes_and_its_neighbour_stays(
        self, hong_kong, sources, tmp_path
    ) -> None:
        city = replace(hong_kong, landmarks=(self.hero(hong_kong),))
        report = self.build(city, sources, tmp_path)
        # The filter found something — `P3-11`'s filtered-set lesson.
        assert report.replaced == 1
        tile = {output.id: output for output in report.tiles}["t_00_00"]
        # The hero was the tall one; with it gone the tile tops out at the
        # keeper. Height is the signal precisely because names do not survive.
        assert tile.aabb[1][1] < self.HERO_HEIGHT / 2.0

    def test_ground_sharing_the_stem_is_never_excluded(self, hong_kong, sources, tmp_path) -> None:
        city = replace(hong_kong, landmarks=(self.hero(hong_kong),))
        report = self.build(city, sources, tmp_path)
        assert report.replaced == 1  # the building, not the terrain under it
        assert any(tile.id == "t_00_00" for tile in report.tiles)

    def test_the_manifest_records_what_was_dropped_and_where(
        self, hong_kong, sources, tmp_path
    ) -> None:
        city = replace(hong_kong, landmarks=(self.hero(hong_kong),))
        self.build(city, sources, tmp_path)
        manifest = json.loads(
            (tmp_path / "out" / "wan_chai" / BUILDINGS_MANIFEST_NAME).read_text(encoding="utf-8")
        )
        assert manifest["schema_version"] == BUILDINGS_MANIFEST_SCHEMA
        low, high = manifest["excluded"]["hero_a"]
        # The fixture stands at (90, 90) with a 20 m footprint.
        assert low[0] == pytest.approx(80.0, abs=0.5)
        assert high[0] == pytest.approx(100.0, abs=0.5)
        assert high[1] == pytest.approx(self.HERO_HEIGHT, abs=0.5)

    def test_without_landmarks_nothing_is_replaced(self, hong_kong, sources, tmp_path) -> None:
        city = replace(hong_kong, landmarks=())
        report = self.build(city, sources, tmp_path)
        assert report.replaced == 0
        assert report.excluded == {}


class TestTileGround:
    """`Q25`: the ground is decimated once and cut afterwards.

    `collapse` bins world-anchored but ships `_cluster_mean` over *the members
    present in that mesh*. Cut the ground into tiles first and a cluster
    straddling a boundary averages over a different subset either side, lands on
    two different positions, and the sheet pulls apart — a crack straight to the
    sky, since a height field has no inside. Measured on the region: **15.65%**
    of probes within 2 m of a tile boundary had no ground over them against
    0.61% beyond 10 m. After this: 0.42% against 0.54%, which is to say the
    boundary stopped being special.

    Tested here rather than through `build_region` because the synthetic sheet
    zip builds boxes, and a box is far coarser than the 4 m cluster cell — the
    tear needs source vertices *finer* than the cell, which is what real terrain
    has and `landsd_box` cannot express.
    """

    GRID = Grid(tile_size_m=150.0, max_x=1650.0, max_z=900.0)

    def _style(self, cells: tuple[float, ...]) -> BuildingStyle:
        """`style()` at one cell size per tier.

        `style()` already names `TERRAIN` as its `terrain_class`, and
        `_tile_ground` reads only that and the cell table — never `classes`.
        """
        return replace(style(), lod_cell_sizes_m=cells)

    def _sheet(self, step: float) -> MeshData:
        """A ramp spanning x=60-240, so `assign` must cut it at x=150.

        `step` is the source vertex spacing. Below the 4 m cluster cell it puts
        two rows of vertices in the cell that straddles the boundary, which is
        what makes the two sides' subsets differ — and is the condition real
        terrain meets everywhere.
        """
        xs, zs = np.arange(60.0, 241.0, step), np.arange(40.0, 111.0, step)
        height = lambda x: 2.0 + 0.35 * (x - 60.0)  # noqa: E731
        corners: list[list[tuple[float, float, float]]] = []
        for i in range(len(xs) - 1):
            for j in range(len(zs) - 1):
                a = (xs[i], height(xs[i]), zs[j])
                b = (xs[i + 1], height(xs[i + 1]), zs[j])
                c = (xs[i + 1], height(xs[i + 1]), zs[j + 1])
                d = (xs[i], height(xs[i]), zs[j + 1])
                corners.append([a, b, d])
                corners.append([b, c, d])
        # Flat +Y normals: `height_field=True` replaces the facing term with a
        # zero column, so what the normals say cannot reach the clustering under
        # test — see `mesh.collapse`.
        return soup(corners, name="ground", colour=(176, 169, 154, 255))

    def _holes(self, pieces: list[MeshData]) -> int:
        """Plan positions across the x=150 boundary with no surface over them."""
        return int(
            (~covered(pieces, np.arange(142.0, 159.0, 0.25), np.arange(50.0, 101.0, 0.5))).sum()
        )

    def test_the_seam_a_tile_boundary_used_to_open_is_closed(self) -> None:
        """The defect and the fix in one comparison, against the order this
        replaced. 714 holes to none on this fixture; 8.12% to 0.00% on the band
        of the region the driver photographed."""
        sheet = self._sheet(step=1.5)
        cells = self._style((4.0,))

        torn = [
            collapse(piece, cell_m=4.0, height_field=True) for _, piece in assign(sheet, self.GRID)
        ]
        whole = [tiers[4.0] for tiers in _tile_ground([sheet], self.GRID, cells).values()]

        assert self._holes(torn) > 0
        assert self._holes(whole) == 0

    def test_every_cell_reaches_every_tile_the_ground_covers(self) -> None:
        """Keyed by cell since `P5-12`: the tiers' cells and the collider's,
        each decimated once, so a cell two consumers share is one piece."""
        sheet = self._sheet(step=1.5)
        cells = replace(self._style((4.0, 8.0)), collision_cell_m=4.0)

        tiers = _tile_ground([sheet], self.GRID, cells)
        assert len(tiers) == 2  # x=60-240 straddles the boundary at 150
        for tile in tiers.values():
            assert sorted(tile) == [4.0, 8.0]

    def test_a_region_with_no_ground_produces_no_tiers(self) -> None:
        """A city that does not tile its ground reaches this with nothing, and
        `merge` refuses an empty list rather than returning an empty mesh."""
        assert _tile_ground([], self.GRID, self._style((4.0,))) == {}
