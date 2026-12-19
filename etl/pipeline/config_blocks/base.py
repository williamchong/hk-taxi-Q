"""What every block's reader shares.

A required key, a role map, a measurement, a colour, a source layer.

One of `pipeline.config`'s blocks (`P3-35f`, `Q133`) — moved whole, and imported
through `pipeline.config`, which re-exports every name here.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pipeline.crs import GeodeticBounds


@dataclass(frozen=True)
class Material:
    """A real-world surface the city is built out of, and the colour it ships as.

    ⚠️ **The colour and the albedo belong together, and neither belongs on
    `HeightBand`.** Holding them there makes the *shape* of the schema assert that
    material is a function of height — a claim nobody would write down and the
    data refuses: on the 2,171-building photo survey, height explains **0.9%** of
    facade `L*` once log pixel count is controlled. `Q34` has the rest of the
    measurement and the worked example.

    Naming the material instead makes the claim attach to the thing it is about,
    and makes it **portable** (CLAUDE.md hard rule 3): concrete is concrete in the
    second city, where a height-to-material mapping would have to be re-derived
    from scratch.

    ⚠️ **Every colour the city ships is declared here and nowhere else.** That is
    what makes `_check_reflectance` total — see its docstring, and
    `_check_every_material_is_used` for the other direction.
    """

    # The key this material is declared under. Carried on the object so an error
    # raised deep in a consumer can name it without threading the key along.
    name: str
    colour: tuple[int, int, int]
    # Real-world diffuse albedo, as a percentage. See `_check_reflectance` for
    # what it is checked against and why it is required.
    reflectance: float
    # Where that number comes from, in free text. Required, and deliberately not
    # validated: the point is that somebody had to type an answer, including
    # "back-derived, not cited" where that is the truth. An unsourced albedo is
    # how the palette drifted before `Q33`.
    source: str
    # The published range `source` names, as `(low, high)` percentages.
    #
    # 🔴 **Required, and required because of `P5-28c`.** While the anchor lived
    # in this file the colour was `reflectance x exposure_anchor` and the check
    # had two independent things to compare. Un-baked, the colour *is* the
    # reflectance, so `luminance(colour) == reflectance` is true by construction
    # and checking it alone is `Q72`'s tautology: a rule that reads as enforced
    # and cannot fail. This is the third thing. It is the numeric half of
    # `source`, which was already required and is prose — so nothing new had to
    # be *decided* for any of the fifteen entries, only transcribed.
    #
    # ⚠️ **Not validated against `source`'s text**, deliberately: parsing a range
    # out of free prose would make the sentence the schema and the transcription
    # unreviewable. What is checked is that `reflectance` lies inside it.
    bounds: tuple[float, float]


class _MaterialTable:
    """The declared materials, plus which of them anything actually referenced.

    Load-scoped and mutable, unlike everything else here. `get` is the *only* way
    a material reaches a config object, so usage is recorded by the act of using
    it — a consumer added later is counted without anyone remembering to add it
    to a list.

    That is the whole reason this is a class rather than a dict. A hand-written
    enumeration of reference sites in `load_config` would be a second copy of the
    join, and the copy that drifts is the one that quietly stops catching
    anything — which is exactly how `class_reflectance` could have failed.
    """

    def __init__(self, declared: dict[str, Material]) -> None:
        self.declared = declared
        self.used: set[str] = set()

    def get(self, name: str, where: str) -> Material:
        material = self.declared.get(name)
        if material is None:
            raise ValueError(
                f"{where} names material {name!r}, which materials: does not declare. "
                f"Declared: {', '.join(sorted(self.declared)) or '(none)'}"
            )
        self.used.add(name)
        return material


@dataclass(frozen=True)
class SourceLayer:
    """One layer of a source dataset, and what the pipeline calls its fields.

    `fields` maps a **role** the pipeline asks for onto the publisher's own
    column name. That indirection is the whole point: `roads.py` may know that
    a centreline has a travel direction, and may not know that Hong Kong's
    Transport Department spells it `TRAVEL_DIRECTION` (CLAUDE.md hard rule 3).
    """

    layer: str
    fields: dict[str, str]

    def field(self, role: str) -> str:
        return _field(self.fields, role, f"layer '{self.layer}'")

    @property
    def columns(self) -> list[str]:
        """Every source column to read, deduplicated and ordered."""
        return sorted(set(self.fields.values()))


@dataclass(frozen=True)
class LayerSpec:
    """What every optional published-layer block begins with.

    A declared `source`, the tile member inside it where the source is per-sheet
    (`tiled_sources`) rather than fixed-URL (`sources`), and the publisher's
    schema mapping. One definition rather than nine (`Q100`): the seven
    street-furniture blocks, the carriageway-edge survey and the tramway all
    opened with these same three fields and an identical `tiled` property, and
    `Q77` records what half-fixing a run of identical shapes costs the next
    reader. Named for what the trio is — a published layer's declaration — not
    for the furniture that happens to be most of its subclasses.
    """

    source: str
    member: str | None
    layer: SourceLayer

    @property
    def tiled(self) -> bool:
        """Whether `source` names `tiled_sources` rather than `sources`."""
        return self.member is not None


def _field(fields: Mapping[str, str], role: str, where: str) -> str:
    """The publisher's column name for a role the pipeline asked for.

    Shared by every configured schema mapping, so the error a missing role
    produces reads the same wherever it is hit.
    """
    if role not in fields:
        known = ", ".join(sorted(fields)) or "none"
        raise KeyError(f"{where} declares no field for '{role}'. Declared: {known}")
    return fields[role]


def _measures(
    body: dict[str, Any], where: str, names: tuple[str, ...], *, positive: bool = False
) -> dict[str, float]:
    """Required float measurements, refused when their value cannot be used.

    Shared so a bad measurement reads the same wherever it is hit, as `_field`
    is for a missing role.

    Finiteness is checked rather than assumed. YAML 1.1 resolves `.nan` and
    `.inf` — this file relies on that for `height_bands`' open last band — and a
    NaN passes every sign test below, then silently makes false every comparison
    it feeds downstream. That is the one bad value that never announces itself.
    """
    values: dict[str, float] = {}
    for name in names:
        value = _require(body, name, where)
        try:
            values[name] = float(value)
        except (TypeError, ValueError):
            # `float()` alone names the bad value but not where it came from,
            # which in a config of forty-odd numbers is most of the answer.
            raise ValueError(f"{where}:{name} is {value!r}, which is not a number") from None

    for name, value in values.items():
        if not math.isfinite(value):
            raise ValueError(f"{where}:{name} must be a finite number, got {value}")
        if value < 0.0 or (positive and value == 0.0):
            limit = "must be positive" if positive else "must not be negative"
            raise ValueError(f"{where}:{name} {limit}, got {value}")
    return values


def _spec_header(body: dict[str, Any], where: str, roles: tuple[str, ...]) -> dict[str, Any]:
    """The three constructor arguments every `LayerSpec` block begins with."""
    return {
        "source": str(_require(body, "source", where)),
        "member": _tile_member(body, where),
        "layer": _source_layer(body, where, roles),
    }


def _source_layer(body: Any, where: str, roles: tuple[str, ...]) -> SourceLayer:
    if not isinstance(body, dict):
        raise ValueError(f"{where} must be a mapping, got {body!r}")
    return SourceLayer(
        layer=str(_require(body, "layer", where)),
        fields=_fields(body, where, roles),
    )


def _tile_member(body: dict[str, Any], where: str, *, required: bool = False) -> str | None:
    """The geodatabase path inside a per-sheet zip, with `{tile}` for the sheet id.

    Checked at load rather than at first read: a stray or malformed placeholder
    would otherwise surface once per sheet, deep into a fetch.
    """
    member = _require(body, "member", where) if required else body.get("member")
    if member is None:
        return None
    member = str(member)
    try:
        member.format(tile="probe")
    except (KeyError, IndexError, ValueError) as error:
        raise ValueError(
            f"{where}:member {member!r} allows only the {{tile}} placeholder ({error})"
        ) from error
    return member


def _fields(
    body: dict[str, Any],
    where: str,
    roles: tuple[str, ...],
    *,
    key: str = "fields",
    optional: tuple[str, ...] | None = None,
) -> dict[str, str]:
    """A role-to-value mapping (columns, domain codes), checked to cover every
    role the stage needs.

    Checked at load for the reason `_check_source_exists` gives.
    """
    fields = {str(role): str(column) for role, column in _require(body, key, where).items()}
    missing = [role for role in roles if role not in fields]
    if missing:
        raise ValueError(f"{where}:{key} is missing {', '.join(missing)}")
    if optional is not None:
        # ⚠️ **An unknown key is refused, and that is what keeps an *optional*
        # role honest.** A required role fails loudly when it is absent; an
        # optional one is indistinguishable from a typo, so without this a
        # renamed `name_zh:` would simply stop being read and every node would
        # ship nameless. Only checked where a caller declares optional roles —
        # every other `fields:` block is exhaustively required already.
        unknown = [role for role in fields if role not in roles and role not in optional]
        if unknown:
            allowed = ", ".join((*roles, *optional))
            raise ValueError(
                f"{where}:{key} has unknown role(s) {', '.join(sorted(unknown))}. Known: {allowed}"
            )
    return fields


def _parse_hex(value: str, where: str) -> tuple[int, int, int]:
    text = value.lstrip("#")
    if len(text) != 6:
        raise ValueError(f"{where} is not a #rrggbb colour: {value!r}")
    try:
        return (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16))
    except ValueError as error:
        raise ValueError(f"{where} is not a #rrggbb colour: {value!r}") from error


def _require(mapping: dict[str, Any], key: str, where: Path | str) -> Any:
    if key not in mapping:
        raise ValueError(f"{where} is missing required key '{key}'")
    return mapping[key]


def _deck_codes(body: dict[str, Any], where: str) -> tuple[str, ...]:
    """The optional `deck_codes` key of a painted layer (`P3-37`, `Q134`): the
    publisher's `level` codes whose paint is drawn on the decks, upper-cased as
    TD writes them. Absent is none, which is every build before `P3-37`.

    ⚠️ **A repeat is refused, where `crossings._codes` folds one into a set**:
    these name populations to DRAW, and an empty code is the publisher's "at
    grade" — the street's own paint drawn a second time on a deck host renders
    as one marking.
    """
    raw = body.get("deck_codes", [])
    if isinstance(raw, str) or not isinstance(raw, (list, tuple)):
        raise ValueError(f"{where}:deck_codes must be a list, got {raw!r}")
    codes = tuple(str(code).strip().upper() for code in raw)
    if any(not code for code in codes) or len(set(codes)) != len(codes):
        raise ValueError(f"{where}:deck_codes must be distinct non-empty codes, got {raw!r}")
    return codes


class _Read(dict):
    """A YAML mapping that remembers which of its keys a parser asked for.

    🔴 **What closes EVERY block's key set at once (`P3-35f`, `Q133`).**
    `_thresholds` refuses a spare key beside its measurements, for the reason it
    gives: a misspelt name is caught by its absence, a spare one parses, loads
    and tunes nothing. That check could only be written where a block is ALL
    measurements, and 25 blocks read theirs with `_measures` beside roles,
    layers and optional keys — so an optional key misspelt (`max_shfit_m`) was
    silently the default. Tracking the reads asks the same question of every
    mapping in the file without a second, hand-kept list of each block's keys
    to drift from the parser.

    ⚠️ **Iterating a mapping reads all of it** — a table keyed by the
    publisher's codes has no closed key set to hold it to — so this is a floor
    under the per-block checks, never a replacement for one.
    """

    def __init__(self, body: dict[str, Any], where: str) -> None:
        super().__init__(body)
        self.where = where
        self.read: set[Any] = set()

    def __getitem__(self, key: Any) -> Any:
        self.read.add(key)
        return super().__getitem__(key)

    def get(self, key: Any, default: Any = None) -> Any:
        self.read.add(key)
        return super().get(key, default)

    def __contains__(self, key: object) -> bool:
        self.read.add(key)
        return super().__contains__(key)

    def __iter__(self):
        self.read.update(super().keys())
        return super().__iter__()

    def keys(self):
        self.read.update(super().keys())
        return super().keys()

    def values(self):
        self.read.update(super().keys())
        return super().values()

    def items(self):
        self.read.update(super().keys())
        return super().items()


def _tracked(node: Any, where: str, into: list[_Read]) -> Any:
    """`node` with every mapping in it a `_Read`, each appended to `into`."""
    if isinstance(node, dict):
        body = _Read(
            {key: _tracked(value, f"{where}:{key}", into) for key, value in node.items()}, where
        )
        into.append(body)
        return body
    if isinstance(node, list):
        return [_tracked(value, f"{where}[{index}]", into) for index, value in enumerate(node)]
    return node


def _unread(mappings: list[_Read]) -> list[str]:
    """Every key no parser asked for, as `where:key`, in file order."""
    return [
        f"{body.where}:{key}"
        for body in reversed(mappings)
        for key in dict.keys(body)
        if key not in body.read
    ]


def _bounds(body: dict[str, Any], where: str) -> GeodeticBounds:
    return GeodeticBounds(
        west=float(_require(body, "west", where)),
        east=float(_require(body, "east", where)),
        south=float(_require(body, "south", where)),
        north=float(_require(body, "north", where)),
    )


def _thresholds(
    body: dict[str, Any], where: str, *, positive: tuple[str, ...], signed: tuple[str, ...]
) -> dict[str, float]:
    """Every measurement of one threshold block, and nothing else.

    `positive` names the values zero is degenerate for and `signed` the ones it
    is merely strict for — a split by what zero *means*, not by tidiness.

    The closed-key-set check is the reason this is shared rather than written
    per block. Misspelling one of the names is already caught by its absence;
    adding a spare on top of them is not, and would parse, load and tune
    nothing. Refused for the reason `class_materials` refuses the same thing, with
    more grounds: these key sets are closed and known, and they are the blocks
    whose whole point is not to be silently inert.
    """
    values = _measures(body, where, positive, positive=True)
    values |= _measures(body, where, signed)

    unknown = set(body) - set(values)
    if unknown:
        raise ValueError(f"{where} does not use {', '.join(sorted(unknown))}")
    return values


def _elevation_level_int(value: Any, where: str, index: int) -> int:
    """One entry of a levels list, with the trap that makes the guard necessary.

    🔴 **Not pedantry — it is `_elevation_levels`' YAML 1.1 trap at the two
    keys that name levels in a list.** PyYAML resolves bare `on`/`yes` to
    `True`, and `bool` subclasses `int`, so `[on]` passes a plain
    `isinstance(value, int)` and silently names level **1**, a real level in
    this city. ⚠️ Not `_measures`' trap: that one calls `float()`, which takes a
    bool without complaint, so it is no precedent for this.
    """
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{where}[{index}] is not an integer, got {value!r}")
    return value
