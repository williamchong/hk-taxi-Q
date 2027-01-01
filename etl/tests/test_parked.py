"""`pipeline/parked.py` — the parked roster (`P3-71`, `Q161`).

⚠️ **Every failure this stage has renders as a perfectly parked car.** A car
facing against its kerb's flow, a van standing in the lane, a fill that
ignores a double yellow, a bay refused for a bar meant for the fill — each is
a plausible street. So what is asserted is the arithmetic nothing downstream
can see: the side and the flow, the lateral stand, the windows from both
sides, the refusals in their order and the partition they close, and the
fill's determinism — the same inputs place the same cars, so a battery diff
moves only on a real change.
"""

from __future__ import annotations

import copy
import dataclasses
import itertools
import math
import re
from pathlib import Path
from types import MappingProxyType
from typing import Any, ClassVar

import numpy as np
import pytest
import shapely
import yaml

from pipeline import parked as parked_stage
from pipeline.busroutes import (
    BUS_ROUTES_NAME,
    BUS_ROUTES_SCHEMA,
    BUSROUTES_MANIFEST_NAME,
    BUSROUTES_MANIFEST_SCHEMA,
)
from pipeline.config import (
    ALWAYS,
    SOURCE_BAY,
    SOURCE_FILL,
    SOURCE_FRONTAGE,
    SOURCE_LAYBY,
    SOURCE_STAND,
    SOURCE_STOP,
    SOURCE_TERMINAL,
    Terminals,
    load_config,
)
from pipeline.documents import write_document
from pipeline.drawnroad import ribbons
from pipeline.parked import (
    Candidate,
    ParkedReport,
    Passing,
    _complement,
    _fill_candidates,
    _flow_heading,
    _footprint,
    _in_a_stop,
    _layby_candidates,
    _licence,
    _region_licences,
    _Room,
    _room_needed,
    _route_passing,
    _route_room,
    _share_an_hour,
    _stand,
    _stop_kerbs,
    _Street,
    _tram_path,
    _widest,
    hour_windows,
    in_window,
)
from pipeline.tramlines import (
    TRAM_LINES_NAME,
    TRAM_LINES_SCHEMA,
    TRAMLINES_MANIFEST_NAME,
    TRAMLINES_MANIFEST_SCHEMA,
)
from tests.helpers import CITY_YAML
from tests.test_surface import _edge

BLOCK: dict[str, Any] = {
    "library": "res://assets/authored/vehicles/parked.glb",
    "vehicles": {
        "car": {"length_m": 4.5, "width_m": 1.8, "meshes": ["car_a", "car_b"]},
        "van": {"length_m": 4.7, "width_m": 1.8},
        "bus": {"length_m": 12.0, "width_m": 2.5},
        "taxi": {"length_m": 4.7, "width_m": 1.7},
        "tram": {"length_m": 8.6, "width_m": 2.0},
        "motorcycle": {"length_m": 2.1, "width_m": 0.8, "gap_m": 0.2, "across": True},
    },
    "stops": [
        {
            "source": "bus_stops",
            "crs": "EPSG:4326",
            "kind": "bus",
            "chance": 0.35,
            "max_snap_m": 12.0,
        }
    ],
    "stands": {"taxi_stand": {"kind": "taxi", "queue": 2, "pitch_m": 6.5}},
    "frontage": {
        "classes": {
            "hotel": {"match": ["Hotel"], "kinds": ["taxi"]},
            "office": {"match": ["Centre", "Tower"], "kinds": ["van"], "hours": [8, 19]},
        },
        "max_distance_m": 15.0,
        "pitch_m": 14.0,
    },
    "fill": {
        "share": 0.5,
        "pitch_m": 7.0,
        "kinds": {"car": 0.8, "van": 0.2},
        "single_yellow_hours": [7, 19],
        "hours_by_kind": {"van": [8, 19]},
    },
    "laybys": {
        "min_bulge_m": 1.8,
        "max_bulge_m": 4.0,
        "min_run_m": 8.0,
        "max_run_m": 90.0,
        "pitch_m": 7.0,
        "kinds": {"car": 0.7, "taxi": 0.3},
        "chance": 0.6,
    },
    "slow_streets": {
        "street_classes": ["minor"],
        "max_speed_kph": 50,
        "bus_lane": False,
        "min_lanes": 2,
        "on_structure": False,
    },
    "clearances": {
        "kerb_gap_m": 0.25,
        "junction_m": 10.0,
        "fare_m": 25.0,
        "crossing_m": 5.0,
        "gap_m": 0.4,
        "lane_width_m": 3.0,
        "row_lanes": 1,
        "route_side_m": 0.3,
        "traffic_kind": "car",
        "room_merge_m": 6.0,
    },
}


def city_with(tmp_path, block: dict[str, Any] | None):
    document = yaml.safe_load(CITY_YAML)
    if block is not None:
        document["parked"] = block
    path = tmp_path / "testville.yaml"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    return load_config(path)


def mutated(tmp_path, mutate):
    block = copy.deepcopy(BLOCK)
    mutate(block)
    return city_with(tmp_path, block)


@pytest.fixture
def spec(tmp_path):
    return city_with(tmp_path, BLOCK).parked


# A straight 200 m two-way street running north, 12 m kerb to kerb (two
# lanes and room to park both sides), and a one-way one beside it.
def _graph(direction: str = "both", width_m: float = 12.0, lanes: int = 2, **more) -> dict:
    return {
        "edges": [
            _edge(
                7,
                0,
                1,
                [[0.0, 0.0, 0.0], [0.0, 0.0, -200.0]],
                direction=direction,
                width_m=width_m,
                lanes=lanes,
                kerbside=[],
                **({"street_class": "minor", "speed_limit_kph": 50, "bus_lane": False} | more),
            )
        ]
    }


def _surface(half_width_m: float = 6.0, **row) -> dict:
    return {
        "carriageway": [
            {
                "edge": 7,
                "half_width_m": [half_width_m, half_width_m],
                "offset_m": [0.0, 0.0],
                "trim_m": [0.0, 0.0],
            }
            | row
        ]
    }


