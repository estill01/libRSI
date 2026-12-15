"""Shortlist previously approved, tunable functions using one measured Python workload."""

from __future__ import annotations

import ast
import inspect
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import Any

from ..discovery.understand import ApplicationMap
from ..identity import FrozenMap
from ._binding import Fn, _choices, bind_function, parameters, signature
from ._collection import _fixed
from ._modules import ModuleProject, members
from ._peers import match
from .activity import Opportunity
from .capturing import Capture, capture
from .collection import CaptureSet, Operation, Setting
from .profiling import ProfileReport, profile_workload
from .project import Project


class NoEligibleControls(ValueError):
    """Eligibility failed before profiling. Inspect skipped for per-component reasons."""

    def __init__(self, skipped: Mapping[str, str]) -> None:
        super().__init__(
            "no eligible controls, inspect .skipped or supply spaces to scout or use prepare"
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


def _menu(sig: inspect.Signature, space: Mapping[str, Sequence[Any]]) -> FrozenMap:
    """Freeze explicit choices before the workload can change its own authorization."""
    if not isinstance(space, Mapping) or not 1 <= len(space) <= 32:
        raise ValueError("supply one to 32 named controls per function")
    choices = {}
    for name, values in space.items():
        parameter = sig.parameters.get(name)
        if (
            type(name) is not str
            or parameter is None
            or parameter.kind != parameter.KEYWORD_ONLY
            or parameter.default is parameter.empty
        ):
            raise ValueError("scout controls require named keyword-only parameters with defaults")
        if (
            type(values) not in (list, tuple)
            or not 2 <= len(values) <= 256
            or any(type(v) not in (int, float, bool, str, type(None)) for v in values)
        ):
            raise ValueError("supply a list or tuple of 2 to 256 scalar choices per control")
        choices[name] = tuple(values)
    # The regular binder checks for duplicate choices and exact default membership.
    return FrozenMap(choices)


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
    _declarations: FrozenMap = field(default_factory=FrozenMap, repr=False)

    _minimum_calls: int = field(default=3, repr=False)
    _minimum_time_coverage: float = field(default=0.5, repr=False)

    @property
    def application(self) -> ApplicationMap:
        """The inspected map for selecting and pricing explicit plans."""
        return self._project.application

    def capture_many(
        self,
        operations: Sequence[Operation],
        *,
        group: Setting[str | None] = None,
        capacity: Setting[int] = 32,
        max_bytes: Setting[int] = 1 << 20,
    ) -> CaptureSet:
        """Open separate windows for a single fresh workflow, without running it.

        List eligible functions or their exact component names. Each option
        can be shared or supplied as a mapping over exactly this selection.
        """
        return CaptureSet(self, operations, group=group, capacity=capacity, max_bytes=max_bytes)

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
        if isinstance(self._project, ModuleProject):
            self._project.check_members()
        function = self._functions[component]
        candidates = self.substitutes.get(component, ())
        alternatives = {name: self._functions[name] for name in candidates}
        if alternatives:
            inventory = self._project._binding_inventory(component, alternatives)
            for name in (component, *candidates):
                fn = self._functions[name]
                current, _ = self._project._match(fn, inventory)
                if current != name or not _fixed(fn, signature(fn)):
                    raise ValueError("implementation changed after profiling")
        else:
            expected = self._declarations.get(component, self.controls[component])
            if not _fixed(function, signature(function)) or parameters(function) != expected:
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
    allow: Sequence[Fn] | None = None,
    modules: Sequence[ModuleType] | None = None,
    spaces: Mapping[Fn, Mapping[str, Sequence[Any]]] | None = None,
    match_tests: bool = False,
    minimum_calls: int = 3,
    minimum_time_coverage: float = 0.5,
    inline_generators: bool = False,
) -> Scout:
    """Run one authorized profile, or reuse one. Supply either allow or modules.

    Use allow for individual functions. Alternatively, modules authorizes
    discovery of local definitions in already loaded plain Python modules.
    Module discovery never imports code or infers substitute functions.

    A plain fixed-signature Python function is eligible when it matches the
    approved project and exposes usable keyword-only Literal controls or a
    host-supplied finite menu. An entry in spaces replaces all inferred
    controls on that function and must include each selected default. With
    match_tests=True, precheck control-specific assertions. Only individual
    allow entries can also qualify as substitutes when their supported
    tests and signatures match. The result includes no example values.
    Call capture() explicitly to authorize collection for the chosen function.
    """
    if type(match_tests) is not bool:
        raise TypeError("match_tests requires explicit permission to compare test inputs")
    if type(inline_generators) is not bool:
        raise TypeError("inline_generators requires a boolean")
    if isinstance(workload, ProfileReport) and workload.inline_generators is not inline_generators:
        raise ValueError("use the same inline_generators setting as the supplied profile")
    if (allow is None) == (modules is None):
        raise ValueError("choose either allow for individual functions or modules for discovery")
    if allow is not None and (not isinstance(allow, Sequence) or not 1 <= len(allow) <= 64):
        raise ValueError("supply one to 64 trusted functions")
    if spaces is None:
        spaces = {}
    if not isinstance(spaces, Mapping):
        raise ValueError("spaces must map allowed functions to control menus")
    if type(minimum_time_coverage) not in (float, int) or not 0 <= minimum_time_coverage <= 1:
        raise ValueError("expected minimum time coverage between zero and one")
    if type(minimum_calls) is not int or minimum_calls < 1:
        raise ValueError("supply a positive minimum call count")
    snapshot = project if isinstance(project, Project) else Project.inspect(project)
    skipped: dict[str, str] = {}
    owners = members(snapshot, modules, spaces, skipped) if modules is not None else None
    if owners is not None:
        allow = tuple(owners)
    assert allow is not None
    if any(not any(fn is allowed for allowed in allow) for fn in spaces):
        raise ValueError("spaces must map only explicitly allowed functions to control menus")
    inventory = snapshot._current()
    controls: dict[str, FrozenMap] = {}
    declarations: dict[str, FrozenMap] = {}
    functions: dict[str, Fn] = {}
    unconfigured: dict[str, Fn] = {}
    bindings = {}
    for function in allow:
        try:
            name, declaration = snapshot._match(function, inventory)
            if owners is not None and owners[function].component != name:
                raise ValueError("loaded function does not match the selected module")
        except ValueError:
            if owners is None or function in spaces:
                raise
            skipped[owners[function].component] = "unverified-source-or-defaults"
            continue
        if name in functions or name in skipped:
            raise ValueError("register each operation once")
        sig = signature(function)
        if not _fixed(function, sig):
            if function in spaces:
                raise ValueError("scout controls require a plain function with a fixed signature")
            skipped[name] = "variable-signature"
            continue
        try:
            knobs = _checked_controls(function, declaration)
        except ValueError:
            if owners is None or function in spaces:
                raise
            skipped[name] = "unverified-controls"
            continue
        if function in spaces:
            declarations[name] = knobs
            knobs = _menu(sig, spaces[function])
        if not knobs:
            if owners is None and match_tests:
                unconfigured[name] = function
                skipped[name] = "no-matching-tests"
            else:
                skipped[name] = "no-literal-controls"
            continue
        try:
            bindings[name] = bind_function(
                function, alternatives=None, space=knobs, initial=None, version=None, scorer=None
            )
        except (TypeError, ValueError):
            if owners is None or function in spaces:
                raise
            skipped[name] = "unsupported-controls-or-defaults"
            continue
        controls[name] = knobs
        functions[name] = function
    del inventory
    substitutes: dict[str, tuple[str, ...]] = {}
    if match_tests and (unconfigured or bindings):
        substitutes, incompatible = match(snapshot, unconfigured, bindings)
        for name in sorted(incompatible):
            skipped[name] = "incompatible-project-tests"
            del controls[name], functions[name]
            declarations.pop(name, None)
    for name, others in substitutes.items():
        function = unconfigured[name]
        controls[name] = FrozenMap({"method": ("current", *others)})
        functions[name] = function
        del skipped[name]
    if not functions:
        raise NoEligibleControls(skipped)
    if owners is not None:
        snapshot = ModuleProject.bind_members(snapshot, owners, functions)
        snapshot.check_members()
    if isinstance(workload, ProfileReport):
        report = workload
    else:
        report = profile_workload(
            snapshot.directory,
            workload,
            application=snapshot.application,
            exclude=snapshot.exclude,
            minimum_calls=minimum_calls,
            inline_generators=inline_generators,
        )
    # The workload itself can mutate code or options. Recheck the same snapshot.
    inventory = snapshot._current()
    for name, function in functions.items():
        component, declaration = snapshot._match(function, inventory)
        expected = {} if name in substitutes else declarations.get(name, controls[name])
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
    covered = report._covers(minimum_time_coverage)
    for name in functions:
        row = observations.get(name)
        if not covered:
            skipped[name] = "insufficient-coverage"
        elif row is None or row.outer_calls < minimum_calls:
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
        FrozenMap(declarations),
        minimum_calls,
        minimum_time_coverage,
    )
