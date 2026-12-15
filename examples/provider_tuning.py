"""Tune a sensor correction offline. Three sources propose and the host scores."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from librsi.distributed import (
    Evaluator,
    Experiment,
    ExperimentQueue,
    RemoteCoordinator,
    Worker,
    handle_worker,
    run_one,
)
from librsi.exchange.contracts import decode
from librsi.exchange.portable import Claim, Fact, Input, Knowledge, evaluate
from librsi.identity import canonical_json, digest
from librsi.reasoning.inference import Messages, Model, Reply
from librsi.resources import Budget, Ledger
from librsi.search import Proposal, SearchContext
from librsi.tuning import Case, Trial, prepare

# Each pair comes from a different sensor. Keep qualification out of every proposal.
DEVELOPMENT = ((10, 12), (20, 23), (30, 33), (40, 46))
QUALIFICATION = ((50, 53), (60, 63))
RESIDUALS = tuple(expected - reading for reading, expected in DEVELOPMENT)
SETTINGS = (1, 2, 3, 4, 5)


def correct(reading: int, *, setting: int = 1) -> int:
    return reading + setting


def suggest(messages: Messages) -> Reply:
    """Pick an available correction close to the smallest observed error."""
    prompt = json.loads(str(messages[-1]["content"]))
    low = min(prompt["residuals"])
    setting = min(prompt["settings"], key=lambda n: abs(n - low))
    return Reply(canonical_json({"setting": setting}), tokens=4, cost_usd=0.001)


OFFLINE = Model("low-error-v1", suggest, max_tokens=8, max_cost_usd=0.002)


def observation(value: int, definition: str) -> Fact:
    return Fact(
        value=value, unit="tick", definition=definition, revision="stand-v1", status="observed"
    )


RAW = observation(70, "Uncorrected reading on the calibration stand")
REFERENCE = observation(73, "Simultaneous reference reading on the calibration stand")
RULE = Knowledge(
    schema=1,
    version=1,
    package=None,
    inputs={
        name: Input(type="int", unit="tick", definition=fact.definition)
        for name, fact in {"raw": RAW, "reference": REFERENCE}.items()
    },
    nodes={"offset": ("sub", "reference", "raw"), "low": ("gt", "offset", 0)},
    claims=(
        Claim(id="correction", kind="effect", node="offset", statement="Offset in ticks"),
        Claim(id="underread", kind="requirement", node="low", statement="Sensor reads low"),
    ),
)


def midpoint(job: Experiment, ledger: Ledger) -> dict[str, int]:
    ledger.charge(compute_units=1)
    errors = job.inputs["residuals"]
    return {"setting": (min(errors) + max(errors)) // 2}


@dataclass(frozen=True)
class Providers:
    path: Path
    version: str = "sensor-v1"
    reference: Fact = REFERENCE
    worker: Evaluator = midpoint
    model: Model | None = OFFLINE

    @property
    def job(self) -> Experiment:
        return Experiment(
            digest([self.version, RESIDUALS]),
            "estimate",
            "midpoint",
            self.version,
            {"residuals": RESIDUALS},
            budget=Budget(evaluations=1, compute_units=1, model_calls=0, tokens=0, max_cost_usd=0),
            max_attempts=1,
        )

    def _remote(self, ledger: Ledger) -> Proposal:
        job = self.job
        queue = ExperimentQueue(self.path)
        queue.start(job.investigation, job.budget)
        queue.submit(job)
        worker = Worker(
            job.investigation,
            job.environment,
            (job.capability,),
            investigations=(job.investigation,),
        )

        def rpc(message: dict[str, Any]) -> dict[str, Any]:
            # A local JSON round trip exercises the worker protocol without a server.
            response = handle_worker(queue, worker, json.loads(canonical_json(message)))
            return json.loads(canonical_json(response))

        if queue.inspect(job.root)["status"] == "ready":
            ledger.charge(compute_units=1)
            run_one(RemoteCoordinator(rpc), worker, {job.capability: self.worker})
        report = queue.inspect(job.root)
        if report["status"] != "succeeded":
            raise ValueError("no successful worker receipt")
        attempt = report["attempts"][-1]
        return Proposal(
            attempt["outcome"]["output"],
            provenance={"source": "worker", "experiment": job.root, "receipt": attempt["receipt"]},
        )

    def propose(self, context: SearchContext) -> Proposal | None:
        allowed = [n for n in SETTINGS[1:] if {"setting": n} not in context.seen]
        if not context.trials:
            context.ledger.charge(compute_units=1)
            receipt = evaluate(RULE, {"raw": RAW, "reference": self.reference})
            if (
                receipt.verdict != "clear"
                or receipt.has_forecast
                or self.reference.revision != RAW.revision
            ):
                raise ValueError("expected current matched calibration observations")
            proposal = Proposal(
                {"setting": receipt.findings[0].value},
                provenance={"source": "knowledge", "graph": RULE.root, "receipt": receipt.root},
            )
        elif len(context.trials) == 1:
            proposal = self._remote(context.ledger)
        elif len(context.trials) == 2 and self.model is not None and allowed:
            prompt = canonical_json({"settings": allowed, "residuals": RESIDUALS})
            reply = self.model.complete([{"role": "user", "content": prompt}], context.ledger)
            proposal = Proposal(
                decode(reply.text.encode()),
                provenance={"source": "model", "model": self.model.model_id},
            )
        else:
            return None
        payload = proposal.config
        value = payload.get("setting")
        if set(payload) != {"setting"} or type(value) is not int or value not in allowed:
            raise ValueError("expected one unused integer setting from the host menu")
        return Proposal(context.space.validate(payload), provenance=proposal.provenance)


def build(
    providers: Providers, *, qualification: tuple[tuple[int, int], ...] = QUALIFICATION
) -> Trial:
    # Case.expected enforces exact answers. Here partial corrections also have value.
    reference = dict((*DEVELOPMENT, *qualification))

    def cases(rows: tuple[tuple[int, int], ...]) -> list[Case]:
        return [Case(x, group=f"sensor-{x}") for x, _ in rows]

    def score(output: int, case: Case) -> dict[str, float]:
        return {"loss": abs(output - reference[case.value])}

    calls = int(providers.model is not None)
    trials = 2 + calls
    measurements = (trials + 1) * len(DEVELOPMENT) + 2 * len(qualification)
    return prepare(
        correct,
        cases(DEVELOPMENT),
        qualification=cases(qualification),
        name="sensor",
        version=providers.version,
        space={"setting": list(SETTINGS)},
        objective="minimize loss",
        measure=score,
        trials=trials,
        strategies={"custom": providers},
        search="custom",
        budget=Budget(
            evaluations=trials + 3,
            compute_units=measurements + 2,
            model_calls=calls,
            tokens=8 * calls,
            max_cost_usd=0.002 * calls,
        ),
    )


def main() -> None:
    with TemporaryDirectory() as directory:
        trial = build(Providers(Path(directory) / "worker.sqlite"))
        print("Host limits", canonical_json(trial.plan["budget"]))
        recommendation = trial.run()
        for row in recommendation.result.experiments:
            print(row["provenance"]["source"], canonical_json(row["config"]))
        loss = recommendation.result.improvements["qualification"]["metrics"]["loss"]
        print("Held-out mean absolute error", loss["baseline"], "->", loss["candidate"])
        print("Recommendation", canonical_json(recommendation.config))
        print("Active", canonical_json(recommendation.fallback))
        print("Host usage", canonical_json(recommendation.result.resource_usage))


if __name__ == "__main__":
    main()
