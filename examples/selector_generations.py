"""Two native selector adoptions under a deliberate shift in synthetic peak tasks.

This favorable fixture illustrates accounting and forgetting on fixed panels.
The final audit cannot choose candidates, approve changes or train the selector.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from math import fsum
from pathlib import Path
from random import Random
from typing import Any

from librsi.autonomous import RSI, Budget, Objective
from librsi.experimental import EvidenceLedger, paired_effect
from librsi.identity import FrozenMap, digest
from librsi.resources import Ledger
from librsi.search import Real, search

SCORER = "two-probe-generations-v1"
ADOPTION = Budget(evaluations=12, compute_units=144, model_calls=0, max_cost_usd=0)
PRICE = 0.01  # Illustrative quality points per cohort evaluation and per compute unit.
REGIMES = ("narrow_strong", "narrow_weak", "wide_weak")


def _cases(label: str, regimes: Sequence[str]) -> list[dict[str, float]]:
    rng = Random(label)
    return [
        {
            "radius": rng.uniform(0.47, 0.5) if regime == "wide_weak" else rng.uniform(0.22, 0.28),
            "incumbent": 4.5 if regime == "narrow_strong" else 2.5,
        }
        for regime in regimes
    ]


def _probe(
    selector: Mapping[str, Any], case: Mapping[str, float], ledger: Ledger
) -> dict[str, Any]:
    radius = case["radius"]

    def quality(point: Mapping[str, float]) -> tuple[float]:
        error = (abs(point["x"] - 0.5) - radius) / radius
        return (10 - error**2,)

    trials = search(
        {"x": Real(0, 1)},
        quality,
        baseline=(case["incumbent"],),
        max_trials=2,
        selector=selector,
        ledger=ledger.child("probes"),
        evaluation_meter="compute_units",
    ).trials
    if len(trials) != 2:
        raise RuntimeError("incomplete two-probe comparison")
    return {
        "x": [trial.config["x"] for trial in trials],
        "methods": [trial.strategy for trial in trials],
        "quality": max(case["incumbent"], *(trial.scores[0] for trial in trials)),
    }


def utility(selector: Mapping[str, Any], case: Mapping[str, float], *, ledger: Ledger) -> float:
    """Native selection uses downstream gain per probe under a fixed allowance."""
    quality = _probe(selector, case, ledger)["quality"]
    return (quality - case["incumbent"]) / 2


def _price(usage: Mapping[str, float]) -> float:
    return PRICE * (usage["evaluations"] + usage["compute_units"])


def _panel(
    cases: Sequence[dict[str, float]], snapshots: Sequence[FrozenMap], ledger: Ledger
) -> dict[str, Any]:
    # Match the native convention of one evaluation per configuration and cohort,
    # one compute unit per case plus one for each probe billed inside search.
    rows: list[dict[str, Any]] = [{**case, "probes": []} for case in cases]
    for selector in snapshots:
        ledger.charge(evaluations=1)
        for case, row in zip(cases, rows, strict=True):
            ledger.charge(compute_units=1)
            row["probes"].append(_probe(selector, case, ledger))
    matched = [[cell["quality"] for cell in row["probes"]] for row in rows]

    def compare(new: int, old: int) -> dict[str, Any]:
        deltas = [values[new] - values[old] for values in matched]
        return {"total": fsum(deltas), **paired_effect(deltas, method="finite").to_dict()}

    return {
        "rows": rows,
        "first_vs_initial": compare(1, 0),
        "second_vs_initial": compare(2, 0),
        "second_vs_first": compare(2, 1),
        "gains_lost": sum(first > base >= second for base, first, second in matched),
        "usage": ledger.usage,
    }


def run(directory: Path) -> dict[str, Any]:
    """Use an empty, disposable profile. The exercise changes its serving selector."""
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise ValueError("use an empty directory for the synthetic selector profile")
    stages = {}
    audit = EvidenceLedger()
    for generation, regimes in enumerate((REGIMES[:2] * 2, ("wide_weak",) * 4), start=1):
        for phase in ("dev", "qual", "verify"):
            key = f"{phase}-{generation}"
            stages[key] = _cases(key, regimes)
            audit.reserve(key, stages[key], protected=phase != "dev")
    final = {"mixed": _cases("mixed", REGIMES * 8)}
    final.update({name: _cases(name, (name,) * 4) for name in REGIMES})
    for name, cases in final.items():
        audit.reserve(name, cases)

    # Two native budgets plus three snapshots on four cohorts of 36 cases in total.
    owner = Ledger(Budget(evaluations=36, compute_units=612, model_calls=0, max_cost_usd=0))
    target = RSI.open(directory).search_selector
    snapshots = [FrozenMap(target.initial)]
    generations = []
    for n in (1, 2):
        profile = RSI.open(directory)
        if profile.active(target) != snapshots[-1]:
            raise RuntimeError("the serving selector changed before the comparison")
        with owner.reserve(
            evaluations=ADOPTION.evaluations, compute_units=ADOPTION.compute_units
        ) as reservation:
            study = profile.improve(
                target=target,
                run_id=f"selector-generation-{n}",
                objective=Objective(maximize="utility", minimum_effect=0.05),
                evaluator=utility,
                development_cases=stages[f"dev-{n}"],
                qualification_cases=stages[f"qual-{n}"],
                verification_cases=stages[f"verify-{n}"],
                budget=ADOPTION,
                adoption="automatic_if_qualified",
                scorer_id=SCORER,
                transfer=False,
                search="random",
                seed=n + 2,
            )
            reservation.settle(**{k: v for k, v in study.resource_usage.items() if k != "seconds"})
        active = RSI.open(directory).active(target)
        if (
            not study.adopted
            or not study.native_root
            or study.verification["verification_mode"] != "disjoint"
            or study.recursion["selector"] != snapshots[-1]
            or active != study.active
            or active in snapshots
        ):
            raise RuntimeError(
                f"generation {n} lacks a distinct verified adoption ({study.disposition})"
            )
        snapshots.append(active)
        generations.append(
            {
                "run_id": study.run_id,
                "native_root": study.native_root,
                "decision": study.disposition,
                "prior": study.recursion["selector"].to_dict(),
                "active": active.to_dict(),
                "verification_mode": study.verification["verification_mode"],
                "qualification_per_probe": study.improvements["qualification"]["metrics"][
                    "utility"
                ].to_dict(),
                "usage": study.resource_usage.to_dict(),
                "cumulative_usage": owner.usage,
            }
        )

    # Freeze every comparison before computing even the first final outcome.
    for name in final:
        audit.seal(name, candidates=[digest(config) for config in snapshots], scorer=SCORER)
    checks = owner.child("final")
    panels = {}
    for name, cases in final.items():
        audit.expose(name, "fixed-comparison", purpose="audit")
        panels[name] = _panel(cases, snapshots, checks.child(name))

    # Credit only the mixed tasks. Charge the entire final comparison in each
    # alternative, including reference probes and the three diagnostic cohorts.
    for label, row in zip(("first", "second"), generations, strict=True):
        gross = panels["mixed"][f"{label}_vs_initial"]["total"]
        cumulative = _price(row["cumulative_usage"])
        row.update(
            gross_mixed_gain=gross,
            cumulative_adoption_cost=cumulative,
            net_vs_initial=gross - cumulative - _price(checks.usage),
            net_after_all_work=gross - _price(owner.usage),
            net_after_all_work_at_double_price=gross - 2 * _price(owner.usage),
        )
    report = {
        "scope": "Deliberately favorable synthetic fixture. Results describe these fixed cases only.",
        "target": target.name,
        "initial": snapshots[0].to_dict(),
        "generations": generations,
        "panels": panels,
        "evidence": audit.to_dict(),
        "quality_points_per_evaluation_and_per_compute_unit": PRICE,
        "final_usage": checks.usage,
        "total_usage": owner.usage,
    }
    (directory / "comparison.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    directory = parser.parse_args().data_dir
    report = run(directory)
    summary = {k: v for k, v in report.items() if k not in ("panels", "evidence")}
    summary["mixed_gains_lost"] = report["panels"]["mixed"]["gains_lost"]
    summary["details"] = str(directory / "comparison.json")
    print(json.dumps(summary, indent=2))
