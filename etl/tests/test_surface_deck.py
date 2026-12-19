"""Road-surface tests: a ribbon against its deck, and what closes a road's end.

The clamp, the slide onto the deck, the rims, the cut at stations, the join
caps and the landing groups, each on hand-built edges. `test_surface.py`
holds the fixture regions and what is built from them.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from pipeline import roads
from pipeline.buildings import Grid
from pipeline.roads import ROADGRAPH_NAME
from pipeline.surface import (
    SURFACE_MANIFEST_NAME,
    SurfaceReport,
    _Builder,
    _clamped_rails,
    _deck_rims,
    _End,
    _landing_groups,
    _Marking,
    _slid_onto_deck,
    build_region,
)
from tests.test_surface import _edge, _write_graph


class TestTheCutFallsAtStations:
    """`_Builder` decides a quad's chunk by the plan centre of its two stations
    and a cap's by its centroid — the rule `P5-6` is accepted on, pinned on a
    synthetic grid so it fails on the rule and not on Testville's layout."""

    @staticmethod
    def _grid() -> Grid:
        return Grid(tile_size_m=150.0, max_x=300.0, max_z=150.0)

    def test_a_quad_belongs_to_the_tile_its_centre_is_in(self) -> None:
        builder = _Builder(self._grid())
        # Stations at x = 10, 140, 160, 290: quad centres 75, 150, 225 -> tiles 0, 1, 1.
        left = np.array([[10.0, 0.0, 2.0], [140.0, 0.0, 2.0], [160.0, 0.0, 2.0], [290.0, 0.0, 2.0]])
        right = left + np.array([0.0, 0.0, -4.0])
        builder.strip(
            right,
            left,
            colour=(1, 2, 3),
            along=np.array([0.0, 130.0, 150.0, 280.0]),
            across=(2.0, 0.0),
            marking=_Marking(0.0, 280.0),
        )
        builder.build("cut")
        chunks = dict(builder.chunk())

        assert set(chunks) == {"t_00_00", "t_01_00"}
        assert chunks["t_00_00"].triangle_count == 2
        assert chunks["t_01_00"].triangle_count == 4
        # The station at x = 140 is on both sides of the cut, at the same place.
        shared = {tuple(p) for p in chunks["t_00_00"].positions} & {
            tuple(p) for p in chunks["t_01_00"].positions
        }
        assert {p[0] for p in shared} == {140.0}
        assert len(shared) == 2

    def test_a_cap_belongs_whole_to_the_tile_its_centroid_is_in(self) -> None:
        builder = _Builder(self._grid())
        # A ring straddling x = 150 whose centroid is at x = 160: tile 1, all of it.
        ring = np.array(
            [[140.0, 0.0, 0.0], [180.0, 0.0, 0.0], [180.0, 0.0, 10.0], [140.0, 0.0, 10.0]]
        )
        builder.fan(ring, colour=(1, 2, 3), marking=_Marking(2.0, 0.0))
        builder.build("cap")
        chunks = dict(builder.chunk())

        assert set(chunks) == {"t_01_00"}
        assert chunks["t_01_00"].triangle_count == 4

    def test_a_ribbon_past_the_west_edge_is_clamped_into_the_first_tile(self) -> None:
        """A widened ribbon along the region edge runs a few metres negative;
        `//` alone would hand those quads to a tile that does not exist."""
        builder = _Builder(self._grid())
        left = np.array([[-6.0, 0.0, 2.0], [-2.0, 0.0, 2.0]])
        right = left + np.array([0.0, 0.0, -4.0])
        builder.strip(
            right,
            left,
            colour=(1, 2, 3),
            along=np.array([0.0, 4.0]),
            across=(2.0, 0.0),
            marking=_Marking(0.0, 4.0),
        )
        builder.build("edge")
        assert set(dict(builder.chunk())) == {"t_00_00"}

    def test_chunk_before_build_is_refused(self) -> None:
        with pytest.raises(ValueError, match="before build"):
            _Builder(self._grid()).chunk()

    def test_a_builder_is_used_once(self) -> None:
        """A second `build` would append onto the first's keys and hand `chunk`
        a key per triangle of a mesh that no longer exists."""
        builder = _Builder(self._grid())
        ring = np.array([[0.0, 0.0, 0.0], [40.0, 0.0, 0.0], [40.0, 0.0, 10.0]])
        builder.fan(ring, colour=(1, 2, 3), marking=_Marking(2.0, 0.0))
        builder.build("once")
        with pytest.raises(ValueError, match="already built"):
            builder.build("twice")

    def test_without_a_grid_everything_is_one_chunk(self) -> None:
        builder = _Builder()
        ring = np.array([[0.0, 0.0, 0.0], [400.0, 0.0, 0.0], [400.0, 0.0, 10.0]])
        builder.fan(ring, colour=(1, 2, 3), marking=_Marking(2.0, 0.0))
        builder.build("one")
        assert [tile for tile, _ in builder.chunk()] == ["t_00_00"]


