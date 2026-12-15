"""Local, finite, reproducible compression comparison using the public tuner."""

from __future__ import annotations

import random
import time
import zlib
from collections import defaultdict
from statistics import fmean

from .contracts import Context, Demo, Outcome, digest

TRAIN, FRESH = 10, 8
LIMITS = dict(
    compute_units=TRAIN * 9 + FRESH * 2, evaluations=11, model_calls=0, tokens=0, cost_usd=0
)


def _log(day: int) -> bytes:
    rng = random.Random(day)
    return "".join(
        f"{day:04} {index:06} content-{rng.randrange(150)} group={rng.randrange(8)} "
        f"path=/v1/{rng.choice(['articles', 'catalog', 'admin', 'contact'])} "
        f"status={rng.choice([200, 304, 404])} duration={rng.randrange(50)}ms\n"
        for index in range(8000)
    ).encode()


def run(ctx: Context) -> Outcome:
    ctx.emit(
        "plan",
        "Can a different level shrink the archive?",
        "Test all nine compression levels on ten generated days of access logs. Hold eight more days back for the final comparison.",
        source="tuning.prepare",
        evidence={
            "seed_groups": list(range(TRAIN)),
            "fresh_groups": list(range(20, 20 + FRESH)),
            "zlib": zlib.ZLIB_RUNTIME_VERSION,
        },
        next_step="Use the current level as the baseline.",
    )
    from librsi.autonomous import Budget, Objective
    from librsi.tuning import Case, prepare

    records: dict[int, bytes] = {}
    sizes: dict[tuple[int, bool], list[int]] = defaultdict(list)
    elapsed: dict[tuple[int, bool], list[float]] = defaultdict(list)
    calls = 0
    valid = 0

    def compress(day: int, *, level: int = 1) -> tuple[int, bytes, float]:
        ctx.checkpoint()
        if day not in records:
            records[day] = _log(day)
        started = time.perf_counter_ns()
        value = zlib.compress(records[day], level)
        return level, value, (time.perf_counter_ns() - started) / 1e6

    def measure(result: tuple[int, bytes, float], case: Case) -> dict[str, int]:
        nonlocal calls, valid
        level, value, duration = result
        fresh = case.value >= 20
        key = (level, fresh)
        calls += 1
        ok = zlib.decompress(value) == records[case.value]
        valid += int(ok)
        sizes[key].append(len(value))
        elapsed[key].append(duration)
        n = FRESH if fresh else TRAIN
        if len(sizes[key]) == n:
            mean = fmean(sizes[key])
            latency = fmean(elapsed[key])
            baseline = level == 1
            phase = "qualification" if fresh else ("baseline" if baseline else "candidate")
            title = f"Level {level}"
            action = (
                ("Check the incumbent on fresh days" if baseline else "Check the frozen challenger")
                if fresh
                else ("Measure the current setting" if baseline else "Test another setting")
            )
            ctx.emit(
                "experiment",
                f"{action} · {title}",
                f"{mean:,.1f} bytes per file across {n} {'fresh' if fresh else 'development'} days. Mean encoding time was {latency:.2f} ms.",
                sample=dict(
                    label=title,
                    metric="Archive size",
                    unit="B",
                    value=mean,
                    phase=phase,
                    direction="min",
                ),
                source="zlib.compress · tuning.prepare",
                usage={"evaluations": len(sizes), "compute_units": calls},
                disposition="observed" if valid == calls else "failed",
                evidence={
                    "level": level,
                    "panel": "qualification" if fresh else "development",
                    "bytes": sizes[key],
                    "encode_ms": elapsed[key],
                    "lossless_so_far": valid,
                    "mean_encode_ms": latency,
                },
                next_step=(
                    "Inspect the paired results." if not baseline else "Check the challenger."
                )
                if fresh
                else (
                    "Compare the winner on new files."
                    if len(sizes) == 9
                    else "Continue the registered search."
                ),
            )
        return {"bytes": len(value), "correct": int(ok)}

    trial = prepare(
        compress,
        [Case(day) for day in range(TRAIN)],
        qualification=[Case(day) for day in range(20, 20 + FRESH)],
        space={"level": list(range(1, 10))},
        objective=Objective(minimize="bytes", constraints=["correct == 1"]),
        measure=measure,
        budget=Budget(
            evaluations=11,
            compute_units=LIMITS["compute_units"],
            model_calls=0,
            tokens=0,
            max_cost_usd=0,
        ),
    )
    if not trial.available or trial.plan["maximum_calls"] != LIMITS["compute_units"]:
        raise RuntimeError("Unexpected local compression plan")
    ctx.emit(
        "stage",
        "Measure the incumbent, then eight alternatives",
        "Each compressed file must decode to the original bytes. Only the development winner can reach the fresh panel.",
        source="tuning.Trial.plan",
        evidence={
            "initial": trial.plan["initial"],
            "maximum_calls": trial.plan["maximum_calls"],
            "splits": trial.plan["splits"],
        },
    )
    try:
        report = trial.run()
    except BaseException:
        ctx.emit(
            "checkpoint",
            "Measurement stopped",
            f"{calls} completed file measurements. The native trial did not return a final bill.",
            usage={"compute_units": calls},
            source="Local measurement callback",
            limitation="Usage is a lower bound.",
        )
        raise
    native = report.result
    usage = native.resource_usage.to_dict()
    if usage["compute_units"] != calls or usage["evaluations"] != len(sizes):
        raise RuntimeError("Unreconciled usage")
    qualification = native.improvements["qualification"]
    summary = qualification["metrics"]["bytes"]
    winner = native.best_candidate
    if not winner:
        raise RuntimeError("Missing candidate in the paired trial")
    best = winner["level"]
    qualified = report.config is not None
    baseline = f"Level 1 · {summary['baseline']:,.1f} B"
    observation = f"Level {best} · {fmean(sizes[best, False]):,.1f} B in development"
    statement = f"{summary['mean'] / summary['baseline']:.1%} smaller on fresh logs"
    extra = fmean(elapsed[best, True]) - fmean(elapsed[1, True])
    detail = (
        f"Level {best} averaged {summary['candidate']:,.1f} bytes instead of {summary['baseline']:,.1f}. "
        f"All {valid} of {calls} files decoded exactly. Encoding time changed by {extra:+.2f} ms per fresh file."
    )
    limit = "Synthetic access logs. This choice minimizes bytes. CPU cost and delivery time need a separate comparison."
    next_step = "Measure the trade-off on representative files before changing the application."
    ctx.emit(
        "finding",
        statement if qualified else "Keep the current level",
        detail,
        disposition=native.disposition,
        usage=usage,
        source="tuning.Recommendation · qualification",
        evidence={
            "paired": summary,
            "accepted": qualification["accepted"],
            "encode_delta_ms": extra,
            "decoded": valid,
            "comparison_root": digest(qualification.to_dict()),
        },
        limitation=limit,
        next_step=next_step,
    )
    return Outcome(
        title=statement if qualified else "No change qualified",
        summary=detail,
        decision=native.disposition,
        limitation=limit,
        next_step=next_step,
        baseline=baseline,
        observed=observation,
        verified=f"Level {best} · {summary['candidate']:,.1f} B on {FRESH} new files"
        if qualified
        else "No qualifying change",
        approved="No change authorized",
        active=f"Level {native.active['level']}",
        usage=usage,
        source="tuning.Trial.run",
        evidence={
            "qualification": qualification,
            "development_scores": [
                {"level": r["config"]["level"], "scores": r["scores"]} for r in native.experiments
            ],
            "receipt": digest(native.to_dict()),
            "encode_delta_ms": extra,
            "decoded": valid,
        },
    )


DEMO = Demo(
    key="archive",
    title="Shrink log archives",
    summary="Find the smallest archive that preserves every byte of a day’s traffic.",
    capability="Optimization",
    objective="Minimize average file size while preserving every log entry.",
    method="Search nine zlib levels, then compare the winner with level 1 on eight unseen days.",
    constraints=("Exact decoding", "No model calls", "Recommendation only"),
    limits=LIMITS,
    workload="Generated access logs · measured compression",
    run=run,
)
