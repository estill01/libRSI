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


def _prompt(parent: Procedure, reflective_dataset: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [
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


def _error_type(error: Exception) -> str:
    return f"{type(error).__module__}.{type(error).__qualname__}"


def _usage(ledger: Ledger) -> dict[str, int | float]:
    return {k: v for k, v in ledger.usage.items() if k != "seconds"}


@dataclass
class _Adapter:
    evaluator: Evaluator
    reflection: Model
    ledger: Ledger
    capture_failure: bool = False
    failure: Exception | None = None
    context: dict[str, Any] = field(default_factory=lambda: {"phase": "optimizer"})
    attempts: list[dict[str, Any]] = field(default_factory=list)
    attempt_offsets: list[int] = field(default_factory=list)
    measurements: list[dict[str, Any]] = field(default_factory=list)

    def evaluate(
        self, batch: list[FrozenMap], candidate: dict[str, str], capture_traces: bool = False
    ) -> Any:
        if self.failure is not None:
            raise self.failure
        program = _decode(candidate)
        rows = []
        for example in batch:
            try:
                self.ledger.charge(evaluations=1)
                feedback = self.evaluator(program, example, self.ledger.child(program.root))
                if not isinstance(feedback, Feedback):
                    raise TypeError("optimizer evaluators must return development Feedback")
                self.ledger.check()
            except Exception as error:
                self.failure = error
                if self.capture_failure:
                    self.context = {
                        "phase": "evaluation",
                        "program": program.root,
                        "input": thaw(example),
                    }
                raise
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
        messages = _prompt(parent, reflective_dataset)
        # GEPA may retry a failed batch per task and then swallow the exception.
        # Never repeat a paid call or turn a malformed proposal into success.
        if self.failure is not None:
            raise self.failure
        attempt: dict[str, Any] = {"parent": parent.root, "prompt": messages}
        if self.capture_failure:
            self.attempt_offsets.append(len(self.measurements))
        try:
            reply = self.reflection.complete(messages, self.ledger.child("reflection"))
            attempt.update(response=reply.text, tokens=reply.tokens, cost_usd=reply.cost_usd)
            revision = _mutate(parent, reply.text)
        except Exception as error:
            self.failure = error
            if self.capture_failure:
                self.context = {
                    "phase": "mutation" if "response" in attempt else "reflection",
                    "program": parent.root,
                }
                if "response" in attempt:
                    self.context["reason"] = digest(str(error))
                self.attempts.append({**attempt, "revision": None})
            raise
        self.attempts.append({**attempt, "revision": revision.to_dict()})
        return {"program": canonical_json(revision.to_dict())}

    def log(self, message: str) -> None:
        # Suppress the upstream default stdout logger. Structured evidence is retained separately.
        return None


def _development_examples(
    development_cases: Sequence[Mapping[str, Any]], rounds: int
) -> tuple[FrozenMap, ...]:
    supplied = tuple(development_cases)
    if type(rounds) is not int or rounds < 1 or not supplied:
        raise ValueError("supply development cases and positive rounds")
    if any(not isinstance(case, Mapping) for case in supplied):
        raise TypeError("GEPA development examples must be mappings")
    cases = tuple(FrozenMap(case) for case in supplied)
    if any(c.get("stage", "development") not in ("training", "development") for c in cases):
        raise ValueError("only development feedback may enter GEPA")
    if len({digest(c) for c in cases}) != len(cases):
        raise ValueError("duplicate development examples")
    return cases


def optimize(
    program: Procedure,
    development_cases: Sequence[Mapping[str, Any]],
    evaluate: Evaluator,
    *,
    ledger: Ledger,
    reflection: Model,
    rounds: int = 1,
    seed: int = 0,
    save_trace: Callable[[Observation], None] | None = None,
) -> Optimization:
    """Optimize a proposal on development cases.

    An explicit private trace sink sees both successes and invalid attempts,
    including development prompts and any returned model text. The original
    exception still propagates. This standalone call rejects explicit assessment
    tags. The host must keep assessment inputs out of unlabelled examples.
    """
    cases = list(_development_examples(development_cases, rounds))
    local = ledger.child("gepa")
    adapter = _Adapter(evaluate, reflection, local, capture_failure=save_trace is not None)
    before = _usage(local) if save_trace is not None else None
    metadata = {
        "method": "gepa",
        "version": version("gepa"),
        "seed": seed,
        "rounds": rounds,
        "model": reflection.model_id,
        "attempts": adapter.attempts,
        "measurements": adapter.measurements,
        "stage": "development",
    }
    try:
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
    except Exception as error:
        if save_trace is not None:
            try:
                save_trace(
                    Observation(
                        kind="procedure.optimization.failure",
                        target_snapshot=program.snapshot,
                        valid=False,
                        value={
                            **metadata,
                            "failure": {
                                **adapter.context,
                                "error": _error_type(adapter.failure or error),
                            },
                            "cases": [digest(case) for case in cases],
                            "attempt_offsets": adapter.attempt_offsets,
                            "usage_before": before,
                            "usage_after": _usage(local),
                        },
                        source_refs=(program.snapshot.ref,),
                    )
                )
            except Exception:
                # Keep the original error and avoid echoing private prompt text.
                error.add_note("The private optimization trace could not be saved.")
        raise
    trace = Observation(
        kind="procedure.optimization",
        target_snapshot=program.snapshot,
        value={
            **metadata,
            "best": winner.root,
            "scores": result.val_aggregate_scores,
            "parents": result.parents,
            "candidates": [_decode(item).root for item in result.candidates],
        },
        source_refs=(program.snapshot.ref,),
    )
    if save_trace is not None:
        save_trace(trace)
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

    def __post_init__(self) -> None:
        # Reserve the same data that the model can see, even if an application
        # later reuses or mutates the list that supplied these examples.
        cases = _development_examples(self.development_cases, self.rounds)
        object.__setattr__(self, "development_cases", cases)

    def _binding(self) -> str:
        """Pin optimizer inputs. The strategy name versions the host evaluator."""
        return digest(
            [
                "librsi.gepa.proposer.v1",
                version("gepa"),
                self.program.root,
                self.reflection.model_id,
                self.reflection.max_tokens,
                self.reflection.max_cost_usd,
                self.rounds,
                self.development_cases,
            ]
        )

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
            save_trace=self.save_trace,
        )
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


@dataclass(frozen=True)
class FailureReplay:
    """Locally reconstructed revisions and the boundary reached by replay."""

    revisions: tuple[Procedure, ...]
    phase: str
    error_type: str

    @property
    def rejection_reproduced(self) -> bool:
        return self.phase == "mutation"


def replay_failure(program: Procedure, trace: Observation, *, expected_root: str) -> FailureReplay:
    """Check private lineage and replay the exact rejected edit without new calls.

    Pin the original trace root separately. A replay validates what followed
    from recorded feedback. External model or evaluator failures remain
    reported events and never execute again here.
    """
    if (
        trace.root != expected_root
        or trace.valid
        or trace.kind != "procedure.optimization.failure"
        or trace.target_snapshot != program.snapshot
        or trace.source_refs != (program.snapshot.ref,)
    ):
        raise ValueError("expected a pinned failure for the original procedure")
    try:
        return _rebuild_failure(program, trace.value)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError, RecursionError):
        # Validation can fail on private prompts. Do not echo their contents.
        raise ValueError("optimization failure does not reproduce") from None


