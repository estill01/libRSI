"""Versioned DSPy predictors executed with an explicit model and shared ledger."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from importlib import import_module
from importlib.metadata import version
from keyword import iskeyword
from typing import TYPE_CHECKING, Any

from ...identity import FrozenMap, canonical_json, digest, thaw
from ...representations import Environment, Procedure
from ..adapters import ReasoningBackend
from ..inference import Model, Reply, search_prompt, search_proposal
from ..prompt import reasoning_prompt, reasoning_result_from_text
from ..records import ReasoningRequest, ReasoningResult

if TYPE_CHECKING:
    from ...resources import Ledger
    from ...search import Proposal, SearchContext


def dspy_program(
    name: str,
    instructions: str,
    *,
    inputs: Sequence[str] = ("task",),
    outputs: Sequence[str] = ("result",),
    demos: Sequence[Mapping[str, str]] = (),
    parameters: Mapping[str, Any] | None = None,
    model_id: str | None = None,
) -> Procedure:
    """Define a text predictor. Field names and examples form part of the revision."""
    if isinstance(inputs, str) or isinstance(outputs, str) or not inputs or not outputs:
        raise ValueError("supply input and output field sequences")
    names = (*inputs, *outputs)
    if len(set(names)) != len(names):
        raise ValueError("duplicate signature fields")
    dependencies = {"dspy": version("dspy")}
    if model_id is not None:
        dependencies["model"] = model_id
    program = Procedure(
        name,
        "dspy",
        "dspy.Predict",
        {k: "text" for k in inputs},
        {k: "text" for k in outputs},
        {"instructions": instructions, "demos": demos},
        parameters or {},
        capabilities=("model",),
        dependencies=dependencies,
    )
    _validate(program)
    return program


# DSPy consumes these as predictor options rather than ordinary text fields.
_RESERVED = {"lm", "signature", "new_signature", "config", "demos", "prediction", "self", "base"}


def _validate(program: Procedure) -> None:
    signature = {**program.inputs, **program.outputs}
    if (
        program.implementation != "dspy.Predict"
        or not program.inputs
        or set(program.inputs) & set(program.outputs)
        or _RESERVED.intersection(signature)
        or program.dependencies.get("dspy") != version("dspy")
        or set(program.config) != {"instructions", "demos"}
        or not isinstance(program.config["demos"], tuple)
        or "model" not in program.capabilities
        or any(
            not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*", k) or iskeyword(k) or t != "text"
            for k, t in signature.items()
        )
    ):
        raise ValueError("invalid text predictor signature")
    instructions = program.config["instructions"]
    if not isinstance(instructions, str) or not instructions.strip():
        raise ValueError("predictor instructions are required")
    for demo in program.config["demos"]:
        if (
            not isinstance(demo, Mapping)
            or demo.keys() != signature.keys()
            or any(not isinstance(v, str) for v in demo.values())
        ):
            raise ValueError("demonstration must match the complete signature")


@dataclass(frozen=True)
class _Engine:
    model: Model
    ledger: Ledger

    def complete(self, request: Any) -> Any:
        lm = import_module("dspy").lm15
        messages = [{"role": "system", "content": request.system}]
        messages.extend({"role": m.role, "content": m.text} for m in request.messages)
        reply = self.model.complete(messages, self.ledger)
        return lm.Response(
            id=None,
            model=self.model.model_id,
            message=lm.Message.assistant(reply.text),
            finish_reason="stop",
            usage=lm.Usage(total_tokens=reply.tokens),
        )


def dspy_environment(model: Model) -> Environment:
    """Bind the DSPy implementation locally. No global settings or implicit providers."""

    def predict(program: Procedure, inputs: FrozenMap, ledger: Ledger) -> Mapping[str, Any]:
        _validate(program)
        dspy = import_module("dspy")
        lm = dspy.BaseLM(
            model=model.model_id, engine=_Engine(model, ledger), cache=False, num_retries=0
        )
        signature = ", ".join(program.inputs) + " -> " + ", ".join(program.outputs)
        predictor = dspy.Predict(
            dspy.Signature(signature, instructions=program.config["instructions"])
        )
        predictor.demos = [
            dspy.Example(**thaw(row)).with_inputs(*program.inputs)
            for row in program.config["demos"]
        ]
        from ...resources import BudgetExceeded

        try:
            with dspy.context(
                lm=lm,
                adapter=dspy.JSONAdapter(),
                disable_history=True,
                callbacks=[],
                trace=None,
                send_stream=None,
                stream_listeners=[],
            ):
                result = predictor(**inputs)
        except dspy.LMUnexpectedError as exc:
            # Preserve cancellation and accounting failures across DSPy's error conversion.
            if isinstance(exc.__cause__, BudgetExceeded):
                raise exc.__cause__ from None
            raise
        return {name: result[name] for name in program.outputs}

    return Environment(
        {"dspy.Predict": predict},
        frozenset({"model"}),
        {"dspy": version("dspy"), "model": model.model_id},
    )


def _predict(program: Procedure, task: str, model: Model, ledger: Ledger) -> str:
    result = program.run({"task": task}, environment=dspy_environment(model), ledger=ledger)
    return result["result"]


@dataclass(frozen=True, slots=True)
class _BoundModel(Model):
    request: ReasoningRequest = field(kw_only=True)


@dataclass(frozen=True)
class DSPyBackend:
    """Adapt any task→result text program to the native proposal-only runtime."""

    program: Procedure
    model: Model
    ledger: Ledger

    def respond(self, request: ReasoningRequest) -> ReasoningResult:
        if isinstance(self.model, _BoundModel) and request != self.model.request:
            raise ValueError("a provider model is bound to its original request")
        text = _predict(
            self.program, reasoning_prompt(request), self.model, self.ledger.child(request.root)
        )
        proposed = reasoning_result_from_text(request, text)
        return replace(
            proposed, metadata={"program_root": self.program.root, "model_id": self.model.model_id}
        )


def reasoning_model(
    backend: ReasoningBackend,
    request: ReasoningRequest,
    *,
    model_id: str,
    max_tokens: int | None = None,
    max_cost_usd: float | None = None,
) -> Model:
    """Use an existing single-interaction structured provider as a DSPy text engine.

    Provider output is checked against the derived request. DSPyBackend then
    restores the caller's original lineage. Unknown costs consume the full cap.
    """

    def generate(messages: tuple[FrozenMap, ...]) -> Reply:
        inner = replace(
            request,
            request_id=digest((request.root, messages)),
            context={**request.context, "predictor_messages": messages},
        )
        result = backend.respond(inner)
        if result.request != inner:
            raise ValueError("provider replied to a different request")
        text = canonical_json({"content": result.content, "narration": result.narration})
        return Reply(canonical_json({"result": text}))

    return _BoundModel(model_id, generate, max_tokens, max_cost_usd, request=request)


@dataclass(frozen=True)
class DSPyProposer:
    """A search strategy receiving only development feedback."""

    program: Procedure
    model: Model

    def propose(self, context: SearchContext) -> Proposal | None:
        text = _predict(self.program, search_prompt(context), self.model, context.ledger)
        return search_proposal(
            json.loads(text),
            context,
            {
                "program_root": self.program.root,
                "model_id": self.model.model_id,
                "response": digest(text),
            },
        )
