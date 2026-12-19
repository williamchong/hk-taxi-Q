"""`roads.kerbside:`.

One of `pipeline.config`'s blocks (`P3-35f`, `Q133`, `Q319`) — moved whole out of
`config_blocks/roads.py`, which re-exports every name here, as `pipeline.config` does.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pipeline.config_blocks.base import SourceLayer, _measures, _require, _source_layer

# Kinds of kerbside line in the data contract (`P3-13`). The pipeline owns this
# vocabulary; which of the publisher's time-zone codes means which arrives from
# the city file, because the mapping is a road rule and not a fact about paint.
# Hong Kong's is the plain one — a restriction that runs 24 hours is a double
# yellow and a posted-hours one is a single.
KERB_SINGLE = "single"


KERB_DOUBLE = "double"


KERB_KINDS = (KERB_SINGLE, KERB_DOUBLE)


_KERBSIDE_ROLES = ("vehicle_type", "time_zone")


_KERBSIDE_AUDIT_ROLES = ("line_type",)


@dataclass(frozen=True)
class KerbsideAudit:
    """A second, independently digitised source of the same restrictions (`Q56`).

    **Nothing in `pipeline/` reads this.** It is config rather than constants in
    `tools/kerbside_source_audit.py` for the reason hard rule 3 gives: the layer
    name, the field and the marking codes are the Transport Department's schema,
    and a tool that spelled them itself would be the one place a Hong Kong fact
    lived outside the city file. A city without a second source leaves the block
    out and cannot be audited, which is the honest answer.

    `kinds` maps the drawing's own marking code onto a `KERB_KINDS` value, so
    the audit reaches a kind without going through `KerbsideRestrictions.kinds`.
    That independence is the entire point — an audit that derived its kind from
    the same `time_zone` table it is grading would agree with it by construction.
    """

    # A `sources` key, fetched but never read by a build.
    source: str
    layer: SourceLayer
    kinds: dict[str, str]


@dataclass(frozen=True)
class KerbsideRestrictions:
    """How `P3-13` reads a published no-stopping layer (`Q54`).

    Optional on `RoadNetwork`: a city whose sources carry no such layer leaves
    the block out and draws no kerbside restriction at all, which is the honest
    answer rather than the invented one `P3-12` shipped.
    """

    layer: SourceLayer
    # Source vehicle-type codes whose restriction is expressed as a **painted
    # line**. ⚠️ **"The rest are signs" was the reason until `Q56`, and it was
    # wrong** — the Traffic Aids Drawings paint the class-specific codes too. The
    # ones that stay out stay out because a restriction on *one class* is not a
    # plain yellow line and this codec cannot say which class, so painting it
    # would assert on all motor vehicles what the source restricts for goods
    # vehicles. That is a limit of the codec, not a fact about the road, and
    # `audit` below is what can tell the difference.
    painted_vehicle_types: frozenset[int]
    # Source time-zone code to a kind in `KERB_KINDS`. Every code the layer can
    # carry must appear: an unlisted one raises rather than defaulting, for the
    # reason `FareGroup.categorise` gives — these datasets are republished, and
    # a new code silently filed under a fallback would paint the wrong line
    # everywhere it appeared.
    kinds: dict[int, str]

    # Pitch the restriction lines are sampled at, and so the resolution of every
    # published run. Also the cell the samples are deduped into, which is what
    # makes two features covering one kerb count once.
    sample_m: float
    # Break in a restriction shorter than this is bridged rather than published
    # as two runs. A gap under a car length is not a place a car can stop, and
    # the source draws plenty of them — a vehicle crossing digitised as a break,
    # or two features meeting with a hair between them.
    bridge_gap_m: float
    # Shortest run worth publishing. Below this a run is sampling noise on a
    # bend rather than a length of kerb.
    min_run_m: float
    # Furthest a sample may sit from a centreline and still be that edge's. Not
    # a tuning value — it is the guard that says "this restriction belongs to a
    # road this region does not contain", and it doubles as the search radius.
    max_offset_m: float

    # The second source that grades this one, or `None` where the city has one
    # source and no way to check it. Read only by `tools/kerbside_source_audit.py`.
    #
    # The only field here with a default, because it is the only one whose
    # absence changes nothing the pipeline does: every other value is a number
    # the join needs, and defaulting one would let a city ship a restriction
    # measured against a pitch nobody chose. `_kerbside` passes this explicitly
    # regardless; the default is for the test fixtures and for a second city
    # that has no second source yet.
    audit: KerbsideAudit | None = None

    def kind_for(self, code: int) -> str:
        """The kind of line a source time-zone code means."""
        if code not in self.kinds:
            known = ", ".join(str(key) for key in sorted(self.kinds))
            raise KeyError(
                f"kerbside_restrictions has a feature with time zone {code}, which the city "
                f"file does not map to a kind. Known codes: {known}"
            )
        return self.kinds[code]


def _kerbside(body: Any, where: str) -> KerbsideRestrictions | None:
    """The optional kerbside-restriction block, checked at load.

    Every guard here refuses a config that *loads*. A block whose vehicle-type
    list is empty paints nothing while looking configured; a kind outside
    `KERB_KINDS` reaches `surface.py` as a string it has no case for; and a
    `sample_m` of zero divides by it. Caught here, the author sees the file and
    the key they just edited rather than a numpy error four stages later.
    """
    if body is None:
        return None
    if not isinstance(body, dict):
        raise ValueError(f"{where} must be a mapping, got {body!r}")

    painted = _require(body, "painted_vehicle_types", where)
    codes: set[int] = set()
    for code in painted:
        # The `elevation_levels` boolean trap, in a sequence rather than a
        # mapping: a bare `on` in a YAML list resolves to True, and True == 1,
        # so it would silently become "paint all motor vehicles".
        if isinstance(code, bool) or not isinstance(code, int):
            raise ValueError(f"{where}:painted_vehicle_types has {code!r}, which is not an integer")
        codes.add(code)
    if not codes:
        raise ValueError(f"{where}:painted_vehicle_types is empty; the stage would paint nothing")

    kinds: dict[int, str] = {}
    for code, kind in _require(body, "kinds", where).items():
        if isinstance(code, bool) or not isinstance(code, int):
            raise ValueError(f"{where}:kinds key {code!r} is not an integer")
        if kind not in KERB_KINDS:
            raise ValueError(
                f"{where}:kinds[{code}] is {kind!r}, expected one of {', '.join(KERB_KINDS)}"
            )
        kinds[code] = str(kind)
    if not kinds:
        raise ValueError(f"{where}:kinds is empty")

    lengths = _measures(
        body, where, ("sample_m", "bridge_gap_m", "min_run_m", "max_offset_m"), positive=True
    )
    if lengths["min_run_m"] < lengths["sample_m"]:
        # A minimum shorter than the pitch cannot reject anything: the shortest
        # run the sampler can produce is one cell.
        raise ValueError(
            f"{where}:min_run_m ({lengths['min_run_m']}) is below sample_m "
            f"({lengths['sample_m']}), so it would reject nothing"
        )

    return KerbsideRestrictions(
        layer=_source_layer(body, where, _KERBSIDE_ROLES),
        painted_vehicle_types=frozenset(codes),
        kinds=kinds,
        sample_m=lengths["sample_m"],
        bridge_gap_m=lengths["bridge_gap_m"],
        min_run_m=lengths["min_run_m"],
        max_offset_m=lengths["max_offset_m"],
        audit=_kerbside_audit(body.get("audit"), f"{where}:audit"),
    )


def _kerbside_audit(body: Any, where: str) -> KerbsideAudit | None:
    """The optional second-source block, checked at load like everything else.

    Checked here even though only a tool reads it, because the alternative is a
    grader that fails halfway through a build's worth of work on a typo. An
    empty `kinds` is refused for the same reason the pipeline's is: it would
    grade every metre as an unknown kind and report perfect disagreement.
    """
    if body is None:
        return None
    if not isinstance(body, dict):
        raise ValueError(f"{where} must be a mapping, got {body!r}")

    kinds: dict[str, str] = {}
    for code, kind in _require(body, "kinds", where).items():
        if kind not in KERB_KINDS:
            raise ValueError(
                f"{where}:kinds[{code!r}] is {kind!r}, expected one of {', '.join(KERB_KINDS)}"
            )
        kinds[str(code)] = str(kind)
    if not kinds:
        raise ValueError(f"{where}:kinds is empty; the audit would grade every metre unknown")

    return KerbsideAudit(
        source=str(_require(body, "source", where)),
        layer=_source_layer(body, where, _KERBSIDE_AUDIT_ROLES),
        kinds=kinds,
    )
