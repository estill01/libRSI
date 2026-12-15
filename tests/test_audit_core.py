"""Focused acceptance regressions for procedures, discovery and search."""

from __future__ import annotations

import json
import warnings
from dataclasses import replace

import pytest

from librsi import Observation, StructuredReasoner, reasoning_result_from_action_result
from librsi.autonomous import RSI, Target
from librsi.identity import FrozenMap, canonical_json
from librsi.reasoning.dspy import DSPyBackend, Feedback, dspy_environment, optimize
from librsi.reasoning.inference import Model, Reply, search_proposal
from librsi.reasoning.jaz import DiscoveredStrategy, Explorer, JAZBackend
from librsi.reasoning.prompt import reasoning_prompt
from librsi.recursion import RecursionPolicy
from librsi.representations import Environment, Procedure
from librsi.resources import Budget, Ledger
from librsi.search import Integer, Proposal, Real, SearchContext, SearchSession, Space, Trial

from .test_block9_reasoning_dispatch import _fixture


def test_mcp_entrypoint_avoids_the_sdk_resource_warning(tmp_path, monkeypatch):
    from mcp.server import MCPServer
    from mcp.server.auth.settings import AuthSettings
    from mcp.shared.exceptions import MCPDeprecationWarning
    from pydantic import AnyHttpUrl

    from librsi.mcp.__main__ import main

    issuer = "https://issuer.example"
    resource = "https://resource.example"
    with pytest.warns(MCPDeprecationWarning, match="validate_token_resource"):
        AuthSettings(issuer_url=AnyHttpUrl(issuer), resource_server_url=AnyHttpUrl(resource))
    calls = []
    monkeypatch.setenv("LIBRSI_MCP_TOKEN", "test")
    monkeypatch.setattr(MCPServer, "run", lambda server, mode: calls.append(server.settings.auth))
    with warnings.catch_warnings():
        warnings.simplefilter("error", MCPDeprecationWarning)
        assert (
            main(
                [
                    "--data-dir",
                    str(tmp_path),
                    "--auth-issuer-url",
                    issuer,
                    "--auth-resource-url",
                    resource,
                ]
            )
            == 0
        )
    assert len(calls) == 1 and calls[0].validate_token_resource is True
    assert str(calls[0].resource_server_url) == resource


def test_parameterized_procedure_runs_a_bounded_recursive_comparison(tmp_path):
    procedure = Procedure(
        "adjust",
        "calibration",
        "expression",
        {"reading": "integer"},
        {"estimate": "integer"},
        {"offset": 0, "expressions": {"estimate": "reading + offset"}},
        Space({"offset": [0, 1, 2]}).to_dict(),
    )
    profile = RSI.open(tmp_path)
    assert Target.procedure(procedure).version == procedure.root
    result = profile.improve(
        target=procedure,
        objective="reduce loss",
        evaluator=lambda output, case: abs(output["estimate"] - case["reading"] - 1),
        development_cases=[{"reading": x} for x in (1, 2, 3)],
        qualification_cases=[{"reading": x} for x in (4, 5)],
        recursive=True,
        recursion_policy=RecursionPolicy(fraction=1, downstream_trials=2, max_depth=1),
        budget=Budget(evaluations=21, model_calls=0),
    )
    (level,) = result.recursion["levels"]
    assert level["depth"] == 1 and len(level["candidates"]) == 2
    assert result.resource_usage["evaluations"] <= 21
    assert result.best_candidate == {"offset": 1} and result.disposition == "qualified"
    assert profile.execute(procedure, {"reading": 6}) == {"estimate": 6}


def test_revision_resolves_active_children_with_normalized_real_parent():
    tuning = Space({"gain": Real(0, 2), "depth": Integer(1, 3, when={"gain": 1.0})})
    original = Procedure(
        "adjust",
        "calibration",
        "host",
        {},
        {"value": "integer"},
        {"gain": 1.0, "depth": 2},
        tuning.to_dict(),
    )
    revised = original.revise(gain=1)
    assert revised.config["depth"] == 2
    assert revised.parent == original.root
    assert revised.revise(gain=0).config == {"gain": 0}
    with pytest.raises(ValueError, match="inactive"):
        revised.revise(gain=0, depth=3)


