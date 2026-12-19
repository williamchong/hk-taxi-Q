"""Traffic-sign tests: what a plate means and what is lettered on it.

The turn-restriction diff, supplementary plates, the lettering layer and its
knockouts, the octagon and the placement library. `test_signs.py` holds the
shared block and the geometry and registration tests.
"""

from __future__ import annotations

import dataclasses
import math
from typing import Any

import numpy as np
import pytest

from pipeline.config import (
    SIGN_OCTAGON,
    SIGN_TEXT,
    SignFace,
    SignLayer,
)
from pipeline.meshbuild import ColouredBuilder
from pipeline.placements import PLACEMENT_DP, placement, stood_positions
from pipeline.railings import facing_away
from pipeline.sign_text import _accent, _bake, _bounds, _coverage, _livery, _plate_mask
from pipeline.signs import (
    _TURN_LEFT,
    _TURN_PROHIBITIONS,
    _TURN_RIGHT,
    _TURN_U,
    SIGNS_MATERIAL,
    SIGNS_POLE_MESH_NAME,
    _downstream_node,
    _draw_plate,
    _draw_pole,
    is_text_mesh,
    layer_polygons,
    orphaned_supplementary,
    plate_extent_m,
    text_mesh_name,
    variant_name,
)
from tests.test_signs import APPROACH, BLOCK, NEARSIDE_POST, city_with, diff, edge, posted


@pytest.fixture
def spec(tmp_path):
    """`testville` with a signs block bolted on, parsed by the real loader."""
    return city_with(tmp_path, BLOCK).signs


WEST_ARM = [[0.0, 0.0, 0.0], [-100.0, 0.0, 0.0]]
EAST_ARM = [[0.0, 0.0, 0.0], [100.0, 0.0, 0.0]]
# ⚠️ **Leaning, not exactly straight, and leaning both ways.** A movement at
# exactly 0 deg is classified the same by every broken version of the sign test
# below it, so it cannot tell them apart — the `Q66` trap in miniature. These two
# sit inside `turn_straight_deg` and fall on opposite sides of zero.
NORTH_ARM_EAST = [[0.0, 0.0, 0.0], [10.0, 0.0, -100.0]]
NORTH_ARM_WEST = [[0.0, 0.0, 0.0], [-10.0, 0.0, -100.0]]
OFFSIDE_POST = (3.0, 50.0)
# ⚠️ **Off-centre on purpose.** At `t` 0.5 the distance to either end of the
# edge is the same number, so a post halfway along cannot tell the two apart —
# and the test that measures the distance is precisely the one that must.
NEARSIDE_POST_QUARTER = (-3.0, 75.0)
OFFSIDE_POST_QUARTER = (3.0, 75.0)


def junction(*arms: tuple[int, list[list[float]]]) -> dict[str, Any]:
    """The T above as a graph, with `edge 0` arriving at node 10."""
    edges = [edge(0, APPROACH, from_node=1, to_node=10)]
    edges += [edge(edge_id, points, from_node=10, to_node=10 + edge_id) for edge_id, points in arms]
    return {"edges": edges, "turn_restrictions": []}


def banned(graph: dict[str, Any], to_edge: int) -> dict[str, Any]:
    """The movement out of `edge 0` through node 10 onto `to_edge`, banned."""
    graph["turn_restrictions"].append({"from_edge": 0, "via_node": 10, "to_edge": to_edge})
    return graph


def t_junction(to_edge: int) -> dict[str, Any]:
    """The T with both arms, and the movement onto `to_edge` banned."""
    return banned(junction((1, WEST_ARM), (2, EAST_ARM)), to_edge=to_edge)


