"""The optimizer owns proposals only. All scores here are development observations."""

from __future__ import annotations

import json
from dataclasses import replace
from threading import Barrier

import pytest

from librsi.identity import digest
from librsi.resources import Budget, BudgetExceeded, Cancelled, Ledger
from librsi.search import (
    Bayesian,
    Choice,
    ConstraintStrategy,
    Evolution,
    Grid,
    Hybrid,
    Integer,
    Local,
    Proposal,
    Quadratic,
    Real,
    SearchContext,
    SearchSession,
    Space,
    characterize,
    search,
    selector_defaults,
    selector_space,
)


def account(evaluations=8, **limits):
    return Ledger(Budget(evaluations=evaluations, **limits))


def objective(config):
    return (-((config["x"] - 0.3) ** 2),)


def test_conditionals_structures_and_portable_identity():
    space = Space(
        {
            "network": Choice([{"nodes": ["a"]}, {"nodes": ["a", "b"]}], when={"kind": "graph"}),
            "kind": ["linear", "graph"],
            "scale": Real(-1, 1, points=3, when={"kind": "linear"}),
            "layers": Integer(2, 3, when={"network": {"nodes": ["a", "b"]}}),
        }
    )
    copy = Space.from_dict(json.loads(json.dumps(space.to_dict())))
    assert space.root == copy.root == digest(space.to_dict())
    assert characterize(space) == {
        "real": 1,
        "integer": 1,
        "choices": 2,
        "conditional": 3,
        "structural": True,
    }
    points = tuple(space.grid())
    assert len(points) == len(set(points)) == 6
    assert all(copy.validate(p) == p for p in points)
    assert len({digest(space.sample(i)) for i in range(10)}) > 1
    assert all(copy.validate(space.sample(i)) == space.validate(copy.sample(i)) for i in range(20))
    assert all("layers" not in p or len(p["network"]["nodes"]) == 2 for p in points)
    result = search(space, lambda c: (len(c),), ledger=account(), strategy="grid")
    assert result.stop_reason == "exhausted"
    assert result.best is not None
    assert result.best.config["layers"] in (2, 3)
    with pytest.raises(ValueError, match="continuous"):
        search(space, objective, ledger=account(), strategy="exhaustive")
    with pytest.raises(ValueError, match="inactive"):
        copy.validate({"kind": "graph", "network": {"nodes": ["a"]}, "scale": 0})
    with pytest.raises(ValueError, match="missing active"):
        copy.validate({"kind": "linear"})
    with pytest.raises(ValueError, match="unknown parent"):
        Space({"x": Integer(1, 3, when={"missing": False})})
    with pytest.raises(ValueError, match="canonical type"):
        Space({"x": Real(0, 1), "y": Choice([1], when={"x": 1})})
    with pytest.raises(ValueError, match="redefine"):
        space.extend({"kind": Integer(1, 2)})
    with pytest.raises(ValueError, match="unrecognized"):
        Space.from_dict({"x": {"kind": "unsupported"}})


@pytest.mark.parametrize(
    "invalid",
    [
        lambda: Space({}),
        lambda: Space({"": [1]}),
        lambda: Space({"x": "abc"}),
        lambda: Integer(0, False),
        lambda: Integer(1, 2).normalize(2.0),
        lambda: Real(1, 1),
        lambda: Real(0, float("inf")),
        lambda: Real(0, 1, 1),
        lambda: Real(1, 2).normalize(True),
        lambda: Choice([1, 1]),
        lambda: Choice([]),
        lambda: Choice([False]).normalize(0),
    ],
)
def test_reject_ill_defined_dimensions(invalid):
    with pytest.raises(ValueError):
        invalid()


