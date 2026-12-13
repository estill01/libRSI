"""Replay matched, synthetic comparisons of six spending rules and two baselines.

Only development measurements, predeclared route prices and estimates, and the
direct qualification decision can affect the next action. Independent final
audits and the simulator's ground truth are for reporting only.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from random import Random
from statistics import fmean
from typing import Any

from librsi.experimental import paired_effect
from librsi.identity import canonical_json, digest
from librsi.sessions.policies import Policy
from librsi.sessions.store import SessionStore

type Row = dict[str, Any]
VERSION = "matched-session-policies-v1"
FAMILIES = ("saturating", "deceptive", "noisy", "late", "shift", "null")
BASELINES = ("fixed-order", "adaptive")
ARMS = (*BASELINES, "budget", "target", "least-cost", "economic", "continuous", "plateau")
SEEDS = 16
TARGET = 0.10
MATERIAL = 0.02
CAP = 100
AUDIT = 10
SLOTS = 14
CASES = 32
CADENCE = 60
HORIZON = SLOTS * CADENCE
DEFAULT_PATH = Path("docs/benchmarks/session-policies")


def _policy(arm: str) -> Policy:
    return Policy(
        on_target="stop" if arm in {"target", "least-cost"} else "continue",
        least_cost=arm == "least-cost",
        economic=arm == "economic",
        periods=3,
        uses_per_period=100,
        dollars_per_unit=1.0,
        risk=0.10,
        increment=8.0 if arm == "plateau" else None,
        min_gain=MATERIAL if arm == "plateau" else None,
    )


def plan(repeats: int = SEEDS) -> Row:
    if type(repeats) is not int or repeats < 2:
        raise ValueError("at least two independent paired seeds required")
    return {
        "version": VERSION,
        "families": list(FAMILIES),
        "seeds": list(range(1, repeats + 1)),
        "policies": {name: _policy(name).to_dict() for name in ARMS},
        "target": TARGET,
        "material": MATERIAL,
        "cap": CAP,
        "audit_cost": AUDIT,
        "cases": CASES,
        "opportunities": SLOTS,
        "cadence": CADENCE,
        "horizon": HORIZON,
        "currency": "simulated USD",
        "scoring": "paired normal utility deltas, Bonferroni per run, distinct final audit",
    }


@dataclass(frozen=True)
class Problem:
    family: str
    seed: int

    def rng(self, *parts: Any) -> Random:
        return Random(digest([VERSION, self.family, self.seed, *parts]))

    def period(self, time: int) -> int:
        return int(self.family == "shift" and time >= 4 * CADENCE)

    def truth(self, x: int, period: int) -> float:
        """Latent gain in utility units. Zero is the original system."""
        if not x:
            return 0.0
        shift = self.rng("population").uniform(-0.012, 0.012)
        if self.family == "saturating":
            score = 0.17 * (1 - math.exp(-x / 2.5))
        elif self.family == "noisy":
            score = 0.128 - 0.0009 * (x - 8) ** 2
        elif self.family == "deceptive":
            score = 0.19 - 0.020 * abs(3 - x)
        elif self.family == "late":
            score = 0.06 * (1 - math.exp(-x / 2)) + 0.12 * (x >= 12)
        elif self.family == "shift":
            score = 0.16 - 0.017 * abs((12 if period else 3) - x)
        else:
            score = -0.015
        return score + shift

    def fails(self, x: int) -> bool:
        return self.rng("provider", x).random() < 0.12

    def proxy(self, x: int, period: int) -> float:
        gain = self.truth(x, period)
        if self.family == "deceptive":
            gain = 0.2 - gain
        return self.rng("development", period, x).gauss(gain, self.width)

    @property
    def width(self) -> float:
        return 0.04 if self.family == "noisy" else 0.002

    def direct(
        self, x: int, previous: int, period: int, cohort: str, *, final: bool = False
    ) -> Row:
        """Only the sealed challenger, original and incumbent share this panel."""

        def sample(point: int) -> list[float]:
            if point == 0:
                return [0.0] * CASES
            rng = self.rng(cohort, point)
            mean = self.truth(point, period)
            sd = 0.12 if self.family == "noisy" else 0.018
            return [rng.gauss(mean, sd) for _ in range(CASES)]

        candidate, incumbent = sample(x), sample(previous)
        contrasts = [v - u for v, u in zip(candidate, incumbent, strict=True)]
        original = paired_effect(
            candidate, comparisons=1 if final else 2, looks=1 if final else SLOTS
        )
        return {
            "cohort": cohort,
            "gain": original.mean,
            "lower": original.lower,
            "upper": original.upper,
            "against_incumbent": None
            if final
            else paired_effect(contrasts, comparisons=2, looks=SLOTS).lower,
            "alpha": original.alpha,
            "sample_root": digest([candidate, incumbent]),
        }


def _price(x: int) -> int:
    return 8 if x % 2 else 12


def _menu(arm: str, remaining: list[int], history: list[Row], available: float) -> list[Row]:
    """Common prior estimates ignore the simulator's ground truth and unopened data."""
    if arm == "fixed-order":
        order = sorted(remaining)
    elif arm == "adaptive":
        best = max(
            history, key=lambda r: r["development"] if not r["failed"] else -math.inf, default=None
        )
        anchor = SLOTS // 2 if best is None else best["x"]
        order = sorted(remaining, key=lambda x: (abs(x - anchor), x))
    else:
        # Explore both price classes without choosing from private outcomes.
        order = sorted(remaining, key=lambda x: (x - 4) % SLOTS)
    current = history[-1]["gain"] if history else 0
    return [
        {
            "x": x,
            "method": "local" if x % 2 else "global",
            "funded": _price(x) <= available,
            "cost": _price(x),
            "probability": 0.55 if x % 2 else 0.65,
            "expected_gain": (0.55 if x % 2 else 0.65) * max(0, 0.18 - current),
        }
        for x in order
    ]