class TestTheTurnRestrictionDiff:
    """The instrument `Q62` named, and the only grader the derived facing has.

    ⚠️ **Every test here must fail under a stated mutation**, because `Q66` is
    what happens when one does not: that claim shipped with two mutations passing
    the whole suite, since the property asserted was symmetric under the very
    swap it was meant to catch. The mutation each test kills is named in its
    docstring.

    ⚠️ **The facing is never hand-written** — `posted` takes it from
    `facing_from_side` — so a test that passes here is testing the expression
    the stage actually uses.
    """

    def test_a_sign_is_matched_to_the_junction_its_own_traffic_reaches(self):
        """🔴 **The whole coupling, and the reason this diff grades the facing.**

        A sign faces the traffic it addresses, so that traffic is heading *away*
        from the plate — and the junction it governs is the one ahead of it. On a
        two-way the two kerbs address opposite streams, so they govern opposite
        ends of the same edge.

        ⚠️ Mutation killed: flipping `side > 0.0` in `facing_from_side`. That
        mirrors every post onto the wrong kerb, which sends every plate to the
        far end of its edge — and nothing else in this file would notice,
        because a mirrored city renders as a city.

        🔴 **This holds per plate and still does not grade the region**, which is
        the finding `Q62` keeps: the host here is two-way, and in Wan Chai 62 of
        68 prohibition plates stand on a *one-way*, where `facing_from_side`
        returns the same facing for both kerbs and the mutation changes nothing.
        Mirroring the whole region moves `turn_sign_agreed` from 29 to 30. The
        test below pins the branch that makes that so.
        """
        host = edge(0, APPROACH, from_node=1, to_node=10)
        near = posted("TS131", NEARSIDE_POST)[1]
        far = posted("TS131", OFFSIDE_POST)[1]

        assert _downstream_node(host, near)[0] == 10
        assert _downstream_node(host, far)[0] == 1

    def test_a_one_way_host_matches_the_same_junction_from_either_kerb(self, spec):
        """🔴 **The reason this diff cannot grade the kerb side**, pinned.

        `facing_from_side` turns both kerbs of a one-way to face its only
        traffic, so both address the same junction and a mirrored city produces
        an identical match. That is not a defect — it is the correct rule — but
        it bounds what `turn_sign_agreed` can be read to mean, and
        `turn_sign_on_one_way` publishes how much of the population it applies
        to: **62 of 68** in Wan Chai.

        ⚠️ Mutation killed: dropping `one_way or` from `facing_from_side`, which
        would make the two kerbs of a one-way disagree — and would also send
        `no_entry_against_flow` back to the 117 of 253 that found it the first time.
        """
        host = edge(0, APPROACH, from_node=1, to_node=10, direction="forward")
        near = posted("TS131", NEARSIDE_POST, one_way=True)[1]
        far = posted("TS131", OFFSIDE_POST, one_way=True)[1]

        assert _downstream_node(host, near)[0] == _downstream_node(host, far)[0] == 10

        graph = t_junction(to_edge=1)
        counted = [
            (report.turn_sign_agreed, report.turn_sign_on_one_way)
            for report in (
                diff(spec, graph, [("TS131", at)], one_way=True)
                for at in (NEARSIDE_POST, OFFSIDE_POST)
            )
        ]
        assert counted == [(1, 1), (1, 1)]

    def test_the_distance_is_measured_to_the_junction_the_sign_governs(self):
        """Not to the nearer end, and not to the edge's midpoint.

        `Snap.t` is normalised over the whole edge, so the two kerbs of a post
        halfway along a 100 m edge are each 50 m from *different* junctions.
        Published because there is deliberately no bar on it (`Q58`).

        ⚠️ Mutation killed: measuring from the wrong end — `t * length` where the
        junction is at `t` 1. ⚠️ **Which needs a post that is not halfway
        along**: at `t` 0.5 both ends are 50 m away and the swap is invisible,
        which is how the first version of this test passed under it.
        """
        host = edge(0, APPROACH, from_node=1, to_node=10)
        near = posted("TS131", NEARSIDE_POST_QUARTER)[1]
        far = posted("TS131", OFFSIDE_POST_QUARTER)[1]

        assert near.snap.t == pytest.approx(0.25)
        # The nearside post governs the far junction, so it is 75 m off it; the
        # offside post governs the near one, 25 m back the other way.
        assert _downstream_node(host, near) == (10, pytest.approx(75.0))
        assert _downstream_node(host, far) == (1, pytest.approx(25.0))

    def test_a_no_left_turn_agrees_with_a_banned_left_and_not_with_a_banned_right(self, spec):
        """The classification, read off the movement's own geometry.

        🔴 **The graph publishes no restriction *type*** — `P1-3` reads
        `OTHER_REST_TYPE` and never emits it — so a banned movement is a left or
        a right only by its bearings. Two sources naming different banned
        movements at one junction is the finding this whole counter exists for.

        ⚠️ Mutation killed: swapping the sign test in `_turn_class`. Asserted in
        both directions, because a swap leaves a one-sided test passing.
        """
        left, right = t_junction(to_edge=1), t_junction(to_edge=2)

        assert diff(spec, left, [("TS131", NEARSIDE_POST)]).turn_sign_agreed == 1
        assert diff(spec, left, [("TS132", NEARSIDE_POST)]).turn_sign_disagreed == 1
        assert diff(spec, right, [("TS132", NEARSIDE_POST)]).turn_sign_agreed == 1
        assert diff(spec, right, [("TS131", NEARSIDE_POST)]).turn_sign_disagreed == 1

    def test_a_u_turn_is_the_edge_returned_and_falls_out_of_the_180_deg_change(self, spec):
        """⚠️ **The one class no threshold can get wrong**, which is why `TS133`
        is in the table although `Q62` named only the two turns.

        A movement that leaves by the edge it arrived on reads its two bearings
        off one polyline in *opposite* orders, so the change is exactly 180 deg
        and `turn_u_deg` is refused at or above 180. 60 of the region's 217
        restrictions are this shape, and none needs a special case — a branch for
        them was written and removed as dead.

        ⚠️ Mutation killed: flipping either `leaving=` argument in
        `_turn_classes`, after which both bearings come off the polyline the same
        way, the change is 0, and a U-turn reads as a straight-through movement.
        """
        graph = banned(junction((1, WEST_ARM)), to_edge=0)
        assert diff(spec, graph, [("TS133", NEARSIDE_POST)]).turn_sign_agreed == 1
        assert diff(spec, graph, [("TS131", NEARSIDE_POST)]).turn_sign_disagreed == 1

    def test_a_junction_the_graph_bans_nothing_at_is_unmatched_and_not_agreed(self, spec):
        """The weak bucket, and it must not be the default the others fall into.

        The graph does not publish every signed prohibition — 34 banned lefts
        against 38 drawn `TS131` — so silence is a coverage fact about the graph
        and never a passing grade for the sign.

        ⚠️ Mutation killed: treating a missing key as agreement, which would read
        as a perfect score on a region whose graph carried no restrictions at all.
        """
        quiet = junction((1, WEST_ARM), (2, EAST_ARM))
        report = diff(spec, quiet, [("TS131", NEARSIDE_POST)])
        assert (report.turn_sign_unmatched, report.turn_sign_agreed) == (1, 0)

    def test_a_movement_straight_through_is_neither_a_left_nor_a_right(self, spec):
        """A restriction the sign cannot be claiming, so the plate disagrees.

        The region publishes 4 of these. They are a real banned movement, so the
        approach is *matched* — what is refused is the claim that they are the
        turn the plate names.

        ⚠️ Mutation killed: letting the straight band fall through to left/right,
        which turns 4 published restrictions into whichever turn their noise
        happens to lean. ⚠️ **Both leans and both codes**, because one of each
        pair still disagrees under that mutation — an earlier version of this
        test asserted a single lean against a single code and the mutation
        walked straight through it.
        """
        for arm in (NORTH_ARM_EAST, NORTH_ARM_WEST):
            graph = banned(junction((1, arm)), to_edge=1)
            for code in ("TS131", "TS132"):
                report = diff(spec, graph, [(code, NEARSIDE_POST)])
                assert (report.turn_sign_disagreed, report.turn_sign_unmatched) == (1, 0)

    def test_the_three_outcomes_partition_the_prohibition_plates(self, spec):
        """The identity `SignReport`'s docstring states, and `signs.json` publishes.

        ⚠️ Mutation killed: any `return` that skips a plate without counting it —
        the partition is what makes the three numbers readable as shares rather
        than as three unrelated tallies.
        """
        graph = t_junction(to_edge=1)
        plates = [
            ("TS131", NEARSIDE_POST),
            ("TS132", NEARSIDE_POST),
            ("TS133", NEARSIDE_POST),
            ("TS131", OFFSIDE_POST),
            ("TS115", NEARSIDE_POST),
        ]
        report = diff(spec, graph, plates)
        counted = report.turn_sign_agreed + report.turn_sign_disagreed + report.turn_sign_unmatched
        # Four prohibition plates; the NO ENTRY is counted by the other diff.
        assert counted == 4
        assert len(report.turn_sign_to_junction_m) == 4
        assert report.no_entry_on_two_way == 1


