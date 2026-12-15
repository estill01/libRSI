"""Fixed-budget selector comparisons and private GEPA failure replay."""

from __future__ import annotations

import math

import pytest

from librsi.records import Observation
from librsi.resources import Budget, Ledger
from librsi.search import Real, SearchSession, search


def test_exploration_pays_for_untried_methods_at_equal_development_cost():
    def pair(exploration, *, parallel=False):
        ledger = Ledger(Budget(evaluations=2))
        session = SearchSession(
            {"x": Real(-2, 2)},
            ledger=ledger,
            family="unseen",
            selector={"diversity": 0, "exploration": exploration},
            baseline=(0,),
        )
        first = session.ask()
        assert first is not None and first.strategy == "scipy"
        if not parallel:
            session.tell(first, (1,))
        second = session.ask()
        assert second is not None
        if parallel:
            session.tell(first, (1,))
        session.tell(second, (1,))
        assert session.ask() is None and ledger.usage["evaluations"] == 2
        return second

    greedy, mild, high = (pair(weight) for weight in (0, 1, 2))
    # One positive observation leaves Beta(2, 1) and gain 1 for SciPy.
    # The untried local method has Beta(1, 1) and expected gain zero.
    assert greedy.strategy == mild.strategy == "scipy"
    assert greedy.forecast["index"] == pytest.approx(5 / 6)
    assert mild.forecast["index"] == pytest.approx(5 / 6 + math.sqrt(math.log(3) / 2))
    assert high.strategy == "local"
    assert high.forecast["index"] == pytest.approx(1 / 4 + 2 * math.sqrt(math.log(3)))
    assert high.forecast["index"] > 5 / 6 + 2 * math.sqrt(math.log(3) / 2)
    # A pending ticket decreases the exploration bonus without fabricating feedback.
    queued, spread = pair(0, parallel=True), pair(1, parallel=True)
    assert queued.strategy == "scipy" and spread.strategy == "local"
    assert spread.forecast["observations"] == queued.forecast["observations"] == 0
    assert spread.forecast["index"] == pytest.approx(1 / 4 + math.sqrt(math.log(2)))
    assert spread.forecast["uncertainty"] == queued.forecast["uncertainty"]


def test_changed_family_matches_the_entire_cold_schedule_including_reinvented_methods():
    def run(family, optimum, selector=None):
        ledger = Ledger(Budget(evaluations=9))
        result = search(
            {"x": Real(-2, 2)},
            lambda c: (-((c["x"] - optimum) ** 2),),
            family=family,
            selector=selector,
            baseline=(-9,),
            seed=0,
            ledger=ledger,
        )
        assert len(result.trials) == ledger.usage["evaluations"] == 9
        return result

    training = run("source", 0.1)
    state = training.selector
    compatible = run("source", 0.2, state)
    changed = run("holdout", 0.2, state)
    cold = run("holdout", 0.2)
    prior, initial = compatible.trials[0].forecast, changed.trials[0].forecast
    assert prior["prior_weight"] > 0
    assert prior["uncertainty"] < initial["uncertainty"]
    assert initial["context"] != prior["context"]
    assert initial["expected_gain"] == 0 and initial["success_probability"] == 0.5
    assert initial["uncertainty"] == pytest.approx(math.sqrt(1 / 12))
    assert initial["information_gain"] == pytest.approx(1 / 36)
    assert all(t.forecast["prior_weight"] == 0 for t in changed.trials)
    assert set(cold.strategies).intersection(state["programs"])
    assert changed.trials == cold.trials
    assert (
        changed.selector["history"][initial["context"]]
        == cold.selector["history"][initial["context"]]
    )
    assert training.selector == state


