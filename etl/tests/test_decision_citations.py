"""Every `Qnnn` cited in backticks names a record in docs/decisions/.

A comment or rule carries the claim and cites its decision for the evidence
(CONTRIBUTING.md). A citation that resolves to nothing sends the reader to no
evidence at all, and a typo reads exactly like a real one. This cannot tell a
citation of the wrong decision (`Q59` for the winding signs, `Q259`) from the
right one; it holds that the decision exists.

A record is one file, and `docs/DECISIONS.md` is the index a tool writes from
them, so a record added without it is one no reader searching the index finds.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import decisions_index

ROOT = Path(__file__).resolve().parents[2]
CITATION = re.compile(r"`(Q\d+)`")
TEXT = (".py", ".gd", ".md", ".gdshader", ".gdshaderinc", ".sh", ".yaml", ".toml", ".cfg")


def _decided() -> set[str]:
    """The ids a record's heading carries; one heading can carry several."""
    headings = [decisions_index.heading(path) for path in decisions_index.records()]
    return {q for heading in headings for q in CITATION.findall(heading.split(" — ")[0])}


def _tracked() -> list[Path]:
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True, text=True
    ).stdout
    return [ROOT / name for name in listed.split("\0") if name.endswith(TEXT)]


def test_every_cited_decision_exists() -> None:
    decided = _decided()
    assert len(decided) > 200, f"read only {len(decided)} decisions"
    dangling = []
    for path in _tracked():
        text = path.read_text(errors="replace")
        for match in CITATION.finditer(text):
            if match.group(1) not in decided:
                line = text.count("\n", 0, match.start()) + 1
                dangling.append(f"{path.relative_to(ROOT)}:{line} {match.group(1)}")
    assert not dangling, "cites a decision with no record:\n" + "\n".join(dangling)


def test_the_index_is_the_one_the_records_make() -> None:
    assert decisions_index.INDEX.read_text() == decisions_index.build(), (
        "docs/DECISIONS.md is stale: run tools/decisions_index.py"
    )
