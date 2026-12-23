"""A member `traffic_system.gd` keeps for its parts is still read by one (`Q319`).

The system's rules moved to static parts handed the system, so a member only a
part reads carries `@warning_ignore("unused_private_class_variable")`: the
class that declares it no longer names it. The ignore also silences the
warning for a member that has gone dead, which the split gave up. This is that
warning back, read off the files: each ignored member is named by a script in
`game/scripts/traffic/` other than the one that declares it.
"""

from __future__ import annotations

import re
from pathlib import Path

TRAFFIC = Path(__file__).resolve().parents[2] / "game" / "scripts" / "traffic"
SYSTEM = TRAFFIC / "traffic_system.gd"
_IGNORED = re.compile(
    r'^@warning_ignore\("unused_private_class_variable"\)\n(?:static )?var (_\w+)', re.MULTILINE
)


def ignored_members(source: str) -> list[str]:
    return _IGNORED.findall(source)


def unread(members: list[str], parts: dict[str, str]) -> list[str]:
    """The members no part names as a member of something: `system._name`."""
    return [
        name
        for name in members
        if not any(re.search(rf"\.{re.escape(name)}\b", text) for text in parts.values())
    ]


def test_every_ignored_member_is_read_by_a_part() -> None:
    members = ignored_members(SYSTEM.read_text(encoding="utf-8"))
    parts = {
        path.name: path.read_text(encoding="utf-8")
        for path in sorted(TRAFFIC.glob("*.gd"))
        if path != SYSTEM
    }
    # Zero ignores is the split undone or the pattern gone stale, not a pass.
    assert members
    assert unread(members, parts) == []


def test_a_member_no_part_reads_is_named() -> None:
    source = '@warning_ignore("unused_private_class_variable")\nvar _gone: int = 0\n'
    assert ignored_members(source) == ["_gone"]
    assert unread(["_gone", "_kept"], {"part.gd": "system._kept += 1\n# _gone\n"}) == ["_gone"]