class TestTheRibbonIsClampedToItsDeck:
    """🔴 The paint stops at the structure, per station and per side (`Q107`).

    Every way this breaks draws a perfectly good carriageway. A clamp applied
    with the two rims swapped puts the ribbon on the wrong side of its own deck;
    one applied where no deck was measured collapses the whole at-grade network;
    one that extends rather than cuts invents carriageway, which is `Q54`. None
    of the three is visible in a counter, and the first two are not visible in a
    frame either unless you already know where the deck is.
    """

    HALF = np.array([2.0, 2.0, 2.0])
    WIDE = np.full(3, np.inf)

    def test_no_deck_leaves_the_ribbon_exactly_where_it_was(self) -> None:
        """The inertness the whole at-grade network rests on.

        ⚠️ Asserted first and against an **`inf`** rim, because that is what
        `_deck_rims` returns for every level-0 edge — the ordinary case, not the
        exceptional one. A 0.0 default here would collapse 737 edges to nothing.
        """
        upper, lower, refused = _clamped_rails(self.HALF, self.WIDE, self.WIDE, 0.0)
        assert upper == pytest.approx(self.HALF)
        assert lower == pytest.approx(-self.HALF)
        assert refused == 0

    def test_a_shift_carries_the_ribbon_without_changing_its_width(self) -> None:
        upper, lower, _ = _clamped_rails(self.HALF, self.WIDE, self.WIDE, 1.5)
        assert upper == pytest.approx(self.HALF + 1.5)
        assert lower == pytest.approx(-self.HALF + 1.5)

    def test_a_deck_wider_than_the_paint_changes_nothing(self) -> None:
        """🔴 It cuts and never extends — `Q54`'s rule, and why this is licensed.

        A clamp that took the rim whenever it differed would widen the ribbon
        onto structure no publisher called carriageway, which is precisely the
        move `Q54` refuses and `Q105` was careful not to make.
        """
        upper, lower, _ = _clamped_rails(self.HALF, np.full(3, 9.0), np.full(3, 9.0), 0.0)
        assert upper == pytest.approx(self.HALF)
        assert lower == pytest.approx(-self.HALF)

    def test_each_side_is_cut_independently(self) -> None:
        """The whole point: one number per edge cannot fit a varying deck."""
        upper, lower, _ = _clamped_rails(self.HALF, np.array([0.5, 2.0, 9.0]), np.full(3, 9.0), 0.0)
        assert upper == pytest.approx([0.5, 2.0, 2.0])
        assert lower == pytest.approx([-2.0, -2.0, -2.0]), "the right rail must not move"

    def test_the_two_rims_are_not_interchangeable(self) -> None:
        """A swap draws the carriageway on the wrong side and renders fine."""
        left, right = np.full(3, 0.5), np.full(3, 9.0)
        upper, lower, _ = _clamped_rails(self.HALF, left, right, 0.0)
        swapped_upper, swapped_lower, _ = _clamped_rails(self.HALF, right, left, 0.0)
        assert upper != pytest.approx(swapped_upper)
        assert lower != pytest.approx(swapped_lower)

    def test_crossing_rails_keep_the_unclamped_ribbon_and_are_counted(self) -> None:
        """🔴 `Q105`'s fallback: no answer is not the same as a zero-width road.

        The ribbon lies wholly off its own deck here, so the clamp has none —
        and collapsing to zero would put a hole in the collider rather than a
        narrow road.
        """
        # Deck entirely to the left of a ribbon shifted hard right.
        upper, lower, refused = _clamped_rails(self.HALF, np.full(3, -5.0), np.full(3, 9.0), 0.0)
        assert refused == 3
        assert upper == pytest.approx(self.HALF)
        assert lower == pytest.approx(-self.HALF)

    def test_rails_that_merely_touch_are_refused_too(self) -> None:
        """A zero-width quad collapses in `_Builder.build` and reads as a gap."""
        _, _, refused = _clamped_rails(np.array([2.0]), np.array([-2.0]), np.array([2.0]), 0.0)
        assert refused == 1