def test_legacy_catalog_prefix_replays_strictly_without_recharging_the_pending_ticket(tmp_path):
    import copy
    import json

    from librsi.identity import digest

    space = {"x": Real(-2, 2)}
    prior = search(
        space,
        lambda c: (-((c["x"] - 0.1) ** 2),),
        ledger=Ledger(Budget(evaluations=9)),
        selector={"patience": 4},
        family="source",
        baseline=(-9,),
    )
    ledger = Ledger(Budget(evaluations=9))
    path = tmp_path / "catalog.json"
    options = dict(
        space=space,
        selector=prior.selector,
        ledger=ledger,
        family="holdout",
        baseline=(-9,),
        checkpoint=path,
        problem_id="quadratic-v1",
    )
    session = SearchSession(**options)

    def evaluate(ticket):
        return (-((ticket.config["x"] - 0.2) ** 2),)

    for _ in range(4):
        ticket = session.ask()
        assert ticket is not None
        session.tell(ticket, evaluate(ticket))
    pending = session.ask()
    assert pending is not None and pending.strategy == "evolution"
    # At this boundary the old implementation issued exactly the same fifth
    # ticket. Its method list omitted the rediscovered tree.
    prefix = json.loads(path.read_text())["data"]
    prefix.pop("legacy_catalog_trials")
    rediscovered = prefix["methods"].pop()
    assert rediscovered in prior.selector["programs"]

    def write(data):
        path.write_text(json.dumps({"data": data, "root": digest(data)}))

    for invalid in ("forecast", "count", "current"):
        changed = copy.deepcopy(prefix)
        if invalid == "forecast":
            changed["outstanding"][0]["forecast"]["index"] = 100
        else:
            changed["legacy_catalog_trials"] = 6 if invalid == "count" else 0
        write(changed)
        with pytest.raises(ValueError, match="forecast|catalog trial count|selector state"):
            SearchSession(**options)
    write(prefix)
    resumed = SearchSession(**options)
    ticket = resumed.ask()
    assert ticket == pending and ledger.usage["evaluations"] == 5
    resumed.tell(ticket, evaluate(ticket))
    while ticket := resumed.ask():
        resumed.tell(ticket, evaluate(ticket))
    result = resumed.result()
    assert result.trials[6].strategy in prior.selector["programs"]
    assert result.trials[6].strategy != rediscovered
    assert json.loads(path.read_text())["data"]["legacy_catalog_trials"] == 5
    assert SearchSession(**options).result().trials == result.trials
    assert ledger.usage["evaluations"] == len(result.trials) == 9


def test_gepa_failed_second_edit_replays_exact_lineage_and_charges_once():
    import json
    from dataclasses import replace

    from librsi import record_from_dict
    from librsi.identity import thaw
    from librsi.reasoning.dspy import Feedback, dspy_program, optimize, replay_failure
    from librsi.reasoning.inference import Model, Reply
    from librsi.representations import Procedure

    source = dspy_program("policy", "Initial.")
    corrected = '{"config":{"instructions":"Revision."}}'
    rejected = '{"config":{"other":"private-invalid-text"}}'
    responses = iter((corrected, rejected))
    calls = []
    traces: list[Observation] = []
    account = Ledger(Budget(evaluations=12, model_calls=2, tokens=12, max_cost_usd=0.5))

    def reflect(messages):
        calls.append(messages)
        return Reply(next(responses), tokens=3, cost_usd=0.01)

    def evaluate(program, case, ledger):
        return Feedback(int(program.parent is not None), {"output": program.config["instructions"]})

    with pytest.raises(ValueError, match="unsupported predictor change") as caught:
        optimize(
            source,
            [{"case": "private-one"}],
            evaluate,
            ledger=account,
            reflection=Model("audit", reflect, 5, 0.05),
            rounds=2,
            seed=0,
            save_trace=traces.append,
        )
    assert "private" not in str(caught.value)
    assert len(traces) == 1 and len(calls) == 2
    trace = record_from_dict(json.loads(json.dumps(traces[0].to_dict())))
    assert isinstance(trace, Observation)
    assert not trace.valid and trace.target_snapshot == source.snapshot
    assert trace.source_refs == (source.snapshot.ref,)
    value = trace.value
    prior, failed = value["attempts"]
    revision = Procedure.from_dict(prior["revision"])
    assert failed["parent"] == revision.root and revision.parent == source.root
    assert failed["revision"] is None and failed["response"] == rejected
    assert failed["prompt"] == calls[-1] and failed["tokens"] == 3 and failed["cost_usd"] == 0.01
    assert value["attempt_offsets"] == (2, 5)
    assert len(value["measurements"]) == account.usage["evaluations"] == 5
    assert value["usage_after"]["tokens"] == account.usage["tokens"] == 6
    assert value["usage_after"]["cost_usd"] == account.usage["cost_usd"] == 0.02
    assert value["failure"]["program"] == revision.root
    replay = replay_failure(source, trace, expected_root=traces[0].root)
    assert replay.phase == "mutation" and replay.rejection_reproduced
    assert replay.error_type == "builtins.ValueError" and replay.revisions == (revision,)
    assert len(calls) == account.usage["model_calls"] == 2

    for change in ("ancestor", "response", "feedback", "ordering", "different_error"):
        changed = thaw(value)
        attempts = changed["attempts"]
        if change == "ancestor":
            attempts[0]["revision"]["parent"] = None
        elif change == "response":
            attempts[1]["response"] = corrected
        elif change == "different_error":
            attempts[1]["response"] = "{}"
        elif change == "ordering":
            changed["attempt_offsets"][0] = 0
        else:
            attempts[1]["prompt"][1]["content"] = attempts[0]["prompt"][1]["content"]
        edited = replace(trace, value=changed)
        with pytest.raises(ValueError, match="pinned failure"):
            replay_failure(source, edited, expected_root=trace.root)
        with pytest.raises(ValueError, match="does not reproduce"):
            replay_failure(source, edited, expected_root=edited.root)
    assert len(calls) == 2