class TestASupplementaryPlateNeedsSomethingToQualify:
    """🔴 **A post carrying only arrows says nothing, and it looks like it does.**

    `TS733`/`TS734` are captioned ARROW (RIGHT) / ARROW (LEFT) on TD's own
    supplementary sheet, and the Road Users' Code gives them their meaning:
    *"Direction in which the prohibition or restriction applies"*. They qualify
    the plate above them. `Q65` put most of those plates out of scope, so the
    whitelist started leaving arrows standing on their own — a black arrow
    pointing along a kerb at nothing, which reads as a driving instruction and
    is not one. The user found it in a frame; nothing in the bundle could.

    ⚠️ **Tested on `orphaned_supplementary` rather than on a built region**,
    because the rule is one predicate and a region test would grade the join.
    """

    def test_an_arrow_on_its_own_is_orphaned(self, spec):
        assert orphaned_supplementary(spec, ["TS734"])

    def test_two_arrows_on_one_post_are_still_orphaned(self, spec):
        """The count is not what makes an assembly; the ranks are."""
        assert orphaned_supplementary(spec, ["TS734", "TS734"])

    def test_an_arrow_under_a_sign_is_kept(self, spec):
        assert not orphaned_supplementary(spec, ["TS115", "TS734"])

    def test_an_arrow_under_a_WARNING_sign_is_kept(self, spec):
        """⚠️ **The test is "nothing outranks supplementary", not "a regulatory
        sign is present".** A deviation board is `warning` and a NO THROUGH ROAD
        is `informatory`; an arrow under either is a real assembly, and a rule
        written against `regulatory` would have deleted both.
        """
        assert spec.faces["TS414"].rank != 0
        assert not orphaned_supplementary(spec, ["TS414", "TS734"])

    def test_an_empty_post_is_not_orphaned(self, spec):
        """Nothing was refused, so nothing is counted — the counter has to stay
        a count of *this* decision or its partition stops meaning anything."""
        assert not orphaned_supplementary(spec, [])