class TestTheRibbonSlidesOntoItsDeckBeforeTheCut:
    """`P3-35g1`: the shift is one number per edge and the deck is not.

    `e364`'s far half drags its median to -2.9 m and the near half was cut
    3.35 -> 2.05 m on a deck that could carry it whole.
    """

    HALF = np.array([2.0])

    def drawn(self, left: float, right: float, shift: float = 0.0) -> tuple[float, float]:
        rims = np.array([left]), np.array([right])
        slid, _, _ = _slid_onto_deck(self.HALF, *rims, shift)
        upper, lower, _ = _clamped_rails(self.HALF, *rims, slid)
        return float(lower[0]), float(upper[0])

    def test_no_deck_moves_nothing(self) -> None:
        wide = np.full(3, np.inf)
        slid, moved, refused = _slid_onto_deck(np.full(3, 2.0), wide, wide, 1.5)
        assert slid == pytest.approx(np.full(3, 1.5))
        assert (moved, refused) == (0, 0)

    def test_a_ribbon_that_fits_where_it_stands_does_not_move(self) -> None:
        """🔴 `Q103`: the paint is never centred on the structure."""
        assert self.drawn(left=2.5, right=4.0) == pytest.approx((-2.0, 2.0))

    def test_a_ribbon_hanging_off_one_rim_is_carried_back_whole(self) -> None:
        assert self.drawn(left=1.0, right=4.0) == pytest.approx((-3.0, 1.0))
        assert self.drawn(left=4.0, right=1.0) == pytest.approx((-1.0, 3.0))

    def test_it_slides_no_further_than_the_room_and_the_clamp_cuts_the_rest(self) -> None:
        lower, upper = self.drawn(left=1.0, right=2.5)
        assert (lower, upper) == pytest.approx((-2.5, 1.0))
        assert upper - lower < 4.0

    def test_a_deck_narrower_than_the_paint_on_both_sides_is_only_cut(self) -> None:
        slid, moved, _ = _slid_onto_deck(self.HALF, np.array([1.0]), np.array([1.5]), 0.0)
        assert (float(slid[0]), moved) == (0.0, 0)

    def test_a_ribbon_wholly_off_its_deck_is_not_chased_onto_it(self) -> None:
        """The clamp's crossing fallback keeps its population."""
        slid, moved, _ = _slid_onto_deck(self.HALF, np.array([-5.0]), np.array([9.0]), 0.0)
        assert (float(slid[0]), moved) == (0.0, 0)

    def test_a_deck_that_would_hold_the_ribbon_twice_is_refused_and_counted(self) -> None:
        """`Q103`'s interchange: that slab is somebody else's as well."""
        slid, moved, refused = _slid_onto_deck(self.HALF, np.array([1.0]), np.array([7.5]), 0.0)
        assert (float(slid[0]), moved, refused) == (0.0, 0, 1)
        _, moved, refused = _slid_onto_deck(self.HALF, np.array([1.0]), np.array([6.5]), 0.0)
        assert (moved, refused) == (1, 0)

    def test_a_side_with_no_rim_gives_no_room(self) -> None:
        """`Q113`'s discard is `inf`, and room that is `inf` is not room.

        ⚠️ Nor is it an interchange: the whose-deck bar would refuse it anyway,
        and book a half-measured station as a deck somebody else shares."""
        for rims in ((1.0, np.inf), (np.inf, 1.0)):
            slid, moved, refused = _slid_onto_deck(
                self.HALF, *(np.array([rim]) for rim in rims), 0.0
            )
            assert (float(slid[0]), moved, refused) == (0.0, 0, 0)


