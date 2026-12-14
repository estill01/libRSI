"""A narrowly scoped host for integer-list selectors with executable regression cases.

The host reads literal references from tests without executing the test module.
Only the admitted function and a comparison counter enter the isolated worker.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from ..identity import FrozenMap, canonical_json, digest
from ..resources import Ledger
from ..sessions import Batch, Case, Cohort, Cohorts, Criterion, Goal, Host, Metric, Route, Scope
from .baseline import RegressionSuite
from .contracts import Action, DiscoverySpec
from .invention import Artifact
from .isolation import CandidateFailure, IsolatedPython
from .onboarding import DiscoveryTarget, Inspection, _inspect, _inventory, inspect_project

_DRIVER = """
class _Measured(int):
    comparisons = 0

    def __lt__(self, other):
        _Measured.comparisons += 1
        return int.__lt__(self, other)

    def __gt__(self, other):
        _Measured.comparisons += 1
        return int.__gt__(self, other)

def _measure(rows):
    out = []
    for case in rows:
        _Measured.comparisons = 0
        answer = _selector([_Measured(n) for n in case])
        out.append([int(answer), _Measured.comparisons])
    return out
"""
_ERROR = (
    "Which single-argument integer-list function returns sorted(values)[0] or sorted(values)[-1]?"
)
_TESTS = "Can you supply at least eight distinct trusted literal tests of the form assert f([3,1,2]) == 1?"


def _rewrite(source: str, entry: str) -> tuple[str, str]:
    """Recognize exactly one pure selector and replace its sort with an extremum scan."""
    tree = ast.parse(source)
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        raise ValueError(_ERROR)
    fn = tree.body[0]
    if fn.name != entry or len(fn.args.args) != 1 or entry in {"min", "max", "sorted", "int"}:
        raise ValueError(_ERROR)
    var = fn.args.args[0].arg
    if var in {"min", "max", "sorted"}:
        raise ValueError(_ERROR)
    for index, algorithm in ((0, "min"), (-1, "max")):
        reference = f"def {entry}({var}):\n    return sorted({var})[{index}]\n"
        if ast.dump(tree) == ast.dump(ast.parse(reference)):
            # Replace just the expression. Preserve comments, encoding marks,
            # names and source formatting outside the admitted transformation.
            statement = fn.body[0]
            assert isinstance(statement, ast.Return) and statement.value is not None
            value = statement.value
            assert value.end_lineno is not None and value.end_col_offset is not None
            raw = source.encode()
            lines = raw.splitlines(keepends=True)
            start = sum(map(len, lines[: value.lineno - 1])) + value.col_offset
            end = sum(map(len, lines[: value.end_lineno - 1])) + value.end_col_offset
            update = f"{algorithm}({var}) if {var} else sorted({var})[{index}]".encode()
            return algorithm, (raw[:start] + update + raw[end:]).decode()
    raise ValueError(_ERROR)


def _cases(
    entries: Mapping[str, bytes], inspection: Inspection, entry: str, module: str
) -> dict[str, tuple[list[int], int]]:
    cases: dict[str, tuple[list[int], int]] = {}
    for path in inspection.tests:
        tree = ast.parse(entries[path].decode())
        # Only literal direct assertions are supported. A different test
        # runner or a partially parsed suite needs an operator binding.
        if len(tree.body) < 2 or not isinstance(tree.body[0], ast.ImportFrom):
            raise ValueError(_TESTS)
        imported = tree.body[0]
        if (
            imported.module != module
            or imported.level
            or len(imported.names) != 1
            or imported.names[0].name != entry
            or imported.names[0].asname
        ):
            raise ValueError(_TESTS)
        names = set()
        for node in tree.body[1:]:
            if (
                not isinstance(node, ast.FunctionDef)
                or node.decorator_list
                or not node.name.startswith("test_")
                or node.name in names
                or node.name == entry
                or node.type_params
                or node.args.args
                or node.args.posonlyargs
                or node.args.kwonlyargs
                or node.args.vararg
                or node.args.kwarg
            ):
                raise ValueError(_TESTS)
            names.add(node.name)
            for statement in node.body:
                if not isinstance(statement, ast.Assert) or not isinstance(
                    statement.test, ast.Compare
                ):
                    raise ValueError(_TESTS)
                expr = statement.test
                call = expr.left
                if (
                    len(expr.ops) != 1
                    or not isinstance(expr.ops[0], ast.Eq)
                    or not isinstance(call, ast.Call)
                    or not isinstance(call.func, ast.Name)
                    or call.func.id != entry
                    or call.keywords
                    or len(call.args) != 1
                ):
                    raise ValueError(_TESTS)
                values = ast.literal_eval(call.args[0])
                result = ast.literal_eval(expr.comparators[0])
                if (
                    not isinstance(values, list)
                    or not 1 <= len(values) <= 4096
                    or type(result) is not int
                    or any(type(v) is not int for v in values)
                ):
                    raise ValueError(_TESTS)
                key = digest(values)
                if key in cases or len(cases) >= 512:
                    raise ValueError(_TESTS)
                cases[key] = (values, result)
    if len(cases) < 8:
        raise ValueError(_TESTS)
    return cases


@dataclass(frozen=True)
class Project:
    """A frozen host binding. Reload from the trusted project to check a handoff."""

    path: Path
    inspection: Inspection
    filename: str
    entry: str
    baseline: str
    candidate: str
    algorithm: str
    runner: IsolatedPython
    cohorts: Cohorts
    expected: FrozenMap
    exclude: tuple[str, ...]

    def dependencies(self) -> dict[str, str]:
        return {
            "project": inspect_project(self.path, exclude=self.exclude).root,
            "runtime": digest(IsolatedPython().dependencies),
        }

    def _check(self) -> None:
        if self.dependencies() != {
            "project": self.inspection.root,
            "runtime": digest(self.runner.dependencies),
        }:
            raise ValueError("source, regression suite or isolated runtime changed")

    def _rows(self, source: str, group: Cohort) -> list[dict[str, Any]]:
        driver = source + "\n_selector = " + self.entry + "\n" + _DRIVER
        data = [c.payload for c in group.cases]
        try:
            results = self.runner.run(driver, data, entry="_measure")
        except TimeoutError as exc:
            raise CandidateFailure("local comparison timed out") from exc
        rows = []
        for case, (value, work) in zip(group.cases, results, strict=True):
            correct = value == self.expected[case.case_id]
            if not correct and source == self.baseline:
                raise ValueError("baseline disagreed with a registered regression test")
            rows.append({"behavior": int(correct), "comparisons": work})
        return rows

    def evaluate(self, config: Mapping[str, Any], group: Cohort, *, ledger: Ledger) -> Batch:
        self._check()
        ledger.charge(evaluations=1)
        source = self.baseline if config["selector"] == "sorted" else self.candidate
        return Batch(self._rows(source, group), actual={"evaluations": 1, "dollars": 0})

    def bind(self) -> DiscoveryTarget:
        metric = Metric(
            "comparisons",
            "integer comparisons",
            "minimize",
            "mean ordering comparisons per call",
            "registered integer-list tests",
            "isolated-counter-v1",
            "original selector",
        )
        behavior = Metric(
            "behavior",
            "fraction",
            "maximize",
            "matches literal assertion",
            metric.population,
            "literal-equality-v1",
            "operator regression tests",
            aggregation="rate",
        )
        goal = Goal((Criterion(metric), Criterion(behavior, role="constraint", scope="case")))
        dependencies = {
            "project": self.inspection.root,
            "runtime": digest(self.runner.dependencies),
        }
        spec = DiscoverySpec(
            "seccomp-python-v1",
            "local-owner",
            family="integer-selector",
            dependencies=dependencies,
            actions={"linear-scan": Action("invention", level="implementation")},
        )
        costs = {
            stage: {"evaluations": 2, "dollars": 0}
            for stage in ("preparation", "search", "confirmation", "verification", "audit")
        }
        initial = {"selector": "sorted"}
        changed = {"selector": self.algorithm}

        def prepare(*, ledger: Ledger) -> dict[str, Any]:
            suite = RegressionSuite(
                goal,
                {},
                lambda: bool(self.expected),
                self.dependencies,
                dependencies,
                ("behavior",),
                repetitions=2,
                tolerance={"behavior": 0, "comparisons": 0},
            )

            def observe() -> Sequence[Mapping[str, Any]]:
                return self.evaluate(initial, self.cohorts.development, ledger=ledger).rows

            result = suite.run(host, observe)
            if not result["ready"]:
                raise ValueError("baseline or independent regression references need repair")
            return {"notes": canonical_json(result)}

        host = Host(
            "integer-selector",
            initial,
            Scope({"selector": ["sorted", self.algorithm]}),
            self.cohorts,
            self.evaluate,
            {m.key: m for m in goal.metrics},
            {"evaluations": 10, "dollars": 0},
            costs,
            goal=goal,
            candidates=[changed],
            routes=[Route("linear-scan")],
            version=self.inspection.root,
            evaluator_id="isolated-counter-v1",
            cases_id=self.cohorts.root,
            prepare=prepare,
            census=True,
            max_rounds=1,
            discovery=spec,
        )

        def export(config: Mapping[str, Any], goal_root: str) -> Artifact:
            self._check()
            if config != changed:
                raise ValueError("unrecognized selector revision")
            return Artifact.create(
                "code",
                {self.filename: self.baseline},
                {self.filename: self.candidate},
                environment=spec.environment,
                goal=goal_root,
                source_root=self.inspection.root,
                dependencies=dependencies,
                capabilities=("seccomp",),
                checks=self.inspection.tests,
            )

        return DiscoveryTarget(host, self.inspection, export, self._check)


def read_project(path: str | Path, *, exclude: Sequence[str] = ()) -> Project | Inspection:
    entries = _inventory(path, exclude)
    inspection = _inspect(entries)
    if inspection.questions:
        return inspection
    module, entry = inspection.entry_points[0].split(":")
    filename = module.replace(".", "/") + ".py"
    if filename not in entries:
        filename = "src/" + filename
    try:
        source = entries[filename].decode()
        algorithm, candidate = _rewrite(source, entry)
    except (ValueError, SyntaxError, KeyError, RecursionError):
        return replace(inspection, questions=(_ERROR,))
    try:
        cases = _cases(entries, inspection, entry, module)
    except (ValueError, SyntaxError, RecursionError):
        return replace(inspection, questions=(_TESTS,))
    if sys.platform != "linux":
        return replace(
            inspection,
            questions=("Which authorized Linux isolation host can execute this candidate?",),
        )
    rows = [Case(key, cases[key][0]) for key in sorted(cases)]
    panels = [
        Cohort(name, rows[i::4])
        for i, name in enumerate(("development", "confirmation", "verification", "audit"))
    ]
    return Project(
        Path(path).absolute(),
        inspection,
        filename,
        entry,
        source,
        candidate,
        algorithm,
        IsolatedPython(),
        Cohorts(panels[0], [panels[1]], [panels[2]], [panels[3]], source="literal-assertions-v1"),
        FrozenMap({k: v for k, (_, v) in cases.items()}),
        tuple(exclude),
    )


def project_target(
    path: str | Path, *, exclude: Sequence[str] = ()
) -> DiscoveryTarget | Inspection:
    """Choose the local adapter only after every required static binding resolves."""
    project = read_project(path, exclude=exclude)
    return project.bind() if isinstance(project, Project) else project