def _street(graph: dict, surface: dict) -> _Street:
    return _Street(graph, surface, ribbons(graph, surface))


def _candidate(kind: str, t: float, side: float, source: str = SOURCE_BAY, **more) -> Candidate:
    return Candidate(kind, source, 7, t, side, ALWAYS, 1.0, **more)


class TestTheWindow:
    """`in_window` is restated in `parked_roster.gd`; both sides of every bar."""

    def test_no_window_is_always(self) -> None:
        assert in_window(3.0, ALWAYS)

    def test_a_day_window_includes_its_start_and_excludes_its_end(self) -> None:
        assert in_window(8.0, (8.0, 19.0))
        assert in_window(18.99, (8.0, 19.0))
        assert not in_window(19.0, (8.0, 19.0))
        assert not in_window(7.99, (8.0, 19.0))

    def test_a_night_window_wraps_midnight(self) -> None:
        night = _complement((7.0, 19.0))
        assert night == (19.0, 7.0)
        assert in_window(23.0, night) and in_window(0.0, night) and in_window(3.0, night)
        assert not in_window(12.0, night)


class TestTheTerminus:
    """A bus terminus's queue follows its departures (the user's call 2026-11-06)."""

    TERMINALS = Terminals(kind="bus", layover_min=10.0, queue=4, pitch_m=13.5, max_snap_m=15.0)

    def test_the_queue_is_departures_times_the_layover_capped(self) -> None:
        waiting = self.TERMINALS.waiting
        assert waiting(0) == 0
        assert waiting(1) == 1
        assert waiting(6) == 1
        assert waiting(7) == 2
        assert waiting(77) == 4

    def test_a_rank_hours_are_its_runs_through_midnight_as_one(self) -> None:
        hours = [False] * 24
        for hour in (22, 23, 0, 1, 8, 9):
            hours[hour] = True
        assert hour_windows(hours) == [(8.0, 10.0), (22.0, 2.0)]
        for window in hour_windows(hours):
            assert window is not None
        flagged = [any(in_window(h + 0.5, w) for w in hour_windows(hours)) for h in range(24)]
        assert flagged == hours

    def test_every_hour_is_always_and_none_is_no_window(self) -> None:
        assert hour_windows([True] * 24) == [ALWAYS]
        assert hour_windows([False] * 24) == []

    @staticmethod
    def _routes(tmp_path, stops: list[dict[str, Any]], per_hour: dict[int, int]) -> None:
        """`busroutes`' two documents, each stop the first of a route of its own."""
        write_document(
            tmp_path / BUSROUTES_MANIFEST_NAME,
            {"schema_version": BUSROUTES_MANIFEST_SCHEMA, "document": BUS_ROUTES_NAME},
        )
        hours = [per_hour.get(hour, 0) for hour in range(24)]
        routes = [
            {"kind": "bus", "per_hour": hours, "stops": [stop | {"seq": 1}]} for stop in stops
        ]
        write_document(
            tmp_path / BUS_ROUTES_NAME, {"schema_version": BUS_ROUTES_SCHEMA, "routes": routes}
        )

    def _candidates(self, spec, tmp_path) -> tuple[list[Candidate], ParkedReport]:
        report = ParkedReport()
        spec = dataclasses.replace(spec, terminals=self.TERMINALS)
        routes = parked_stage._read_routes(tmp_path)
        found = parked_stage._terminal_candidates(
            spec, _street(_graph(), _surface()), routes, report
        )
        return found, report

    def test_a_manifest_naming_no_document_stands_no_terminus(self, spec, tmp_path) -> None:
        # A later build that kept no route, beside a stale `bus_routes.json`
        # (the review, 2026-11-06): the manifest is what says there is none.
        self._routes(tmp_path, [{"stop_id": "A", "edge": 7, "t": 0.5, "side": 1.0}], {8: 7})
        write_document(
            tmp_path / BUSROUTES_MANIFEST_NAME,
            {"schema_version": BUSROUTES_MANIFEST_SCHEMA, "document": None},
        )
        found, report = self._candidates(spec, tmp_path)
        assert found == []
        assert report.terminals_read == 0

    def test_a_terminus_is_resnapped_or_unsnapped_never_both(self, spec, tmp_path) -> None:
        stops = [
            # Laid back 4 m past the kerb: within `max_snap_m` of the edge.
            {"stop_id": "near", "edge": -1, "plan": [10.0, -100.0]},
            # Far from any edge.
            {"stop_id": "far", "edge": -1, "plan": [60.0, -100.0]},
            # Snapped by `busroutes` onto an edge this street holds no ribbon for.
            {"stop_id": "gone", "edge": 99, "t": 0.5, "side": 1.0, "plan": [0.0, -100.0]},
        ]
        self._routes(tmp_path, stops, {8: 1})
        found, report = self._candidates(spec, tmp_path)
        assert report.terminals_read == 3
        assert report.terminals_resnapped == 1
        assert report.terminals_unsnapped == 2
        assert [candidate.edge for candidate in found] == [7]

    def test_each_rank_stands_in_its_own_hours(self, spec, tmp_path) -> None:
        self._routes(tmp_path, [{"stop_id": "A", "edge": 7, "t": 0.5, "side": 1.0}], {8: 7, 9: 1})
        found, report = self._candidates(spec, tmp_path)
        # 7 departures keep two buses over at 08:00, one at 09:00.
        assert [candidate.hours for candidate in found] == [(8.0, 10.0), (8.0, 9.0)]
        assert report.terminal_off_edge == 0
        apart_m = abs(found[0].t - found[1].t) * 200.0
        assert apart_m == pytest.approx(self.TERMINALS.pitch_m)

    def test_a_queue_past_the_edge_end_is_counted_off_the_edge(self, spec, tmp_path) -> None:
        stops = [
            {"stop_id": "start", "edge": 7, "t": 0.02, "side": 1.0},
            {"stop_id": "end", "edge": 7, "t": 0.98, "side": 1.0},
        ]
        self._routes(tmp_path, stops, {8: 77})
        found, report = self._candidates(spec, tmp_path)
        asked = 2 * self.TERMINALS.queue
        # The partition closes: every rank asked stands or is counted off the edge.
        assert len(found) + report.terminal_off_edge == asked
        assert report.terminal_off_edge > 0


