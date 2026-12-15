"""Replay the 512-use observations and compute the fixed direct comparisons.

No imports from the project, its optimizer, or the prior benchmark generator.
The independent inference step uses the Student quantile from SciPy.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
from itertools import product
from pathlib import Path
from random import Random
from statistics import fmean, stdev
from typing import Any

from scipy.stats import t  # type: ignore[import-untyped]

HERE = Path(__file__).resolve().parent
INPUTS = HERE.parents[1] / "benchmarks/contextual/followup"
EVIDENCE = HERE / "evidence/direct-controls.json.gz"
SUMMARY = HERE / "evidence/direct-controls.json"
PINS = {
    "protocol.json": "05156dbe9cbf8b8335d381324def1dbcddb3aa1bdc3f7f775a794583dacd47e1",
    "runs.jsonl.gz": "6bc22718d05ca4231f1ff32169d50d84b541ee2582e779189934b9b61754c54d",
    "direct-controls.md": "43099138e8031c8d0222002c49087f0d2b900086efbb28afc01e987ab7f60253",
}
DEFAULT = "bf0715d11129ffcd02b6d8410a4cc536d6a292697a372ea4f2f0627b031413b9"
SETTINGS = ("ranked", "late-reversal")
REGIMES = ("matched-cap", "matched-depth")
STAGES = {"development": 4, "qualification": 12, "confirmation": 12}
OBSERVED = ("adaptive", "transfer", "economic", "contextual")
RULES = ("prefix", "short", "ends", "responsive")
RIVALS = (*OBSERVED[:-1], "unchanged", *RULES)
N = 512
BUDGET = 1752
type Row = dict[str, Any]
type Task = list[list[int]]


def packed(x: Any) -> bytes:
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(x: Any) -> str:
    return hashlib.sha256(packed(x)).hexdigest()


def require(check: object, cause: str) -> None:
    if not check:
        raise ValueError(cause)


def task(setting: str, seed: int, stage: str, index: int) -> Task:
    """An action reveals only its own potential outcome, including unavailability."""
    name = digest(["contextual-reuse-v1", setting, seed, stage, index])
    rewards = Random(int(digest([name, "response"])[:16], 16))
    usable = Random(int(digest([name, "availability"])[:16], 16))
    top, peak, width = rewards.randint(800, 1000), rewards.randint(0, 4), rewards.randint(3, 7)
    outage = usable.random() < 0.03
    result = []
    for action in range(24):
        position = 23 - action if stage == "test" and setting == "late-reversal" else action
        gain = top * max(0, width - abs(position - peak)) // width
        failed = outage or usable.random() < 0.06
        result.append([action, 0 if failed else gain, int(failed)])
    return result


def admit(events: list[list[int]], model: Task, limit: int) -> None:
    require(len(events) <= limit, "probe limit")
    for event in events:
        require(
            len(event) == 3
            and all(type(x) is int for x in event)
            and 0 <= event[0] < 24
            and event == model[event[0]],
            "incorrect action, score or failure",
        )


def direct(name: str, model: Task, limit: int) -> Task:
    require(limit in (3, 4), "direct budget")
    if name == "short":
        return model[:2]
    if name == "prefix":
        return model[:limit]
    first, last = model[0], model[23]
    if name == "ends":
        return [first, last, model[1], model[22]][:limit]
    require(name == "responsive", "unknown direct rule")
    direction = (22, 21) if last[1] > first[1] else (1, 2)
    return [first, last, *(model[i] for i in direction[: limit - 2])]


def _total(traces: list[Task]) -> tuple[int, int]:
    return sum(len(row) for row in traces), sum(event[2] for row in traces for event in row)


def setup(row: Row, arm: str) -> tuple[str, str, int, int, dict[str, int]]:
    costs = dict.fromkeys(STAGES, 0)
    if arm == "adaptive":
        return DEFAULT, "default", 0, 0, costs
    history, failures = _total(row["history"]["traces"])
    require(history == row["history"]["calls"], "history invoice")
    if arm == "transfer":
        choices = row["revisions"]
        if not choices:
            return DEFAULT, "no-proposals", history, failures, costs
        return choices[0]["selector"], "unqualified-transfer", history, failures, costs
    study = row["studies"]["512" if arm == "economic" else arm]
    for state in STAGES:
        stage = study["comparisons"][state]
        paid, missed = _total(stage["traces"])
        require(paid == stage["calls"], "discovery invoice")
        costs[state] = paid
        failures += missed
    require(sum(costs.values()) == study["calls"], "full setup invoice")
    return study["selector"], study["reason"], history, failures, costs


def account(traces: list[Task], spent: int = 0, failures: int = 0) -> Row:
    calls, failed = _total(traces)
    gross = sum(max((event[1] for event in trace), default=0) for trace in traces)
    require(calls + spent <= BUDGET, "lifetime cap")
    return dict(
        actions=digest(traces),
        setup=spent,
        calls=calls,
        failed=failed,
        setup_failures=failures,
        gross=gross,
        net=gross - 100 * (calls + spent),
    )


def observed(row: Row, arm: str, regime: str) -> Row:
    selector, reason, history, failures, costs = setup(row, arm)
    spent = history + sum(costs.values())
    depth, extra = divmod(BUDGET - spent, N) if regime == "matched-cap" else (3, 0)
    record = next(s for s in row["runs"] if (s["arm"], s["regime"]) == (arm, regime))
    targets = row["test"][selector]
    traces = [events[: depth + (i < extra)] for i, events in enumerate(targets)]
    require(all(traces), "empty target trace")
    totals = account(traces, spent, failures)
    expected = dict(
        horizon=N,
        selector=selector,
        reason=reason,
        cap=BUDGET,
        per_task=depth,
        extra=extra,
        setup=spent,
        history=history,
        **costs,
        setup_failures=failures,
        test_calls=totals["calls"],
        test_failures=totals["failed"],
        spent=spent + totals["calls"],
        unused=BUDGET - spent - totals["calls"],
        zero_gain_tasks=sum(not any(e[1] for e in trace) for trace in traces),
    )
    for key, value in expected.items():
        require(record[key] == value, f"incorrect {arm} {key}")
    for key, value in (
        ("gain", totals["gross"] / (N * 1000)),
        ("cost_per_use", expected["spent"] / N),
        ("net", totals["net"] / (N * 100)),
    ):
        require(math.isclose(record[key], value, abs_tol=1e-12, rel_tol=0), f"unreconciled {key}")
    return totals


def block(row: Row) -> Row:
    setting, seed = row["setting"], row["seed"]
    require(setting in SETTINGS and seed in range(1001, 1129), "unregistered stream")
    require(
        len(row["runs"]) == 8
        and {(r["arm"], r["regime"]) for r in row["runs"]} == set(product(OBSERVED, REGIMES)),
        "arm roster",
    )
    require(row["test"].keys() == {r["selector"] for r in row["runs"]}, "target roster")
    for root, option in row["selectors"].items():
        require(digest(option) == root, "changed selector")
    require(row["test"].keys() <= row["selectors"].keys(), "missing selector")
    history = row["history"]["traces"]
    require(len(history) == 12, "history panel")
    for i, trace in enumerate(history):
        admit(trace, task(setting, seed, "history", i), 3)
    require(row["studies"].keys() == {"512", "contextual"}, "learner roster")
    for state, count in STAGES.items():
        panel = [task(setting, seed, state, i) for i in range(count)]
        for study in row["studies"].values():
            traces = study["comparisons"][state]["traces"]
            require(len(traces) == count, "discovery panel")
            for trace, model in zip(traces, panel, strict=True):
                admit(trace, model, 9 if state == "development" else 6)
    targets = [task(setting, seed, "test", i) for i in range(N)]
    actions = 0
    for key, traces in row["test"].items():
        require(len(traces) == N, "target panel")
        plans = [r for r in row["runs"] if r["selector"] == key]
        for i, (trace, model) in enumerate(zip(traces, targets, strict=True)):
            cap = max(r["per_task"] + int(i < r["extra"]) for r in plans)
            admit(trace, model, cap)
            actions += len(trace)
    results = {}
    for regime in REGIMES:
        by_arm = {arm: observed(row, arm, regime) for arm in OBSERVED}
        by_arm["unchanged"] = account([])
        for name in RULES:
            trials = [
                direct(name, model, 4 if i < 216 and regime == "matched-cap" else 3)
                for i, model in enumerate(targets)
            ]
            by_arm[name] = account(trials)
        signed = {name: by_arm["contextual"]["net"] - by_arm[name]["net"] for name in RIVALS}
        results[regime] = dict(arms=by_arm, deltas=signed)
    return dict(setting=setting, seed=seed, observed_target_probes=actions, regimes=results)


def interval(amounts: list[int]) -> Row:
    require(len(amounts) == 128, "stream count")
    values = [x / (100 * N) for x in amounts]
    estimate = fmean(values)
    radius = float(t.isf(0.05 / (2 * 32), 127)) * stdev(values) / math.sqrt(128)
    return dict(
        mean=estimate,
        lower=estimate - radius,
        upper=estimate + radius,
        wins=sum(x > 0 for x in amounts),
        ties=amounts.count(0),
        losses=sum(x < 0 for x in amounts),
    )


def summary(records: list[Row]) -> Row:
    require(
        len(records) == 256
        and {(r["setting"], r["seed"]) for r in records}
        == set(product(SETTINGS, range(1001, 1129))),
        "stream roster",
    )
    results = []
    for setting, regime in product(SETTINGS, REGIMES):
        panel = [r["regimes"][regime] for r in records if r["setting"] == setting]
        effects = {name: interval([row["deltas"][name] for row in panel]) for name in RIVALS}
        ceiling = min(v["lower"] for v in effects.values()) * N
        absolute = {}
        for name in (*RIVALS, "contextual"):
            arms = [row["arms"][name] for row in panel]
            absolute[name] = dict(
                net=fmean(row["net"] for row in arms) / (100 * N),
                setup=fmean(row["setup"] for row in arms),
                target_calls=fmean(row["calls"] for row in arms),
                failed=fmean(row["failed"] + row["setup_failures"] for row in arms),
            )
        results.append(
            dict(
                setting=setting,
                budget=regime,
                supported=ceiling > 0,
                lower_total=ceiling,
                effects=effects,
                arms=absolute,
            )
        )
    return dict(
        inputs=PINS,
        blocks=len(records),
        targets=len(records) * N,
        observed_target_probes=sum(r["observed_target_probes"] for r in records),
        alpha=0.05,
        contrasts=32,
        results=results,
        robust=[
            mode for mode in REGIMES if all(q["supported"] for q in results if q["budget"] == mode)
        ],
    )


def calculate() -> tuple[bytes, Row]:
    for name, pin in PINS.items():
        path = (HERE if name.endswith(".md") else INPUTS) / name
        require(hashlib.sha256(path.read_bytes()).hexdigest() == pin, f"changed {name}")
    with gzip.open(INPUTS / "runs.jsonl.gz") as stream:
        blocks = sorted(
            (block(json.loads(line)) for line in stream), key=lambda x: (x["setting"], x["seed"])
        )
    payload = packed(blocks)
    report = summary(blocks)
    report["block_sha256"] = hashlib.sha256(payload).hexdigest()
    return payload, report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="create separate derived reports")
    args = parser.parse_args()
    payload, report = calculate()
    if args.write:
        require(not SUMMARY.exists() and not EVIDENCE.exists(), "keep existing reports")
        with EVIDENCE.open("xb") as output:
            output.write(gzip.compress(payload, mtime=0))
        with SUMMARY.open("x") as output:
            json.dump(report, output, indent=2, sort_keys=True, allow_nan=False)
            output.write("\n")
    require(gzip.decompress(EVIDENCE.read_bytes()) == payload, "changed blocks")
    require(packed(json.loads(SUMMARY.read_bytes())) == packed(report), "changed summary")
    print(report["targets"], report["observed_target_probes"], report["block_sha256"])


if __name__ == "__main__":
    main()