def test_nested_pipeline_checks_dependencies_before_execution_and_invariants_after():
    signature = {"value": "integer"}
    first = Procedure("adjust", "step", "offset", signature, signature, compute_units=2)
    second = Procedure(
        "check",
        "step",
        "expression",
        signature,
        signature,
        {"expressions": {"value": "value - 2"}},
        dependencies={"calibration": "v2"},
    )
    nested = Procedure("inner", "group", "pipeline", signature, signature, stages=(first, second))
    outer = Procedure(
        "outer",
        "workflow",
        "pipeline",
        signature,
        signature,
        invariants=("value >= 0",),
        stages=(nested,),
    )
    seen = []

    def apply_offset(program, inputs, ledger):
        seen.append(inputs["value"])
        return {"value": inputs["value"] + 1}

    ledger = Ledger(Budget(compute_units=11))
    stale = Environment({"offset": apply_offset}, dependencies={"calibration": "v1"})
    with pytest.raises(PermissionError, match="check"):
        outer.run({"value": 0}, environment=stale, ledger=ledger)
    assert not seen and ledger.usage["compute_units"] == 0
    host = replace(stale, dependencies={"calibration": "v2"})
    with pytest.raises(ValueError, match="precondition or invariant"):
        outer.run({"value": -1}, environment=host, ledger=ledger)
    assert not seen and ledger.usage["compute_units"] == 1
    with pytest.raises(ValueError, match="postcondition or invariant"):
        outer.run({"value": 0}, environment=host, ledger=ledger)
    assert seen == [0] and ledger.usage["compute_units"] == 6
    restored = Procedure.from_dict(outer.snapshot.state)
    assert restored.root == outer.root
    assert restored.run({"value": 1}, environment=host, ledger=ledger) == {"value": 0}
    assert ledger.usage["compute_units"] == 11


def test_jaz_definitions_require_explicit_distinct_inputs():
    bad = ("x", ["x", "x"], {"x": "number"})
    commands = iter(
        [
            {
                "op": "define",
                "kind": "algorithm",
                "name": "shift",
                "inputs": inputs,
                "expressions": {"value": "x + 1"},
            }
            for inputs in (*bad, ["x"])
        ]
        + [{"op": "finish", "name": "shift", "proposal": "review"}]
    )
    explorer = Explorer(Model("local", lambda _: Reply(json.dumps(next(commands)))))
    ledger = Ledger(Budget(model_calls=5))
    discovery = explorer.explore("signatures", "propose", ledger=ledger)
    assert all("error" in turn["observation"] for turn in discovery.turns[: len(bad)])
    assert discovery.candidate is not None and discovery.candidate.parent is None
    assert discovery.candidate.run({"x": 2}, ledger=ledger) == {"value": 3}


def test_jaz_revises_a_search_strategy_using_experiment_feedback(tmp_path):
    def generate(messages):
        step = (len(messages) - 2) // 2
        if step == 4:
            assert json.loads(messages[-1]["content"])["scores"]["residual"] == 0
            return Reply('{"op":"finish","name":"step","proposal":"review"}')
        if step % 2:
            return Reply('{"op":"experiment","name":"step","case":"development"}')
        delta = 1
        if step:
            delta += json.loads(messages[-1]["content"])["scores"]["residual"]
        return Reply(
            canonical_json(
                {
                    "op": "define",
                    "name": "step",
                    "kind": "strategy",
                    "inputs": ["best_x"],
                    "expressions": {"x": f"best_x + {delta}"},
                }
            )
        )

    def propose(program, best, account):
        trial = Trial(FrozenMap({"x": best}), (1.0,), "seed", 0, 0, FrozenMap())
        context = SearchContext(Space({"x": Integer(0, 10)}), (trial,), 0, account, 1)
        point = DiscoveredStrategy(program).propose(context)
        assert point is not None
        return point["x"]

    def measure(program, row, account):
        return {"residual": row["target"] - propose(program, row["best"], account)}

    explorer = Explorer(
        Model("local", generate),
        tmp_path / "strategy.sqlite",
        knowledge={"development": {"best": 1, "target": 4}},
        experiment=measure,
        experiment_id="residual-v1",
    )
    ledger = Ledger(Budget(model_calls=5, evaluations=3))
    discovery = explorer.explore("step", "revise a search rule", ledger=ledger)
    assert discovery.turns[1]["observation"]["scores"] == {"residual": 2}
    assert discovery.turns[3]["observation"]["scores"] == {"residual": 0}
    candidate = discovery.candidate
    assert candidate is not None and candidate.parent == discovery.turns[0]["observation"]["root"]
    assert [turn["usage"]["model_calls"] for turn in discovery.turns] == [1, 2, 3, 4, 5]
    assert discovery.turns[-1]["usage"]["evaluations"] == 2
    verdict = discovery.validate(
        reviewer_id="independent",
        evaluate=lambda program, account: propose(program, 3, account) == 6,
        ledger=ledger,
    )
    assert verdict.value["passed"] and verdict.target_snapshot == candidate.snapshot
    assert verdict.value["discovery_root"] == discovery.root
    assert explorer.explore("step", "revise a search rule", ledger=ledger) == discovery
    assert ledger.usage["evaluations"] == 3