@pytest.mark.parametrize("phase", ["evaluation", "reflection"])
def test_gepa_proposer_preserves_host_failures_without_replaying_callbacks(phase):
    from librsi.identity import canonical_json
    from librsi.reasoning.dspy import Feedback, GEPAProposer, dspy_program, replay_failure
    from librsi.reasoning.inference import Model
    from librsi.search import Integer, SearchContext, Space

    ledger = Ledger(Budget(evaluations=10, tokens=10, max_cost_usd=0.5))
    source = dspy_program("policy", "Initial.")
    traces: list[Observation] = []
    seen = []

    def evaluation(*args):
        seen.append("evaluation")
        if phase == "evaluation":
            raise RuntimeError("private-host-error")
        return Feedback(0)

    def reflection(messages):
        seen.append("reflection")
        raise RuntimeError("private-host-error")

    strategy = GEPAProposer(
        source,
        [{"case": 1}],
        evaluation,
        Model("reflection", reflection, 5, 0.05),
        save_trace=traces.append,
    )
    context = SearchContext(Space({"x": Integer(0, 4)}), (), 42, ledger, 10)
    with pytest.raises(RuntimeError, match="private-host-error"):
        strategy.propose(context)
    assert len(traces) == 1
    trace = traces[0]
    assert "private-host-error" not in canonical_json(trace.to_dict())
    result = replay_failure(source, trace, expected_root=trace.root)
    assert result.phase == phase and result.error_type == "builtins.RuntimeError"
    assert not result.rejection_reproduced and result.revisions == ()
    if phase == "reflection":
        assert seen == ["evaluation", "evaluation", "reflection"]
        assert ledger.usage["model_calls"] == 1
        assert len(trace.value["attempts"]) == 1 and "response" not in trace.value["attempts"][0]
        assert trace.value["usage_after"]["tokens"] == 5
        assert trace.value["usage_after"]["cost_usd"] == 0.05
    else:
        assert seen == ["evaluation"]
        assert ledger.usage["model_calls"] == 0
        assert trace.value["usage_after"]["evaluations"] == 1
        assert trace.value["failure"]["input"] == {"case": 1}


def test_gepa_trace_sink_error_cannot_replace_or_disclose_a_paid_failure():
    from librsi.reasoning.dspy import Feedback, dspy_program, optimize
    from librsi.reasoning.inference import Model, Reply

    ledger = Ledger(Budget())

    def reject(trace):
        raise RuntimeError(str(trace.value["attempts"][0]["prompt"]))

    with pytest.raises(ValueError, match="requires one config or program") as caught:
        optimize(
            dspy_program("policy", "Initial."),
            [{"case": "private"}],
            lambda *_: Feedback(0),
            ledger=ledger,
            reflection=Model("bad", lambda _: Reply("{}")),
            save_trace=reject,
        )
    assert ledger.usage["model_calls"] == 1
    assert caught.value.__notes__ == ["The private optimization trace could not be saved."]


def test_propagate_first_evaluation_failure_without_private_trace():
    from librsi.reasoning.dspy import dspy_program, optimize
    from librsi.reasoning.inference import Model

    ledger = Ledger(Budget(evaluations=5))
    seen = []

    def unavailable(program, example, account):
        seen.append(example["id"])
        raise ConnectionError("measurement unavailable")

    with pytest.raises(ConnectionError, match="measurement unavailable"):
        optimize(
            dspy_program("policy", "Initial."),
            [{"id": 1}, {"id": 2}],
            unavailable,
            ledger=ledger,
            reflection=Model("idle", lambda _: pytest.fail("must stop")),
        )
    assert seen == [1]
    assert ledger.usage["evaluations"] == 1 and not ledger.usage["model_calls"]
