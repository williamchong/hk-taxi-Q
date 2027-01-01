"""Street paint the street refused under a drawn deck is the deck's (`Q378`)."""

from __future__ import annotations

import pytest
from test_roadmarks import BLOCK, city_with, marking
from test_roadmarks import TestPaintOnTheDecks as Decks

from pipeline.roadmark_bands import DeckReport, band_quads
from pipeline.roadmark_decks import draw_decks


@pytest.fixture
def spec(tmp_path):
    return city_with(tmp_path, BLOCK).road_marks


def test_street_paint_refused_under_a_deck_is_stood_on_it(spec):
    """`Q378`: a ramp's lower lines come with no level. The street refuses
    the pieces with no road under them and a deck over them, and the deck
    takes exactly those. Mutation-check it by dropping the `carried` loop:
    nothing is drawn."""
    graph, surface = Decks._stacked()
    report = DeckReport()
    line = marking(spec, "RM1001", [[5.0, -1.0], [25.0, -1.0]])
    pieces = [(quad, quad[:, :2].copy()) for quad in band_quads(line, spec)]
    [mesh] = draw_decks(graph, surface, [], spec, report, 0.0, under_deck=[(line, pieces)]).values()
    assert mesh.positions[:, 1] == pytest.approx(Decks.DECK_Y + spec.lift_m)
    assert (report.carried_markings, report.carried_refused) == (1, 0)
    assert report.carried_pieces >= len(pieces)
    # Both bands of the double line, 20 m each.
    assert report.carried_m == pytest.approx(40.0)
    # Nothing of the coded paint's partition moves.
    assert (report.candidates, report.drawn) == (0, 0)


def test_carried_paint_across_the_deck_is_refused(spec):
    """A street line crossing under a flyover is not the flyover's: the
    street's own bearing bar, asked of the deck."""
    graph, surface = Decks._stacked()
    report = DeckReport()
    line = marking(spec, "RM1001", [[20.0, -3.0], [20.0, 1.0]])
    pieces = [(quad, quad[:, :2].copy()) for quad in band_quads(line, spec)]
    assert draw_decks(graph, surface, [], spec, report, 0.0, under_deck=[(line, pieces)]) == {}
    assert (report.carried_markings, report.carried_refused) == (0, 1)