def _lease(store: SessionStore, scheduled: bool) -> str | None:
    if not scheduled:
        return None
    slot = store.claim_due("run", worker="simulator", ttl=50)
    if slot is None:
        raise RuntimeError("expected a due work slot")
    return slot["token"]


def _begin(
    problem: Problem,
    store: SessionStore,
    stage: str,
    x: int,
    previous: int,
    period: int,
    price: int,
    lease: str | None,
) -> Row:
    # Persist the seal before examining any independent score.
    seal = digest([VERSION, problem.family, problem.seed, stage, x, previous, period, CASES])
    store.reserve(
        "run",
        stage,
        {"dollars": price},
        stage="audit" if stage == "audit" else "confirmation",
        final=stage == "audit",
        request={"seal": seal},
        lease=lease,
        evidence=[stage],
    )
    if not store.dispatch("run", stage, lease=lease):
        raise RuntimeError("duplicate simulated charge")
    return {"seal": seal, "cost": price}


def trial(problem: Problem, arm: str) -> Row:
    policy = _policy(arm)
    scheduled = arm == "continuous"
    history: list[Row] = []
    remaining = list(range(1, SLOTS + 1))
    first = None
    best_dev = 0.0
    incumbent = period = clock = 0
    with SessionStore(":memory:", clock=lambda: clock) as store:
        store.create(
            "run",
            target="simulator",
            binding=digest([VERSION, problem.family, problem.seed, arm]),
            state={},
            caps={"dollars": CAP},
            mandatory={"dollars": AUDIT},
            cadence=CADENCE if scheduled else None,
            start_at=0 if scheduled else None,
            expires_at=HORIZON + CADENCE,
        )
        while True:
            if scheduled:
                clock = len(history) * CADENCE
            if period != problem.period(clock):
                period = problem.period(clock)
                incumbent, best_dev = 0, 0.0
            room = store.load("run")["available"]["dollars"]
            # Shift the estimation window, never the lifetime grant or invoice.
            current = [r for r in history if r["distribution"] == str(period)]
            options = _menu(arm, remaining, current, room)
            decision = policy.decide(current, options)
            if decision["choice"] is None:
                break
            selected = options[decision["choice"]]
            x, cost = selected["x"], selected["cost"]
            remaining.remove(x)
            stage = f"confirm-{x}"
            lease = _lease(store, scheduled)
            row = _begin(problem, store, stage, x, incumbent, period, cost, lease)
            row["previous"] = incumbent
            prediction = decision["forecast"]
            if prediction["increment"] != cost:
                prediction = policy.preview(current, [cost], remaining=room)[0]["forecast"]
            failure = problem.fails(x)
            development = None if failure else problem.proxy(x, period)
            measured = None if failure else problem.direct(x, incumbent, period, stage)
            qualified = (
                measured is not None and measured["lower"] > 0 and measured["against_incumbent"] > 0
            )
            target = qualified and measured is not None and measured["lower"] >= TARGET
            # Never trade a confirmed floor for a less certain improvement.
            if qualified and (not decision["target_met"] or target):
                incumbent = x
            change = max(0.0, (development or 0) - best_dev)
            best_dev += change
            lo, hi = prediction["lower"], prediction["upper"]
            row.update(
                x=x,
                start=clock,
                elapsed=cost,
                method=selected["method"],
                distribution=str(period),
                development=development,
                gain=best_dev,
                uncertainty=problem.width,
                failed=failure,
                successful=qualified,
                target_met=target,
                incumbent=incumbent,
                direct=measured,
                confirmed_gain=measured["gain"] if measured and qualified else None,
                forecast={
                    "lower": lo,
                    "upper": hi,
                    "reason": prediction["reason"],
                    "covered": None if lo is None else lo <= change <= hi,
                },
            )
            history.append(row)
            clock += cost
            store.settle(
                "run", stage, {"dollars": cost}, result={"row": digest(row)}, failed=failure
            )
            if lease:
                store.finish("run", lease)
            if first is None and target:
                first = {"cost": store.load("run")["spent"]["dollars"], "seconds": clock}
        # No feedback from the horizon sample goes to the policy.
        clock = HORIZON
        lease = _lease(store, scheduled)
        end = problem.period(clock)
        audit = _begin(problem, store, "audit", incumbent, 0, end, AUDIT, lease)
        audit.update(problem.direct(incumbent, 0, end, "audit", final=True), x=incumbent)
        store.settle("run", "audit", {"dollars": AUDIT}, result={"audit": digest(audit)})
        if lease:
            store.finish("run", lease)
        balance = store.load("run")
    truth = problem.truth(incumbent, end)
    oracle = max(problem.truth(x, end) for x in range(SLOTS + 1) if not x or not problem.fails(x))
    early = any(
        o["funded"]
        and not problem.fails(o["x"])
        and problem.truth(o["x"], period) > problem.truth(incumbent, period) + MATERIAL
        for o in options
    )
    # Evaluate decisions against latent truth only after the run has stopped.
    false = missed = undecided = 0
    for row in history:
        evidence = row["direct"]
        if evidence is not None:
            truth_at_decision = problem.truth(row["x"], int(row["distribution"]))
            false += int(row["target_met"] and truth_at_decision < TARGET)
            missed += int(evidence["upper"] < TARGET <= truth_at_decision)
            undecided += int(evidence["lower"] < TARGET <= evidence["upper"])
    return {
        "family": problem.family,
        "seed": problem.seed,
        "arm": arm,
        "attempts": history,
        "cost": balance["spent"]["dollars"],
        "remaining": balance["remaining"]["dollars"],
        "first": first,
        "censored": first is None,
        "stop": decision["reason"],
        "audit": audit,
        "audited_target": audit["lower"] >= TARGET,
        "final_truth": truth,
        "lost_gain": oracle - truth,
        "false_target_decisions": false,
        "false_rejections": missed,
        "inconclusive": undecided,
        "premature": early and first is None,
        "material_option_left": early,
    }


