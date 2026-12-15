"""Inspect ordinary InvestigationWorkflow histories and their exact transition prefixes."""

import json
from dataclasses import replace

import pytest

from librsi import (
    Action,
    ActionResult,
    Evidence,
    InvestigationEvidenceBatch,
    InvestigationPolicy,
    InvestigationRequest,
    InvestigationWorkflow,
    Outcome,
    Question,
    Run,
    RuntimeEngine,
    RuntimeFailure,
    SQLiteKnowledgeStore,
    SQLiteRuntimeStore,
    Transition,
    investigation_experiment_request_from_action,
    make_investigation_experiment_failure,
    make_investigation_experiment_result,
    make_reasoning_failure,
    persist_transitions,
)
from librsi.investigation import derive_investigation_action
from librsi.observatory import Observatory
from librsi.observatory.contracts import canonical
from librsi.observatory.native import Native
from librsi.observatory.reports import report
from librsi.observatory.service import Service

from .test_block11_investigation_knowledge_dispatch import _bound_context, _stored_evidence
from .test_block11_investigation_persistence import _design_result, _experiment_result, _request
from .test_block11_investigation_workflow import (
    _CompetingReasoner,
    _FalsifyFirstExperimenter,
    _RedesignExperimenter,
)
from .test_observe_native import _PRIVATE, _files, _one, _read


def _save(path, steps):
    with SQLiteRuntimeStore(path / "runtime.sqlite", compress=True) as writer:
        assert persist_transitions(writer, steps) == steps[-1].next_state
    return Native(path)


def _record(path, steps):
    watcher = _save(path, steps)
    before = _files(path)
    view = _read(watcher, _one(watcher)["id"])
    assert _files(path) == before
    assert len(view["events"]) == len(steps)
    assert all(len(canonical(e["evidence"])) <= 16384 for e in view["events"])
    decision = view["events"][-1]["evidence"]["decision"]
    assert decision["workflow"] == "branches"
    return view, decision


def _actions(view, status):
    return [
        row
        for e in view["events"]
        if (row := e["evidence"].get("branch")) and row["action_status"] == status
    ]


def _generated(*, redesign=False):
    return InvestigationRequest.for_question(
        investigation_id=_PRIVATE,
        question=Question(prompt=_PRIVATE),
        portfolio_mode="sequential" if redesign else "parallel",
        max_hypotheses=2,
        max_experiments=4 if redesign else 2,
        max_redesigns_per_hypothesis=1 if redesign else 0,
        aggregation="ordered-v1" if redesign else "batch-v2",
    )