def test_budget_pareto_equivalence_and_explicit_abstention():
    ledger = account()
    result = search(
        {"x": Integer(-40, 8)},
        lambda c: (c["x"], -c["x"]),
        ledger=ledger,
        strategy="exhaustive",
        feasible=lambda c: c["x"] >= 0,
        equivalent=lambda c: c["x"] // 2,
        exclude=({"x": 2},),
    )
    assert result.stop_reason == "exhausted"
    assert [t.config["x"] for t in result.front] == [0, 4, 6, 8]
    assert result.best is not None
    assert result.trials == result.front and result.best.scores == (8, -8)
    assert ledger.usage["evaluations"] == 4
    # A pair of incomparable objectives and an exact tie must all survive.
    scores = [(0, 0), (1, 1), (1, 1), (0, 2), (-1, -1)]
    result = search({"x": Integer(0, 4)}, lambda c: scores[c["x"]], ledger=ledger, strategy="grid")
    assert [t.config["x"] for t in result.front] == [1, 2, 3]
    assert result.stop_reason == "budget"
    assert search({"x": [1]}, objective, ledger=ledger).best is None

    class Abstain:
        def propose(self, context):
            return None

    result = search(
        {"x": [1]}, objective, ledger=account(), strategy="custom", strategies={"custom": Abstain()}
    )
    assert result.stop_reason == "abstained" and result.best is None
    assert (
        search(
            {"x": Real(0, 1, 2)},
            objective,
            ledger=account(),
            strategy="grid",
            exclude=[{"x": 0}, {"x": 1}],
        ).best
        is None
    )


def test_ticket_binding_manual_iteration_and_cancellation():
    ledger = account(4)
    session = SearchSession({"x": Integer(0, 4)}, ledger=ledger, strategy="grid", baseline=(0.0,))
    first, second = session.ask(), session.ask()
    assert first is not None
    assert second is not None
    for invalid in (second, replace(first)):
        with pytest.raises(ValueError, match="outstanding"):
            session.tell(invalid, (0,))
    for wrong in ((), (float("nan"),), (True,), (1, 2)):
        with pytest.raises(ValueError, match="score"):
            session.tell(first, wrong)
    session.tell(first, (0,))
    assert session.tell(second, (1,)).reward == 1.0
    assert session.result().stop_reason == "paused"
    assert ledger.usage["evaluations"] == 2
    ledger.cancel()
    with pytest.raises(Cancelled):
        session.ask()


def test_parallel_evaluations_accept_in_issue_order():
    barrier = Barrier(2, timeout=10)

    def evaluate(point):
        barrier.wait()
        return (point["x"],)

    result = search(
        {"x": Integer(0, 5)}, evaluate, strategy="exhaustive", ledger=account(6), workers=2
    )
    assert result.stop_reason == "budget"
    assert [trial.scores for trial in result.trials] == [(i,) for i in range(6)]
    only = search({"x": [1]}, objective, strategy="exhaustive", ledger=account(), workers=3)
    assert len(only.trials) == 1


def test_shared_nested_ledger_and_proposal_only_context():
    class Provider:
        def propose(self, context):
            context.ledger.charge(model_calls=1, tokens=3)
            assert context.remaining == 3 - len(context.trials)
            return {"x": len(context.trials)}

    ledger = account(3, model_calls=1, tokens=100)
    with pytest.raises(BudgetExceeded):
        search(
            {"x": Integer(0, 3)},
            objective,
            ledger=ledger,
            strategy="external",
            strategies={"external": Provider()},
        )
    assert ledger.usage["model_calls"] == 1
    assert ledger.child("external").usage["evaluations"] == 1
    assert ledger.usage["tokens"] == 3


