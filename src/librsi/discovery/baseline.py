"""A local development-only preflight for a host's authorized preparation stage."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from ..experimental.statistics import paired_effect
from ..identity import FrozenMap, digest
from ..sessions.host import Host, Rows
from ..sessions.metrics import Goal


@dataclass(frozen=True)
class RegressionSuite:
    """Operator-owned probes. The host must quote all repetitions before invoking run."""

    goal: Goal
    tests: Mapping[str, Callable[[], bool]]
    reference: Callable[[], bool]
    environment: Callable[[], Mapping[str, str]]
    dependencies: Mapping[str, str]
    protected: Sequence[str] = ()
    repetitions: int = 3
    tolerance: Mapping[str, float] = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        from ..sessions.host import amounts

        if type(self.repetitions) is not int or not 2 <= self.repetitions <= 100:
            raise ValueError("use between two and one hundred independent baseline repetitions")
        object.__setattr__(self, "dependencies", FrozenMap(self.dependencies))
        object.__setattr__(self, "tests", MappingProxyType(dict(self.tests)))
        object.__setattr__(self, "protected", tuple(self.protected))
        object.__setattr__(self, "tolerance", amounts(self.tolerance))

    def run(self, host: Host, observe: Callable[[], Rows]) -> dict[str, Any]:
        """Assess repeatability on the same development panel, without accessing gate labels."""
        gaps = []
        groups = host.cohorts
        groups.reserve()
        if host.exploratory or not all((groups.confirmations, groups.verifications, groups.audits)):
            gaps.append("missing independent qualification panels")
        protected = {c.metric.key for c in self.goal.criteria if c.role == "constraint"}
        for key in sorted(set(self.protected) - protected):
            gaps.append(f"missing protection for {key}")
        if any(m not in host.metrics.values() for m in self.goal.metrics):
            gaps.append("unregistered direct outcome")
        samples: dict[str, list[float]] = {m.key: [] for m in self.goal.metrics}
        results: dict[str, list[bool]] = {name: [] for name in self.tests}
        for _ in range(self.repetitions):
            try:
                if self.environment() != self.dependencies:
                    gaps.append("unstable dependency")
                    break
                if self.reference() is not True:
                    gaps.append("invalid independent reference")
                    break
                for key, check in self.tests.items():
                    results[key].append(check() is True)
                rows = groups.development.rows(observe())
                current = {m.key: m.measure(rows)["value"] for m in self.goal.metrics}
                if self.environment() != self.dependencies:
                    gaps.append("unstable dependency")
                    break
                for key, v in current.items():
                    samples[key].append(v)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError):
                gaps.append("baseline, regression or reference could not be reproduced")
                break
        for key, checks in results.items():
            if checks and not all(checks):
                state = "flaky" if any(checks) else "failed"
                gaps.append(f"{state} regression test {key}")
        metrics = {}
        for key, values in samples.items():
            if len(values) < 2:
                continue
            estimate = paired_effect(values, comparisons=len(samples), alpha=self.goal.alpha)
            width = max(values) - min(values)
            metrics[key] = dict(
                mean=estimate.mean,
                lower=estimate.lower,
                upper=estimate.upper,
                alpha=estimate.alpha,
                n=estimate.n,
                method=estimate.method,
                observed_range=width,
            )
            if key in self.tolerance and width > self.tolerance[key]:
                gaps.append(f"unstable {key} beyond the registered range")
        body = dict(
            schema="discovery.baseline.v1",
            host_root=host.root,
            target_root=host.target_root,
            cohort_root=groups.root,
            goal_root=self.goal.root,
            dependencies=dict(self.dependencies),
            repetitions=self.repetitions,
            regressions=results,
            protected=list(self.protected),
            sampling="fixed development cases, independent approximately normal repeated run means",
            metrics=metrics,
            ready=not gaps,
            limitations=list(dict.fromkeys(gaps)),
        )
        return {**body, "root": digest(body)}