class TestTheLetteringLayer:
    """`P3-20`: the one face with words on it, and the bundle's one texture."""

    def test_text_has_no_polygons_and_says_so(self, spec):
        """🔴 **The refusal `_POLYGON_DRAWINGS` leans on.**

        A `text` layer that quietly returned the plate outline would paint a
        blank rectangle over the face and render as the wordless plate `P3-20`
        exists to replace — so the fallback has to be an exception, not a shape.
        """
        with pytest.raises(ValueError, match="atlas"):
            layer_polygons(spec, SIGN_TEXT, 1.0, 0.3, 0.3)

    def test_a_mirrored_face_may_not_carry_text(self, tmp_path):
        """🔴 **Mirroring writes the words backwards.**

        `Q66`'s mirror negates `u` to turn a chevron round, which is right for a
        chevron and catastrophic for lettering — on a plate whose whole job is
        to be read, and it would render perfectly. Refused at load rather than
        trusted to a comment.
        """
        block = {**BLOCK, "text_cell_px": 64, "text_source": "stands"}
        block["faces"] = {**BLOCK["faces"]}
        block["faces"]["TS999"] = {
            "plate": "triangle_down",
            "mirror": True,
            "layers": [
                {"draw": "triangle_down", "colour": "red", "size": 1.0},
                {"draw": "text", "colour": "black", "size": 1.0},
            ],
        }
        with pytest.raises(ValueError, match="backwards"):
            city_with(tmp_path, block)

    def test_a_text_layer_without_a_cell_size_fails_the_load(self, tmp_path):
        """A cell of 0 px bakes nothing, and a plate with nothing baked on it is
        the blank plate again. Caught on the way in."""
        block = {**BLOCK, "text_source": "stands"}
        block["faces"] = {**BLOCK["faces"]}
        block["faces"]["TS999"] = {
            "plate": "triangle_down",
            "layers": [
                {"draw": "triangle_down", "colour": "red", "size": 1.0},
                {"draw": "text", "colour": "black", "size": 1.0},
            ],
        }
        with pytest.raises(ValueError, match="text_cell_px"):
            city_with(tmp_path, block)

    def test_a_text_layer_without_a_source_fails_the_load(self, tmp_path):
        """⚠️ **The sheets are in a DIFFERENT archive from the signs**, so this
        is not derivable from `source:` and a city that forgets it would build
        every plate and silently letter none."""
        block = {**BLOCK, "text_cell_px": 64}
        block["faces"] = {**BLOCK["faces"]}
        block["faces"]["TS999"] = {
            "plate": "triangle_down",
            "layers": [
                {"draw": "triangle_down", "colour": "red", "size": 1.0},
                {"draw": "text", "colour": "black", "size": 1.0},
            ],
        }
        with pytest.raises(ValueError, match="text_source"):
            city_with(tmp_path, block)

    def test_a_city_with_no_lettering_needs_neither_key(self, tmp_path):
        """✅ **Zero textures stays the default** (`Q63`). A city whose faces
        carry no words declares no budget and ships no image."""
        city = city_with(tmp_path, BLOCK)
        assert city.signs is not None
        assert city.signs.text_cell_px == 0
        assert city.signs.text_source is None


def _cell(*, hole: bool) -> np.ndarray:
    """A synthetic index-plan cell: a red plate, and TD's dimension either side.

    The plate is a red square from (10, 10) to (29, 29); with `hole`, it carries
    a white field from (15, 15) to (24, 24). The two 1 px red columns at x=2 and
    x=37 stand in for the extension lines of the dimension TD draws across every
    cell — red, thin, detached, and **not** part of the plate.
    """
    cell = np.full((40, 40, 3), 255, dtype=np.uint8)
    red = (200, 30, 30)
    cell[10:30, 10:30] = red
    if hole:
        cell[15:25, 15:25] = 255
    cell[15:26, 2] = red
    cell[15:26, 37] = red
    return cell