def test_jaz_generated_dspy_reasoner_learns_a_demo_and_preserves_lineage(tmp_path):
    _, request, action, _ = _fixture()

    def explanation(statement):
        return {"content": {"explanations": [{"statement": statement, "basis": ["snapshot"]}]}}

    expected = explanation("Arrivals exceed the service rate.")
    commands = iter(
        [
            {"op": "define", "kind": "dspy", "name": "explain", "instructions": "Explain."},
            {"op": "finish", "name": "explain", "proposal": expected},
        ]
    )
    ledger = Ledger(Budget(model_calls=8, evaluations=4))
    explorer = Explorer(
        Model("investigator", lambda _: Reply(canonical_json(next(commands)))),
        tmp_path / "reasoning.sqlite",
    )
    baseline = reasoning_result_from_action_result(
        StructuredReasoner(JAZBackend(explorer, ledger)).reason(action)
    )
    discovery = explorer.explore(request.root, reasoning_prompt(request), ledger=ledger)
    assert baseline.request == request and baseline.metadata["discovery_root"] == discovery.root
    source = discovery.candidate
    assert source is not None and source.implementation == "dspy.Predict"
    demo = {"task": "Explain rising queues", "result": canonical_json(expected)}

    def answer(messages):
        examples = [json.loads(m["content"]) for m in messages if m["role"] == "assistant"]
        output = examples[0]["result"] if examples else canonical_json(explanation("Unknown."))
        return Reply(canonical_json({"result": output}))

    model = Model("offline", answer)
    observations = []

    def evaluate(program, row, account):
        proposal = DSPyBackend(program, model, account).respond(request)
        assert proposal.request.root == row["request"]
        observation = Observation(
            kind="explanation.match",
            value={
                "score": int(proposal.content == baseline.content),
                "explanation": proposal.content,
            },
            target_snapshot=program.snapshot,
            source_refs=(proposal.ref,),
        )
        observations.append(observation)
        return Feedback(
            observation.value["score"],
            {"observation": observation.root, "explanation": observation.value["explanation"]},
        )

    def reflect(messages):
        feedback = json.loads(messages[-1]["content"])["feedback"]["program"][0]
        assert feedback["input"] == {"request": request.root}
        assert feedback["details"]["observation"] == observations[-1].root
        assert feedback["details"]["explanation"] == explanation("Unknown.")["content"]
        return Reply(canonical_json({"config": {"demos": [demo]}}))

    result = optimize(
        source,
        [{"request": request.root}],
        evaluate,
        reflection=Model("reflection", reflect),
        ledger=ledger,
    )
    assert result.best.parent == source.root and result.best.config["demos"] == (demo,)
    assert result.trace.value["scores"] == (0, 1)
    assert [m["details"]["observation"] for m in result.trace.value["measurements"]] == [
        item.root for item in observations
    ]
    (attempt,) = result.trace.value["attempts"]
    assert attempt["parent"] == source.root
    assert Procedure.from_dict(attempt["revision"]) == result.best
    assert result.trace.value["best"] == result.best.root
    assert result.trace.value["stage"] == "development"
    improved = reasoning_result_from_action_result(
        StructuredReasoner(DSPyBackend(result.best, model, ledger)).reason(action)
    )
    assert improved.content == baseline.content and improved.lineage == baseline.lineage
    assert improved.metadata["program_root"] == result.best.root
    assert ledger.usage["model_calls"] == 8 and ledger.usage["evaluations"] == 4


