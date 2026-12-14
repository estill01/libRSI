"""Content-addressed, reversible candidate snapshots. Only a host writes files."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, Self

from ..identity import FrozenMap, digest
from .records import label, labels

type Document = Mapping[str, Any]


def _syntax(snapshot: FrozenMap) -> None:
    for path, source in snapshot.items():
        name = PurePosixPath(path)
        if (
            not isinstance(source, str)
            or name.is_absolute()
            or str(name) != path
            or not name.parts
            or ".." in name.parts
            or any(c in path for c in ("\\", ":"))
            or not path.isprintable()
        ):
            raise ValueError("expected normalized relative paths and UTF-8 text")
        if name.suffix == ".py":
            if len(source.encode("utf-8")) > 1_048_576:
                raise ValueError("oversize source requires separate host review")
            try:
                compile(source, path, "exec", dont_inherit=True)
            except (SyntaxError, RecursionError) as exc:
                raise ValueError("invalid Python syntax") from exc


def _validate(kind: str, baseline: FrozenMap, candidate: FrozenMap, goal: str) -> None:
    if kind == "code":
        _syntax(baseline)
        _syntax(candidate)
    elif kind == "procedure":
        from ..representations import Procedure

        Procedure.from_dict(baseline).substitute(Procedure.from_dict(candidate))
    elif kind == "graph":
        from .invention import Graph

        old = Graph.from_dict(baseline)
        new = Graph.from_dict(candidate)
        old.validate_replacement(new)
    elif kind == "router":
        from .routing import Router

        prior = Router.from_dict(baseline)
        proposed = Router.from_dict(candidate)
        if not set(prior.mandatory) <= set(proposed.mandatory):
            raise ValueError("removed a mandatory check")
    elif kind == "reformulation":
        from .invention import Reformulation

        reduction = Reformulation.from_dict(candidate)
        if digest(baseline) != reduction.original.root or reduction.goal != goal:
            raise ValueError("changed the reduction source or goal")
    elif kind != "config":
        raise ValueError("unsupported artifact type")


@dataclass(frozen=True, slots=True)
class Artifact:
    """An immutable proposal bound to the source, goal and environment.

    The source root can identify a larger host snapshot than the changed
    objects. Reconstruct in a disposable host before comparing the candidate.
    """

    kind: str
    baseline: FrozenMap
    candidate: FrozenMap
    environment: str
    goal: str
    source_root: str
    dependencies: FrozenMap
    parents: tuple[str, ...]
    capabilities: tuple[str, ...]
    checks: tuple[str, ...]

    def __post_init__(self) -> None:
        for item in (self.environment, self.goal, self.source_root):
            label(item)
        for key in ("baseline", "candidate", "dependencies"):
            data = getattr(self, key)
            if not isinstance(data, Mapping):
                raise TypeError("artifact snapshots and dependencies are mappings")
            object.__setattr__(self, key, FrozenMap(data))
        for name, version in self.dependencies.items():
            label(name)
            label(version)
        for key in ("parents", "capabilities", "checks"):
            object.__setattr__(self, key, labels(getattr(self, key)))
        if self.candidate_root == self.baseline_root:
            raise ValueError("an artifact needs a change")
        _validate(self.kind, self.baseline, self.candidate, self.goal)

    @classmethod
    def create(
        cls,
        kind: str,
        baseline: Document,
        candidate: Document,
        *,
        environment: str,
        goal: str,
        source_root: str | None = None,
        dependencies: Mapping[str, str] | None = None,
        parents: Sequence[str] = (),
        capabilities: Sequence[str] = (),
        checks: Sequence[str] = (),
    ) -> Self:
        if not isinstance(baseline, Mapping) or not isinstance(candidate, Mapping):
            raise TypeError("supply complete baseline and candidate snapshots")
        return cls(
            kind,
            FrozenMap(baseline),
            FrozenMap(candidate),
            environment,
            goal,
            digest(baseline) if source_root is None else source_root,
            FrozenMap(dependencies),
            labels(parents),
            labels(capabilities),
            labels(checks),
        )

    @property
    def baseline_root(self) -> str:
        return digest(self.baseline)

    @property
    def candidate_root(self) -> str:
        return digest(self.candidate)

    def to_dict(self) -> dict[str, Any]:
        body = dict(
            schema=1,
            kind=self.kind,
            source_root=self.source_root,
            environment=self.environment,
            goal=self.goal,
            dependencies=self.dependencies.to_dict(),
            parents=list(self.parents),
            capabilities=list(self.capabilities),
            checks=list(self.checks),
            baseline=self.baseline.to_dict(),
            candidate=self.candidate.to_dict(),
            baseline_root=self.baseline_root,
            candidate_root=self.candidate_root,
            apply="Verify the source and replace the baseline snapshot in an isolated copy.",
            undo="Verify the candidate snapshot and restore the original baseline.",
        )
        return {**body, "root": digest(body)}

    @property
    def root(self) -> str:
        return self.to_dict()["root"]

    @classmethod
    def from_dict(cls, document: Document) -> Self:
        body = dict(document)
        if body.pop("root", None) != digest(body):
            raise ValueError("invalid artifact digest")
        try:
            artifact = cls(**{k: body[k] for k in cls.__slots__})
        except KeyError as exc:
            raise ValueError("incomplete artifact") from exc
        if artifact.root != document["root"]:
            raise ValueError("inconsistent artifact version, manifest or instructions")
        return artifact

    def apply(
        self,
        current: Document,
        *,
        environment: str,
        goal: str,
        source_root: str | None = None,
        dependencies: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        self._check(current, self.baseline_root, environment, goal, source_root, dependencies)
        return self.candidate.to_dict()

    def undo(
        self,
        current: Document,
        *,
        environment: str,
        goal: str,
        source_root: str | None = None,
        dependencies: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        self._check(current, self.candidate_root, environment, goal, source_root, dependencies)
        return self.baseline.to_dict()

    def _check(
        self,
        current: Document,
        expected: str,
        environment: str,
        goal: str,
        source_root: str | None,
        dependencies: Mapping[str, str] | None,
    ) -> None:
        if (
            self.source_root != (self.baseline_root if source_root is None else source_root)
            or self.environment != environment
            or self.goal != goal
            or self.dependencies != FrozenMap(dependencies)
            or digest(current) != expected
        ):
            raise ValueError("stale source, goal, dependencies or environment")
