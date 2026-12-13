"""Reflective GEPA optimization over versioned procedures and development data."""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from importlib import import_module
from importlib.metadata import version
from typing import TYPE_CHECKING, Any

from ...identity import FrozenMap, canonical_json, digest, thaw
from ...records import Observation
from ...representations import Procedure
from ..inference import Model
from .program import _validate

if TYPE_CHECKING:
    from ...resources import Ledger
    from ...search import Proposal, SearchContext


@dataclass(frozen=True)
class Feedback:
    """One scored development example, with explanatory signal for reflection."""

    score: float
    details: Mapping[str, Any] = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        if type(self.score) not in (int, float) or not math.isfinite(self.score):
            raise ValueError("expected a finite development score")
        if self.details.get("stage", "development") not in ("development", "training"):
            raise ValueError("feedback may contain only development evidence")
        object.__setattr__(self, "details", FrozenMap(self.details))


type Evaluator = Callable[[Procedure, FrozenMap, Ledger], Feedback]


@dataclass(frozen=True)
class Optimization:
    """GEPA's winning proposal with all attempted mutations and their traces."""

    best: Procedure
    trace: Observation


def _decode(candidate: Mapping[str, str]) -> Procedure:
    return Procedure.from_dict(json.loads(candidate["program"]))


def _check_dspy(program: Procedure) -> None:
    if program.implementation == "pipeline":
        for stage in program.stages:
            _check_dspy(stage)
    else:
        _validate(program)


def _mutate(parent: Procedure, text: str) -> Procedure:
    response = json.loads(text)
    if not isinstance(response, dict) or response.keys() not in ({"program"}, {"config"}):
        raise ValueError("a mutation requires one config or program")
    if "program" in response:
        # Only declarative DSPy graphs may change shape. The outer signature,
        # original conditions and capability ceiling survive substitution.
        candidate = parent.substitute(Procedure.from_dict(response["program"]))
        if (
            candidate.dependencies != parent.dependencies
            or candidate.parameters != parent.parameters
        ):
            raise ValueError(
                "program edits must preserve dependency pins and parameter restrictions"
            )
        _check_dspy(candidate)
        return candidate
    changes = response["config"]
    if parent.implementation == "dspy.Predict" and not parent.parameters:
        if set(changes) - {"instructions", "demos"}:
            raise ValueError("unsupported predictor change")
        candidate = parent.substitute(replace(parent, config={**parent.config, **changes}))
        _validate(candidate)
        return candidate
    return parent.revise(**changes)


@dataclass
class _Adapter:
    evaluator: Evaluator
    reflection: Model
    ledger: Ledger
    failure: Exception | None = None
    attempts: list[dict[str, Any]] = field(default_factory=list)
    measurements: list[dict[str, Any]] = field(default_factory=list)

    def evaluate(
        self, batch: list[FrozenMap], candidate: dict[str, str], capture_traces: bool = False
    ) -> Any:
        program = _decode(candidate)
        rows = []
        for example in batch:
            self.ledger.charge(evaluations=1)
            feedback = self.evaluator(program, example, self.ledger.child(program.root))
            if not isinstance(feedback, Feedback):
                raise TypeError("optimizer evaluators must return development Feedback")
            self.ledger.check()
            row = {
                "input": thaw(example),
                "score": feedback.score,
                "details": thaw(feedback.details),
            }
            rows.append(row)
            self.measurements.append({"program": program.root, **row})
        return import_module("gepa").EvaluationBatch(
            outputs=rows,
            scores=[row["score"] for row in rows],
            trajectories=rows if capture_traces else None,
        )

    def make_reflective_dataset(
        self, candidate: dict[str, str], eval_batch: Any, components_to_update: list[str]
    ) -> Mapping[str, Any]:
        return {"program": eval_batch.trajectories}

    def propose_new_texts(
        self,
        candidate: dict[str, str],
        reflective_dataset: Mapping[str, Any],
        components_to_update: list[str],
    ) -> dict[str, str]:
        parent = _decode(candidate)
        messages = [
            {
                "role": "system",
                "content": (
                    'Improve downstream scores. Return JSON {"config":{...}} with revised parameters, '
                    'DSPy instructions or demonstrations. For DSPy graphs {"program":{...}} may replace '
                    "internal signatures and module composition while preserving the outer interface."
                ),
            },
            {
                "role": "user",
                "content": canonical_json(
                    {"program": parent.to_dict(), "feedback": reflective_dataset}
                ),
            },
        ]
        # GEPA may retry a failed batch per task and then swallow the exception.
        # Never repeat a paid call or turn a malformed proposal into success.
        if self.failure is not None:
            raise self.failure
        try:
            reply = self.reflection.complete(messages, self.ledger.child("reflection"))
            revision = _mutate(parent, reply.text)
        except Exception as error:
            self.failure = error
            raise
        self.attempts.append(
            {
                "parent": parent.root,
                "revision": revision.to_dict(),
                "response": reply.text,
                "tokens": reply.tokens,
                "cost_usd": reply.cost_usd,
                "prompt": messages,
            }
        )
        return {"program": canonical_json(revision.to_dict())}

    def log(self, message: str) -> None:
        # Suppress the upstream default stdout logger. Structured evidence is retained separately.
        return None