def _rebuild_failure(program: Procedure, value: FrozenMap) -> FailureReplay:
    failure = value["failure"]
    phase, error = failure["phase"], failure["error"]
    if (
        value["method"] != "gepa"
        or value["stage"] != "development"
        or phase not in ("mutation", "reflection", "evaluation", "optimizer")
    ):
        raise ValueError
    cases = set(value["cases"])
    revisions: list[Procedure] = []
    known = {program.root: program}
    measurements = value["measurements"]
    observed: set[str] = set()
    consumed = 0

    def advance(end: int) -> None:
        nonlocal consumed
        if type(end) is not int or not consumed <= end <= len(measurements):
            raise ValueError
        for row in measurements[consumed:end]:
            if row["program"] not in known or digest(row["input"]) not in cases:
                raise ValueError
            Feedback(row["score"], row["details"])
            observed.add(digest(row))
        consumed = end

    stopped = False
    for attempt, end in zip(value["attempts"], value["attempt_offsets"], strict=True):
        if stopped:
            raise ValueError
        advance(end)
        parent = known[attempt["parent"]]
        prompt = attempt["prompt"]
        feedback = json.loads(prompt[1]["content"])["feedback"]
        if digest(prompt) != digest(_prompt(parent, feedback)) or any(
            digest({**row, "program": parent.root}) not in observed for row in feedback["program"]
        ):
            raise ValueError
        if attempt["revision"] is None:
            if failure["program"] != parent.root or end != len(measurements):
                raise ValueError
            stopped = True
            if phase == "reflection" and "response" not in attempt:
                continue
            if phase != "mutation":
                raise ValueError
        response = attempt["response"]
        try:
            revision = _mutate(parent, response)
        except Exception as rejected:
            if (
                not stopped
                or _error_type(rejected) != error
                or digest(str(rejected)) != failure["reason"]
            ):
                raise ValueError from None
            continue
        if (
            stopped
            or digest(attempt["revision"]) != revision.root
            or revision.parent != parent.root
        ):
            raise ValueError
        revisions.append(revision)
        known[revision.root] = revision
    advance(len(measurements))
    if stopped != (phase in ("mutation", "reflection")):
        raise ValueError
    if phase == "evaluation" and (
        failure["program"] not in known or digest(failure["input"]) not in cases
    ):
        raise ValueError
    return FailureReplay(tuple(revisions), phase, error)