class TestTheSideAndTheFlow:
    """🔴 The trap: a car facing against its kerb's flow is a perfectly drawn car."""

    def test_the_nearside_faces_with_the_edge(self) -> None:
        street = _street(_graph(), _surface())
        assert _flow_heading(street, 7, 0.5, 1.0) == pytest.approx(0.0)

    def test_the_offside_of_a_two_way_edge_faces_against_it(self) -> None:
        street = _street(_graph(), _surface())
        assert _flow_heading(street, 7, 0.5, -1.0) == pytest.approx(180.0)

    def test_both_kerbs_of_a_one_way_street_face_the_way_it_runs(self) -> None:
        street = _street(_graph(direction="forward"), _surface())
        assert _flow_heading(street, 7, 0.5, -1.0) == pytest.approx(0.0)

    def test_a_motorcycle_stands_nose_to_its_kerb(self, spec) -> None:
        street = _street(_graph(), _surface())
        near = _stand(street, spec, _candidate("motorcycle", 0.5, 1.0))
        off = _stand(street, spec, _candidate("motorcycle", 0.5, -1.0))
        assert not isinstance(near, str) and not isinstance(off, str)
        # The nearside is west of a northbound edge: nose west (270), and the
        # offside nose east (90).
        assert near.rot_y_deg == pytest.approx(270.0)
        assert off.rot_y_deg == pytest.approx(90.0)


class TestWhereItStands:
    def test_a_car_stands_kerb_gap_off_the_kerb_on_its_side(self, spec) -> None:
        street = _street(_graph(), _surface(half_width_m=6.0))
        stood = _stand(street, spec, _candidate("car", 0.5, 1.0))
        assert not isinstance(stood, str)
        # Nearside of a northbound edge is -x; the kerb at 6 m, the gap 0.25,
        # half a car 0.9: the centre is 4.85 m out.
        assert stood.x == pytest.approx(-(6.0 - 0.25 - 0.9))
        assert stood.z == pytest.approx(-100.0)
        low, high = stood.footprint.bounds[0], stood.footprint.bounds[2]
        assert low == pytest.approx(-5.75) and high == pytest.approx(-3.95)

    def test_a_motorcycle_takes_its_length_off_the_road(self, spec) -> None:
        street = _street(_graph(), _surface(half_width_m=6.0))
        stood = _stand(street, spec, _candidate("motorcycle", 0.5, 1.0))
        assert not isinstance(stood, str)
        assert stood.x == pytest.approx(-(6.0 - 0.25 - 1.05))

    def test_the_footprint_is_the_vehicle_turned_to_its_bearing(self) -> None:
        box = _footprint(10.0, 20.0, 90.0, 4.0, 2.0)
        minx, minz, maxx, maxz = box.bounds
        # Nose east: four metres along x, two across z.
        assert (maxx - minx, maxz - minz) == pytest.approx((4.0, 2.0))
        assert box.centroid.x == pytest.approx(10.0) and box.centroid.y == pytest.approx(20.0)


class TestTheRefusals:
    def test_a_fill_slot_inside_the_junction_setback_is_refused(self, spec) -> None:
        street = _street(_graph(), _surface())
        # 5 m from the start: inside junction_m (10) plus half a car.
        assert _stand(street, spec, _candidate("car", 0.025, 1.0, SOURCE_FILL)) == "at_junction"
        assert not isinstance(_stand(street, spec, _candidate("car", 0.1, 1.0, SOURCE_FILL)), str)

    def test_a_published_bay_stands_where_the_fill_may_not(self, spec) -> None:
        """A bay is where the publisher put it: only the trim refuses it."""
        street = _street(_graph(), _surface())
        assert not isinstance(_stand(street, spec, _candidate("car", 0.025, 1.0)), str)

    def test_the_trim_refuses_a_bay_too(self, spec) -> None:
        street = _street(_graph(), _surface(trim_m=[20.0, 0.0]))
        assert _stand(street, spec, _candidate("car", 0.05, 1.0)) == "at_junction"

    def test_a_narrow_road_refuses_the_fill_and_counts_the_bay(self, spec) -> None:
        # 4.5 m kerb to kerb, two lanes: a row keeps one 3.0 m lane, and a
        # car plus its gap leaves 2.45 — less.
        street = _street(_graph(width_m=4.5), _surface(half_width_m=2.25))
        assert _stand(street, spec, _candidate("car", 0.5, 1.0, SOURCE_FILL)) == "too_narrow"
        bay = _stand(street, spec, _candidate("car", 0.5, 1.0))
        assert not isinstance(bay, str) and bay.lane_room_m < 0.0

    def test_a_row_keeps_one_lane_fewer_than_authored(self, spec) -> None:
        """Hong Kong's 6.4 m two-way back street: two lanes authored, one row
        parked, one lane left to pass in."""
        street = _street(_graph(width_m=6.4), _surface(half_width_m=3.2))
        one = _stand(street, spec, _candidate("car", 0.5, 1.0, SOURCE_FILL, rows=1))
        assert not isinstance(one, str) and one.lane_room_m == pytest.approx(6.4 - 2.05 - 3.0)
        # A second row prices the first's width too: 6.4 - 4.1 - 3.0 < 0.
        two = _stand(street, spec, _candidate("car", 0.5, 1.0, SOURCE_FILL, rows=2))
        assert two == "too_narrow"

    def test_a_route_stop_road_keeps_its_way_a_bus_wide(self, spec) -> None:
        """`Q295`: Causeway Bay's e158, two-way, 10.1 m, a car filled on one
        kerb leaving its half 3.0 m where a bus passes in 2.5 + 2 x 0.3."""
        street = _street(_graph(width_m=10.1), _surface(half_width_m=5.05))
        room = {7: 3.1}
        fill = _candidate("car", 0.5, 1.0, SOURCE_FILL, rows=1)
        assert _stand(street, spec, fill, room) == "narrow_for_route"
        # The offside's half is the other way's, priced the same.
        offside = _candidate("car", 0.5, -1.0, SOURCE_FILL, rows=1)
        assert _stand(street, spec, offside, room) == "narrow_for_route"
        # Off a route's road, and a bay the publisher drew, it stands.
        assert not isinstance(_stand(street, spec, fill), str)
        assert not isinstance(_stand(street, spec, fill, {8: 3.1}), str)
        assert not isinstance(_stand(street, spec, _candidate("car", 0.5, 1.0), room), str)
        # A half with the room keeps it.
        assert not isinstance(_stand(street, spec, fill, {7: 2.9}), str)

    def test_a_one_way_route_road_prices_every_row_in_its_way(self, spec) -> None:
        street = _street(_graph(direction="forward", width_m=8.0), _surface(half_width_m=4.0))
        one = _candidate("car", 0.5, 1.0, SOURCE_FILL, rows=1)
        two = _candidate("car", 0.5, 1.0, SOURCE_FILL, rows=2)
        # 8.0 - 2.05 = 5.95 past one row; 8.0 - 4.1 = 3.9 past two.
        assert not isinstance(_stand(street, spec, one, {7: 5.9}), str)
        assert _stand(street, spec, two, {7: 5.9}) == "narrow_for_route"

    def test_the_route_room_is_its_widest_vehicle_on_each_stop_road(self, spec) -> None:
        routes = [
            {"kind": "taxi", "stops": [{"edge": 7}, {"edge": 9}]},
            {"kind": "bus", "stops": [{"edge": 7}, {"edge": -1}]},
        ]
        room = _route_room(spec, routes)
        # The unsnapped stop (-1) holds no road.
        assert room == pytest.approx({7: 2.5 + 0.6, 9: 1.7 + 0.6})
        with pytest.raises(KeyError):
            _route_room(spec, [{"kind": "ferry", "stops": [{"edge": 11}]}])

    def test_a_hidden_kerb_stands_nothing(self, spec) -> None:
        street = _street(_graph(), _surface(kerb_hidden_m={"near": [[90.0, 110.0]], "off": []}))
        assert _stand(street, spec, _candidate("car", 0.5, 1.0)) == "kerb_hidden"
        assert not isinstance(_stand(street, spec, _candidate("car", 0.5, -1.0)), str)