def test_same_scored_portfolio_across_prefixes_restart_and_download(tmp_path, monkeypatch):
    flow = InvestigationWorkflow()
    begin = flow.start(_generated())

    class Fixture(_FalsifyFirstExperimenter):
        def experiment(self, action):
            result = super().experiment(action)
            return replace(
                result, resource_usage={"compute_units": 3, "cost_usd": 0.25, _PRIVATE: 42}
            )

    finish = flow.run_managed(begin.progress, reasoner=_CompetingReasoner(), experimenter=Fixture())
    steps = (*begin.transitions, *finish.transitions)
    result = finish.progress.result
    assert result is not None
    # Commit through the first dispatched measurement, before its answer.
    watcher = _save(tmp_path, steps[:8])
    key = _one(watcher)["id"]
    pending = _read(watcher, key)
    assert (
        pending["state"] == "waiting"
        and _actions(pending, "requested")[-1]["stage"] == "measurement"
    )
    with SQLiteRuntimeStore(tmp_path / "runtime.sqlite", compress=True) as writer:
        persist_transitions(writer, steps[8:])

    def unexpected(*a, **kw):
        pytest.fail("observation invoked execution or live knowledge")

    for name in ("resume", "run_managed", "start", "submit", "_knowledge"):
        monkeypatch.setattr(InvestigationWorkflow, name, unexpected)
    before = _files(tmp_path)
    with Observatory(tmp_path / "viewer", readonly=True) as viewer:
        service = Service(viewer, native=watcher)
        full = service.read(key)
        decision = full["outcome"]["evidence"]["decision"]
        assert (
            full["outcome"]["decision"]
            == decision["disposition"]
            == result.disposition
            == "answered"
        )
        assert not full["outcome"]["approved"] and not full["outcome"]["active"]
        assert decision["result_root"] == result.root
        assert decision["rejected"] == decision["supported"] == decision["findings"] == 1
        assert decision["gathered"] == 4 and decision["reused"] == 0
        assert decision["batches"] == decision["experiments"] == 2
        assert full["usage"] == {"compute_units": 6, "cost_usd": 0.5}
        assert full["events"][-1]["evidence"]["unshown_meters"] == 1
        assert [r["ordinal"] for r in _actions(full, "requested")[1:]] == [1, 2, 1, 2]
        offered, _, _, first, second = _actions(full, "succeeded")
        assert [item["proposal_score"] for item in offered["proposals"]] == [0.9, 0.1]
        assert first["before"] == second["before"] == 0.5
        assert first["support_scale"] == first["counterexample_scale"] == 0.2
        assert first["qualification_scale"] == 0.05 and first["null_is_neutral"] is True
        assert first["supported_threshold"] == 0.75 and first["rejected_threshold"] == 0.2
        assert first["after"] == pytest.approx(0.1) and second["after"] == pytest.approx(0.9)
        assert first["relationships"] == {"counterexample": 2} and second["relationships"] == {
            "support": 2
        }
        for row, expected in zip((first, second), result.branches, strict=True):
            assert row["status"] == expected.status
            assert row["hypothesis_root"] == expected.hypothesis.root
            assert row["belief_root"] == expected.belief.root
            assert row["experiment_root"] == expected.experiments[0].root
            assert [item["root"] for item in row["evidence_items"]] == [
                e.root for e in expected.evidence
            ]
        text = json.dumps(full)
        assert all(s not in text for s in (_PRIVATE, "inlet", "outlet", "pressure-response"))
        assert all("decision" not in e["evidence"] for e in full["events"][:-1])
        early = service.read(key, through=8, revision=full["revision"])
        assert early["outcome"] is None and not early["usage"]
        assert first["batch_root"] not in json.dumps(early)
        assert "after" not in early["events"][-1]["evidence"]["branch"]
        # A live checkpoint has its then-current next step. A shorter prefix
        # deliberately withholds the terminal snapshot's advice.
        assert [e["evidence"] for e in early["events"]] == [
            e["evidence"] for e in pending["events"]
        ]
        one = service.read(key, through=9)
        assert first["batch_root"] in json.dumps(one) and second["batch_root"] not in json.dumps(
            one
        )
        assert (
            one["usage"]
            == one["events"][-1]["evidence"]["charges"]
            == {"compute_units": 3, "cost_usd": 0.25}
        )
        assert result.root not in json.dumps(one)
        assert "counterexample  count 2 · weight 2" in report(one)
        assert "support  count 2 · weight 2" not in report(one)
        highlighted = Native(
            tmp_path,
            labels={
                first["hypothesis_root"]: "First explanation",
                first["experiment_root"]: "First design",
            },
        )
        reader = Service(viewer, native=highlighted)
        text = report(reader.read(key))
        assert first["batch_root"] in text and second["batch_root"] in text
        assert "Hypothesis  First explanation" in text and "Experiment  First design" in text
        assert "rejected threshold 0.2" in text and "supported threshold 0.75" in text
        assert result.root in text and "unshown meters 1" in text and _PRIVATE not in text
        earlier = report(reader.read(key, through=2))
        assert all(
            word not in earlier
            for word in ("First explanation", "First design", result.root, first["belief_root"])
        )
    assert _files(tmp_path) == before


def test_null_measurement_causes_redesign_in_place_under_legacy_aggregation(tmp_path):
    w = InvestigationWorkflow()
    start = w.start(_generated(redesign=True))
    done = w.run_managed(
        start.progress, reasoner=_CompetingReasoner(), experimenter=_RedesignExperimenter()
    )
    view, decision = _record(tmp_path, (*start.transitions, *done.transitions))
    assert decision["aggregation"] == "ordered-v1" and decision["portfolio_mode"] == "sequential"
    assert decision["supported"] == 2 and decision["experiments"] == 4
    rounds = _actions(view, "requested")[1:]
    assert [r["ordinal"] for r in rounds] == [1] * 4 + [2] * 4
    first = _actions(view, "succeeded")[2]
    assert first["null_is_neutral"] is True and first["invalid_observations"] == 0
    assert first["support_scale"] == first["counterexample_scale"] == 0.2
    assert first["qualification_scale"] == 0.05
    assert first["relationships"] == {"null": 1} and first["after"] == first["before"] == 0.5
    assert first["status"] == "active"
    revision = rounds[2]
    assert revision["basis"] == "first-active" and revision["stage"] == "redesign"
    assert (
        revision["iteration"] == 2 and revision["prior_experiment_root"] == first["experiment_root"]
    )
    assert revision["belief_before_root"] == first["belief_root"] and revision["gathered"] == 1