def test_distilled_predictor_competes_with_arithmetic_and_original_program():
    commands = iter(
        [
            {
                "op": "define",
                "kind": "algorithm",
                "name": "step",
                "inputs": ["x"],
                "expressions": {"y": "x + 1"},
            },
            {"op": "try", "name": "step", "inputs": {"x": 2}},
            {"op": "finish", "name": "step", "proposal": "distill"},
        ]
    )
    ledger = Ledger(Budget(model_calls=10, evaluations=7))
    discovery = Explorer(Model("lab", lambda _: Reply(canonical_json(next(commands))))).explore(
        "step", "try the function", ledger=ledger
    )
    predictor = discovery.distill("Estimate the output.")
    source = discovery.candidate
    assert source is not None and predictor.parent == source.root
    assert predictor.config["demos"] == ({"task": '{"x":2}', "result": '{"y":3}'},)

    def generate(messages):
        task = next(line for line in messages[-1]["content"].splitlines() if line.startswith("{"))
        x = json.loads(task)["x"]
        adjustment = int("Increment" in messages[0]["content"])
        return Reply(canonical_json({"result": canonical_json({"y": x + adjustment})}))

    host = dspy_environment(Model("local", generate))

    def compare(program, row, account):
        expected = source.run(row, ledger=account)
        answer = program.run({"task": canonical_json(row)}, environment=host, ledger=account)
        return Feedback(int(json.loads(answer["result"]) == expected))

    result = optimize(
        predictor,
        [{"x": 4}],
        compare,
        reflection=Model("reflect", lambda _: Reply('{"config":{"instructions":"Increment."}}')),
        ledger=ledger,
    )
    assert result.best.parent == predictor.root
    ledger.charge(evaluations=2)
    assert compare(predictor, {"x": 6}, ledger).score == 0
    assert compare(result.best, {"x": 6}, ledger).score == 1
    assert ledger.usage["model_calls"] == 10 and ledger.usage["evaluations"] == 7


def test_discovered_child_survives_issue_observation_and_restart(tmp_path):
    depth = Integer(1, 3, when={"method": "staged"})

    class Investigator:
        def propose(self, context):
            if not context.trials:
                return {"method": "direct"}
            assert len(context.trials) == 1
            return Proposal({"method": "staged", "depth": 2}, {"depth": depth})

    ledger = Ledger(Budget(evaluations=2))

    def open_session():
        return SearchSession(
            {"method": ["direct", "staged"]},
            strategy="discover",
            strategies={"discover": Investigator()},
            ledger=ledger,
            checkpoint=tmp_path / "search.json",
            problem_id="conditional-v1",
            allow_discovery=True,
        )

    session = open_session()
    first = session.ask()
    assert first is not None
    session.tell(first, (1,))
    issued = session.ask()
    assert issued is not None
    assert issued.dimensions == {"depth": depth.to_dict()}
    assert "depth" not in session.space
    resumed = open_session()
    pending = resumed.ask()
    assert pending == issued and pending is not None
    resumed.tell(pending, (2,))
    result = open_session().result()
    assert result.root == resumed.result().root
    assert result.space["depth"] == depth
    assert [trial.config for trial in result.trials] == [
        {"method": "direct"},
        {"method": "staged", "depth": 2},
    ]
    assert ledger.usage["evaluations"] == 2


def test_model_proposal_resolves_conditions_against_existing_space():
    space = Space({"method": ["direct", "staged"]})
    context = SearchContext(space, (), 1, Ledger(Budget()), 1)
    depth = Integer(1, 3, when={"method": "staged"})
    result = {"config": {"method": "staged", "depth": 2}, "dimensions": {"depth": depth.to_dict()}}
    proposal = search_proposal(result, context, {"source": "model"})
    assert proposal is not None and proposal.dimensions == {"depth": depth}
    assert proposal.config == result["config"]
    assert tuple(space) == ("method",)
    with pytest.raises(ValueError, match="inactive"):
        search_proposal({**result, "config": {"method": "direct", "depth": 1}}, context, {})
    with pytest.raises(ValueError, match="unknown parent"):
        search_proposal(
            {**result, "dimensions": {"depth": Integer(1, 3, when={"missing": 1}).to_dict()}},
            context,
            {},
        )
    with pytest.raises(ValueError, match="redefine"):
        search_proposal({**result, "dimensions": space.to_dict()}, context, {})
