"""Independent arithmetic checks and domain endpoints from billed observations."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from statistics import fmean, median, stdev
from typing import Any

from librsi.identity import digest

from .applications import relevance
from .evidence import Record, View
from .protocol import REGIMES, stream_seed
from .scheduling import LIMIT, check

type Rows = Sequence[View]

# Version 1 priced every last generation as recovery. Existing archives
# retain that meaning. Version 2 counts work following a verified target loss.
MEASUREMENT_VERSION = 2


def match(actual: Any, expected: Any) -> None:
    """Fail closed on replay, tolerating only numerical evaluation noise."""
    if isinstance(expected, float):
        if (
            type(actual) not in (float, int)
            or not math.isfinite(actual)
            or not math.isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-12)
        ):
            raise ValueError("measurement mismatch")
    elif expected != actual or type(actual) is not type(expected):
        raise ValueError("measurement mismatch")


def p95(values: Sequence[float]) -> float | None:
    return sorted(values)[math.ceil(0.95 * len(values)) - 1] if values else None


def verify_observation(domain: str, row: View, jobs: Mapping[str, Any]) -> None:
    """Recompute utility, independently rejecting invalid successes."""
    if row["status"] != "ok" or row["phase"] in ("setup", "selection", "teardown"):
        return
    m = row["details"]
    match(m["stream_seed"], stream_seed(row["phase"], row["seed"]))
    if domain == "retrieval":
        if row["entity"] in m["ranking"] or row["entity"] in m["judgments"] or m["query_ns"] <= 0:
            raise ValueError("invalid self-hit or query time")
        scores = relevance(m["ranking"], m["judgments"])
        score = scores.pop("score")
        for k, value in scores.items():
            match(m[k], value)
    elif domain == "llm":
        if m["provider"] != "local-fit" or min(m["tokens"], m["latency_ns"]) <= 0:
            raise ValueError("fresh evidence requires model inference")
        match(m["calls"], 1 + int(m["escalated"]))
        score = int(not m["tool_failure"] and m["predicted"] == m["expected"])
    elif domain in ("math", "software"):
        samples = m["samples_ns"]
        if len(samples) < 5 or min(samples) <= 0:
            raise ValueError("insufficient timed samples")
        time = median(samples)
        if domain == "math":
            if not 0 <= m["ulp"] <= m["tolerance"] or m["scalar_operations"] != 128:
                raise ValueError("invalid numerical result")
            match(m["operation"], row["entity"].split(":")[0])
            score = 5000 / (5000 + time)
        else:
            match(m["throughput"], 1e9 / time)
            if m["peak_python_bytes"] < 0:
                raise ValueError("invalid peak measurement")
            score = 300 / (300 + time)
    elif domain == "operations":
        job = jobs[row["entity"]]
        makespan = check(job, m["schedule"])
        bound = job["metadata"]["lower_bound"]
        if not 0 < bound <= makespan or not 0 < m["solution_ns"] <= LIMIT:
            raise ValueError("invalid schedule or exceeded wall limit")
        match(m["lower_bound"], bound)
        match(m["objective"], makespan)
        match(m["relative_gap"], makespan / bound - 1)
        score = bound / makespan
    elif domain == "ml":
        probs, target = m["probabilities"], m["actual"]
        if not 0 <= target < len(probs) or min(probs) < 0 or m["inference_ns"] <= 0:
            raise ValueError("invalid probabilities")
        match(sum(probs), 1.0)
        match(m["correct"], probs.index(max(probs)) == target)
        match(m["confidence"], max(probs))
        loss = sum((p - (i == target)) ** 2 for i, p in enumerate(probs)) / 2
        match(m["squared_error"], loss)
        score = max(0, 1 - loss)
    elif domain == "self":
        if m["regime"] not in REGIMES or len(m["generations"]) != 3:
            raise ValueError("incomplete stream")
        for i, g in enumerate(m["generations"]):
            match(g["generation"], i)
            if (
                len(g["attempts"]) != 2
                or type(g["quality"]) is not int
                or g["quality"] not in (0, 1)
                or type(g["passed"]) is not bool
                or type(g["gate_ns"]) is not int
                or type(g["ns"]) is not int
                or not 0 < g["gate_ns"] <= g["ns"]
                or g["proposed"] not in dict(g["attempts"])
            ):
                raise ValueError("invalid search or missing check")
            match(g["retained"], g["proposed"] if g["passed"] else "identity")
            match(g["verified_target"], bool(g["passed"] and g["quality"]))
        if sum(g["ns"] for g in m["generations"]) > row["ns"]:
            raise ValueError("stream work exceeds its invocation invoice")
        score = sum(g["quality"] for g in m["generations"]) / 3
    else:
        raise ValueError("unknown measurement")
    match(row["score"], score)


def verify_training(domain: str, arm: View, training: Sequence[str], strata: View) -> None:
    prep = arm["preparation"]
    match(prep["training_root"], digest(sorted(training)))
    match(arm["attempts"][0]["details"]["training"], digest(training))
    match(prep["training_groups"], len(training))
    if domain == "ml":
        if not prep["fits"]:
            raise ValueError("missing fitted pipeline")
        for key, fit in prep["fits"].items():
            group = key.split("/")[-1]
            expected = sorted(set(training).intersection(strata[group]))
            if not expected or fit["root"] != digest(expected) or fit["ns"] <= 0:
                raise ValueError("pipeline used evaluation rows or unpriced fit")
    if domain == "self" and arm["name"] not in ("prior", "adaptive"):
        history = prep["history"]
        if len(history) != 4 * len(training[53:]) or not history:
            raise ValueError("unpriced research trial")
        for i, row in enumerate(history):
            if (
                row["run_id"] != training[53 + i // 4]
                or row["source"] != "development"
                or row["usage"]["elapsed_ns"] <= 0
                or row["cost"] != 1
                or row["step"] != i % 4
            ):
                raise ValueError("leaked assessment outcome or unmatched research history")
        if arm["name"] != "frozen":
            match(prep["training_cost"], float(1 + len(history)))


def _generations(rows: Rows, *, measurement_version: int = MEASUREMENT_VERSION) -> Record:
    outcomes = [r["generations"] for r in rows]
    series = []
    for i in range(3):
        trials = [r[i] for r in outcomes]
        series.append(
            dict(
                quality=fmean(t["quality"] for t in trials),
                retained=sum(t["retained"] == "identity" for t in trials),
                search_calls=sum(len(t["attempts"]) for t in trials),
                declined=sum(not t["passed"] for t in trials),
                verified=sum(t["verified_target"] for t in trials),
                seconds=1e-9 * sum(t["ns"] for t in trials),
                qualification_seconds=1e-9 * sum(t["gate_ns"] for t in trials),
            )
        )
    result: Record = dict(
        generations=series,
        initial_successes=sum(r[0]["quality"] for r in outcomes),
        forgotten=sum(r[0]["quality"] > r[-1]["quality"] for r in outcomes),
        retained_delta=series[-1]["quality"] - series[0]["quality"],
    )
    if measurement_version == 1:
        return dict(
            result,
            recovered=sum(r[1]["quality"] < r[2]["quality"] for r in outcomes),
            recovery_seconds=series[-1]["seconds"],
        )
    if measurement_version != MEASUREMENT_VERSION:
        raise ValueError("unsupported discovery measurement version")
    # Start the clock only after an established target is lost. Include a
    # failed restoration through the end of its observation window.
    lost = [
        stream
        for stream in outcomes
        if stream[0]["verified_target"] and not stream[1]["verified_target"]
    ]
    restored = [stream for stream in lost if stream[2]["verified_target"]]
    elapsed = sum(stream[2]["ns"] for stream in lost)
    successful = sum(stream[2]["ns"] for stream in restored)
    return dict(
        result,
        lost_targets=len(lost),
        recovered=len(restored),
        recovery_censored=len(lost) - len(restored),
        recovery_seconds=elapsed * 1e-9,
        successful_recovery_seconds=successful * 1e-9,
        censored_recovery_seconds=(elapsed - successful) * 1e-9,
        seconds_per_recovery=elapsed * 1e-9 / len(restored) if restored else None,
        recovery_delta_seconds=(elapsed - sum(stream[0]["ns"] for stream in lost)) * 1e-9,
    )


def diagnostics(
    domain: str, rows: Rows, *, measurement_version: int = MEASUREMENT_VERSION
) -> Record:
    """Retain failures in the primary denominator. Label conditional metrics."""
    ok = [r["details"] for r in rows if r["status"] == "ok"]
    seeds = sorted({r["seed"] for r in rows})
    by_seed = {str(s): fmean(r["score"] for r in rows if r["seed"] == s) for s in seeds}
    result = dict(
        valid=len(ok),
        failures=len(rows) - len(ok),
        seed_means=by_seed,
        seed_sd=stdev(by_seed.values()) if len(by_seed) > 1 else None,
        latency_p95_ns=p95([r["ns"] for r in rows]),
        timeouts=sum(r["status"] == "timeout" for r in rows),
    )
    if not ok:
        return result
    if domain == "retrieval":
        result.update(
            recall_10=sum(r["recall"] for r in ok) / len(rows),
            no_hits=len(rows) - sum(not r["no_hit"] for r in ok),
            query_p95_ns=p95([r["query_ns"] for r in ok]),
            query_seconds=1e-9 * sum(r["query_ns"] for r in ok),
            unseen_queries=len({r["entity"] for r in rows}),
        )
    elif domain == "llm":
        result.update(
            tokens=sum(r["tokens"] for r in ok),
            model_calls=sum(r["calls"] for r in ok),
            escaped_to_full=sum(r["escalated"] for r in ok),
            tool_failures=sum(r["tool_failure"] for r in ok),
            model_p95_ns=p95([r["latency_ns"] for r in ok]),
        )
    elif domain in ("math", "software"):
        samples = [v for r in ok for v in r["samples_ns"]]
        result.update(median_ns=median(samples), p95_ns=p95(samples), repeated_batches=len(samples))
        if domain == "math":
            result.update(
                max_ulp=max(r["ulp"] for r in ok),
                elements=sum(r["scalar_operations"] for r in ok),
                vector_calls=sum(r["vector_calls"] for r in ok),
            )
        else:
            result.update(
                throughput_per_second=1e9 / fmean(samples),
                cold_p95_ns=p95([r["cold_ns"] for r in ok]),
                peak_python_bytes=max(r["peak_python_bytes"] for r in ok),
            )
    elif domain == "operations":
        result.update(
            feasible=len(ok) / len(rows),
            valid_mean_makespan=fmean(r["objective"] for r in ok),
            valid_mean_gap=fmean(r["relative_gap"] for r in ok),
            valid_p95_ns=p95([r["solution_ns"] for r in ok]),
        )
    elif domain == "ml":
        bins = [[r for r in ok if min(9, int(r["confidence"] * 10)) == i] for i in range(10)]
        result.update(
            calibration_error=sum(
                abs(sum(r["correct"] - r["confidence"] for r in group)) for group in bins
            )
            / len(ok),
            inference_p95_ns=p95([r["inference_ns"] for r in ok]),
            inference_seconds=sum(r["inference_ns"] for r in ok) * 1e-9,
            subgroups={
                k: fmean(not r["correct"] for r in ok if r["subgroup"] == k)
                for k in sorted({r["subgroup"] for r in ok})
            },
        )
    else:
        result.update(_generations(ok, measurement_version=measurement_version))
    return result
