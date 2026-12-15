"""Recompute the original B16 qualification contrasts from recorded observations only.

Run with --check to compare the result to audit/evidence/qualification.json.
The script imports neither the benchmark implementation nor the libRSI runtime.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
from collections import Counter
from itertools import product
from pathlib import Path
from statistics import fmean, stdev
from typing import Any

from scipy.stats import t  # type: ignore[import-untyped]

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parents[1] / "benchmarks" / "qualification"
EVIDENCE = HERE / "evidence" / "qualification.json"
HASHES = {
    "trials.json.gz": "83194e9e2bcf7bf3158654d1b78822732716f95b8abcbce5e38b1ddfc8a19645",
    "summary.json": "35ef6cf3d4b2ed654d99a0a4d53a9db73c6d4bd1b2f644a1a3716007e7220e7e",
    "report.md": "f01a200cba3410335e07e0d4ceda88ba7540fe36568b758db7027d033653ce00",
}
STAGES = ("validation", "verification", "qualification")
type Record = dict[str, Any]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def interval(values: list[float], alpha: float) -> tuple[float, float, float]:
    n = len(values)
    mean = fmean(values)
    radius = float(t.ppf(1 - alpha / 2, n - 1)) * stdev(values) / math.sqrt(n)
    return mean, mean - radius, mean + radius


def reconstruct(row: Record, plan: Record) -> tuple[float, int, bool, bool]:
    """Decide retention before using final scores, then reconcile the initial effort."""
    stages = [row[name] for name in STAGES]
    require(len({stage["binding"] for stage in stages}) == 3, "Repeated assessment binding")
    for values in [row["baseline"], *(s[key] for s in stages for key in ("prior", "candidate"))]:
        require(len(values) == plan["size"] and all(map(math.isfinite, values)), "Bad sample")

    def deltas(stage: str) -> list[float]:
        pair = row[stage]
        return [b - a for a, b in zip(pair["prior"], pair["candidate"], strict=True)]

    chosen = row["selected"]
    baseline = fmean(row["baseline"])
    scores = {point["x"]: point["mean"] for point in row["trace"]}
    development = scores[chosen] if chosen else baseline
    threshold = plan["minimum"]
    eligible = development - baseline >= threshold
    accepted = eligible and interval(deltas("validation"), 0.05)[1] >= threshold
    rollback = accepted and fmean(deltas("verification")) < 0
    retained = chosen if accepted and not rollback else 0
    require(retained == row["retained"], "Retention decision differs")
    gain = fmean(deltas("qualification")) if retained else 0.0

    discovery = row["discovery"]
    cost = 0
    if discovery:
        cost = 2 + len(discovery["probes"]) + len(discovery.get("history", ()))
        require(cost == discovery["cost"], "Discovery charge differs")
        (level,) = discovery["levels"]
        improved = max(c["scores"][0] for c in level["candidates"]) > level["baseline_utility"]
        qualified = False
        stop = "no-development-gain"
        if improved:
            changes = [
                b["utility"] - a["utility"]
                for a, b in zip(level["baseline"], level["revision"], strict=True)
            ]
            require(len(changes) == 2, "Unexpected selector test set")
            qualified = interval(changes, 0.05)[1] > 0
            stop = "qualified" if qualified else "insufficient-downstream-gain"
        require(level["accepted"] == qualified and discovery["stop"] == stop, "Selector drift")
    batches = 1 + len(row["trace"]) + len(stages) * (1 + int(chosen != 0))
    calls = batches if row["family"] == "dspy" else 0
    if row["arm"] in {"dspy", "jaz", "dspy-gepa"}:
        calls += len(row["trace"]) + row["design"].get("reflections", 0)
    effort = batches + calls + cost
    require(effort == row["initial_effort"] <= plan["effort"], "Initial effort differs")
    usage = row["usage"]
    maintenance = usage["evaluations"] + usage["model_calls"] - effort
    limit = plan["maintenance"] if row["family"] == "drift" else 0
    require(usage["model_calls"] == calls and 0 <= maintenance <= limit, "Invoice mismatch")
    return gain, effort, accepted, rollback


def recheck() -> Record:
    files = {name: (ARCHIVE / name).read_bytes() for name in HASHES}
    actual = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    require(actual == HASHES, "Historical qualification inputs changed")
    study = json.loads(gzip.decompress(files["trials.json.gz"]))
    summary = json.loads(files["summary.json"])
    require(summary["evidence_sha256"] == actual["trials.json.gz"], "Evidence digest differs")
    plan = study["plan"]
    require(plan == summary["plan"], "Design differs")
    families, seeds, arms = plan["families"], plan["seeds"], plan["arms"]
    units = list(product(families, seeds))
    records = {}
    stops: Counter[str] = Counter()
    for row in study["rows"]:
        unit = row["family"], row["seed"], row["arm"]
        require(unit not in records, "Duplicate design unit")
        records[unit] = row
        if row["discovery"]:
            stops[row["discovery"]["stop"]] += 1
    require(set(records) == set(product(families, seeds, arms)), "Incomplete design")
    for family, seed in units:
        reference = records[family, seed, "original"]
        cohorts = reference["cohorts"]
        require(len(set(cohorts.values())) == len(cohorts), "Repeated cohort")
        for arm in arms:
            row = records[family, seed, arm]
            require(
                row["cohorts"] == cohorts and row["baseline"] == reference["baseline"],
                "Unmatched cases",
            )
            require(
                all(row[s]["prior"] == reference[s]["prior"] for s in STAGES), "Unmatched incumbent"
            )
    results = {key: reconstruct(row, plan) for key, row in records.items()}
    totals = {}
    for arm in arms:
        values = [results[f, s, arm] for f, s in units]
        observed = {
            "n": len(values),
            "gain": fmean(v[0] for v in values),
            "effort": fmean(v[1] for v in values),
            "simulated_adoptions": sum(v[2] for v in values),
            "rollbacks": sum(v[3] for v in values),
            "retained_regressions": sum(v[0] < 0 for v in values),
        }
        for key, value in observed.items():
            require(
                math.isclose(value, summary["aggregate"][arm][key], rel_tol=0, abs_tol=1e-10),
                f"{arm} {key} differs",
            )
        totals[arm] = {key: round(value, 12) for key, value in observed.items()}

    contrasts: dict[str, Record] = {}
    alpha = 0.05 / len(summary["comparisons"])
    for caption, archived in summary["comparisons"].items():
        left, right = caption.split(" vs ")
        # The same selector and search seeds recur across families. Average
        # within a seed before computing uncertainty or counting wins.
        deltas = [
            fmean(results[f, s, left][0] - results[f, s, right][0] for f in families) for s in seeds
        ]
        mean, lower, upper = interval(deltas, alpha)
        observed = dict(
            n=len(deltas),
            wins=sum(d > 0 for d in deltas),
            ties=deltas.count(0.0),
            losses=sum(d < 0 for d in deltas),
            alpha=alpha,
            mean=mean,
            lower=lower,
            upper=upper,
        )
        for key, value in observed.items():
            require(
                math.isclose(value, archived[key], rel_tol=0, abs_tol=1e-10),
                f"{caption} {key} differs",
            )
        contrasts[caption] = {
            **{key: round(value, 12) for key, value in observed.items()},
            "seed_deltas": [round(value, 12) for value in deltas],
            "equal_initial_spend_pairs": sum(
                results[f, s, left][1] == results[f, s, right][1] for f, s in units
            ),
        }
    recursive = contrasts["recursive vs adaptive"]
    require(
        stops["qualified"] == 0
        and recursive["lower"] < 0 < recursive["upper"]
        and recursive["equal_initial_spend_pairs"] < len(units),
        "The recorded interpretation needs review",
    )
    return {
        "source": "docs/benchmarks/qualification",
        "sha256": actual,
        "scope": "Recorded synthetic outcomes only. No optimizer rerun or independent replication.",
        "design": {
            "version": plan["version"],
            "rows": len(records),
            "arms": len(arms),
            "families": len(families),
            "seeds": seeds,
            "pairs_per_contrast": len(units),
            "cases_per_stage": plan["size"],
            "initial_effort_cap": plan["effort"],
            "separate_maintenance_cap": plan["maintenance"],
            "comparisons": len(contrasts),
            "interval": "Two-sided paired Student intervals across seed means with Bonferroni adjustment",
        },
        "selector_decisions": {
            "rows": sum(stops.values()),
            "qualified": stops["qualified"],
            "stops": dict(stops),
            "unit": "One arm, family and seed. Source calibration repeats across target families.",
        },
        "effort": "Actual initial evaluations plus model calls, including discovery and excluding maintenance.",
        "aggregate": totals,
        "comparisons": contrasts,
        "conclusion": "The recursive and adaptive arms had equal ceilings and different realized spend. No revised selector qualified. The adjusted interval for their gain difference includes zero.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare with retained audit output")
    args = parser.parse_args()
    result = recheck()
    if args.check:
        require(json.loads(EVIDENCE.read_text(encoding="utf-8")) == result, "Audit output differs")
        print(
            f"Verified {result['design']['rows']} rows and {len(result['comparisons'])} paired contrasts"
        )
    else:
        print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