def optimize(
    program: Procedure,
    development_cases: Sequence[Mapping[str, Any]],
    evaluate: Evaluator,
    *,
    ledger: Ledger,
    reflection: Model,
    rounds: int = 1,
    seed: int = 0,
) -> Optimization:
    """Optimize a proposal on development cases. No independent samples enter the optimizer."""
    if type(rounds) is not int or rounds < 1 or not development_cases:
        raise ValueError("supply development cases and positive rounds")
    cases = [FrozenMap(case) for case in development_cases]
    if any(c.get("stage", "development") not in ("training", "development") for c in cases):
        raise ValueError("only development feedback may enter GEPA")
    if len({digest(c) for c in cases}) != len(cases):
        raise ValueError("duplicate development examples")
    local = ledger.child("gepa")
    adapter = _Adapter(evaluate, reflection, local)
    result = import_module("gepa").optimize(
        seed_candidate={"program": canonical_json(program.to_dict())},
        trainset=cases,
        adapter=adapter,
        logger=adapter,
        reflection_minibatch_size=min(len(cases), 3),
        seed=seed,
        skip_perfect_score=False,
        stop_callbacks=lambda state: adapter.failure is not None or state.i + 1 >= rounds,
        raise_on_exception=True,
    )
    if adapter.failure is not None:
        raise adapter.failure
    winner = _decode(result.best_candidate)
    trace = Observation(
        kind="procedure.optimization",
        target_snapshot=program.snapshot,
        value={
            "method": "gepa",
            "version": version("gepa"),
            "seed": seed,
            "rounds": rounds,
            "model": reflection.model_id,
            "best": winner.root,
            "attempts": adapter.attempts,
            "measurements": adapter.measurements,
            "scores": result.val_aggregate_scores,
            "parents": result.parents,
            "candidates": [_decode(item).root for item in result.candidates],
            "stage": "development",
        },
        source_refs=(program.snapshot.ref,),
    )
    return Optimization(winner, trace)


@dataclass(frozen=True)
class GEPAProposer:
    """Generate a point for a common search contract using private development cases."""

    program: Procedure
    development_cases: Sequence[Mapping[str, Any]]
    evaluate: Evaluator
    reflection: Model
    rounds: int = 1

    save_trace: Callable[[Observation], None] | None = None

    def propose(self, context: SearchContext) -> Proposal | None:
        from ...search import Proposal

        # Leave one evaluation available for common scoring even after a
        # successful full development validation in every nested round.
        n = len(self.development_cases)
        if context.ledger.remaining_evaluations <= n + self.rounds * (2 * min(n, 3) + n):
            return None
        result = optimize(
            self.program,
            self.development_cases,
            self.evaluate,
            ledger=context.ledger,
            reflection=self.reflection,
            rounds=self.rounds,
            seed=context.seed,
        )
        if self.save_trace is not None:
            self.save_trace(result.trace)
        if result.best.root == self.program.root:
            return None
        config = context.space.validate(
            {k: v for k, v in result.best.config.items() if k in context.space}
        )
        return Proposal(
            config,
            provenance=FrozenMap(
                {
                    "trace_root": result.trace.root,
                    "model_id": self.reflection.model_id,
                    "program_root": result.best.root,
                }
            ),
        )
