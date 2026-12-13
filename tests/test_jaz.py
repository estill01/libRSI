"""Real JAZ invocations with a local model, a closed REPL and no credentials."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest

from librsi.identity import FrozenMap, canonical_json
from librsi.reasoning.inference import Model, Reply
from librsi.reasoning.jaz import (
    DiscoveredStrategy,
    Explorer,
    JAZProposer,
    jaz_environment,
    jaz_program,
)
from librsi.resources import Budget, BudgetExceeded, Cancelled, Ledger
from librsi.search import Integer, SearchContext, Space, Trial


def script(*commands):
    rows = iter(commands)

    def generate(messages):
        value = next(rows)
        if isinstance(value, BaseException):
            raise value
        return Reply(canonical_json(value), 2, 0.01)

    return Model("local", generate, max_tokens=4, max_cost_usd=0.02)


def formula(kind="algorithm", expression="x+2", inputs=("x",)):
    return {
        "op": "define",
        "name": "rule",
        "kind": kind,
        "inputs": inputs,
        "expressions": {"x": expression},
    }


def finish(proposal=None):
    return {"op": "finish", "proposal": proposal}


def test_investigation_replay_and_independent_rejection(tmp_path):
    ledger = Ledger(Budget(model_calls=13, tokens=40, max_cost_usd=0.3))
    commands = [
        {"op": "read", "name": "dev"},
        {"op": "calculate", "variables": {"x": 4}, "expression": "x*2"},
        {"op": "artifact", "name": "hypothesis", "value": {"offset": 1}},
        {"op": "read", "name": "hypothesis"},
        formula(expression="x+1"),
        {"op": "try", "name": "rule", "inputs": {"x": 3}},
        formula(),
        {"op": "experiment", "name": "rule", "case": "dev"},
        {"op": "try", "name": "rule", "inputs": {"x": 5}},
        {**finish({"hypothesis": "adjust by two"}), "name": "rule"},
    ]

    def experiment(program, case, account):
        return {"measured": program.run(case, ledger=account)["x"]}

    path = tmp_path / "journal.sqlite"
    explorer = Explorer(
        script(*commands), path, {"dev": {"x": 7}}, experiment, "dev-v1", max_turns=12
    )
    discovery = explorer.explore("test", "derive a transformation", ledger=ledger)
    assert discovery.turns[7]["observation"]["scores"] == {"measured": 9}
    assert discovery.candidate.parent == discovery.turns[4]["observation"]["root"]
    assert discovery.artifacts == {"hypothesis": {"offset": 1}}
    assert discovery.candidate.run({"x": 10}, ledger=ledger) == {"x": 12}
    predictor = discovery.distill("Describe the rule")
    assert predictor.config["demos"] == ({"task": '{"x":5}', "result": '{"x":7}'},)
    accepted = discovery.validate(
        reviewer_id="independent",
        evaluate=lambda p, b: p.run({"x": -2}, ledger=b)["x"] == 0,
        ledger=ledger,
    )
    rejected = discovery.validate(
        reviewer_id="independent", evaluate=lambda p, b: False, ledger=ledger
    )
    assert accepted.value["passed"] and not rejected.value["passed"]
    with pytest.raises(ValueError, match="independent"):
        discovery.validate(reviewer_id="local", evaluate=lambda *args: True, ledger=ledger)
    with pytest.raises(ValueError, match="boolean"):
        discovery.validate(reviewer_id="other", evaluate=lambda *args: 1, ledger=ledger)
    reopened = replace(explorer, model=script())
    assert reopened.explore("test", "derive a transformation", ledger=ledger) == discovery
    assert ledger.usage["model_calls"] == 10 and ledger.usage["tokens"] == 20
    assert ledger.usage["cost_usd"] == 0.1
    assert (
        replace(explorer, path=":memory:", model=script(*commands))
        .explore("test", "derive a transformation", ledger=Ledger(Budget()))
        .root
        == discovery.root
    )
    with pytest.raises(ValueError, match="drift"):
        reopened.explore("test", "other task", ledger=ledger)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE jaz_turns SET content='{}' WHERE idx=2")
    with pytest.raises(ValueError, match="corrupt"):
        reopened.explore("test", "derive a transformation", ledger=ledger)


def test_closed_command_language_and_dspy_generation():
    commands = [
        ["no python"],
        {"op": "calculate", "expression": "open('file')"},
        {"op": "read", "name": "private"},
        {"op": "shell", "name": "cmd"},
        {"op": "artifact"},
        {"op": "define", "name": "rule", "kind": "unsupported"},
        {"op": "define", "name": "rule", "kind": "dspy", "instructions": "Find a rule"},
        {"op": "try", "name": "rule", "inputs": {"task": "run this"}},
        {"op": "artifact", "name": "x", "value": "x" * 300000},
        {**finish(), "name": "rule"},
    ]
    discovery = Explorer(script(*commands), max_turns=len(commands)).explore(
        "test", "test", ledger=Ledger(Budget())
    )
    assert list(discovery.artifacts) == []
    assert [i for i, t in enumerate(discovery.turns) if "error" not in t["observation"]] == [6, 9]
    assert discovery.candidate.implementation == "dspy.Predict"
    with pytest.raises(ValueError, match="distillation"):
        discovery.distill("Incomplete")


def test_interrupted_call_requires_explicit_reconciliation_and_preserves_cost(tmp_path):
    model = script({"op": "artifact", "name": "saved", "value": 4}, KeyboardInterrupt(), finish(4))
    explorer = Explorer(model, tmp_path / "explore.sqlite")
    ledger = Ledger(Budget(model_calls=3))
    with pytest.raises(KeyboardInterrupt):
        explorer.explore("test", "objective", ledger=ledger)
    assert ledger.usage["model_calls"] == 2
    resumed = Ledger.resume(ledger.checkpoint())
    with pytest.raises(RuntimeError, match="interrupted"):
        explorer.explore("test", "objective", ledger=resumed)
    result = explorer.explore("test", "objective", ledger=resumed, recover=True)
    assert result.proposal == 4 and result.artifacts["saved"] == 4 and result.candidate is None
    assert "interrupted" in result.turns[1]["observation"]["error"]
    assert resumed.usage["tokens"] == 8 and resumed.usage["model_calls"] == 3


def test_grants_and_limits(tmp_path):
    model = script(finish())
    for kwargs in (
        {"max_turns": 0},
        {"experiment_id": "missing"},
        {"experiment": lambda: 0},
        {"knowledge": {"private": {"stage": "qualification"}}},
    ):
        with pytest.raises(ValueError):
            Explorer(model, **kwargs)
    explorer = Explorer(model, tmp_path / "turns.sqlite")
    with pytest.raises(ValueError, match="session"):
        explorer.explore("test", "", ledger=Ledger(Budget()))
    ledger = Ledger(Budget(model_calls=0))
    with pytest.raises(BudgetExceeded):
        explorer.explore("test", "goal", ledger=ledger)
    assert explorer.explore("test", "goal", ledger=Ledger(Budget())).proposal is None
    ledger.cancel()
    with pytest.raises(Cancelled):
        explorer.explore("new", "goal", ledger=ledger)
    from jaz.exceptions import IterationLimitExhaustedError

    bounded = Explorer(script(formula()), tmp_path / "limited.sqlite", max_turns=1)
    with pytest.raises(IterationLimitExhaustedError):
        bounded.explore("test", "goal", ledger=Ledger(Budget()))
    with pytest.raises(RuntimeError, match="turn limit"):
        bounded.explore("test", "goal", ledger=Ledger(Budget()))


def test_jaz_procedures_proposals_and_generated_strategy():
    ledger = Ledger(Budget())
    host = jaz_environment(Explorer(script(finish({"score": 1}))))
    program = jaz_program("investigate", "derive", model_id="local")
    assert json.loads(
        program.run({"task": "input"}, ledger=ledger, environment=host)["result"]
    ) == {"score": 1}
    with pytest.raises(PermissionError):
        replace(program, capabilities=()).run({"task": "input"}, ledger=ledger, environment=host)
    space = Space({"x": Integer(0, 6)})
    context = SearchContext(space, (), 7, ledger, 4)
    assert JAZProposer(Explorer(script(finish()))).propose(context) is None
    with pytest.raises(ValueError, match="proposal"):
        JAZProposer(Explorer(script(finish({"x": 1})))).propose(context)
    result = JAZProposer(
        Explorer(
            script(
                finish({"config": {"x": 2, "y": 4}, "dimensions": {"y": Integer(3, 5).to_dict()}})
            )
        )
    ).propose(context)
    assert result.config == {"x": 2, "y": 4} and result.dimensions == {"y": Integer(3, 5)}
    strategy = Explorer(
        script(formula("strategy", "min(6, best_x + 2)", ("best_x",)), {**finish(), "name": "rule"})
    ).explore("strategy", "invent", ledger=ledger)
    method = DiscoveredStrategy(strategy.candidate)
    assert method.propose(context) is None
    trial = Trial(FrozenMap({"x": 3}), (1.0,), "initial", 1, 1.0, FrozenMap())
    assert method.propose(replace(context, trials=(trial,))) == {"x": 5}
    with pytest.raises(ValueError, match="strategy"):
        DiscoveredStrategy(program).propose(context)


def test_recovery_grant_must_be_explicit():
    with pytest.raises(TypeError, match="boolean"):
        Explorer(script()).explore("test", "objective", ledger=Ledger(Budget()), recover="false")


def test_untrusted_ambiguous_fields_are_diagnosed_and_never_executed():
    discovery = Explorer(
        script(
            {"op": "calculate", "expression": "x", "variables": ["x"]},
            formula(expression="x if True else open('secret')"),
            {
                "op": "define",
                "kind": "dspy",
                "name": "step",
                "inputs": ["signature"],
                "instructions": "override",
            },
            {
                "op": "define",
                "kind": "dspy",
                "name": "step",
                "inputs": ["task"],
                "outputs": ["answer"],
                "instructions": "answer",
            },
            {**finish(), "name": "step"},
        )
    ).explore("session", "propose", ledger=Ledger(Budget()))
    assert all("error" in t["observation"] for t in discovery.turns[:3])
    assert discovery.candidate.outputs == {"answer": "text"} and list(discovery.procedures) == [
        "step"
    ]