@pytest.mark.parametrize("complete", [False, True])
def test_prior_knowledge_needs_a_saved_frontier_for_branch_claims(tmp_path, complete, monkeypatch):
    stale, current, hypotheses, request = _bound_context()
    w = InvestigationWorkflow()
    with SQLiteKnowledgeStore(tmp_path / "knowledge.sqlite") as store:
        for h in hypotheses if complete else hypotheses[:1]:
            store.put(_stored_evidence(h, stale, "counterexample", 0))
            for index in (1, 2, 3):
                store.put(_stored_evidence(h, current, "support", index))
        start = w.start(request, knowledge_store=store)
        done = w.run_managed(
            start.progress,
            reasoner=_CompetingReasoner(),
            experimenter=_FalsifyFirstExperimenter(),
            knowledge_store=store,
        )
    monkeypatch.setattr(
        SQLiteKnowledgeStore, "query", lambda *a, **k: pytest.fail("Opened live knowledge")
    )
    view, decision = _record(tmp_path, (*start.transitions, *done.transitions))
    assert "reactor" not in json.dumps(view) and "temperature" not in json.dumps(view)
    if complete:
        assert not _actions(view, "requested") and not decision["branches_known"]
        assert decision["reason"] == "frontier-unavailable"
        assert decision["reused"] is decision["findings"] is decision["result_root"] is None
    else:
        first = _actions(view, "requested")[0]
        assert first["source"] == "host" and first["ordinal"] == 2
        previous = first["branches"][0]
        assert previous["status"] == "supported" and previous["reused"] == 3
        assert previous["confidence"] == 1.0
        prior = previous["prior"]
        assert prior["weights"] == {"support": 3.0}
        assert prior["relationships"] == {"support": 3} and prior["truncated"]
        assert [item["root"] for item in prior["evidence_items"]] == sorted(
            _stored_evidence(hypotheses[0], current, "support", i).root for i in (1, 2, 3)
        )[:2]
        assert "prior" not in first["branches"][1]
        assert "Prior observations already resolved 1 hypothesis." in view["events"][1]["detail"]
        assert decision["reused"] == 3 and decision["gathered"] == 2 and decision["batches"] == 1
        assert done.progress.result is not None
        assert decision["result_root"] == done.progress.result.root


@pytest.mark.parametrize("event", ["failed", "cancelled", "interrupted", "unavailable"])
def test_failure_and_unavailable_evidence_never_falsify_a_hypothesis(tmp_path, event):
    workflow = InvestigationWorkflow()
    first = workflow.start(_request())
    designed = workflow.submit(
        first.progress, _design_result(first.progress.state.pending_actions[0])
    )
    action = designed.progress.state.pending_actions[0]
    usage = {"compute_units": 9}
    final: tuple[Transition, ...]
    if event == "interrupted":
        cancelled = RuntimeEngine.cancel(
            designed.progress.state, RuntimeFailure(classification="cancelled", message=_PRIVATE)
        )
        assert cancelled.transition is not None
        final = (cancelled.transition,)
    else:
        if event == "failed":
            response = make_investigation_experiment_failure(
                action=action,
                failure=RuntimeFailure(
                    classification="execution", message=_PRIVATE, retryable=True
                ),
                resource_usage=usage,
            )
        elif event == "cancelled":
            response = ActionResult(
                action=action,
                disposition="cancelled",
                failure=RuntimeFailure(classification="cancelled", message=_PRIVATE),
                resource_usage=usage,
            )
        else:
            batch = InvestigationEvidenceBatch.unavailable(
                request=investigation_experiment_request_from_action(action), reason=_PRIVATE
            )
            response = make_investigation_experiment_result(
                action=action, batch=batch, resource_usage=usage
            )
        update = workflow.submit(designed.progress, response)
        final = update.transitions
        if event == "unavailable":
            done = workflow.run_managed(
                update.progress,
                reasoner=_CompetingReasoner(),
                experimenter=_FalsifyFirstExperimenter(),
            )
            final = (*final, *done.transitions)
    view, decision = _record(tmp_path, (*first.transitions, *designed.transitions, *final))
    assert decision["rejected"] == 0
    if event == "interrupted":
        assert decision["missing_receipt"] and not view["usage"]
        assert decision["disposition"] is decision["result_root"] is None
        assert decision["reason"] == "runtime-cancelled" and not decision["retired"]
    elif event == "unavailable":
        assert decision["unavailable"] == 1 and decision["retired"] == 1
        assert decision["branches"][0]["retired_reason"] == "evidence-unavailable"
        assert decision["supported"] == 1 and decision["disposition"] == "partially-answered"
        assert view["usage"] == usage
    else:
        assert view["state"] == event and view["usage"] == usage
        assert decision["retired"] == 2 and decision["gathered"] == 0
        assert decision["reason"] == "runtime-failure" and not decision["missing_receipt"]
        receipt = view["events"][-1]["evidence"]
        assert "relationships" not in receipt["branch"]
        if event == "failed":
            assert receipt["branch"]["failure_class"] == "execution"
            assert receipt["failure_class"] == "budget-exhausted"


