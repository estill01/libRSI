"""Matched-effort comparison of development policies on independently sealed samples."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from functools import partial
from statistics import fmean
from typing import Any

from librsi.experimental import EvidenceLedger, paired_effect
from librsi.identity import FrozenMap, canonical_json, digest
from librsi.reasoning.dspy import DSPyProposer, Feedback, dspy_environment, dspy_program, optimize
from librsi.reasoning.inference import Messages, Model, Reply
from librsi.reasoning.jaz import Explorer, JAZProposer
from librsi.recursion import SelectorProblem, optimize_selector
from librsi.representations import Procedure
from librsi.resources import Budget, Ledger
from librsi.search import SearchContext, Strategy, search, selector_defaults

from .workloads import MAX, SPACE, VERSION, Workload, calibration

ARMS = (
    "original",
    "established",
    "fixed",
    "evolution",
    "heuristic",
    "jaz",
    "dspy",
    "dspy-gepa",
    "adaptive",
    "recursive",
    "masked-transfer",
    "recursive-transfer",
)
EFFORT = 64
MAINTENANCE = 15
MINIMUM = 0.015
RECURSIVE = ("recursive", "masked-transfer", "recursive-transfer")
TRANSFER = ("masked-transfer", "recursive-transfer")


def spent(account: Ledger) -> int:
    usage = account.usage
    return int(usage["evaluations"] + usage["model_calls"])


def _next(history: dict[int, float]) -> int:
    """A fixed offline reasoning policy shared by three execution paths."""
    for x in (128, 64, 192, 255, 32):
        if x not in history:
            return x
    best = max(history, key=history.__getitem__)
    candidates = set(range(1, MAX + 1)) - history.keys()
    # Bisect the largest unsampled intervals, favoring regions near the best.
    return max(
        candidates, key=lambda x: (min(abs(x - v) for v in history) / (1 + abs(best - x) / 30), -x)
    )


class Heuristic:
    def propose(self, context: SearchContext) -> dict[str, int]:
        return {"x": _next({trial.config["x"]: trial.scores[0] for trial in context.trials})}


def _proposal(messages: Messages, *, jaz: bool) -> Reply:
    prompt = messages[-1]["content"]
    task = json.loads(prompt)["task"] if jaz else prompt.splitlines()[1]
    history = json.loads(task)["history"]
    x = _next({row["config"]["x"]: row["scores"][0] for row in history})
    config = {"config": {"x": x}}
    result = {"op": "finish", "proposal": config} if jaz else {"result": canonical_json(config)}
    return Reply(canonical_json(result), cost_usd=0.0)


def _calibrate(account: Ledger, seed: int, arm: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Train on three source tasks. No selected target or protected samples enter here."""
    selector = selector_defaults()
    if arm not in RECURSIVE:
        return selector, {}
    owner = account.child("selector")
    probes = []

    def measure(index: int, config: Mapping[str, Any]) -> tuple[float, ...]:
        scores = calibration(index, seed, config["x"])
        probes.append([index, config["x"], scores[0]])
        return scores

    problems = [
        SelectorProblem(
            f"{VERSION}:source:{seed}:{index}",
            SPACE,
            partial(measure, index),
            (0.0,),
            trials=5,
            seed=seed + index,
        )
        for index in range(3)
    ]
    study = optimize_selector(
        problems[:1], problems[1:], ledger=owner.child("development", Budget(37)), seed=seed
    )
    selector = study.selector.to_dict()
    record: dict[str, Any] = {
        "probes": probes,
        "stop": study.stop_reason,
        "levels": [level.to_dict() for level in study.levels],
        "downstream_gain": study.cumulative_gain,
        "source": [problem.name for problem in problems],
    }
    if arm in TRANSFER:
        source = search(
            SPACE,
            lambda point: calibration(3, seed, point["x"]),
            ledger=owner.child("history"),
            max_trials=6,
            seed=seed + 3,
            selector=selector,
            baseline=(0.0,),
        )
        record["source"].append(f"{VERSION}:source:{seed}:3")
        record["history"] = [t.to_dict() for t in source.trials]
        if arm == "recursive-transfer":
            selector = source.selector
    record.update(cost=spent(owner), revision=digest(selector))
    return selector, record


def _instruction(x: int) -> str:
    return f"Return the integer at setting={x}."


def _setting(text: str) -> int:
    match = re.search(r"setting=(\d+)", text)
    if not match:
        raise ValueError("missing setting")
    return int(match[1])


