"""Two operator-owned, metered programs for the registered improvement service.

These deterministic stand-ins exercise the native program adapters offline.
Their token counts and prices are illustrative invoices, with no external spend.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from statistics import median_low
from typing import Any

from librsi.autonomous import Budget, Objective, Target
from librsi.distributed import (
    Experiment,
    ExperimentQueue,
    RemoteCoordinator,
    Worker,
    handle_worker,
    run_one,
)
from librsi.identity import canonical_json, digest
from librsi.reasoning.dspy import dspy_environment, dspy_program
from librsi.reasoning.inference import Messages, Model, Reply
from librsi.reasoning.jaz import Explorer, jaz_environment, jaz_program
from librsi.resources import Ledger
from librsi.search import Proposal, SearchContext, Space
from librsi.service import ImprovementBinding, LibRSIService, ServiceLimits

_STOCK = tuple(f"Bake {n} extra loaves." for n in range(11))
_SORT = tuple(f"Recover scores at or above {10 * n}." for n in range(11))
_PRICE = 0.002
_TOKENS = 5


def _baker(messages: Messages) -> Reply:
    """JAZ sees the order count and a candidate instruction, never actual demand."""
    request = json.loads(json.loads(messages[-1]["content"])["task"])
    loaves = int(request["task"]) + _STOCK.index(request["instructions"])
    command = {"op": "finish", "proposal": {"loaves": loaves}}
    return Reply(canonical_json(command), tokens=_TOKENS, cost_usd=_PRICE)


def _sorter(messages: Messages) -> Reply:
    """Read DSPy's JSONAdapter prompt for a single task field."""
    policy = messages[0]["content"].splitlines()[-1].strip()
    score = int(messages[-1]["content"].split("[[ ## task ## ]]\n", 1)[1].splitlines()[0])
    result = "recover" if score >= 10 * _SORT.index(policy) else "reject"
    return Reply(canonical_json({"result": result}), tokens=_TOKENS, cost_usd=_PRICE)


