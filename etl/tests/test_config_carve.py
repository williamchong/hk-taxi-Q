"""City config loading tests: the carve.

`test_config.py` holds the other blocks and says what these tests are for.
"""

from __future__ import annotations

from typing import Any

import pytest

from pipeline.config import load_config


class TestCarve:
    """🔴 An edge id is a read ORDINAL, so the list names each road by the
    `(source_id, run)` its edge publishes (`Q314`) and is keyed by region."""

    def test_the_shipped_list_belongs_to_the_measured_regions_alone(self, hong_kong) -> None:
        """`Q19`'s population came from running `carriageway_occupancy` over
        `wan_chai`, and `Q336` added `causeway_bay`'s two ramps. Nobody has run it
        on the other two regions, so they have no list — which is a
        measurement not yet taken, never an omission."""
        assert hong_kong.carve is not None
        # e233, e55, e485, e788, e398, e256, e327, e99 and e207 as built today.
        assert hong_kong.carve.edges_for("wan_chai") == (
            (2783, 0),
            (614, 0),
            (21182, 0),
            (35582, 0),
            (15827, 0),
            (3142, 0),
            (12873, 0),
            (1134, 0),
            (2198, 0),
            (1414, 0),
        )
        # e8 and e46, the two ramps of TUNG LO WAN DRIVE (`Q336`).
        assert hong_kong.carve.edges_for("causeway_bay") == ((455, 0), (2581, 0))
        for region_id in ("sha_tin", "mong_kok"):
            assert hong_kong.carve.edges_for(region_id) == ()

    def test_the_parapet_band_is_shipped_over_the_listed_ramps_alone(self, hong_kong) -> None:
        """`P3-51`, `Q147`: no level and no on-structure station — the band's
        population is the carve's own `edges`. `[1]` / `true` is the switch
        that made every flyover jumpable, and the user withdrew it."""
        band = hong_kong.carve.parapets
        assert band is not None
        assert band.levels == ()
        assert band.on_structure is False
        assert band.reach_m == pytest.approx(1.5)
        assert band.wall_tolerance_m == pytest.approx(0.3)
        assert band.wall_max_m == pytest.approx(2.5)
        assert band.face_above_m == pytest.approx(0.0)

    def test_a_wall_max_under_the_tolerance_is_refused(self, rewrite) -> None:
        """Nothing would be a parapet: every cap is above the tolerance and
        every wall's top is above the max."""

        def inverted(doc: dict[str, Any]) -> None:
            doc["carve"]["parapets"]["wall_max_m"] = 0.2

        with pytest.raises(ValueError, match="wall_max_m must be above"):
            load_config(rewrite(inverted))

    def test_the_flyover_switch_still_parses(self, rewrite) -> None:
        """The wider call is reopened by config, never re-derived: a level and
        the on-structure runs load as the population they name."""

        def flyovers(doc: dict[str, Any]) -> None:
            doc["carve"]["parapets"]["levels"] = [1]
            doc["carve"]["parapets"]["on_structure"] = True

        band = load_config(rewrite(flyovers)).carve.parapets
        assert band.levels == (1,)
        assert band.on_structure is True

    def test_a_zero_reach_is_refused(self, rewrite) -> None:
        def flat(doc: dict[str, Any]) -> None:
            doc["carve"]["parapets"]["reach_m"] = 0.0

        with pytest.raises(ValueError, match="reach_m must be positive"):
            load_config(rewrite(flat))

    def test_an_undeclared_region_carves_nothing_rather_than_raising(self, hong_kong) -> None:
        """The accessor's whole job. A region absent from the block is a region
        with nothing to cut, so it must answer empty and let the stage no-op —
        a lookup failure here would make every unmeasured region a build error."""
        assert hong_kong.carve is not None
        assert hong_kong.carve.edges_for("kennedy_town") == ()

    def test_a_region_nobody_declares_is_refused_at_load(self, rewrite) -> None:
        """🔴 The gain in moving the check this early. An edge id can only be
        caught at stage 6 of 19, against a graph, and then only when it happens
        to fall outside that region's range — `mong_kok` resolves 7 of `wan_chai`'s
        8. A region *name* is checkable here, with nothing built."""

        def stray(doc: dict[str, Any]) -> None:
            doc["carve"]["edges"]["kowloon_tong"] = [[1, 0], [2, 0]]

        with pytest.raises(ValueError, match="not a declared region"):
            load_config(rewrite(stray))

    def test_a_bare_list_is_refused(self, rewrite) -> None:
        """The pre-`P5-7` shape. It loaded, and it named ARGYLE STREET in
        `mong_kok` — so it must fail rather than be read as some default
        region's list.

        ⚠️ **Refused as the wrong shape and never as "empty"**: a stale branch
        carries eight real ids here, and a migration told its list is empty
        goes looking for the wrong thing."""

        def flatten(doc: dict[str, Any]) -> None:
            doc["carve"]["edges"] = [[2783, 0], [614, 0]]

        with pytest.raises(ValueError, match="must be a mapping of region id"):
            load_config(rewrite(flatten))

    def test_a_region_mapped_to_nothing_is_refused(self, rewrite) -> None:
        """One level down from the empty-block rule, and for its reason: a region
        declaring no edges reports a clean run over nothing, which reads like
        success. Leave the region out and it says the same thing honestly."""

        def empty(doc: dict[str, Any]) -> None:
            doc["carve"]["edges"]["causeway_bay"] = []

        with pytest.raises(ValueError, match="causeway_bay is empty"):
            load_config(rewrite(empty))

    def test_a_repeated_run_within_one_region_is_refused(self, rewrite) -> None:
        """Two prisms over one edge would double every metre it reports."""

        def twice(doc: dict[str, Any]) -> None:
            doc["carve"]["edges"]["wan_chai"] = [[2783, 0], [2783, 0]]

        with pytest.raises(ValueError, match="repeats a run"):
            load_config(rewrite(twice))

    def test_an_edge_id_is_refused_and_told_what_to_write(self, rewrite) -> None:
        """The shape the list had while it held ids (`Q314`): a stale branch
        carries nine bare integers, and read as source ids they would name nine
        other centrelines."""

        def ids(doc: dict[str, Any]) -> None:
            doc["carve"]["edges"]["wan_chai"] = [233, 55]

        with pytest.raises(ValueError, match=r"is 233, expected \[source_id, run\]"):
            load_config(rewrite(ids))

    def test_a_second_region_takes_its_own_runs(self, rewrite) -> None:
        def shared(doc: dict[str, Any]) -> None:
            doc["carve"]["edges"]["causeway_bay"] = [[41, 0], [41, 1]]

        city = load_config(rewrite(shared))
        assert city.carve is not None
        assert city.carve.edges_for("causeway_bay") == ((41, 0), (41, 1))
        assert (614, 0) in city.carve.edges_for("wan_chai")

    def test_the_measures_stay_city_wide(self, hong_kong) -> None:
        """🔴 Only the population is per-region; the bars are Hong Kong's.
        `headroom_m` is the territory's vehicular-underpass headroom, so a
        per-region copy would be the duplication hard rule 3 forbids."""
        assert hong_kong.carve is not None
        assert hong_kong.carve.headroom_m == 5.1
        # A region maps to runs and nothing else. Were it a mapping, a bar
        # could be set per region and `headroom_m` would stop being one number.
        assert all(isinstance(ids, tuple) for ids in hong_kong.carve.edges.values())
