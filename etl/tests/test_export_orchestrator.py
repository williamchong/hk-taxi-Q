"""`python -m pipeline`, with the stage table stubbed out.

What is worth pinning is the ordering and the stop-on-failure, not that the
stages work: they have their own tests. `test_export.py` holds the assembly
and the validation.
"""

from __future__ import annotations

import ast
import functools
from pathlib import Path

import pytest

from pipeline import __main__ as orchestrator
from tests.export_region import REGION


class TestOrchestrator:
    """The stage table, with the stages themselves stubbed out."""

    @staticmethod
    def _stub(monkeypatch, calls: list[tuple[str, list[str]]], failing: str | None = None):
        for name in list(orchestrator.STAGES):

            def run(argv: list[str], name: str = name) -> int:
                calls.append((name, argv))
                return 1 if name == failing else 0

            monkeypatch.setitem(orchestrator.STAGES, name, run)

    def test_every_stage_runs_in_dependency_order(self, monkeypatch) -> None:
        calls: list[tuple[str, list[str]]] = []
        self._stub(monkeypatch, calls)

        status = orchestrator.main(["--region", REGION])

        assert status == 0
        assert [name for name, _ in calls] == [
            "fetch",
            "podiums",
            "basemap",
            "buildings",
            "landmarks",
            "roads",
            "carve",
            "region",
            "surface",
            "press",
            "clearance",
            "fence",
            "fares",
            "tramway",
            "arrows",
            "boxjunctions",
            "crossings",
            "stopmarks",
            "roadtext",
            "roadmarks",
            "railings",
            "signs",
            "lamps",
            "trees",
            "signals",
            "tramlines",
            "busroutes",
            "parked",
            "stops",
            "planters",
            "paths",
            "signboards",
            "direction_signs",
            "backdrop",
            "export",
        ]

    def test_every_stage_gets_the_city_and_region(self, monkeypatch) -> None:
        calls: list[tuple[str, list[str]]] = []
        self._stub(monkeypatch, calls)

        orchestrator.main(["--region", REGION])

        assert all(argv == ["--region", REGION] for _, argv in calls)

    def test_force_reaches_fetch_and_nothing_else(self, monkeypatch) -> None:
        calls: list[tuple[str, list[str]]] = []
        self._stub(monkeypatch, calls)

        orchestrator.main(["--region", REGION, "--force"])

        assert calls[0][1][-1] == "--force"
        assert not any("--force" in argv for _, argv in calls[1:])

    def test_a_far_only_region_runs_its_fetch_and_its_far_version_alone(self, monkeypatch) -> None:
        """Seen and never driven (`Q249`): no stage that builds a street runs."""
        calls: list[tuple[str, list[str]]] = []
        self._stub(monkeypatch, calls)

        orchestrator.main(["--region", "tsim_sha_tsui"])

        assert [name for name, _ in calls] == ["fetch", "backdrop"]

    def test_from_skips_the_stages_before_it(self, monkeypatch) -> None:
        calls: list[tuple[str, list[str]]] = []
        self._stub(monkeypatch, calls)

        orchestrator.main(["--region", REGION, "--from", "surface"])

        assert [name for name, _ in calls] == [
            "surface",
            "press",
            "clearance",
            "fence",
            "fares",
            "tramway",
            "arrows",
            "boxjunctions",
            "crossings",
            "stopmarks",
            "roadtext",
            "roadmarks",
            "railings",
            "signs",
            "lamps",
            "trees",
            "signals",
            "tramlines",
            "busroutes",
            "parked",
            "stops",
            "planters",
            "paths",
            "signboards",
            "direction_signs",
            "backdrop",
            "export",
        ]

    def test_force_without_fetch_is_refused_rather_than_ignored(self, monkeypatch) -> None:
        calls: list[tuple[str, list[str]]] = []
        self._stub(monkeypatch, calls)

        with pytest.raises(SystemExit):
            orchestrator.main(["--region", REGION, "--from", "roads", "--force"])

        assert calls == []

    def test_a_failing_stage_stops_the_run(self, monkeypatch) -> None:
        """Every later stage reads what an earlier one writes, so carrying on
        would build the rest of the region from the previous run's output."""
        calls: list[tuple[str, list[str]]] = []
        self._stub(monkeypatch, calls, failing="roads")

        status = orchestrator.main(["--region", REGION])

        assert status == 1
        assert [name for name, _ in calls] == [
            "fetch",
            "podiums",
            "basemap",
            "buildings",
            "landmarks",
            "roads",
        ]


