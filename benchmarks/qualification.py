"""Generate or independently audit the retained multi-domain comparison."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import platform
from collections.abc import Sequence
from functools import lru_cache
from importlib.metadata import version
from itertools import product
from pathlib import Path
from statistics import fmean
from typing import Any

from librsi.experimental import paired_effect
from librsi.identity import canonical_json, digest
from librsi.resources import Budget, Ledger

from .study import ARMS, EFFORT, MAINTENANCE, MINIMUM, RECURSIVE, TRANSFER, Trial, effect
from .workloads import FAMILIES, MAX, SIZE, VERSION, Workload, calibration

COMPARISONS = (
    ("recursive", "adaptive"),
    ("recursive-transfer", "adaptive"),
    ("recursive-transfer", "masked-transfer"),
    ("adaptive", "established"),
    ("adaptive", "fixed"),
    ("adaptive", "evolution"),
    ("adaptive", "original"),
    ("dspy-gepa", "dspy"),
    ("jaz", "heuristic"),
    ("dspy", "heuristic"),
)
PACKAGES = ("numpy", "scipy", "jaz-lang", "dspy", "gepa", "librsi")
REPEATS = 8
USES = 100
PRICE = 0.02
type Row = dict[str, Any]


def plan(families: Sequence[str] = FAMILIES, repeats: int = REPEATS) -> Row:
    if (
        repeats < 2
        or not families
        or len(set(families)) != len(families)
        or not set(families) <= set(FAMILIES)
    ):
        raise ValueError("use unique known families and at least two independent seeds")
    return dict(
        version=VERSION,
        python=platform.python_version(),
        packages={n: version(n) for n in PACKAGES},
        families=list(families),
        arms=list(ARMS),
        seeds=list(range(repeats)),
        effort=EFFORT,
        minimum=MINIMUM,
        maintenance=MAINTENANCE,
        size=SIZE,
    )


def run(design: Row) -> Row:
    """Predeclare all measurements. Never stop or tune based on trial outcomes."""
    rows = []
    for family, seed, arm in product(design["families"], design["seeds"], design["arms"]):
        rows.append(Trial(Workload(family, seed), arm).run())
    return {"plan": design, "rows": rows}


def _require(condition: bool, detail: str) -> None:
    if not condition:
        raise ValueError(detail)


@lru_cache(maxsize=4096)
def _replay(w: Workload, x: int, stage: str) -> list[float]:
    return w.scores(x, stage, Ledger(Budget()))


def _audit(row: Row, replay: bool) -> Row:
    w = Workload(row["family"], row["seed"])
    arm = row["arm"]
    trace = row["trace"]
    selected = row["selected"]
    _require(type(selected) is int and 0 <= selected <= MAX, "invalid final setting")
    _require(
        len(row["baseline"]) == SIZE and all(map(math.isfinite, row["baseline"])),
        "invalid reference sample",
    )
    baseline = fmean(row["baseline"])
    held = row["qualification"]
    valid = row["validation"]
    prior = 0
    experiment = Trial(w, arm)
    _require(row["cohorts"] == experiment.cohorts, "workload split mismatch")
    experiment.splits.expose("development", arm, purpose="development")

    def check(stage: str, results: Row, candidate: int) -> None:
        binding = experiment.splits.seal(
            stage, candidates=sorted({str(prior), str(candidate)}), scorer=f"{VERSION}:{w.family}"
        )
        _require(results["binding"] == binding, "wrong assessment identity")
        experiment.splits.expose(stage, "independent-scorer", purpose="assessment")
        for key, x in (("prior", prior), ("candidate", candidate)):
            _require(
                len(results[key]) == SIZE and all(map(math.isfinite, results[key])),
                "invalid sample",
            )
            if replay:
                _require(results[key] == _replay(w, x, stage), "assessment sample drift")
        if prior == candidate:
            _require(results["prior"] == results["candidate"], "incumbent mismatch")

    if replay:
        _require(row["baseline"] == _replay(w, 0, "development"), "baseline drift")
    previous = baseline
    first = None
    errors = []
    effort = 0
    elapsed = 0.0
    for point in trace:
        _require(
            type(point["x"]) is int and 0 <= point["x"] <= MAX and math.isfinite(point["mean"]),
            "invalid development observation",
        )
        _require(
            effort < point["effort"] <= row["initial_effort"]
            and elapsed <= point["seconds"] <= row["usage"]["seconds"],
            "invalid measurement sequence",
        )
        effort, elapsed = point["effort"], point["seconds"]
        if replay:
            _require(
                point["mean"] == fmean(_replay(w, point["x"], "development")),
                "development score drift",
            )
        if first is None and point["mean"] >= baseline + MINIMUM:
            first = point["seconds"]
        if point.get("probability") is not None:
            errors.append((float(point["mean"] > previous) - point["probability"]) ** 2)
        previous = max(previous, point["mean"])
    _require(selected == 0 or any(p["x"] == selected for p in trace), "unmeasured candidate")
    development = next((p["mean"] for p in trace if p["x"] == selected), baseline)
    check("validation", valid, selected)
    check("verification", row["verification"], selected)
    check("qualification", held, selected)
    interval = effect(valid)
    observed = effect(held)["mean"]
    accepted = development - baseline >= MINIMUM and interval["lower"] >= MINIMUM
    rolled_back = accepted and effect(row["verification"])["mean"] < 0
    retained = selected if accepted and not rolled_back else 0
    _require(retained == row["retained"], "retention must follow the frozen decision rule")
    gain = observed if retained else 0.0
    discovery = row["discovery"]
    _require(bool(discovery) == (arm in RECURSIVE), "missing recursive evidence")
    if discovery:
        expected_source = [
            f"{VERSION}:source:{w.seed}:{i}" for i in range(3 + int(arm in TRANSFER))
        ]
        _require(discovery["source"] == expected_source, "wrong source cohort")
        probes = discovery["probes"]
        _require(
            {p[0] for p in probes} <= {0, 1, 2} and len(probes) in (15, 35),
            "incorrect selector experiments",
        )
        _require(
            all(calibration(i, w.seed, x)[0] == score for i, x, score in probes),
            "selector score drift",
        )
        _require(
            discovery["cost"] == len(probes) + 2 + 6 * int(arm in TRANSFER),
            "missing selector discovery cost",
        )
        if arm in TRANSFER:
            _require(
                len(discovery["history"]) == 6
                and all(
                    tuple(t["scores"]) == calibration(3, w.seed, t["config"]["x"])
                    for t in discovery["history"]
                ),
                "missing or altered transfer history",
            )
    batches = 1 + len(trace) + 3 * (1 + int(selected != 0))
    calls = (w.batch_cost - 1) * batches
    if arm in ("jaz", "dspy", "dspy-gepa"):
        calls += len(trace) + row["design"].get("reflections", 0)
    evaluations = batches + discovery.get("cost", 0)
    units = evaluations + calls
    _require(
        units == row["initial_effort"] and units <= EFFORT, "unequal or incomplete discovery budget"
    )

    after = row["maintenance"]
    _require((after is not None) == (w.family == "drift"), "missing maintenance control")
    future = None
    if after:
        prior = retained
        check("monitor", after["monitor"], prior)
        detected = fmean(after["monitor"]["prior"]) < 0.65
        _require(detected == after["detected"], "monitoring trigger mismatch")
        replacement = after["replacement"]
        updating = detected and arm != "original"
        if updating:
            experiment.splits.expose("replacement", "maintenance", purpose="development")
            if replay:
                _require(
                    after["development_reference"] == fmean(_replay(w, prior, "replacement")),
                    "replacement reference drift",
                )
                for x, mean in after["search"]:
                    _require(mean == fmean(_replay(w, x, "replacement")), "replacement drift")
            best = max(after["search"], key=lambda pair: pair[1])
            _require(
                replacement
                == (best[0] if best[1] >= after["development_reference"] + MINIMUM else prior),
                "unmeasured replacement",
            )
        else:
            _require(replacement == prior and not after["search"], "unexpected maintenance")
        check("revalidation", after["validation"], replacement)
        check("reverification", after["verification"], replacement)
        check("future", after["qualification"], replacement)
        renewed = (
            effect(after["validation"])["lower"] >= MINIMUM
            and effect(after["verification"])["mean"] >= 0
        )
        _require(
            after["retained"] == (replacement if renewed else prior),
            "unsupported maintenance decision",
        )
        future = fmean(after["qualification"]["candidate" if renewed else "prior"])
        additional = 1 + int(updating) + len(after["search"]) + 3 * (1 + int(replacement != prior))
        _require(additional <= MAINTENANCE, "maintenance exceeded its allowance")
        evaluations += additional
    _require(row["evidence"] == experiment.splits.to_dict()["root"], "changed exposure record")
    usage = row["usage"]
    _require(
        usage["evaluations"] == evaluations and usage["model_calls"] == calls,
        "meter reconciliation failed",
    )
    return {
        "gain": gain,
        "before": fmean(held["prior"]),
        "retained": fmean(held["prior"]) + gain,
        "units": units,
        "total_units": evaluations + calls,
        "per_unit": gain / units,
        "first_seconds": first,
        "seconds": usage["seconds"],
        "improved": int(gain >= MINIMUM),
        "accepted": int(accepted),
        "false_adoption": int(accepted and observed < MINIMUM),
        "missed": int(not accepted and observed >= MINIMUM),
        "beneficial": int(observed >= MINIMUM),
        "regressed": int(gain < 0),
        "rolled_back": int(rolled_back),
        "unsuccessful_units": units if not retained else 0,
        "validation_error": abs(observed - interval["mean"]),
        "brier": fmean(errors) if errors else None,
        "discovery": discovery.get("cost", 0),
        "selector_accepted": int(discovery.get("stop") == "qualified"),
        "selector_gain": discovery.get("downstream_gain", 0.0),
        "reused": int(any(t.get("prior", 0) > 0 for t in trace)),
        "future": future,
        "net": USES * gain - PRICE * units,
    }


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _aggregate(rows: list[Row]) -> Row:
    def mean(key: str) -> float | None:
        values = [row[key] for row in rows if row[key] is not None]
        return fmean(values) if values else None

    accepted = sum(r["accepted"] for r in rows)
    return {
        "n": len(rows),
        "gain": mean("gain"),
        "quality": mean("retained"),
        "effort": mean("units"),
        "total_effort": mean("total_units"),
        "gain_per_unit": mean("per_unit"),
        "mean_seconds": mean("seconds"),
        "first_observed_seconds": mean("first_seconds"),
        "improvement_rate": mean("improved"),
        "simulated_adoptions": accepted,
        "false_adoption_rate": _ratio(sum(r["false_adoption"] for r in rows), accepted),
        "false_rejection_rate": _ratio(
            sum(r["missed"] for r in rows), sum(r["beneficial"] for r in rows)
        ),
        "retained_regressions": sum(r["regressed"] for r in rows),
        "rollbacks": sum(r["rolled_back"] for r in rows),
        "unsuccessful_effort": sum(r["unsuccessful_units"] for r in rows),
        "validation_error": mean("validation_error"),
        "forecast_brier": mean("brier"),
        "selector_effort": mean("discovery"),
        "selector_approval_rate": mean("selector_accepted"),
        "selector_gain": mean("selector_gain"),
        "history_reuse_rate": mean("reused"),
        "after_change": mean("future"),
        "illustrative_value": mean("net"),
    }


def summarize(study: Row, *, replay: bool = False) -> Row:
    """Reconstruct decisions and invoices from raw observations before aggregation."""
    design = study["plan"]
    families = design["families"]
    seeds = design["seeds"]
    expected = plan(families, len(seeds))
    _require(
        design.keys() == expected.keys()
        and all(
            expected[key] == value
            for key, value in design.items()
            if key not in {"packages", "python"}
        ),
        "unrecognized qualification plan",
    )
    rows = study["rows"]
    expected_ids = list(product(families, seeds, ARMS))
    _require(
        [(r["family"], r["seed"], r["arm"]) for r in rows] == expected_ids,
        "missing, reordered or duplicated comparison",
    )
    results = {key: _audit(row, replay) for key, row in zip(expected_ids, rows, strict=True)}
    # Same incumbent measurements are required across all methods, including
    # arms that abstain. Equal means alone can hide a changed case assignment.
    for start in range(0, len(rows), len(ARMS)):
        references = {
            digest(
                [
                    r["baseline"],
                    r["validation"]["prior"],
                    r["verification"]["prior"],
                    r["qualification"]["prior"],
                ]
            )
            for r in rows[start : start + len(ARMS)]
        }
        _require(len(references) == 1, "incumbent cohort drift")
    aggregate = {
        arm: _aggregate([results[f, s, arm] for f, s in product(families, seeds)]) for arm in ARMS
    }
    by_family = {
        f: {arm: _aggregate([results[f, s, arm] for s in seeds]) for arm in ARMS} for f in families
    }
    comparisons = {}
    for left, right in COMPARISONS:
        # Common model and selector seeds couple families. Collapse each
        # repeated seed before inference rather than treating all rows as iid.
        deltas = [
            fmean(results[f, s, left]["gain"] - results[f, s, right]["gain"] for f in families)
            for s in seeds
        ]
        comparisons[f"{left} vs {right}"] = paired_effect(
            deltas, comparisons=len(COMPARISONS)
        ).to_dict()
    return {
        "plan": design,
        "aggregate": aggregate,
        "families": by_family,
        "comparisons": comparisons,
    }


def render(summary: Row) -> str:
    n = len(summary["plan"]["seeds"])
    lines = [
        "# Offline qualification results",
        "",
        f"Each arm ran {n} paired seeds on {len(summary['families'])} synthetic families. "
        "The first table reports average retained quality gains and measured costs. "
        "Decisions simulate adoption under the registered rule. No live model was called.",
        "",
        "| Method | Gain | Effort | Gains ≥ 0.015 | Adoptions | Rollbacks |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for arm in ARMS:
        row = summary["aggregate"][arm]
        lines.append(
            f"| {arm} | {row['gain']:.4f} | {row['effort']:.2f} | "
            f"{row['improvement_rate']:.1%} | {row['simulated_adoptions']} | {row['rollbacks']} |"
        )
    lines.extend(
        [
            "",
            "## Paired differences in retained gain",
            "",
            "Intervals use seed-level means and a two-sided Student adjustment across all planned contrasts. "
            "A positive difference favors the first method.",
            "",
            "| Comparison | Difference | Lower | Upper | Wins / ties / losses |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for key, row in summary["comparisons"].items():
        lines.append(
            f"| {key} | {row['mean']:.5f} | {row['lower']:.5f} | {row['upper']:.5f} | "
            f"{row['wins']} / {row['ties']} / {row['losses']} |"
        )
    lines.extend(
        [
            "",
            "## Average gain by family",
            "",
            "| Family | Established | Adaptive | Recursive | Transfer |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for family, values in summary["families"].items():
        scores = " | ".join(
            f"{values[a]['gain']:.4f}"
            for a in ("established", "adaptive", "recursive", "recursive-transfer")
        )
        lines.append(f"| {family} | {scores} |")
    lines.extend(
        [
            "",
            "See the [protocol](../../qualification.md), [full summaries](summary.json) "
            "and [paired evidence](trials.json.gz) for scope and reproduction.",
            "",
        ]
    )
    return "\n".join(lines)


def write(study: Row, directory: Path) -> None:
    summary = summarize(study)
    directory.mkdir(exist_ok=True, parents=True)
    data = gzip.compress(canonical_json(study).encode(), mtime=0)
    summary["evidence_sha256"] = hashlib.sha256(data).hexdigest()
    (directory / "trials.json.gz").write_bytes(data)
    (directory / "summary.json").write_text(
        json.dumps(summary, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (directory / "report.md").write_text(render(summary), encoding="utf-8")


def check(directory: Path, *, replay: bool = False) -> Row:
    data = (directory / "trials.json.gz").read_bytes()
    saved = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
    _require(
        hashlib.sha256(data).hexdigest() == saved.pop("evidence_sha256"), "evidence digest mismatch"
    )
    summary = summarize(json.loads(gzip.decompress(data)), replay=replay)
    _require(digest(saved) == digest(summary), "published metrics differ from raw evidence")
    _require(
        (directory / "report.md").read_text(encoding="utf-8") == render(summary),
        "published report drift",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path)
    mode.add_argument("--check", type=Path)
    parser.add_argument(
        "--replay", action="store_true", help="recompute sample scores from the registered workload"
    )
    parser.add_argument("--repeats", type=int, default=REPEATS)
    parser.add_argument("--families", nargs="+", choices=FAMILIES, default=FAMILIES)
    args = parser.parse_args()
    if args.output:
        write(run(plan(args.families, args.repeats)), args.output)
    summary = check(args.output or args.check, replay=args.replay)
    print(render(summary))


if __name__ == "__main__":
    main()
