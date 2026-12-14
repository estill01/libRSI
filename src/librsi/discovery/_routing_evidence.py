"""Reconstruct complete eligible-population outcomes from independent decision receipts."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from math import ceil, fsum
from typing import Any

from ..identity import FrozenMap, digest
from ..sessions.host import total
from ..sessions.metrics import Goal, assess
from ._routing_policy import _METERS, Router, _invoice
from ._routing_runtime import Decision, Request
from .records import labels, number


@dataclass(frozen=True, slots=True)
class Outcome:
    decision: Decision
    correct: bool | None

    def __post_init__(self) -> None:
        if self.correct is not None and type(self.correct) is not bool:
            raise ValueError("expected a binary observation or missing feedback")
        if not self.decision.served and self.correct:
            raise ValueError("unserved cases cannot receive success credit")


@dataclass(frozen=True, slots=True)
class Arm:
    policy: Router
    outcomes: Sequence[Outcome]

    def __post_init__(self) -> None:
        object.__setattr__(self, "outcomes", tuple(self.outcomes))
        labels(tuple(x.decision.case for x in self.outcomes))


@dataclass(frozen=True, slots=True)
class Qualification:
    """Evidence for one predeclared comparison. No serving authority."""

    policy: Router
    incumbent: Router
    goal: Goal
    cases: tuple[str, ...]
    clusters: tuple[str, ...]
    training: tuple[str, ...]
    controls: FrozenMap
    comparisons: FrozenMap
    summaries: FrozenMap
    alpha: float
    census: bool
    # Keep the digest issued by qualify through dataclasses.replace. This is
    # a consistency check within the trusted host, not a signature.
    _measurement_root: str | None = field(default=None, repr=False, kw_only=True)

    def __post_init__(self) -> None:
        if self._measurement_root is not None and (
            self._measurement_root != self.root
            or self.controls.get("incumbent") != self.incumbent.root
        ):
            raise ValueError("inconsistent qualification: measured policy or evidence changed")

    @property
    def qualified(self) -> bool:
        return all(self.comparisons[k]["target_met"] for k in ("incumbent", "static", "simple"))

    def to_dict(self) -> dict[str, Any]:
        return FrozenMap(
            dict(
                schema=1,
                policy=self.policy.root,
                goal=self.goal.root,
                cases=self.cases,
                clusters=self.clusters,
                controls=self.controls,
                training=self.training,
                comparisons=self.comparisons,
                summaries=self.summaries,
                alpha=self.alpha,
                census=self.census,
                qualified=self.qualified,
            )
        ).to_dict()

    @property
    def root(self) -> str:
        return digest(self.to_dict())


def _identities(eligible: Sequence[Request]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    if not eligible:
        raise ValueError("supply a nonempty eligible cohort")
    return labels(tuple(r.case for r in eligible)), tuple(
        sorted({r.cluster or r.case for r in eligible})
    )


def _check(request: Request, policy: Router, decision: Decision) -> None:
    if decision.request != request.root or decision.policy != policy.root:
        raise ValueError("request or policy changed")
    if decision.usage.keys() != _METERS | {"seconds"}:
        raise ValueError("incomplete or unknown invoice meters")
    _invoice({k: decision.usage[k] for k in _METERS})
    number(decision.usage["seconds"], positive=True)
    if decision.output is not None and decision.status not in ("answer", "clarification"):
        raise ValueError("unexpected output on an unserved request")
    if decision.requested is None:
        if decision.status not in ("limit", "cancelled") or decision.attempts:
            raise ValueError("expected a pre-dispatch refusal")
        return
    requested, confidence, unsupported = policy.select(request.features)
    if (decision.requested, decision.confidence, decision.unsupported) != (
        requested,
        confidence if decision.route == requested else None,
        unsupported,
    ):
        raise ValueError("decision disagrees with frozen feature selection")
    invoices = [policy.dispatch]
    expected: tuple[str, int] | None = (requested, 0)
    for attempt in decision.attempts:
        if expected != (attempt["route"], attempt["retry"]):
            raise ValueError("out-of-order route or retry")
        expert = policy.expert(attempt["route"])
        if attempt["expert"] != expert.root:
            raise ValueError("stale provider")
        status = attempt["status"]
        expected = None
        if status == "error" and attempt["retry"] < expert.retries:
            expected = (expert.name, attempt["retry"] + 1)
        elif (
            status in ("stale", "unavailable", "malformed", "error")
            and expert.name != policy.fallback
        ):
            expected = (policy.fallback, 0)
        if attempt["charged"]:
            checks = len(attempt["verified"]) + int(status == "failed-check")
            invoices.extend((expert.invoice, {"compute_units": checks}))
    if decision.attempts:
        if expected or decision.attempts[-1]["status"] != decision.status:
            raise ValueError("incomplete route sequence")
    elif decision.status not in ("limit", "cancelled"):
        raise ValueError("missing route receipt")
    if any(
        number(decision.usage[key], positive=True) < cost for key, cost in total(*invoices).items()
    ):
        raise ValueError("incomplete route or verification invoice")
    if decision.served:
        if (
            not decision.attempts
            or decision.output is None
            or decision.route not in (decision.requested, policy.fallback)
        ):
            raise ValueError("unbound response")
        last = decision.attempts[-1]
        expert = policy.expert(last["route"])
        if (
            last["route"] != decision.route
            or last["status"] != "answer"
            or not last["charged"]
            or last["expert"] != expert.root
            or expert.kind in ("clarification", "abstain")
            or not (set(policy.mandatory) | set(expert.checks)) <= set(last["verified"])
        ):
            raise ValueError("incomplete execution or verification receipt")


def _observations(
    eligible: Sequence[Request], arm: Arm
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    cases, clusters = _identities(eligible)
    training = set(arm.policy.training.get("cases", ())) | set(
        arm.policy.training.get("clusters", ())
    )
    if training.intersection((*cases, *clusters)):
        raise ValueError("hold out entire development groups")
    indexed = {o.decision.case: o for o in arm.outcomes}
    if indexed.keys() != set(cases):
        raise ValueError("measure every eligible request exactly once")
    rows = []
    traces = []
    usage: dict[str, list[dict[str, Any]]] = defaultdict(list)
    errors = []
    confidence_groups: dict[float, list[int]] = defaultdict(list)
    attempts: dict[str, Counter[str]] = defaultdict(Counter)
    for request in eligible:
        outcome = indexed[request.case]
        d = outcome.decision
        _check(request, arm.policy, d)
        traces.append([d.root, outcome.correct])
        for attempt in d.attempts:
            attempts[attempt["route"]][attempt["status"]] += 1
        row = dict(
            _id=request.case,
            _group=request.group,
            _cluster=request.cluster or request.case,
            accuracy=int(outcome.correct is True),
            coverage=int(d.served),
            latency=d.usage["seconds"],
            missing=int(d.served and outcome.correct is None),
            abstentions=int(d.status == "abstained"),
            escalations=int(
                d.status == "escalated"
                or any(
                    t["charged"] and arm.policy.expert(t["route"]).kind == "human"
                    for t in d.attempts
                )
            ),
            clarifications=int(d.status == "clarification"),
            fallbacks=int(d.fallback),
            failures=int(d.status not in ("answer", "abstained", "clarification", "escalated")),
            unsupported=int(d.unsupported),
            **d.usage,
        )
        if d.confidence is not None and not row["missing"]:
            errors.append((row["accuracy"] - d.confidence) ** 2)
            confidence_groups[d.confidence].append(row["accuracy"])
        rows.append(row)
        usage[d.route or "<none>"].append(row)

    def summary(part: list[dict[str, Any]]) -> dict[str, Any]:
        count = len(part)
        missing = sum(r["missing"] for r in part)
        measured = count - missing
        return dict(
            count=count,
            missing=missing,
            coverage=sum(r["coverage"] for r in part) / count,
            accuracy=sum(r["accuracy"] for r in part) / measured if measured else None,
            p95=sorted(r["latency"] for r in part)[ceil(0.95 * count) - 1],
            costs={
                k: fsum(r[k] for r in part)
                for k in (
                    "seconds",
                    "human_seconds",
                    "compute_units",
                    "cost_usd",
                    "model_calls",
                    "tokens",
                    "evaluations",
                )
            },
            **{
                k: sum(r[k] for r in part)
                for k in (
                    "abstentions",
                    "escalations",
                    "clarifications",
                    "failures",
                    "fallbacks",
                    "unsupported",
                )
            },
        )

    groups = Counter(r["_group"] for r in rows)
    reliability = [
        dict(confidence=k, count=len(v), accuracy=sum(v) / len(v))
        for k, v in sorted(confidence_groups.items())
    ]
    return rows, dict(
        **summary(rows),
        traces=digest(traces),
        groups=dict(groups),
        routes={k: summary(v) for k, v in usage.items()},
        attempts={k: dict(v) for k, v in attempts.items()},
        reliability=reliability,
        calibration=dict(n=len(errors), brier=fsum(errors) / len(errors) if errors else None),
    )


def qualify(
    goal: Goal,
    eligible: Sequence[Request],
    *,
    candidate: Arm,
    incumbent: Arm,
    static: Arm,
    simple: Arm,
    alpha: float,
    census: bool = False,
) -> Qualification:
    """Compare all eligible decisions to three prospectively frozen controls.

    Pass the fresh alpha allocation for this look. A dotted metric key aliases
    the same measurement. Set the criterion's scope and subgroup to filter it.
    """
    if not 0 < number(alpha) <= goal.alpha or type(census) is not bool:
        raise ValueError("invalid look allocation or census flag")
    if not set(incumbent.policy.mandatory) <= set(candidate.policy.mandatory):
        raise ValueError("a candidate cannot remove a mandatory incumbent check")
    if static.policy.rules or len(simple.policy.rules) > 1:
        raise ValueError("supply a fixed control and a simple routing control")
    best = candidate.policy.training.get("static")
    if best is not None and (
        static.policy.default != best or static.policy.expert(best) != candidate.policy.expert(best)
    ):
        raise ValueError("use the best fixed expert identified on development")
    cases, clusters = _identities(eligible)
    controls = {"incumbent": incumbent, "static": static, "simple": simple}
    summaries = {}
    evidence = {}
    for name, arm in {"candidate": candidate, **controls}.items():
        rows, summary = _observations(eligible, arm)
        if summary["missing"]:
            raise ValueError("missing feedback prevents qualification")
        for metric in goal.metrics:
            base = metric.key.split(".", 1)[0]
            if base not in rows[0]:
                raise ValueError("unknown route measurement")
            for row in rows:
                row[metric.key] = row[base]
        evidence[name] = rows
        summaries[name] = summary
    comparisons = {
        k: assess(goal, evidence[k], evidence["candidate"], alpha=alpha / 3, census=census)
        for k in controls
    }
    result = Qualification(
        candidate.policy,
        incumbent.policy,
        goal,
        cases,
        clusters,
        tuple(
            sorted(
                {
                    name
                    for arm in (candidate, *controls.values())
                    for kind in ("cases", "clusters")
                    for name in arm.policy.training.get(kind, ())
                }
            )
        ),
        FrozenMap({k: v.policy.root for k, v in controls.items()}),
        FrozenMap(comparisons),
        FrozenMap(summaries),
        alpha,
        census,
    )
    return replace(result, _measurement_root=result.root)