def test_checkpoint_recovery_rejects_drift_and_changed_observations(tmp_path):
    checkpoint = tmp_path / "nested" / "development.json"
    space = {"x": Real(-2, 2)}
    options = {"checkpoint": checkpoint, "problem_id": "score-v1", "seed": 5}
    visited = []

    def record(point):
        visited.append(point)
        return objective(point)

    partial = search(space, record, ledger=account(16), max_trials=8, **options)
    assert partial.stop_reason == "limit"
    resumed = search(space, record, ledger=account(8), **options)
    uninterrupted = search(space, objective, ledger=account(16), seed=5)
    assert resumed.root == uninterrupted.root
    assert len(visited) == len(set(visited)) == 16
    assert resumed.best is not None
    assert resumed.front and resumed.best.scores[0] == pytest.approx(0, abs=1e-8)
    for changed in ({"seed": 6}, {"problem_id": "score-v2"}, {"selector": {"transfer": 0.1}}):
        with pytest.raises(ValueError, match="identity"):
            search(space, record, ledger=account(), **{**options, **changed})
    valid = json.loads(checkpoint.read_text())
    valid["data"]["trials"][0]["scores"] = [-999.0]
    checkpoint.write_text(json.dumps(valid))
    with pytest.raises(ValueError, match="identity"):
        search(space, record, ledger=account(), **options)
    for field, value, message in (
        ("methods", ["fake"], "unavailable"),
        ("methods", ["random"], "proposal"),
    ):
        changed = {**valid["data"], field: value}
        checkpoint.write_text(json.dumps({"data": changed, "root": digest(changed)}))
        with pytest.raises(ValueError, match=message):
            search(space, record, ledger=account(), **options)
    valid["data"]["trials"][0]["reward"] = 0.42
    valid["root"] = digest(valid["data"])
    checkpoint.write_text(json.dumps(valid))
    with pytest.raises(ValueError, match="observation"):
        search(space, record, ledger=account(), **options)


def test_unlisted_dimensions_require_authorization_and_survive_restart(tmp_path):
    class Investigator:
        def propose(self, context):
            if "order" in context.space:
                return {"x": 2, "order": 1}
            return Proposal(
                {"x": 1, "order": 2}, {"order": Integer(1, 3)}, {"discovery_id": "idea-1"}
            )

    params = {
        "space": {"x": [1, 2]},
        "strategies": {"discover": Investigator()},
        "strategy": "discover",
        "evaluate": lambda config: (config["x"] + config["order"],),
        "problem_id": "discovery-v1",
        "checkpoint": tmp_path / "state.json",
        "workers": 2,
    }
    with pytest.raises(ValueError, match="discovery is disabled"):
        search(**params, ledger=account())
    first = search(**params, ledger=account(2), allow_discovery=True)
    assert first.space["order"] == Integer(1, 3)
    assert [t.config["order"] for t in first.trials] == [2, 1]
    second = search(**params, ledger=account(), allow_discovery=True)
    assert second.trials[0].provenance["discovery_id"] == "idea-1"
    assert second.space.root == first.space.root and first.trials == second.trials


def test_scipy_z3_and_optuna_receive_bounded_structured_assessments():
    fit = search({"x": Real(-1, 1)}, objective, ledger=account(4), strategy="scipy")
    assert fit.best is not None
    assert fit.best.config["x"] == pytest.approx(0.3, abs=1e-6)
    fit = search(
        {"x": Integer(-9, 9)},
        lambda c: (-((c["x"] + 3) ** 2),),
        ledger=account(7),
        strategy="scipy",
    )
    assert fit.best is not None
    assert fit.best.config["x"] == -3
    assert not search({"x": [1]}, objective, ledger=account(), strategy="scipy").trials
    assert not search({"x": Real(0, 1)}, objective, ledger=account(), strategy="constraint").trials
    bounded = search(
        {"x": Integer(0, 9), "y": Integer(0, 9)},
        objective,
        ledger=account(),
        strategy="linear",
        strategies={"linear": ConstraintStrategy(lambda v: 2 * v["x"] + v["y"] == 5)},
        exclude=[{"x": 2, "y": 1}],
    )
    assert {tuple(t.config[k] for k in ("x", "y")) for t in bounded.trials} == {(0, 5), (1, 3)}
    discrete = search(
        {"x": Integer(1, 5)},
        objective,
        ledger=account(),
        strategy="constraint",
        feasible=lambda c: c["x"] > 3,
    )
    assert {t.config["x"] for t in discrete.trials} == {4, 5}
    conditional = Space(
        {
            "x": Real(-1, 1),
            "layout": [{"a": 2}, {"a": 3}],
            "z": Integer(1, 5, when={"layout": {"a": 3}}),
        }
    )
    observed = search(
        conditional, lambda c: (-(c["x"] ** 2), len(c)), ledger=account(6), strategy="bayesian"
    )
    assert len(observed.trials) == 6
    assert all(conditional.validate(t.config) == t.config for t in observed.trials)


