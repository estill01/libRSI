"""Explicit sample fixture. All outcomes are invented examples for learning the UI."""

from __future__ import annotations

import time
from dataclasses import replace
from pathlib import Path

from ..identity import digest
from .contracts import Evidence, Package, Workload
from .registry import Registry

# title, family, method, baseline, metric, mean, count, cost change, latency, replications, description, scope
_SAMPLES = (
    (
        "Adaptive reranking",
        "retrieval",
        "rerank",
        "nearest",
        "recall",
        0.124,
        8420,
        -0.0004,
        -18,
        (0.117, 0.109),
        "Rerank close matches only when the top results have similar scores. Keep the original order for clear winners.",
        "Measured on short English queries. Long documents and multilingual queries remain untested.",
    ),
    (
        "Confidence routing",
        "language-models",
        "cascade",
        "single",
        "accuracy",
        0.086,
        5210,
        -0.0012,
        -36,
        (0.092,),
        "Route ambiguous requests to a larger model after a low-confidence first pass.",
        "Thresholds depend on local calibration and traffic mix.",
    ),
    (
        "Sparse warm starts",
        "optimization",
        "warm-start",
        "cold-start",
        "residual",
        0.168,
        3216,
        -0.0008,
        -42,
        (0.148, 0.154),
        "Reuse a feasible solution from a nearby instance to initialize a constrained solver.",
        "Applies to bounded sparse systems with stable constraints.",
    ),
    (
        "Diverse candidate pool",
        "search",
        "diversify",
        "greedy",
        "success",
        0.061,
        1450,
        0,
        0,
        (),
        "Reserve part of the search budget for candidates with different operator histories.",
        "No independent replication yet. The effect may include zero.",
    ),
    (
        "Priority triage",
        "support",
        "triage",
        "queue",
        "resolution",
        0.105,
        6240,
        0,
        -4,
        (0.082, -0.024),
        "Route requests by uncertainty and defer ambiguous cases for a second look.",
        "One team saw lower resolution. Compare against your own escalation policy.",
    ),
    (
        "Adaptive batch sizing",
        "operations",
        "dynamic-batch",
        "fixed-batch",
        "throughput",
        0.147,
        3810,
        -0.002,
        3,
        (0.128,),
        "Increase the batch size when the queue is deep and shrink it as demand falls.",
        "A small increase in tail latency may be unacceptable on interactive workloads.",
    ),
    (
        "Query decomposition",
        "retrieval",
        "split",
        "nearest",
        "recall",
        0.074,
        4170,
        0.0002,
        12,
        (0.056,),
        "Break composite requests into smaller retrieval tasks and merge the ranked lists.",
        "Extra retrieval calls add cost and response time.",
    ),
    (
        "Learning rate restart",
        "training",
        "restart",
        "fixed",
        "accuracy",
        0.052,
        992,
        0,
        0,
        (),
        "Reset the step size after slow progress across successive validation windows.",
        "Uncertain benefit on short schedules.",
    ),
    (
        "Budgeted lookahead",
        "search",
        "lookahead",
        "greedy",
        "success",
        0.094,
        4960,
        -0.0006,
        -7,
        (0.084,),
        "Estimate the value of another branch before allocating the remaining search budget.",
        "The branching factor was bounded at eight.",
    ),
    (
        "Feature pruning",
        "training",
        "prune",
        "full",
        "accuracy",
        -0.021,
        2050,
        -0.0009,
        -8,
        (-0.018,),
        "Drop weakly predictive features to reduce inference work.",
        "The reduction in cost was accompanied by a loss in accuracy.",
    ),
)


def create_demo(path: str | Path) -> Registry:
    """Seed a distinct public-read sample registry and disable all seeding keys."""
    now = int(time.time())
    moment = now - 86400
    db = Registry.create(
        path, name="Research commons", public_read=True, sample=True, clock=lambda: moment
    )
    authors = ("atlas-lab", "northstar", "delta-lab", "orbit", "cobalt")
    roles = {
        key: db.connect(db.grant(key, organization=key, role="contributor")) for key in authors
    }
    curator = db.connect(db.grant("editors", organization="editors", role="curator"))
    try:
        for i, row in reversed(list(enumerate(_SAMPLES))):
            (
                title,
                family,
                method,
                baseline,
                metric,
                gain,
                count,
                cost,
                latency,
                repeats,
                description,
                note,
            ) = row
            moment = now - 600 - i * 5700
            member = authors[i % len(authors)]
            name = title.lower().replace(" ", "-")
            source = roles[member]
            target = Workload(
                family=family,
                metric=metric,
                unit="fraction",
                direction="minimize" if metric == "residual" else "maximize",
                baseline=baseline,
                minimum=0,
                maximum=1,
                definition=digest(["sample", metric]),
                features={
                    "workload": "batch" if family in ("optimization", "training") else "interactive"
                },
                dependencies={f"{metric}-evaluator": "2.1"},
            )
            record = Evidence(
                cohort=digest([name, "published"]),
                basis="simulated",
                measured_at=moment,
                groups=count,
                gain=gain,
                extra_cost=cost,
                latency_ms=latency,
                failures=0,
                breaches=0,
                cost=count * 0.01,
            )
            versions = 2 if i in (0, 3, 6) else 1
            for version in range(1, versions + 1):
                item = Package(
                    name=name,
                    title=title,
                    summary=description,
                    limitations=note,
                    method=method,
                    stage="generation",
                    terms="CC-BY-4.0",
                    version=version,
                    destination=db.info.destination,
                    workload=target,
                    expires_at=now + 365 * 86400,
                    evidence=record
                    if version == versions
                    else replace(
                        record, gain=round(gain * 0.72, 3), cohort=digest([name, version])
                    ),
                )
                root = source.submit(item, disclose=True).root
                curator.review(root, approve=True, reason="Illustrative data only")
            for k, value in enumerate(repeats, 1):
                peer = authors[(i + k) % len(authors)]
                groups = count // (k + 1)
                result = replace(
                    record,
                    cohort=digest([name, peer]),
                    groups=groups,
                    cost=groups * 0.01,
                    gain=value,
                    latency_ms=latency + (2 if latency else 0),
                )
                roles[peer].replicate(root, result, disclose=True)
    finally:
        moment = now
        for key in (*authors, "editors"):
            db.revoke(key)
    return Registry(path)