class TestWhereThePlateStops:
    """🔴 `Q68`: the plate every lettering fraction is measured against.

    An error here is invisible by construction — `plate_rect` is a *fraction* of
    this, so a plate read 13% wide prints the words 13% small on a face that
    otherwise renders perfectly. `TS101` is the case that found it: TD's two red
    dimension extension lines took the octagon from 269 px to 308.

    ⚠️ Against `_plate_mask` and `_bounds` rather than a wrapper, because those
    two are what `build_atlas` calls — a test that pins a convenience nobody
    ships is free to agree with itself while the shipped path drifts.
    """

    def test_the_dimension_lines_are_not_the_plate(self):
        """The plate is the ink enclosing the field, not every red pixel."""
        assert _bounds(_plate_mask(_cell(hole=True))) == (10, 10, 29, 29)

    def test_ink_enclosing_nothing_falls_back_to_all_of_it(self):
        """⚠️ **A solid blob is a face with nothing on it, and refusing it here
        would report as missing lettering** — `build_atlas` raises on a missing
        plate, and that message would name the wrong defect. No face in scope
        reaches this, and the old reading is the honest answer when one does."""
        assert _bounds(_plate_mask(_cell(hole=False))) == (2, 10, 37, 29)

    def test_a_cell_with_no_ink_at_all_is_still_no_plate(self):
        """The one case that really is nothing to crop."""
        assert _plate_mask(np.full((40, 40, 3), 255, dtype=np.uint8)) is None


class TestTheOctagon:
    """`P3-20`: the STOP plate, and the half-step that decides what it reads as."""

    def test_it_is_as_wide_as_it_is_tall(self, spec):
        """One authored number, `octagon_height_m`, sizes both extents.

        ✅ **And that squareness is checkable against the publisher**: `Q68`'s
        corrected plate box reads TD's own `TS101` cell at 269 x 269 px.
        """
        half_w, half_h = plate_extent_m(spec, SIGN_OCTAGON)
        assert math.isclose(half_w, half_h)
        assert math.isclose(2.0 * half_w, spec.octagon_height_m)

    def test_the_top_is_flat_and_not_a_corner(self, spec):
        """🔴 **The whole difference between a STOP plate and a rotated square.**

        Vertices at `k * 45` degrees put a point at the top; a STOP has a flat
        top, flat bottom and flat sides. Half a step out renders perfectly as
        the wrong shape, which is the only kind of failure this stage has.
        """
        (polygon,) = layer_polygons(spec, SIGN_OCTAGON, 1.0, 0.3, 0.3)
        assert len(polygon) == 8
        on_top = np.isclose(polygon[:, 1], polygon[:, 1].max())
        assert int(on_top.sum()) == 2, "a flat top is two vertices, a corner is one"

    def test_the_flats_are_what_the_authored_number_measures(self, spec):
        """Across the flats, not corner to corner — how a plate is specified.

        ⚠️ Sized from `plate_extent_m` rather than from literals, so
        `octagon_height_m` is actually in the call. Passing `0.3, 0.3` by hand
        and asserting 0.6 would hold even if the extent read the wrong field.
        """
        half_w, half_h = plate_extent_m(spec, SIGN_OCTAGON)
        (polygon,) = layer_polygons(spec, SIGN_OCTAGON, 1.0, half_w, half_h)
        for axis in (0, 1):
            span = polygon[:, axis].max() - polygon[:, axis].min()
            assert math.isclose(span, spec.octagon_height_m)

    # ⚠️ **No winding test here on purpose.** `SIGN_OCTAGON` is in
    # `SIGN_DRAWINGS`, so `test_every_layer_polygon_is_wound_counter_clockwise`
    # and the convexity sweep already cover it — which is what those sweeps are
    # for, and a hand-written copy could only ever agree with them.