def test_adaptive_search_allocates_then_synthesizes_and_transfers():
    space = Space({"x": Real(-2, 2)})
    original = selector_defaults()
    assert selector_space().validate({k: original[k] for k in selector_space()})
    initial = search(space, objective, ledger=account(14), selector=original, baseline=(-9,))
    assert original == selector_defaults()
    assert len(initial.strategies) >= 4
    assert initial.trials[0].strategy == "scipy"
    methods = initial.selector["programs"]
    assert len(methods) >= 2
    assert any(t.strategy in methods for t in initial.trials)
    state = json.loads(json.dumps(initial.selector))
    learned = search({"x": Real(-1, 1)}, objective, ledger=account(8), selector=state)
    assert any(t.forecast["prior_weight"] > 0 for t in learned.trials)
    assert all(
        0 < t.forecast["uncertainty"] <= 0.5 and t.forecast["information_gain"] > 0
        for t in learned.trials
    )
    assert learned.selector != state and initial.selector == state
    changed = search(space, objective, ledger=account(), selector=state, family="new conditions")
    assert all(t.forecast["prior_weight"] == 0 for t in changed.trials)
    for name in methods:
        reused = search(space, objective, ledger=account(3), selector=state, strategy=name)
        assert reused.trials and reused.strategies == (name,)
    stalled = search(space, lambda c: (0,), ledger=account(50), selector={"patience": 2})
    assert stalled.stop_reason == "stagnation"
    assert len(stalled.trials) == 4


def test_mutation_crossover_local_and_constraint_variants():
    space = Space(
        {
            "x": Real(0, 1),
            "y": Integer(0, 9),
            "mode": ["a", "b"],
            "z": Choice([1, 2], when={"mode": "a"}),
        }
    )
    mixed = search(
        space, lambda c: (c["x"], c["y"]), ledger=account(10), strategy=["local", "evolution"]
    )
    assert {"local", "evolution"} == set(mixed.strategies)
    context = SearchContext(space, mixed.trials, 13, account(), 3)
    assert Grid().propose(context)
    assert list(Grid().first_eligible(context, lambda _: False) or []) == []
    assert Quadratic().propose(context) is None
    assert ConstraintStrategy().propose(context) is None
    for method in (
        Local(),
        Evolution(),
        Hybrid(("random", "evolution"), ["mean", "left", "right"]),
        Bayesian(),
    ):
        assert space.validate(method.propose(context))
    assert space.validate(Evolution().propose(replace(context, trials=())))
    assert space.validate(Local().propose(replace(context, trials=())))
    tiny = search({"x": Integer(0, 0)}, objective, ledger=account(), strategy="local")
    assert len(tiny.trials) == 1


@pytest.mark.parametrize(
    "options",
    [
        {"seed": True},
        {"max_trials": -1},
        {"checkpoint": "unversioned"},
        {"strategy": "unsupported"},
        {"strategy": []},
        {"strategies": {"random": object()}},
        {"selector": {"version": 2}},
        {"selector": {"history": []}},
        {"selector": {"history": {"problem": 5}}},
        {"selector": {"history": {"problem": {"random": [3]}}}},
        {
            "selector": {
                "programs": {"wrong": {"parents": ["local", "random"], "expression": "noise"}}
            }
        },
        {
            "selector": {
                "programs": {"wrong": {"parents": ["local", "random"], "expression": ["unknown"]}}
            }
        },
        {
            "selector": {
                "programs": {"wrong": {"parents": ["foreign", "random"], "expression": "noise"}}
            }
        },
        {"workers": 0},
        {"allow_discovery": 1},
    ],
)
def test_reject_invalid_search_or_policy(options):
    with pytest.raises(ValueError):
        search({"x": [1]}, objective, ledger=account(), **options)


