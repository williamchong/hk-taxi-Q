"""Runs brought down to their street over the touchdown cap by name (`Q357`).

COTTON TREE DRIVE's `e235` in `central`: 1.80 m over a 15.8 m hole is 11.4 %,
the deck past the hole climbs at 11.1 %, and refused at the 10 % cap the run
stood a wall across a through road. The cap stays; one run is listed.
"""

from __future__ import annotations

import numpy as np
import pytest

from pipeline.road_heights import _deck_heights, _descend
from pipeline.roads import _Counts, _refuse_idle_steep
from tests.test_roads import _deck, _sheet, _straight


def _descended(sheet: tuple[float, float, float, float]) -> tuple[np.ndarray, np.ndarray, _Counts]:
    plan = _straight(40.0)
    terrain = np.zeros(len(plan))
    counts = _Counts()
    y, on_structure = _deck_heights(
        _deck(*_sheet(*sheet)), plan, terrain, terrain + 6.0, (True, False), counts, steep=True
    )
    return y, on_structure, counts


def test_a_listed_run_comes_down_over_the_cap_and_is_counted_apart() -> None:
    """The hole `test_a_grade_no_road_climbs_is_refused_and_still_counted`
    refuses, on a listed run: it lands, and the keeps under the cap stay a
    population the cap alone decided."""
    y, on_structure, counts = _descended((9.0, 45.0, 8.0, 8.0))

    assert (counts.ends_steep, counts.ends_descended, counts.ends_over_grade) == (1, 0, 0)
    assert y[0] == pytest.approx(0.0), "the node meets the street"
    assert y[1] == pytest.approx(8.0), "and the first covered station keeps its deck"
    assert not on_structure[0] and on_structure[1:].all()
    assert len(counts.touchdown_grade_pct) == 1, "its grade is in the distribution"


def test_a_listed_run_under_the_cap_is_an_ordinary_descent() -> None:
    """Listing licenses nothing the cap already allows: `ends_steep` stays 0,
    which is what lets the stage refuse the entry as stale."""
    _, _, counts = _descended((20.0, 45.0, 2.0, 2.0))

    assert (counts.ends_steep, counts.ends_descended) == (0, 1)


def test_a_listed_run_with_no_length_to_lose_it_over_is_still_refused() -> None:
    """A drop over a hole of zero metres is no ramp at any grade, named or not."""
    counts = _Counts()
    y, on_structure = _descend(
        _deck(*_sheet(9.0, 45.0, 8.0, 8.0)),
        np.array([0.0, 0.0, 10.0]),
        np.zeros(3),
        np.full(3, 8.0),
        np.array([False, True, True]),
        (True, False),
        counts,
        steep=True,
    )

    assert (counts.ends_steep, counts.ends_over_grade) == (0, 1)
    assert y[0] == pytest.approx(8.0) and on_structure.all()


def test_a_listed_run_no_end_came_down_by_is_refused() -> None:
    _refuse_idle_steep("central", frozenset({(3359, 0)}), {(3359, 0)})
    with pytest.raises(ValueError, match=r"steep_descents:central names \[\(7, 1\)\]"):
        _refuse_idle_steep("central", frozenset({(3359, 0), (7, 1)}), {(3359, 0)})
