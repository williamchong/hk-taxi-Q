"""Road-surface test: the kerb's outer face (`Q362`), on the fixture region."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from pipeline.surface import build_region
from tests.test_surface import _manifest, _mesh, testville  # noqa: F401  (the fixture region)


def test_a_kerb_has_an_outer_face_that_looks_away_from_the_road(
    testville,  # noqa: F811
    tmp_path,
) -> None:
    """The regression (`Q362`): a lip was a shelf with nothing under its
    outer edge, in the air wherever the ground beside the road is lower."""
    city, _ = testville
    surface = replace(city.roads.surface, kerb_skirt_m=1.0)
    city = replace(city, roads=replace(city.roads, surface=surface))
    build_region(city, "middle", out_root=tmp_path / "out")
    mesh = _mesh(tmp_path)

    # Edge 1 runs east (+X) from the crossroads, so its nearside is -Z.
    corners = mesh.positions[mesh.triangles].astype(np.float64)
    centre = corners.mean(axis=1)
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    low = (corners[:, :, 1].min(axis=1) < -0.5) & (centre[:, 0] > 320.0) & (centre[:, 2] < 300.0)
    assert low.any()
    assert corners[low][:, :, 1].min() == pytest.approx(surface.kerb_height_m - 1.0)
    # Whichever way the mesh winds, the deck looks up and this looks -Z.
    deck = np.abs(normal[:, 1]) > 0.9 * np.linalg.norm(normal, axis=1)
    up = np.sign(normal[deck][:, 1])
    assert (up == up[0]).all()
    assert (np.sign(normal[low][:, 2]) == -up[0]).all()
    # Drawn, and not driven against: the collider holds every triangle but these.
    chunks = _manifest(tmp_path)["chunks"]
    drawn = sum(row["triangles"] for row in chunks)
    assert 0 < sum(row["collision_triangles"] for row in chunks) < drawn