class TestTheRoomLeft:
    """`Q296`: the room an invented vehicle leaves is measured against what
    already stands, never taken from the rows it planned for itself."""

    # Causeway Bay's e197: one way, 6.1 m, a published bay on the offside.
    def _street(self) -> _Street:
        return _street(_graph(direction="forward", width_m=6.1), _surface(half_width_m=3.05))

    def _stood(self, street, spec, candidate) -> shapely.Polygon:
        placed = _stand(street, spec, candidate)
        assert not isinstance(placed, str)
        return placed.footprint

    def test_a_fill_car_across_from_a_bay_leaves_no_car_its_way(self, spec) -> None:
        street = self._street()
        room = _Room(street, None, 6.0)
        fill = self._stood(street, spec, _candidate("car", 0.5, 1.0, SOURCE_FILL))
        # Alone it leaves 6.1 - 2.05: the arithmetic `_stand` does.
        assert room.left_m(7, fill, (ALWAYS,)) == pytest.approx(6.1 - 2.05)
        room.take(7, self._stood(street, spec, _candidate("car", 0.5, -1.0)), (ALWAYS,))
        # With the bay opposite, 6.1 - 2 x 2.05 = 2.0 of the 2.4 a car needs.
        assert room.left_m(7, fill, (ALWAYS,)) == pytest.approx(6.1 - 4.1)

    def test_rows_a_few_metres_apart_are_one_wall_and_far_apart_are_not(self, spec) -> None:
        street = self._street()
        room = _Room(street, None, 6.0)
        # The bay 10 m on: 5.5 m of road between its tail and the fill's nose,
        # so a station within 6 m of both sees both.
        room.take(7, self._stood(street, spec, _candidate("car", 0.55, -1.0)), (ALWAYS,))
        fill = self._stood(street, spec, _candidate("car", 0.5, 1.0, SOURCE_FILL))
        assert room.left_m(7, fill, (ALWAYS,)) == pytest.approx(6.1 - 4.1)
        # 40 m on, no station is within 6 m of both.
        far = _Room(street, None, 6.0)
        far.take(7, self._stood(street, spec, _candidate("car", 0.7, -1.0)), (ALWAYS,))
        assert far.left_m(7, fill, (ALWAYS,)) == pytest.approx(6.1 - 2.05)

    def test_vehicles_that_never_stand_together_pinch_nothing(self, spec) -> None:
        street = self._street()
        room = _Room(street, None, 6.0)
        bay = self._stood(street, spec, _candidate("car", 0.5, -1.0))
        room.take(7, bay, ((8.0, 19.0),))
        fill = self._stood(street, spec, _candidate("car", 0.5, 1.0, SOURCE_FILL))
        assert room.left_m(7, fill, ((19.0, 7.0),)) == pytest.approx(6.1 - 2.05)
        assert room.left_m(7, fill, ((18.0, 7.0),)) == pytest.approx(6.1 - 4.1)
        # A second window of the same vehicle counts.
        assert room.left_m(7, fill, ((19.0, 7.0), (9.0, 10.0))) == pytest.approx(6.1 - 4.1)

    def test_the_asphalt_is_the_road_where_a_region_draws_it(self, spec) -> None:
        """An edge's own kerbs are a share of the road (`Q57`): the asphalt
        runs 2 m on past the offside one here, and the room with it."""
        street = self._street()
        # The edge runs north, so its offside is east, `+x`.
        asphalt = shapely.box(-3.05, -200.0, 5.05, 0.0)
        fill = self._stood(street, spec, _candidate("car", 0.5, 1.0, SOURCE_FILL))
        assert _Room(street, asphalt, 6.0).left_m(7, fill, (ALWAYS,)) == pytest.approx(8.1 - 2.05)

    def test_windows_share_an_hour_when_one_opens_inside_the_other(self) -> None:
        assert _share_an_hour((ALWAYS,), ((8.0, 19.0),))
        assert _share_an_hour(((8.0, 19.0),), ((18.0, 20.0),))
        assert _share_an_hour(((22.0, 2.0),), ((1.0, 5.0),))
        assert not _share_an_hour(((8.0, 19.0),), ((19.0, 7.0),))
        assert not _share_an_hour(((8.0, 9.0), (12.0, 13.0)), ((9.0, 12.0),))

    def test_the_widest_stretch_is_outside_every_span(self) -> None:
        assert _widest((-3.0, 3.0), []) == pytest.approx(6.0)
        assert _widest((-3.0, 3.0), [(1.0, 2.8), (-2.8, -1.0)]) == pytest.approx(2.0)
        # Past the chord's end, and one inside another.
        assert _widest((-3.0, 3.0), [(2.0, 9.0), (-9.0, -2.5), (2.5, 2.6)]) == pytest.approx(4.5)
        assert _widest((-3.0, 3.0), [(-9.0, 9.0)]) == 0.0

    def test_only_what_the_stage_invents_owes_the_room(self) -> None:
        """A bay, a lay-by, a terminus rank and a stop's own vehicle owe none
        (`Q297`, a stop's vehicle owing it: built and withdrawn)."""
        car, bus = Passing(2.4, 4.5), Passing(3.1, 12.0)
        routes = {7: bus}
        assert _room_needed(_candidate("car", 0.5, 1.0, SOURCE_FILL), car, routes) == [car, bus]
        assert _room_needed(_candidate("car", 0.5, 1.0, SOURCE_FRONTAGE), car, {}) == [car]
        assert _room_needed(_candidate("taxi", 0.5, 1.0, SOURCE_STAND), car, {}) == [car]
        for found in (SOURCE_BAY, SOURCE_LAYBY, SOURCE_TERMINAL, SOURCE_STOP):
            assert _room_needed(_candidate("car", 0.5, 1.0, found), car, routes) == []

    def test_a_stops_vehicle_on_a_two_way_road_owes_the_traffic_its_room(self) -> None:
        """`Q375`: it owes the traffic a way each way and a route its own.
        Nothing else found owes any on a two-way road either."""
        car, bus = Passing(2.4, 4.5), Passing(3.1, 12.0)
        stop = _candidate("minibus", 0.5, 1.0, SOURCE_STOP)
        assert stop.edge == 7
        ways = Passing(4.8, 4.5)
        assert _room_needed(stop, car, {7: bus}, two_way=True) == [ways, bus]
        assert _room_needed(stop, car, {}, two_way=True) == [ways]
        fill = _candidate("car", 0.5, 1.0, SOURCE_FILL)
        assert _room_needed(fill, car, {}, two_way=True) == [car]
        assert _room_needed(stop, car, {7: bus}, two_way=False) == []
        for found in (SOURCE_BAY, SOURCE_LAYBY, SOURCE_TERMINAL):
            assert _room_needed(_candidate("car", 0.5, 1.0, found), car, {}, two_way=True) == []

    def test_nothing_the_stage_draws_stands_in_a_routes_stop(self, spec) -> None:
        """`Q375`: a lay-by at a bus stop is the bus's. The 200 m road's stop
        at 100 m keeps a 12 m bus and 0.4 m each end on its own kerb."""
        street = self._bent()
        routes = [{"kind": "bus", "stops": [{"edge": 7, "t": 0.5, "side": 1}, {"edge": -1}]}]
        kerbs = _stop_kerbs(spec, street, routes)
        assert kerbs == {(7, 1): [(pytest.approx(93.6), pytest.approx(106.4))]}
        for drawn in (SOURCE_LAYBY, SOURCE_FILL, SOURCE_FRONTAGE):
            assert _in_a_stop(spec, street, _candidate("car", 0.5, 1.0, drawn), kerbs)
        # 4.5 m long: its tail at 106.35 m is in, at 106.45 m out.
        assert _in_a_stop(spec, street, _candidate("car", 0.543, 1.0, SOURCE_LAYBY), kerbs)
        assert not _in_a_stop(spec, street, _candidate("car", 0.5435, 1.0, SOURCE_LAYBY), kerbs)
        assert not _in_a_stop(spec, street, _candidate("car", 0.5, -1.0, SOURCE_LAYBY), kerbs)
        for named in (SOURCE_BAY, SOURCE_STOP, SOURCE_TERMINAL, SOURCE_STAND):
            assert not _in_a_stop(spec, street, _candidate("car", 0.5, 1.0, named), kerbs)

    def test_a_route_passes_with_its_longest_vehicle(self, spec) -> None:
        routes = [
            {"kind": "taxi", "stops": [{"edge": 7}, {"edge": 9}]},
            {"kind": "bus", "stops": [{"edge": 7}, {"edge": -1}]},
        ]
        passing = _route_passing(spec, routes, _route_room(spec, routes))
        assert passing[7] == Passing(2.5 + 0.6, 12.0)
        assert passing[9] == Passing(1.7 + 0.6, 4.7)
        assert -1 not in passing

    def _bent(self) -> _Street:
        """A 6.1 m one-way road north for 100 m, then east: a right angle."""
        graph = {
            "edges": [
                _edge(
                    7,
                    0,
                    1,
                    [[0.0, 0.0, 0.0], [0.0, 0.0, -100.0], [100.0, 0.0, -100.0]],
                    direction="forward",
                    width_m=6.1,
                    lanes=2,
                    kerbside=[],
                    street_class="minor",
                    speed_limit_kph=50,
                    bus_lane=False,
                )
            ]
        }
        surface = _surface(half_width_m=3.05)
        surface["carriageway"][0] |= {"half_width_m": [3.05] * 3, "offset_m": [0.0] * 3}
        return _street(graph, surface)

    def test_a_bend_is_read_half_the_passing_vehicles_length_away(self) -> None:
        """`Q307`: read a bus's half-length away for all, a car was refused a
        gap for a corner its own box never reaches."""
        room = _Room(self._bent(), None, 6.0)
        # 5.5 m short of the corner a bus's 6 m is round it and a car's is not.
        assert room.swing_m(7, (90.0, 94.5), 12.0) == pytest.approx(6.0)
        assert room.swing_m(7, (90.0, 94.5), 4.5) == pytest.approx(0.0)
        assert room.swing_m(7, (93.5, 98.0), 4.5) == pytest.approx(2.25)

    def test_a_vehicle_on_a_bend_is_passed_half_a_length_wider(self, spec) -> None:
        """`Q299`: Causeway Bay's e92, a fill car at a right-angle bend a car's
        box swings 2.25 m wide of."""
        street = self._bent()
        room = _Room(street, None, 6.0)
        at_bend = self._stood(street, spec, _candidate("car", 0.48, 1.0, SOURCE_FILL))
        straight = self._stood(street, spec, _candidate("car", 0.2, 1.0, SOURCE_FILL))
        assert room.left_m(7, straight, (ALWAYS,), 4.5) == pytest.approx(6.1 - 2.05)
        assert room.left_m(7, at_bend, (ALWAYS,), 4.5) == pytest.approx(6.1 - 2.05 - 2.25)
        # A bus swings its own half-length, 6 m, and nothing is left.
        assert room.left_m(7, at_bend, (ALWAYS,), 12.0) == pytest.approx(0.0)
        # One already standing there is passed as wide.
        room.take(7, at_bend, (ALWAYS,))
        across = self._stood(street, spec, _candidate("car", 0.48, -1.0))
        assert room.left_m(7, across, (ALWAYS,), 4.5) == pytest.approx(0.0)

    def test_the_side_clearance_is_the_traffics_own(self) -> None:
        """`route_side_m` is `traffic.tres`' `side_clear_m` written a second
        time, for a stage that cannot read a resource."""
        tres = (Path(__file__).resolve().parents[2] / "game/tuning/traffic.tres").read_text()
        side = re.search(r"^side_clear_m = ([0-9.]+)$", tres, re.MULTILINE)
        assert side is not None
        assert load_config().parked.clearances.route_side_m == float(side.group(1))


