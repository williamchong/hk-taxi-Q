"""Write `docs/DECISIONS.md`, the index of the records in `docs/decisions/`.

A record is one file, so a reader opens the decision a citation names and
nothing else; the log was one 400 kB file before, which no reader could hold.
What that loses is the list of headings, and this writes it back: one line per
record, its IDs and its claim, linked to its file.

`--check` writes nothing and exits 1 when the index on disk is not the one the
records make; `test_decision_citations.py` holds the same thing.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORDS = ROOT / "docs" / "decisions"
INDEX = ROOT / "docs" / "DECISIONS.md"
ID = re.compile(r"`([QP]\d[^`]*)`")
SECTIONS = ("Questions", "Tasks", "Standing decisions")

HEADER = """\
# Decisions — index

Written by `tools/decisions_index.py`; do not edit. One record is one file in
[`decisions/`](decisions/), and [`decisions/README.md`](decisions/README.md) says how to write one.
Open the record a citation names (`Q316` is `decisions/Q316.md`); search this page by subject.
"""


def heading(path: Path) -> str:
    """A record's first line, without its `# `."""
    with path.open() as lines:
        first = lines.readline().rstrip("\n")
    if not first.startswith("# "):
        raise ValueError(f"{path.relative_to(ROOT)} does not open with a `# ` heading")
    return first[2:]


def ids(title: str) -> list[str]:
    """The IDs a heading carries before its dash; one heading can carry several."""
    return ID.findall(title.split(" — ")[0])


def records() -> list[Path]:
    return sorted(p for p in RECORDS.glob("*.md") if p.name != "README.md")


def _order(path: Path) -> tuple[int, list[int | str], str]:
    """Questions by number, then tasks, then the records that carry no ID."""
    keys = ids(heading(path))
    if not keys:
        return (2, [], path.name)
    section = 0 if keys[0].startswith("Q") else 1
    # Numbers compare as numbers, so `Q9` sorts before `Q10`.
    parts = [int(p) if p.isdigit() else p for p in re.findall(r"\d+|\D+", keys[0])]
    return (section, parts, path.name)


def build() -> str:
    by_section: dict[int, list[str]] = {0: [], 1: [], 2: []}
    for path in sorted(records(), key=_order):
        title = heading(path)
        key, dash, claim = title.partition(" — ")
        link = f"decisions/{path.name}"
        line = f"- [{key}]({link}) — {claim}" if dash else f"- [{title}]({link})"
        by_section[_order(path)[0]].append(line)
    parts = [HEADER]
    for number, name in enumerate(SECTIONS):
        parts.append(f"## {name}\n\n" + "\n".join(by_section[number]) + "\n")
    return "\n".join(parts)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 if stale")
    args = parser.parse_args()
    index = build()
    if args.check:
        if not INDEX.exists() or INDEX.read_text() != index:
            print(f"{INDEX.relative_to(ROOT)} is stale: run tools/decisions_index.py")
            return 1
        return 0
    INDEX.write_text(index)
    print(f"wrote {INDEX.relative_to(ROOT)}: {len(records())} records")
    return 0


if __name__ == "__main__":
    sys.exit(main())