def test_failed_generation_has_no_hypotheses_or_measurements(tmp_path):
    workflow = InvestigationWorkflow()
    first = workflow.start(_generated())
    stop = workflow.submit(
        first.progress,
        make_reasoning_failure(
            action=first.progress.state.pending_actions[0],
            failure=RuntimeFailure(classification="execution", message=_PRIVATE),
        ),
    )
    _, decision = _record(tmp_path, (*first.transitions, *stop.transitions))
    assert decision["hypotheses"] == decision["experiments"] == decision["findings"] == 0
    assert decision["reason"] == "runtime-failure"


def test_base_runtime_cannot_substitute_a_different_accepted_frontier(tmp_path):
    request = _request()
    w = InvestigationWorkflow()
    start = w.start(request)
    designed = w.submit(start.progress, _design_result(start.progress.state.pending_actions[0]))
    received = w.submit(
        designed.progress, _experiment_result(designed.progress.state.pending_actions[0])
    )
    left, right = received.progress.branches
    prior = InvestigationPolicy().initial_branch(
        investigation=request,
        branch_id=left.branch_id,
        hypothesis=left.hypothesis,
        evidence=tuple(replace(item, evidence_type="support") for item in left.evidence),
    )
    # A valid action for a different investigation history, submitted to the generic runtime.
    wrong = derive_investigation_action(request, (prior, right))
    assert wrong is not None
    ask = RuntimeEngine.request(received.transitions[0].next_state, wrong)
    native = _save(
        tmp_path,
        (*start.transitions, *designed.transitions, received.transitions[0], ask.transition),
    )
    with pytest.raises(ValueError):
        native.read(_one(native)["id"])


def test_reject_rewritten_outcome_and_unregistered_inner_record(tmp_path, monkeypatch):
    from librsi.records import _RECORD_TYPES

    w = InvestigationWorkflow()
    start = w.start(_generated())
    done = w.run_managed(
        start.progress, reasoner=_CompetingReasoner(), experimenter=_FalsifyFirstExperimenter()
    )
    assert done.progress.state.outcome is not None
    outcome = replace(done.progress.state.outcome, conclusions=(_PRIVATE,))
    end = RuntimeEngine.complete(done.transitions[-2].next_state, outcome)
    native = _save(tmp_path, (*start.transitions, *done.transitions[:-1], end.transition))
    with pytest.raises(ValueError):
        native.read(_one(native)["id"])

    seen = []

    class Host:
        SCHEMA_VERSION = 1
        __module__ = "librsi.host"

        def __init__(self, **kw):
            seen.append(kw)
            raise AssertionError("Host decoder called")

    valid = tmp_path / "valid"
    valid.mkdir()
    reader = _save(valid, start.transitions)
    monkeypatch.setitem(_RECORD_TYPES, "investigation_frontier", Host)
    with pytest.raises(ValueError):
        reader.read(_one(reader)["id"])
    assert not seen


def test_large_roster_counts_all_evidence_and_bounds_the_rendered_subset(tmp_path):
    source = _request()
    hypotheses = tuple(
        replace(source.initial_hypotheses[0], statement=f"{_PRIVATE}-{i}") for i in range(12)
    )
    request = InvestigationRequest.for_question(
        investigation_id=_PRIVATE,
        question=source.question,
        initial_hypotheses=hypotheses,
        max_hypotheses=2**60,
        max_experiments=1,
    )
    w = InvestigationWorkflow()
    start = w.start(request)
    design = w.submit(start.progress, _design_result(start.progress.state.pending_actions[0]))
    action = design.progress.state.pending_actions[0]
    panel = investigation_experiment_request_from_action(action)
    evidence = tuple(
        Evidence(
            evidence_type="null",
            data={"x": i},
            subject_refs=(panel.branch.hypothesis.ref,),
            source_refs=(panel.experiment.ref,),
            weight=0.0,
        )
        for i in range(14)
    )
    batch = InvestigationEvidenceBatch.collected(request=panel, evidence=evidence)
    completed = w.submit(
        design.progress, make_investigation_experiment_result(action=action, batch=batch)
    )
    view, decision = _record(
        tmp_path, (*start.transitions, *design.transitions, *completed.transitions)
    )
    assert decision["experiments"] == 1 and decision["retired"] == decision["hypotheses"] == 12
    assert decision["truncated"] and len(decision["branches"]) == 8
    assert decision["reason"] == "experiment-budget"
    final = _actions(view, "succeeded")[-1]
    assert final["relationships"] == {"null": 14} and final["truncated"]
    assert len(final["evidence_items"]) == 8 and final["retired_reason"] == "experiment-budget"


