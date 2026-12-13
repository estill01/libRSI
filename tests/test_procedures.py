"""Computational targets, binding checks and native application."""

from __future__ import annotations

from dataclasses import replace

import pytest

from librsi import LocalLearningStore, TargetPolicy
from librsi.identity import canonical_json
from librsi.reasoning.inference import Model, Reply
from librsi.reasoning.jaz import Explorer, JAZBackend
from librsi.representations import Environment, Procedure, ProcedureAdapter, arithmetic
from librsi.resources import Budget, BudgetExceeded, Ledger
from librsi.search import Integer, Space

from .test_adaptive_loop import case, loop


def offset() -> Procedure:
    return Procedure(
        "shift",
        "algorithm",
        "expression",
        {"base": "integer"},
        {"value": "integer"},
        config={"offset": 0, "expressions": {"value": "base + offset"}},
        parameters=Space({"offset": Integer(-5, 5)}).to_dict(),
        preconditions=("base >= 0",),
        postconditions=("value <= 200",),
        invariants=("offset <= 5",),
    )


def test_typed_snapshots_changes_and_compatible_substitution():
    first = offset()
    second = Procedure(
        "scale",
        "algorithm",
        "registered",
        {"value": "integer"},
        {"output": "number"},
        capabilities=("scale",),
        dependencies={"implementation": "v1"},
    )
    pipeline = Procedure(
        "combined",
        "workflow",
        "pipeline",
        first.inputs,
        second.outputs,
        stages=(first, second),
        capabilities=("scale",),
    )
    assert Procedure.from_dict(pipeline.to_dict()) == pipeline
    assert Procedure.from_dict(pipeline.snapshot.state) == pipeline
    revised = pipeline.replace_stage(first.revise(offset=2))
    assert revised.parent == pipeline.root
    comparison = TargetPolicy().compare(pipeline.snapshot, revised.snapshot)
    assert comparison.component_currentness == {"scale": True, "shift": False}
    host = Environment(
        {"registered": lambda proc, x, ledger: {"output": 2 * x["value"]}},
        frozenset({"scale"}),
        {"implementation": "v1"},
    )
    ledger = Ledger(Budget(compute_units=3))
    for unavailable in (Environment(), replace(host, dependencies={}), replace(host, bindings={})):
        with pytest.raises(PermissionError):
            revised.run({"base": 1}, ledger=ledger, environment=unavailable)
    assert ledger.usage["compute_units"] == 0
    assert revised.run({"base": 1}, ledger=ledger, environment=host) == {"output": 6}
    with pytest.raises(BudgetExceeded):
        revised.run({"base": 1}, ledger=ledger, environment=host)
    with pytest.raises(ValueError, match="parameter change"):
        first.revise(expressions={"value": "base"})
    with pytest.raises(ValueError):
        first.revise(offset=6)
    for other in (
        replace(first, postconditions=()),
        replace(first, capabilities=("read",)),
        replace(first, inputs={"base": "number"}),
    ):
        with pytest.raises(ValueError, match="substitution"):
            first.substitute(other)


@pytest.mark.parametrize(
    "mutation",
    [
        {"name": ""},
        {"config": 0},
        {"capabilities": "job"},
        {"compute_units": False},
        {"outputs": {"value": "float"}},
        {"transformations": ("write",)},
        {"config": {"offset": 1}},
        {"stages": [1]},
        {"stages": [offset()]},
        {"implementation": "pipeline"},
        {"implementation": "pipeline", "stages": (offset(),), "inputs": {}},
        {"implementation": "pipeline", "stages": (offset(),), "outputs": {"x": "text"}},
    ],
)
def test_bad_procedures_rejected(mutation):
    with pytest.raises((ValueError, TypeError)):
        replace(offset(), **mutation)