class Trial:
    """Execute a single arm. Search callbacks receive only development means."""

    def __init__(self, workload: Workload, arm: str) -> None:
        if arm not in ARMS:
            raise ValueError("unknown comparison arm")
        self.w = workload
        self.arm = arm
        limit = EFFORT + (MAINTENANCE if workload.family == "drift" else 0)
        self.ledger = Ledger(Budget(evaluations=limit, model_calls=limit))
        self.splits = EvidenceLedger()
        self.cohorts = {
            stage: self.splits.reserve(
                stage,
                workload.samples(stage),
                protected=stage not in {"development", "replacement"},
            )
            for stage in workload.stages
        }
        self.trace: list[dict[str, Any]] = []
        self.design: dict[str, Any] = {}
        self.discovery: dict[str, Any] = {}

    def _measure(self, x: int, stage: str, *, prepaid: bool = False) -> list[float]:
        owner = self.ledger.child(stage)
        if not prepaid:
            owner.charge(evaluations=1)
        return self.w.scores(x, stage, owner)

    def _evaluate(self, config: Mapping[str, Any]) -> tuple[float, ...]:
        score = fmean(self._measure(config["x"], "development", prepaid=True))
        self.trace.append(
            dict(
                x=config["x"],
                mean=score,
                effort=spent(self.ledger),
                seconds=self.ledger.usage["seconds"],
            )
        )
        return (score,)

    def _gepa(self, available: int) -> int:
        def emit(messages: Messages) -> Reply:
            return Reply(
                canonical_json({"result": str(_setting(messages[0]["content"]))}), cost_usd=0.0
            )

        environment = dspy_environment(Model("offline-program-v1", emit))

        def evaluate(program: Procedure, case: FrozenMap, ledger: Ledger) -> Feedback:
            x = int(
                program.run({"task": case["task"]}, environment=environment, ledger=ledger)[
                    "result"
                ]
            )
            return Feedback(self._evaluate({"x": x})[0], {"x": x})

        history: dict[int, float] = {}

        def reflect(messages: Messages) -> Reply:
            for row in json.loads(messages[-1]["content"])["feedback"]["program"]:
                history[row["details"]["x"]] = row["score"]
            text = canonical_json({"config": {"instructions": _instruction(_next(history))}})
            return Reply(text, cost_usd=0.0)

        # A single development batch costs one evaluation and the DSPy call.
        # GEPA may use three batches plus one reflection per round.
        price = self.w.batch_cost + 1
        rounds = (available - price) // (3 * price + 1)
        result = optimize(
            dspy_program("proposal", _instruction(0)),
            [{"task": "setting"}],
            evaluate,
            ledger=self.ledger.child("search"),
            reflection=Model("offline-reflector-v1", reflect),
            rounds=rounds,
            seed=self.w.seed,
        )
        self.design = {
            "rounds": rounds,
            "trace": result.trace.root,
            "best": result.best.root,
            "reflections": len(result.trace.value["attempts"]),
        }
        return _setting(result.best.config["instructions"])

    def _established(self, available: int) -> int:
        from scipy.optimize import differential_evolution  # type: ignore[import-untyped]

        def evaluate(point: Any) -> float:
            self.ledger.child("search").charge(evaluations=1)
            return -self._evaluate({"x": int(point[0])})[0]

        population = 7
        count = available // (self.w.batch_cost * population)
        result = differential_evolution(
            evaluate,
            [(1, MAX)],
            seed=self.w.seed,
            popsize=population,
            polish=False,
            integrality=[True],
            maxiter=count - 1,
        )
        self.design = {"iterations": result.nit, "evaluations": result.nfev}
        return int(result.x[0])

    def _develop(self, baseline: float) -> int:
        if self.arm == "original":
            return 0
        selector, self.discovery = _calibrate(self.ledger, self.w.seed, self.arm)
        # Freeze the reference and candidate assessment costs before search.
        available = EFFORT - spent(self.ledger) - 6 * self.w.batch_cost
        if self.arm == "established":
            return self._established(available)
        if self.arm == "dspy-gepa":
            return self._gepa(available)
        overrides: dict[str, Strategy] = {
            "heuristic": Heuristic(),
            "jaz": JAZProposer(Explorer(Model("offline-jaz-v1", partial(_proposal, jaz=True)))),
            "dspy": DSPyProposer(
                dspy_program("suggest", "Return a new proposal."),
                Model("offline-dspy-v1", partial(_proposal, jaz=False)),
            ),
        }
        method = (
            "adaptive" if self.arm in RECURSIVE else "random" if self.arm == "fixed" else self.arm
        )
        model_cost = int(self.arm in ("jaz", "dspy"))
        result = search(
            SPACE,
            self._evaluate,
            ledger=self.ledger.child("search"),
            strategy=method,
            strategies={method: overrides[method]} if method in overrides else {},
            max_trials=available // (self.w.batch_cost + model_cost),
            seed=self.w.seed,
            selector=selector,
            baseline=(baseline,),
            exclude=[{"x": 0}],
        )
        self.design = {"stop": result.stop_reason, "selector": digest(result.selector)}
        for row, trial in zip(self.trace, result.trials, strict=True):
            row["method"] = trial.strategy
            row["prior"] = trial.forecast.get("prior_weight", 0.0)
            row["probability"] = trial.forecast.get("success_probability")
            if trial.provenance:
                row["source"] = digest(trial.provenance)
        return result.best.config["x"] if result.best else 0

    def _compare(self, stage: str, prior: int, candidate: int) -> dict[str, Any]:
        candidates = sorted({str(prior), str(candidate)})
        binding = self.splits.seal(
            stage, candidates=candidates, scorer=f"{VERSION}:{self.w.family}"
        )
        self.splits.expose(stage, "independent-scorer", purpose="assessment")
        before = self._measure(prior, stage)
        after = before if candidate == prior else self._measure(candidate, stage)
        return dict(binding=binding, prior=before, candidate=after)

    def _maintain(self, incumbent: int) -> dict[str, Any]:
        monitor = self._compare("monitor", incumbent, incumbent)
        detected = fmean(monitor["prior"]) < 0.65
        replacement = incumbent
        measurements = []
        prior = None
        if detected and self.arm != "original":
            self.splits.expose("replacement", "maintenance", purpose="development")
            prior = fmean(self._measure(incumbent, "replacement"))
            result = search(
                SPACE,
                lambda c: (fmean(self._measure(c["x"], "replacement", prepaid=True)),),
                ledger=self.ledger.child("maintenance"),
                exclude=[{"x": incumbent}],
                baseline=(prior,),
                max_trials=7,
                seed=self.w.seed,
            )
            measurements = [(trial.config["x"], trial.scores[0]) for trial in result.trials]
            if result.best and result.best.scores[0] >= prior + MINIMUM:
                replacement = result.best.config["x"]
        validation = self._compare("revalidation", incumbent, replacement)
        verification = self._compare("reverification", incumbent, replacement)
        retained = (
            replacement
            if effect(validation)["lower"] >= MINIMUM and effect(verification)["mean"] >= 0
            else incumbent
        )
        future = self._compare("future", incumbent, replacement)
        return dict(
            monitor=monitor,
            detected=detected,
            replacement=replacement,
            search=measurements,
            development_reference=prior,
            retained=retained,
            verification=verification,
            validation=validation,
            qualification=future,
        )

    def run(self) -> dict[str, Any]:
        self.splits.expose("development", self.arm, purpose="development")
        baseline = self._measure(0, "development")
        selected = self._develop(fmean(baseline))
        selected_mean = next((t["mean"] for t in self.trace if t["x"] == selected), fmean(baseline))
        validation = self._compare("validation", 0, selected)
        passed = (
            selected_mean - fmean(baseline) >= MINIMUM and effect(validation)["lower"] >= MINIMUM
        )
        verification = self._compare("verification", 0, selected)
        retained = selected if passed and effect(verification)["mean"] >= 0 else 0
        qualification = self._compare("qualification", 0, selected)
        if spent(self.ledger) > EFFORT:
            raise RuntimeError("search exceeded the predeclared combined budget")
        initial_effort = spent(self.ledger)
        maintenance = self._maintain(retained) if self.w.family == "drift" else None
        if spent(self.ledger) - initial_effort > MAINTENANCE:
            raise RuntimeError("maintenance exceeded its predeclared budget")
        return dict(
            family=self.w.family,
            seed=self.w.seed,
            arm=self.arm,
            cohorts=self.cohorts,
            evidence=self.splits.to_dict()["root"],
            baseline=baseline,
            trace=self.trace,
            design=self.design,
            discovery=self.discovery,
            selected=selected,
            validation=validation,
            verification=verification,
            qualification=qualification,
            retained=retained,
            maintenance=maintenance,
            initial_effort=initial_effort,
            usage={**self.ledger.usage, "tokens": None, "memory_mb": None},
        )


def effect(stage: dict[str, Any]) -> dict[str, Any]:
    return paired_effect(
        [b - a for a, b in zip(stage["prior"], stage["candidate"], strict=True)]
    ).to_dict()