def test_interrupt_pending_provider_restores_exact_ticket_and_last_charge(tmp_path):
    class OneShot:
        def propose(self, context):
            assert context.ledger.usage["model_calls"] == 0
            context.ledger.charge(model_calls=1)
            return Proposal({"x": 0.4}, provenance={"trace": "one-shot"})

    options = {
        "space": {"x": Real(-1, 1)},
        "strategy": "once",
        "strategies": {"once": OneShot()},
        "problem_id": "fixed-call-v1",
        "checkpoint": tmp_path / "pending",
    }
    ledger = account(1, model_calls=1)

    def interrupt(config):
        assert config["x"] == 0.4
        assert ledger.remaining_evaluations == 0
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        search(**options, evaluate=interrupt, ledger=ledger)
    revived = Ledger.resume(ledger.checkpoint())
    with pytest.raises(ValueError, match="outstanding"):
        search(**options, evaluate=objective, ledger=revived, max_trials=0)
    result = search(**options, evaluate=objective, ledger=revived)
    assert result.best is not None
    assert result.best.provenance["trace"] == "one-shot"
    assert len(result.trials) == 1
    assert revived.usage["model_calls"] == revived.usage["evaluations"] == 1
    assert json.loads(options["checkpoint"].read_text())["data"]["outstanding"] == []


def test_resume_partly_completed_parallel_batch(tmp_path):
    ledger = account(4)
    options = {
        "space": {"x": [0, 1, 2, 3]},
        "ledger": ledger,
        "strategy": "grid",
        "problem_id": "parallel-v1",
        "checkpoint": tmp_path / "partial",
    }
    session = SearchSession(**options)
    tickets = [session.ask() for _ in range(4)]
    assert tickets[0] is not None
    session.tell(tickets[0], objective(tickets[0].config))
    restarted = SearchSession(**options)
    for expected in tickets[1:]:
        restored = restarted.ask()
        assert restored is not None
        assert restored == expected
        restarted.tell(restored, objective(restored.config))
    assert restarted.ask() is None
    assert len(restarted.result().trials) == 4
    assert ledger.usage["evaluations"] == 4


def test_nested_numerical_work_charged_as_bounded_compute():
    master = account(1, compute_units=4)
    master.charge(evaluations=1)
    with pytest.raises(ValueError, match="explicitly bound"):
        search({"x": [1]}, objective, ledger=master, evaluation_meter="compute_units")
    result = search(
        {"x": Real(-1, 1)},
        lambda c: (0, *objective(c)),
        ledger=master.child("numeric"),
        evaluation_meter="compute_units",
        max_trials=4,
        strategy="scipy",
    )
    assert result.best is not None
    assert result.best.config["x"] == pytest.approx(0.3, abs=1e-6)
    assert master.usage["compute_units"] == 4 and master.usage["evaluations"] == 1
    with pytest.raises(BudgetExceeded):
        search({"x": [1]}, objective, ledger=master, evaluation_meter="compute_units", max_trials=1)


def test_rederive_policy_and_forecast_even_after_outer_checksum_changes(tmp_path):
    import copy

    from librsi.search import pareto

    path = tmp_path / "checked"
    options = {"space": {"x": Real(0, 1)}, "problem_id": "tested-v1", "checkpoint": path}
    session = SearchSession(**options, ledger=account(2))
    ticket = session.ask()
    assert ticket is not None
    session.tell(ticket, objective(ticket.config))
    session.ask()
    original = json.loads(path.read_text())["data"]
    for change, message in [
        (lambda data: data["selector"].update(exploration=2.0), "selector state"),
        (lambda data: data["trials"][0]["forecast"].update(index=3.0), "forecast"),
        (
            lambda data: data["outstanding"][0]["forecast"].update(observations=42),
            "observation order",
        ),
        (lambda data: data["outstanding"][0].update(operation_id=None), "outstanding evaluation"),
    ]:
        document = copy.deepcopy(original)
        change(document)
        path.write_text(json.dumps({"data": document, "root": digest(document)}))
        with pytest.raises(ValueError, match=message):
            SearchSession(**options, ledger=account(2))
    projection = session.result()
    bound = projection.root
    state = projection.selector
    state["history"].clear()
    assert projection.root == bound and projection.selector["history"]
    assert projection.best is not None
    with pytest.raises(ValueError, match="dimensions"):
        pareto([projection.best, replace(projection.best, scores=(0.0, 1.0))])
