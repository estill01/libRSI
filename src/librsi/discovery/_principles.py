"""Conditional hypotheses and typed templates over canonical discovery observations."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, fields, replace
from statistics import fmean, stdev

from ..identity import FrozenMap, canonical_json, digest, thaw
from ..records import Observation, deserialize_record, serialize_record
from ..representations.procedure import Environment, Procedure
from ._journal import Data, Row
from .lineage import research_key
from .records import Discovery, label, labels, number, subset


@dataclass(frozen=True)
class Finding:
    """Wrap a native observation without changing its historical record identity."""

    discovery: Discovery
    status: str
    lineage: tuple[str, ...] = ()
    expires_at: float | None = None

    def __post_init__(self) -> None:
        row = self.discovery
        if row.failure in ("timeout", "TimeoutError", "invalid_execution"):
            object.__setattr__(self, "status", "invalid")
        if self.status not in ("observed", "failed", "invalid", "unresolved"):
            raise ValueError("invalid finding status")
        if self.status == "observed" and (row.gain is None or row.failure is not None):
            raise ValueError("a measured relationship requires a valid outcome")
        if self.status in ("invalid", "unresolved") and row.gain is not None:
            raise ValueError("invalid and unresolved observations have no effect estimate")
        object.__setattr__(self, "lineage", labels(self.lineage))
        if self.expires_at is not None:
            number(self.expires_at, positive=True)

    @property
    def root(self) -> str:
        return self.discovery.root

    @property
    def parents(self) -> frozenset[str]:
        """Declared input identities, including native replication ancestry."""
        row = self.discovery
        links = {*self.lineage, *(ref.root for ref in row.evidence)}
        if row.parent is not None:
            links.add(row.parent.root)
        return frozenset(links)

    @property
    def ids(self) -> frozenset[str]:
        return self.parents | {self.root, self.discovery.run_id}

    def to_dict(self) -> Row:
        return dict(
            record=serialize_record(self.discovery.record),
            status=self.status,
            lineage=list(self.lineage),
            expires_at=self.expires_at,
        )

    @classmethod
    def from_dict(cls, data: Data) -> Finding:
        body = dict(data)
        record = deserialize_record(body.pop("record"))
        if not isinstance(record, Observation):
            raise ValueError("expected a native discovery observation")
        return cls(Discovery.from_record(record), **body)


@dataclass(frozen=True)
class Principle:
    """Descriptive evidence only. Recipient eligibility requires a separate direct test."""

    operations: tuple[str, ...]
    parameters: FrozenMap
    conditions: FrozenMap
    exceptions: FrozenMap
    families: tuple[str, ...]
    support: int
    sources: tuple[str, ...]
    source_ids: tuple[str, ...]
    dependencies: FrozenMap
    invalid: tuple[str, ...]
    negatives: tuple[str, ...]
    gain: float
    uncertainty: float
    cost: float
    falsifiers: tuple[str, ...] = ("nonpositive matched downstream gain", "constraint regression")

    @property
    def root(self) -> str:
        return digest(
            ["discovery.principle.v1", {f.name: getattr(self, f.name) for f in fields(self)}]
        )

    def applies(self, family: str, features: Data, dependencies: Mapping[str, str]) -> bool:
        return (
            label(family) not in self.exceptions
            and subset(self.conditions, features)
            and subset(self.dependencies, dependencies)
        )


def _components(rows: Iterable[Finding], *, include_family: bool) -> dict[str, str]:
    """Link declarations across operations before selecting observations.

    A chain through another procedure still relates its endpoints. Inferring
    a principle also requires distinct task families. Keep those labels in
    their own namespace so they never alias an observation identifier.
    """
    parent: dict[str, str] = {}
    seen: dict[tuple[str, str], str] = {}

    def leader(root: str) -> str:
        while root != parent[root]:
            parent[root] = parent[parent[root]]
            root = parent[root]
        return root

    for row in rows:
        key = row.root
        parent.setdefault(key, key)
        marks = [("id", research_key(k)) for k in row.ids]
        if include_family:
            marks.append(("family", row.discovery.family))
        for mark in marks:
            previous = seen.setdefault(mark, key)
            parent[leader(previous)] = leader(key)
    return {root: leader(root) for root in parent}


def infer(rows: Sequence[Finding]) -> tuple[Principle, ...]:
    families = _components(rows, include_family=True)
    groups: dict[str, list[Finding]] = defaultdict(list)
    for finding in rows:
        entry = finding.discovery
        steps = entry.procedure.get("operations")
        params = entry.procedure.get("parameters")
        if not steps or not isinstance(params, Mapping):
            continue  # Historical opaque procedures remain usable in DiscoveryLibrary.
        key = digest(
            [
                steps,
                {k: type(v).__name__ for k, v in params.items()},
                entry.requirements,
                entry.dependencies,
            ]
        )
        groups[key].append(finding)
    result = []
    for group in groups.values():
        positives = []
        gains = []
        widths = []
        negatives = []
        invalid: list[str] = []
        clusters: dict[str, list[Finding]] = defaultdict(list)
        for row in group:
            clusters[families[row.root]].append(row)
        for cluster in clusters.values():
            successes = [
                r.discovery for r in cluster if r.status == "observed" and r.discovery.promising
            ]
            contrary = [
                r.discovery
                for r in cluster
                if r.status == "failed"
                or r.status == "observed"
                and r.discovery.gain is not None
                and r.discovery.gain <= 0
            ]
            invalid.extend(r.root for r in cluster if r.status in ("invalid", "unresolved"))
            negatives.extend(contrary)
            if successes and not contrary:
                positives.extend(successes)
                gains.append(fmean(r.gain for r in successes if r.gain is not None))
                widths.append(fmean(r.uncertainty or 0 for r in successes))
        if len(gains) < 2:
            continue
        first = positives[0]
        common = {
            k: v
            for k, v in first.features.items()
            if all(subset({k: v}, r.features) for r in positives)
        }
        parameters = {
            name: sorted({r.procedure["parameters"][name] for r in positives}, key=canonical_json)
            for name in first.procedure["parameters"]
        }
        # A contradiction with the same observed features cannot be explained
        # away by fitting an arbitrary threshold. Name the excluded recipient.
        result.append(
            Principle(
                operations=first.procedure["operations"],
                parameters=FrozenMap(parameters),
                conditions=FrozenMap(common),
                exceptions=FrozenMap({r.family: r.features for r in negatives}),
                families=tuple(sorted({r.discovery.family for r in group})),
                support=len(gains),
                sources=tuple(sorted(r.root for r in group)),
                source_ids=tuple(sorted({key for r in group for key in r.ids})),
                dependencies=first.dependencies,
                invalid=tuple(sorted(invalid)),
                negatives=tuple(sorted(r.root for r in negatives)),
                gain=fmean(gains),
                uncertainty=stdev(gains) / math.sqrt(len(gains)) + fmean(widths),
                cost=fmean(r.cost or 0 for r in positives),
            )
        )
    return tuple(result)


@dataclass(frozen=True)
class Template:
    """Registered host implementation with explicit adapters at each interface."""

    principle: Principle
    implementation: str
    inputs: Mapping[str, str]
    outputs: Mapping[str, str]
    capabilities: tuple[str, ...]
    minimum_tests: tuple[str, ...]

    def __post_init__(self) -> None:
        label(self.implementation)
        if not self.minimum_tests or self.implementation in ("pipeline", "expression"):
            raise ValueError("templates require an explicit host binding and minimum tests")
        for key in ("minimum_tests", "capabilities"):
            object.__setattr__(self, key, labels(getattr(self, key)))
        for key in ("inputs", "outputs"):
            object.__setattr__(self, key, FrozenMap(getattr(self, key)))

    @property
    def root(self) -> str:
        return digest(
            [
                "discovery.template.v1",
                self.principle.root,
                self.implementation,
                self.inputs,
                self.outputs,
                self.capabilities,
                self.minimum_tests,
            ]
        )

    def _core(self, parameters: Data) -> Procedure:
        options = self.principle.parameters
        if parameters.keys() != options.keys() or any(
            canonical_json(v) not in {canonical_json(x) for x in options[k]}
            for k, v in parameters.items()
        ):
            raise ValueError("binding outside inferred parameter support")
        return Procedure(
            name="intervention",
            kind="intervention",
            implementation=self.implementation,
            inputs=self.inputs,
            outputs=self.outputs,
            config=parameters,
            capabilities=self.capabilities,
            dependencies=self.principle.dependencies,
            transformations=(),
        )

    def verify(self, candidate: Procedure, family: str) -> None:
        """Validate the serialized intervention before exposing any recipient evidence."""
        binding = candidate.config.get("discovery", {})
        installed = [step for step in candidate.stages if step.name == "intervention"]
        if (
            not isinstance(binding, Mapping)
            or binding.get("template") != self.root
            or binding.get("family") != family
            or binding.get("target") != candidate.parent
            or binding.get("stages") != tuple(step.root for step in candidate.stages)
            or binding.get("tests") != self.minimum_tests
            or candidate.capabilities != self.capabilities
            or candidate.transformations
            or len(candidate.stages) > 3
            or installed != [self._core(binding["parameters"])]
        ):
            raise ValueError("candidate does not match the bound recipient template")

    def instantiate(
        self,
        target: Procedure,
        *,
        family: str,
        features: Data,
        environment: Environment,
        parameters: Data,
        before: Procedure | None = None,
        after: Procedure | None = None,
    ) -> Procedure:
        if not self.principle.applies(family, features, environment.dependencies):
            raise PermissionError("outside template assumptions or missing dependencies")
        core = self._core(parameters)
        stages = tuple(p for p in (before, core, after) if p is not None)
        capabilities = tuple(sorted({cap for stage in stages for cap in stage.capabilities}))
        if not set(capabilities) <= set(target.capabilities) or not set(capabilities) <= set(
            self.capabilities
        ):
            raise PermissionError("an adapter cannot expand capabilities")
        data = dict(
            template=self.root,
            target=target.root,
            family=label(family),
            parameters=parameters,
            stages=[p.root for p in stages],
            tests=self.minimum_tests,
        )
        if "discovery" in target.config:
            raise ValueError("target already binds a discovery")
        candidate = target.substitute(
            replace(
                target,
                implementation="pipeline",
                stages=stages,
                capabilities=capabilities,
                parameters={},
                transformations=(),
                config={**target.config, "discovery": thaw(FrozenMap(data))},
            )
        )
        # Native Procedure validates the entire host environment before any execution.
        candidate._authorize(environment)
        return candidate
