"""Calibrate a simulated instrument with JAZ, DSPy and GEPA, entirely offline.

Three deterministic model callbacks make the decision inspectable and repeatable.
The first development reference is an outlier. Qualification and verification
use different readings that never enter any callback.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, median

from librsi.autonomous import RSI, Budget, Objective
from librsi.identity import canonical_json
from librsi.local import LocalArtifactStore
from librsi.reasoning.dspy import DSPyProposer, Feedback, GEPAProposer, dspy_program
from librsi.reasoning.inference import Messages, Model, Reply
from librsi.reasoning.jaz import Explorer, JAZProposer
from librsi.records import serialize_record
from librsi.representations import Procedure
from librsi.search import Integer, SearchContext, Space, Strategy


def reply(**value) -> Reply:
    return Reply(canonical_json(value), tokens=0, cost_usd=0)


def inspect_reference(messages: Messages) -> Reply:
    """JAZ reads one authorized observation and computes a first correction."""
    if len(messages) == 2:
        return reply(op="read", name="first")
    observation = json.loads(messages[-1]["content"])["value"]
    if isinstance(observation, dict):
        return reply(op="calculate", expression="reference - reading", variables=observation)
    return reply(op="finish", proposal={"config": {"correction": observation}})


def pool_examples(messages: Messages) -> Reply:
    """A local DSPy engine predicts a correction from the supplied demonstrations."""
    corrections = [
        int(json.loads(m["content"])["result"]) for m in messages if m["role"] == "assistant"
    ]
    return reply(result=canonical_json({"config": {"correction": round(mean(corrections))}}))


def score_for_reflection(candidate, example, ledger):
    actual = candidate.run({"reading": example["reading"]}, ledger=ledger)["estimate"]
    residual = example["reference"] - actual
    return Feedback(-abs(residual), {"residual": residual})


def robust_revision(messages: Messages) -> Reply:
    """GEPA supplies the current procedure and its measured per-case failures."""
    request = json.loads(messages[-1]["content"])
    current = request["program"]["config"]["correction"]
    change = median(row["details"]["residual"] for row in request["feedback"]["program"])
    return reply(config={"correction": current + change})


@dataclass(frozen=True)
class OneProposal:
    name: str
    method: Strategy

    def propose(self, context: SearchContext):
        if any(t.strategy == self.name for t in context.trials):
            return None
        return self.method.propose(context)


def run(directory: Path) -> dict:
    artifacts = LocalArtifactStore(directory / "development")
    instrument = Procedure(
        "instrument",
        "calibration",
        "expression",
        {"reading": "integer"},
        {"estimate": "integer"},
        {"expressions": {"estimate": "reading + correction"}, "correction": 0},
        parameters=Space({"correction": Integer(-12, 12)}).to_dict(),
    )
    development = [{"reading": x, "reference": y} for x, y in ((8, 18), (12, 16), (25, 29))]
    demos = [
        {"task": str(d["reading"]), "result": str(d["reference"] - d["reading"])}
        for d in development
    ]

    def save(trace):
        artifacts.put(
            f"{trace.root}.json", serialize_record(trace).encode(), media_type="application/json"
        )

    methods: dict[str, Strategy] = {
        "jaz": JAZProposer(
            Explorer(
                Model("inspect-v1", inspect_reference),
                directory / "jaz.sqlite",
                knowledge={"first": development[0]},
                max_turns=3,
            )
        ),
        "dspy": DSPyProposer(
            dspy_program("pool", "Infer a common correction from the examples.", demos=demos),
            Model("pool-v1", pool_examples),
        ),
        "gepa": GEPAProposer(
            instrument,
            development,
            score_for_reflection,
            Model("robust-v1", robust_revision),
            save_trace=save,
        ),
    }
    result = RSI.open(directory).improve(
        run_id="calibration-v1",
        target=instrument,
        objective=Objective(minimize="error", minimum_effect=1),
        evaluator=lambda output, case: abs(output["estimate"] - case["reference"]),
        development_cases=development,
        validation_cases=[{"reading": r, "reference": r + 4} for r in (30, 34)],
        qualification_cases=[{"reading": r, "reference": r + 4} for r in (40, 50)],
        verification_cases=[{"reading": r, "reference": r + 4} for r in (60, 70)],
        budget=Budget(evaluations=32, model_calls=5),
        seed=7,
        search=list(methods),
        strategies={key: OneProposal(key, method) for key, method in methods.items()},
        adoption="automatic_if_qualified",
    )
    # A separate profile owner now executes an unseen reading.
    estimate = RSI.open(directory).execute(instrument, {"reading": 83})
    return {
        "disposition": result.disposition,
        "corrections": {t["strategy"]: t["config"]["correction"] for t in result.experiments},
        "active": result.active.to_dict(),
        "reading": 83,
        "estimate": estimate["estimate"],
        "calls": result.resource_usage["model_calls"],
        "evaluations": result.resource_usage["evaluations"],
        "qualification": result.improvements.to_dict().get("qualification"),
        "native_root": result.native_root,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    print(json.dumps(run(parser.parse_args().data_dir), indent=2))
