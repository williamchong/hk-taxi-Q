"""The survey tables' committed fingerprints (`pipeline/fingerprints.py`, `Q342`)."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import pytest

from pipeline import fetch, fingerprints
from pipeline.config import Config
from pipeline.facade import HUE_SOURCE_ID
from pipeline.signboards import COLOUR_SOURCE_ID

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import survey_fingerprint


def sources(root: Path) -> Path:
    (root / "facade_colour").mkdir(parents=True)
    (root / "signboard_colour").mkdir()
    (root / "facade_colour" / "facade_lab.json").write_text(json.dumps({"B1": {}, "B2": {}}))
    (root / "facade_colour" / "facade_lab.11-SW-9D.json").write_text(json.dumps({"B1": {}}))
    (root / "signboard_colour" / "signboard_colour.json").write_text(
        json.dumps({"schema_version": 1, "boards": {"a": {}, "b": {}, "c": {}}})
    )
    return root


class TestFingerprint:
    def test_rows_are_counted_where_the_table_keeps_them(self, tmp_path: Path) -> None:
        found = fingerprints.on_disk(sources(tmp_path))
        assert {name: entry["rows"] for name, entry in found.items()} == {
            "facade_colour/facade_lab.json": 2,
            "facade_colour/facade_lab.11-SW-9D.json": 1,
            "signboard_colour/signboard_colour.json": 3,
        }

    def test_an_entry_holds_no_measurement(self, tmp_path: Path) -> None:
        for entry in fingerprints.on_disk(sources(tmp_path)).values():
            assert set(entry) == {"bytes", "rows", "sha256"}


class TestTracked:
    def test_the_tables_the_stages_read_are_tracked(self, hong_kong: Config) -> None:
        """The names are written out in `TRACKED`, away from the stages' own."""
        tracked = {pattern for pattern, _ in fingerprints.TRACKED}
        assert f"{HUE_SOURCE_ID}/{hong_kong.buildings.facade_hue_source}" in tracked
        assert f"{COLOUR_SOURCE_ID}/{hong_kong.signboards.colour_survey}" in tracked


class TestCheck:
    def record(self, tmp_path: Path) -> tuple[Path, Path]:
        root, record = sources(tmp_path / "sources"), tmp_path / "record.json"
        assert (
            survey_fingerprint.main(
                ["--write", "--sources-root", str(root), "--record", str(record)]
            )
            == 0
        )
        return root, record

    def check(self, root: Path, record: Path) -> int:
        return survey_fingerprint.main(["--sources-root", str(root), "--record", str(record)])

    def test_what_was_written_checks(self, tmp_path: Path) -> None:
        assert self.check(*self.record(tmp_path)) == 0

    def test_a_resurveyed_table_fails(self, tmp_path: Path) -> None:
        root, record = self.record(tmp_path)
        (root / "facade_colour" / "facade_lab.json").write_text(json.dumps({"B1": {}}))
        assert self.check(root, record) == 1

    def test_a_table_never_recorded_fails(self, tmp_path: Path) -> None:
        root, record = self.record(tmp_path)
        (root / "facade_colour" / "facade_lab.11-SE-6C.json").write_text(json.dumps({"B3": {}}))
        assert self.check(root, record) == 1

    def test_a_clone_without_the_tables_passes(self, tmp_path: Path) -> None:
        _, record = self.record(tmp_path)
        empty = tmp_path / "empty"
        empty.mkdir()
        assert self.check(empty, record) == 0

    def test_writing_keeps_a_table_this_machine_lacks(self, tmp_path: Path) -> None:
        root, record = self.record(tmp_path)
        (root / "signboard_colour" / "signboard_colour.json").unlink()
        survey_fingerprint.main(["--write", "--sources-root", str(root), "--record", str(record)])
        assert "signboard_colour/signboard_colour.json" in fingerprints.recorded(record)


class TestWarnIfMoved:
    @pytest.fixture
    def tree(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        root, record = sources(tmp_path / "sources"), tmp_path / "record.json"
        survey_fingerprint.main(["--write", "--sources-root", str(root), "--record", str(record)])
        monkeypatch.setattr(fetch, "SOURCES_ROOT", root)
        monkeypatch.setattr(fingerprints, "RECORD", record)
        return root

    def test_the_recorded_table_is_quiet(
        self, tree: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        path = tree / "facade_colour" / "facade_lab.json"
        with caplog.at_level(logging.WARNING):
            assert not fingerprints.warn_if_moved(path, path.read_bytes())
        assert not caplog.records

    def test_another_table_is_said(self, tree: Path, caplog: pytest.LogCaptureFixture) -> None:
        path = tree / "facade_colour" / "facade_lab.json"
        with caplog.at_level(logging.WARNING):
            assert fingerprints.warn_if_moved(path, b"{}")
        assert "not the table recorded" in caplog.text

    def test_a_named_root_is_not_asked(self, tree: Path) -> None:
        path = tree / "facade_colour" / "facade_lab.json"
        assert not fingerprints.warn_if_moved(path, b"{}", root=tree)
