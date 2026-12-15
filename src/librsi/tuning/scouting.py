"""Shortlist previously approved, tunable functions using one measured Python workload."""

from __future__ import annotations

import ast
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any

from ..identity import FrozenMap
from ._binding import Fn, _choices, bind_function, parameters, signature
from ._collection import _fixed
from ._peers import match
from .activity import Opportunity
from .capturing import Capture, capture
from .profiling import ProfileReport, profile_workload
from .project import Project


class NoEligibleControls(ValueError):
    """Eligibility failed before profiling. Inspect skipped for per-component reasons."""

    def __init__(self, skipped: Mapping[str, str]) -> None:
        super().__init__(
            "no eligible controls, inspect .skipped or register a space or alternatives with prepare"
        )
        self.skipped = FrozenMap(skipped)


def _checked_controls(function: Fn, declaration: ast.arguments) -> FrozenMap:
    """Literal choices live outside function bytecode. Verify their source too."""
    options = parameters(function)
    expected = {}
    for parameter, default in zip(declaration.kwonlyargs, declaration.kw_defaults, strict=True):
        if default is None:
            continue
        node = parameter.annotation
        annotation = None
        if isinstance(node, ast.Subscript):
            annotation = ast.unparse(node)
        elif isinstance(node, ast.Constant) and type(node.value) is str:
            annotation = node.value
        if values := _choices(annotation, ast.literal_eval(default)):
            expected[parameter.arg] = values
    if options != expected:
        raise ValueError("registered controls differ from inspected Literal declarations")
    return options


@dataclass(frozen=True, slots=True)
class Scout:
    """A private ranking. No arguments or answers have been collected by this tool."""

    profile: ProfileReport
    opportunities: tuple[Opportunity, ...]
    controls: FrozenMap
    skipped: FrozenMap
    _project: Project = field(repr=False)
    _functions: Mapping[str, Fn] = field(repr=False)
    substitutes: FrozenMap = field(default_factory=lambda: FrozenMap({}))

    @property
    def lead(self) -> Opportunity | None:
        return self.opportunities[0] if self.opportunities else None

    def capture(
        self,
        *,
        component: str | None = None,
        capacity: int = 32,
        max_bytes: int = 1 << 20,
        group: str | None = None,
    ) -> Capture[..., Any]:
        """Open a bounded window for the top lead or a named qualified alternative."""
        if component is None and self.lead:
            component = self.lead.component
        if component is None or not any(op.component == component for op in self.opportunities):
            raise ValueError("select a measured, eligible component")
        function = self._functions[component]
        candidates = self.substitutes.get(component, ())
        alternatives = {name: self._functions[name] for name in candidates}
        if alternatives:
            inventory = self._project._current()
            for name in (component, *candidates):
                fn = self._functions[name]
                current, _ = self._project._match(fn, inventory)
                if current != name or not _fixed(fn, signature(fn)):
                    raise ValueError("implementation changed after profiling")
        elif parameters(function) != self.controls[component]:
            raise ValueError("registered controls changed after profiling")
        return capture(
            function,
            name=component,
            project=self._project,
            capacity=capacity,
            max_bytes=max_bytes,
            group=group,
            space=None if alternatives else self.controls[component],
            alternatives=alternatives or None,
        )


def scout(
    project: Project | str | Path,
    workload: Fn | ProfileReport,
    *,
    allow: Sequence[Fn],
    match_tests: bool = False,
    minimum_calls: int = 3,
    minimum_time_coverage: float = 0.5,
) -> Scout:
    """Run one authorized profile, or reuse one. Only allowlisted functions are eligible.

    A plain fixed-signature Python function is eligible when it matches the
    approved project and exposes usable keyword-only Literal controls. With
    match_tests=True, also precheck control-specific assertions and compare
    functions without controls whose supported local tests and signatures
    match. This authorizes reading literal examples
    for matching, not replay. The returned ranking includes no example values.
    Call capture() explicitly to authorize collection for the chosen function.
    """
    if type(match_tests) is not bool:
        raise TypeError("match_tests requires explicit permission to compare test inputs")
    if not isinstance(allow, Sequence) or not 1 <= len(allow) <= 64:
        raise ValueError("supply one to 64 trusted functions")
    if type(minimum_time_coverage) not in (float, int) or not 0 <= minimum_time_coverage <= 1:
        raise ValueError("expected minimum time coverage between zero and one")
    if type(minimum_calls) is not int or minimum_calls < 1:
        raise ValueError("supply a positive minimum call count")
    snapshot = project if isinstance(project, Project) else Project.inspect(project)
    inventory = snapshot._current()
    controls: dict[str, FrozenMap] = {}
    functions: dict[str, Fn] = {}
    skipped: dict[str, str] = {}
    unconfigured: dict[str, Fn] = {}
    bindings = {}
    for function in allow:
        name, declaration = snapshot._match(function, inventory)
        if name in functions or name in skipped:
            raise ValueError("register each operation once")
        sig = signature(function)
        if not _fixed(function, sig):
            skipped[name] = "variable-signature"
            continue
        knobs = _checked_controls(function, declaration)
        if not knobs:
            unconfigured[name] = function
            skipped[name] = "no-matching-tests" if match_tests else "no-literal-controls"
            continue
        bindings[name] = bind_function(
            function, alternatives=None, space=knobs, initial=None, version=None, scorer=None
        )
        controls[name] = knobs
        functions[name] = function
    del inventory
    substitutes: dict[str, tuple[str, ...]] = {}
    if match_tests and (unconfigured or bindings):
        substitutes, incompatible = match(snapshot, unconfigured, bindings)
        for name in sorted(incompatible):
            skipped[name] = "incompatible-project-tests"
            del controls[name], functions[name]
    for name, others in substitutes.items():
        function = unconfigured[name]
        controls[name] = FrozenMap({"method": ("current", *others)})
        functions[name] = function
        del skipped[name]
    if not functions:
        raise NoEligibleControls(skipped)
    if isinstance(workload, ProfileReport):
        report = workload
    else:
        report = profile_workload(
            snapshot.directory,
            workload,
            application=snapshot.application,
            exclude=snapshot.exclude,
            minimum_calls=minimum_calls,
        )
    # The workload itself can mutate code or options. Recheck the same snapshot.
    inventory = snapshot._current()
    for name, function in functions.items():
        component, declaration = snapshot._match(function, inventory)
        expected = {} if name in substitutes else controls[name]
        if (
            component != name
            or not _fixed(function, signature(function))
            or _checked_controls(function, declaration) != expected
        ):
            raise ValueError("registered controls changed during profiling")
    leads = report.rank(
        application=snapshot.application,
        minimum_calls=minimum_calls,
        minimum_time_coverage=minimum_time_coverage,
        components=tuple(functions),
    )
    observations = {f.component: f for f in report.functions}
    coverage = report.time_coverage
    for name in functions:
        row = observations.get(name)
        if coverage is None or coverage < minimum_time_coverage:
            skipped[name] = "insufficient-coverage"
        elif row is None or row.calls < minimum_calls:
            skipped[name] = "insufficient-calls"
        elif not row.self_ns:
            skipped[name] = "no-measured-time"
    return Scout(
        report,
        leads,
        FrozenMap(controls),
        FrozenMap(skipped),
        snapshot,
        MappingProxyType(functions),
        FrozenMap(substitutes),
    )