class TestOrchestratorSideBySide:
    """`--jobs`: the same stages, each started when what it `NEEDS` is done."""

    @staticmethod
    def _stub(monkeypatch, failing: str | None = None) -> list[tuple[str, list[str], set[str]]]:
        """Stub the per-stage process. Each call records the stages that had
        already FINISHED when it started, which is the only thing the schedule
        promises — the order two independent stages start in is not."""
        calls: list[tuple[str, list[str], set[str]]] = []
        finished: set[str] = set()

        def run(name: str, argv: list[str]) -> tuple[int, str, float]:
            calls.append((name, argv, set(finished)))
            if name == failing:
                return 1, f"{name} broke\n", 0.0
            finished.add(name)
            return 0, f"{name} ran\n", 0.0

        monkeypatch.setattr(orchestrator, "_run_stage", run)
        return calls

    def test_every_stage_is_scheduled(self) -> None:
        """A stage with no entry would start first and read whatever was on
        disk; a need that comes LATER in `STAGES` would make the serial order,
        which is the default run, a wrong one."""
        order = list(orchestrator.STAGES)
        assert list(orchestrator.NEEDS) == order
        for name, needs in orchestrator.NEEDS.items():
            assert all(order.index(need) < order.index(name) for need in needs), name
        # `export` names the bundle, so it waits for every stage there is.
        waited_for: set[str] = set()
        frontier = ["export"]
        while frontier:
            for need in orchestrator.NEEDS[frontier.pop()]:
                if need not in waited_for:
                    waited_for.add(need)
                    frontier.append(need)
        assert waited_for == set(order) - {"export"}

    def test_a_stage_needs_every_stage_whose_document_it_reads(self) -> None:
        """`NEEDS` was measured once, off an audit hook, and is kept by hand: a
        stage that starts reading a sibling's document and names no need for it
        races that sibling under `--jobs` and reads the last run's file, which
        usually still "works". A document is read by its `*_NAME` and
        `*_SCHEMA`, so importing either from another stage's module is the
        read, and the writer must be in this stage's needs, directly or not.

        The read is looked for in the stage's module and in every module it
        imports that is no stage of its own, to any depth: a stage split into
        parts (`Q316`, `Q319`) reads through them, and `clearance`'s graph is
        named in `clearance_corridor.py`."""
        stage_of = {entry.__module__: name for name, entry in orchestrator.STAGES.items()}
        root = Path(orchestrator.__file__).resolve().parent

        def everything_needed(name: str) -> set[str]:
            found: set[str] = set()
            frontier = [name]
            while frontier:
                for need in orchestrator.NEEDS[frontier.pop()]:
                    if need not in found:
                        found.add(need)
                        frontier.append(need)
            return found

        def file_of(module: str) -> Path:
            return root.joinpath(*module.split(".")[1:]).with_suffix(".py")

        @functools.cache
        def imports_of(module: str) -> list[ast.ImportFrom]:
            tree = ast.parse(file_of(module).read_text(encoding="utf-8"))
            return [node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]

        def parts_of(module: str) -> set[str]:
            """The stage's module and the non-stage modules it reaches."""
            found = {module}
            frontier = [module]
            while frontier:
                for node in imports_of(frontier.pop()):
                    # `from pipeline import x` names a module in its aliases.
                    for name in (node.module, *(f"{node.module}.{a.name}" for a in node.names)):
                        if name in found or name in stage_of or not name.startswith("pipeline."):
                            continue
                        if file_of(name).is_file():
                            found.add(name)
                            frontier.append(name)
            return found

        unscheduled: set[str] = set()
        for module, name in stage_of.items():
            needed = everything_needed(name)
            for part in sorted(parts_of(module)):
                for node in imports_of(part):
                    if node.module not in stage_of:
                        continue
                    writer = stage_of[node.module]
                    documents = [
                        alias.name
                        for alias in node.names
                        if alias.name.endswith(("_NAME", "_SCHEMA")) or alias.name == "read_graph"
                    ]
                    if documents and writer != name and writer not in needed:
                        where = "" if part == module else f" in {part}"
                        unscheduled.add(f"{name} reads {writer}'s {', '.join(documents)}{where}")
        assert sorted(unscheduled) == []

    def test_every_report_counter_is_read_somewhere(self) -> None:
        """A counter that is incremented and never read is one nobody can see
        move (`Q58`, `Q72`): `AreaReport`'s two refusals were counted for months
        and reached no log and no document. Every field of every stage's
        `*Report` dataclass must be read by the pipeline or a grader — a
        `report.x += 1` is a write and does not count — unless the module
        publishes the whole report at once (`asdict`, `vars`)."""
        root = Path(orchestrator.__file__).resolve().parent
        sources = {path: path.read_text(encoding="utf-8") for path in sorted(root.rglob("*.py"))}
        for path in sorted((root.parent.parent / "tools").rglob("*.py")):
            sources[path] = path.read_text(encoding="utf-8")
        trees = {path: ast.parse(source) for path, source in sources.items()}
        read = {
            node.attr
            for tree in trees.values()
            for node in ast.walk(tree)
            if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load)
        }
        unread: list[str] = []
        for path, tree in trees.items():
            if root not in path.parents or "asdict(" in sources[path] or "vars(" in sources[path]:
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.ClassDef) or not node.name.endswith("Report"):
                    continue
                unread += [
                    f"{path.name}:{node.name}.{field.target.id}"
                    for field in node.body
                    if isinstance(field, ast.AnnAssign)
                    and isinstance(field.target, ast.Name)
                    and field.target.id not in read
                ]
        assert unread == []

    def test_no_stage_starts_before_what_it_needs_has_finished(self, monkeypatch) -> None:
        calls = self._stub(monkeypatch)

        assert orchestrator.main(["--region", REGION, "--jobs", "4"]) == 0

        assert sorted(name for name, _, _ in calls) == sorted(orchestrator.STAGES)
        for name, argv, done_before in calls:
            assert argv == ["--region", REGION]
            assert done_before.issuperset(orchestrator.NEEDS[name]), name

    def test_a_skipped_stage_counts_as_done(self, monkeypatch) -> None:
        calls = self._stub(monkeypatch)

        assert orchestrator.main(["--region", REGION, "--from", "surface", "--jobs", "4"]) == 0

        order = list(orchestrator.STAGES)
        assert sorted(name for name, _, _ in calls) == sorted(order[order.index("surface") :])

    def test_force_still_reaches_fetch_alone(self, monkeypatch) -> None:
        calls = self._stub(monkeypatch)

        orchestrator.main(["--region", REGION, "--jobs", "4", "--force"])

        assert [argv for name, argv, _ in calls if name == "fetch"] == [
            ["--region", REGION, "--force"]
        ]
        assert all("--force" not in argv for name, argv, _ in calls if name != "fetch")

    def test_nothing_that_needed_a_failed_stage_starts(self, monkeypatch, caplog) -> None:
        calls = self._stub(monkeypatch, failing="roads")

        with caplog.at_level("INFO"):
            status = orchestrator.main(["--region", REGION, "--jobs", "4"])

        assert status == 1
        started = {name for name, _, _ in calls}
        assert "roads" in started
        assert started.isdisjoint({"carve", "region", "surface", "fares", "tramway", "export"})
        assert "roads broke" in caplog.text
        assert "complete in" not in caplog.text

    def test_a_failure_starts_nothing_new_however_independent(self, monkeypatch) -> None:
        """`landmarks` and `roads` need nothing `podiums` writes, and they still
        must not start behind its failure: the run is over, and a stage begun
        then is work thrown away and a log that outlives the error."""
        import threading

        broke, third = threading.Event(), threading.Event()
        started: list[str] = []

        def run(name: str, argv: list[str]) -> tuple[int, str, float]:
            started.append(name)
            if name == "podiums":
                broke.set()
                return 1, "", 0.0
            if name == "basemap":
                # Held until the failure is in AND has been seen: `broke` is set
                # a moment before the failing stage's result lands, so finishing
                # on it alone could free a slot while the run still looked
                # healthy. A run that wrongly starts a third stage ends the hold
                # early; a right one waits it out.
                assert broke.wait(timeout=10.0)
                third.wait(timeout=0.5)
            elif name != "fetch":
                third.set()
            return 0, "", 0.0

        monkeypatch.setattr(orchestrator, "_run_stage", run)

        assert orchestrator.main(["--region", REGION, "--jobs", "2"]) == 1
        assert sorted(started) == ["basemap", "fetch", "podiums"]

    def test_the_log_is_printed_in_the_serial_order(self, monkeypatch, caplog) -> None:
        self._stub(monkeypatch)

        with caplog.at_level("INFO"):
            orchestrator.main(["--region", REGION, "--jobs", "4"])

        ran = [line.removesuffix(" ran") for line in caplog.text.splitlines() if " ran" in line]
        assert [name.split()[-1] for name in ran] == list(orchestrator.STAGES)

    def test_jobs_below_one_is_refused(self) -> None:
        with pytest.raises(SystemExit):
            orchestrator.main(["--region", REGION, "--jobs", "0"])