def test_generic_runtime_with_similarly_named_action_does_not_gain_a_decision(tmp_path):
    run = Run(run_id=_PRIVATE, intent=Question(prompt=_PRIVATE).ref)
    start = RuntimeEngine.start(run)
    action = Action(
        run=run.ref, action_id=_PRIVATE, kind="investigation-reason", payload={"request": _PRIVATE}
    )
    requested = RuntimeEngine.request(start.state, action)
    replied = RuntimeEngine.submit(
        requested.state, ActionResult(action=action, disposition="succeeded")
    )
    done = RuntimeEngine.complete(replied.state, Outcome(intent=run.intent, status="answered"))
    watcher = _save(
        tmp_path, (start.transition, requested.transition, replied.transition, done.transition)
    )
    view = _read(watcher, _one(watcher)["id"])
    assert view["events"][-1]["title"] == "Run completed"
    assert all(
        "branch" not in e["evidence"] and "decision" not in e["evidence"] for e in view["events"]
    )


def test_mixed_weights_and_scope_limits_do_not_become_a_falsification(tmp_path):
    workflow = InvestigationWorkflow()
    start = workflow.start(_request())
    designed = workflow.submit(
        start.progress, _design_result(start.progress.state.pending_actions[0])
    )
    action = designed.progress.state.pending_actions[0]
    panel = investigation_experiment_request_from_action(action)
    weights = dict(support=0.75, counterexample=0.25, boundary=1.0, confounder=1.0, null=0.0)
    observations = tuple(
        Evidence(
            data={_PRIVATE: i, "infrastructure_failure": kind == "null"},
            evidence_type=kind,
            subject_refs=(panel.branch.hypothesis.ref,),
            source_refs=(panel.experiment.ref,),
            weight=weight,
        )
        for i, (kind, weight) in enumerate(weights.items())
    )
    recorded = workflow.submit(
        designed.progress,
        make_investigation_experiment_result(
            action=action,
            batch=InvestigationEvidenceBatch.collected(request=panel, evidence=observations),
        ),
    )
    done = workflow.run_managed(
        recorded.progress, reasoner=_CompetingReasoner(), experimenter=_FalsifyFirstExperimenter()
    )
    view, decision = _record(
        tmp_path,
        (*start.transitions, *designed.transitions, *recorded.transitions, *done.transitions),
    )
    observation = _actions(view, "succeeded")[1]
    assert observation["weights"] == weights
    assert observation["invalid_observations"] == 1
    assert "infrastructure_failure" not in json.dumps(view)
    assert observation["relationships"] == dict.fromkeys(weights, 1)
    assert observation["before"] == 0.5 and observation["after"] == pytest.approx(0.5)
    assert observation["retired_reason"] == "redesign-budget"
    assert decision["supported"] == decision["retired"] == 1 and decision["rejected"] == 0
    assert "1 supported finding." in view["events"][-1]["detail"]
    assert "1 measurement field." in view["events"][2]["detail"]


def test_oversize_inner_payload_refused_before_action_codec(tmp_path, monkeypatch):
    from librsi.observatory import _native_branches

    request = InvestigationRequest.for_question(
        investigation_id=_PRIVATE,
        question=Question(prompt=_PRIVATE, context={_PRIVATE: list(range(1025))}),
    )
    watcher = _save(tmp_path, InvestigationWorkflow().start(request).transitions)
    key = _one(watcher)["id"]

    def unexpected(*a, **kw):
        pytest.fail("decoded an oversized action")

    monkeypatch.setattr(_native_branches, "_investigation_reasoning_context", unexpected)
    with pytest.raises(ValueError) as denied:
        watcher.read(key)
    assert _PRIVATE not in str(denied.value)
