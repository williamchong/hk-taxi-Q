"""Fingerprints of the hand-run survey tables, so git records when one moves (`Q342`).

The survey tables under `etl/sources/` are measured off government data and are
never committed (hard rule 7), which left nothing in git to say one had been
re-run, widened or lost: Causeway Bay built for three months from a table that
did not hold its sheets (`Q341`). `etl/survey_fingerprints.json` is committed
and holds, per table, a hash, a size and a row count — no measurement — so a
survey change is a diff, and a build reading another table than the recorded
one says so.

`tools/survey_fingerprint.py` writes and checks the record; the stages that
read a table call `warn_if_moved`.
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from pipeline import fetch
from pipeline.documents import read_document, write_document

log = logging.getLogger(__name__)

RECORD = Path(__file__).resolve().parents[1] / "survey_fingerprints.json"
RECORD_SCHEMA = 1
REWRITE = "tools/survey_fingerprint.py --write"

# Each tracked table: a glob under the sources root, and the key its rows sit
# under (None: the document is the rows). The per-sheet façade tables are
# tracked beside the merged one so a diff names the sheet that moved.
TRACKED: tuple[tuple[str, str | None], ...] = (
    ("facade_colour/facade_lab.json", None),
    ("facade_colour/facade_lab.*.json", None),
    ("signboard_colour/signboard_colour.json", "boards"),
)


def fingerprint(data: bytes, rows_key: str | None) -> dict[str, Any]:
    """One table's entry: what identifies it, and nothing it measured."""
    document = json.loads(data)
    rows = document if rows_key is None else document[rows_key]
    return {"bytes": len(data), "rows": len(rows), "sha256": hashlib.sha256(data).hexdigest()}


def on_disk(root: Path | None = None) -> dict[str, dict[str, Any]]:
    """The entry of every tracked table present under `root`, by its path there."""
    root = root or fetch.SOURCES_ROOT
    found: dict[str, dict[str, Any]] = {}
    for pattern, rows_key in TRACKED:
        for path in sorted(root.glob(pattern)):
            found[path.relative_to(root).as_posix()] = fingerprint(path.read_bytes(), rows_key)
    return found


def recorded(record: Path | None = None) -> dict[str, dict[str, Any]]:
    """The committed entries, or none where the record has not been written."""
    try:
        return read_document(record or RECORD, RECORD_SCHEMA, REWRITE)["tables"]
    except FileNotFoundError:
        return {}


def write_record(tables: dict[str, dict[str, Any]], record: Path | None = None) -> None:
    """The record, its tables in name order so a re-write of the same tables is no diff."""
    write_document(
        record or RECORD, {"schema_version": RECORD_SCHEMA, "tables": dict(sorted(tables.items()))}
    )


def warn_if_moved(path: Path, data: bytes, *, root: Path | None = None) -> bool:
    """Warn where the table a stage just read is not the one the record holds.

    Asked of the real sources tree only: a caller that names its own `root` is
    a test or an A/B side, and the record describes neither. A table the record
    does not name is said too — it was surveyed and never recorded.
    """
    if root is not None:
        return False
    name = path.relative_to(fetch.SOURCES_ROOT).as_posix()
    entry = recorded().get(name)
    if entry is not None and entry["sha256"] == hashlib.sha256(data).hexdigest():
        return False
    log.warning(
        "%s is %s etl/survey_fingerprints.json — after a survey run, "
        "tools/survey_fingerprint.py --write and commit the record",
        name,
        "not in" if entry is None else "not the table recorded in",
    )
    return True