def _estimate(job: Experiment, ledger: Ledger) -> dict[str, int]:
    """Return an index into an owner-defined menu using only development signals."""
    ledger.charge(compute_units=1)
    signals = job.inputs["signals"]
    if job.capability == "median-shortfall-v1":
        return {"index": median_low(signals)}
    if job.capability == "clean-cutoff-v1":
        return {"index": max(signals) // 10 + 1}
    raise ValueError("unknown development statistic")


@dataclass(frozen=True)
class DevelopmentRule:
    """A consumer search extension with a fenced, replayable experiment."""

    path: Path
    job: Experiment
    menu: tuple[str, ...]

    def propose(self, context: SearchContext) -> Proposal | None:
        job = self.job
        if any(t.strategy == job.capability for t in context.trials):
            return None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        queue = ExperimentQueue(self.path)
        queue.start(job.investigation, job.budget)
        queue.submit(job)
        worker = Worker(
            job.investigation,
            job.environment,
            (job.capability,),
            investigations=(job.investigation,),
        )

        def request(message: dict[str, Any]) -> dict[str, Any]:
            # An in-process JSON round trip stands in for authenticated transport.
            response = handle_worker(queue, worker, json.loads(canonical_json(message)))
            return json.loads(canonical_json(response))

        if queue.inspect(job.root)["status"] == "ready":
            # Bound one development computation before dispatch. The queue
            # independently accounts for the worker attempt and its receipt.
            context.ledger.charge(compute_units=1)
            run_one(RemoteCoordinator(request), worker, {job.capability: _estimate})
        report = queue.inspect(job.root)
        if report["status"] != "succeeded":
            return None
        attempt = report["attempts"][-1]
        output = attempt["outcome"]["output"]
        index = output.get("index")
        if set(output) != {"index"} or type(index) is not int or not 0 <= index < len(self.menu):
            raise ValueError("worker supplied an unknown policy")
        return Proposal(
            {"instructions": self.menu[index]},
            provenance={"experiment": job.root, "receipt": attempt["receipt"]},
        )


def _strategy(
    directory: Path, target: Target, capability: str, signals: list[int], menu: tuple[str, ...]
) -> dict[str, DevelopmentRule]:
    investigation = digest([target.root, capability, signals])
    job = Experiment(
        investigation,
        "estimate",
        capability,
        target.root,
        {"signals": signals},
        budget=Budget(evaluations=1, compute_units=1, model_calls=0, tokens=0, max_cost_usd=0),
        max_attempts=1,
    )
    return {capability: DevelopmentRule(directory / "proposals.sqlite", job, menu)}


def _budget(units_per_sample: int) -> Budget:
    # One baseline and three challengers on three development cases, then
    # baseline and finalist on two validation and two qualification cases.
    samples = 4 * 3 + 2 * (2 + 2)
    return Budget(
        evaluations=8,
        model_calls=samples,
        tokens=samples * _TOKENS,
        max_cost_usd=samples * _PRICE,
        compute_units=samples * units_per_sample + 1,
    )


def bakery(directory: Path) -> ImprovementBinding:
    """Minimize unsold loaves plus missed sales under uncertain walk-in demand."""
    model = Model("bakery-v1", _baker, max_tokens=_TOKENS, max_cost_usd=_PRICE)
    program = jaz_program(
        "bakery",
        _STOCK[0],
        parameters=Space({"instructions": _STOCK}).to_dict(),
        model_id=model.model_id,
    )
    target = Target.procedure(program, environment=jaz_environment(Explorer(model, max_turns=1)))
    development: list[dict[str, str | int]] = [
        {"task": "10", "demand": 12},
        {"task": "13", "demand": 15},
        {"task": "18", "demand": 22},
    ]
    signals = [int(c["demand"]) - int(c["task"]) for c in development]

    def score(output, case):
        proposal = json.loads(output["result"])
        if (
            not isinstance(proposal, dict)
            or set(proposal) != {"loaves"}
            or type(proposal["loaves"]) is not int
            or proposal["loaves"] < 0
        ):
            raise ValueError("expected a loaf count")
        return {"mismatch": abs(proposal["loaves"] - case["demand"])}

    return ImprovementBinding(
        name=target.name,
        target=target,
        objective="minimize mismatch",
        evaluator=score,
        development_cases=development,
        validation_cases=[{"task": "20", "demand": 22}, {"task": "14", "demand": 16}],
        qualification_cases=[{"task": "11", "demand": 13}, {"task": "17", "demand": 19}],
        strategies=_strategy(directory, target, "median-shortfall-v1", signals, _STOCK),
        budget=_budget(3),
        cost_per_sample_usd=_PRICE,
        model_calls_per_sample=1,
    )


def recycling(directory: Path) -> ImprovementBinding:
    """Recover more material while forbidding any contaminated item in the batch."""
    model = Model("sorter-v1", _sorter, max_tokens=_TOKENS, max_cost_usd=_PRICE)
    program = dspy_program(
        "recycling",
        _SORT[-1],
        parameters=Space({"instructions": _SORT}).to_dict(),
        model_id=model.model_id,
    )
    target = Target.procedure(program, environment=dspy_environment(model))
    development: list[dict[str, str | bool]] = [
        {"task": "49", "clean": False},
        {"task": "52", "clean": True},
        {"task": "58", "clean": True},
    ]
    signals = [int(c["task"]) for c in development if not c["clean"]]

    def score(output, case):
        if output["result"] not in ("recover", "reject"):
            raise ValueError("unknown sorting decision")
        selected = output["result"] == "recover"
        return {
            "recovered": int(selected and case["clean"]),
            "contaminants": int(selected and not case["clean"]),
        }

    return ImprovementBinding(
        name=target.name,
        target=target,
        objective=Objective(maximize="recovered", constraints=("contaminants == 0",)),
        evaluator=score,
        development_cases=development,
        validation_cases=[{"task": "53", "clean": True}, {"task": "54", "clean": True}],
        qualification_cases=[{"task": "55", "clean": True}, {"task": "56", "clean": True}],
        strategies=_strategy(directory, target, "clean-cutoff-v1", signals, _SORT),
        budget=_budget(2),
        cost_per_sample_usd=_PRICE,
        model_calls_per_sample=1,
    )


def service(*, data_directory: str, limits: ServiceLimits) -> LibRSIService:
    """Load only at trusted process startup via --factory examples.provider_binding:service."""
    directory = Path(data_directory)
    return LibRSIService.local(
        directory,
        limits=limits,
        improvement_bindings=(bakery(directory), recycling(directory)),
    )