def _rate(items: Sequence[bool]) -> float | None:
    return fmean(items) if items else None


def _metrics(row: Row) -> Row:
    first = row["first"]
    return {
        "cost": row["cost"],
        "attained": int(not row["censored"]),
        "audited_target": int(row["audited_target"]),
        "audit_gain": row["audit"]["gain"],
        "lost_gain": row["lost_gain"],
        "premature": int(row["premature"]),
        "false_targets": row["false_target_decisions"],
        "false_rejections": row["false_rejections"],
        "inconclusive": row["inconclusive"],
        # Fixed penalties for censored runs keep comparisons unconditional.
        "cost_to_hit_or_cap": CAP if first is None else first["cost"],
        "time_to_hit_or_horizon": HORIZON if first is None else first["seconds"],
    }


def _aggregate(rows: list[Row]) -> Row:
    attempts = [step for row in rows for step in row["attempts"]]
    covered = [
        step["forecast"]["covered"] for step in attempts if step["forecast"]["covered"] is not None
    ]
    direct = []
    for row in rows:
        problem = Problem(row["family"], row["seed"])
        for step in row["attempts"]:
            observed = step["direct"]
            if observed is not None:
                actual = problem.truth(step["x"], int(step["distribution"]))
                direct.append(observed["lower"] <= actual <= observed["upper"])
    return {
        **{key: fmean(_metrics(row)[key] for row in rows) for key in _metrics(rows[0])},
        "runs": len(rows),
        "attempts": len(attempts),
        "failures": sum(r["failed"] for r in attempts),
        "failed_spend": sum(r["cost"] for r in attempts if r["failed"]),
        "censored_runs": sum(r["censored"] for r in rows),
        "audit_coverage": _rate(
            [r["audit"]["lower"] <= r["final_truth"] <= r["audit"]["upper"] for r in rows]
        ),
        "direct_coverage": _rate(direct),
        "forecast_coverage": _rate(covered),
        "forecast_count": len(covered),
        "abstentions": len(attempts) - len(covered),
    }


