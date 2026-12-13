"""Exercise the installed DSPy engine and GEPA optimization loop offline."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from librsi import StructuredReasoner, reasoning_result_from_action_result, record_from_dict
from librsi.identity import canonical_json
from librsi.reasoning.dspy import (
    DSPyBackend,
    DSPyProposer,
    Feedback,
    GEPAProposer,
    dspy_environment,
    dspy_program,
    optimize,
    reasoning_model,
)
from librsi.reasoning.inference import Model, Reply
from librsi.representations import Procedure
from librsi.resources import Budget, BudgetExceeded, Ledger
from librsi.search import Integer, SearchContext, Space

from .test_block9_reasoning_dispatch import _FakeBackend, _fixture


def model(value):
    return Model("v1", lambda messages: Reply(canonical_json(value), tokens=2, cost_usd=0.01))


def test_dspy_uses_existing_typed_backend_and_preserves_native_lineage():
    _, request, action, _ = _fixture()
    original = _FakeBackend()
    ledger = Ledger(Budget(tokens=10, max_cost_usd=2))
    predictor = dspy_program(
        "explanation",
        "Answer in the requested format.",
        model_id="v1",
        demos=({"task": "explain", "result": "example"},),
    )
    inference = reasoning_model(original, request, model_id="v1", max_tokens=8, max_cost_usd=0.5)
    backend = DSPyBackend(predictor, inference, ledger)
    result = reasoning_result_from_action_result(StructuredReasoner(backend).reason(action))
    assert result.request == request
    assert original.requests[0] != request
    assert "example" in canonical_json(original.requests[0].context["predictor_messages"])
    assert ledger.child(request.root).usage["tokens"] == 8
    assert ledger.usage["model_calls"] == 1 and ledger.usage["cost_usd"] == 0.5
    with pytest.raises(BudgetExceeded):
        backend.respond(request)
    assert len(original.requests) == 1
    with pytest.raises(ValueError, match="bound"):
        backend.respond(replace(request, request_id="different"))

    class Stale:
        def respond(self, inner):
            return original.respond(request)

    with pytest.raises(ValueError, match="different request"):
        reasoning_model(Stale(), request, model_id="v1").complete([], Ledger(Budget()))


@pytest.mark.parametrize(
    "kwargs",
    [
        {"inputs": "task"},
        {"outputs": ["task"]},
        {"inputs": ["x:y"]},
        {"demos": [{"task": "bad"}]},
    ],
)
def test_invalid_signatures_and_examples(kwargs):
    with pytest.raises(ValueError):
        dspy_program("judge", "instructions", **kwargs)


def test_model_accounting_before_dispatch_and_on_unknown_usage():
    for invalid in ({"text": ""}, {"text": "ok", "tokens": False}, {"text": "ok", "cost_usd": -1}):
        with pytest.raises(ValueError):
            Reply(**invalid)
    with pytest.raises(ValueError):
        Model("", lambda _: Reply("x"))
    with pytest.raises(ValueError):
        dspy_program("test", " ")
    ledger = Ledger(Budget(max_cost_usd=0.2))
    with pytest.raises(BudgetExceeded, match="upper bounds"):
        model({}).complete([], ledger)

    def fail():
        raise RuntimeError("storage unavailable")

    with pytest.raises(RuntimeError, match="storage"):
        replace(model({}), max_cost_usd=0.1).complete([], ledger, before_send=fail)
    assert ledger.usage["model_calls"] == 0
    with pytest.raises(TypeError, match="Reply"):
        Model("bad", lambda _: None, max_cost_usd=0.1).complete([], ledger)
    assert ledger.usage["model_calls"] == 1 and ledger.usage["cost_usd"] == 0.1
    with pytest.raises(BudgetExceeded, match="authorized reservation"):
        replace(model({}), max_cost_usd=0.001).complete([], ledger)


def test_live_predictor_optimization_learns_from_failures_and_preserves_ancestry():
    ledger = Ledger(Budget(model_calls=6, evaluations=4, tokens=15, max_cost_usd=0.1))
    program = dspy_program("policy", "Default policy.")
    corrected = "Use the requested replacement."

    def predict(messages):
        result = "yes" if corrected in messages[0]["content"] else "no"
        return Reply(canonical_json({"result": result}), tokens=2, cost_usd=0.01)

    def reflect(messages):
        prompt = json.loads(messages[-1]["content"])
        assert prompt["feedback"]["program"][0]["details"] == {"output": "no"}
        return Reply(
            canonical_json({"config": {"instructions": corrected}}), tokens=3, cost_usd=0.01
        )

    host = dspy_environment(Model("predict", predict, 2, 0.01))

    def evaluate(candidate, example, account):
        output = candidate.run({"task": example["task"]}, ledger=account, environment=host)[
            "result"
        ]
        return Feedback(int(output == example["expected"]), {"output": output})

    result = optimize(
        program,
        [{"task": "replace", "expected": "yes"}],
        evaluate,
        ledger=ledger,
        reflection=Model("reflect", reflect, 3, 0.01),
    )
    assert result.best.parent == program.root
    assert result.trace.value["candidates"] == (program.root, result.best.root)
    assert result.trace.value["scores"] == (0, 1)
    assert len(result.trace.value["measurements"]) == 4
    assert record_from_dict(result.trace.to_dict()) == result.trace
    assert (
        ledger.usage["model_calls"] == 5
        and ledger.usage["tokens"] == 11
        and ledger.usage["cost_usd"] == 0.05
    )
    assert result.best.run({"task": "new task"}, ledger=ledger, environment=host) == {
        "result": "yes"
    }


def test_gepa_can_replace_internal_signatures_and_compose_dspy_modules():
    source = dspy_program("agent", "Once")
    draft = dspy_program("plan", "Draft", outputs=["draft"])
    answer = dspy_program("revise", "Correct", inputs=["draft"])
    pipeline = replace(source, implementation="pipeline", config={}, stages=(draft, answer))
    result = optimize(
        source,
        [{"task": "new"}],
        lambda p, c, b: Feedback(len(p.stages)),
        ledger=Ledger(Budget()),
        reflection=model({"program": pipeline.to_dict()}),
    )
    assert result.best.stages == (draft, answer)

    def generate(messages):
        return Reply(
            '{"result":"done"}' if "Correct" in messages[0]["content"] else '{"draft":"idea"}'
        )

    host = dspy_environment(Model("v1", generate))
    assert result.best.run({"task": "test"}, ledger=Ledger(Budget()), environment=host) == {
        "result": "done"
    }


def test_reflective_search_strategies_and_rejected_proposals():
    space = Space({"x": Integer(0, 4)})
    context = SearchContext(space, (), 42, Ledger(Budget()), 1)
    proposer = DSPyProposer(
        dspy_program("proposal", "Choose a new point"), model({"result": '{"config":{"x":1}}'})
    )
    assert proposer.propose(context).config == {"x": 1}
    program = Procedure(
        "parameter",
        "calibration",
        "expression",
        {},
        {"value": "number"},
        config={"expressions": {"value": "x"}, "x": 0},
        parameters=space.to_dict(),
    )
    strategy = GEPAProposer(
        program,
        [{"goal": 3}],
        lambda p, c, b: Feedback(-abs(p.run({}, ledger=b)["value"] - c["goal"])),
        model({"config": {"x": 3}}),
    )
    traces = []
    chosen = replace(strategy, save_trace=traces.append).propose(context)
    assert chosen.config == {"x": 3}
    assert chosen.provenance["trace_root"] == traces[0].root
    assert replace(strategy, reflection=model({"config": {"x": 0}})).propose(context) is None
    too_small = Ledger(Budget(evaluations=2))
    assert strategy.propose(replace(context, ledger=too_small)) is None
    assert too_small.usage["evaluations"] == 0


def test_reject_exposed_data_invalid_mutations_and_scores():
    policy = dspy_program("policy", "Answer briefly")
    ledger = Ledger(Budget())

    def evaluate(p, c, b):
        return Feedback(0)

    for examples in ([], [{"stage": "qualification"}], [{}, {}]):
        with pytest.raises(ValueError):
            optimize(policy, examples, evaluate, ledger=ledger, reflection=model({}))
    for invalid in (
        {},
        {"config": {"other": 1}},
        {"program": replace(policy, capabilities=("model", "extra")).to_dict()},
        {"program": replace(policy, dependencies={}).to_dict()},
    ):
        before = ledger.usage["model_calls"]
        with pytest.raises(ValueError):
            optimize(policy, [{}], evaluate, ledger=ledger, reflection=model(invalid))
        assert ledger.usage["model_calls"] == before + 1
    with pytest.raises(ValueError):
        Feedback(float("nan"))
    with pytest.raises(ValueError):
        Feedback(1, {"stage": "verification"})
    with pytest.raises(TypeError, match="Feedback"):
        optimize(policy, [{}], lambda *args: 0, ledger=ledger, reflection=model({}))


@pytest.mark.parametrize("field", ["lm", "signature", "demos", "config", "new_signature", "class"])
def test_predictor_edits_cannot_replace_execution_controls(field):
    with pytest.raises(ValueError, match="signature"):
        dspy_program("test", "instructions", inputs=[field])