class TestDeckRimsFallBackToNoConstraint:
    """A missing, empty or mis-aligned rim list must not cut anything."""

    def test_an_edge_without_rims_is_unconstrained(self) -> None:
        left, right, _ = _deck_rims({"deck_rim_m": []}, 3)
        assert np.isinf(left).all() and np.isinf(right).all()
        assert len(left) == len(right) == 3

    def test_a_missing_key_is_unconstrained(self) -> None:
        left, _, _ = _deck_rims({}, 2)
        assert np.isinf(left).all()

    def test_a_length_mismatch_is_unconstrained_rather_than_raising(self) -> None:
        """🔴 The graph and this stage disagreeing about the polyline.

        Deliberately not an exception: the rims are per published vertex and so
        are the half-widths, so a mismatch means the two documents disagree —
        and the ribbon it always drew is a better answer than a clamped one
        built on a mis-aligned array.
        """
        left, right, _ = _deck_rims({"deck_rim_m": [[1.0, 2.0]]}, 3)
        assert np.isinf(left).all() and np.isinf(right).all()

    def test_a_matching_list_is_read_in_order(self) -> None:
        left, right, _ = _deck_rims({"deck_rim_m": [[1.0, 2.0], [3.0, 4.0]]}, 2)
        assert left == pytest.approx([1.0, 3.0])
        assert right == pytest.approx([2.0, 4.0])


class TestDeckRimsOffStructure:
    """`Q113`'s branch, as a unit — the stage test below is end to end."""

    def test_a_rim_is_discarded_where_the_vertex_is_not_on_structure(self) -> None:
        left, right, discarded = _deck_rims(
            {"deck_rim_m": [[1.0, 2.0], [3.0, 4.0]], "on_structure": [True, False]}, 2
        )
        assert left[0] == 1.0
        assert right[0] == 2.0
        assert left[1] == np.inf
        assert right[1] == np.inf
        assert discarded == 1

    def test_a_mismatched_on_structure_discards_nothing_and_counts_nothing(self) -> None:
        """🔴 One rule behind one guard.

        The count used to be taken in `_prepare` under `deck_rim_m`'s length
        rather than `on_structure`'s, so a graph where the two disagreed booked
        discards this function had deliberately not made.
        """
        left, _, discarded = _deck_rims(
            {"deck_rim_m": [[1.0, 2.0], [3.0, 4.0]], "on_structure": [False]}, 2
        )
        assert left[1] == 3.0
        assert discarded == 0

    def test_a_vertex_that_carried_no_rim_is_not_counted_as_a_discard(self) -> None:
        # `inf` is already no constraint, so dropping it drops nothing.
        _, _, discarded = _deck_rims(
            {"deck_rim_m": [[float("inf"), float("inf")]], "on_structure": [False]}, 1
        )
        assert discarded == 0