def _check_row(row: Row, *, replay: bool) -> None:
    problem = Problem(row["family"], row["seed"])
    track = row["attempts"]
    if (
        row["cost"] + row["remaining"] != CAP
        or row["remaining"] < 0
        or sum(step["cost"] for step in track) + AUDIT != row["cost"]
    ):
        raise ValueError("unreconciled invoice")
    if (
        len({s["x"] for s in track}) != len(track)
        or row["audit"]["cohort"] != "audit"
        or any(s["direct"] and s["direct"]["cohort"] != f"confirm-{s['x']}" for s in track)
    ):
        raise ValueError("reused or incorrect independent cohort")
    if replay and digest(row) != digest(trial(problem, row["arm"])):
        raise ValueError("policy or measurement drift during replay")


def summarize(study: Row, *, replay: bool = False) -> Row:
    design = study["plan"]
    seeds = design["seeds"]
    if design != plan(len(seeds)):
        raise ValueError("the study plan has changed")
    rows = study["runs"]
    by_key = {(r["arm"], r["family"], r["seed"]): r for r in rows}
    if len(by_key) != len(rows) or set(by_key) != set(product(ARMS, FAMILIES, seeds)):
        raise ValueError("missing or duplicate matched trial")
    for row in rows:
        _check_row(row, replay=replay)
    differences = {}
    for arm, baseline in product(ARMS[len(BASELINES) :], BASELINES):
        # A seed is one matched block containing all families and methods.
        values: dict[str, list[float]] = {}
        for seed in seeds:
            pairs = [
                (_metrics(by_key[arm, f, seed]), _metrics(by_key[baseline, f, seed]))
                for f in FAMILIES
            ]
            for key in pairs[0][0]:
                values.setdefault(key, []).append(fmean(a[key] - b[key] for a, b in pairs))
        differences[f"{arm} vs {baseline}"] = {
            key: paired_effect(seq).to_dict() for key, seq in values.items()
        }
    return {
        "runs": len(rows),
        "plan_root": digest(design),
        "differences": differences,
        "aggregate": {arm: _aggregate([r for r in rows if r["arm"] == arm]) for arm in ARMS},
        "families": {
            family: {arm: _aggregate([by_key[arm, family, seed] for seed in seeds]) for arm in ARMS}
            for family in FAMILIES
        },
    }


def run(repeats: int = SEEDS) -> Row:
    design = plan(repeats)
    return {
        "plan": design,
        "runs": [trial(Problem(f, s), a) for f, s, a in product(FAMILIES, design["seeds"], ARMS)],
    }


def write(study: Row, directory: Path) -> None:
    summary = summarize(study)
    data = gzip.compress(canonical_json(study).encode(), mtime=0)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "runs.json.gz").write_bytes(data)
    report = {"sha256": hashlib.sha256(data).hexdigest(), **summary}
    (directory / "summary.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")


def check(directory: Path, *, replay: bool = False) -> Row:
    data = (directory / "runs.json.gz").read_bytes()
    expected = json.loads((directory / "summary.json").read_bytes())
    if expected.pop("sha256") != hashlib.sha256(data).hexdigest():
        raise ValueError("retained run digest mismatch")
    summary = summarize(json.loads(gzip.decompress(data)), replay=replay)
    if summary != expected:
        raise ValueError("retained summary differs from measured runs")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_PATH)
    parser.add_argument(
        "--check", action="store_true", help="Replay all retained trials and verify aggregates"
    )
    args = parser.parse_args()
    if not args.check:
        write(run(), args.output)
    print(json.dumps(check(args.output, replay=args.check)["aggregate"], indent=2))