def test_runtime_signature_and_conditions_checked():
    for values in ({"base": -1}, {"base": True}, {"base": 201}, {"base": 1, "extra": 2}, None):
        with pytest.raises((ValueError, TypeError)):
            offset().run(values, ledger=Ledger(Budget()))
    with pytest.raises(ValueError, match="register"):
        ProcedureAdapter("adapter", (), lambda _, case: 0, Ledger(Budget()))
    with pytest.raises(ValueError, match="unregistered"):
        ProcedureAdapter(
            "adapter", (offset(),), lambda _, case: 0, Ledger(Budget())
        ).validate_configuration({})


@pytest.mark.parametrize(
    "source",
    [
        "1" * 1025,
        "2+" * 64 + "2",
        "2 +",
        "x.y",
        "x[0]",
        "2**x",
        "2**9",
        "1/0",
        "1e400",
        "'text'",
        "round(1,-999)",
        "__import__('os')",
        "unknown(1)",
        "(2**8)**8**8",
    ],
)
def test_formula_grammar_and_resource_boundaries(source):
    with pytest.raises(ValueError):
        arithmetic(source, {"x": 4})


def test_formula_operators_and_short_circuit():
    assert arithmetic("sqrt(+x**2) if x > 0 else round(-x,1)", {"x": 2}) == 2
    assert arithmetic("1/0 if x == 0 else round(-x,1)", {"x": -4.56}) == 4.6


@pytest.mark.slow
def test_registered_expression_competes_with_host_code_and_survives_adoption(tmp_path):
    original = offset()
    preferred = original.revise(offset=3)
    alternative = original.substitute(replace(original, implementation="host.v1"))
    ledger = Ledger(Budget(evaluations=40, model_calls=1))
    adapter = ProcedureAdapter(
        "shift-v1",
        (original, preferred, alternative),
        lambda outputs, test: abs(test.payload["target"] - outputs["value"]),
        ledger,
        Environment({"host.v1": lambda program, inputs, bill: {"value": inputs["base"] - 1}}),
    )
    content = {
        "hypotheses": [
            {
                "statement": f"Evaluate {p.root}",
                "causal_model": {"configuration": p.to_dict()},
                "predictions": [{"loss": "decrease"}],
                "confidence": 0.6,
            }
            for p in (preferred, alternative)
        ]
    }
    reply = Reply(canonical_json({"op": "finish", "proposal": {"content": content}}))
    proposer = JAZBackend(Explorer(Model("v1", lambda messages: reply)), ledger)

    def cases(start):
        return [case(f"c{i}", i, i + 3) for i in range(start, start + 2)]

    with LocalLearningStore(
        tmp_path, profile_id="test", initial_configuration=original.to_dict()
    ) as store:
        workflow = loop(store, adapter=adapter, proposer=proposer, paired=True)
        for item in cases(1):
            workflow.run_task(item)
        result = workflow.learn(
            "adopt", shadow_cases=cases(10), verification_cases=cases(20), activate=True
        )
        assert result.disposition == "verified"
    with LocalLearningStore(tmp_path, profile_id="test") as store:
        assert Procedure.from_dict(store.active.state) == preferred
        assert (
            loop(store, adapter=adapter, proposer=proposer).run_task(cases(30)[0]).value["value"]
            == 0
        )
    assert ledger.usage["model_calls"] == 1


def test_switching_parameters_discards_only_previously_active_dimensions():
    tuning = Space(
        {"mode": ["direct", "offset"], "offset": Integer(-3, 3, when={"mode": "offset"})}
    )
    original = Procedure(
        "switch",
        "strategy",
        "host",
        {},
        {"result": "integer"},
        {"mode": "offset", "offset": 1},
        tuning.to_dict(),
    )
    assert original.revise(mode="direct").config == {"mode": "direct"}
    with pytest.raises(ValueError, match="inactive"):
        original.revise(mode="direct", offset=2)


def test_static_arithmetic_checks_untaken_branches_before_registration():
    for expression in (
        "0 if True else unknown",
        "0 if True else unsafe()",
        "2 if True else x.secret",
    ):
        with pytest.raises(ValueError):
            replace(offset(), config={"offset": 0, "expressions": {"value": expression}})