class TestTheFill:
    def _spec_with_runs(self, spec, runs: list[dict]) -> tuple[_Street, Any]:
        graph = _graph()
        graph["edges"][0]["kerbside"] = runs
        return _street(graph, _surface()), spec

    def test_the_fill_is_deterministic(self, spec) -> None:
        street = _street(_graph(), _surface())
        first = _fill_candidates(street, spec, ParkedReport())
        second = _fill_candidates(street, spec, ParkedReport())
        assert first == second
        assert first, "the fixture street fills"

    def test_the_fill_keeps_its_share_evenly(self, spec) -> None:
        street = _street(_graph(), _surface())
        report = ParkedReport()
        kept = _fill_candidates(street, spec, report)
        assert report.fill_slots == 2 * int(200.0 // 7.0)
        assert abs(len(kept) - 0.5 * report.fill_slots) <= 2
        # Evenly: every other slot on each kerb, never two in a row.
        near = sorted(candidate.t for candidate in kept if candidate.side > 0.0)
        gaps = {round((b - a) * 200.0 / 7.0) for a, b in itertools.pairwise(near)}
        assert gaps == {2}

    def test_a_narrow_two_way_street_fills_its_nearside_only(self, spec) -> None:
        """6.4 m, two lanes: one row keeps a lane, two would not."""
        street = _street(_graph(width_m=6.4), _surface(half_width_m=3.2))
        kept = _fill_candidates(street, spec, ParkedReport())
        assert kept and all(candidate.side > 0.0 and candidate.rows == 1 for candidate in kept)
        wide = _fill_candidates(_street(_graph(), _surface()), spec, ParkedReport())
        assert any(candidate.side < 0.0 for candidate in wide)
        assert all(candidate.rows == 2 for candidate in wide)

    def test_a_double_yellow_takes_its_kerb_out_of_the_fill(self, spec) -> None:
        street, _ = self._spec_with_runs(
            spec, [{"side": "near", "from_m": 0.0, "to_m": 200.0, "kind": "double"}]
        )
        kept = _fill_candidates(street, spec, ParkedReport())
        assert kept and all(candidate.side < 0.0 for candidate in kept)

    def test_a_single_yellow_fills_outside_the_posted_hours_only(self, spec) -> None:
        street, _ = self._spec_with_runs(
            spec, [{"side": "near", "from_m": 0.0, "to_m": 200.0, "kind": "single"}]
        )
        report = ParkedReport()
        kept = _fill_candidates(street, spec, report)
        near = [candidate for candidate in kept if candidate.side > 0.0]
        assert near and report.fill_night_only == len(near)
        assert all(candidate.hours == (19.0, 7.0) for candidate in near)
        # And never a van: a kind with hours of its own does not take the night.
        assert all(candidate.kind == "car" for candidate in near)

    @pytest.mark.parametrize(
        "fast",
        [
            {"street_class": "main"},
            {"speed_limit_kph": 70},
            {"bus_lane": True},
            {"street_class": None},
            {"lanes": 1},
            {"on_structure": [False, True]},
        ],
    )
    def test_the_fill_never_draws_a_slot_on_a_fast_street(self, spec, fast) -> None:
        """The user's drive: cars do not park in fast lanes, on a bridge, or on
        a one-lane road. A main road, a 70 km/h limit, a bus lane, an
        unclassified edge, one lane and a structure each stand no fill."""
        street = _street(_graph(**fast), _surface())
        report = ParkedReport()
        assert _fill_candidates(street, spec, report) == []
        assert report.fill_slots == 0

    def test_a_one_way_street_fills_its_nearside_only(self, spec) -> None:
        """The offside of a one-way street is the fast lane (the user's drive)."""
        street = _street(_graph(direction="forward"), _surface())
        kept = _fill_candidates(street, spec, ParkedReport())
        assert kept and all(candidate.side > 0.0 for candidate in kept)
        both = _fill_candidates(_street(_graph(), _surface()), spec, ParkedReport())
        assert any(candidate.side < 0.0 for candidate in both)

    def test_a_van_keeps_its_own_hours_on_a_free_kerb(self, spec) -> None:
        street = _street(_graph(), _surface())
        kept = _fill_candidates(street, spec, ParkedReport())
        vans = [candidate for candidate in kept if candidate.kind == "van"]
        assert vans and all(candidate.hours == (8.0, 19.0) for candidate in vans)


class TestTheLayby:
    """A run of kerb a parking lane proud of the street's own kerb."""

    def _region(self, bulge_m: float, run: tuple[float, float]) -> dict:
        at = np.linspace(0.0, 1.0, 41)
        left = np.full(41, 6.0)
        along = at * 200.0
        left[(along >= run[0]) & (along <= run[1])] += bulge_m
        # `carriageway_region.json`'s own shape (`test_drawnroad.py`'s `ROAD`):
        # dense stations, every one ending at a kerb on both sides.
        return {
            "territories": [
                {
                    "edge": 7,
                    "foreign": False,
                    "along_m": along.tolist(),
                    "left_m": left.tolist(),
                    "right_m": [6.0] * 41,
                    "left_end": ["kerb"] * 41,
                    "right_end": ["kerb"] * 41,
                    "left_kerb_m": left.tolist(),
                    "right_kerb_m": [6.0] * 41,
                }
            ]
        }

    def _street_with(self, bulge_m: float, run: tuple[float, float], **edge) -> _Street:
        graph = _graph(**edge)
        surface = _surface()
        return _Street(graph, surface, ribbons(graph, surface, self._region(bulge_m, run)))

    def test_a_widening_stands_cars_whatever_the_street(self, spec) -> None:
        street = self._street_with(2.5, (80.0, 120.0), street_class="main", speed_limit_kph=70)
        report = ParkedReport()
        kept = _layby_candidates(street, spec, report)
        assert report.layby_runs == 1 and 35.0 <= report.layby_m <= 45.0
        assert len(kept) == 5 and all(c.side > 0.0 and c.source == "layby" for c in kept)
        assert all(80.0 < c.t * 200.0 < 120.0 for c in kept)
        stood = _stand(street, spec, kept[0])
        assert not isinstance(stood, str)
        # In the bulge: 2.5 m further out than the street's own kerb.
        assert stood.x == pytest.approx(-(8.5 - 0.25 - 0.9))

    def test_a_flare_or_a_short_notch_is_not_a_layby(self, spec) -> None:
        assert _layby_candidates(self._street_with(6.0, (80.0, 120.0)), spec, ParkedReport()) == []
        assert _layby_candidates(self._street_with(2.5, (80.0, 85.0)), spec, ParkedReport()) == []
        assert _layby_candidates(self._street_with(1.0, (80.0, 120.0)), spec, ParkedReport()) == []

    def test_a_widening_that_reaches_the_edge_end_is_a_flare(self, spec) -> None:
        """A run touching the trim is the junction opening, not a lay-by."""
        assert _layby_candidates(self._street_with(2.5, (160.0, 200.0)), spec, ParkedReport()) == []
        assert _layby_candidates(self._street_with(2.5, (0.0, 40.0)), spec, ParkedReport()) == []

    def test_a_missing_speed_limit_is_a_fast_street(self, spec) -> None:
        edge = _graph()["edges"][0]
        del edge["speed_limit_kph"]
        assert not spec.slow_streets.allows(edge)


class TestTheTramPath:
    def test_the_path_is_the_swept_width_of_every_line(self, tmp_path) -> None:
        write_document(
            tmp_path / TRAM_LINES_NAME,
            {
                "schema_version": TRAM_LINES_SCHEMA,
                "tracks": [{"points": [[0.0, 4.0, 0.0], [100.0, 4.0, 0.0]]}],
            },
        )
        write_document(
            tmp_path / TRAMLINES_MANIFEST_NAME,
            {"schema_version": TRAMLINES_MANIFEST_SCHEMA, "document": TRAM_LINES_NAME},
        )
        path = _tram_path(tmp_path, 1.3)
        assert path.contains(shapely.Point(50.0, 1.2))
        assert not path.contains(shapely.Point(50.0, 1.4))

    def test_no_line_is_no_path(self, tmp_path) -> None:
        write_document(
            tmp_path / TRAMLINES_MANIFEST_NAME,
            {"schema_version": TRAMLINES_MANIFEST_SCHEMA, "document": None},
        )
        assert _tram_path(tmp_path, 1.3) is None


class TestTheBlock:
    """The loader refuses what the stage could not place honestly."""

    def test_the_real_city_loads(self) -> None:
        city = load_config()
        assert city.parked is not None
        assert city.parked.frontage is not None
        assert city.parked.frontage.class_of("Grand Hyatt Hotel").id == "hotel"
        assert city.parked.frontage.class_of("Caine House") is None

    def test_absent_is_none(self, tmp_path) -> None:
        assert city_with(tmp_path, None).parked is None

    def test_a_kind_outside_the_roster_is_refused(self, tmp_path) -> None:
        def mutate(block):
            block["vehicles"]["rickshaw"] = {"length_m": 2.5, "width_m": 1.1}

        with pytest.raises(ValueError, match="not in the roster"):
            mutated(tmp_path, mutate)

    def test_a_placed_kind_the_vehicles_do_not_size_is_refused(self, tmp_path) -> None:
        def mutate(block):
            block["stops"][0]["kind"] = "coach"

        with pytest.raises(ValueError, match="does not size"):
            mutated(tmp_path, mutate)

    def test_a_shadowed_frontage_token_is_refused(self, tmp_path) -> None:
        def mutate(block):
            block["frontage"]["classes"]["grand"] = {"match": ["Grand Hotel"], "kinds": ["taxi"]}

        with pytest.raises(ValueError, match="shadowed"):
            mutated(tmp_path, mutate)

    def test_a_share_over_one_is_refused(self, tmp_path) -> None:
        def mutate(block):
            block["fill"]["share"] = 1.5

        with pytest.raises(ValueError, match="share"):
            mutated(tmp_path, mutate)

    def test_an_empty_window_is_refused(self, tmp_path) -> None:
        def mutate(block):
            block["fill"]["single_yellow_hours"] = [7, 7]

        with pytest.raises(ValueError, match="empty window"):
            mutated(tmp_path, mutate)

    def test_a_queue_needs_a_pitch(self, tmp_path) -> None:
        def mutate(block):
            block["stands"]["taxi_stand"]["pitch_m"] = 0.0

        with pytest.raises(ValueError, match="pitch_m"):
            mutated(tmp_path, mutate)

    def test_a_kind_defaults_to_its_own_mesh(self, spec) -> None:
        assert spec.vehicle("van").library_meshes == ("van",)
        assert spec.vehicle("car").library_meshes == ("car_a", "car_b")

    def test_the_read_only_view_of_kinds(self, spec) -> None:
        assert MappingProxyType(spec.fill.kinds)["car"] == 0.8
        assert math.isclose(sum(spec.fill.kinds.values()), 1.0)


class TestTheLicences:
    """`Q183`: a taxi wears the licence its stand's category names, and anywhere
    else its region's mix, read off every stand in the districts the region's
    own stands lie in."""

    LICENSED: ClassVar[dict[str, Any]] = {
        "kind": "taxi",
        "fare_kind": "taxi_stand",
        "by_category": {
            "urban": {"taxi": 1.0},
            "cross_harbour": {"taxi": 1.0},
            "nt": {"taxi_nt": 1.0},
        },
    }
    INSIDE = (114.175, 22.279)
    OUTSIDE = (114.25, 22.30)

    def _city(self, tmp_path, licences: dict[str, Any] | None = None):
        document = yaml.safe_load(CITY_YAML)
        group = document["fares"]["groups"][0]
        group["fields"]["district"] = "DISTRICT"
        group["categories"].append({"match": "NT Taxi", "id": "nt"})
        block = copy.deepcopy(BLOCK)
        block["vehicles"]["taxi"]["meshes"] = ["taxi", "taxi_nt"]
        block["licences"] = licences if licences is not None else self.LICENSED
        document["parked"] = block
        path = tmp_path / "testville.yaml"
        path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
        return load_config(path)

    @staticmethod
    def _stand(at: tuple[float, float], status: str, district: str) -> dict[str, Any]:
        return {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": list(at)},
            "properties": {"STATUS": status, "DISTRICT": district},
        }

    def _mix(self, tmp_path, monkeypatch, features: list[dict[str, Any]]) -> ParkedReport:
        city = self._city(tmp_path)
        monkeypatch.setattr(parked_stage, "cached_source", lambda *_, **__: None)
        monkeypatch.setattr(
            parked_stage, "read_feature_collection", lambda *_: {"features": features}
        )
        report = ParkedReport()
        region = next(iter(city.regions))
        _region_licences(
            city, city.parked, region, city.game_transform(region), report, sources_root=None
        )
        return report

    def test_the_mix_is_every_stand_in_the_districts_inside(self, tmp_path, monkeypatch) -> None:
        report = self._mix(
            tmp_path,
            monkeypatch,
            [
                self._stand(self.INSIDE, "Urban Taxi Stand", "Here"),
                # Outside the box, in a district the box holds: counted.
                self._stand(self.OUTSIDE, "NT Taxi Stand", "Here"),
                self._stand(self.OUTSIDE, "NT Taxi Stand", "Here"),
                self._stand(self.OUTSIDE, "Urban Taxi Stand", "Here"),
                # A district no stand inside the box lies in: not counted.
                self._stand(self.OUTSIDE, "NT Taxi Stand", "Elsewhere"),
            ],
        )
        assert report.taxi_licences == {"taxi": 0.5, "taxi_nt": 0.5}
        assert report.taxi_licence_districts == ["Here"]
        assert report.taxi_licence_stands == 4

    def test_no_stand_inside_is_no_mix(self, tmp_path, monkeypatch) -> None:
        report = self._mix(
            tmp_path, monkeypatch, [self._stand(self.OUTSIDE, "NT Taxi Stand", "Elsewhere")]
        )
        assert report.taxi_licences == {}
        assert _licence(report.taxi_licences, "taxi", _candidate("taxi", 0.5, 1.0)) == "taxi"

    def test_a_stand_wears_its_own_category(self, tmp_path) -> None:
        licences = self._city(tmp_path).parked.licences
        for t in (0.1, 0.4, 0.7):
            stand = _candidate("taxi", t, 1.0, category="nt")
            assert _licence(licences.by_category["nt"], "taxi", stand) == "taxi_nt"

    def test_the_draw_is_seeded_by_the_slot(self) -> None:
        shares = {"taxi": 0.5, "taxi_nt": 0.5}
        drawn = [_licence(shares, "taxi", _candidate("taxi", t / 100, 1.0)) for t in range(100)]
        again = [_licence(shares, "taxi", _candidate("taxi", t / 100, 1.0)) for t in range(100)]
        assert drawn == again
        assert 30 < drawn.count("taxi_nt") < 70

    def test_a_licence_not_among_the_meshes_is_refused(self, tmp_path) -> None:
        licences = copy.deepcopy(self.LICENSED)
        licences["by_category"]["lantau"] = {"taxi_lantau": 1.0}
        with pytest.raises(ValueError, match="not among taxi's meshes"):
            self._city(tmp_path, licences)