class TestTheClampReachesTheBuiltRibbon:
    """The clamp end to end, through `build_region` and out to the manifest.

    ⚠️ **The unit tests above exercise `_clamped_rails` and `_deck_rims`
    directly; nothing else in this file publishes a rim**, so without this the
    stage could stop threading them and every one of those would still pass.
    """

    def _built(self, testville_config, tmp_path: Path, **overrides) -> dict:
        # 🔴 **A rim implies `on_structure` (`Q113`).** `_edge` defaults every
        # vertex to off structure, which is right for the at-grade fixtures and
        # is a contradiction for a decked one — and since `Q113` the stage reads
        # it that way and refuses the clamp. Set here rather than in each case
        # so the coupling is stated once; `TestDeckRimsOffStructure` above and
        # the end-to-end case below are what pin the refusal itself.
        if "deck_rim_m" in overrides and "on_structure" not in overrides:
            overrides["on_structure"] = [True] * len(overrides["deck_rim_m"])
        _write_graph(
            tmp_path,
            [{"id": 0, "pos": [0.0, 0.0, 0.0]}, {"id": 1, "pos": [40.0, 0.0, 0.0]}],
            [_edge(1, 0, 1, [[0.0, 0.0, 0.0], [40.0, 0.0, 0.0]], **overrides)],
        )
        build_region(testville_config, "middle", out_root=tmp_path / "out")
        manifest = json.loads((tmp_path / "out" / "middle" / SURFACE_MANIFEST_NAME).read_text())
        return manifest["carriageway"][0]

    def test_an_edge_without_rims_publishes_a_centred_ribbon(
        self, testville_config, tmp_path: Path
    ) -> None:
        """The at-grade case, and what every other fixture in this file relies on."""
        entry = self._built(testville_config, tmp_path)
        assert entry["offset_m"] == pytest.approx([0.0] * len(entry["offset_m"]))
        assert min(entry["half_width_m"]) > 0.0

    def test_a_narrow_deck_cuts_the_ribbon_and_moves_its_centre(
        self, testville_config, tmp_path: Path
    ) -> None:
        """🔴 The whole point, asserted on what SHIPS rather than on a local.

        A deck reaching 1.0 m left and 3.0 m right of the centreline, under a
        ribbon the config draws wider: the published half-width falls to 2.0 and
        the centre moves to -1.0. That asymmetry is what `Q107` exists for and
        what no symmetric width could produce.
        """
        entry = self._built(testville_config, tmp_path, deck_rim_m=[[1.0, 3.0], [1.0, 3.0]])
        assert entry["half_width_m"] == pytest.approx([2.0] * len(entry["half_width_m"]))
        assert entry["offset_m"] == pytest.approx([-1.0] * len(entry["offset_m"]))

    def test_a_rim_on_a_vertex_that_is_not_on_structure_is_ignored(
        self, testville_config, tmp_path: Path
    ) -> None:
        """🔴 `Q113`, end to end: a ramp on the ground has no deck to be cut to.

        `carriageway._deck_reach` walks outward from the centreline and reports
        whatever contiguous slab it finds, and where a ramp descends to grade it
        finds the structure petering out — `e208` FLEMING ROAD published a left
        rim of **0.100 m**, `DECK_ACROSS_M` exactly, and the clamp cut the drawn
        ribbon 5.60 -> 3.15 m on the strength of it. The graph already says
        which vertices stand on structure, so the rim is discarded where they do
        not.

        The same rim as the case above, which cuts to 2.0; off structure it must
        publish the ribbon the config draws.
        """
        entry = self._built(
            testville_config,
            tmp_path,
            deck_rim_m=[[1.0, 3.0], [1.0, 3.0]],
            on_structure=[False, False],
        )
        assert min(entry["half_width_m"]) > 2.0
        assert entry["offset_m"] == pytest.approx([0.0] * len(entry["offset_m"]))

    def test_one_vertex_off_structure_keeps_the_other_clamped(
        self, testville_config, tmp_path: Path
    ) -> None:
        """⚠️ Per vertex, not per edge — a ramp goes off structure partway down.

        `np.interp` carries `inf` across the segment between them, so the
        clamped end keeps its cut exactly at its own vertex and the ribbon
        flares back to full width toward the deckless one. On `e208` that flare
        runs over an 8 m segment, which is the landing opening out.
        """
        entry = self._built(
            testville_config,
            tmp_path,
            deck_rim_m=[[1.0, 3.0], [1.0, 3.0]],
            on_structure=[True, False],
        )
        assert min(entry["half_width_m"]) == pytest.approx(2.0)
        assert max(entry["half_width_m"]) > 2.0

    def test_a_deck_wider_than_the_ribbon_publishes_it_unchanged(
        self, testville_config, tmp_path: Path
    ) -> None:
        """It cuts and never extends (`Q54`) — through the stage, not just the
        function."""
        # ⚠️ **Both sides declare the same `on_structure`.** It is not only the
        # clamp's gate since `Q113` — `Q23` draws an on-structure edge at its
        # authored width instead of the playability floor — so a baseline that
        # left it at the fixture's default would differ from the rimmed build
        # for a reason that has nothing to do with the rim.
        on = {"on_structure": [True, True]}
        wide = self._built(testville_config, tmp_path / "a", **on)
        entry = self._built(
            testville_config, tmp_path / "b", deck_rim_m=[[40.0, 40.0], [40.0, 40.0]], **on
        )
        assert entry["half_width_m"] == pytest.approx(wide["half_width_m"])
        assert entry["offset_m"] == pytest.approx(wide["offset_m"])


