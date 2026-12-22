"""`tools/road_slabs.py`, `Q338`'s grader: only what would fail silently — a bar
that let a slab through, or one that called a kerb or a hill a slab."""

from __future__ import annotations

import numpy as np
from road_slabs import places, slabs


def _triangle(*corners: tuple[float, float, float]) -> np.ndarray:
    return np.array([corners], dtype=np.float64)


def test_a_triangle_from_a_deck_to_the_ground_is_a_slab() -> None:
    assert slabs(_triangle((0, 7.7, 0), (6, 5.3, 0), (0, 5.3, 6))).all()


def test_a_hill_a_bump_a_riser_and_a_level_road_are_not() -> None:
    hill = _triangle((0, 0, 0), (20, 3, 0), (0, 0, 6))  # 15%, 3 m tall
    bump = _triangle((0, 0.5, 0), (1, 0, 0), (0, 0, 1))  # steep, half a metre
    riser = _triangle((0, 0, 0), (0, 3, 0), (4, 0, 0))  # on edge
    level = _triangle((0, 5, 0), (6, 5, 0), (0, 5, 6))
    assert not slabs(np.vstack([hill, bump, riser, level])).any()


def test_one_slab_cut_in_pieces_is_one_place() -> None:
    a = _triangle((0, 7.7, 0), (6, 5.3, 0), (0, 5.3, 6))
    b = _triangle((6, 5.3, 0), (6, 7.7, 6), (0, 5.3, 6))
    far = a + np.array([200.0, 0.0, 0.0])
    found = places(np.vstack([a, b, far]))
    assert sorted(len(group) for group in found.values()) == [1, 2]
