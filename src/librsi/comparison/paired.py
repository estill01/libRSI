"""Comparison on matched observations, with the cluster as the sampling unit."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from functools import lru_cache
from random import Random
from statistics import fmean, stdev

from ..identity import digest
from ..intent import Guardrail, Objective
from .records import (
    CandidateAssessment,
    CandidateTrialBatch,
    PairedDesign,
    RiskPolicy,
    UncertaintyInterval,
)

_Triple = tuple[float, float, float]


@lru_cache(maxsize=128)
def _student_multiplier(df: int, alpha: float, version: int) -> float:
    if version == 2:
        from scipy.special import stdtrit  # type: ignore[import-untyped]

        return -float(stdtrit(df, alpha / 2))
    return _legacy_multiplier(df, alpha)


def _legacy_multiplier(df: int, alpha: float) -> float:
    """Reproduce the exact floating point results in historical v1 records.

    Under t = sqrt(df) tan(theta) the density is proportional to cos(theta)^(df-1).
    Integration by parts adds one positive term for each two degrees of freedom.
    """

    def mass(theta: float) -> float:
        sine, cosine = math.sin(theta), math.cos(theta)
        if df % 2:
            start = 1
            area, term = 2 * theta / math.pi, 2 * sine * cosine / math.pi
        else:
            start = 2
            area, term = sine, sine * cosine**2 / 2
        for k in range(start, df, 2):
            area += term
            term *= cosine**2 * (k + 1) / (k + 2)
        return area

    lower, upper = 0.0, math.pi / 2
    for _ in range(56):
        midpoint = (lower + upper) / 2
        if mass(midpoint) < 1 - alpha:
            lower = midpoint
        else:
            upper = midpoint
    return math.sqrt(df) * math.tan(upper)


def _interval(
    values: Sequence[float],
    design: PairedDesign,
    alpha: float,
    *,
    binary: bool,
    effect: bool,
) -> UncertaintyInterval:
    n = len(values)
    estimate = fmean(values)
    method = "paired-" + design.method
    if design.method == "finite":
        lower = upper = estimate
    elif binary:
        # A unanimous, small binary sample must not imply zero population uncertainty.
        # This remains valid for fractional cluster means and within-cluster dependence.
        method = "paired-binary-hoeffding"
        low, high = (-1.0, 1.0) if effect else (0.0, 1.0)
        radius = (high - low) * math.sqrt(math.log(2 / alpha) / (2 * n))
        lower, upper = max(low, estimate - radius), min(high, estimate + radius)
    elif design.method == "bootstrap":
        rank = math.floor((design.resamples + 1) * alpha / 2)
        if rank < 1:
            raise ValueError("too few bootstrap resamples for the adjusted alpha")
        # Identical index streams resample whole paired clusters across all columns.
        rng = Random(design.seed)
        means = sorted(fmean(rng.choices(values, k=n)) for _ in range(design.resamples))
        lower, upper = min(estimate, means[rank - 1]), max(estimate, means[-rank])
    else:
        radius = (
            _student_multiplier(n - 1, alpha, design.student_version) * stdev(values) / math.sqrt(n)
        )
        lower, upper = estimate - radius, estimate + radius
    return UncertaintyInterval(
        estimate=estimate, lower=lower, upper=upper, sample_count=n, method=method
    )


def _mean(rows: Sequence[_Triple]) -> _Triple:
    return fmean(x[0] for x in rows), fmean(x[1] for x in rows), fmean(x[2] for x in rows)


def _observations(
    batch: CandidateTrialBatch, criterion: Objective | Guardrail, *, binary: bool
) -> tuple[list[_Triple], int]:
    """Match first, then average samples per pair and pairs per independent cluster."""

    metric = criterion.metric
    values: dict[tuple[str, int], float] = {}
    for result in batch.results:
        if result.disposition != "valid":
            continue
        for item in result.measurements:
            if item.metric != metric.metric_id:
                continue
            if binary and item.value not in (0, 1):
                raise ValueError("binary metrics require zero or one")
            values[result.trial.role, result.trial.index] = float(item.value)
    pairs: dict[str, list[_Triple]] = defaultdict(list)
    groups: dict[str, set[str]] = defaultdict(set)
    count = 0
    for result in batch.results:
        trial = result.trial
        if trial.role != "baseline":
            continue
        before = values.get(("baseline", trial.index))
        after = values.get(("candidate", trial.index))
        if before is None or after is None:
            continue
        if metric.direction == "target":
            target = (
                criterion.target_value if isinstance(criterion, Objective) else criterion.threshold
            )
            assert target is not None
            gain = abs(before - target) - abs(after - target)
        else:
            gain = after - before if metric.direction == "increase" else before - after
        pair = trial.data["pair_id"]
        pairs[pair].append((before, after, gain))
        groups[trial.data["cluster_id"]].add(pair)
        count += 1
    clusters = [_mean([_mean(pairs[p]) for p in sorted(groups[k])]) for k in sorted(groups)]
    return clusters, count


def paired_intervals(
    batch: CandidateTrialBatch, criterion: Objective | Guardrail, policy: RiskPolicy
) -> tuple[UncertaintyInterval, UncertaintyInterval, UncertaintyInterval] | None:
    design = policy.paired
    assert design is not None
    binary = criterion.metric.metric_id in design.binary_metrics
    clusters, complete = _observations(batch, criterion, binary=binary)
    planned = batch.experiment.repetitions
    missing_limit = 0.0 if design.method == "finite" else policy.maximum_invalid_fraction
    minimum = max(policy.minimum_valid_trials, 1 if design.method == "finite" else 2)
    if len(clusters) < minimum or (planned - complete) / planned > missing_limit:
        return None
    alpha = design.adjusted_alpha(len(batch.contract.objectives) + len(batch.contract.guardrails))

    def interval(column: int) -> UncertaintyInterval:
        return _interval(
            [r[column] for r in clusters], design, alpha, binary=binary, effect=column == 2
        )

    return interval(0), interval(1), interval(2)


def cohort(batch: CandidateTrialBatch) -> str:
    """Fingerprint assignments, validity masks and observed baseline by sampling unit."""
    inputs = batch.experiment.inputs
    for name in ("workload_id", "scorer_id"):
        if not isinstance(inputs.get(name), str) or not inputs[name].strip():
            raise ValueError("common cohort requires workload_id and scorer_id")
    paired = "pairs" in batch.experiment.validity_requirements
    case_ids = inputs.get("case_ids", ())
    if not paired and (
        not isinstance(case_ids, tuple)
        or len(case_ids) != batch.experiment.repetitions
        or not all(isinstance(k, str) and k.strip() for k in case_ids)
        or len(set(case_ids)) != len(case_ids)
    ):
        raise ValueError("common cohort requires unique case_ids or matched assignments")
    assignments = {}
    for result in batch.results:
        trial = result.trial
        unit = (
            (trial.data["cluster_id"], trial.data["pair_id"], trial.data["sample_id"])
            if paired
            else case_ids[trial.index]
        )
        key = digest([trial.role, unit, trial.seed])
        assignments[key] = (
            result.disposition,
            {m.metric: m.value if trial.role == "baseline" else None for m in result.measurements},
        )
    return digest([inputs["workload_id"], inputs["scorer_id"], assignments])


def validate_parallel(assessments: Sequence[CandidateAssessment]) -> None:
    """Candidates compared in one decision must cover the same matched assignments."""
    risk = assessments[0].risk_policy
    if risk.require_common_cohort and len({cohort(item.batch) for item in assessments}) != 1:
        raise ValueError(
            "common cohort requires the same workload, scorer, assignments and measured baselines"
        )
    design = risk.paired
    if design is None:
        return
    if len(assessments) > design.comparisons:
        raise ValueError("candidate count exceeds predeclared comparisons")

    def assignments(item: CandidateAssessment) -> set[tuple[str, str, str, int | None]]:
        return {
            (t.data["cluster_id"], t.data["pair_id"], t.data["sample_id"], t.seed)
            for r in item.batch.results
            if (t := r.trial).role == "baseline"
        }

    reference = assignments(assessments[0])
    if any(assignments(item) != reference for item in assessments[1:]):
        raise ValueError("paired candidates must share the same assignments and seeds")
