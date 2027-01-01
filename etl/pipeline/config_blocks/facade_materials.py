"""`facade_materials:`.

One of `pipeline.config`'s blocks (`Q371`, `Q319`): the hand-confirmed list of
buildings whose façade is drawn as a material — glass or metal — and the code
each one ships as.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
from typing import Any

from pipeline.config_blocks.base import _require


class FacadeClass(IntEnum):
    """What a listed façade is made of, as shipped in `TEXCOORD_1.x` (`Q371`).

    ⚠️ **A wire format shared with `city_facade_clean.gdshaderinc`**, like
    `SurfaceClass`: renumbering repaints every listed tower. Part of
    `city.json`'s `schema_version`.
    """

    # Every building not on the list.
    NONE = 0
    # A curtain wall: the shader's pane, mirroring the sky.
    GLASS = 1
    # Metal cladding: the wall's own colour under a sun sheen.
    METAL = 2


# Where a row may say it came from. `osm` rows are OpenStreetMap's, under ODbL
# (`LICENSING.md`); `hand` rows are this project's own.
SOURCES = ("osm", "hand")
_KEYS = {"material", "whole", "name", "source"}


@dataclass(frozen=True)
class FacadeMaterial:
    """One listed building (`Q371`), keyed in the config by its stem.

    `whole` draws the material from the ground; without it a stem that ships a
    podium line (`Q195`) keeps its podium as built and the material starts at
    the line, which is what a tower on a stone or shopfront base wants.
    """

    material: FacadeClass
    whole: bool
    name: str
    source: str

    @property
    def code(self) -> int:
        """The row as `TEXCOORD_1.x` carries it: class in two bits, then `whole`."""
        return int(self.material) + 4 * int(self.whole)


def _facade_material(body: Any, where: str) -> FacadeMaterial:
    if not isinstance(body, dict):
        raise ValueError(f"{where} must be a mapping, got {body!r}")
    spare = set(body) - _KEYS
    if spare:
        raise ValueError(f"{where} has unknown keys {sorted(spare)}")
    names = {member.name.lower(): member for member in FacadeClass if member != FacadeClass.NONE}
    material = str(_require(body, "material", where)).lower()
    if material not in names:
        raise ValueError(f"{where}:material must be one of {sorted(names)}, got {material!r}")
    whole = body.get("whole", False)
    if not isinstance(whole, bool):
        raise ValueError(f"{where}:whole must be true or false, got {whole!r}")
    source = str(_require(body, "source", where))
    if source not in SOURCES:
        raise ValueError(f"{where}:source must be one of {list(SOURCES)}, got {source!r}")
    return FacadeMaterial(
        material=names[material],
        whole=whole,
        name=str(_require(body, "name", where)),
        source=source,
    )


def _facade_materials(body: Any, where: str) -> dict[str, FacadeMaterial]:
    """The optional list (`Q371`): absent or empty is a city drawn as it was."""
    if body is None:
        return {}
    if not isinstance(body, dict):
        raise ValueError(f"{where} must be a mapping of stem to row, got {body!r}")
    return {str(stem): _facade_material(row, f"{where}:{stem}") for stem, row in body.items()}


def check_no_material_on_a_replaced_stem(
    rows: dict[str, FacadeMaterial], landmarks: Iterable[Any], path: Path
) -> None:
    """No row names a stem a landmark replaces.

    The building stage drops a replaced stem before it is coloured, so the row
    would mark nothing and the authored model would stand there unlisted.
    """
    replaced = {stem: mark.id for mark in landmarks for stem in mark.replaces_source_ids}
    for stem in rows:
        if stem in replaced:
            raise ValueError(
                f"{path}:facade_materials:{stem} is replaced by landmark "
                f"'{replaced[stem]}', which ships no tile mesh to draw a material on"
            )