def _knockout_cell(*, hole: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """A red plate with paper knocked out of it, and the plate's own mask.

    `hole=False` keeps the field solid, which is what the crop-bounding test
    needs: the only paper left is outside the plate.
    """
    cell = np.full((20, 20, 3), 255, dtype=np.uint8)
    cell[5:15, 5:15] = (200, 30, 30)
    if hole:
        cell[8:12, 8:12] = 255
    plate = np.zeros((20, 20), dtype=bool)
    plate[5:15, 5:15] = True
    return cell, plate


def _face(glyph: str, field: str = "red") -> SignFace:
    return SignFace(
        plate=SIGN_OCTAGON,
        layers=(
            SignLayer(draw=SIGN_OCTAGON, colour=field, size=1.0),
            SignLayer(draw=SIGN_TEXT, colour=glyph, size=1.0),
        ),
        rank=0,
        mirror_by_side=False,
        faces_against_traffic=False,
    )


class TestWhichWayTheLetteringIsCutOut:
    """🔴 `Q68`: TD draws lettering both ways, and one of them read as zero.

    `TS102` is black ink on a white field; `TS101` is white knocked out of a
    solid red octagon. The crop that finds the first returns 0.0000 everywhere
    on the second — `black` ink covers **0.0000** of `TS101`'s cell — so
    `_ink_box` handed back `None` and `build_atlas` refused a face that is
    entirely lettering. `Q67` found `TS414` shipped in negative for the same
    reason: the pipeline assumed one polarity and TD uses two.
    """

    def test_the_livery_comes_off_the_face_and_not_off_a_default(self, spec):
        """🔴 **Both colours were hardcoded to black-on-white.** The `text`
        layer's own `colour` went unread, and the field is the layer beneath."""
        livery = _livery(spec, _face("white", field="red"))
        assert tuple(int(v) for v in livery.glyph_rgb) == spec.colours["white"]
        assert tuple(int(v) for v in livery.field_rgb) == spec.colours["red"]

    def test_lighter_than_its_field_is_a_knockout(self, spec):
        """⚠️ **Derived from the livery, never from a colour's NAME.** A second
        city's STOP is its own publisher's, so `"white"` is not a string this
        may test for — hard rule 3. Both shipped pairs, so the assertion guards
        the polarities that actually render: `TS101` white-on-red and `TS102`
        black-on-white."""
        assert _livery(spec, _face("white", field="red")).knockout
        assert not _livery(spec, _face("black", field="white")).knockout

    def test_the_brightest_channel_is_not_the_test(self, spec):
        """🔴 **The regression guard for a tie that ships.** The first version
        compared `max()`, and in this palette `white` `#f0f0ea` and `yellow`
        `#f0c020` are **both 240** — so a white glyph on a yellow field read as
        ink, took the wrong crop and would have baked a blank cell. `yellow` is
        real livery (`TS589`'s border), so the face is reachable config, and
        `colour.luminance` separates them 0.87 to 0.56."""
        white = np.asarray(spec.colours["white"], dtype=float)
        yellow = np.asarray(spec.colours["yellow"], dtype=float)
        assert white.max() == yellow.max(), "the tie is the point; pick another pair if it moves"
        assert _livery(spec, _face("white", field="yellow")).knockout

    def test_a_knockout_reads_the_paper_and_the_other_reads_the_ink(self):
        """The two polarities on one cell, which is the clearest statement of
        why this cannot be a single rule: each returns zero where the other
        returns the glyph."""
        cell, plate = _knockout_cell()
        knocked = _coverage(cell, plate, knockout=True)
        assert knocked[9, 9] > 0.9, "the knocked-out paper is the glyph"
        assert knocked[6, 6] < 0.2, "the red field is not"

        inked = _coverage(cell, plate, knockout=False)
        assert inked.max() == 0.0, "read the other way, a red plate carries no ink at all"

    def test_the_plate_body_bounds_the_crop(self):
        """⚠️ **An octagon's bounding box has paper in its corners**, and on a
        knockout paper is what the glyph is made of — so a crop crossing the
        plate edge reads the corners as lettering and returns the whole plate."""
        cell, plate = _knockout_cell(hole=False)
        assert _coverage(cell, plate, knockout=True)[0, 0] == 0.0

    def test_the_bake_lays_the_face_own_colours_down(self, spec):
        """🔴 **The one place `TS101`'s livery actually lands**, and the failure
        it guards is a colour swap — which `_livery` returning two same-shaped
        arrays used to make a one-character mistake."""
        livery = _livery(spec, _face("white", field="red"))
        covered = _bake(np.ones((4, 4)), livery, 2)
        bare = _bake(np.zeros((4, 4)), livery, 2)
        assert tuple(int(v) for v in covered[0, 0]) == spec.colours["white"]
        assert tuple(int(v) for v in bare[0, 0]) == spec.colours["red"]

    def test_a_coloured_ink_on_paper_is_read_as_ink(self, spec):
        """`TS323`'s red minibus on white (`P3-92`): the black-ink reading
        forces a red cast to zero, so a coloured glyph baked a blank cell."""
        livery = _livery(spec, _face("red", field="white"))
        assert livery.chromatic and not livery.knockout
        assert not _livery(spec, _face("black", field="white")).chromatic
        assert not _livery(spec, _face("white", field="red")).chromatic
        cell = np.full((4, 4, 3), 255, dtype=np.uint8)
        cell[1, 1] = (255, 0, 0)
        plate = np.ones((4, 4), dtype=bool)
        assert _coverage(cell, plate, knockout=False)[1, 1] == 0.0
        inked = _coverage(cell, plate, knockout=False, chromatic=True)
        assert inked[1, 1] == 1.0 and inked[0, 0] == 0.0

    def test_an_accent_is_the_cells_red_and_bakes_in_its_own_colour(self, spec):
        """`TS3643`: black figures, a red taxi, white words on the taxi."""
        cell = np.full((2, 2, 3), 255, dtype=np.uint8)
        cell[0, 0] = (255, 0, 0)
        cell[0, 1] = (0, 0, 0)
        plate = np.ones((2, 2), dtype=bool)
        accent = _accent(cell, plate)
        assert accent.tolist() == [[1.0, 0.0], [0.0, 0.0]]
        face = _face("black", field="white")
        layers = (face.layers[0], SignLayer(SIGN_TEXT, "black", 1.0, accent="red"))
        livery = _livery(spec, dataclasses.replace(face, layers=layers))
        baked = _bake(_coverage(cell, plate, knockout=False), livery, 2, accent)
        assert tuple(int(v) for v in baked[0, 0]) == spec.colours["red"]
        assert tuple(int(v) for v in baked[0, 1]) == spec.colours["black"]
        assert tuple(int(v) for v in baked[1, 1]) == spec.colours["white"]
        # Between the red and the black a texel is half each, with no paper.
        edge = np.full((2, 2, 3), (128, 0, 0), dtype=np.uint8)
        black = _coverage(edge, plate, knockout=False, keep_red=True)
        mixed = _bake(black, livery, 2, _accent(edge, plate))[0, 0]
        halves = 0.5 * (np.asarray(spec.colours["red"]) + np.asarray(spec.colours["black"]))
        assert mixed == pytest.approx(halves, abs=2.0)

    def test_an_accent_beside_anything_but_black_ink_is_refused(self, spec):
        face = _face("white", field="red")
        layers = (face.layers[0], SignLayer(SIGN_TEXT, "white", 1.0, accent="red"))
        with pytest.raises(ValueError, match="accent"):
            _livery(spec, dataclasses.replace(face, layers=layers))

    def test_an_accent_off_a_text_layer_fails_the_load(self, tmp_path):
        block = {**BLOCK, "faces": {**BLOCK["faces"]}}
        block["faces"]["TS999"] = {
            "plate": "triangle_down",
            "layers": [{"draw": "triangle_down", "colour": "white", "accent": "red", "size": 1.0}],
        }
        with pytest.raises(ValueError, match="accent"):
            city_with(tmp_path, block)

    def test_a_face_whose_words_have_no_field_fails_the_load(self, tmp_path):
        """🔴 **The field is the layer beneath the words**, so a leading `text`
        layer has nothing to bake over. `sign_text.py` would have to invent a
        colour, and the one it invented before `TS101` was white — which on a
        red plate is a white box with the words in it, rendering as a sticker
        stuck to the sign."""
        block = {**BLOCK, "text_cell_px": 64, "text_source": "stands"}
        block["faces"] = {**BLOCK["faces"]}
        block["faces"]["TS999"] = {
            "plate": "triangle_down",
            "layers": [{"draw": "text", "colour": "white", "size": 1.0}],
        }
        with pytest.raises(ValueError, match="beneath"):
            city_with(tmp_path, block)

    def test_a_face_may_not_carry_two_text_layers(self, tmp_path):
        """⚠️ **One cell is baked per face and `_draw_plate` gives it to every
        `text` layer**, so a second would repeat the first's words and ignore
        its own `colour` — the same phrase twice on one plate, rendering
        perfectly. `_livery` reads the first layer and would never see it."""
        block = {**BLOCK, "text_cell_px": 64, "text_source": "stands"}
        block["faces"] = {**BLOCK["faces"]}
        block["faces"]["TS999"] = {
            "plate": "triangle_down",
            "layers": [
                {"draw": "triangle_down", "colour": "white", "size": 1.0},
                {"draw": "text", "colour": "black", "size": 1.0},
                {"draw": "text", "colour": "red", "size": 1.0},
            ],
        }
        with pytest.raises(ValueError, match="more than one text layer"):
            city_with(tmp_path, block)


class TestTheCityCodesSpeakThisModulesVocabulary:
    """`hongkong.TURN_PROHIBITIONS` maps TD codes to `signs.py`'s movement
    words. A value outside that vocabulary would match no movement and read as
    a permanent disagreement. Guarded by a test rather than the module-scope
    `assert` it replaces, because `python -O` strips asserts and this repo
    explicitly codes for optimised runs (`fetch.py`'s `-OO` note)."""

    def test_every_prohibition_names_a_known_movement(self) -> None:
        assert set(_TURN_PROHIBITIONS.values()) <= {_TURN_LEFT, _TURN_RIGHT, _TURN_U}


class TestTheLibraryStandsWhereThePlatesWere:
    """`P5-2`: a face is drawn once at the origin and placed by a compass
    rotation, and that must be the plate `_draw_plate` would have drawn in
    place — or `triangles`, `aabb` and the frame are all an estimate.

    ⚠️ `gltf.placed_positions` is the ETL's one statement of the convention and
    `GeneratedLandmarks.placement_of` is the engine's; they meet in the A/B
    frame. Flipping the rotation's sign fails the cases at 47 and 291.5 — a
    facing of 0 or 180 is invariant under it, which is why the parametrisation
    carries two of each.
    """

    # 4 dp of position rounding, plus a little for the rotation itself.
    TOLERANCE = 2.0 * 10.0**-PLACEMENT_DP

    @pytest.mark.parametrize("facing_deg", [0.0, 47.0, 180.0, 291.5])
    def test_a_placed_library_plate_is_the_plate_drawn_in_place(self, spec, facing_deg):
        face = spec.faces["TS115"]
        centre = np.array([12.25, 3.5, -7.75])
        in_place = ColouredBuilder(SIGNS_MATERIAL)
        _draw_plate(in_place, spec, face, centre, facing_deg, -1.0)
        library = ColouredBuilder(SIGNS_MATERIAL)
        _draw_plate(library, spec, face, np.zeros(3), 0.0, -1.0)
        drawn = in_place.build("in_place")
        variant = library.build(variant_name("TS115", False))
        assert drawn is not None and variant is not None
        placed = stood_positions(variant, placement(variant.name, centre, facing_deg))
        # The same builder in the same order, so rows correspond; the rounding
        # in `placement` is the only slack.
        assert np.allclose(placed, drawn.positions, atol=self.TOLERANCE)
        assert np.array_equal(variant.triangles, drawn.triangles)

    def test_a_mirrored_board_is_its_own_mesh_placed_like_any_other(self, spec):
        """A negative scale would flip winding under `cull_back`; the mirror is
        drawn into the mesh and the placement carries no scale at all."""
        face = spec.faces["TS414"]
        centre = np.array([-3.0, 2.0, 40.0])
        in_place = ColouredBuilder(SIGNS_MATERIAL)
        _draw_plate(in_place, spec, face, centre, 123.0, 1.0)
        library = ColouredBuilder(SIGNS_MATERIAL)
        _draw_plate(library, spec, face, np.zeros(3), 0.0, 1.0)
        drawn = in_place.build("in_place")
        mirrored = library.build(variant_name("TS414", True))
        assert drawn is not None and mirrored is not None
        assert mirrored.name != variant_name("TS414", False)
        entry = placement(mirrored.name, centre, 123.0)
        assert "scale" not in entry
        assert np.allclose(stood_positions(mirrored, entry), drawn.positions, atol=self.TOLERANCE)
        assert facing_away(mirrored) == 0

    def test_a_placed_unit_pole_is_the_pole_drawn_in_place(self, spec):
        in_place = ColouredBuilder(SIGNS_MATERIAL)
        _draw_pole(in_place, spec, 4.0, -7.0, 2.0, 5.5)
        library = ColouredBuilder(SIGNS_MATERIAL)
        _draw_pole(library, spec, 0.0, 0.0, 0.0, 1.0)
        drawn = in_place.build("in_place")
        unit = library.build(SIGNS_POLE_MESH_NAME)
        assert drawn is not None and unit is not None
        # The library pole runs from y=0 to y=1, so its stand is the base and
        # its `Y` scale is the height — 3.5 here, top 5.5 over base 2.0.
        entry = placement(unit.name, np.array([4.0, 2.0, -7.0]), 0.0, scale=[1.0, 3.5, 1.0])
        assert np.allclose(stood_positions(unit, entry), drawn.positions, atol=self.TOLERANCE)
        # A positive scale keeps the winding the pole was built with.
        assert facing_away(unit) == 0

    def test_the_lettering_prefix_names_only_lettering(self):
        """`is_text_mesh` is the inverse of `text_mesh_name` and nothing else
        satisfies it — `verify_signs.gd` classifies by the same prefix."""
        assert is_text_mesh(text_mesh_name("TS102"))
        assert not is_text_mesh(variant_name("TS102", False))
        assert not is_text_mesh(variant_name("TS414", True))
        assert not is_text_mesh(SIGNS_POLE_MESH_NAME)
