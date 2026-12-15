"""Register a batch scheduler backed by local duration and memory traces.

Run `PYTHONPATH=. librsi observe --factory examples.observatory_batch:register`
from a checkout, then select Batch processing. This example uses a deterministic
replay of synthetic traces. Durations describe simulated jobs, not wall time.
"""

from __future__ import annotations

from collections.abc import Mapping
from statistics import fmean
from typing import Any

from librsi import Constraint, Guardrail, LearningCase, Metric, TargetRef, TargetSnapshot
from librsi.intake import IntakeContext, IntakeMetric
from librsi.observatory.goals import GoalTarget


def _trace(name: str, *jobs: tuple[int, int]) -> LearningCase:
    return LearningCase(name, {"source": name, "jobs": jobs})


# Each job is a pair of duration in ms and resident memory in MiB.
_DEVELOPMENT = (
    _trace("catalog", (4, 8), (4, 2), (4, 2), (4, 2)),
    _trace("orders", (8, 8), (2, 3), (5, 4)),
    _trace("fulfilment", (3, 3), (4, 3), (2, 8)),
)
_QUALIFICATION = (
    _trace("billing", (6, 8), (1, 1), (2, 1), (4, 1)),
    _trace("inventory", (5, 2), (6, 2), (7, 4), (8, 8)),
    _trace("delivery", (7, 8), (9, 4), (2, 4)),
)


def _observe() -> IntakeContext:
    snapshot = TargetSnapshot(
        target=TargetRef(target_id="batch", kind="procedure"),
        state={"mode": "serial"},
        revision="trace-replay-1",
    )
    constraint = Constraint(
        statement="Keep mean peak memory at or below the paired baseline.", target=snapshot.target
    )
    memory = Guardrail.create(
        guardrail_id="peak",
        metric=Metric(
            metric_id="memory_requirements", role="guardrail", unit="MiB", direction="decrease"
        ),
        constraint=constraint,
        semantics="no-regression",
    )
    # Read the serial baseline from the traces. The scorer must reproduce it.
    serial = fmean(sum(job[0] for job in c.payload["jobs"]) for c in _DEVELOPMENT)
    peak = fmean(max(job[1] for job in c.payload["jobs"]) for c in _DEVELOPMENT)
    return IntakeContext(
        snapshot=snapshot,
        metrics=(
            IntakeMetric(
                Metric(metric_id="time", unit="ms", direction="decrease"),
                serial,
                1,
                "Batch duration in replay",
            ),
        ),
        constraints=(constraint,),
        guardrails=(memory,),
        guardrail_measurements={"memory_requirements": peak},
        alternatives={
            "Launch every job together": {"mode": "parallel"},
            "Pack jobs into bounded waves": {"mode": "waves"},
        },
    )


def _measure(config: Mapping[str, Any], case: LearningCase) -> Mapping[str, float]:
    jobs = case.payload["jobs"]
    limit = {
        "serial": 0,
        "waves": max(job[1] for job in jobs),
        "parallel": sum(job[1] for job in jobs),
    }[config["mode"]]
    elapsed = peak = duration = resident = 0
    for ms, size in jobs:
        if resident + size > limit:
            elapsed += duration
            duration = resident = 0
        resident += size
        duration = max(duration, ms)
        peak = max(peak, resident)
    return {"time": elapsed + duration, "memory_requirements": peak}


def register() -> GoalTarget:
    return GoalTarget(
        id="batch",
        title="Batch processing",
        summary="Compare schedules by replaying synthetic traces of job durations and memory use.",
        example="Investigate whether this application's batch processing can be made faster without increasing its memory requirements.",
        observe=_observe,
        measure=_measure,
        scorer_id="batch-waves-v1",
        max_units=15,
        development=_DEVELOPMENT,
        qualification=_QUALIFICATION,
        group_key="source",
    )