class TestJoinCaps:
    """`Q116`'s one exception to "the non-owner draws nothing" (`P5-7f`): a
    junction cap admits the mouth of a neighbour-owned run, and a cap goes
    whole to the region containing its node.

    Built through the roads stage on `testville_pair`, because the question is
    about two regions' documents agreeing: `middle` holds the junction at
    (700, 620) where its SPOKE leaves east's LONG, and `east` holds the one at
    (1100, 100) where middle's MAIN meets east's BACK. Each region has one
    owned arm and one foreign arm at *both* nodes, so which region caps which
    is decided by the node alone.
    """

    @staticmethod
    def _build(city, tmp_path: Path) -> dict[str, tuple[SurfaceReport, dict]]:
        out = {}
        for region in ("middle", "east"):
            roads.build_region(
                city, region, sources_root=tmp_path / "sources", out_root=tmp_path / "out"
            )
            report = build_region(city, region, out_root=tmp_path / "out")
            manifest = json.loads((tmp_path / "out" / region / SURFACE_MANIFEST_NAME).read_text())
            out[region] = (report, manifest)
        return out

    def test_each_seam_junction_is_capped_by_the_region_holding_its_node(
        self, testville_pair, tmp_path
    ) -> None:
        city, sources = testville_pair
        built = self._build(city, sources)

        for region in ("middle", "east"):
            report, manifest = built[region]
            assert report.caps_with_foreign_mouth == 1
            assert report.caps_in_neighbour == 1
            assert manifest["join"] == {
                "foreign_ends": report.foreign_ends,
                "caps_with_foreign_mouth": 1,
                "caps_in_neighbour": 1,
            }
            # Drawn, trimmed and measured: the owned edges and nothing else.
            graph = json.loads((sources / "out" / region / ROADGRAPH_NAME).read_text())
            owned = {int(edge["id"]) for edge in graph["edges"]}
            assert {int(row["edge"]) for row in manifest["carriageway"]} == owned
            assert report.edges == len(owned)

    def test_without_the_foreign_list_the_seam_junction_has_no_cap(
        self, testville_pair, tmp_path
    ) -> None:
        """The mutation: strip `foreign_edges` from east's graph and its cap at
        (1100, 100) is a lone arm with nothing to join — one cap fewer, and the
        counters at 0. That is what says the cap came from the foreign mouth."""
        city, sources = testville_pair
        built = self._build(city, sources)
        with_foreign, _ = built["east"]

        path = sources / "out" / "east" / ROADGRAPH_NAME
        graph = json.loads(path.read_text(encoding="utf-8"))
        graph["foreign_edges"] = []
        path.write_text(json.dumps(graph), encoding="utf-8")
        without = build_region(city, "east", out_root=sources / "out")

        assert without.junctions == with_foreign.junctions - 1
        assert without.caps_with_foreign_mouth == 0
        assert without.caps_in_neighbour == 0
        assert without.foreign_ends == 0


class TestLandingGroups:
    """`P4-3`: deck arms meeting a street run to the node, untrimmed and uncapped.

    Node 175, FLEMING ROAD: `e118` and `e208` (level 1) meet `e138` and `e675`
    (level 0). Trimmed for a level-1 cap of their own, each stepped 0.27 m.
    """

    @staticmethod
    def _ends(*keys: tuple[int, int]) -> dict[tuple[int, int], list[_End]]:
        return {key: [_End(edge=i, at_start=True, foreign=False)] for i, key in enumerate(keys)}

    def test_a_deck_meeting_a_street_lands(self) -> None:
        assert _landing_groups(self._ends((175, 0), (175, 1))) == {(175, 1)}

    def test_a_tunnel_portal_keeps_its_own_group(self) -> None:
        """A portal steps 8 m: the per-level split is still right there."""
        assert _landing_groups(self._ends((250, 0), (250, -1))) == set()

    def test_decks_meeting_only_each_other_still_join(self) -> None:
        assert _landing_groups(self._ends((9, 1), (10, 1), (10, 2))) == set()
