"""Check or write the committed fingerprints of the hand-run survey tables (`Q342`).

The tables under `etl/sources/` are never committed; `etl/survey_fingerprints.json`
is, and holds a hash, a size and a row count for each. This compares the tables
on this machine with the record, or with `--write` makes the record say what is
here. Run `--write` after any survey run and commit the record with the change
that caused it.

A table the record names and this machine does not hold is not a failure: a
fresh clone has none and builds from the height ramp. A table that is here and
differs from the record, or is not in it, is.

Run:  .venv/bin/python tools/survey_fingerprint.py
      .venv/bin/python tools/survey_fingerprint.py --write
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "etl"))

from pipeline.fingerprints import RECORD, on_disk, recorded, write_record  # noqa: E402


def compare(
    here: dict[str, dict[str, Any]], record: dict[str, dict[str, Any]]
) -> tuple[list[str], list[str]]:
    """`(lines, faults)`: one line a table, and the ones that fail the check."""
    lines: list[str] = []
    faults: list[str] = []
    for name in sorted(here.keys() | record.keys()):
        if name not in here:
            lines.append(f"  absent  {name} (recorded at {record[name]['rows']} rows)")
        elif name not in record:
            faults.append(f"  FAIL    {name}: {here[name]['rows']} rows here, not in the record")
        elif here[name]["sha256"] != record[name]["sha256"]:
            faults.append(
                f"  FAIL    {name}: {here[name]['rows']} rows here, "
                f"{record[name]['rows']} recorded, and the hashes differ"
            )
        else:
            lines.append(f"  ok      {name} ({here[name]['rows']} rows)")
    return lines, faults


def merged(
    here: dict[str, dict[str, Any]], record: dict[str, dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """What `--write` records: every table here, and the absent ones as they were.

    A table this machine does not hold keeps its entry, so writing the record
    from a machine with one survey does not erase the other.
    A table renamed or withdrawn therefore stays, read as `absent`, until
    its entry is deleted from the record by hand.
    """
    return {**record, **here}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--write", action="store_true", help="record the tables on this machine")
    parser.add_argument("--sources-root", type=Path, help="override etl/sources")
    parser.add_argument("--record", type=Path, default=RECORD, help="the committed record")
    arguments = parser.parse_args(argv)
    if arguments.write and arguments.sources_root and arguments.record == RECORD:
        parser.error("--write from another sources tree needs its own --record")

    here = on_disk(arguments.sources_root)
    record = recorded(arguments.record)
    if arguments.write:
        tables = merged(here, record)
        write_record(tables, arguments.record)
        print(f"wrote {arguments.record}: {len(tables)} tables, {len(here)} from this machine")
        return 0
    lines, faults = compare(here, record)
    print("\n".join(lines + faults))
    if faults:
        print("  after a survey run: tools/survey_fingerprint.py --write, and commit the record")
    return 1 if faults else 0


if __name__ == "__main__":
    raise SystemExit(main())
